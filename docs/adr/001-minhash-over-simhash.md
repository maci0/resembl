# ADR 001: MinHash + LSH Over SimHash

## Status

Accepted (2026-08-11)

## Context
We needed a fast, scalable similarity search mechanism for assembly code snippets. The two main contenders were **SimHash** (single-hash fingerprint with Hamming distance) and **MinHash + LSH** (set-based Jaccard estimation with locality-sensitive hashing).

## Decision
We chose **MinHash + LSH**. At the time this record was accepted the
implementation used the `datasketch` library; that provenance was later
vendored (ADR 005) and the index moved into the database (ADR 004), as
annotated in Consequences below.

## Rationale

| Criterion         | SimHash               | MinHash + LSH           |
|-------------------|-----------------------|-------------------------|
| Similarity metric | Cosine (angular)      | Jaccard (set overlap)   |
| Threshold tuning  | Fixed Hamming radius  | Configurable threshold  |
| Scalability       | O(n) linear scan      | Bucket lookups via LSH (work grows with the candidate count, not the corpus; see ADR 004) |
| Token ordering    | Lost (bag-of-words)   | Preserved via n-gram shingling |
| Library maturity  | Custom implementation | `datasketch` at decision time (maintained, tested); vendored bit-compatibly since (ADR 005) |

MinHash with n-gram shingling preserves local token ordering, which is critical for assembly code where instruction sequences carry structural meaning. LSH provides sub-linear query time as the database grows.

## Consequences
- ~~The `datasketch` library is a runtime dependency.~~ Superseded by ADR 005: MinHash and the banding search are vendored bit-compatibly in `resembl.minhash`; `datasketch` remains only as a dev-only test oracle.
- ~~The LSH index must be cached to disk for fast startup (see `cache.py`).~~ Superseded by ADR 004: the index lives in the database, not in a disk cache.
- Threshold is user-configurable via `lsh_threshold` in config.
