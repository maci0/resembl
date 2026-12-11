# ADR 004: Database-Backed LSH Index

## Status

Accepted (2026-08-11)

## Context
ADR 001 chose MinHash + LSH via `datasketch` and noted "the LSH index must be
cached to disk for fast startup." In practice that meant the entire in-memory
`MinHashLSH` object was pickled to a cache file on every change and loaded
back on every search.

This design does not scale:

- The pickled index is O(database size) — hundreds of megabytes at 100k+
  snippets, taking seconds to write and read.
- Every add/delete invalidated the whole cache, forcing a full rebuild on the
  next search (rebuilds also materialized every snippet + fingerprint in
  memory at once).
- Candidate scoring unpickled a `MinHash` object per candidate (~300 µs each),
  which dominated query time when LSH returned many candidates.

## Decision
Replace the in-memory `datasketch.MinHashLSH` + pickle cache with a
**database-backed banded LSH index**:

- A `lsh_bucket` table holds one row per (band, bucket, checksum) triple —
  the bucket key being the canonical big-endian uint32 run of one band, sliced
  directly out of the packed fingerprint bytes and stored as lowercase hex of
  `8 * r` chars (40 chars at `r=5`, the default 128-permutation / threshold-0.5
  band width). The column is bounded by `LSH_BUCKET_KEY_MAX`; a configuration
  whose keys would be wider is refused at index construction, before any row
  is written, because a raw BLOB key cannot be part of a MySQL/MariaDB primary
  key.
- A single-row `lsh_meta` table records the `(threshold, num_perm)` the index
  was built with; a mismatch (or absence) triggers a rebuild.  `serve` is the
  one caller that does not rebuild: a request naming different parameters is
  answered `400` naming the values the running server searches with, because a
  handler thread rebuilding the shared `lsh_bucket` table under concurrent
  readers could leave `lsh_meta` advertising a complete index over missing
  rows (`_parse_find_request` in `resembl/server.py`).  That keeps the
  served process read-only, as ADR 002 requires.
- Banding parameters are derived by the in-tree `resembl.minhash.optimal_param`
  (ADR 005), which reproduces datasketch's `_optimal_param` bit-compatibly, so
  recall behavior at a given threshold is unchanged.
- Fingerprints are stored as packed uint32 arrays (520 bytes at 128
  permutations, `RMLH`-prefixed, self-describing) instead of pickles.

## Rationale
- **Warm queries that do not scan the corpus:** a search is band lookups in a
  single `UNION ALL` round trip (each branch an indexed point lookup) plus a
  chunked candidate fetch and score, so query work grows with the candidate
  count rather than the corpus size; a crowded bucket admits many candidates,
  so this is not a constant-time guarantee (~1.4 ms in-process per query in
  the recorded benchmarks; ~0.5 s wall including interpreter startup).  The
  banding parameters are cached per `(threshold, num_perm)`, avoiding a
  ~13 ms banding search on every query.
- **Incremental maintenance:** `add`, `import`, `merge`, and `rm` update only
  the affected snippets' bucket rows, so a search never requires a rebuild.
- **Streaming builds:** rows are inserted in batches; on SQLite the build
  commits whenever a band's buffer fills so WAL autocheckpoint keeps the
  write-ahead log bounded — one giant transaction spanning the whole build
  would grow the WAL to the size of the index (hundreds of MB at scale) and
  force one huge checkpoint at commit.  A crash mid-build leaves only a
  partial index, which is invisible until `lsh_meta` is set and is wiped on
  the next build, so atomicity is not required.  The per-band commit is not
  SQLite-specific: the build commits each band's chunk on every backend.
- **Append-friendly builds:** rows are buffered per band and inserted
  band-major sorted by bucket, so the `(band, bucket, checksum)` primary key
  grows by sequential append instead of random probe — random inserts into a
  deep b-tree decay badly (measured ~4× slower by the tail of a 12.5M-row
  build).  The build also raises the SQLite page cache (the default ~2 MiB
  thrashes) and drops/recreates the `checksum` secondary index around the
  bulk load.  Keyset pagination keeps memory bounded, and the build reads
  only the `checksum` / `minhash` columns (not the code bodies).
- **Bounded memory:** no full index is ever held in RAM; the identity map is
  expunged per batch.
- **Faster scoring:** Jaccard is computed element-wise directly from packed
  bytes, matching `datasketch.MinHash.jaccard` semantics without constructing
  objects (measured ~75× faster over thousands of candidates).

## Consequences
- The `lsh_bucket` / `lsh_meta` tables are created automatically via the
  ORM metadata (`db_create`, `table_ensure`).
- Legacy pickle cache files (pre-ADR-004) are no longer loaded: unpickling a
  planted cache file is arbitrary code execution and the cache directory is
  not a trust boundary.  Stale files are ignored and removed on the next
  write operation instead; the index rebuilds from the database (see
  `cache.py`).  This revokes this ADR's original "load transparently and
  migrate" behavior.
- The index SQL is dialect-aware: SQLite uses `INSERT OR IGNORE`,
  PostgreSQL/DuckDB use `ON CONFLICT DO NOTHING`, and MySQL/MariaDB use
  `INSERT IGNORE`.
- `reindex --jobs N` recomputes fingerprints in a process pool (~5× faster
  with 8 workers), since the CPU-bound tokenization was the last sequential
  bottleneck.  On SQLite it commits periodically (bounded WAL) and clears
  any built index *before* rewriting fingerprints, so a crash mid-reindex
  can never leave a stale index behind.
- ADR 001's consequence "the LSH index must be cached to disk" no longer
  applies; the index lives in the database.
