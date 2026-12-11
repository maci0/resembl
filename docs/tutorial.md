# Tutorial: Finding Known Functions in a Firmware Dump

This tutorial walks through a real-world workflow: importing a library of known
functions, analyzing a firmware dump, and generating detection rules.

## Prerequisites

A checkout installed and its `.venv` activated, as the
[README](../README.md#1-installation) describes.

## Step 1: Build Your Reference Library

Start by importing known functions from your collection of analyzed samples:

```bash
# Import a single function
resembl add "memcpy_optimized" "push ebp
mov ebp, esp
mov ecx, [ebp+10h]
mov esi, [ebp+0Ch]
mov edi, [ebp+08h]
rep movsb
pop ebp
ret"

# Bulk import from .asm files (subdirectories are included)
resembl import ./known_functions/ --jobs 4

# A single file imports on its own
resembl import ./known_functions/strlen.asm
```

## Step 2: Organize with Collections

Group related snippets for easier management:

```bash
# Create collections
resembl collection create "libc" -d "Standard C library functions"
resembl collection create "crypto" -d "Cryptographic routines"

# Add snippets to collections
resembl collection add libc abc123
resembl collection add crypto def456

# View a collection
resembl collection show crypto
```

## Step 3: Tag Important Snippets

Use tags for cross-cutting concerns:

```bash
resembl tag add abc123 "vulnerable"
resembl tag add abc123 "CVE-2024-1234"
```

## Step 4: Analyze a New Firmware Dump

Now, when you encounter a new binary, extract the disassembly and search:

```bash
# Search for similar functions (multi-line --query keeps NASM semantics)
resembl find --query "push ebp
mov ebp, esp
sub esp, 20h
mov eax, [ebp+8]
mov ecx, [ebp+0Ch]" --top-n 10

# Compare two specific snippets
resembl compare abc123 xyz789
```

The `find` command uses MinHash + LSH for fast filtering, then ranks
candidates by a hybrid score combining Jaccard and Levenshtein similarity.

## Step 5: Generate YARA Rules

Export detection rules for your whole library:

```bash
# Export all snippets as YARA string-matching rules
resembl export-yara rules.yar --force
```

This writes one YARA rule per snippet, each matching the snippet's code as
a case-insensitive string (`nocase ascii wide`) with the checksum in its
metadata.

## Step 6: Export and Share

Export your library for team use:

```bash
# Export all snippets as .asm files (one per snippet)
resembl export ./export_dir/ --force
```

Re-running the export into the same directory keeps it in step with the
database: files an earlier run wrote for snippets you have since renamed or
deleted are removed, so the directory can be handed to someone else (or
re-imported) without carrying retired snippets along.

## Working with Different Architectures

resembl normalizes registers from multiple architectures:

- **x86/x64:** `eax`, `rbx`, `r15d` → `REG`
- **ARM/ARM64:** `r0`, `x19`, `w0`, `sp`/`lr`, `s1`, `d0` → `REG`
- **MIPS:** in an instruction, `$t0`, `$ra`, and `$f1` split into `$` plus a name that becomes `REG` (`mov $t0, $ra` gives `MOV $ REG $ REG`). The `$` stays a literal token, and a name that RISC-V does not share keeps its spelling (`mov $a0, $t9` gives `MOV $ REG $ T9`). A bare `$t0` on its own lexes as a single `REG` token, with no `$`.
- **RISC-V:** `a0`, `s1`, `t3`, `fa7` → `REG`

This means two builds for one architecture that differ only in register
allocation score as similar. It does not make an ARM and an x86 build of the
same function similar: their mnemonics and operands differ (ARM `#`
immediates are dropped, and bare `fp` lexes as `FP`, not `REG`).
Register normalization alone does not bridge that difference: `add eax, ebx`
and `add r0, r1` tokenize identically, yet `compare` scores them 72.7, not
near 100, because the hybrid score also compares the raw strings.

## Using as a Python Library

```python
from resembl import code_tokenize, snippet_find_matches
from resembl.database import db_create, get_engine
from sqlmodel import Session

# Tokenize and inspect
tokens = code_tokenize("mov eax, [ebp+8]")
print(tokens)  # ['MOV', 'REG', 'REG', '+', 'IMM']

# Search programmatically
db_create()
with Session(get_engine()) as session:
    num_candidates, matches = snippet_find_matches(session, "mov eax, [ebp+8]")
    for snippet, score in matches:
        print(f"{snippet.name_list[0]}: {score:.2f}")
```

## Team Setup with PostgreSQL

For shared databases, set the `RESEMBL_DATABASE_URL` environment variable:

```bash
export RESEMBL_DATABASE_URL="postgresql+pg8000://user:password@db-host:5432/resembl"
resembl import ./shared_samples/
```

All team members point to the same database for a unified library.
