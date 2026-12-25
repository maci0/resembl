<p align="center">
  <img src="https://raw.githubusercontent.com/maci0/resembl/main/docs/resembl_mascot.png" alt="resembl mascot" width="200" height="200" loading="lazy" decoding="async">
</p>

# resembl: assembly code similarity search

[![codecov](https://codecov.io/gh/maci0/resembl/branch/main/graph/badge.svg)](https://codecov.io/gh/maci0/resembl)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Linting: Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![GitHub license](https://img.shields.io/github/license/maci0/resembl)](https://github.com/maci0/resembl/blob/main/LICENSE)
[![GitHub last commit](https://img.shields.io/github/last-commit/maci0/resembl)](https://github.com/maci0/resembl/commits/main)

`resembl` finds the assembly snippets in a database that look like a query snippet, even when the query is a small fragment of a larger function. It replaces registers and immediates with placeholder tokens, fingerprints each snippet with MinHash over weighted shingles, narrows the candidates with a locality-sensitive hashing (LSH) index stored in the database, and ranks them by a hybrid score of token and text similarity.

Use it to:
- name known functions in a binary dump,
- find code that is structurally close to a sample despite register or constant changes,
- keep a searchable library of assembly code patterns.

## Setup and usage

### 1. Installation

This project is managed with [uv](https://github.com/astral-sh/uv) (0.14.0 or newer). From the root of a checkout:

```bash
# Create .venv from the pinned interpreter (.python-version) and the
# committed lockfile, then install the pre-commit hooks
make install
source .venv/bin/activate
```

Without `make`, the same two steps are `uv sync --locked --extra dev` and
`uv run --frozen --extra dev pre-commit install`. `uv sync --locked` installs the exact
versions recorded in `uv.lock` and fails if that lockfile has drifted from
`pyproject.toml`. Windows activation, macOS Make and the tested platforms are
in [CONTRIBUTING.md](./CONTRIBUTING.md#one-time-setup).

### 2. Configuration

`resembl config` manages the defaults in `config.toml` (`lsh_threshold`,
`num_permutations`, `top_n`, `ngram_size`, `jaccard_weight`, `format`); the
keys, ranges and file location are in the manual's
[CONFIGURATION](./docs/man.md#configuration) section.

`RESEMBL_DATABASE_URL` selects the database: SQLite by default
(`sqlite:///assembly.db`), or PostgreSQL, MySQL/MariaDB or DuckDB. Every
environment variable is listed under [ENVIRONMENT](./docs/man.md#environment),
and the backends, drivers and the DuckDB extra are in
[Using a Custom Database](./docs/custom_database.md).

### 3. Usage

Run the CLI through uv or invoke `resembl` directly after activating the virtual environment.

Examples:

```bash
# Run commands through uv
uv run --frozen resembl add my_memcpy "MOV EAX, EBX"

# Or, after activating the virtual environment, you can call it directly
resembl find --query "MOV EAX, EBX"

# Bulk-import a large directory in parallel (default: adaptive, one worker
# per ~100 files, capped at the CPU count; small directories stay single-
# process so they never pay the ~450 ms per-worker spawn cost)
resembl import --force --jobs 8 data/

# Recompute all fingerprints in parallel (default: one worker per CPU)
resembl reindex --force --jobs 8
```

Global options go before the subcommand: `resembl --format json find ...`.
The [manual page](./docs/man.md) lists every command, global option, exit
status and environment variable; the [User Stories](./docs/user_stories.md)
give each command's acceptance criteria. The same command list is in:
```bash
uv run --frozen resembl --help
```

### 4. Example with test_data

Import the `test_data` from this repository, then search it for a snippet.

```bash
# import the data (--force: import asks for confirmation on a terminal;
# non-interactive shells, scripts and CI have no terminal to answer it)
uv run --frozen resembl import --force tests/test_data
```

```bash
# search for a snippet
# (single-line --query strings use ';' as a statement separator)
uv run --frozen resembl find --threshold 0.2 --query "push esi; mov esi, dword [esp+0CH]; push edi"
```

```bash
# search for a function
uv run --frozen resembl find --file tests/test_data/1000A0A0.asm
```

```bash
# or pipe the query in (stdin is read when --query/--file are absent)
cat tests/test_data/1000A0A0.asm | uv run --frozen resembl find
```

One query per line (`queries.txt` does not exist yet, so create it first):

```bash
printf '%s\n' "push esi; mov esi, dword [esp+0CH]; push edi" > queries.txt
# check many queries in one process (amortizes startup + index load)
uv run --frozen resembl find-batch --file queries.txt --top-n 5
```

## Documentation

- [Manual page](./docs/man.md): commands, global options, exit status, configuration and environment variables.
- [Tutorial](./docs/tutorial.md): a reference library, collections, tags, YARA export and library use, end to end.
- [User Stories](./docs/user_stories.md): each command's acceptance criteria.
- [HTTP API](./docs/http_api.md): the `resembl serve` endpoints.
- [Go query service](./service/README.md): an experimental HTTP front for one pinned SQLite index (`resembl serve` stays the supported server).
- [API Reference](./docs/api_reference.md): the Python library.
- [Using a Custom Database](./docs/custom_database.md): backends, drivers, and embedding resembl in your own database.
- [Flowcharts](./docs/flowcharts.md): the add, find, import and export workflows.
- [Threat Model](./docs/THREAT_MODEL.md) and [Architecture Decision Records](./docs/adr/README.md).

## Core concepts

### Checksum as primary key

The ID of a snippet is not an integer. It is the **SHA256 checksum** of the snippet's normalized code (comments and extra whitespace are removed). Because the ID comes from the content, the database cannot hold two entries with the exact same code, and an ID stays the same when the database is rebuilt.

### LSH index

`resembl` keeps its LSH index in the database, in the `lsh_bucket` table. Every snippet has one row for each band bucket it falls in. A search reads only the buckets that the query falls in, so lookup time does not grow with the number of snippets outside those buckets.

- The first `find` builds the index. A later `find` rebuilds it when the configured `lsh_threshold` or `num_permutations` changed.
- `add`, `import`, `merge` and `rm` update only the rows of the affected snippets, so a search never requires a full rebuild.
- A build inserts rows in batches, which bounds memory use on large databases.

resembl no longer loads the pickle cache files that older versions wrote, because unpickling a file can run arbitrary code and the cache directory is not a trust boundary. It ignores those files, removes them on the next write, and rebuilds the index from the database.

## How it works

Search runs in two steps: an LSH lookup picks candidates, then a hybrid score (estimated Jaccard plus Levenshtein) ranks them.

### 1. Fast candidate filtering with MinHash and LSH

Comparing a query with every entry in the database is slow, so the first step finds a small number of likely candidates.

- **Normalization.** A lexer reduces the code to a standard list of tokens that keeps its structure and drops the specific registers and immediate values. The `--no-normalization` flag of `find` turns this off.

    - All general-purpose registers (e.g., `EAX`, `RBX`, `RDI`) become `REG`.
    - All numerical values (e.g., `0x10`, `42`) become `IMM`.
    - All labels (e.g., `loc_123:`, `?_0001:`) become `LABEL`.
    - Memory size indicators such as `dword ptr` and `byte` become `MEM_SIZE`.
    - All comments are removed.
    - All tokens are converted to uppercase, and whitespace is normalized.

    Before normalization:
    ```asm
    ; ---- 10001000 ----
    ?_0001: ; Local function
            push    esi
            mov     esi, dword [esp+0CH]
            push    edi
            mov     edi, dword [esp+0CH]
    ```

    After normalization:
    ```
    LABEL PUSH REG MOV REG MEM_SIZE REG + IMM PUSH REG MOV REG MEM_SIZE REG + IMM
    ```

- **MinHash.** Each normalized snippet is converted into a MinHash, a compact fingerprint of the code. Snippets with similar structures have similar fingerprints.

- **Locality-sensitive hashing (LSH).** The `lsh_bucket` table groups the MinHashes into buckets, and similar MinHashes are likely to share a bucket. A search hashes the query's MinHash and reads only the buckets it falls in. That narrows a large database to a handful of candidates without comparing the query to every entry.

The buckets come from bands of the MinHash signature:

1.  **Divide the signature.** The signature (a list of 128 hash values at the default permutation count) is divided into bands of equal size. The band count depends on the LSH threshold: at the default threshold of 0.5 and 128 permutations, `banding_params` chooses 25 bands of 5 hash values each.

2.  **Hash each band.** Each band is hashed separately. Two snippets get the same hash for a band when all hash values in that band are the same.

3.  **Collect the candidates.** Two snippets are a candidate pair if they are identical in at least one band.

Requiring an entire band to match reduces accidental collisions (false positives). Accepting a match in *any* band makes it more likely that similar snippets are found when their signatures are not identical, which reduces false negatives.

### 2. Accurate ranking with hybrid scoring

The LSH step can also return snippets that are not similar to the query. The second step ranks the candidates by a hybrid score.

- **Jaccard similarity.** Each candidate's MinHash is compared to the query's MinHash to estimate structural (set-level) similarity. When a query falls in a crowded band, all candidate fingerprints are loaded into one numpy array and compared in a single C-level (SIMD) pass, instead of a Python loop over the candidates.
- **Levenshtein similarity.** `rapidfuzz.fuzz.ratio` calculates a similarity score based on edit distance between the original query and the full code of each candidate snippet. The hybrid score cannot exceed `jaccard × 100 × w + 100 × (1 − w)`, so candidates that provably cannot beat the current top-N skip the Levenshtein call.
- **Hybrid score.** The two scores are combined into one score from 0 to 100: `hybrid = (jaccard × 100 × w) + (levenshtein × (1 − w))`, where `w` is the `jaccard_weight` config setting (default 0.4).
- **Ranking.** Candidates are sorted by hybrid score, and `find` prints the top results.

### Algorithm details

#### How MinHash works

MinHash quickly estimates how similar two sets are. Here each set holds the shingles (n-grams) of one normalized snippet.

1.  **Shingling.** The normalized code is split into a set of unique, overlapping shingles. For example, the tokens `['MOV', 'REG', 'IMM']` give the 3-shingle `('MOV', 'REG', 'IMM')`.

2.  **Weighted insertion.** Each shingle gets a weight based on the instructions it contains:
    - **3×** if the shingle contains a rare/distinctive instruction (e.g., `CPUID`, `RDTSC`, `SYSENTER`).
    - **1×** if the shingle is composed entirely of common instructions (e.g., `MOV`, `PUSH`, `ADD`).
    - **2×** otherwise.
    A weight-`w` shingle is inserted as `w` distinct pseudo-elements, so its hash values are `w` times as likely to be the minimum, which gives distinctive patterns more influence. (Hashing the same bytes repeatedly would be a no-op: MinHash keeps the per-position minimum, which duplicates never change.)

3.  **Hashing.** Each unique shingle (and each weighted pseudo-element) is hashed to an integer.

4.  **Min-hashing.** A fixed number of different hash functions (128 by default, set by `num_permutations`) is applied to each of these integers. For each hash function, only the *minimum* hash value across all shingles is kept.

5.  **Signature.** These 128 minimum hash values are the MinHash signature of the snippet.

The similarity of two MinHash signatures is a good estimate of the Jaccard similarity of the original shingle sets, and comparing fingerprints is much faster than comparing the full code.

#### The RapidFuzz algorithm

`rapidfuzz` is a C++ library of string similarity algorithms. `resembl` uses it to compare the query with the candidates that the LSH index returned.

The score that resembl calls Levenshtein is `rapidfuzz.fuzz.ratio`, the normalized **Indel similarity**. The Indel distance is the number of insertions and deletions needed to change one string into another. Unlike the Levenshtein distance, it has no substitution: replacing a character counts as one deletion and one insertion. `rapidfuzz` normalizes the distance to a similarity from 0 to 100, where 100 is a perfect match.

### Control-flow graph (CFG) similarity

`resembl compare` also extracts the **control-flow graph** of each snippet. It splits the lines into basic blocks at labels and branch instructions, then builds an adjacency list. The CFG similarity (0.0 to 1.0) is computed from three metrics:

1. The block-count ratio (min/max of the block counts).
2. The edge-count ratio (min/max of the edge counts).
3. The cosine similarity of the block-size histograms, which measures how similar the distribution of instructions per block is.

`compare` prints the CFG similarity next to the Jaccard, Levenshtein and hybrid scores.

### Lookup flow

The [Find Matches Flow](./docs/flowcharts.md#find-matches-flow) chart shows the stages of `resembl find`, including the warm-server path and the lazy index build.

## Project structure

```
resembl/
├── resembl/
│   ├── __init__.py
│   ├── __main__.py
│   ├── _lane_contract_selftest.py
│   ├── cache.py
│   ├── cli.py
│   ├── clispec.py
│   ├── clock.py
│   ├── config.py
│   ├── core.py
│   ├── database.py
│   ├── diagnostics.py
│   ├── find_client.py
│   ├── lsh.py
│   ├── minhash.py
│   ├── models.py
│   ├── paths.py
│   ├── pinned_snapshot.py
│   ├── runtime_attestation.py
│   ├── scoring.py
│   ├── server.py
│   ├── status_colors.py
│   └── theme.py
├── benchmarks/
├── service/         # experimental Go query service (separate module)
├── docs/            # listed under Documentation above
├── fuzzers/
├── tests/
├── AGENTS.md
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE
├── Makefile
├── NOTICE
├── README.md
├── SECURITY.md
├── pyproject.toml
└── uv.lock
```

## Benchmarking

`benchmarks/benchmark.py` times the `import` and `find` commands. It works in a new temporary directory, which it removes when done, and writes or deletes nothing in the checkout:

```bash
uv run --frozen python benchmarks/benchmark.py
# or, via the Makefile (same command, plus --extra dev so it self-heals
# after a runtime-only sync): make benchmarks
# scale run: make benchmarks SCRIPT=benchmark_scale.py BENCH_ARGS="--num-files 5000"
```

The script:
1.  Generates 1,000 new assembly files in its temporary directory.
2.  Measures the time it takes to import all of these files.
3.  Measures the time it takes to run a `find` query against the new database.
4.  Removes the generated files and the benchmark database.

Both benchmark scripts open with one `resembl bench:` line naming the
interpreter mode their figures were taken in (Python version, `optimize`,
`dev_mode`, `debug`, GIL), plus a note when `RESEMBL_NOW` is pinned (the
subprocess `time_elapsed` figures then read 0.0). Compare figures only
across runs naming the same line.

`benchmarks/generate_data.py` writes randomized assembly files on its own (1,000 into `data/` by default), for importing with `resembl import data/`:

```bash
uv run --frozen python benchmarks/generate_data.py --num-files 500 --data-dir custom_data/
```

For larger datasets, use `benchmarks/benchmark_scale.py`. It reports bulk import throughput, cold and
warm `find` latency, `reindex` time, database size, and the stored MinHash footprint:

```bash
uv run --frozen python benchmarks/benchmark_scale.py --num-files 5000
```

`--data-dir` (default `scale_data`) and `--db` (default `scale_benchmark.db`) must name new paths: an existing one
is refused rather than replaced, and the run removes both when it ends unless `--keep` is given.

### Performance at scale

Measured on a development workstation (shared, under load) with
`benchmarks/benchmark_scale.py`, which parallelizes the import but runs the
reindex in a single process:

| Dataset | Bulk import | Warm `find` | Cold `find` (index build + query) | `reindex` (single process) |
|--------:|------------:|------------:|----------------------------------:|-----------------:|
| 5,000   | ~2 s        | ~0.45 s     | ~1.0 s                            | ~2 s             |
| 20,000  | ~3.6 s      | ~0.45 s     | ~3.0 s                            | ~2.9 s           |
| 100,000 | ~19 s       | ~0.47 s     | ~21 s (one-time)                  | ~6 s             |
| 500,000 | ~2 min      | ~0.6 s      | ~1.8 min (one-time)               | ~53 s            |

Notes on these measurements:

- **Warm `find` stayed nearly flat on these benchmark datasets** (~0.6 s including interpreter
  startup; the query itself was ~1.4 ms in-process). Indexed LSH bucket lookups select candidates,
  whose fingerprints are fetched and scored in chunks. A crowded bucket adds candidates and query
  work, so the query is not constant-time. The banding parameters
  are computed once and cached (the numpy banding search would otherwise run per query).
- **Bulk import is linear and parallel** (~4,000–5,500 files/s with `--jobs`, ~5,560/s at 20k) with
  bounded memory.  The per-snippet preparation (lexing + fingerprint) runs at ~80 µs/snippet: the
  snippet is lexed once (the checksum string and the MinHash tokens are derived from the same token
  stream), the MinHash permutations are cloned from a cached template instead of regenerated
  (~260 µs saved), and the write path is a parameterized ``executemany`` bulk insert (multi-row
  `VALUES` statements on DuckDB; see below).  The default worker count is adaptive (one worker per
  ~100 files, capped at the CPU count), so small directories never pay the per-worker spawn cost.
- **Fingerprints are 520 bytes each** (packed uint32s, self-describing) and the index is kept in sync
  incrementally: `add`/`rm` never trigger a full rebuild.  The weighted-shingling fix, which made
  rare-instruction shingles count for more in the signature, changed the fingerprint format. The
  first `find` on a database created before that fix reindexes it once (the format version is
  stamped in the database, so this happens exactly one time).
- **The one-time index build is near-linear.** Rows are inserted band-major sorted by bucket so the
  primary key grows by sequential append (random inserts into a deep b-tree decay ~4× by the tail
  of a 12.5M-row build), with periodic commits keeping the SQLite WAL bounded and a raised page
  cache for the build.  A 500k cold build takes ~1.8 min versus ~27 min before this optimization.
- `reindex --jobs N` recomputes fingerprints in parallel (≈5× faster with 8 workers) and commits
  periodically on SQLite so the WAL stays bounded.
- **Heavy imports are lazy.** numpy and MinHash are imported lazily inside `resembl.scoring`,
  so `import resembl` never pays for them; the CLI's database stack still loads at startup,
  but fingerprint-free commands (`list`, `export`) skip fingerprint computation.
- **`serve` removes the startup cost.** Start `resembl serve` once and `find` (or the stdlib-only
  `resembl-find` client) answers in a few milliseconds instead of the ~450 ms of interpreter and
  library startup a fresh process pays (measured 74 ms end to end at 5k snippets on a loaded machine,
  which includes the client's own startup).  `find` and `find-batch` fall back to the in-process
  path when no server answers.  The endpoints are in the [HTTP API](./docs/http_api.md).
- **Scoring replicas can be stateless.** `resembl serve --stateless` opens no database and answers only
  `/score`, `/band-keys`, `/scheme`, `/health` and `/metrics`, so any number of replicas can run
  behind a load balancer, gated by a bearer token from `RESEMBL_SERVE_TOKEN`
  ([stateless mode](./docs/http_api.md#stateless-mode)).  `/score` and `/band-keys` report the
  fingerprint scheme (seed, permutations, shingling, normalization, band layout) as an `id` that
  changes with any of them, so a caller storing band keys can tell when they stop being comparable.

The absolute numbers above are from a busy machine (average load ~40 during these runs, with other
jobs competing for I/O), so expect faster runs on an idle one.  The test data uses
~2 KB assembly bodies per snippet.  The 20k import/reindex rows include the hot-path optimizations
(they were ~5.6 s / ~4 s before); larger datasets scale the same way but were not re-measured after
the optimization.

### How resembl scales

- **Backends.** SQLite (default), PostgreSQL, MySQL/MariaDB, or DuckDB; see
  [Using a Custom Database](docs/custom_database.md).  PostgreSQL and MySQL run integration tests
  in CI on every pull request to `main` and every push to it; DuckDB runs locally in the suite.
- **Bulk inserts on DuckDB.** DuckDB's Python `executemany` path is slow (~7k rows/s measured), so
  the index build and the snippet import use multi-row `VALUES` statements there. A literal builder
  renders the values with quote doubling and `FROM_HEX`; it is the injection boundary for user
  text.  Measured on this machine at 100k snippets: import 30 s
  (3.3k files/s, within ~20% of SQLite), reindex 11 s (on par), warm find ~1.2 s (interpreter-bound;
  ms when `serve`d).  The one-time LSH index build takes ~4.6× as long as on SQLite at 100k
  (~64 s vs ~14 s; DuckDB's row-insert model is slower at 2.5M point inserts than its bulk
  paths), so cold-start latency favors SQLite; steady-state query and import throughput favor
  DuckDB's columnar engine.  `benchmark_scale.py --db-url duckdb:///x.db` measures any backend.
- **Batches.** `find-batch` processes a file of queries in one process (or one round trip
  through the server), so the batch pays the startup cost once.
- **Bounded memory.** Import prepares files with a bounded in-flight window (flat memory at a
  million files), flushes in chunks with `executemany`, and expunges the session identity map; the
  index build streams with band-major sorted inserts.
- **Automatic repair.** The next `find` repairs a missing index or an older fingerprint format (a
  format version is stamped in the database). `verify` reports health and flags an index that is
  really stale.
- **Merge between backends.** `merge` accepts any backend URL as its source.

## Development

The [Contributor Guide](./CONTRIBUTING.md) covers the test suite (`uv run --frozen --extra dev pytest`), `make check`, coverage, the PostgreSQL and MySQL integration tests, fuzzing and the release steps.

## Security

resembl is a single-user local tool with no authentication. `resembl serve`
answers anyone who reaches its port, so keep it on loopback. It refuses a
non-loopback bind unless you pass `--allow-unauthenticated`; with that flag it
warns and proceeds.

[SECURITY.md](./SECURITY.md) says how to report a vulnerability, which versions
are supported, and which deployment assumptions the code relies on.
[docs/THREAT_MODEL.md](./docs/THREAT_MODEL.md) lists the entry points, trust
boundaries and ranked risks.
