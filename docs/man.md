# resembl(1): assembly code similarity search

## SYNOPSIS

**resembl** [OPTIONS] COMMAND [ARGS...]

## DESCRIPTION

**resembl** is a command-line tool for finding similar assembly code snippets
within a database.  It uses MinHash and Locality-Sensitive Hashing (LSH) for
fast candidate filtering, weighted shingling to prioritize rare instruction
patterns, and a hybrid score (estimated Jaccard and Indel similarity) for the
ranking.
The `compare` command also reports control-flow graph similarity.

## GLOBAL OPTIONS

**--quiet, -q**
:   Print errors only.

**--verbose, -v**
:   Print debug messages.

**--no-color**
:   Print without color.

**--format** *table|json|csv*
:   Output format (overrides config).  Any other value is rejected (exit 2);
    an unrecognized format cannot be rendered.

**--tz** *ZONE*
:   IANA zone the printed timestamps are rendered in, e.g.
    `resembl --tz Europe/Warsaw collection list`.  A global option, so it
    goes before the subcommand.  Timestamps are stored in UTC; only the
    display converts, and the default is the host's local zone.  A fixed
    offset (`+02:00`) is rejected (exit 2), because dates on the other side
    of a daylight-saving transition would print the wrong wall clock.  `json`
    and `csv` output keeps the stored UTC string.

**--output, -o** *auto|text|json*
:   Output mode.  `auto` (the default) uses the `format` setting.  `text`
    prints a table and plain errors.  `json` prints results and errors as
    JSON: `-o json list` prints `{"items", "total"}`, and the last
    stderr line of a failure is `{"error": {"kind", "message", "hint"}}`.

**--version**
:   Print the resembl version and exit.  Read before the database is
    opened, so it works with an unreachable `DATABASE_URL`.

Global options go before the subcommand: `resembl --format json find ...`.

## EXIT STATUS

**0**
:   Success.

**1**
:   The command failed: a missing snippet or collection, an unopenable
    database, an `import` path that does not exist or holds no `.asm` /
    `.txt` file, or health issues reported by `verify`.  An unreadable
    individual import file is not a failure: `import` counts it as skipped
    and exits 0.

**2**
:   The command line was rejected: an unknown command or flag, a bad flag
    value (`--format`, `--range`, `--threshold`, a `config` key or value),
    a missing query, or a bare `resembl` with no subcommand.  `--tz` is
    rejected the same way, for both an unknown zone name and a fixed offset.

## COMMANDS

**schema** [*COMMAND*...]
:   Print the clispec 0.3 JSON document for this CLI, limited to *COMMAND*
    when given.  Does not open a database.

### Snippet management

**add** *NAME* *CODE*
:   Add a new snippet to the database.  A single-line *CODE* uses `;` as a
    statement separator, as `find --query` does (`add memcpy "mov ecx, ebx; add eax, 1"`
    stores two instructions); multi-line code keeps NASM semantics, where `;`
    starts a comment.

**rm** *CHECKSUM* [--force] [--no-backup] [--backup-dir *DIR*]
:   Delete a snippet by its checksum (or a unique prefix). The verified pre-delete backup is taken first; pass `--no-backup` to skip it.

**show** *CHECKSUM*
:   Show details of a snippet.  Accepts a unique checksum prefix.

**list** [--range START-END]
:   List all stored snippets.  An unbounded listing streams in bounded
    memory (only checksum and names are read, in batches), so it is safe
    on databases of any size. `--range 10-30` skips 10 rows and ends with row 30;
    the rows keep their numbers of the full list.
    An empty result says so and names the command that fills it.

**search** *PATTERN* [--limit N]
:   Search for snippets by matching their names (a substring of any name,
    case-insensitive).  A broad pattern over a
    large database could otherwise return hundreds of thousands of rows,
    so results are bounded (default 50).  A list that reaches the limit ends
    in a line that says so.  A pattern that matches nothing suggests what to
    try next.

**find** [--query *QUERY*] [--file *FILE*] [--top-n *N*] [--threshold *T*]
[--no-normalization]
:   Find snippets similar to the given query string (`--query`, `--file`,
    or stdin; `-` reads stdin, and so does a redirected stdin when
    neither `--query` nor `--file` is given).
    Single-line `--query` strings use `;` as a statement separator
    (e.g., `find --query "push eax; pop ebx"`); multi-line input and
    `--file` keep normal NASM semantics where `;` starts a comment.
    If a `serve` process is running for this database, the query is
    answered by it (a few milliseconds); otherwise the in-process path
    runs, building the LSH index lazily on the first search.

**find-batch** *--file QUERIES* [--top-n N] [--threshold T]
:   Find matches for many queries in one process; each line of *file* is
    one query (`#` starts a comment).  The batch pays the interpreter startup
    and the LSH index load once, so it is roughly N times faster than N
    separate `find` calls.  JSON/CSV output is a list of per-query payloads.

**compare** *CHECKSUM1* *CHECKSUM2*
:   Compare two snippets side by side.  Accepts checksum prefixes.  Prints
    the hybrid score with its two parts and their weights (the configured
    `jaccard_weight`, as in `find`), then the control-flow similarity, the
    number of shared normalized tokens and a code diff.  The parts are the
    Jaccard similarity estimated from the MinHash fingerprints and the
    normalized Indel similarity of the code, `levenshtein_score` in JSON.

### Bulk operations

**import** *PATH* [--jobs N] [--force]
:   Import `.asm` / `.txt` files from a single file or a directory
    (subdirectories are included automatically).  A directory holding no
    such file is an error, not an import of zero snippets.  `--jobs N`
    (short form `-j N`) sets the worker count.  The default
    worker count is adaptive (one worker per ~100 files, capped at the
    CPU count) so small directories stay single-process (spawning each
    worker costs ~450 ms of interpreter startup) while large ones
    parallelize fully.

**export** *DIRECTORY* [--force]
:   Export all snippets to a directory as `.asm` files (one per snippet,
    named after the snippet's primary name).  A re-run converges: the files
    an earlier run wrote for snippets that have since been renamed or
    deleted are removed, and the JSON/CSV output carries `num_removed` when
    any were.  Only the files the export itself wrote are ever removed, so
    anything else living in the directory is left alone.  The file list is
    kept in `DIRECTORY/.resembl-export.json`; a missing or damaged manifest
    disables the pruning for that run.

**export-yara** *OUTPUT_FILE* [--force]
:   Export all snippets to *OUTPUT_FILE* as YARA string-matching rules.

### Database

**serve** [--host HOST] [--port PORT] [--stateless] [--allow-unauthenticated] [-v]
:   Start a warm server for this database (default: loopback, auto-assigned
    port).  `find` then talks to it over localhost in a few milliseconds
    instead of paying ~450 ms of interpreter startup per query; the port file
    is written to the cache directory and removed on exit.  A client that
    times out keeps the port file; only a refused connection (no server
    listening) removes it.  Stop with
    Ctrl+C or SIGTERM: the server stops accepting and answers the requests
    already in flight, waiting up to 30 s, before it exits (each answer it gives
    meanwhile carries `Connection: close`, so a pooled client reconnects); a second signal
    exits at once.  For repeated queries, the thin client
    `resembl-find --query "…"` (or `python -m resembl.find_client`) is the
    fastest path.  It takes `--query`, `--file`, `--top-n`, `--threshold`,
    `--no-normalization`, `-o` / `--output`, `--json`, `-q` / `--quiet`,
    `-v` / `--verbose` and `--version`, and
    `resembl-find schema` prints its own clispec document without contacting
    a server.  Requests run concurrently (each gets its own session);
    the fingerprint migration and index build happen once at startup, and a
    restart skips rebuilding an index that is already current.  Starting a
    second server for the same database is refused (as is an occupied
    `--port`), with a clean error rather than a traceback.  `--port` takes
    `0` (auto-assign) or 1024-65535, the only ports `find` and
    `resembl-find` dial; any other value exits 2.
    `resembl serve -v` logs the configuration the server started with (the
    served database with its password masked, the port file, and the find
    defaults every request inherits), and every request it serves.  Every
    record carries a per-request correlation id, and a request slower than a
    second is recorded without `-v`.  On a
    loopback bind it answers `403` to a request whose `Host` header is not
    `127.0.0.1`, `localhost`, `::1` or the exact configured loopback bind IP
    (with or without the port; IPv6 literals are bracketed), so a page that
    rebinds its hostname onto 127.0.0.1 cannot reach the endpoints.  A
    non-loopback `--host`
    is refused unless `--allow-unauthenticated` is given (with the flag,
    it warns that the server is unauthenticated and proceeds). On a
    non-loopback bind without a token, `/score`, `/band-keys`, `/scheme`
    and `/metrics` answer `403`; loopback binds answer normally.
    `--stateless` opens no database and writes no port file: the server
    answers `/score`, `/band-keys`, `/scheme`, `/health` and `/metrics`, and
    `501` to `/find`, `/find-batch`, `/find-pinned` and
    `GET /runtime-generation`, so replicas behind a load balancer share no
    state. With `RESEMBL_SERVE_TOKEN` set it requires
    `Authorization: Bearer <token>` on every path but `/health` (`401`
    otherwise), and a non-loopback bind needs no `--allow-unauthenticated`
    and answers those endpoints.
    The HTTP endpoints themselves (`POST /find`, `POST /find-batch`, `GET
    /health`, `GET /metrics`, JSON requests, `{"error": ...}` bodies) are
    documented in [http_api.md](http_api.md).

**reindex** [--jobs N] [--force]
:   Recalculate MinHash fingerprints for all snippets, at the configured
    `ngram_size` and `num_permutations`.
    Accepts `--jobs N` (short form `-j N`) to run the CPU-bound
    recomputation in parallel (default: one worker per CPU core).
    After a fingerprint-format change, the first `find` reindexes
    automatically once (a format version is stamped in the database);
    `reindex` recomputes the same fingerprints on demand, and `--force`
    only skips the confirmation prompt.

**stats**
:   Show database statistics.

**verify**
:   Check database health: snippet/bucket counts, fingerprint format
    version, and any pending work (a missing index or stale fingerprints
    are healed by the next `find`; a bucket/snippet mismatch, or LSH
    metadata naming parameters no index can be built from, means
    `reindex --force` should run).  Exits 1 when issues are found.

**clean** [--force] [--no-backup] [--backup-dir *DIR*]
:   Drop the LSH index (bucket rows and metadata), then vacuum the
    database. Legacy pickle cache files are removed by the next index
    write, not by `clean`. The verified pre-delete backup is taken first; pass `--no-backup` to skip it.

**backup** *DIR* [**--keep** *N*] [**--force**] [**--allow-shared-volume**]
:   Write a consistent, restorable copy of the default SQLite database
    into *DIR*.  Deletes all but the newest *N* backups there (default 7).
    Also copies the live `config.toml` verbatim to `<backup-stem>.config.toml` beside the
    backup (mode `0600`, SHA-256 recorded in the manifest as `config_sha256`,
    `null` when no config file existed) and `verify-backup` cross-checks it.
    Also copies the `RESEMBL_RUNTIME_MANIFEST` file (when set) verbatim to
    `<backup-stem>.runtime-manifest.json` (`runtime_sha256` in the
    manifest, cross-checked by `verify-backup`).  Uses
    SQLite's online backup API, so the copy is a single database file
    the current binary can open, not a raw copy of `assembly.db`
    paired with a stale WAL.  Also writes a manifest (snippet count,
    fingerprint version, content hash, creation time, config and
    runtime SHA-256) beside it.  SQLite only; other backends use
    their own backup tooling.  Backup and manifest files are mode `0600`.
    Exits 1 when the backup file is complete but its manifest could not
    be written, the published copy fails verification, or the backup
    directory shares a volume with the live database (`shared_volume:
    true` in JSON output, with or without `--force`, which only skips the
    prompt; `--allow-shared-volume` accepts the risk); such a backup
    is unverified, not safe.  RPO is the time
    since the last verified backup;
    RTO is the time to copy the file back to `assembly.db` and run
    `verify` (the index is rebuilt by the next `find` if it is stale).
    The full restore procedure is `resembl restore` (see below); the
    step-by-step runbook is in `docs/restore.md`.

**verify-backup** *PATH* [**--max-age-days** *N*]
:   Check that a backup file opens, holds every table, and matches its
    manifest's snippet count.  When the backup is not restorable it exits 1
    and prints the file, the reason and the next step on stderr, with
    `--quiet` too.  `--max-age-days N` fails a backup whose manifest
    `created_at` is older than *N* days, so a directory whose newest
    copy silently ages past the RPO target does not pass on contents
    alone.  Run this after a restore to prove the copy is good.

**restore** *PATH* [**--dest** *PATH*] [--force]
:   Replace the live database, or the file of `--dest`, with a verified
    backup.  The question names both files.  Verifies the copy
    first, then atomically copies it over the SQLite file, removes
    stale `-wal`/`-shm` sidecars, and proves the restored database with
    `verify`.  Exits 1 when the backup fails verification instead of
    overwriting the live store with a corrupt copy.  `make backup-restore-drill`
    proves this path on a throwaway live database; see `docs/restore.md`.

**merge** *PATH* [--force] [--no-backup] [--backup-dir *DIR*]
:   Merge snippets from another resembl database into the current one,
    deduplicating by checksum.  *PATH* is a database file or a full
    `DATABASE_URL` (any backend with its driver installed, e.g.
    `duckdb:///file.db`).  The verified pre-merge backup is taken first
    (SQLite only); pass `--no-backup` to skip it. On a terminal it asks
    for confirmation unless `--force` is given; off a terminal it
    requires `--force`.  A new snippet's names are stored as `add` stores
    them (NFC, surrounding whitespace removed).

### Naming & tags

Names are stored and matched in one normalization form (NFC), so a name
reached from macOS (which spells it decomposed) and the same name typed on
Linux or Windows are one name.

**name add** *CHECKSUM* *NAME*
:   Add a name to a snippet.  Accepts checksum prefixes.  A name the
    snippet already carries is a no-op, so a re-run exits 0.

**name remove** *CHECKSUM* *NAME*
:   Remove a name from a snippet.  Accepts checksum prefixes.

**tag add** *CHECKSUM* *TAG*
:   Add a tag to a snippet.  Accepts checksum prefixes.  A tag the snippet
    already carries is a no-op, so a re-run exits 0.

**tag remove** *CHECKSUM* *TAG*
:   Remove a tag from a snippet.  Accepts checksum prefixes.

### Collections

**collection create** *NAME* [--description TEXT]
:   Create a new snippet collection.  A name that already exists is left
    untouched and reported as such, so a re-run exits 0.

**collection delete** *NAME* [--force] [--no-backup] [--backup-dir *DIR*]
:   Delete a collection (snippets are kept). The verified pre-delete backup is taken first; pass `--no-backup` to skip it. On a terminal it asks for confirmation unless `--force` is given; off a terminal it requires `--force`.

**collection list**
:   List all collections.

**collection show** *NAME*
:   Show snippets in a collection.  An unknown name exits 1; JSON and CSV output
    give an empty document and exit 0.

**collection add** *COLLECTION* *CHECKSUM*
:   Add a snippet to a collection.  Accepts checksum prefixes.

**collection remove** *CHECKSUM*
:   Remove a snippet from its collection.  Accepts checksum prefixes.

### Version history

**version** *CHECKSUM*
:   Show the version history for a snippet.  Accepts checksum prefixes.
    (The tool's own version comes from the global `--version` option.)
    No code path writes a version row yet, so this always reports an empty
    history; see the `version` story in
    [user_stories.md](user_stories.md).

### Configuration

**config list**
:   Show current configuration.

**config get** *KEY*
:   Get a configuration value.

**config set** *KEY* *VALUE*
:   Set a configuration value.

**config unset** *KEY*
:   Reset a key to its default.

**config path**
:   Print the config file path.

## ENVIRONMENT

**RESEMBL_CONFIG_DIR**
:   Override the default config directory (`~/.config/resembl`).

**XDG_CONFIG_HOME / XDG_CACHE_HOME**
:   Honored when the `RESEMBL_*` overrides above are unset: the config
    directory becomes `$XDG_CONFIG_HOME/resembl`, the cache directory
    `$XDG_CACHE_HOME/resembl`.

**RESEMBL_CACHE_DIR**
:   Override the default cache directory (`~/.cache/resembl`).
    The LSH index itself lives in the database; this directory holds only
    small auxiliary files: legacy pickle cache files written by older
    versions (removed on write) and the `serve` port file used by `find`
    and `resembl-find` to locate a running server.
    `serve` creates the directory `0700` and the port file `0600`, but only
    when it creates them: an existing directory keeps whatever mode it was
    made with, and nothing reads the mode back.  The port file's contents
    are trusted by both clients, so a directory another local user can
    write is a way to redirect queries to a listener of their own.  Keep it
    private to the user.

**RESEMBL_RUNTIME_MANIFEST**
:   Path to a JSON object mapping absolute file paths to SHA-256 digests,
    read by `serve` for the experimental `/find-pinned` endpoint, which
    refuses without it. The manifest must list the interpreter and every
    loaded module file. When set, `serve` fails startup if the named file
    is missing or unreadable, and `backup` exits `1` in the same case;
    unset leaves the endpoint refusing requests. See the HTTP API
    reference.

**RESEMBL_ENGINE_URL**
:   Loopback engine URL the Lambda bootstrap dials. Defaults to
    `http://127.0.0.1:8081`. Surrounding whitespace is ignored and a blank
    value counts as unset, matching the other `RESEMBL_*` overrides. The
    value is trusted verbatim beyond that: it must name a loopback
    listener, which the engine adapter enforces. See `SECURITY.md`.

**RESEMBL_DATABASE_URL**
:   SQLAlchemy database URL. Defaults to `sqlite:///assembly.db`.
    Set to a PostgreSQL URL (e.g., `postgresql+pg8000://user:pass@host/db`)
    for team use.  The `pg8000` and `pymysql` drivers are installed with the
    package; a `duckdb:///` URL needs the extra: `uv sync --locked --extra duckdb`
    (or `pip install "resembl[duckdb]"` outside a uv checkout).

**DATABASE_URL**
:   Same as `RESEMBL_DATABASE_URL`, read only when that one is unset, so a
    `DATABASE_URL` already exported by another tool still works. Prefer the
    namespaced name: `DATABASE_URL` is a common name and a stray one
    redirects resembl at a different database. An empty value of either
    variable counts as unset.

**RESEMBL_SEED**
:   Integer seed for the values a command samples rather than reads
    (`stats` vocabulary and average-similarity estimates). One seed governs
    the whole run: successive samples within a run differ, and two runs with
    the same seed draw the same sequence. Unset, one seed is drawn from the
    OS, logged at INFO, and used for the rest of the process, so an unseeded
    run can still be replayed by setting this variable to the logged value.
    An unparseable value aborts the command.

**RESEMBL_SERVE_ALLOW_UNAUTHENTICATED**
:   Non-blank value authorizes a non-loopback `serve --host` bind
    without `--allow-unauthenticated`, for deployments configured
    through the environment. A blank value counts as unset, and
    `0`/`false`/`no`/`off` (case-insensitive) count as an explicit
    opt-out. The flag and this variable are an OR: either opts in.

**RESEMBL_SERVE_TOKEN**
:   Bearer token `serve --stateless` requires on every path but
    `/health`; with it a non-loopback bind needs no
    `--allow-unauthenticated`. 32 to 256 characters of `A-Z`, `a-z`,
    `0-9` and `-._~+/`, optionally ending in `=`. A blank value counts as
    unset; a malformed value, or a token without `--stateless`, fails
    startup.

**RESEMBL_LOG_LEVEL**
:   Log level for every command: `DEBUG`, `INFO`, `WARNING`,
    `ERROR` or `CRITICAL` (case-insensitive). A blank value counts
    as unset. An explicit `-v`/`-q` flag wins over the variable.
    An invalid value aborts the command.

**RESEMBL_NOW**
:   ISO 8601 instant to stamp `created_at` with, instead of the wall clock.
    Every row written during the run, every timestamp printed back by
    `collection list` and `version`, and every backup filename and manifest
    takes this value, so a run replayed with the same inputs produces the
    same database and the same output.  It also pins duration metrics
    (`time_elapsed`, `latency_ms`, `uptime_seconds`) to 0.0 for the same
    replay.  An unparseable value aborts the command.

## CONFIGURATION

Settings are stored in `config.toml` in the config directory
(`~/.config/resembl` unless overridden, see ENVIRONMENT); `config path`
prints it.  Manage it with the `config` commands or edit it by hand:

```toml
lsh_threshold = 0.5
top_n = 5
jaccard_weight = 0.4
```

| Key              | Type  | Default | Range             | Description                     |
|------------------|-------|---------|-------------------|---------------------------------|
| lsh_threshold    | float | 0.5     | 0.0 <= v < 0.99   | Minimum LSH Jaccard similarity  |
| num_permutations | int   | 128     | 2 <= v <= 4096    | MinHash permutation count       |
| top_n            | int   | 5       | v >= 1            | Default number of results       |
| ngram_size       | int   | 3       | 1 <= v <= 32      | Token n-gram size for shingling |
| jaccard_weight   | float | 0.4     | 0.0 <= v <= 1.0   | Weight of Jaccard in hybrid score |
| format           | str   | table   | table/json/csv    | Default output format           |

`config set` refuses a value outside these ranges. A hand-edited
`config.toml` holding one is reported on stderr and ignored, and the default
is used instead, so a bad value cannot silently produce a degenerate index
or an empty result set. `serve` exits 1 at startup when `lsh_threshold`
leaves fewer than 2 LSH bands at `num_permutations` (about 0.980 at 128), since it
would refuse every find with that default. `config.toml` holds tuning only; database
credentials belong in `RESEMBL_DATABASE_URL`, never in this file.
`config.toml.example` in the repository root carries every key with its
range and default, for copying into the config directory.

## EXAMPLES

```bash
# Add a snippet (single-line code uses ';' as a statement separator,
# as `find --query` does; multi-line code keeps NASM semantics, where
# ';' starts a comment)
resembl add "memcpy" "mov ecx, [esp+8]"

# Find similar snippets
resembl find --query "mov ecx, [esp+8]" --top-n 10

# Or pipe the query in
cat routine.asm | resembl --format json find

# Import a directory of .asm files
resembl import ./samples --jobs 4

# Export all snippets as YARA string rules
resembl export-yara rules.yar --force

# Create and use a collection
resembl collection create "crypto" -d "Cryptographic routines"
resembl collection add crypto abc123

# Use with PostgreSQL
RESEMBL_DATABASE_URL=postgresql+pg8000://user:pass@host/db resembl list
```

## SEE ALSO

Project repository: <https://github.com/maci0/resembl>
