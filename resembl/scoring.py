"""Dependency-light scoring core for resembl.

This module holds the *pure* tokenization / normalization / shingling /
MinHash-hashing code used to fingerprint and score assembly snippets.  It is
deliberately free of the database stack so that it can be imported without
``sqlmodel`` / ``sqlalchemy`` (and without the ORM model modules
``resembl.cache`` / ``resembl.lsh`` / ``resembl.models``).

It imports only:
- the standard library (``hashlib``, ``math``, ``operator``, ``struct``,
  ``threading``, ``unicodedata``, and the ``collections.abc`` / ``typing``
  helpers)
- ``pygments.token`` (cheap constant types); the ``NasmLexer`` itself is
  constructed lazily on first use (:func:`get_lexer`) — importing
  ``pygments.lexers`` costs ~65 ms, which commands that never touch
  assembly text must not pay at startup
- ``numpy`` is imported *lazily* inside the function bodies that need it,
  and :class:`~resembl.minhash.MinHash` is imported lazily too (it needs
  numpy) — so merely importing this module never pulls them in.

The names used by ``resembl.core`` / ``resembl.models`` are re-exported from
those modules for backward compatibility; ``from resembl.core import
code_tokenize`` and ``from resembl.models import minhash_pack`` keep working.
"""

from __future__ import annotations

import hashlib
import math
import operator
import struct
import threading
import unicodedata
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pygments.lexers.asm import NasmLexer

    from .minhash import MinHash

from pygments.token import Comment, Name, Number, Punctuation, Text

from .paths import _ASCII_LOWER_TABLE, _ASCII_UPPER_TABLE

#: Number of permutation functions for MinHash (higher = more accurate, slower).
NUM_PERMUTATIONS = 128

#: Seed of the MinHash permutation stream (``numpy.random.RandomState``).
#: Every stored fingerprint and band key depends on it, so changing it makes
#: them incomparable with new ones; ``serve`` reports it in the fingerprint
#: scheme (``docs/http_api.md``).
MINHASH_SEED = 1

#: Magic prefix for the compact MinHash byte format.  Every stored fingerprint
#: must start with this prefix (``struct``-packed uint32 hash values,
#: self-describing).  Blobs in any other format are rejected: they are never
#: deserialized (a pickle blob would be arbitrary code execution when a
#: hostile ``merge`` source or corrupted database is read) — callers treat the
#: ``ValueError`` as "corrupt fingerprint" and recompute it from the code.
MINHASH_MAGIC = b"RMLH"

#: Upper bound on the permutation count accepted when unpacking a stored
#: fingerprint.  Real configurations use 64-128; anything near this limit is
#: corrupt or hostile.  The bound also keeps ``struct`` format strings and
#: ``MinHash`` allocations sane on malformed input.
MAX_NUM_PERM = 1 << 12

#: Cached MinHash templates keyed by num_perm, used to skip permutation
#: regeneration on every construction (~260 µs — the dominant cost of
#: building a fingerprint).  Permutations depend only on (num_perm, seed),
#: so cloning a template produces identical fingerprints.
_MINHASH_TEMPLATES: dict[int, MinHash] = {}

#: Templates held at once.  A template carries 24 bytes per permutation, and
#: *num_perm* is a request parameter (``/find`` accepts 2 to
#: ``MAX_NUM_PERM`` = 4096), so an unbounded dict let a client that cycles
#: permutation counts grow the warm server by hundreds of MB: every distinct
#: count added a template that was never released.  Real configurations use one
#: or two counts, so the cap only pays off for a hostile cycling client, which
#: then pays a template rebuild on the counts it cycles back to.
_MINHASH_TEMPLATES_MAX = 8

#: Serializes first-time template construction for *minhash_new*: the serve
#: process runs one handler thread per request, and the first concurrent
#: finds at a new permutation count all miss the cache and race this
#: check-then-insert on a plain dict.  Templates are identical either way
#: (seeded construction), so the old code never corrupted data, but every
#: racer paid the full permutation build.  The steady-state fast path (the
#: entry exists) stays lock-free, like ``lsh._ensure_tables_once``.
_MINHASH_TEMPLATES_LOCK = threading.Lock()

#: Shared Pygments lexer instance, created on first tokenize/normalize (see
#: :func:`get_lexer`).  Mutable lazy singleton, not a constant: pylint's
#: const-rgx would have it UPPER_CASE because the initializer is a literal.
_lexer: NasmLexer | None = None  # pylint: disable=invalid-name

#: Serializes first-time lexer construction: the serve process runs one
#: handler thread per request, and the first concurrent tokenizations race
#: this check-then-set on a plain global.  A double construction would be
#: harmless anyway (both instances are equivalent), but the lock guarantees
#: the documented single shared instance; the steady-state fast path (the
#: instance exists) stays lock-free.
_lexer_lock = threading.Lock()


def _reordered_nasm_lexer() -> NasmLexer:
    """Build a NasmLexer with ``instruction-args``' whitespace rules first.

    Pygments' ``RegexLexer`` tries a state's rules in order at every position
    and stops at the first match, so rule *order* is a performance knob.  In
    NasmLexer's ``instruction-args`` state the whitespace and comment rules
    sit at positions 13-16, behind every number, punctuation, register and
    identifier pattern: a single space therefore fails ~14 regexes before it
    matches, and whitespace plus comments are ~60% of all tokens in that
    state.  Measured on the 689-file corpus this cost **11.6 regex attempts
    per token** (5.86M total); moving those rules to the front drops it to
    **7.1** (3.59M, -39%) and lexing is **1.55x** faster.

    The reorder is exact, not a heuristic: the moved patterns can only match
    whitespace, ``;`` or ``#``, and no other ``instruction-args`` rule can
    begin with those characters, so no input can ever match an earlier rule
    than it did before.  Rule *actions* and state transitions are untouched
    (``[\r\n]+`` still pops back to ``root``).  ``tests/test_lexer.py`` pins
    this by diffing the whole token stream against the stock NasmLexer over
    the corpus, so a Pygments change that invalidates the assumption fails
    loudly instead of silently changing fingerprints.

    One rule is also dropped: the state's bare ``\n`` whitespace rule (no
    state change).  The ``[\r\n]+`` rule ahead of it — moved to the front
    above, and already ahead of it in stock Pygments — matches every input
    the bare rule can: at a newline both match, ``[\r\n]+`` greedily takes
    at least that newline, and the lexer stops at the first matching rule,
    so the bare rule is unreachable.  Measured on the corpus it was tried
    67,745 times per 80 files (9.6% of all match attempts) and matched
    never.  The drop is exact for the same reason and is identified by
    pattern, action and transition together, so a Pygments change to any of
    the three leaves the rule in place instead of dropping a live one.
    """
    from pygments.lexers.asm import NasmLexer
    from pygments.token import Whitespace

    lexer = NasmLexer()
    # Copy the shared table before editing: ``_tokens`` is shared by every
    # NasmLexer instance, and mutating it would reorder the lexer for other
    # instances (and for other tests) in the process.
    lexer_tokens = lexer._tokens  # pylint: disable=protected-access
    tables = {state: list(rules) for state, rules in lexer_tokens.items()}
    args = tables.get("instruction-args")
    if args is not None:
        early = [rule for rule in args if rule[1] in (Whitespace, Comment.Single)]
        if early and len(early) < len(args):
            tables["instruction-args"] = early + [
                rule for rule in args if rule[1] not in (Whitespace, Comment.Single)
            ]
            lexer._tokens = tables  # pylint: disable=protected-access
        # Drop the shadowed bare-newline rule (see the docstring).  The
        # compiled pattern is a bound ``re.Pattern.match`` method; its
        # ``__self__`` is the pattern object, whose ``pattern`` is the
        # source.  Any shape other than exactly (``\n``, Whitespace, no
        # transition) keeps the rule.
        ordered = tables["instruction-args"]

        def _is_shadowed_newline(rule: tuple) -> bool:
            match, action, new_state = rule
            if action is not Whitespace or new_state is not None:
                return False
            pattern = getattr(getattr(match, "__self__", None), "pattern", None)
            return pattern == "\\n"

        tables["instruction-args"] = [rule for rule in ordered if not _is_shadowed_newline(rule)]
        lexer._tokens = tables  # pylint: disable=protected-access
    return lexer


def get_lexer() -> NasmLexer:
    """Return the shared NasmLexer, constructing it on first call.

    ``pygments.lexers.asm`` costs ~65 ms to import, so the import and the
    instance creation are deferred until a snippet is actually lexed:
    commands that never touch assembly text (``list``, ``export``,
    ``config``, the collections/name/tag groups, ...) skip that cost at
    every startup.  The instance is the rule-reordered lexer built by
    :func:`_reordered_nasm_lexer`.
    """
    global _lexer
    if _lexer is None:
        with _lexer_lock:
            if _lexer is None:  # double-checked: loser re-probes before returning
                _lexer = _reordered_nasm_lexer()
    return _lexer


def _regs(prefix: str, low: int, high: int) -> set[str]:
    """Register names *prefix*low…*prefix*high (e.g. ``x0``…``x30``)."""
    return {f"{prefix}{i}" for i in range(low, high + 1)}


# Combined register set for multi-architecture normalization, used by the
# tokenizer to replace any register token with the placeholder "REG", so
# register renaming does not affect similarity scoring.  The x86, ARM, MIPS
# and RISC-V tables are built from their numbered ranges plus named ones.
ALL_REGISTERS = (
    {
        "ah",
        "al",
        "ax",
        "bh",
        "bl",
        "bp",
        "bx",
        "ch",
        "cl",
        "cr0",
        "cr2",
        "cr3",
        "cr4",
        "cs",
        "cx",
        "dh",
        "di",
        "dl",
        "dr0",
        "dr1",
        "dr2",
        "dr3",
        "dr6",
        "dr7",
        "ds",
        "dx",
        "eax",
        "ebp",
        "ebx",
        "ecx",
        "edi",
        "edx",
        "eflags",
        "eip",
        "es",
        "esi",
        "esp",
        "fs",
        "gs",
        "rax",
        "rbp",
        "rbx",
        "rcx",
        "rdi",
        "rdx",
        "rip",
        "rsi",
        "rsp",
        "si",
        "sp",
        "ss",
    }
    | _regs("st", 0, 7)
    | _regs("xmm", 0, 7)
    | _regs("ymm", 0, 7)
    | _regs("r", 8, 15)
    | {f"r{i}{s}" for i in range(8, 16) for s in ("d", "w", "b")}
    # ARM: AArch32 + AArch64 general-purpose, NEON/FP
    | _regs("r", 0, 15)
    | _regs("x", 0, 30)
    | _regs("w", 0, 30)
    | _regs("d", 0, 15)
    | _regs("q", 0, 15)
    | _regs("s", 0, 15)
    | {"sp", "lr", "pc", "cpsr", "spsr", "fpscr", "xzr", "wzr"}
    # MIPS: numeric and ABI names, FP
    | _regs("$", 0, 31)
    | {
        "$zero",
        "$at",
        "$v0",
        "$v1",
        "$a0",
        "$a1",
        "$a2",
        "$a3",
        "$t0",
        "$t1",
        "$t2",
        "$t3",
        "$t4",
        "$t5",
        "$t6",
        "$t7",
        "$t8",
        "$t9",
        "$s0",
        "$s1",
        "$s2",
        "$s3",
        "$s4",
        "$s5",
        "$s6",
        "$s7",
        "$k0",
        "$k1",
        "$gp",
        "$sp",
        "$fp",
        "$ra",
        "$hi",
        "$lo",
    }
    | _regs("$f", 0, 31)
    # RISC-V: x-names and ABI names, FP
    | _regs("x", 0, 31)
    | _regs("f", 0, 31)
    | {
        "zero",
        "ra",
        "gp",
        "tp",
        "t0",
        "t1",
        "t2",
        "t3",
        "t4",
        "t5",
        "t6",
        "s0",
        "s1",
        "s2",
        "s3",
        "s4",
        "s5",
        "s6",
        "s7",
        "s8",
        "s9",
        "s10",
        "s11",
        "a0",
        "a1",
        "a2",
        "a3",
        "a4",
        "a5",
        "a6",
        "a7",
    }
    | _regs("ft", 0, 11)
    | _regs("fs", 0, 11)
    | _regs("fa", 0, 7)
)

#: Lower-cased memory-size qualifiers recognized during token normalization.
_MEM_SIZE_WORDS = frozenset(("dword", "word", "byte", "qword", "ptr"))

#: System, privileged, or uncommon instructions that are highly distinctive.
#: Shingles containing these get boosted weight during MinHash construction.
RARE_INSTRUCTIONS = {
    "CPUID",
    "RDTSC",
    "RDTSCP",
    "RDRAND",
    "RDSEED",
    "XGETBV",
    "VMCALL",
    "VMLAUNCH",
    "VMRESUME",
    "VMXOFF",
    "SYSENTER",
    "SYSEXIT",
    "SYSCALL",
    "SYSRET",
    "INT",
    "IRET",
    "IRETD",
    "IRETQ",
    "EMMS",
    "WBINVD",
    "INVLPG",
    "INVD",
    "SGDT",
    "LGDT",
    "SLDT",
    "LLDT",
    "LIDT",
    "SIDT",
    "STR",
    "LTR",
    "LMSW",
    "CLTS",
    "MONITOR",
    "MWAIT",
    "HLT",
    "RSM",
    "UD2",
    "RDMSR",
    "WRMSR",
    "RDPMC",
}

#: The most common x86 instructions. Shingles composed entirely of these
#: receive reduced weight (1x) to avoid drowning out distinctive patterns.
COMMON_INSTRUCTIONS = {
    "MOV",
    "PUSH",
    "POP",
    "NOP",
    "LEA",
    "ADD",
    "SUB",
    "XOR",
    "CMP",
    "AND",
    "OR",
    "NOT",
    "NEG",
    "JMP",
    "CALL",
    "RET",
    "RETN",
    "TEST",
    "INC",
    "DEC",
    "SHL",
    "SHR",
    "SAR",
    "SAL",
    "REG",
    "IMM",
    "MEM_SIZE",
    "LABEL",  # normalized placeholders
}

#: Branch / jump mnemonics used by CFG extraction to identify basic-block
#: boundaries (terminators).
BRANCH_INSTRUCTIONS = {
    "JMP",
    "JZ",
    "JNZ",
    "JE",
    "JNE",
    "JG",
    "JGE",
    "JL",
    "JLE",
    "JA",
    "JAE",
    "JB",
    "JBE",
    "JO",
    "JNO",
    "JS",
    "JNS",
    "JP",
    "JNP",
    "JCXZ",
    "JECXZ",
    "JRCXZ",
    "LOOP",
    "LOOPZ",
    "LOOPNZ",
    "LOOPE",
    "LOOPNE",
    "RET",
    "RETN",
    "RETF",
    "CALL",  # ends the block and adds a fallthrough-plus-target edge
}


# Token-type classification bits, cached per Pygments token type.  The
# tokenizer inner loops ask the same half-dozen prefix questions
# (``ttype in Comment``, ``ttype in Name.Register``, ...) for every token;
# each is a Python-level ``_TokenType.__contains__`` call (~200 ns).  Pygments
# types are interned singletons, so answering them once per type and caching
# the bitmask turns the per-token cost into one C-level dict lookup.
_TT_COMMENT = 1
_TT_REGISTER = 2  # in Name.Register
_TT_NUMBER = 4  # in Number
_TT_LABEL = 8  # in Name.Label
_TT_NAME = 16  # in Name
_TT_PUNCT = 32  # in Punctuation
_TT_TEXT = 64  # exactly Text
_TT_WS = 128  # in Text (NasmLexer yields Text.Whitespace for runs and newlines)

#: Bound on the cache so a caller-supplied lexer emitting synthetic token
#: types cannot grow it without limit.  NasmLexer emits a few dozen types.
_TYPE_FLAGS_MAX = 4096

#: The published snapshot of the classification cache.  Writers never mutate
#: it: they build a copy carrying one more entry and rebind the name, so every
#: reader holds a dict no one else can change.  A reader that looked the name
#: up before a publication keeps answering from the older snapshot, which is
#: a complete set of answers, never one being written.  The lookup on the hot
#: path is unchanged: one global load and one ``dict.get``.  See
#: :func:`_token_type_flags`.
_type_flags: dict[object, int] = {}

#: Serializes publication of a new :data:`_type_flags` snapshot.  The serve
#: process runs one handler thread per request and every request tokenizes, so
#: the miss path below runs on several threads at once, and the cap is a
#: check-then-act: measure the length, then insert.  Under the lock the two
#: steps cannot interleave, so the bound is exact and exactly one racer builds
#: any given type.  It is held for the copy and the rebind only, never across
#: the classification work, so concurrent tokenizing still overlaps.
_TYPE_FLAGS_LOCK = threading.Lock()


def _token_type_flags(ttype: object) -> int:
    """Return the cached classification bitmask for a token type."""
    global _type_flags
    # Read the name once: every thread shares the one snapshot it loaded, and
    # a publication mid-lookup cannot change the dict this lookup reads.
    cache = _type_flags
    flags = cache.get(ttype)
    if flags is None:
        flags = 0
        if ttype in Comment:
            flags |= _TT_COMMENT
        if ttype in Name.Register:
            flags |= _TT_REGISTER
        if ttype in Number:
            flags |= _TT_NUMBER
        if ttype in Name.Label:
            flags |= _TT_LABEL
        if ttype in Name:
            flags |= _TT_NAME
        if ttype in Punctuation:
            flags |= _TT_PUNCT
        if ttype == Text:
            flags |= _TT_TEXT
        if ttype in Text:
            flags |= _TT_WS
        with _TYPE_FLAGS_LOCK:
            # Re-probe the current snapshot: another thread may have published
            # this very type, and it is the current one whose length the bound
            # has to be measured against.
            current = _type_flags
            if ttype not in current and len(current) < _TYPE_FLAGS_MAX:
                _type_flags = {**current, ttype: flags}
    return flags


def normalize_unicode(text: str) -> str:
    """Return *text* in Unicode Normalization Form C.

    Snippet text reaches resembl from files, argv and JSON bodies, and the
    same grapheme can arrive in either composition.  A string literal spelled
    ``cafe\\u0301`` (NFD) and one spelled ``caf\\u00e9`` (NFC) are the same text
    to a reader, but they are different ``str`` values, so they lexed to
    different token streams, hashed to different checksums, and were stored as
    two snippets that no query can tell apart.  macOS is the common source: it
    hands back NFD filenames.

    NFC is the storage form because it composes, so ``"café"`` is 5 code
    points rather than 6, and it is what a user typing into a terminal
    produces.  NFKC/NFKD are deliberately not used: they fold compatibility
    characters, turning a superscript or a fullwidth digit into its ASCII
    equivalent, which changes the text rather than its spelling.

    Every path that lexes raw text (checksum, fingerprint, query) goes through
    here, so hashing and comparison always see the same form.
    """
    if text.startswith("\ufeff"):
        # A UTF-8 BOM decoded as text (every file/stdin reader here names
        # ``utf-8``, not ``utf-8-sig``) is not part of the snippet: it
        # survives NFC, so code stored from a BOM-carrying file starts
        # with U+FEFF a query without one does not, for one checksum.
        text = text.lstrip("\ufeff")
    if text.isascii():
        # Fast path: NFC is the identity on ASCII, and snippet lexing is the
        # import hot path.
        return text
    return unicodedata.normalize("NFC", text)


def string_normalize_lexed(tokens: Iterable[tuple[object, str]]) -> str:
    """Normalize a lexer token stream to a canonical string (no lexing).

    Shares the normalization logic between :func:`string_normalize` and the
    import hot path, which lexes each snippet once and derives both the
    checksum string and the tokens from the same stream.
    """
    return _lexed_pass(tokens, normalize=False, want_tokens=False, want_normalized=True)[1]


def string_normalize(code_snippet: str) -> str:
    """Return the canonical string for *code_snippet*.

    Comments are stripped, and each whitespace run collapses to one space,
    or to one newline when the run held a newline.  The result is the
    string :func:`string_checksum` hashes, so two snippets that differ
    only in comments or in blank runs share a checksum.
    """
    return string_normalize_lexed(get_lexer().get_tokens(normalize_unicode(code_snippet)))


def string_checksum(code_snippet: str) -> str:
    """Return the SHA256 hex digest of the normalized snippet.

    Normalization is :func:`string_normalize` (comments stripped,
    whitespace runs collapsed), applied to NFC text, so the digest is a
    function of the canonical string alone.
    """
    normalized_string = string_normalize(code_snippet)
    return hashlib.sha256(normalized_string.encode("utf-8", errors="surrogatepass")).hexdigest()


def _pre4_checksum_lexed(tokens: Iterable[tuple[object, str]]) -> str:
    """Pre-4.0.0 checksum from an already-lexed token stream (no re-lexing)."""
    parts: list[str] = []
    cache = _type_flags
    for ttype, value in tokens:
        flags = cache.get(ttype)
        if flags is None:
            flags = _token_type_flags(ttype)
            # Publication rebinds the global to a new dict; refresh the
            # local snapshot so later tokens of this (or a concurrently
            # published) type hit locally instead of re-entering the
            # miss path for the rest of this pass.
            cache = _type_flags
        if not flags & (_TT_COMMENT | _TT_TEXT):
            parts.append(value)
    normalized = " ".join(parts).strip()
    return hashlib.sha256(normalized.encode("utf-8", errors="surrogatepass")).hexdigest()


def string_checksum_pre_4(code_snippet: str) -> str:
    """The checksum resembl took before 4.0.0 collapsed whitespace in it.

    Every non-comment, non-text token, whitespace included as written, joined
    by one space.  Rows stored before 4.0.0 keep this key (4.0.0 migrated
    none), so a merge recognises it and re-keys the row.
    """
    return _pre4_checksum_lexed(get_lexer().get_tokens(normalize_unicode(code_snippet)))


def _lexed_pass(
    tokens: Iterable[tuple[object, str]],
    normalize: bool,
    want_tokens: bool,
    want_normalized: bool = False,
) -> tuple[list[str], str]:
    """Single pass over a lexer token stream producing tokens and/or a string.

    The import hot path needs both outputs from one stream; running the two
    public helpers separately iterated the tokens twice and re-classified
    every token type.  This is the one implementation both delegate to, so
    they can never disagree.
    """
    output_tokens: list[str] = []
    append = output_tokens.append
    normalized_parts: list[str] = []
    normalized_append = normalized_parts.append
    normalized_sep = ""  # pending separator before the next token
    # Local alias + inline miss path: the cache hits for every token after the
    # first of its type, so the per-token ``_token_type_flags`` call is pure
    # overhead (measured ~1.2x on the tokenize phase).
    cache = _type_flags
    for ttype, value in tokens:
        flags = cache.get(ttype)
        if flags is None:
            flags = _token_type_flags(ttype)
            # Publication rebinds the global to a new dict; refresh the
            # local snapshot so later tokens of this (or a concurrently
            # published) type hit locally instead of re-entering the
            # miss path for the rest of this pass.
            cache = _type_flags
        if flags & _TT_COMMENT:
            continue
        # One whitespace probe per token: both the checksum-string branch
        # below and the token-output skip ask it, and Text tokens are
        # ~47% of the stream, so re-probing re-scans every whitespace run
        # twice per snippet on the import hot path.  ``flags & _TT_WS`` is
        # already 0-or-truthy, so no ``bool()`` copy per token.
        is_whitespace = (flags & _TT_WS) and value.isspace()

        if want_normalized and (flags & _TT_TEXT) == 0:
            # Collapse whitespace: a checksum must not depend on how the
            # author spaced the operands (``mov eax,1`` vs ``mov  eax,  1``
            # tokenize and fingerprint identically but hashed differently
            # before, storing the same snippet twice).  Whitespace becomes
            # a pending separator — a newline stays a newline because it
            # lexes differently (``A\n0`` emits an Error token, ``A 0`` a
            # Number) — and a missing separator between adjacent tokens is
            # supplied, so every gap is exactly one separator.
            if is_whitespace:
                if "\n" in value:
                    normalized_sep = "\n"
                elif normalized_sep != "\n":
                    normalized_sep = " "
            else:
                if normalized_parts:
                    normalized_append(normalized_sep or " ")
                normalized_append(value)
                normalized_sep = ""

        if not want_tokens:
            continue

        # Text tokens are whitespace in NASM (~47% of all tokens): they never
        # survive the whitespace tail below, so skipping them here avoids
        # the ``lower()`` + register/mem-size probes every other token pays.
        if is_whitespace:
            continue

        # ``upper`` reuses the normalize branch's fold for the tail, or
        # ``None`` when no pre-fold was paid for.  That branch probes
        # ``lower = upper.translate(lower table)``, which equals the
        # direct lower fold (the tables are inverses on ASCII letters
        # and identities elsewhere), so a surviving token is translated
        # once at the tail instead of twice.
        upper: str | None = None
        if normalize:
            if flags & _TT_REGISTER:
                append("REG")
                continue
            # Number/label classes read only the flags, so they decide
            # before the fold below is built: a number or label token
            # never paid for a fold no branch would read.
            # The register and mem-size checks keep their relative order.
            # Punctuation skips the fold too: the tail drops every punct
            # token, and whether it could read as a register spelling --
            # some MIPS names carry ``$`` -- goes through the raw value,
            # not the fold.
            if flags & _TT_NUMBER:
                append("IMM")
                continue
            if flags & _TT_LABEL or (flags & _TT_NAME and value.endswith(":")):
                append("LABEL")
                continue
            if flags & _TT_PUNCT:
                continue
            # Pygments already classifies registers; the string check covers
            # register spellings the lexer misses.  Registers are ASCII; the
            # fold is ASCII-only, not ``casefold``: ``casefold`` maps a
            # non-ASCII spelling *into* the set (KELVIN SIGN U+212A -> "k",
            # LONG S U+017F -> "s"), so U+212A would read as the k register.
            upper = value.translate(_ASCII_UPPER_TABLE)
            lower = upper.translate(_ASCII_LOWER_TABLE)
            if lower in ALL_REGISTERS:
                append("REG")
                continue
            if lower in _MEM_SIZE_WORDS:
                append("MEM_SIZE")
                continue

        # Shared tail for both modes: normalization only rewrites the token
        # classes above; everything else passes through upper-cased.  The
        # fold is ASCII-only, not ``str.upper``: ``upper`` maps the long s
        # (U+017F) to S and the dotless i (U+0131) to I, so a token spelled
        # with either would read as an ASCII mnemonic it is not. A leading
        # ``isupper()`` would only decide between ``value`` and the folded
        # spelling — the same string, since the fold is the identity on an
        # all-uppercase value — so the extra scan was wasted.  The gate is
        # ``not value.isspace()`` rather than ``value.strip()``: the two
        # agree on every code point (``strip()`` is empty exactly when the
        # string is empty or all-whitespace), and ``isspace`` scans without
        # building the stripped copy the tail then discards.  The empty
        # string is not space, so it still needs the ``value`` conjunct.
        if not (flags & _TT_PUNCT) and value and not value.isspace():
            append(upper if upper is not None else value.translate(_ASCII_UPPER_TABLE))

    normalized = "".join(normalized_parts).strip() if want_normalized else ""
    return output_tokens, normalized


def code_tokenize_lexed(tokens: Iterable[tuple[object, str]], normalize: bool = True) -> list[str]:
    """Tokenize an already-lexed token stream (no re-lexing)."""
    return _lexed_pass(tokens, normalize, want_tokens=True)[0]


def code_tokenize_normalize_lexed(
    tokens: Iterable[tuple[object, str]], normalize: bool = True
) -> tuple[list[str], str]:
    """Return ``(tokens, normalized_string)`` from one pass over *tokens*.

    The import hot path needs both; deriving them from a single stream avoids
    a second full iteration and a second token-type classification pass.
    """
    return _lexed_pass(tokens, normalize, want_tokens=True, want_normalized=True)


def code_tokenize(code_snippet: str, normalize: bool = True) -> list[str]:
    """Return the tokens of *code_snippet*, lexed with the NASM lexer.

    With *normalize* (the default), registers become ``REG``, immediates
    become ``IMM``, labels become ``LABEL``, and memory sizes become
    ``MEM_SIZE``; the register table (:data:`ALL_REGISTERS`) spans x86,
    ARM/ARM64, MIPS, and RISC-V names.  With ``normalize=False`` the raw
    upper-cased token text is returned instead.  Register normalization is
    what lets two builds that differ only in register allocation share a
    fingerprint; it does not bridge different mnemonics or operands.
    """
    return code_tokenize_lexed(get_lexer().get_tokens(normalize_unicode(code_snippet)), normalize)


def _shingle_weight_tokens(tokens: Sequence[str]) -> int:
    """Return the insertion weight for a shingle given its token list.

    - **3** if the shingle contains at least one rare instruction.
    - **1** if every token in the shingle is a common instruction.
    - **2** otherwise (the default).

    A weight of ``w`` means the shingle is hashed as ``w`` *distinct*
    pseudo-elements (``base|0`` … ``base|w-1``), so it is ``w`` times as
    likely to be a per-position minimum, boosting its influence on the
    fingerprint.  Inserting the same bytes ``w`` times instead would be a
    no-op: ``MinHash.update`` keeps the per-position minimum.
    """
    # Explicit loops, not ``any``/``all`` generators (measured ~3x slower):
    # on real shingles a rare token is almost never present and the common
    # test usually fails on an early token, so each test short-circuits in
    # Python before building the C-level scan the set methods always run.
    # A rare token dominates wherever it sits, so returning 3 on the first
    # one found is exact; otherwise weight 1 needs every token common.
    for token in tokens:
        if token in RARE_INSTRUCTIONS:
            return 3
    for token in tokens:
        if token not in COMMON_INSTRUCTIONS:
            return 2
    return 1


def shingle_weight(shingle: str) -> int:
    """Return the insertion weight for a shingle (see ``_shingle_weight_tokens``)."""
    return _shingle_weight_tokens(shingle.split())


def score_hybrid(jaccard: float, levenshtein: float, jaccard_weight: float = 0.4) -> float:
    """Combine Jaccard (0-1) and Levenshtein (0-100) into a single 0-100 score.

    ``jaccard_weight`` controls the balance:
    - 0.0 = pure Levenshtein
    - 1.0 = pure Jaccard
    - 0.4 (default) = 40 % Jaccard + 60 % Levenshtein

    Raises:
        ValueError: If any input is non-finite or outside its domain.
    """

    # numpy scalars (``np.float64`` jaccard lanes, ``np.int64``
    # counts) are numbers the vector lanes here produce; accept
    # them by converting to Python ``float``/``int`` before the
    # domain checks, so a lane value never fails as a wrong type
    # while the identical Python float scores.  A numpy bool is
    # still refused like a Python bool.
    def _as_python_number(value: object) -> int | float | None:
        """Return *value* as a Python int/float, or None if not a number."""
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return value
        # Duck-typed numpy scalar check without importing numpy at
        # module scope (scoring stays import-light): a ``type`` from
        # the numpy package with an ``item`` method yielding a
        # Python scalar.
        module = type(value).__module__
        if module == "numpy" or module.startswith("numpy."):
            item = getattr(value, "item", None)
            if not callable(item):
                return None
            try:
                converted = item()
            except TypeError, ValueError:
                return None
            if isinstance(converted, bool) or not isinstance(converted, (int, float)):
                return None
            return converted
        return None

    converted_inputs: dict[str, int | float] = {}
    for label, value in (
        ("jaccard", jaccard),
        ("levenshtein", levenshtein),
        ("jaccard_weight", jaccard_weight),
    ):
        # bool is an int subclass (True==1): reject it explicitly, and
        # non-numeric types with ValueError (not TypeError from
        # math.isfinite), matching cfg_similarity and the server
        # float validator.
        number = _as_python_number(value)
        if number is None:
            raise ValueError(f"{label} must be a number, got {value!r}")
        converted_inputs[label] = number
    jaccard = converted_inputs["jaccard"]  # type: ignore[assignment]
    levenshtein = converted_inputs["levenshtein"]  # type: ignore[assignment]
    jaccard_weight = converted_inputs["jaccard_weight"]  # type: ignore[assignment]
    for label, value in (
        ("jaccard", jaccard),
        ("levenshtein", levenshtein),
        ("jaccard_weight", jaccard_weight),
    ):
        try:
            finite = math.isfinite(value)
        except OverflowError:
            # A huge int (``10**400``) overflows the float conversion inside
            # ``math.isfinite``; it is out of range, not finite-and-usable.
            finite = False
        if not finite:
            raise ValueError(f"{label} must be finite, got {value!r}")
    if not 0.0 <= jaccard <= 1.0:
        raise ValueError(f"jaccard must be in range, got {jaccard!r}")
    if not 0.0 <= levenshtein <= 100.0:
        raise ValueError(f"levenshtein must be in range, got {levenshtein!r}")
    if not 0.0 <= jaccard_weight <= 1.0:
        raise ValueError(f"jaccard_weight must be in range, got {jaccard_weight!r}")
    # Clamp to the documented [0, 100] range: at the perfect-match corner
    # the two terms can sum a hair past 100 in binary floating point
    # (w=0.0004: 100.00000000000001), which the JSON API, the CLI table and
    # the early-exit bound all promise never happens.  The clamp alone
    # cannot lift the symmetric miss a hair *under* (w=0.00011:
    # ``100*w + 100*(1-w)`` is 99.99999999999999, one ulp short), so the
    # exact endpoints snap: a perfect match (both inputs at their maxima,
    # any weight) is exactly the documented 100, and a zero match is
    # exactly 0.  ``-0.0`` compares equal to ``0.0`` here, so the snap
    # also keeps the signed-zero result positive.
    if jaccard == 1 and levenshtein == 100:
        return 100.0
    if jaccard == 0 and levenshtein == 0:
        return 0.0
    result = (jaccard * 100 * jaccard_weight) + (levenshtein * (1 - jaccard_weight))
    return min(100.0, max(0.0, result))


def cfg_extract(code: str) -> dict:
    """Extract a simplified control-flow graph from assembly code.

    Normalization: the input is run through :func:`normalize_unicode` (NFC)
    first, so a label defined as the NFC spelling and jumped to as the NFD
    spelling (or vice-versa) resolves to the same block.  Without this, the
    NFC/NFD mismatch drops the branch edge and skews every CFG-derived
    score, even though the text is the same to a reader.  Callers that
    already store NFC code (``snippet_prepare``) see no change.

    Parses line-by-line, splitting at labels and branch instructions to
    identify basic blocks.  Returns a dict with:

    - ``num_blocks``: number of basic blocks
    - ``num_edges``: number of control-flow edges
    - ``block_sizes``: list of instruction counts per block
    - ``adj``: adjacency list (block index → list of successor indices)
    """
    code = normalize_unicode(code)
    # ``line.strip()`` in the filter already empties whitespace-only lines; the
    # listcomp's own ``.strip()`` result is the stripped line the loop reads, so
    # reuse it instead of stripping twice (walrus keeps output byte-identical).
    lines = [s for line in code.splitlines() if (s := line.strip())]
    if not lines:
        return {"num_blocks": 0, "num_edges": 0, "block_sizes": [], "adj": {}}

    blocks: list[list[str]] = []  # each block is a list of instruction lines
    current_block: list[str] = []
    label_to_block: dict[str, int] = {}  # label name → block index

    for line in lines:
        # Strip comments.  NASM spells a line comment with either ';' or
        # '#', and NasmLexer recognizes both, so a '#' comment must be cut
        # here too: a commented-out '#foo:' line would otherwise be read as
        # a label and split the block, changing every CFG-derived score.
        # Earliest of the two comment markers, with the same -1 for
        # neither: the generator+min per line cost more than the two
        # finds they wrap.  The '#' search stops at the ';' when there
        # is one, since a '#' at or after it cannot be the earlier cut.
        semi = line.find(";")
        if semi < 0:
            cut = line.find("#")
        elif semi == 0:
            cut = 0
        else:
            hash_pos = line.find("#", 0, semi)
            cut = semi if hash_pos < 0 else hash_pos
        if cut >= 0:
            line = line[:cut].strip()
        if not line:
            continue

        # ``lines`` entries are already stripped (see above) and the comment
        # cut re-strips, so ``line`` never has leading whitespace here.
        stripped = line
        first_word = stripped.split(None, 1)[0] if stripped else ""
        # A NASM label is an identifier at the start of the line immediately
        # followed by ':'.  Checking the leading word alone keeps memory
        # operands with segment overrides (e.g. ``mov eax, [fs:0]``) from
        # being misread as labels and needlessly splitting the block.
        label_name, separator, _suffix = first_word.partition(":")
        if label_name and separator:
            remainder = stripped[len(label_name) + 1 :].strip()

            if current_block:
                blocks.append(current_block)
                current_block = []
            label_to_block[label_name] = len(blocks)
            if not remainder:
                continue
            stripped = remainder
            # The mnemonic probe below reads the remainder's first word,
            # not the label's: re-point ``first_word`` at it here instead
            # of re-splitting the line there (same word either way).
            first_word = remainder.split(None, 1)[0]

        current_block.append(stripped)

        # ASCII-fold only: ``str.upper`` maps the long s (U+017F) to S, so
        # U+017F in mnemonic would read as the JS mnemonic and split a block it never
        # terminated.  NASM mnemonics are ASCII.  ``stripped`` is non-empty
        # (checked above / label remainder), so ``first_word`` — already
        # computed for the label probe, re-pointed at the remainder when a
        # label was stripped — is the same first word ``split()`` returned
        # as ``words[0]`` without materializing the whole word list per line.
        mnemonic = first_word.translate(_ASCII_UPPER_TABLE)
        if mnemonic in BRANCH_INSTRUCTIONS:
            blocks.append(current_block)
            current_block = []

    if current_block:
        blocks.append(current_block)

    # A label whose basic block never materialized (e.g. the code ends with
    # ``label:`` and no instruction follows) maps one past the last block;
    # such targets are dropped so the graph never contains edges to
    # non-existent blocks or phantom edge counts.
    num_blocks = len(blocks)

    def _resolve(target: str) -> int | None:
        idx = label_to_block.get(target)
        if idx is None or idx >= num_blocks:
            return None
        return idx

    adj: dict[int, list[int]] = {i: [] for i in range(num_blocks)}
    # Hoisted verbatim: the return set rebuilt this literal per block, and
    # ``len(blocks)`` (``num_blocks``) is fixed for this second pass.
    _ret_mnemonics = {"RET", "RETN", "RETF"}
    for i, block in enumerate(blocks):
        last_line = block[-1]
        # Block lines are non-empty stripped lines, so the first word is
        # ``split(None, 1)[0]`` and the last word (the branch target) is
        # ``rsplit(None, 1)[-1]``; both equal the corresponding ``split()``
        # entries without materializing every word of the line.  A split
        # word carries no whitespace, so the old ``.strip()`` on it was a
        # no-op.  The target is read only on branch lines that carry one.
        parts = last_line.split(None, 1)
        mnemonic = parts[0].translate(_ASCII_UPPER_TABLE)

        if mnemonic in _ret_mnemonics:
            pass
        elif mnemonic == "JMP":
            # The last word is read only here and in the conditional-branch
            # arm, so a RET or fallthrough block never pays the ``rsplit``
            # whose result its arm discards.
            if len(parts) > 1:
                target_word = last_line.rsplit(None, 1)[-1]
                target_block = _resolve(target_word)
                if target_block is not None:
                    adj[i].append(target_block)
            # No fallthrough for unconditional jumps
        elif mnemonic in BRANCH_INSTRUCTIONS:
            if i + 1 < num_blocks:
                adj[i].append(i + 1)
            if len(parts) > 1:
                target_word = last_line.rsplit(None, 1)[-1]
                target_block = _resolve(target_word)
                # A branch to the fallthrough block is the same edge, not a
                # second one: recording both inflated ``num_edges`` (and
                # skewed ``cfg_similarity``'s edge ratio) for ``jz foo``
                # where ``foo:`` follows immediately.
                if target_block is not None and target_block not in adj[i]:
                    adj[i].append(target_block)
        elif i + 1 < num_blocks:
            adj[i].append(i + 1)

    num_edges = sum(map(len, adj.values()))
    block_sizes = [len(b) for b in blocks]

    return {
        "num_blocks": num_blocks,
        "num_edges": num_edges,
        "block_sizes": block_sizes,
        "adj": adj,
    }


def _min_max_ratio(a: int, b: int) -> float:
    """Return ``min(a, b) / max(a, b)`` with the zero cases named.

    Both zero is a perfect match (1.0); exactly one zero is no match (0.0).
    """
    if a == 0 and b == 0:
        return 1.0
    if a == 0 or b == 0:
        return 0.0
    return min(a, b) / max(a, b)


def cfg_similarity(cfg1: dict, cfg2: dict) -> float:
    """Compute structural similarity between two CFGs (0.0-1.0).

    Combines three sub-metrics with equal weight:

    1. **Block-count ratio** - min/max of block counts.
    2. **Edge-count ratio** - min/max of edge counts.
    3. **Block-size histogram cosine similarity** - how similar the
       distribution of instructions per block is.
    """

    def _cfg_int(value: object) -> int | None:
        """Return *value* as a Python int, or None if not an integer.

        numpy integer scalars (``np.int64`` counts from a vector
        lane) are integers here too; a numpy bool, a float, or any
        other type is not.  Duck-typed via the type's module so
        scoring stays import-light (see ``score_hybrid``).
        """
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        module = type(value).__module__
        if module == "numpy" or module.startswith("numpy."):
            item = getattr(value, "item", None)
            if not callable(item):
                return None
            try:
                converted = item()
            except TypeError, ValueError:
                return None
            if isinstance(converted, bool) or not isinstance(converted, int):
                return None
            return converted
        return None

    b1_raw, b2_raw = cfg1["num_blocks"], cfg2["num_blocks"]
    e1_raw, e2_raw = cfg1["num_edges"], cfg2["num_edges"]
    converted_counts: list[int] = []
    for label, count in (
        ("num_blocks", b1_raw),
        ("num_blocks", b2_raw),
        ("num_edges", e1_raw),
        ("num_edges", e2_raw),
    ):
        number = _cfg_int(count)
        if number is None:
            raise ValueError(f"{label} must be a non-negative integer, got {count!r}")
        if number < 0:
            raise ValueError(f"{label} must be non-negative, got {count!r}")
        converted_counts.append(number)
    b1 = converted_counts[0]
    b2 = converted_counts[1]
    e1 = converted_counts[2]
    e2 = converted_counts[3]

    if b1 == 0 and b2 == 0:
        return 1.0  # Both empty
    if b1 == 0 or b2 == 0:
        return 0.0  # One is empty

    block_ratio = _min_max_ratio(b1, b2)
    edge_ratio = _min_max_ratio(e1, e2)

    # Sub-metric 3: block-size histogram cosine similarity.  Counts are kept
    # in dicts keyed by block size rather than a dense list indexed by size:
    # a dense histogram allocates ``max(block_sizes) + 1`` slots, so one
    # large block (a long straight-line basic block) made the allocation
    # proportional to the block length, and a negative size — impossible
    # from :func:`cfg_extract`, possible in a hand-built CFG dict — wrapped
    # around and aliased another bucket instead of being rejected.
    sizes1 = cfg1["block_sizes"]
    sizes2 = cfg2["block_sizes"]
    # Validate and histogram in one pass per list, in the same order the
    # separate validation loop scanned them (every ``sizes1`` entry before
    # any ``sizes2`` entry), so the first corrupt size raises the same
    # error; the concatenated ``(*sizes1, *sizes2)`` tuple copy and the
    # second walk over both lists are gone, with the same histograms.
    hist1 = {}
    for size in sizes1:
        number = _cfg_int(size)
        if number is None:
            raise ValueError(f"block sizes must be non-negative integers, got {size!r}")
        if number < 0:
            raise ValueError(f"block sizes must be non-negative, got {size!r}")
        hist1[number] = hist1.get(number, 0) + 1
    hist2 = {}
    for size in sizes2:
        number = _cfg_int(size)
        if number is None:
            raise ValueError(f"block sizes must be non-negative integers, got {size!r}")
        if number < 0:
            raise ValueError(f"block sizes must be non-negative, got {size!r}")
        hist2[number] = hist2.get(number, 0) + 1

    dot = sum(count * hist2[size] for size, count in hist1.items() if size in hist2)
    # Integer exact subtotal (counts are Python ints); float conversion
    # happens once in sqrt.  ``a * a`` on ints never overflows the way a
    # fixed-width int would, and for num_blocks in the millions the float
    # conversion is exact well past 2**53 counts.
    sq1 = sum(a * a for a in hist1.values())
    sq2 = sum(b * b for b in hist2.values())
    mag1 = math.sqrt(sq1)
    mag2 = math.sqrt(sq2)

    # Clamp: float rounding can push the ratio a hair past 1.0
    # (e.g. dot/(sqrt(S)**2) == 1.0000000000000002 for S=3), which
    # would put the result above the documented [0, 1] range.
    cosine_sim = 0.0 if sq1 == 0 or sq2 == 0 else min(1.0, max(0.0, dot / (mag1 * mag2)))

    return min(1.0, max(0.0, (block_ratio + edge_ratio + cosine_sim) / 3.0))


def minhash_new(num_perm: int = NUM_PERMUTATIONS) -> MinHash:
    """Return a fresh all-max MinHash without regenerating permutations.

    Materializing a MinHash draws the permutation arrays from a numpy random
    stream on every call (~260 µs at 128 perms — most of the import
    worker's CPU).  Cloning a cached template (explicit copies of the shape
    and permutation arrays; see below) avoids that draw and yields identical
    permutations (seed :data:`MINHASH_SEED`), so fingerprints are
    byte-for-byte the same.
    """
    from .minhash import MinHash

    if isinstance(num_perm, bool) or not isinstance(num_perm, int):
        raise ValueError(f"num_perm must be an integer, got {num_perm!r}")
    if not 2 <= num_perm <= MAX_NUM_PERM:
        raise ValueError(f"num_perm must be between 2 and {MAX_NUM_PERM}, got {num_perm!r}")
    template = _MINHASH_TEMPLATES.get(num_perm)
    if template is None:
        # Double-checked: re-probe inside the lock so exactly one racer
        # constructs and publishes the template (see the lock's comment).
        with _MINHASH_TEMPLATES_LOCK:
            template = _MINHASH_TEMPLATES.get(num_perm)
            if template is None:
                template = MinHash(num_perm=num_perm, seed=MINHASH_SEED)
                # Materialize the permutation table on the template before
                # it is cached.  ``MinHash.permutations`` is lazy, so a clone
                # that inherited ``_permutations = None`` regenerated the
                # table on its first update (~290 µs) — exactly the cost this
                # template exists to avoid, making the cache a no-op.  Reading
                # the property here means every clone copies the ready
                # arrays instead (~10 µs per fingerprint, ~30x faster).
                _ = template.permutations
                # Evict the oldest entry (dicts keep insertion order) before
                # inserting, so the cache stays at ``_MINHASH_TEMPLATES_MAX``
                # entries whatever permutation counts a caller cycles through.
                if len(_MINHASH_TEMPLATES) >= _MINHASH_TEMPLATES_MAX:
                    del _MINHASH_TEMPLATES[next(iter(_MINHASH_TEMPLATES))]
                _MINHASH_TEMPLATES[num_perm] = template
    # Explicit copy of the two numpy arrays deepcopy manages: ~2x faster
    # than copy.deepcopy (which walks the object graph, memo dict and
    # __reduce__ machinery per clone) and identical result — the template
    # holds only seed/num_perm/hashvalues/permutations, all covered below.
    # ``hashvalues`` is copied (update mutates it); the permutation arrays
    # are read-only in update, but copied anyway so a caller mutating them
    # cannot corrupt the shared template.
    # Clone via ``__new__`` without ``__init__``: the wrapped constructor
    # would re-seed and re-draw state, and eagerly materialising the lazy
    # permutation table via ``__init__``-triggered paths would defeat the
    # cache's purpose.  Populating the four fields directly reproduces
    # exactly the template's state.
    clone = MinHash.__new__(MinHash)
    clone.seed = template.seed
    clone.num_perm = template.num_perm
    clone.hashvalues = template.hashvalues.copy()
    pa, pb = template.permutations
    clone._permutations = (pa.copy(), pb.copy())  # pylint: disable=protected-access
    # ``__init__`` sets this lock; a clone built via ``__new__`` needs its
    # own so the lazy-build guard in ``permutations`` never reads a
    # missing attribute (clones start materialized, so it stays uncontended).
    clone._lock = threading.Lock()  # pylint: disable=protected-access
    return clone


def minhash_num_perm(data: bytes) -> int:
    """Return the permutation count encoded in a packed fingerprint header.

    Validates the header (magic, 4-byte count in range) and raises
    ``ValueError`` on malformed input — callers that unpack untrusted blobs
    (legacy databases, ``merge`` sources, corrupted files) must never see raw
    ``struct.error`` or pathological counts.
    """
    if len(data) < 8:
        raise ValueError("Corrupt MinHash payload: shorter than the 8-byte header.")
    if not data.startswith(MINHASH_MAGIC):
        raise ValueError("Corrupt MinHash payload: missing RMLH magic (unsupported format).")
    # ``unpack_from`` reads the header in place: slicing ``data[4:8]``
    # copied 4 bytes on every call, and this validation runs once per
    # fingerprint in index builds and candidate scoring.
    num_perm = struct.unpack_from(">I", data, 4)[0]
    if num_perm < 2 or num_perm > MAX_NUM_PERM:
        raise ValueError(f"Corrupt MinHash payload: implausible permutation count {num_perm}.")
    expected = 8 + 4 * num_perm
    if len(data) != expected:
        raise ValueError(f"Corrupt MinHash payload: expected {expected} bytes, got {len(data)}.")
    return num_perm


def minhash_pack(m: MinHash) -> bytes:
    """Serialize a MinHash into a compact, self-describing byte string.

    The format is ``MINHASH_MAGIC`` + big-endian uint32 ``num_perm`` +
    ``num_perm`` big-endian uint32 hash values (520 bytes for the default
    128 permutations — several times smaller than a pickle).

    Raises ``ValueError`` for a permutation count outside the range
    :func:`minhash_num_perm` accepts (2..``MAX_NUM_PERM``): ``MinHash``
    itself accepts 1..2**32 for datasketch parity, but emitting a blob
    its own reader rejects as implausible would leave the producer and
    consumer disagreeing about what is storable.  Also raises for a
    hash value outside uint32 range: the constructor rejects those,
    but a mutated ``hashvalues`` array or a hand-built
    ``__setstate__`` state can still carry one, and ``astype``
    would silently truncate it (``2**32`` packs as ``0``, ``-1`` as
    ``2**32 - 1``), making two distinct fingerprints compare equal
    once stored.
    """
    digest = m.digest()
    num_perm = len(digest)
    if not 2 <= num_perm <= MAX_NUM_PERM:
        raise ValueError(f"Corrupt MinHash payload: implausible permutation count {num_perm}.")
    # ``astype(">u4").tobytes()`` emits the whole uint32 array in one C pass;
    # the equivalent ``struct.pack`` with 129 separate arguments measured ~8x
    # slower.  Validate the uint32 range before that cast: ``astype``
    # alone wraps (``2**32`` -> ``0``, ``-1`` -> ``2**32 - 1``) and
    # truncates fractions.  Unsigned lanes at or below the max pack
    # exactly; a signed or float array mutated in place is refused
    # unless every lane is already a whole uint32 value.
    if digest.dtype.kind == "f":
        raise ValueError("Corrupt MinHash payload: hash value outside uint32 range.")
    if digest.size:
        high = int(digest.max(initial=0))
        low = int(digest.min(initial=0))
        if high > 0xFFFFFFFF or low < 0:
            raise ValueError("Corrupt MinHash payload: hash value outside uint32 range.")
        if digest.dtype.kind == "f" or not float(high).is_integer():
            raise ValueError("Corrupt MinHash payload: hash value outside uint32 range.")
    return MINHASH_MAGIC + struct.pack(">I", num_perm) + digest.astype(">u4").tobytes()


def minhash_unpack(data: bytes) -> MinHash:
    """Deserialize a MinHash stored with :func:`minhash_pack`.

    Malformed payloads raise ``ValueError`` (never low-level ``struct``
    errors).  Blobs without the ``RMLH`` magic — including legacy pickled
    fingerprints from very old databases — raise ``ValueError`` as well:
    deserializing them would execute attacker-controlled pickle code (a
    hostile ``merge`` source or a planted cache file becomes remote code
    execution).  Legacy rows self-heal instead: the version-stamp check
    routes old databases through :func:`db_reindex`, which recomputes every
    fingerprint from its snippet's code.
    """
    if not data.startswith(MINHASH_MAGIC):
        raise ValueError("Corrupt MinHash payload: missing RMLH magic (unsupported format).")
    from .minhash import MinHash

    num_perm = minhash_num_perm(data)
    values = struct.unpack(f">{num_perm}I", data[8 : 8 + 4 * num_perm])
    return MinHash(num_perm=num_perm, seed=MINHASH_SEED, hashvalues=list(values))


def require_same_num_perm(num_perm_a: int, num_perm_b: int) -> None:
    """Raise the shared mismatch error when two blobs disagree on num_perm.

    datasketch's ``MinHash.jaccard`` rejects differently-sized fingerprints;
    every Jaccard path here (scalar, batched, sampled) raises this exact
    error for the same condition, so the message lives in one place.
    """
    if num_perm_a != num_perm_b:
        raise ValueError(
            "Cannot compute Jaccard for MinHash blobs with different "
            f"permutation counts ({num_perm_a} vs {num_perm_b})."
        )


def minhash_jaccard(packed_a: bytes, packed_b: bytes) -> float:
    """Jaccard similarity of two stored MinHash byte blobs (0.0-1.0).

    Fast path: when the first blob uses the compact packed format, similarity
    is computed directly from the uint32 arrays, bypassing the ``MinHash``
    constructor — which dominates the cost when scoring thousands of
    candidates (the constructor is ~300 µs per object).  When only the
    second blob is packed, the first is unpacked and compared against it
    directly.  When neither is packed, both are unpacked.  Blobs in any
    other format raise ``ValueError`` (they are never deserialized — see
    :func:`minhash_unpack`).

    The metric matches :meth:`datasketch.MinHash.jaccard` exactly: the
    fraction of positions whose hash values are equal (element-wise), not a
    set intersection — the two differ on degenerate fingerprints where hash
    values repeat (e.g. short or empty snippets).
    """
    if not (packed_a.startswith(MINHASH_MAGIC) and packed_b.startswith(MINHASH_MAGIC)):
        return minhash_unpack(packed_a).jaccard(minhash_unpack(packed_b))
    num_perm_a = minhash_num_perm(packed_a)
    # Byte-identical blobs are exact matches — a single C-level memcmp that
    # is ~100x faster than the element-wise loop.  This is the common
    # self-match / exact-duplicate case in candidate scoring.
    if packed_a == packed_b:
        return 1.0
    # The two blobs may encode different permutation counts; reject the
    # mismatch the same way datasketch's MinHash.jaccard does.
    require_same_num_perm(num_perm_a, minhash_num_perm(packed_b))
    a = struct.unpack(f">{num_perm_a}I", packed_a[8 : 8 + 4 * num_perm_a])
    b = struct.unpack(f">{num_perm_a}I", packed_b[8 : 8 + 4 * num_perm_a])
    # ``map(operator.eq, ...)`` iterates with C-level callbacks instead of a
    # Python ``for``/generator — ~1.6x faster over 128 hash values.
    return float(sum(map(operator.eq, a, b, strict=True)) / num_perm_a)


def minhash_jaccard_batch(
    query_packed: bytes, packed_list: Sequence[bytes], chunk_size: int = 50_000
) -> list[float]:
    """Jaccard of one packed fingerprint against many, vectorized with numpy.

    Every blob (query and candidates) must use the compact packed format;
    a blob in any other format raises ``ValueError`` (blobs are never
    deserialized — see :func:`minhash_unpack`).  The vectorized pass loads
    each candidate's uint32 hash values with ``numpy.frombuffer`` (no
    per-blob ``struct.unpack`` Python loops) and compares the whole
    ``(N, num_perm)`` array against the query row in one C-level pass —
    measured ~7x faster than the per-blob path at 10k candidates.  Results
    are bit-for-bit identical to repeated :func:`minhash_jaccard` calls:
    both compute the equality count as an integer and divide it by
    ``num_perm``, a float64 int/int division that is correctly rounded in
    either path.  Candidates are processed in chunks to bound peak memory.

    Raises ``ValueError`` when the query or a candidate is malformed, when
    a candidate uses a different permutation count than the query —
    matching :func:`minhash_jaccard` — or when *chunk_size* is not a
    positive integer.  A ``bool`` would otherwise be read as 1 (``True``
    chunks one candidate at a time) and a float would leak a bare
    ``TypeError`` from ``range`` — the same wrong-type rejection
    ``MinHash.num_perm`` applies.
    """
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size < 1:
        raise ValueError(f"chunk_size must be at least 1, got {chunk_size!r}")
    if not packed_list:
        return []
    # Either side not being in the compact format rules out the vectorized
    # pass: hand every pair to the scalar path, which handles those blobs
    # (or reports the precise error) per pair.  This scan is fused with the
    # per-chunk validation below: every chunk is checked before it is
    # joined, so a non-packed blob anywhere still falls back to the scalar
    # path for the whole list (no result is returned from a partial scan),
    # but a well-formed list no longer pays a second full pass over every
    # candidate just to re-ask the magic question.
    if not query_packed.startswith(MINHASH_MAGIC):
        return [minhash_jaccard(query_packed, p) for p in packed_list]
    num_perm = minhash_num_perm(query_packed)

    import numpy as np

    query_values = np.frombuffer(query_packed[8 : 8 + 4 * num_perm], dtype=">u4")
    results: list[float] = []
    expected_len = 8 + 4 * num_perm
    # Hoisted header bytes: slicing ``query_packed[4:8]`` per candidate
    # rebuilt the same 4-byte object tens of thousands of times per find.
    query_header = query_packed[4:8]
    for start in range(0, len(packed_list), chunk_size):
        chunk = packed_list[start : start + chunk_size]
        # Check length and encoded count before trusting the payload.
        # A mismatched or corrupt blob falls back to the full header parse
        # and raises the precise error.  (A blob with a matching claimed
        # count but a wrong length used to slip past validation and break
        # the reshape below; rejecting it here also closes that path.)
        for p in chunk:
            if not p.startswith(MINHASH_MAGIC):
                # Not packed: the whole list goes through the scalar path,
                # which reports the precise per-pair error (or handles a
                # legacy blob).  Results already computed for earlier
                # chunks are discarded, exactly as the up-front scan did.
                return [minhash_jaccard(query_packed, q) for q in packed_list]
            if len(p) != expected_len or not p.startswith(query_header, 4):
                require_same_num_perm(num_perm, minhash_num_perm(p))
        # Join the whole blobs and drop the 8-byte header per row with one
        # strided view: ``b"".join`` still takes its pre-sized fast path
        # (over a generator the same join measured ~2x slower, and this
        # copy dominates a 10k-candidate find's scoring pass), but the
        # per-blob ``p[8:]`` slice copies are gone — one copy instead of
        # two.  Validation above guarantees every blob is
        # ``8 + 4 * num_perm`` bytes with the query's count, so the
        # reshaped header column is exactly the bytes the slices dropped.
        values = np.frombuffer(b"".join(chunk), dtype=">u4").reshape(len(chunk), num_perm + 2)[
            :, 2:
        ]
        # Count in int64 (exact for num_perm <= 4096) and divide in float64,
        # matching the scalar ``int/int`` division bit-for-bit.  ``.mean()``
        # on bool uses a float64 pairwise sum in most numpy builds, but the
        # explicit count makes the exactness structural rather than
        # build-dependent.
        eq_counts = (values == query_values[None, :]).sum(axis=1, dtype=np.int64)
        results.extend((eq_counts / num_perm).tolist())
    return results


def minhash_ensure_packed(data: bytes) -> bytes:
    """Return *data* in the compact packed format, validating its header.

    Blobs without the ``RMLH`` magic raise ``ValueError`` (they are never
    deserialized — see :func:`minhash_unpack`).  Callers treat that as
    "corrupt fingerprint" and heal it by recomputing from the snippet's
    code.
    """
    if data.startswith(MINHASH_MAGIC):
        # Validate rather than trust: blobs from merged databases or legacy
        # files may be corrupt, and every downstream use (banding, Jaccard,
        # the query path) assumes a well-formed header.
        minhash_num_perm(data)
        return data
    return minhash_pack(minhash_unpack(data))


def minhash_from_tokens(
    tokens: list[str], ngram_size: int = 3, num_perm: int = NUM_PERMUTATIONS
) -> MinHash:
    """Build a MinHash from an already-tokenized snippet.

    Shares the shingling/weighting logic with :func:`code_create_minhash`
    (the import hot path tokenizes once and reuses the tokens here).
    Shingles are deduplicated as token tuples — no per-shingle string join —
    and the weight check runs directly on the tokens instead of re-splitting
    the joined string.

    ``ngram_size`` below 1 raises ``ValueError``: every window would be
    the empty tuple, so every snippet would fingerprint identically and
    match every other one without any error — the degenerate shape the
    config and request bounds refuse at their own layers, enforced here
    too so no caller can reach it unchecked.  A non-integer size is
    refused the same way: ``True`` would silently fingerprint at
    1-grams and a float would leak a bare ``TypeError`` from ``range``.
    """
    if isinstance(ngram_size, bool) or not isinstance(ngram_size, int) or ngram_size < 1:
        raise ValueError("ngram_size must be at least 1")
    m = minhash_new(num_perm)
    if not tokens:
        return m
    if len(tokens) < ngram_size:
        m.update(" ".join(tokens).encode("utf8", errors="surrogatepass"))
        return m
    # ``zip`` over the offset slices builds the same shingle set without
    # per-window index arithmetic and tuple slicing: measured ~2x faster
    # at ngram_size=5 on a 5k-token snippet (the range loop allocates a
    # slice copy per window).  ``len(tokens) >= ngram_size`` here, so the
    # slices are non-empty and zip yields at least one shingle.
    shingles: set[tuple[str, ...]] = set(
        zip(*[tokens[i:] for i in range(ngram_size)], strict=False)
    )
    # Weighted insertion: a weight-w shingle contributes w *distinct*
    # pseudo-elements, so its hash values are w times as likely to be the
    # per-position minimum — the documented "boost" for rare instructions.
    # (Repeatedly hashing the *same* bytes would be a no-op: datasketch's
    # update takes the per-position min, which is unchanged by duplicates.)
    inputs: list[bytes] = []
    for shingle_tokens in shingles:
        base = " ".join(shingle_tokens).encode("utf8", errors="surrogatepass")
        weight = _shingle_weight_tokens(shingle_tokens)
        if weight <= 1:
            inputs.append(base)
        # ``_shingle_weight_tokens`` returns only 1, 2 or 3, so the
        # weight-2/3 suffixes are the two/three constant byte strings
        # below: building them once replaces a ``str(k).encode`` and a
        # ``b"|"`` concatenation per weighted shingle with the same
        # bytes (``base + b"|0"`` is ``base + b"|" + b"0"`` verbatim).
        elif weight == 2:
            inputs.extend((base + b"|0", base + b"|1"))
        else:
            inputs.extend((base + b"|0", base + b"|1", base + b"|2"))
    m.update_batch(inputs)
    return m


def code_create_minhash(
    code_snippet: str,
    normalize: bool = True,
    ngram_size: int = 3,
    num_perm: int = NUM_PERMUTATIONS,
) -> MinHash:
    """Return a MinHash object representing the given code snippet.

    Uses configurable n-gram shingling to preserve token ordering so that
    structurally different snippets produce distinct fingerprints.
    """
    return minhash_from_tokens(code_tokenize(code_snippet, normalize), ngram_size, num_perm)


def code_create_minhash_batch(
    snippets: list[str],
    normalize: bool = True,
    ngram_size: int = 3,
    num_perm: int = NUM_PERMUTATIONS,
) -> list[MinHash]:
    """Create MinHash objects for multiple code snippets in batch.

    Fingerprints each snippet in a tight loop, so the per-snippet overhead
    stays in one function's locals and only one snippet's tokens are resident
    at a time.  Produces exactly the same fingerprints as
    :func:`code_create_minhash` (including weighted shingling) so that
    ``reindex`` never changes existing similarity scores.
    """
    results: list[MinHash] = []
    for code_snippet in snippets:
        tokens = code_tokenize(code_snippet, normalize)
        results.append(minhash_from_tokens(tokens, ngram_size, num_perm))
    return results
