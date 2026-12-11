# resembl Flowcharts

This document contains Mermaid charts illustrating the core workflows of the `resembl` tool.

## Add Snippet Flow

This chart describes the process of adding a new snippet to the database.

```mermaid
graph LR
    subgraph "Input"
        A[resembl add 'name' 'code']
    end

    subgraph "Processing"
        B{Normalize Name and Code, Lex Tokens Once}
        C{Calculate SHA256 Checksum of Normalized Code and Tokens}
        D{Snippet with Checksum Exists in DB?}
    end

    subgraph "Existing Snippet Path"
        D -- Yes --> E[Merge Name as Alias if New]
    end

    subgraph "New Snippet Path"
        D -- No --> F{Generate MinHash from Tokens}
        F --> G[Store Snippet in DB]
        G --> H[Add to DB-backed LSH Index in Same Transaction, if Built]
    end

    subgraph "Output"
        E --> I[Show Confirmation]
        H --> I
        I --> J[Reconcile Fingerprint Stamps]
    end

    A --> B --> C --> D
```

## Find Matches Flow

This chart illustrates the process of finding similar snippets.

```mermaid
graph LR
    subgraph "Input"
        A[resembl find --query 'code']
    end

    subgraph "Warm Server"
        A -->|serve running for this DB| S{POST /find to warm server}
        S --> J[Display Top N Matches to User]
    end

    subgraph "Query Processing"
        A -->|no server / fallback| B{Normalize Query & Generate MinHash}
    end

    subgraph "Fingerprint Check"
        B --> R{Stored fingerprint stamps match ngram_size / num_permutations?}
        R -- No --> RX[Reindex every stored fingerprint and stamp, written to the DB]
        RX --> C
    end

    subgraph "LSH Index"
        R -- Yes --> C{Load DB-backed LSH Index}
        C -- Missing / params changed --> D{Build LSH Index from Stored MinHash Fingerprints}
        D --> F[LSH Index Ready]
        C -- Ready --> F
    end

    subgraph "Candidate Retrieval"
        F --> G{Query LSH Index with Query MinHash}
        G --> H{Retrieve Candidate Snippets from DB via Checksum}
    end

    subgraph "Ranking & Output"
        H --> I{Rank Candidates by Hybrid Score}
        I --> J
    end
```

The index lives in ordinary database tables (`lsh_bucket`) on any supported
backend (SQLite, PostgreSQL, MySQL/MariaDB, DuckDB).  A lookup reads only the
buckets the query's bands select, not every fingerprint, but it is not
constant-time: crowded buckets raise the candidate count and the scoring work
(README, "Properties behind these measurements").  An in-process `find`
writes to the database twice over: the reindex above when the fingerprint
stamps disagree with the configuration, and the index build when it is
missing or was built at other parameters.  Candidate Jaccards are computed vectorized (one SIMD
numpy pass per chunk of candidate fingerprints, fetched and scored a
chunk at a time so peak memory tracks the chunk, not the band population),
with an early exit that skips
the Levenshtein call for candidates that cannot beat the current top-N.

## Import Snippets Flow

This chart describes the bulk import process.

```mermaid
graph LR
    subgraph "Input"
        A[resembl import 'directory']
    end

    subgraph "Confirmation"
        B{--force flag set?}
        B -- No --> C[Prompt User for Confirmation]
        C --> D{User Confirmed?}
        D -- No --> E[Abort]
        B -- Yes --> F[Proceed]
        D -- Yes --> F
    end

    subgraph "File Discovery"
        F --> G["Walk for *.asm and *.txt files recursively, case-insensitive"]
        G --> G2{"Any files found?"}
        G2 -- No --> E2[Error: No files found]
    end

    subgraph "Parallel Preparation"
        G2 -- Yes --> H["Process pool (--jobs) lexes + fingerprints each file"]
        H --> I["Chunked batched write to DB (10,000 prepared files)"]
    end

    subgraph "Dedup & Index"
        I --> J{Checksum Already Exists?}
        J -- Yes --> K[Merge Filename as Alias]
        J -- No --> L[Insert New Snippet; update LSH index incrementally]
    end

    subgraph "Output"
        K --> N[Report Import Statistics]
        L --> N
    end

    A --> B
```

The worker count defaults to one per ~100 files (capped at the CPU count),
so small directories never pay the per-worker interpreter spawn cost.  The
chunked writes use parameterized `executemany` on SQLite/PostgreSQL/MySQL
and multi-row `VALUES` statements on DuckDB (whose `executemany` path is
several times slower, measured ~7–13x depending on the table).

## Export Snippets Flow

This chart describes the snippet export process.

```mermaid
graph LR
    subgraph "Input"
        A[resembl export 'directory']
    end

    subgraph "Confirmation"
        B{--force flag set?}
        B -- No --> C[Prompt User for Confirmation]
        C --> D{User Confirmed?}
        D -- No --> E[Abort]
        B -- Yes --> F[Proceed]
        D -- Yes --> F
    end

    subgraph "Export Processing"
        F --> G[Create Export Directory]
        G --> H["Stream All Snippets from DB (bounded memory)"]
    end

    subgraph "Per-Snippet Processing"
        H --> I["Sanitize Primary Name for Filesystem Safety"]
        I --> J{Resolved Path Within Export Dir?}
        J -- No --> K[Skip and Warn]
        K --> X
        J -- Yes --> L{"Name Already Used (case-insensitive)?"}
        L -- Yes --> M["Write to 'name-checksum12.asm'"]
        L -- No --> N["Write Code to 'name.asm' File"]
        M --> X
        N --> X
    end

    subgraph "Convergence"
        X["Remove Stale Files Listed in Previous Manifest"]
        X --> Y["Write Export Manifest for Next Run"]
    end

    subgraph "Output"
        Y --> M[Report Export Statistics]
    end

    A --> B
```
