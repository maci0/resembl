"""Vector-lane parity on the committed corpus (pins the exact contract).

``resembl`` ships two lane forms whose outputs are contractually exact:
the NumPy-vectorized batch Jaccard (``minhash_jaccard_batch``) and the
object Jaccard (``MinHash.jaccard``) must agree bit-for-bit with the
scalar packed path (``minhash_jaccard``), ``MinHash.update_batch``
must fold lanes identically to repeated scalar ``update``, LSH band
keys (``band_buckets``) must slice the lanes exactly, the quadrature
lanes behind the banding search (``optimal_param`` /
``banding_params``) must pick the same first-minimum ``(b, r)`` as an
independent scalar ``math.fsum`` reference over the cached nodes --
including the subnormal-weight scaling and the near-tie flip -- and
worker-band sizing must cap at the CPUs this process may run on
(affinity), never the machine-wide count, over the real corpus
length, the CFG similarity lanes must keep the scalar
``(block + edge + cosine) / 3`` rounding bit-for-bit on corpus CFGs,
and the pairwise average-similarity lanes must land on the
exact rational
mean, the ``--no-normalization`` (raw-token) find lanes must land
on the same bits as scalar ``minhash_jaccard`` over raw-token
fingerprints, and the pooled ``db_reindex`` bands (``jobs > 1``,
through a counting inline executor) must write byte-identical blobs
to the one-thread sequential recomputation, with every batch
submitted exactly once in row order (destinations pre-filled with
noise, so an unwritten row shows); at the in-flight cap the same
bands must still apply in submission order when the pool finishes
them newest-first, as the completion-order pin below drives real
corpus rows through a reverse-completion pool -- the inline
executor completes every band at submit time in order, so it cannot
grade completion-order application at the cap.  The
synthetic tests pin those equalities on generated blobs; this file pins
them on the real ``.asm`` corpus in this directory, so a lane-order or
reduction change that only surfaces on real token streams (rare
instructions weighted into the largest file, functions long enough to
cross ``update_batch`` passes, and the shortest files falling below
the shingle width) fails here.  The corpus carries no duplicated
texts and no empty-token file -- every file tokenizes to at least
two tokens and all 689 fingerprints are distinct -- so duplicate-code
and empty-code shapes are pinned synthetically elsewhere, not here.

Float lanes are compared as raw float64 bits (``struct.pack(">d", ...)``),
not ``==``: ``0.0 == -0.0`` hides a signed-zero lane, which the exact
contract forbids.  (A Jaccard count over positive ``num_perm`` cannot
produce ``-0.0`` today, so the bit compare pins exactness rather than
catching a sign flip; the non-vacuity asserts below are what stop a
collapsed corpus from passing on identical sentinel blobs.)  Digest
lanes are compared element-wise as integers, not through a reducing
checksum that could hide differing lanes.
"""

import concurrent.futures
import hashlib
import json
import math
import os
import tempfile
import threading
import unittest
from fractions import Fraction
from struct import Struct
from unittest.mock import patch

from resembl import core as core_module
from resembl.core import (
    _find_candidate_jaccards,
    _find_candidate_raw_jaccards,
    _hybrid_upper_bound,
    _reindex_prepare,
    code_create_minhash,
    code_tokenize,
    db_reindex,
    snippet_add_batch,
    snippet_find_matches,
    snippet_prepare,
)
from resembl.lsh import band_buckets, banding_params
from resembl.minhash import _BATCH_PASS, MinHash, optimal_param
from resembl.models import (
    Snippet,
    minhash_jaccard,
    minhash_jaccard_batch,
    minhash_num_perm,
    minhash_pack,
    minhash_unpack,
)
from resembl.scoring import (
    MINHASH_SEED,
    _shingle_weight_tokens,
    cfg_extract,
    cfg_similarity,
    code_create_minhash_batch,
    minhash_from_tokens,
    minhash_new,
    score_hybrid,
)

_TEST_DATA = os.path.dirname(__file__)

#: Corpus contents are treated as fixed for a run, so the directory scan
#: is kept -- but the pin digest and token counts are never cached.  A
#: cache keyed on ``(size, mtime_ns)`` still answers from a predecessor
#: corpus after a same-size rewrite whose mtime was restored (or never
#: moved at coarse timestamp resolution): the stamp matches, so the
#: old digest passes the pin over changed bytes and the verdict names
#: the pinned corpus while timing a different one.  Hashing the pinned
#: corpus (689 files, ~660 KB) and rebuilding a token count from the
#: bytes just read costs little beside the fingerprinting these tests
#: already do, and decides over the bytes actually read.
_CORPUS_FILES: list[str] | None = None

#: ASCII-only fold for extension matching, mirroring the import path
#: (``resembl.cli``): ``casefold`` maps the long s (U+017F) to ``s``,
#: so ``FOO.A<long-s>M`` would pass as a snippet extension under
#: ``casefold`` but is not one the import loads.
_ASCII_LOWER_TABLE = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")

#: Corpus texts keyed by name and stat stamp, read once per file version.
#: Nine tests each re-read the same strided picks (172 reads of a few
#: hundred files whose bytes are pinned before any use); a read is
#: ~2000x cheaper than the fingerprint built from it, so caching text
#: alone buys nothing -- it exists so the named caches below can key on
#: the file identity instead of re-deriving it from the text on every
#: hit.  Entries validate by re-taking the stamp after the read (see
#: ``_read``), exactly as ``_BLOBS`` entries do.
_TEXTS: dict[str, tuple[tuple[int, int], str]] = {}

#: Packed fingerprints keyed by ``(name, stat stamp, normalize,
#: ngram_size, num_perm)``.  The strided picks overlap across tests
#: (the twelve ``files[::61]`` files are fingerprinted at 128 in four
#: tests, at 97/100/raw in others, and the reindex shapes re-derive
#: the same five codes under two shapes), so a fresh
#: ``code_create_minhash`` + ``minhash_pack`` per test re-lexes and
#: re-folds ~200 fingerprints whose inputs cannot change under the
#: pinned digest.  Keying on the stat stamp (same discipline as
#: ``_TEXTS``) keeps a rewritten file from answering from its
#: predecessor.  Blobs are immutable ``bytes``; callers needing a
#: mutable ``MinHash`` unpack a fresh object per call so no test can
#: mutate another's fingerprint.
_BLOBS: dict[tuple[str, tuple[int, int], bool, int, int], bytes] = {}

#: Packed fingerprints of arbitrary texts keyed by content digest and
#: ``(normalize, ngram_size, num_perm)``.  The reindex shapes fingerprint
#: the same picked codes under two shapes and again as the banded
#: test's expected blobs, and the empty-code sentinel recurs per test,
#: so a fresh ``code_create_minhash`` per call re-lexes and re-folds the
#: same text repeatedly.  Keying on the sha256 of the encoded text
#: needs no stat stamp: the key is a function of the bytes fingerprinted,
#: so a changed text is a different key by construction and an unchanged
#: text fingerprints identically.  Bounded by the distinct texts this
#: module fingerprints (code lists it already holds in full).
#: The key carries the raw ``digest()`` bytes, not ``hexdigest()``:
#: the hex form is twice the key bytes and an extra encode per
#: lookup for the same 256-bit identity.
_TEXT_BLOBS: dict[tuple[bytes, bool, int, int], bytes] = {}

#: Token lists keyed by content digest and ``normalize`` (the
#: ``code_tokenize`` parameters).  The three tests that tokenize corpus
#: files directly (raw-token update, weighted shingles, template clones)
#: pick the same first/middle/largest files, so the largest file (5125
#: tokens) is lexed three times per run -- the pygments lex dominates this
#: file's profile beside the fingerprinting it feeds -- while each
#: test's own folds still run over its own copy of the list.  Keying on
#: the sha256 of the encoded text (as ``_TEXT_BLOBS``) needs no stat
#: stamp: the key is a function of the bytes tokenized, so a changed
#: text is a different key by construction.  Callers get a copy: the
#: token lists are only read downstream, but a cached list handed out
#: directly would let one caller mutate every later caller's tokens.
#: Bounded by the distinct texts this module tokenizes directly (the
#: code lists it already holds in full).
_TOKENS: dict[tuple[bytes, bool], list[str]] = {}

# Serializes the listing cache, the text/fingerprint caches above,
# the weight-suffix cache below, and every ``_TEST_DATA`` snapshot or
# reassignment.  This module runs single-threaded under pytest/unittest
# today, but ``_corpus_files`` and the helpers below are plain functions
# a caller could run from threads (or a future parallel runner could):
# without the lock two threads could interleave the listing replace and
# copy-out or the stat/read/store sequences below and pair one file
# version's stamp with another version's text or fingerprint, a caller
# mutating the returned canonical list corrupts every other caller's
# listing, and a thread stalled between its ``listdir`` and the replace
# overwrites a fresher canonical listing with its stale one (the read of
# ``_TEST_DATA`` and the listing therefore happen inside the lock, so a
# swap cannot land between them either).  The lock is held only around
# the listing, the snapshot, and cache check/store -- never around tokenizing
# or fingerprinting a file's contents.
_CORPUS_LOCK = threading.Lock()

# Serializes the save/set/restore of ``core._FIND_RAW_CANDIDATE_CHUNK``
# in the raw-find test below (and of ``core._FIND_CANDIDATE_CHUNK`` in
# the normalized-find test).  ``_find_candidate_raw_jaccards`` reads
# that module global on every chunk iteration, so two overlapping
# save/set/call/restore sequences interleave destructively: the second
# saver captures the first's test value as its "original", each caller
# then runs at the other's chunk size, and the later restore leaves the
# first's test value published permanently (the shipped 256 lost).
# Holding this lock for the whole save/call/restore -- the one place
# lock scope must cover a call -- keeps each sweep at its own chunk
# size and restores the shipped value; a concurrent production find
# still reads whatever chunk the holder published, but never a torn
# save/restore pairing.
_CHUNK_LOCK = threading.Lock()

#: ``b"|0"``, ``b"|1"``, ... suffix tuples keyed by shingle weight, built
#: once per weight by the weighted-expansion reference in
#: ``test_weighted_shingle_lanes_match_scalar_expansion_on_corpus``.
#: Weights are small non-negative ints from ``_shingle_weight_tokens``,
#: so the cache stays tiny; keying by weight (never by shingle) keeps
#: each entry the exact bytes ``str(index).encode("ascii")`` produces.
#: Guarded by ``_CORPUS_LOCK`` like the caches above: the check-then-act
#: build/store is one critical section, so concurrent expansions cannot
#: interleave a split get/build/set.
_WEIGHT_SUFFIXES_CACHE: dict[int, tuple[bytes, ...]] = {}

#: ``b"|1"``, ``b"|2"``, ... suffix tuples keyed by shingle weight,
#: built once per weight by the ``k_plus_one`` fault expansion in the
#: same reference builder.  Same discipline as ``_WEIGHT_SUFFIXES_CACHE``
#: above (indexed from 1, so a distinct cache): the fault form
#: previously re-encoded ``b"|" + str(k).encode("ascii")`` for every
#: weighted shingle (thousands per picked file) while the reference
#: form it is graded against already reused its suffix bytes.
_WEIGHT_SUFFIXES_KPLUS_CACHE: dict[int, tuple[bytes, ...]] = {}


def _test_data() -> str:
    """One consistent snapshot of the corpus directory.

    ``_TEST_DATA`` is reassigned only under ``_CORPUS_LOCK`` (the
    rewrite test below), so every helper snapshots it through here
    once per operation and joins paths against the snapshot: a swap
    landing between a stamp and its read otherwise pairs one
    directory's stamp with another directory's bytes.
    """
    with _CORPUS_LOCK:
        return _TEST_DATA


def _corpus_files() -> list[str]:
    """The committed ``.asm`` corpus in this directory, sorted.

    The listing is re-read on every call and the cached list object is
    replaced only when it changed, so identity checks against the
    canonical listing stay valid while a file added or removed mid-run
    is picked up instead of judged from the stale listing.  The
    ``listdir`` runs inside ``_CORPUS_LOCK`` together with the
    ``_TEST_DATA`` read and the replace: listing outside the lock let
    a thread stalled between listing and replace overwrite a fresher
    canonical listing with its own stale one.  Callers get a copy: the
    returned list is theirs to slice or mutate without corrupting the
    canonical listing other callers (and the digest snapshot) read.
    ``_corpus_sha256`` hashes whichever listing it is handed, fresh
    from disk on every call; no identity check against this cached
    object decides anything.

    Only regular files are listed: a directory, FIFO, device or
    socket named ``*.asm`` satisfies the suffix but holds no corpus
    bytes -- hashing a directory would fail with a cryptic
    ``IsADirectoryError``, and opening a FIFO would block until a
    writer appears, hanging the verdict instead of refusing it.
    ``os.path.isfile`` follows symlinks, so a symlink to a regular
    corpus file still lists (the import path reads through it
    identically), while a broken or looping symlink does not.  A
    non-regular ``*.asm`` entry is excluded here, and that exclusion
    is exactly what the pin refuses: the import walk classifies a
    FIFO or broken symlink under a snippet extension as a file to
    open (a FIFO would block the import; a broken symlink is
    counted skipped), so ``_unpinned_importable_files`` names it
    and the pin assert fails over it -- never silently, and never
    by opening it here.
    """
    global _CORPUS_FILES
    with _CORPUS_LOCK:
        # Join paths against the snapshot already read under this lock
        # for the listing, not a fresh ``_TEST_DATA`` read per entry.
        base = _TEST_DATA
        names = sorted(
            name
            for name in os.listdir(base)
            if name.endswith(".asm") and os.path.isfile(os.path.join(base, name))
        )
        if names != _CORPUS_FILES:
            _CORPUS_FILES = names
        return list(_CORPUS_FILES)


def _stat_key(name: str, base: str | None = None) -> tuple[int, int]:
    """``(size, mtime_ns)`` stamp identifying one version of *name*.

    Keys the ``_TEXTS`` and ``_BLOBS`` caches: callers take the stamp
    before a read/build, re-take it afterwards, and store (or answer)
    only when it still matches, so a rewrite landing mid-read cannot
    pair one version's stamp with another version's text/fingerprint.
    *base* is the caller's ``_TEST_DATA`` snapshot (see
    ``_test_data``); without one the stamp snapshots the directory
    itself.  A stamp match is necessary, not sufficient (an in-place
    rewrite can restore the stamp, and coarse timestamps can fail to
    move): ``_read``/``_corpus_blob`` confirm the bytes before
    answering.  The stamp never keys the corpus pin digest
    (``_corpus_sha256`` always hashes the bytes on disk fresh) or a
    token count (``_token_count`` re-tokenizes on every call).
    """
    stamp = os.stat(os.path.join(_test_data() if base is None else base, name))
    return (stamp.st_size, stamp.st_mtime_ns)


def _read(name: str, base: str | None = None) -> str:
    """Read one corpus file as the import path does, once per version.

    *base* is the caller's ``_TEST_DATA`` snapshot (see
    ``_test_data``); without one the read snapshots the directory
    itself per attempt.  ``_corpus_blob`` passes its attempt's
    snapshot so the text behind a stamp-keyed blob is read from the
    directory the stamp was taken in: deriving it from a fresh
    snapshot instead let a swap land between the stamp and the read,
    storing (and, on a later hit whose live derivation sampled the
    same swapped-in directory, confirming) the other directory's
    fingerprint under this directory's stamp.

    The stamp is re-taken after the read and the entry stored only
    when it still matches, exactly as ``_token_count`` does: a rewrite
    landing between the first stat and the read would otherwise pair
    the old stamp with the new file's text, and a later restore under
    the old stamp would answer from the wrong version forever.  An
    unchanged file pays one ``os.stat`` instead of a re-read.

    A stamp match is necessary but not sufficient: an in-place
    rewrite (same size, mtime restored or unmoved at coarse
    resolution) landing between the stat and the read leaves the
    re-taken stamp equal while the bytes are the successor's -- or
    a torn prefix of them, read mid-rewrite.  The old code returned
    that text, and on a stamp match cached it, pairing one version's
    stamp with another's bytes until the stamp next moved.  So the
    bytes actually on disk confirm every answer: a cache hit is
    returned only when a fresh read still equals it (and the stamp
    is unchanged); a miss stores and returns only text a second
    read still equals, under an unchanged stamp.  A mismatch drops
    any stale entry and retries from a fresh stamp, bounded so a
    file rewritten continuously fails loudly instead of spinning.
    An unchanged file never retries; its confirm read is the cost
    of a hit (this file's pin discipline already re-reads every
    corpus byte per call, and ``_TEXTS`` saves re-tokenization, not
    the read).
    """
    for _attempt in range(3):
        # One directory snapshot per attempt: the stamp, both reads and
        # every re-stat join paths against it, so a concurrent
        # ``_TEST_DATA`` swap cannot pair one directory's stamp with
        # another's bytes mid-attempt.  A caller-supplied *base* is
        # that snapshot, kept verbatim across attempts.
        attempt_base = _test_data() if base is None else base
        # One joined path per attempt serves both reads below (the
        # live read and the confirm read): ``os.path.join`` is pure
        # in ``(attempt_base, name)``, fixed for the attempt, so
        # re-joining per read repeats invariant work verbatim.
        path = os.path.join(attempt_base, name)
        stamp = _stat_key(name, attempt_base)
        with _CORPUS_LOCK:
            cached = _TEXTS.get(name)
            candidate = cached[1] if cached is not None and cached[0] == stamp else None
        with open(path, encoding="utf-8") as handle:
            live = handle.read()
        if candidate is not None and live == candidate and _stat_key(name, attempt_base) == stamp:
            return candidate
        if candidate is not None:
            with _CORPUS_LOCK:
                current = _TEXTS.get(name)
                if current is not None and current[0] == stamp and current[1] != live:
                    del _TEXTS[name]
            continue
        if _stat_key(name, attempt_base) != stamp:
            continue
        with open(path, encoding="utf-8") as handle:
            confirmed = handle.read()
        if confirmed != live or _stat_key(name, attempt_base) != stamp:
            continue
        with _CORPUS_LOCK:
            _TEXTS[name] = (stamp, live)
        return live
    raise RuntimeError(f"corpus file kept changing while read: {name!r}")


def _corpus_blob(
    name: str, *, normalize: bool = True, ngram_size: int = 3, num_perm: int = 128
) -> bytes:
    """Packed fingerprint of one corpus file, computed once per version.

    Keyed by ``(name, stat stamp, params)`` under ``_CORPUS_LOCK``;
    the fingerprint itself is built outside the lock (lexing is the
    expensive part and must not serialize concurrent callers on a
    cache miss) and stored only when the stamp still matches after
    the build, mirroring ``_token_count``.  Distinct parameter tuples
    are distinct entries, so the 97/100-permutation and raw-token
    shapes never answer from the default 128-permutation blob.

    Like ``_read``, a cached blob is answered only when the bytes
    behind it still fingerprint to it (a forged stamp must not serve
    a predecessor's fingerprint over a successor's bytes), and a
    freshly built blob is returned (and cached) only under a stamp
    stable across the build; otherwise the build retries from a
    fresh stamp instead of answering under a mismatched stamp.

    Both derivations read through ``_read(name, base)``: the text
    behind a stamp-keyed blob always comes from the directory the
    stamp was taken in, whether the global has since swapped or
    not.  Deriving it from a fresh ``_test_data()`` snapshot instead
    let a swap land between the stamp and the read: the miss stored
    the other directory's fingerprint under this directory's stamp,
    and a hit whose live derivation sampled that same swapped-in
    directory then confirmed and returned it to an attempt stamped
    in the first directory -- evicting never, because the live
    blob matched the poisoned entry.  No ``_test_data() == base``
    recheck is needed on top: the stamp is re-taken in ``base``
    after the build, and requiring the global to still name
    ``base`` instead made every attempt fail under a churn of
    swaps (each retry re-snapshotted, checked, and missed again),
    exhausting the bounded retries and raising ``RuntimeError``
    over bytes that never changed in either directory, where the
    swap test's contract is an intact answer from the attempt's
    own directory or the loud failure of a file rewritten
    throughout -- never a spurious failure of a stable file.
    """
    for _attempt in range(3):
        base = _test_data()
        stamp = _stat_key(name, base)
        key = (name, stamp, normalize, ngram_size, num_perm)
        with _CORPUS_LOCK:
            cached = _BLOBS.get(key)
        if cached is not None:
            live_blob = _blob_for_text(
                _read(name, base), normalize=normalize, ngram_size=ngram_size, num_perm=num_perm
            )
            if live_blob == cached and _stat_key(name, base) == stamp:
                return cached
            with _CORPUS_LOCK:
                if _BLOBS.get(key) == cached:
                    del _BLOBS[key]
            continue
        # Built through ``_blob_for_text`` (not a bare
        # ``code_create_minhash``) so the same text is fingerprinted
        # once across both caches: a corpus cold build also answers
        # later ``_blob_for_text``/reindex callers for that text, and
        # the hit-confirmation below finds its entry instead of
        # re-lexing and re-folding the bytes it just read.  The
        # content key is a function of the text read here, so the
        # ``_BLOBS`` stamp check after the build is unchanged.
        blob = _blob_for_text(
            _read(name, base), normalize=normalize, ngram_size=ngram_size, num_perm=num_perm
        )
        if _stat_key(name, base) == stamp:
            with _CORPUS_LOCK:
                _BLOBS[key] = blob
            return blob
    raise RuntimeError(f"corpus file kept changing while read: {name!r}")


def _corpus_blobs(
    names: list[str], *, normalize: bool = True, ngram_size: int = 3, num_perm: int = 128
) -> list[bytes]:
    """Packed fingerprints for *names*, in order, via ``_corpus_blob``."""
    return [
        _corpus_blob(name, normalize=normalize, ngram_size=ngram_size, num_perm=num_perm)
        for name in names
    ]


def _corpus_minhashes(
    names: list[str], *, normalize: bool = True, ngram_size: int = 3, num_perm: int = 128
) -> list[MinHash]:
    """Fresh ``MinHash`` objects for *names* from their cached blobs.

    Unpacking per call keeps each returned object exclusively the
    caller's to mutate (``update``), while the expensive lex + fold
    that produced the blob runs once.  Digest equality with a fresh
    ``code_create_minhash`` is pinned where the object form needs it.
    """
    return [
        minhash_unpack(
            _corpus_blob(name, normalize=normalize, ngram_size=ngram_size, num_perm=num_perm)
        )
        for name in names
    ]


def _pass_digests(values: list[bytes], *, num_perm: int = 128) -> list[list[int]]:
    """Per-``_BATCH_PASS``-pass digests of *values*, folded once per pass.

    The fold is a per-lane minimum (``MinHash.update``), which is
    associative and idempotent, so the digest of any union of whole
    passes is the lane-wise minimum of those passes' digests: the
    full fold is the minimum over every pass, a single-pass fold is
    that pass's digest verbatim, and the fold without one pass is
    the minimum over the remaining passes (or a fresh, all-sentinel
    digest when no pass remains).  Building each pass digest once
    through ``update_batch`` and composing them answers all three
    shapes the multi-pass guards check, where re-folding the
    concatenated values per shape re-hashes the same elements again
    for every guard (a scalar ``update`` per element, each re-taking
    the permutations).  The guards still compare against the
    independently rolled scalar ``update`` fold for the full stream,
    so the composition is checked against production scalar folding
    rather than trusted: a lane fault in ``update_batch``'s pass
    split changes a composed digest away from that scalar full fold.
    """
    digests: list[list[int]] = []
    for start in range(0, len(values), _BATCH_PASS):
        passed = MinHash(num_perm=num_perm)
        passed.update_batch(iter(values[start : start + _BATCH_PASS]))
        digests.append(passed.digest().tolist())
    return digests


def _compose_pass_digests(passes: list[list[int]], *, num_perm: int = 128) -> list[int]:
    """Lane-wise minimum of *passes* digests; all-sentinel when empty.

    An empty *passes* is the fold of no elements, whose digest is
    the fresh ``MinHash`` sentinel lanes, so that case answers from
    one instead of reducing an empty sequence.
    """
    if not passes:
        return MinHash(num_perm=num_perm).digest().tolist()
    return [min(lanes) for lanes in zip(*passes, strict=True)]


def _blob_for_text(
    text: str, *, normalize: bool = True, ngram_size: int = 3, num_perm: int = 128
) -> bytes:
    """Packed fingerprint of arbitrary *text*, via ``code_create_minhash``.

    For texts that are not corpus files (the empty-code sentinel,
    reindex codes already read into a list): no stat stamp exists to
    key on, so the cache keys on the content digest instead (see
    ``_TEXT_BLOBS``).  The fingerprint is built outside the lock, as
    in ``_corpus_blob``.
    """
    key = (
        hashlib.sha256(text.encode("utf-8")).digest(),
        normalize,
        ngram_size,
        num_perm,
    )
    with _CORPUS_LOCK:
        cached = _TEXT_BLOBS.get(key)
        if cached is not None:
            return cached
    blob = minhash_pack(
        code_create_minhash(text, normalize=normalize, ngram_size=ngram_size, num_perm=num_perm)
    )
    with _CORPUS_LOCK:
        _TEXT_BLOBS[key] = blob
    return blob


def _token_count(name: str) -> int:
    """Exact token count for one corpus file, from the bytes just read.

    Never stamp-cached: a ``(size, mtime_ns)``-keyed count answers from a
    predecessor version after a same-size rewrite with a restored
    mtime, so the argmax fallback below could size its pick by a
    file that no longer exists under that name.  The count is taken
    from ``_tokens_for_file`` over the text ``_read`` just confirmed,
    whose cache keys on the content digest rather than the stamp, so
    it still sizes the pick by the bytes actually read.  This scan
    runs only when the pinned argmax is absent from the listing (the
    pin assert has already failed loudly by then), so it costs
    nothing on the pinned path.
    """
    return len(_tokens_for_text(_read(name)))


def _tokens_for_text(text: str, *, normalize: bool = True) -> list[str]:
    """Token list for arbitrary *text*, lexed once per distinct text.

    The digest-keyed counterpart of ``_blob_for_text`` for the tests
    that tokenize directly instead of fingerprinting: the raw-token,
    weighted-shingle and template-clone tests pick the same corpus
    files, and lexing (the pygments pass behind ``code_tokenize``)
    dominates this file's profile, so re-lexing the largest file in
    each repeats the run's most expensive invariant work verbatim.
    The lex runs outside the lock (as in ``_blob_for_text``); callers
    get a copy, since the cached list is shared state and a caller
    mutating it in place would corrupt every later caller's tokens.
    """
    key = (hashlib.sha256(text.encode("utf-8")).digest(), normalize)
    with _CORPUS_LOCK:
        cached = _TOKENS.get(key)
        if cached is not None:
            return list(cached)
    tokens = code_tokenize(text, normalize)
    with _CORPUS_LOCK:
        _TOKENS[key] = tokens
    return list(tokens)


def _tokens_for_file(name: str, *, normalize: bool = True) -> list[str]:
    """Token list for one corpus file, via ``_tokens_for_text`` over ``_read``."""
    return _tokens_for_text(_read(name), normalize=normalize)


def _largest_by_tokens(files: list[str]) -> str:
    """Corpus file with the most tokens, the multi-pass fold's subject.

    Token count -- not byte or character size -- is the quantity the
    multi-pass guards assert on (``len(tokens) > _BATCH_PASS`` and the
    expanded-shingle count past one pass).  Sizing by bytes picks a
    file padded with a long comment (many bytes, one token) over the
    file that actually spans passes, and sizing by characters diverges
    from bytes on any multibyte UTF-8 file; both silently re-point the
    guards at a single-pass file.  Ties keep the first name in sorted
    order (``max`` semantics), matching the former size pick.

    The exact maximum needs no scan: every caller pins the corpus
    digest before calling here, and the pin fails loudly on any name
    or byte change, so the argmax over the pinned bytes is a constant
    (``_LARGEST_BY_TOKENS`` below).  Answering from it skips the
    ``max`` scan that re-tokenized all 689 files (the 5125-token
    corpus maximum over 147928 tokens) on the first caller and
    re-statted every file on each later one.  A deliberate corpus
    change updates the pin and this constant in the same commit; a
    pin update that forgets it is caught by the multi-pass guards,
    which require the picked file's own token count past one pass
    *and* -- via ``_RUNNER_UP_BY_TOKENS`` -- that the picked file
    strictly out-tokens the runner-up, so a stale constant naming the
    old argmax (or the runner-up) cannot pass on a still-multi-pass
    wrong file.
    """
    if _LARGEST_BY_TOKENS not in files:
        # Unpinned or changed listing: fall back to the exact scan so
        # the pick stays correct (and the failure stays loud at the
        # pin assert) instead of naming a file the listing lacks.
        return max(files, key=_token_count)
    return _LARGEST_BY_TOKENS


#: Corpus pin: sha256 over ``name + NUL + bytes + NUL`` for every
#: ``.asm`` file, sorted.  The framing matters: an unframed ``name +
#: bytes`` stream for two different corpora can coincide (shift bytes
#: from one file's content into the next file's name, both still
#: ending in ``.asm`` at the same file count), so the pin would pass
#: over different files under the pinned corpus's name; the NUL
#: separators the generated-corpus digest in ``benchmarks/benchmark.py``
#: already uses keep each file's name and bytes in their own field.
#: Every pick below is positional (stride, first/middle/last, largest by
#: token count), so adding, removing or rewriting one file silently
#: re-picks every sample and moves the bench slices with it.  Pinning the
#: digest makes that a loud failure naming the corpus change instead of a
#: verdict over different files under the same name; update it in the same
#: commit as any deliberate corpus change.
_CORPUS_SHA256 = "bc16ffe602890a406dc715abde3f3e7fcc02ae146de7f015261f6513b9e8cfd8"
_CORPUS_COUNT = 689

#: Argmax of ``_token_count`` over the pinned corpus (5125 tokens; the
#: runner-up carries 4458), so ``_largest_by_tokens`` need not re-scan
#: and re-tokenize the corpus to re-derive it.  Update with the digest
#: above in the same commit as any deliberate corpus change.
_LARGEST_BY_TOKENS = "1001BB4C.asm"

#: Runner-up of ``_token_count`` over the pinned corpus (4458 tokens).
#: The multi-pass guards require the picked largest file to span more
#: than one ``_BATCH_PASS`` (4096) -- a bar the runner-up also clears
#: (4458 > 4096), so that bar alone cannot refuse a stale
#: ``_LARGEST_BY_TOKENS`` naming the runner-up, or naming the old
#: argmax after a corpus swap that demotes it.  Naming the runner-up
#: lets the guards instead assert the *picked* file is strictly the
#: argmax by requiring the runner-up's count to be below the picked
#: file's count -- a stale constant equal to the runner-up makes the
#: comparison equality and fails, and a corpus whose new argmax
#: exceeds the named one fails the same way.  Update with the digest
#: above in the same commit.
_RUNNER_UP_BY_TOKENS = "10003E40.asm"


def _corpus_sha256(files: list[str]) -> str:
    """Digest of ``name + NUL + bytes + NUL`` over *files*, in order.

    Always hashed fresh from the bytes on disk: a cached digest keyed
    on ``(name, size, mtime_ns)`` stamps passes the pin below over
    changed bytes after a same-size rewrite with a restored (or
    coarse-resolution-unmoved) mtime, because the stamp still matches
    the predecessor corpus it labels.  The pin therefore judges the
    bytes actually read on every call, never a digest of a predecessor.
    The NUL framing keeps one file's bytes from sliding into the next
    file's name field in the hashed stream (see ``_CORPUS_SHA256``).
    """
    base = _test_data()
    digest = hashlib.sha256()
    # Hoisted verbatim: the separator is the same two ``b"\0"`` updates
    # per file, and ``open`` joins by string concatenation to the same
    # path ``os.path.join`` returns, so the hashed bytes are identical.
    # The join and separator allocation were rebuilt per file (689
    # files per pin verification); the file reads remain.
    separator = b"\0"
    prefix = base + os.sep
    for name in files:
        digest.update(name.encode("utf-8"))
        digest.update(separator)
        with open(prefix + name, "rb") as handle:
            digest.update(handle.read())
        digest.update(separator)
    return digest.hexdigest()


def _unpinned_importable_files(files: list[str]) -> list[str]:
    """Importable snippet files the pinned top-level listing misses.

    The import path (``resembl import tests/test_data``, the README
    example the corpus ships for, and the database the bench find
    fixture builds from this directory) walks recursively and folds
    extensions ASCII-case-insensitively over ``.asm``/``.txt``.  A
    nested ``sub/x.asm``, an upper-case ``X.ASM`` or any ``x.txt``
    therefore loads as corpus work while the literal top-level
    ``.asm`` listing -- and with it the pin digest and every bench
    slice -- never sees it: the verdict passes over a pinned corpus
    the import did not run.  Refusing those names (rather than
    folding them into the pin, which would re-pick every positional
    sample) keeps the pinned corpus and the imported corpus the same
    set by construction.
    """
    pinned = set(files)
    unpinned: list[str] = []
    base = _test_data()
    # ``os.walk`` yields ``root`` already joined under ``base``
    # (and ``base`` itself at the top level), so the relative
    # path is a slice of that prefix plus the bare ``name`` -- the
    # former ``os.path.relpath(os.path.join(root, name), base)``
    # per file (689 calls per pin assert, ten asserts per run) did
    # the same string work through generic path normalization whose
    # only other job is ``..``/``.`` collapsing these walks never
    # produce.  A trailing separator on ``base`` (or a
    # symlinked root) would break the prefix assumption, so the
    # stripped prefix is computed once, not assumed.
    prefix = base.rstrip(os.sep) + os.sep
    for root, _dirs, names in os.walk(base):
        relative_root = root[len(prefix) :] if root.startswith(prefix) else ""
        for name in names:
            if name.translate(_ASCII_LOWER_TABLE).endswith((".asm", ".txt")):
                relative = f"{relative_root}{os.sep}{name}" if relative_root else name
                if relative not in pinned:
                    unpinned.append(relative)
    return sorted(unpinned)


# ``">d"`` is fixed for every lane: precompiling it once replaces a
# per-call format parse with the same pack verbatim (bytes and
# bounds identical, ``-0.0`` included).  ``_float_bits`` is called
# once per pair in the object-Jaccard pair loops below, so the parse
# was repeated per pair, not per lane.
_PACK_LANE = Struct(">d").pack


def _float_bits(values: list[float]) -> list[bytes]:
    """Raw big-endian float64 bits per lane, sign of zero included.

    A non-finite lane raises ``ValueError`` instead of comparing by
    bits: ``struct.pack(">d", nan)`` is canonical, so two NaN lanes
    (production and scalar alike) would compare bit-equal and pass
    parity over a garbage lane, and an infinite lane would pack
    cleanly too.  Every lane here is an equality count over a
    positive permutation count, so a finite value in ``[0.0, 1.0]``
    is the only correct outcome; anything else is a defect, not a
    parity match.
    """
    pack_lane = _PACK_LANE
    bits: list[bytes] = []
    for value in values:
        # ``bool`` is an ``int`` subclass (``True == 1.0``) and passes
        # ``isfinite``/range below, so ``struct.pack`` would read a bool
        # lane as the 1.0 lane bit-for-bit; numpy lanes arrive as
        # ``float64`` (a ``float`` subclass), which stays accepted.
        if isinstance(value, bool) or not isinstance(value, float):
            raise ValueError(f"non-float Jaccard lane: {value!r}")
        if not math.isfinite(value):
            raise ValueError(f"non-finite Jaccard lane: {value!r}")
        # Out-of-range finite lanes (count above ``num_perm``, a negative
        # count) pack cleanly too, so bit parity alone would pass two
        # lanes both wrong the same way.  ``-0.0`` compares equal to
        # ``0.0`` and is not ``< 0.0``, so the signed-zero lane the
        # bit compare exists to forbid needs the sign check.
        if value < 0.0 or value > 1.0 or (value == 0.0 and math.copysign(1.0, value) < 0.0):
            raise ValueError(f"Jaccard lane outside [0.0, 1.0]: {value!r}")
        bits.append(pack_lane(value))
    return bits


def _bound_bits(values: list[float]) -> list[bytes]:
    """Raw big-endian float64 bits per score-domain lane, sign included.

    Bound and hybrid scores land in ``[0.0, 100.0]``, outside
    ``_float_bits``' Jaccard bound, so they need their own validating
    packer: a bare pack passes two NaN lanes, an int/bool lane against
    the float lane it packs to, and signed zero -- the same defects
    ``_float_bits`` refuses for Jaccard lanes, applied here to the
    score domain.
    """
    # Same precompiled packer as ``_float_bits``: ``">d"`` is fixed for
    # every lane, so re-parsing it per call repeated invariant work
    # verbatim (bytes and bounds identical, ``-0.0`` included). Called
    # once per lane in the hybrid-bound loop below (432 lanes), not once
    # per value list.
    pack_lane = _PACK_LANE
    bits: list[bytes] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, float):
            raise ValueError(f"non-float bound lane: {value!r}")
        if not math.isfinite(value):
            raise ValueError(f"non-finite bound lane: {value!r}")
        if value < 0.0 or value > 100.0 or (value == 0.0 and math.copysign(1.0, value) < 0.0):
            raise ValueError(f"bound lane outside [0.0, 100.0]: {value!r}")
        bits.append(pack_lane(value))
    return bits


def _assert_corpus_pinned(case: unittest.TestCase, files: list[str]) -> None:
    """Refuse a verdict over a corpus other than the pinned one.

    The picks are positional and the bench workload slices the same
    sorted listing, so any corpus edit moves what is timed and compared
    under unchanged test names.  The digest (and count) must match the
    pin; a mismatch names the change instead of passing silently over
    different files -- update the pin in the same commit as a deliberate
    corpus change.

    Each successful check also registers a cleanup (see
    ``_reverify_corpus_pinned``) so the digest is re-hashed over the
    bytes on disk when the test finishes: the start-of-test check
    alone cannot see a rewrite landing mid-test (a checkout, editor
    or fixture swapping one file between the pin and the picks),
    after which every helper would fingerprint the successor corpus
    and production-vs-scalar parity would still pass -- bit-exact,
    over different files, under the pinned corpus's name.
    """
    # Snapshot the pin pair under ``_CORPUS_LOCK`` (the lock that
    # serializes every ``_CORPUS_COUNT``/``_CORPUS_SHA256`` swap -- the
    # rewrite tests publish both under it): reading the two globals
    # unlocked lets a concurrent swap land between the count load and
    # the digest load, pairing one pin version's count with the
    # other's digest -- the assert then judges the listing against a
    # pin pair that never existed, refusing (or, by symmetry at a
    # matching count, passing) a corpus under the wrong pin.
    with _CORPUS_LOCK:
        pin_count = _CORPUS_COUNT
        pin_sha = _CORPUS_SHA256
    case.assertEqual(
        len(files),
        pin_count,
        f"corpus file count changed: {len(files)} files, pin expects {pin_count}; "
        "positional picks would cover different files -- update the corpus pin "
        "in the same commit as the corpus change",
    )
    case.assertEqual(
        _corpus_sha256(files),
        pin_sha,
        "corpus digest changed (names+contents, sorted): positional picks and "
        "bench slices now cover different files -- update the corpus pin in "
        "the same commit as the corpus change",
    )
    case.assertEqual(
        _unpinned_importable_files(files),
        [],
        "importable snippet file(s) sit outside the pinned top-level .asm "
        "listing (nested, .txt, or ASCII-case-folded .ASM/.TXT): "
        "`resembl import tests/test_data` loads them while the pin and bench "
        "slices never see them, so the verdict would pass over a corpus the "
        "import did not run -- move them into the pinned listing (pin update "
        "in the same commit) or out of this directory",
    )
    case.addCleanup(_reverify_corpus_pinned)


def _reverify_corpus_pinned() -> None:
    """Re-hash the pinned corpus at cleanup; refuse a mid-test rewrite.

    Registered by every successful ``_assert_corpus_pinned`` so the
    verdict is judged over the bytes actually read across the whole
    test, not only at its start: a corpus file rewritten between the
    pin assert and the picks (ordinary mtime move included -- the
    stamp-keyed ``_TEXTS``/``_BLOBS`` caches quite correctly answer
    for the successor version) would otherwise pass production-vs-
    scalar parity over the successor corpus under the pinned name,
    moving every positional pick and bench slice with it.  The
    listing is re-read here, so an added or removed file is refused
    the same way.  ``addCleanup`` runs the asserts even when the
    test body already failed, and a failure here fails the test
    through ``doCleanups`` -- a passing body over a swapped corpus
    can no longer report green.  The two helper tests that swap
    ``_TEST_DATA`` themselves never call ``_assert_corpus_pinned``,
    so their scratch directories are never judged against the pin.
    """
    files = _corpus_files()
    # One locked snapshot of the pin pair, as in ``_assert_corpus_pinned``:
    # ``_corpus_sha256`` below takes time, so an unlocked pair read here
    # straddles a concurrent pin swap with the count from one pin
    # version and the digest from the next.
    with _CORPUS_LOCK:
        pin_count = _CORPUS_COUNT
        pin_sha = _CORPUS_SHA256
    if len(files) != pin_count or _corpus_sha256(files) != pin_sha:
        raise AssertionError(
            "corpus changed during the test (names+contents re-hashed at "
            f"cleanup: {len(files)} files): the verdict named the pinned "
            f"{pin_count}-file corpus but read different bytes -- "
            "update the corpus pin in the same commit as a deliberate "
            "corpus change"
        )
    unpinned = _unpinned_importable_files(files)
    if unpinned:
        raise AssertionError(
            f"importable snippet file(s) appeared during the test: {unpinned}; "
            "`resembl import tests/test_data` loads them while the pin and "
            "bench slices never see them"
        )


# Serializes the whole bodies of the tests below that swap the corpus
# directory (``_TEST_DATA``), the pin pair (``_CORPUS_COUNT`` /
# ``_CORPUS_SHA256``), or the caches (``_TEXTS`` / ``_BLOBS``) for their
# duration -- ``_CORPUS_LOCK`` guards only the individual save/restore
# instants, so two such tests running in threads (or in one process
# under a parallel runner) interleave destructively: the second
# captures the first's scratch directory as its "saved" original, the
# first's restore then publishes the real corpus directory under the
# second mid-window (its reads answer from the committed corpus, or
# from a deleted scratch directory, instead of its own), and the last
# restore permanently loses the true corpus directory.  Holding this
# lock for each such test's whole body keeps every swap window exclusive
# while the helpers inside it stay lock-correct as before.  The parity
# tests take it too: ``_CORPUS_LOCK`` alone only keeps each helper's
# snapshot internally consistent, so an unguarded parity test starting
# inside a swap window reads the scratch directory (or the scratch pin
# pair) as its corpus and fails -- or, straddling the restore, passes
# the pin at its start and then fails the cleanup re-hash over bytes
# it never chose -- instead of waiting for the swap to finish.  The
# pools those tests drive never call back into these helpers, so the
# lock order here is always ``_SWAP_LOCK`` outside ``_CORPUS_LOCK``
# (and ``_CHUNK_LOCK`` only after it), never inverted.  The release
# is ``setUp``'s first ``addCleanup`` registration, so LIFO cleanup
# order runs it last -- after the pin re-hash a test registers --
# keeping that re-hash inside the window too.  ``threading.Lock``
# is not reentrant, so no such test may call another such test (or
# itself) while holding it; each acquires it once, in ``setUp``.
_SWAP_LOCK = threading.Lock()

#: Per-thread record of the swap test holding ``_SWAP_LOCK`` on this
#: thread (``None`` when this thread holds nothing).  Thread-local,
#: not per-case: ``unittest`` builds a fresh case instance per test,
#: so an instance (or class) attribute reads as the untouched class
#: default on every nested ``setUp`` and a same-thread nested
#: acquire -- this case calling another swap case's ``setUp``, or
#: its own again through a second instance -- blocks forever on the
#: non-reentrant lock instead of refusing loudly.  Keying the holder
#: on the thread makes that interleaving fail in ``setUp`` whatever
#: instance asks, while a different thread still waits on the lock
#: itself and serializes correctly.
_SWAP_HOLDER = threading.local()


class _SwapSerializedTestCase(unittest.TestCase):
    """``unittest.TestCase`` holding ``_SWAP_LOCK`` for the whole test.

    ``_SWAP_HOLDER`` names the test method holding the lock on this
    thread (``None`` once released): a nested acquire on the same
    thread would deadlock on the non-reentrant lock, so ``setUp``
    refuses it loudly instead.
    """

    def setUp(self) -> None:
        """Take the suite swap lock before the test body runs.

        The release is registered as the first cleanup, so it runs
        last (cleanups are LIFO): the pin re-verification that
        ``_assert_corpus_pinned`` registers runs while the lock is
        still held, and only then does the next swap test get the
        lock.  Releasing in ``tearDown`` instead would free the lock
        before every cleanup -- ``tearDown`` runs before cleanups --
        letting the next test publish its scratch directory while
        this test's re-verification still re-hashes the corpus.
        """
        if getattr(_SWAP_HOLDER, "name", None) is not None:
            self.fail("swap tests must not nest _SWAP_LOCK (it is not reentrant)")
        # pylint: disable-next=consider-using-with
        _SWAP_LOCK.acquire()
        _SWAP_HOLDER.name = self._testMethodName
        self.addCleanup(self._release_swap_lock)

    def _release_swap_lock(self) -> None:
        """Release the suite swap lock, once.

        Registered by ``setUp`` before any cleanup a test registers,
        so LIFO order runs it after them.  Cleanups also run when
        ``setUp`` fails after acquiring, where ``tearDown`` would
        not.  The holder check keeps a second call a no-op -- and,
        being thread-local, keeps a release attempted from another
        thread (which holds nothing) from releasing this thread's
        acquisition out from under the next holder.
        """
        if getattr(_SWAP_HOLDER, "name", None) is not None:
            _SWAP_HOLDER.name = None
            _SWAP_LOCK.release()


class TestSwapLockNesting(_SwapSerializedTestCase):
    """A same-thread nested swap acquire fails loudly, never hangs."""

    def test_nested_setup_on_same_thread_fails_loudly(self):
        """A second instance's ``setUp`` on the holding thread is refused.

        ``unittest`` builds a fresh case per test, so keying the
        holder on the instance read as the untouched class default
        on every nested ``setUp``: this (holding) case invoking
        another swap case's ``setUp`` -- or its own again through a
        second instance -- blocked forever on the non-reentrant
        ``_SWAP_LOCK`` (the acquire carries no timeout) instead of
        the loud refusal ``setUp`` promises.  The thread-local
        holder refuses it on the holding thread whatever instance
        asks, while a ``setUp`` from another thread still serializes
        on the lock and acquires only once the holder releases: the
        first pin releases this case's own hold, drives the nested
        attempt on one worker thread (outer ``setUp``, then a
        second instance's on that same thread) and requires the
        loud ``AssertionError`` before the outer release; the
        second holds the lock here, requires a waiting thread's
        ``setUp`` not to complete before the release, and to
        acquire right after it.  Events and joins order both pins;
        the workers are daemon threads so a regression to the hang
        fails these asserts without wedging process exit behind a
        thread that can never be released.
        """
        # The nested pin's worker must acquire ``_SWAP_LOCK`` itself,
        # so this case's whole-body hold is released first and
        # re-taken after it (``setUp`` again, at the end of each
        # pin): the cleanups registered by the first ``setUp`` then
        # no-op against the later acquisitions' releases, and the
        # last registration's release is the one that hands the lock
        # back at test end.
        self._release_swap_lock()
        nested_outcome: list[str] = []
        nested_done = threading.Event()

        def nested_attempt() -> None:
            outer = TestCorpusHelpersUnderConcurrency(
                "test_reads_pair_one_directory_snapshot_under_swaps"
            )
            outer.setUp()
            try:
                inner = TestCorpusHelpersUnderConcurrency(
                    "test_stale_listing_cannot_overwrite_fresher_canonical"
                )
                try:
                    inner.setUp()
                except AssertionError:
                    nested_outcome.append("refused")
                else:
                    nested_outcome.append("acquired")
                    # pylint: disable-next=protected-access
                    inner._release_swap_lock()
            finally:
                # pylint: disable-next=protected-access
                outer._release_swap_lock()
                nested_done.set()

        worker = threading.Thread(target=nested_attempt, daemon=True)
        worker.start()
        self.assertTrue(
            nested_done.wait(timeout=10),
            "nested same-thread setUp hung instead of failing loudly",
        )
        worker.join(timeout=10)
        self.assertFalse(worker.is_alive(), "nested-attempt thread hung")
        self.assertEqual(nested_outcome, ["refused"])
        # Re-take the whole-body hold for the cross-thread pin (this
        # blocks until the worker's release above, already done, so
        # it cannot contest the worker's acquisition).
        self.setUp()

        acquired = threading.Event()
        attempted = threading.Event()

        def waiting_attempt() -> None:
            waiting = TestCorpusHelpersUnderConcurrency(
                "test_reads_pair_one_directory_snapshot_under_swaps"
            )
            # Signalled immediately before the blocking acquire, so
            # the probe below orders on the waiter reaching the lock
            # instead of spinning a fixed timeout: once attempted,
            # the waiter has no path to ``acquired`` before the
            # release (``setUp`` blocks on ``_SWAP_LOCK``), so only a
            # broken lock lets it complete early.
            attempted.set()
            waiting.setUp()
            acquired.set()
            # pylint: disable-next=protected-access
            waiting._release_swap_lock()

        waiter = threading.Thread(target=waiting_attempt, daemon=True)
        waiter.start()
        self.assertTrue(
            attempted.wait(timeout=10),
            "waiting thread never attempted its setUp",
        )
        # This case holds ``_SWAP_LOCK`` for its whole body (``setUp``
        # above), so the waiter's acquire cannot complete until the
        # release below: a completed acquire here would mean the
        # lock no longer serializes across threads.  ``acquired`` is
        # therefore already decided (unset) once the waiter is
        # blocked in ``setUp`` -- no wait is spent proving it, and a
        # broken lock that let the waiter through is caught by the
        # ``is_set`` check on the next line whenever it raced ahead.
        self.assertFalse(
            acquired.is_set(),
            "concurrent setUp acquired the swap lock while this test holds it",
        )
        self._release_swap_lock()
        try:
            self.assertTrue(
                acquired.wait(timeout=10),
                "waiting setUp never acquired after the holder released",
            )
        finally:
            waiter.join(timeout=10)
            self.assertFalse(waiter.is_alive(), "waiting thread hung")
            # Re-take the lock this case's cleanups release exactly
            # once: the release above consumed the ``setUp``
            # acquisition, so a fresh ``setUp`` registers the cleanup
            # that hands the lock back at test end (the first
            # registration's release then correctly no-ops).
            self.setUp()


class TestCorpusCacheUnderRewrite(_SwapSerializedTestCase):
    """A forged-stamp rewrite never answers from its predecessor."""

    def test_forged_stamp_rewrite_is_not_served_from_cache(self):
        """Same-size rewrite with mtime restored misses both caches.

        Primes ``_TEXTS``/``_BLOBS`` under version A, rewrites the
        file to same-size B restoring A's stamp (the interleaving
        that paired A's stamp with B's bytes), and requires the
        next read/blob to be B's, then a restore to A under the
        same stamp to be A's again -- through the real helpers,
        against a scratch corpus dir, with the module caches and
        ``_TEST_DATA`` restored afterwards.
        """
        global _TEST_DATA
        text_a = "A" * 100 + "\n"
        text_b = "B" * 100 + "\n"
        with tempfile.TemporaryDirectory() as scratch:
            path = os.path.join(scratch, "1000XXXX.asm")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text_a)
            stamp = os.stat(path)
            with _CORPUS_LOCK:
                saved_data = _TEST_DATA
                saved_texts = dict(_TEXTS)
                saved_blobs = dict(_BLOBS)
                _TEST_DATA = scratch
            try:
                with _CORPUS_LOCK:
                    _TEXTS.clear()
                    _BLOBS.clear()
                self.assertEqual(_read("1000XXXX.asm"), text_a)
                self.assertEqual(_corpus_blob("1000XXXX.asm"), _blob_for_text(text_a))
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text_b)
                os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                self.assertEqual(
                    _read("1000XXXX.asm"),
                    text_b,
                    "forged-stamp successor answered with predecessor text",
                )
                self.assertEqual(
                    _corpus_blob("1000XXXX.asm"),
                    _blob_for_text(text_b),
                    "forged-stamp successor answered with predecessor fingerprint",
                )
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text_a)
                os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                self.assertEqual(_read("1000XXXX.asm"), text_a)
                self.assertEqual(_corpus_blob("1000XXXX.asm"), _blob_for_text(text_a))
            finally:
                with _CORPUS_LOCK:
                    _TEXTS.clear()
                    _TEXTS.update(saved_texts)
                    _BLOBS.clear()
                    _BLOBS.update(saved_blobs)
                    _TEST_DATA = saved_data


class TestCorpusPinUnderRewrite(_SwapSerializedTestCase):
    """The end-of-test pin re-hash refuses a corpus swapped mid-test."""

    def test_mid_test_rewrite_fails_the_registered_cleanup(self):
        """A rewrite after the pin assert still fails the verdict.

        Pins a one-file scratch corpus by patching the pin constants
        to its digest, registers the cleanup the pin assert registers,
        then rewrites the file (ordinary mtime move): ``_read`` now
        answers the successor bytes, exactly as it would for a
        mid-test checkout -- and the cleanup must refuse them instead
        of letting parity over the successor report green under the
        pinned corpus's name.  The unchanged corpus passes the same
        cleanup, so the refusal is the rewrite, not the harness.
        Module state (directory, caches, pin constants) is restored
        afterwards.
        """
        global _CORPUS_COUNT, _CORPUS_SHA256, _TEST_DATA
        with tempfile.TemporaryDirectory() as scratch:
            path = os.path.join(scratch, "1000XXXX.asm")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("MOV EAX, 1\nRET\n")
            with _CORPUS_LOCK:
                saved_data = _TEST_DATA
                _TEST_DATA = scratch
            # Digested outside the lock: ``_corpus_sha256`` snapshots
            # the directory through ``_test_data``, which takes the
            # same lock -- computing it inside would self-deadlock.
            scratch_sha = _corpus_sha256(["1000XXXX.asm"])
            with _CORPUS_LOCK:
                saved_count = _CORPUS_COUNT
                saved_sha = _CORPUS_SHA256
                saved_texts = dict(_TEXTS)
                saved_blobs = dict(_BLOBS)
                _CORPUS_COUNT = 1
                _CORPUS_SHA256 = scratch_sha
                _TEXTS.clear()
                _BLOBS.clear()
            try:
                probe = unittest.TestCase()
                _assert_corpus_pinned(probe, ["1000XXXX.asm"])
                _reverify_corpus_pinned()
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("MOV EBX, 2\nRET\n")
                self.assertEqual(_read("1000XXXX.asm"), "MOV EBX, 2\nRET\n")
                with self.assertRaisesRegex(AssertionError, "corpus changed during the test"):
                    _reverify_corpus_pinned()
            finally:
                with _CORPUS_LOCK:
                    _TEST_DATA = saved_data
                    _CORPUS_COUNT = saved_count
                    _CORPUS_SHA256 = saved_sha
                    _TEXTS.clear()
                    _TEXTS.update(saved_texts)
                    _BLOBS.clear()
                    _BLOBS.update(saved_blobs)

    def test_non_regular_asm_entries_are_not_corpus(self):
        """Non-regular and nested snippet entries never list as corpus.

        A directory, FIFO or broken symlink named ``*.asm`` holds no
        corpus bytes -- hashing the directory would fail cryptically
        and opening the FIFO would block -- while a symlink to a
        regular file lists and reads through, as the import path
        does.  The pin constants are not consulted here, only the
        listing the pin and every pick read.  The unpinned check is
        pinned beside it: the import walk classifies the FIFO and
        the broken symlink as files to open and descends into the
        ``dir.asm`` directory, so each entry must be named there --
        that refusal, by name and without opening the FIFO, is what
        keeps a planted non-corpus entry from passing the pin
        silently.
        """
        global _TEST_DATA
        with tempfile.TemporaryDirectory() as scratch:
            with open(os.path.join(scratch, "real.asm"), "w", encoding="utf-8") as handle:
                handle.write("MOV EAX, 1\nRET\n")
            os.symlink(os.path.join(scratch, "real.asm"), os.path.join(scratch, "linked.asm"))
            os.mkdir(os.path.join(scratch, "dir.asm"))
            with open(
                os.path.join(scratch, "dir.asm", "inner.txt"), "w", encoding="utf-8"
            ) as handle:
                handle.write("MOV EAX, 1\nRET\n")
            os.symlink(os.path.join(scratch, "missing.asm"), os.path.join(scratch, "broken.asm"))
            unpinned = ["broken.asm", os.path.join("dir.asm", "inner.txt")]
            if hasattr(os, "mkfifo"):
                os.mkfifo(os.path.join(scratch, "fifo.asm"))
                unpinned.append("fifo.asm")
            with _CORPUS_LOCK:
                saved_data = _TEST_DATA
                _TEST_DATA = scratch
            try:
                self.assertEqual(_corpus_files(), ["linked.asm", "real.asm"])
                self.assertEqual(_read("linked.asm"), "MOV EAX, 1\nRET\n")
                self.assertEqual(_unpinned_importable_files(_corpus_files()), sorted(unpinned))
            finally:
                with _CORPUS_LOCK:
                    _TEST_DATA = saved_data


class TestCorpusHelpersUnderConcurrency(_SwapSerializedTestCase):
    """Listing and reads stay consistent under concurrent callers/swaps."""

    def test_stale_listing_cannot_overwrite_fresher_canonical(self):
        """A thread stalled in ``listdir`` never replaces a newer listing.

        Thread A lists directory v1 and stalls inside the listing.
        The main thread then probes ``_CORPUS_LOCK``: if it can take
        the lock (the listing ran outside it), it swaps ``_TEST_DATA``
        to v2, lets thread B complete, and only then releases A -- so
        a stale A overwrites B's canonical listing deterministically.
        If the probe finds the lock held (A holds it across its listing),
        A is released first, then the swap and B run, leaving v2's
        listing canonical.  Either way the final canonical listing
        must match the current ``_TEST_DATA``.  Events and one lock
        probe, no sleep-based ordering.
        """
        global _CORPUS_FILES, _TEST_DATA
        with tempfile.TemporaryDirectory() as dir_v1, tempfile.TemporaryDirectory() as dir_v2:
            for directory, name in ((dir_v1, "a.asm"), (dir_v2, "b.asm")):
                with open(os.path.join(directory, name), "w", encoding="utf-8") as handle:
                    handle.write("x\n")
            with _CORPUS_LOCK:
                saved_data = _TEST_DATA
                saved_files = _CORPUS_FILES
                _TEST_DATA = dir_v1
            entered = threading.Event()
            release = threading.Event()
            real_listdir = os.listdir
            calls = 0
            calls_lock = threading.Lock()

            def fake_listdir(path="."):
                nonlocal calls
                with calls_lock:
                    calls += 1
                    first = calls == 1
                if first:
                    entered.set()
                    release.wait(timeout=10)
                return real_listdir(path)

            results: dict[str, list[str]] = {}

            def lister(tag: str) -> None:
                results[tag] = _corpus_files()

            def run_b() -> None:
                thread_b = threading.Thread(target=lister, args=("b",))
                thread_b.start()
                thread_b.join(timeout=10)
                self.assertFalse(thread_b.is_alive(), "thread B hung")

            thread_a = threading.Thread(target=lister, args=("a",))
            try:
                with patch.object(os, "listdir", fake_listdir):
                    thread_a.start()
                    # Wait until A is stalled inside the listing before
                    # probing: without this the probe races A's start --
                    # a not-yet-scheduled A lets the probe succeed with
                    # the listing outside the lock unproven (and A then
                    # reads ``_TEST_DATA`` after the swap, failing the
                    # ``a.asm`` expectation spuriously).
                    self.assertTrue(entered.wait(timeout=10), "thread A never entered listdir")
                    # Non-blocking probe: ``entered`` fired inside the
                    # listing, so at this point A either holds
                    # ``_CORPUS_LOCK`` across that listing (the fix --
                    # held until ``release`` below) or never took it
                    # (the bug -- free immediately).  The lock state
                    # cannot change while A is stalled and only this
                    # thread releases it, so the probe's answer is
                    # already final: a timed wait here would only spend
                    # its whole timeout on the correct path (1s of this
                    # suite) without distinguishing anything a
                    # non-blocking attempt does not.
                    # pylint: disable-next=consider-using-with
                    probed = _CORPUS_LOCK.acquire(blocking=False)
                    if probed:
                        try:
                            _TEST_DATA = dir_v2
                        finally:
                            _CORPUS_LOCK.release()
                        run_b()
                        release.set()
                    else:
                        release.set()
                        thread_a.join(timeout=10)
                        self.assertFalse(thread_a.is_alive(), "thread A hung")
                        with _CORPUS_LOCK:
                            _TEST_DATA = dir_v2
                        run_b()
                    thread_a.join(timeout=10)
                    self.assertFalse(thread_a.is_alive(), "thread A hung")
                self.assertEqual(results.get("a"), ["a.asm"])
                self.assertEqual(results.get("b"), ["b.asm"])
                with _CORPUS_LOCK:
                    canonical = list(_CORPUS_FILES) if _CORPUS_FILES is not None else None
                    current_data = _TEST_DATA
                self.assertEqual(current_data, dir_v2)
                self.assertEqual(
                    canonical,
                    ["b.asm"],
                    "stale v1 listing overwrote the fresher canonical listing",
                )
            finally:
                release.set()
                thread_a.join(timeout=10)
                with _CORPUS_LOCK:
                    _TEST_DATA = saved_data
                    _CORPUS_FILES = saved_files

    def test_reads_pair_one_directory_snapshot_under_swaps(self):
        """Concurrent ``_TEST_DATA`` swaps never tear a read or blob.

        A flipper thread swaps the corpus directory under
        ``_CORPUS_LOCK`` while this thread repeatedly reads and
        fingerprints the same name present in both directories with
        different bytes.  Every answer must be one directory's intact
        text/fingerprint (either version), never an exception from a
        stamp taken in one directory and bytes read from the other.
        """
        global _TEST_DATA
        text_a = "A" * 100 + "\n"
        text_b = "B" * 170 + "\n"
        with tempfile.TemporaryDirectory() as dir_a, tempfile.TemporaryDirectory() as dir_b:
            for directory, text in ((dir_a, text_a), (dir_b, text_b)):
                with open(os.path.join(directory, "1000XXXX.asm"), "w", encoding="utf-8") as handle:
                    handle.write(text)
            blob_a = _blob_for_text(text_a)
            blob_b = _blob_for_text(text_b)
            with _CORPUS_LOCK:
                saved_data = _TEST_DATA
                saved_texts = dict(_TEXTS)
                saved_blobs = dict(_BLOBS)
                _TEST_DATA = dir_a
                _TEXTS.clear()
                _BLOBS.clear()
            stop = threading.Event()
            flipped = threading.Event()
            flips = 0

            def flipper() -> None:
                nonlocal flips
                global _TEST_DATA
                current = dir_a
                while not stop.wait(0.002):
                    current = dir_b if current == dir_a else dir_a
                    with _CORPUS_LOCK:
                        _TEST_DATA = current
                        flips += 1
                    flipped.set()

            thread = threading.Thread(target=flipper)
            try:
                thread.start()
                # Refuse to judge single-threaded: wait until the
                # flipper has actually swapped once before reading.
                # (Counting flips after the loop instead would race
                # thread scheduling on a warm-cache run and fail an
                # unchanged build whose loop simply finished first.)
                self.assertTrue(
                    flipped.wait(timeout=10),
                    "flipper never swapped the directory; reads ran single-threaded",
                )
                for _iteration in range(100):
                    self.assertIn(_read("1000XXXX.asm"), (text_a, text_b))
                    self.assertIn(_corpus_blob("1000XXXX.asm"), (blob_a, blob_b))
            finally:
                stop.set()
                thread.join(timeout=10)
                self.assertFalse(thread.is_alive(), "flipper thread hung")
                with _CORPUS_LOCK:
                    _TEXTS.clear()
                    _TEXTS.update(saved_texts)
                    _BLOBS.clear()
                    _BLOBS.update(saved_blobs)
                    _TEST_DATA = saved_data
                self.assertGreaterEqual(
                    flips,
                    1,
                    "flipper never swapped the directory; concurrent check ran single-threaded",
                )

    def test_blob_answers_its_own_snapshot_under_swap(self):
        """A blob attempt stamped in A never answers (or stores) B's blob.

        Thread A stamps the file in directory A and stalls before
        deriving its blob; the main thread then swaps ``_TEST_DATA``
        to B and releases it.  Deriving the blob from a fresh
        directory snapshot (instead of the attempt's own) stored
        B's fingerprint under A's stamp -- and a second A-stamped
        attempt, stalled the same way over a B global, confirmed
        that entry against a live blob derived from B and returned
        it without evicting, pairing one directory's stamp with
        the other's fingerprint for every later A caller.  Both
        attempts must answer A's blob here, and A's stamp key must
        hold A's blob afterwards.  Events order the interleaving;
        no sleep-based timing.
        """
        global _TEST_DATA
        text_a = "A" * 100 + "\n"
        text_b = "B" * 170 + "\n"
        with tempfile.TemporaryDirectory() as dir_a, tempfile.TemporaryDirectory() as dir_b:
            for directory, text in ((dir_a, text_a), (dir_b, text_b)):
                with open(os.path.join(directory, "1000XXXX.asm"), "w", encoding="utf-8") as handle:
                    handle.write(text)
            blob_a = _blob_for_text(text_a)
            blob_b = _blob_for_text(text_b)
            with _CORPUS_LOCK:
                saved_data = _TEST_DATA
                saved_texts = dict(_TEXTS)
                saved_blobs = dict(_BLOBS)
                _TEST_DATA = dir_a
                _TEXTS.clear()
                _BLOBS.clear()
            real_stat_key = _stat_key
            gates: dict[str, tuple[threading.Event, threading.Event]] = {
                "miss": (threading.Event(), threading.Event()),
                "hit": (threading.Event(), threading.Event()),
            }
            stalled: set[str] = set()
            stalled_lock = threading.Lock()

            def gated_stat_key(name: str, base: str | None = None) -> tuple[int, int]:
                stamp = real_stat_key(name, base)
                tag = threading.current_thread().name
                if tag in gates and base == dir_a:
                    with stalled_lock:
                        first = tag not in stalled
                        stalled.add(tag)
                    if first:
                        entered, release = gates[tag]
                        entered.set()
                        release.wait(timeout=10)
                return stamp

            results: dict[str, bytes] = {}

            def run_blob(tag: str) -> None:
                results[tag] = _corpus_blob("1000XXXX.asm")

            threads = {
                tag: threading.Thread(target=run_blob, args=(tag,), name=tag) for tag in gates
            }
            # The gated stat is installed by direct assignment below
            # (restored in the finally): ``_corpus_blob`` resolves
            # ``_stat_key`` through the module globals, so patching
            # the module attribute is the seam.
            module_globals = globals()
            saved_stat_key = module_globals["_stat_key"]
            module_globals["_stat_key"] = gated_stat_key
            try:
                # Miss attempt: stamps in A, derives after the swap.
                threads["miss"].start()
                self.assertTrue(
                    gates["miss"][0].wait(timeout=10), "miss attempt never stamped in A"
                )
                with _CORPUS_LOCK:
                    _TEST_DATA = dir_b
                gates["miss"][1].set()
                threads["miss"].join(timeout=10)
                self.assertFalse(threads["miss"].is_alive(), "miss attempt hung")
                self.assertEqual(
                    results.get("miss"),
                    blob_a,
                    "A-stamped miss answered with the swapped-in directory's blob",
                )
                stamp_a = real_stat_key("1000XXXX.asm", dir_a)
                key_a = ("1000XXXX.asm", stamp_a, True, 3, 128)
                with _CORPUS_LOCK:
                    self.assertEqual(
                        _BLOBS.get(key_a),
                        blob_a,
                        "A's stamp key stored the swapped-in directory's blob",
                    )
                # Hit attempt: stamps in A again (global restored),
                # confirms after the swap back to B.
                with _CORPUS_LOCK:
                    _TEST_DATA = dir_a
                threads["hit"].start()
                self.assertTrue(gates["hit"][0].wait(timeout=10), "hit attempt never stamped in A")
                with _CORPUS_LOCK:
                    _TEST_DATA = dir_b
                gates["hit"][1].set()
                threads["hit"].join(timeout=10)
                self.assertFalse(threads["hit"].is_alive(), "hit attempt hung")
                self.assertEqual(
                    results.get("hit"),
                    blob_a,
                    "A-stamped hit confirmed and returned the swapped-in blob",
                )
                with _CORPUS_LOCK:
                    _TEST_DATA = dir_a
                self.assertEqual(
                    _corpus_blob("1000XXXX.asm"),
                    blob_a,
                    "A caller after the swap window answered from B's entry",
                )
                self.assertNotEqual(results.get("hit"), blob_b)
            finally:
                for _entered, release in gates.values():
                    release.set()
                for thread in threads.values():
                    if thread.ident is not None:
                        thread.join(timeout=10)
                module_globals["_stat_key"] = saved_stat_key
                with _CORPUS_LOCK:
                    _TEXTS.clear()
                    _TEXTS.update(saved_texts)
                    _BLOBS.clear()
                    _BLOBS.update(saved_blobs)
                    _TEST_DATA = saved_data


class TestVectorLaneParityOnCorpus(_SwapSerializedTestCase):
    """Batch/object lanes equal scalar bits on real corpus fingerprints.

    Serialized under ``_SWAP_LOCK`` like the swap tests: these tests
    read the pinned corpus through the same helpers, so running one
    inside a swap test's window would grade the scratch directory
    (or fail its pin/cleanup over it) rather than the corpus.
    """

    def test_batch_jaccard_matches_scalar_bits_across_chunks(self):
        """Vectorized batch count/divide equals scalar per blob, bit for bit.

        Candidates span the corpus in stride order (every ninth
        file), plus the edge lanes synthetic blobs rarely produce:
        the query against itself (1.0), an empty code (all-max
        sentinel lanes), and a duplicate of the query.  Chunk sizes
        1, 2, 3 and the default sweep the batching; a chunk size that
        does not divide the candidate count leaves a short final
        batch, so a spare lane stored, appended or read past the end
        fails here when that case arises.

        Non-vacuity: parity alone passes trivially if every picked
        file tokenized empty (all blobs become the same sentinel and
        every lane reads 1.0) or collapsed to one fingerprint.  The
        asserts below require distinct picked blobs and interior,
        zero and edge expected values, so a degenerate corpus fails
        instead of reporting parity over no work.

        The same pick at 97 permutations is a second shape: 128 is a
        power of two, so every ``count / 128`` here is exactly
        representable and a float32 or reassociated batch division
        would land on the same bits as the scalar float64 division.
        At 97 the interior lanes are non-dyadic, and the float32
        non-vacuity assert below (the synthetic pin's guard, applied
        to these real lanes) proves at least one of them would change
        bits under a float32 lane, so this corpus check cannot pass
        over a cheaper division on the dyadic width alone.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        # (permutation count, needs a float32-differing interior lane):
        # the dyadic default keeps its interior/zero/edge asserts; the
        # non-dyadic width adds the float32 guard only.
        for num_perm, float32_guard in ((128, False), (97, True)):
            with self.subTest(num_perm=num_perm):
                picked = files[::9]
                blobs = _corpus_blobs(picked, num_perm=num_perm)
                query = blobs[0]
                # Edge lanes: self-match, empty-code sentinel, exact duplicate.
                candidates = [query, *blobs, _blob_for_text("", num_perm=num_perm), query]
                expected = [minhash_jaccard(query, blob) for blob in candidates]
                self.assertEqual(_float_bits([expected[0]]), _float_bits([1.0]))
                self.assertEqual(_float_bits([expected[-1]]), _float_bits([1.0]))
                self.assertEqual(
                    len(set(blobs)),
                    len(blobs),
                    "picked corpus blobs are not distinct; batch parity would be vacuous",
                )
                self.assertTrue(
                    any(0.0 < value < 1.0 for value in expected),
                    "no interior expected lane; batch parity would be vacuous",
                )
                self.assertTrue(
                    _float_bits([0.0])[0] in _float_bits(expected),
                    "no zero expected lane (incl. the empty-code sentinel candidate)",
                )
                self.assertEqual(
                    _float_bits([expected[-2]]),
                    _float_bits([0.0]),
                    "query vs empty-code sentinel must score 0.0",
                )
                if float32_guard:
                    # Counts re-derived from the lanes themselves, so
                    # the guard reads the same integers the scalar
                    # division divided, never a re-scored ratio.  The
                    # precompiled lane format is fixed for this shape:
                    # rebuilt per blob it re-parses the same
                    # ``>97I`` string, and slicing each blob first
                    # copied the lane bytes the unpack can read in
                    # place (bounds checked by ``unpack_from``).
                    lane_struct = Struct(f">{num_perm}I")
                    lanes = [lane_struct.unpack_from(blob, 8) for blob in candidates]
                    query_lanes = lanes[0]
                    counts = [
                        sum(1 for a, b in zip(query_lanes, lane, strict=True) if a == b)
                        for lane in lanes
                    ]
                    # Bits, not ``==`` on the float list: ``0.0 == -0.0``
                    # would pass this guard over a signed-zero scalar
                    # lane while claiming the counts match (the file's
                    # lanes are compared as raw bits everywhere else).
                    self.assertEqual(
                        _float_bits([count / num_perm for count in counts]),
                        _float_bits(expected),
                        "re-derived counts do not match the scalar lanes; "
                        "float32 guard would grade nothing",
                    )
                    import numpy as np

                    # ``np.float32(num_perm)`` is fixed for this shape:
                    # hoisting it replaces a per-count conversion with
                    # the same divisor object verbatim.
                    num_perm32 = np.float32(num_perm)
                    float32_lanes = [float(np.float32(count) / num_perm32) for count in counts]
                    self.assertNotEqual(
                        _float_bits(float32_lanes),
                        _float_bits(expected),
                        "float32 lanes already match scalar bits at this width; "
                        "bit check would not catch a float32 batch lane",
                    )
                expected_bits = _float_bits(expected)
                for chunk_size in (1, 2, 3, 50_000):
                    with self.subTest(num_perm=num_perm, chunk_size=chunk_size):
                        batch = minhash_jaccard_batch(query, candidates, chunk_size=chunk_size)
                        self.assertEqual(len(batch), len(candidates))
                        self.assertEqual(_float_bits(batch), expected_bits)

    def test_object_jaccard_matches_scalar_bits_on_corpus(self):
        """``MinHash.jaccard`` (count_nonzero lane) equals the scalar ratio.

        The object form counts equal lanes via ``numpy.count_nonzero``
        and divides in float64; the scalar packed form counts via a
        Python sum and divides as ``int/int``.  Both must land on the
        same float64 bits for every corpus pair checked, including a
        zero-match pair.

        Non-vacuity: scalar pairs are collected once first and must
        include an interior value and a zero, so a corpus collapsed
        to one fingerprint (every pair 1.0) fails instead of passing.
        The collected matrix is then reused as the expected lane of
        each object comparison instead of re-scoring every pair a
        second time through ``minhash_jaccard``.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        objects = _corpus_minhashes(picked)
        blobs = [minhash_pack(obj) for obj in objects]
        self.assertEqual(
            len(set(blobs)),
            len(blobs),
            "picked corpus blobs are not distinct; object parity would be vacuous",
        )
        # Blob count is fixed once packed; hoisting it replaces a
        # ``len()`` per pair in both ranges.  Same pairs, same order.
        num_blobs = len(blobs)
        scalar_matrix = [
            [minhash_jaccard(blobs[i], blobs[j]) for j in range(num_blobs)]
            for i in range(num_blobs)
        ]
        scalar_values = [value for row in scalar_matrix for value in row]
        self.assertTrue(
            any(0.0 < value < 1.0 for value in scalar_values),
            "no interior scalar lane; object parity would be vacuous",
        )
        self.assertTrue(
            _float_bits([0.0])[0] in _float_bits(scalar_values),
            "no zero-match pair; the zero lane of object parity is untested",
        )
        # Scalar lanes' bits once (through ``_float_bits``, not a bare
        # ``struct.pack``, so a NaN lane on both sides cannot pass on
        # equal canonical NaN bits): the pair loop below re-reads each
        # scalar lane once per comparison instead of re-packing it.
        scalar_bits = [[_float_bits([value])[0] for value in row] for row in scalar_matrix]
        for i, first in enumerate(objects):
            for j, second in enumerate(objects):
                with self.subTest(pair=(i, j)):
                    self.assertEqual(
                        _float_bits([first.jaccard(second)]),
                        [scalar_bits[i][j]],
                    )

    def test_score_payload_lanes_match_scalar_bits_on_corpus(self):
        """``/score`` interior lanes equal scalar ``score_hybrid`` bits.

        The production ``/score`` loop inlines the weighted sum as
        ``jaccard * 100 * weight + levenshtein * (1 - weight)``; a
        regrouping to ``jaccard * (100 * weight)`` would ship scores a
        few ulps off ``snippet_compare``'s for the same pair and weight.
        Drive the real payload entry point over real corpus texts at a
        weight where the regrouped form is asserted to differ on this
        fixture (non-vacuity), and compare every lane as raw float64
        bits.  A blank candidate rides along so its 0.0 lane stays
        pinned beside the interior lanes.
        """
        from rapidfuzz import fuzz

        from resembl.config import ResemblConfig
        from resembl.scoring import score_hybrid
        from resembl.server import _score_payload

        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        texts = [_read(name) for name in picked]
        config = ResemblConfig()
        weight = 0.8364614512743888
        self.assertGreaterEqual(
            len(texts), 3, "fewer than three corpus picks; /score check would be vacuous"
        )
        source = texts[0]
        candidates = [*texts[1:], source, "   "]
        query_blob = _blob_for_text(
            source,
            num_perm=config.num_permutations,
        )
        expected: list[float] = []
        regrouped_differs = False
        # One precompiled packer for this test: ``Struct(">d")`` is
        # fixed for every lane, so rebuilding it per candidate and per
        # ``_score_bits`` call re-parsed the same format each time.
        pack_lane = Struct(">d").pack
        # Fault-model factors are fixed for this weight: evaluating
        # ``100 * weight`` and ``1 - weight`` once replaces a
        # per-candidate recomputation with the same float values
        # verbatim (the regrouped expression below stays as written).
        regrouped_scale = 100 * weight
        regrouped_complement = 1 - weight
        for text in candidates:
            if not text.strip():
                expected.append(0.0)
                continue
            jaccard = minhash_jaccard(
                query_blob,
                _blob_for_text(text, num_perm=config.num_permutations),
            )
            levenshtein = float(fuzz.ratio(source, text))
            want = score_hybrid(jaccard, levenshtein, weight)
            expected.append(want)
            # Fault model only: the regrouped sum, with the same endpoint
            # snap and clamp ``score_hybrid`` applies.  Without the snap a
            # perfect-match lane at a snap-sensitive weight (0.00011:
            # regrouped 99.99999999999999 vs snapped 100.0) sets
            # ``regrouped_differs`` for the snap, not the regrouping, and
            # the interior guard below passes while grading nothing.
            regrouped_raw = (jaccard * regrouped_scale) + (levenshtein * regrouped_complement)
            if jaccard == 1 and levenshtein == 100:
                regrouped = 100.0
            elif jaccard == 0 and levenshtein == 0:
                regrouped = 0.0
            else:
                regrouped = min(100.0, max(0.0, regrouped_raw))
            if pack_lane(regrouped) != pack_lane(want):
                regrouped_differs = True

        # Scores land in [0.0, 100.0], outside ``_float_bits``' Jaccard
        # bound, so they need their own validating packer here.  A bare
        # pack passes two NaN lanes (canonical bits), two infinite lanes,
        # an ``int``/``bool`` lane against the float lane it packs to
        # (``pack(100) == pack(100.0)``, ``pack(True) == pack(1.0)``), and
        # two lanes wrong the same way outside the domain -- the same
        # defects ``_float_bits`` refuses for Jaccard lanes.
        def _score_bits(values: list[float]) -> list[bytes]:
            bits: list[bytes] = []
            for value in values:
                if isinstance(value, bool) or not isinstance(value, float):
                    raise ValueError(f"non-float score lane: {value!r}")
                if not math.isfinite(value):
                    raise ValueError(f"non-finite score lane: {value!r}")
                if (
                    value < 0.0
                    or value > 100.0
                    or (value == 0.0 and math.copysign(1.0, value) < 0.0)
                ):
                    raise ValueError(f"score lane outside [0.0, 100.0]: {value!r}")
                bits.append(pack_lane(value))
            return bits

        self.assertTrue(
            regrouped_differs,
            "regrouped /score sum already matches scalar bits on this fixture; "
            "interior bit check would be vacuous",
        )
        self.assertTrue(
            any(0.0 < value < 100.0 for value in expected),
            "no interior expected lane; /score bit check would be vacuous",
        )
        self.assertEqual(
            _score_bits([expected[-2]]),
            _score_bits([100.0]),
            "perfect-match corpus lane must stay exact; fixture would be vacuous",
        )
        payload = _score_payload(
            {"source": source, "candidates": candidates, "jaccard_weight": weight},
            config,
        )
        scores = payload["scores"]
        self.assertEqual(
            len(scores),
            len(expected),
            f"/score lanes dropped: {scores!r} vs {expected!r}",
        )
        for index, (got, want) in enumerate(zip(scores, expected, strict=True)):
            self.assertIsNotNone(got, f"/score lane {index} nulled unexpectedly")
            assert got is not None
            self.assertEqual(
                _score_bits([got]),
                _score_bits([want]),
                f"/score lane {index}: interior bits diverged from scalar score_hybrid "
                f"(got {got!r}, want {want!r}, weight {weight!r})",
            )

    def test_score_payload_floor_boundary_lanes_match_on_corpus(self):
        """``/score`` keeps the lane exactly at ``jaccard_floor`` on corpus.

        The interior-lane pin above runs at the default floor ``0.0``,
        where only a zero lane can separate ``jaccard < floor`` from
        ``jaccard <= floor`` -- and no picked corpus candidate scores
        a zero Jaccard against the source, so that off-by-one survives
        there.  The synthetic floor pins sit at ``0.9`` / ``0.999``
        with lanes strictly below or at perfect ``1.0``, never exactly
        on the floor.  Drive the real payload at a floor equal to one
        corpus lane's scalar Jaccard (``texts[1]``: a count over 128
        permutations lands on the dyadic ``0.15625`` exactly): that
        lane must score bit-for-bit like scalar ``score_hybrid``, the
        lane below it (``texts[3]``) and a blank candidate must stay
        ``None`` under the positive floor, and the perfect lane stays
        exactly ``100.0`` beside them.  A ``<=`` cut nulls the
        at-floor lane and fails here; a cut that ignored the floor
        scores the below lane instead of ``None``.

        Non-vacuity: the at-floor lane's scalar bits are asserted
        equal to the floor's bits and the below lane's strictly under
        it before the payload runs, so the fixture cannot pass over
        lanes that merely straddle a floor they never touch.
        """
        from rapidfuzz import fuzz

        from resembl.config import ResemblConfig
        from resembl.scoring import score_hybrid
        from resembl.server import _score_payload

        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        texts = [_read(name) for name in picked]
        config = ResemblConfig()
        self.assertGreaterEqual(
            len(texts), 4, "fewer than four corpus picks; floor check would be vacuous"
        )
        source = texts[0]
        source_blob = _blob_for_text(source, num_perm=config.num_permutations)
        at_floor_text, below_text = texts[1], texts[3]
        at_floor_jaccard = minhash_jaccard(
            source_blob, _blob_for_text(at_floor_text, num_perm=config.num_permutations)
        )
        below_jaccard = minhash_jaccard(
            source_blob, _blob_for_text(below_text, num_perm=config.num_permutations)
        )
        floor = at_floor_jaccard
        self.assertEqual(
            _float_bits([at_floor_jaccard]),
            _float_bits([floor]),
            "at-floor corpus lane drifted off the floor; boundary check would be vacuous",
        )
        self.assertLess(
            below_jaccard,
            floor,
            "below-floor corpus lane no longer sits under the floor; check would be vacuous",
        )
        self.assertTrue(
            0.0 < at_floor_jaccard < 1.0,
            "at-floor lane is an endpoint, not the interior lane this check pins",
        )
        expected_score = score_hybrid(
            at_floor_jaccard,
            float(fuzz.ratio(source, at_floor_text)),
            config.jaccard_weight,
        )
        self.assertTrue(
            0.0 < expected_score < 100.0,
            "at-floor expected lane collapsed to an endpoint; bit check would be vacuous",
        )
        # Scores land in [0.0, 100.0], outside ``_float_bits``' Jaccard
        # bound: validate with the sibling pin's own packer shape so a
        # non-float / non-finite / signed-zero lane cannot pack-equal
        # the expected lane.
        pack_lane = Struct(">d").pack

        def _score_bits(values: list[float]) -> list[bytes]:
            bits: list[bytes] = []
            for value in values:
                if isinstance(value, bool) or not isinstance(value, float):
                    raise ValueError(f"non-float score lane: {value!r}")
                if not math.isfinite(value):
                    raise ValueError(f"non-finite score lane: {value!r}")
                if (
                    value < 0.0
                    or value > 100.0
                    or (value == 0.0 and math.copysign(1.0, value) < 0.0)
                ):
                    raise ValueError(f"score lane outside [0.0, 100.0]: {value!r}")
                bits.append(pack_lane(value))
            return bits

        payload = _score_payload(
            {
                "source": source,
                "candidates": [at_floor_text, below_text, source, "   "],
                "jaccard_floor": floor,
            },
            config,
        )
        scores = payload["scores"]
        self.assertEqual(len(scores), 4, f"/score lanes dropped: {scores!r}")
        self.assertIsNotNone(scores[0], "lane exactly at jaccard_floor was nulled (``<=`` cut?)")
        assert scores[0] is not None
        self.assertEqual(
            _score_bits([scores[0]]),
            _score_bits([expected_score]),
            "at-floor lane bits diverged from scalar score_hybrid",
        )
        self.assertIsNone(scores[1], "lane below jaccard_floor must stay None")
        perfect = scores[2]
        assert perfect is not None
        self.assertEqual(
            _score_bits([perfect]),
            _score_bits([100.0]),
            "perfect-match lane under the floor must stay exactly 100.0",
        )
        self.assertIsNone(scores[3], "blank candidate under a positive floor must stay None")

    def test_object_jaccard_lanes_match_scalar_bits_at_non_dyadic_width(self):
        """Object lanes keep scalar bits at 97 lanes, where float32 diverges.

        The sibling corpus test above runs at the default 128 lanes:
        ``count / 128`` is a dyadic ratio, exactly representable in
        float32 for every count below 128, so a lane form that
        divided (or accumulated) in float32 would still match the
        scalar float64 bits there and that test could not catch it.
        At 97 lanes the same counts land on non-dyadic quotients whose
        float32 rounding differs from float64 (pinned below as the
        non-vacuity guard), so a float32 lane finally moves a bit
        this check compares.  Each corpus pair is compared lane by
        lane as raw float64 bits against integer-count
        ``Fraction`` -- never through a rounded ratio -- and the
        fixture must contain interior counts, a zero lane and a full
        lane, so a collapsed corpus cannot pass vacuously.
        """
        from fractions import Fraction

        import numpy as np

        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        perm = 97
        objects = _corpus_minhashes(picked, num_perm=perm)
        lanes = [obj.digest().tolist() for obj in objects]
        self.assertEqual(
            len({tuple(row) for row in lanes}),
            len(lanes),
            "picked corpus lanes are not distinct; parity would be vacuous",
        )
        # Lane count is fixed once digests are listed; hoisting it
        # replaces a ``len()`` per pair in both ranges.  Same pairs.
        num_lanes = len(lanes)
        counts = [
            [
                sum(1 for a, b in zip(lanes[i], lanes[j], strict=True) if a == b)
                for j in range(num_lanes)
            ]
            for i in range(num_lanes)
        ]
        flat = [count for row in counts for count in row]
        self.assertTrue(
            any(0 < count < perm for count in flat),
            "no interior count lane at 97; float32 parity would be vacuous",
        )
        self.assertTrue(
            any(count == 0 for count in flat),
            "no zero-match lane at 97; signed-zero lane untested",
        )
        self.assertTrue(
            any(count == perm for count in flat),
            "no full-match lane at 97; unity lane untested",
        )
        interior = next(count for count in flat if 0 < count < perm)
        # The divisor is fixed for this width: hoisted once, the
        # float32 guard and the per-lane exact-mean bits divide by
        # the same object verbatim instead of a fresh
        # ``np.float32(perm)`` / ``Fraction`` denominator per lane.
        perm32 = np.float32(perm)
        self.assertNotEqual(
            _float_bits([float(np.float32(interior) / perm32)]),
            _float_bits([float(Fraction(interior, perm))]),
            "float32 quotient already matches scalar bits at 97; "
            "this width would not catch a float32 lane form",
        )
        expected_bits = [
            [_float_bits([float(Fraction(count, perm))])[0] for count in row] for row in counts
        ]
        for i, first in enumerate(objects):
            for j, second in enumerate(objects):
                with self.subTest(pair=(i, j)):
                    self.assertEqual(
                        _float_bits([first.jaccard(second)]),
                        [expected_bits[i][j]],
                    )
        # The zero lane is +0.0 on the object path (``0.0 == -0.0``
        # would pass a lane form that flipped the sign).
        zero_pair = next(
            (i, j) for i, row in enumerate(counts) for j, count in enumerate(row) if count == 0
        )
        self.assertEqual(
            _float_bits([objects[zero_pair[0]].jaccard(objects[zero_pair[1]])]),
            _float_bits([0.0]),
            "zero-match lane at 97 must be +0.0 on the object path",
        )

    def test_short_corpus_files_match_fallback_oracle_below_shingle_width(self):
        """Files shorter than the shingle width fingerprint by the joined fallback.

        No other corpus pick falls below the default width 3 -- the
        ``[::61]`` and ``[::20]`` picks and the head/middle/tail
        positionals carry at least eight tokens, and the ``[::9]``
        batch picks carry at least four (windowed at width 3, never
        fallback) -- so the ``len(tokens) < ngram_size`` branch at the
        default width, fingerprint the joined token string in one
        ``update`` instead of shingle windows, never ran in this
        suite until this test: a fault there (an empty sentinel, a
        windowed fold over too-short tokens) passed every parity test
        over the pinned corpus.  The minima are asserted below from
        the pinned bytes, not assumed from this docstring: an earlier
        wording claimed at least eight tokens for every other pick,
        which the ``[::9]`` picks at four to six tokens already
        falsified -- a reader trusting it could raise a width and
        silently move those picks into the fallback branch.  The
        corpus does carry the shape: a
        2-token file below the default width 3, and 4-token files
        that fall back only at width 5.  Derive both sets from the
        pinned listing by token count, require each shape present,
        and pin every fallback blob byte-for-byte against an
        independent oracle -- a fresh ``MinHash`` fed the joined
        tokens in one ``update`` -- plus bit-exact batch/scalar
        Jaccard lanes over the width-3 blobs.  No short blob may
        collapse onto the empty-code sentinel or another short
        file's blob, the 2-token file's blob must be the same join at
        widths 3 and 5, and a 4-token file's width-5 fallback blob
        must differ from its width-3 windowed blob (a parameter-key
        mix in the blob cache would answer one width with the other).

        Non-vacuity: the sets are derived from the pinned bytes, not
        assumed -- a missing shape fails its presence assert, and a
        derived file at or past the width fails its range assert, so
        the fallback comparisons below cannot grade windowed files.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        # Lex only files a cheap, sound lower bound cannot already place
        # at five tokens: each counted line (code before a ``;`` comment,
        # not a ``%``/``#`` preprocessor line, containing an alphanumeric
        # or ``_``) yields at least one token, so five counted lines mean
        # at least five tokens and the file is at or past both widths.
        # The bound holds per counted line -- a label, directive, quoted
        # or instruction line each tokenize, and ``;``/``%``/``#`` lines
        # are excluded precisely because they tokenize to nothing -- so
        # no file below width 5 is filtered out; every other file is
        # tokenized exactly as before and classified by its real count.
        # This replaces a full 689-file lex (the pygments pass over
        # ~148k tokens, most of this test's cold time) to classify files
        # whose short shape a line scan settles in milliseconds.
        tokens_by_file: dict[str, list[str]] = {}
        for name in files:
            counted_lines = 0
            for line in _read(name).splitlines():
                code = line.split(";", 1)[0]
                stripped = code.strip()
                if not stripped or stripped[0] in "%#":
                    continue
                if any(char.isalnum() or char == "_" for char in code):
                    counted_lines += 1
                    # Five counted lines already place the file at
                    # or past both widths (the inclusion test below
                    # is ``counted_lines < 5`` and the count only
                    # rises): the remaining lines cannot change
                    # inclusion, so scanning them is work that
                    # cannot reach the output.
                    if counted_lines == 5:
                        break
            if counted_lines < 5:
                tokens_by_file[name] = _tokens_for_file(name)
        # Token counts are fixed once lexed; one count per file serves
        # both width tests verbatim instead of two ``len()`` calls.
        token_count_by_file = {name: len(tokens) for name, tokens in tokens_by_file.items()}
        # Files the bound placed at five tokens or more are absent from
        # ``token_count_by_file`` by construction; ``.get`` with the
        # width-5 default keeps them out of both short sets below.
        below_default = [name for name in files if token_count_by_file.get(name, 5) < 3]
        below_five = [name for name in files if 3 <= token_count_by_file.get(name, 5) < 5]
        self.assertTrue(below_default, "no corpus file below width 3; fallback untested")
        self.assertTrue(below_five, "no corpus file below width 5 at width 3; fallback untested")

        # The docstring's pick minima, machine-checked so the coverage
        # shape cannot move silently: the ``[::61]``/``[::20]`` picks and
        # the head/middle/tail positionals carry at least eight tokens,
        # and every ``[::9]`` batch pick carries at least the default
        # width (windowed, never fallback at width 3).  A ``.get(name,
        # 5)`` default above already places bound-filtered files at five
        # tokens, so a pick the bound placed at five or more passes the
        # eight-token bar only when a real count confirms it -- count
        # those picks exactly instead of trusting the bound.
        def _pick_floor(picked: list[str], floor: int, label: str) -> None:
            for name in picked:
                self.assertGreaterEqual(
                    _token_count(name),
                    floor,
                    f"{label} pick {name} fell below {floor} tokens; the "
                    "fallback-branch coverage shape moved -- update the "
                    "docstring minima in the same commit",
                )

        _pick_floor(files[::61], 8, "[::61]")
        _pick_floor(files[::20], 8, "[::20]")
        _pick_floor([files[0], files[len(files) // 2], files[-1]], 8, "positional")
        _pick_floor(files[::9], 3, "[::9]")
        empty_blob = _blob_for_text("")

        def fallback_blob(name: str) -> bytes:
            oracle = MinHash(num_perm=128)
            oracle.update(" ".join(tokens_by_file[name]).encode("utf8", errors="surrogatepass"))
            return minhash_pack(oracle)

        for ngram_size, names in ((3, below_default), (5, below_default + below_five)):
            blobs = [_corpus_blob(name, ngram_size=ngram_size) for name in names]
            self.assertEqual(len(set(blobs)), len(blobs), "short corpus blobs are not distinct")
            for name, blob in zip(names, blobs, strict=True):
                with self.subTest(corpus_file=name, ngram_size=ngram_size):
                    self.assertLess(len(tokens_by_file[name]), ngram_size)
                    self.assertNotEqual(
                        blob, empty_blob, "short file collapsed onto the empty sentinel"
                    )
                    self.assertEqual(blob, fallback_blob(name))
        # Width-keying: the sub-width-3 file joins identically at both
        # widths, while a 4-token file windows at 3 and falls back at 5.
        joined_name = below_default[0]
        self.assertEqual(
            _corpus_blob(joined_name, ngram_size=3), _corpus_blob(joined_name, ngram_size=5)
        )
        windowed_name = below_five[0]
        self.assertNotEqual(
            _corpus_blob(windowed_name, ngram_size=3), _corpus_blob(windowed_name, ngram_size=5)
        )
        # Batch lanes over the fallback blobs agree with scalar bits.
        # The query is the largest corpus blob and the fallback blobs
        # sit among real corpus candidates, not first: as query (the
        # old shape) the lone sub-shingle blob shares no lane with any
        # real fingerprint, so every lane was an endpoint (1.0 against
        # itself, 0.0 against the rest) and a batch fault on interior
        # counts passed.  Here the fallback blob is a candidate scored
        # against a query carrying interior lanes, so its packed shape
        # is judged by the same counting the interior lanes prove.
        largest = _largest_by_tokens(files)
        candidates = [
            _corpus_blob(largest),
            *_corpus_blobs(below_default, ngram_size=3),
            *_corpus_blobs(files[::61], ngram_size=3),
        ]
        self.assertEqual(
            len(set(candidates)),
            len(candidates),
            "fallback batch candidates not distinct; lane check would be vacuous",
        )
        query = candidates[0]
        expected = [minhash_jaccard(query, blob) for blob in candidates]
        self.assertEqual(
            _float_bits([expected[0]]),
            _float_bits([1.0]),
            "exact-text lane missing; fallback parity would be vacuous",
        )
        self.assertTrue(
            any(0.0 < lane < 1.0 for lane in expected),
            "fallback batch lanes carry no interior lane; count check would be vacuous",
        )
        self.assertEqual(
            _float_bits(minhash_jaccard_batch(query, candidates)),
            _float_bits(expected),
        )

    def test_update_batch_matches_scalar_update_on_corpus_tokens(self):
        """Batched folds over real tokens equal repeated scalar ``update``.

        ``update_batch`` builds the ``(elements, num_perm)`` uint64
        lane matrix and reduces per-lane minima; ``update`` folds one
        element at a time.  Equality is asserted per lane of the
        digest, not via Jaccard, so a transposed or off-by-one lane
        cannot hide behind a forgiving fraction.

        The first/middle/last files tokenize to only a few dozen
        tokens, inside one ``_BATCH_PASS`` pass, so a per-pass fault
        (e.g. resetting the digest between passes) would be invisible
        here.  The largest corpus file by token count is folded
        as well, and its token count must exceed one pass, so the
        multi-pass accumulation on a real token stream is pinned
        here too (the synthetic multi-pass counts live in
        ``tests/test_minhash_equivalence.py``).

        Token count alone does not pin accumulation: a largest file
        rewritten as one short token sequence repeated past a pass
        (the corpus has been rewritten that way before) folds to the
        same digest from its first pass alone, from any single pass
        alone, and under a reset-between-passes fault -- so this test
        also requires the full digest to differ from every single-pass
        digest in the largest file.  A first-pass-only or
        last-pass-only fault then fails here instead of passing over
        repeated padding.  Differing from every single pass does not
        alone pin a middle pass: a pass whose every new lane is
        repeated by a later pass folds away without trace, so a
        skipped middle pass would still match the full digest.  The
        full digest must also differ from the fold with each pass
        dropped in turn, which refuses exactly that corpus: every
        pass must contribute a lane no other pass carries.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        largest = _largest_by_tokens(files)
        for name in (files[0], files[len(files) // 2], files[-1], largest):
            with self.subTest(file=name):
                tokens = _tokens_for_file(name)
                self.assertTrue(tokens, f"{name} tokenized to nothing; lane check would be vacuous")
                # Encoded once: the full, single-pass and without-pass
                # folds below re-fold the same tokens many times, so a
                # fresh encode per fold repeats invariant work verbatim.
                encoded = [token.encode("utf-8") for token in tokens]
                scalar = MinHash(num_perm=128)
                for value in encoded:
                    scalar.update(value)
                full_digest = scalar.digest().tolist()
                if name == largest:
                    self.assertGreater(
                        len(tokens),
                        _BATCH_PASS,
                        f"{name} has {len(tokens)} tokens, inside one "
                        f"_BATCH_PASS ({_BATCH_PASS}); the multi-pass fold is untested",
                    )
                    # The runner-up also clears one pass (4458 > 4096),
                    # so the bar above cannot refuse a stale largest
                    # constant naming it: require the picked file to
                    # strictly out-token the named runner-up, which a
                    # constant naming the runner-up (equality) or any
                    # demoted former argmax fails.
                    # Membership before the comparison: with the
                    # runner-up absent from the listing, a ``0`` on the
                    # right side passes for any largest file (including
                    # a stale pin naming the runner-up itself, then
                    # trivially the largest present).  Refuse the run
                    # instead of grading against an absent file.
                    self.assertIn(
                        _RUNNER_UP_BY_TOKENS,
                        files,
                        f"runner-up {_RUNNER_UP_BY_TOKENS} missing from the listing; "
                        "largest-pick guard would be vacuous",
                    )
                    self.assertGreater(
                        len(tokens),
                        len(_tokens_for_file(_RUNNER_UP_BY_TOKENS)),
                        f"{name} does not out-token runner-up "
                        f"{_RUNNER_UP_BY_TOKENS}; largest pick is stale",
                    )
                    # Every pass must move the digest: the full fold may
                    # equal no single pass's fold.  Prefix-only folding
                    # (dropping later passes) reproduces the first
                    # pass; reset-between-passes reproduces the last.
                    # A middle pass can still hide among them: a pass
                    # whose new lanes a later pass repeats drops away
                    # leaving the full digest unchanged, so skipping
                    # it passes both the single-pass guards and the
                    # production comparison.  Folding with each pass
                    # dropped in turn must therefore differ too --
                    # every pass uniquely contributes a lane.
                    # Pass digests built once and composed (see
                    # ``_pass_digests``): each pass's elements are hashed
                    # once instead of once per guard shape.  The
                    # composed full fold is still checked against the
                    # scalar fold above by the ``batched`` comparison
                    # below, so a pass-split fault fails there.
                    pass_digests = _pass_digests(encoded)
                    for index, single_pass in enumerate(pass_digests):
                        start = index * _BATCH_PASS
                        self.assertNotEqual(
                            full_digest,
                            single_pass,
                            f"{name} full fold equals its pass at token {start} alone; "
                            "multi-pass accumulation is vacuous over this token stream",
                        )
                        self.assertNotEqual(
                            full_digest,
                            _compose_pass_digests(pass_digests[:index] + pass_digests[index + 1 :]),
                            f"{name} full fold equals the fold without its pass at "
                            f"token {start}; that pass contributes no unique lane, "
                            "so a skipped middle pass would pass vacuously",
                        )
                batched = MinHash(num_perm=128)
                batched.update_batch(iter(encoded))
                self.assertEqual(full_digest, batched.digest().tolist())

    def test_weighted_shingle_lanes_match_scalar_expansion_on_corpus(self):
        """Weighted shingle expansion folded in lanes equals scalar folds.

        ``minhash_from_tokens`` expands each shingle to one pseudo-element
        (weight 1) or ``w`` distinct ``base|0`` … ``base|w-1`` elements
        (weight ``w > 1``) and folds them through the ``update_batch``
        lanes; the stored fingerprint is that expansion's per-lane
        minimum, contractually exact.  Every other corpus comparison
        here builds both sides through the same expansion, so a fault
        in it -- numbered from 1, the weight dropped, or the same bytes
        repeated (a no-op under a per-lane minimum) -- changes every
        weighted fingerprint while passing them all.  The reference
        below re-derives the expansion from the documented form and
        folds it with scalar ``update``, one element at a time; the
        weight function itself is pinned by its own unit tests.

        Non-vacuity: each picked file must actually carry weighted
        shingles, and its reference digest must differ from the
        unweighted, ``k+1`` and repeated-bytes fault folds, so the
        comparison cannot pass over an expansion that never expands.
        The largest file at ``ngram_size=5`` also spans more than one
        ``_BATCH_PASS`` pass of expanded inputs, pinning multi-pass
        accumulation through the shingle path, not only over raw tokens.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        largest = _largest_by_tokens(files)
        picks = list(dict.fromkeys((files[0], files[len(files) // 2], files[-1], largest)))

        def folded(inputs: list[bytes]) -> list[int]:
            scalar = MinHash(num_perm=128)
            for item in inputs:
                scalar.update(item)
            return scalar.digest().tolist()

        def expansions(
            weighted_shingles: list[tuple[tuple[str, ...], int]],
        ) -> dict[str, list[bytes]]:
            forms: dict[str, list[bytes]] = {
                "reference": [],
                "unweighted": [],
                "k_plus_one": [],
                "repeated": [],
            }
            for shingle, weight in weighted_shingles:
                base = " ".join(shingle).encode("utf-8", errors="surrogatepass")
                forms["unweighted"].append(base)
                forms["repeated"].extend([base] * (max(1, weight)))
                if weight <= 1:
                    forms["reference"].append(base)
                    forms["k_plus_one"].append(base)
                else:
                    # Suffixes derived from ``weight`` itself, never a
                    # hardcoded ``{0, 1}`` / ``{0, 1, 2}`` split keyed on
                    # today's weight domain being only 1, 2 or 3: a
                    # hardcoded split truncates any future weight above
                    # 3 to three pseudo-elements -- the same truncation
                    # the production ``else`` branch performs -- so the
                    # reference and production lanes would agree on the
                    # wrong fold and this check would pass over it.
                    # Suffix bytes depend only on ``weight``; hoisting
                    # them out of the per-shingle loop avoids re-encoding
                    # the same ``|0``/``|1``/``|2`` bytes for every
                    # weighted shingle (thousands per picked file).
                    with _CORPUS_LOCK:
                        suffixes = _WEIGHT_SUFFIXES_CACHE.get(weight)
                        if suffixes is None:
                            suffixes = tuple(
                                b"|" + str(index).encode("ascii") for index in range(weight)
                            )
                            _WEIGHT_SUFFIXES_CACHE[weight] = suffixes
                    forms["reference"].extend(base + suffix for suffix in suffixes)
                    # Same hoist as the reference suffixes above: the
                    # ``|1``..``|w`` bytes depend only on ``weight``, and
                    # the check-then-act build/store runs under the same
                    # ``_CORPUS_LOCK`` critical section as the reference
                    # cache (without it two concurrent expansions split
                    # the get/build/set sequence the cache comment pins).
                    with _CORPUS_LOCK:
                        kplus_suffixes = _WEIGHT_SUFFIXES_KPLUS_CACHE.get(weight)
                        if kplus_suffixes is None:
                            kplus_suffixes = tuple(
                                b"|" + str(k).encode("ascii") for k in range(1, weight + 1)
                            )
                            _WEIGHT_SUFFIXES_KPLUS_CACHE[weight] = kplus_suffixes
                    forms["k_plus_one"].extend(base + suffix for suffix in kplus_suffixes)
            return forms

        for name in picks:
            tokens = _tokens_for_file(name)
            for ngram_size in (3, 5):
                with self.subTest(file=name, ngram_size=ngram_size):
                    self.assertGreaterEqual(
                        len(tokens), ngram_size, f"{name} too short for {ngram_size}-grams"
                    )
                    # One shingle set serves both the weighted-non-vacuity
                    # pick and the expansion below; building it twice
                    # re-zips the token stream for the same answer.
                    shingle_set = set(zip(*[tokens[i:] for i in range(ngram_size)], strict=False))
                    # Weight each shingle once: the non-vacuity pick and
                    # the expansion below read the same weight, so a
                    # second call per shingle repeats invariant work
                    # (set iteration order is unchanged verbatim).
                    weighted_shingles = [
                        (shingle, _shingle_weight_tokens(shingle)) for shingle in shingle_set
                    ]
                    self.assertTrue(
                        any(weight > 1 for _shingle, weight in weighted_shingles),
                        f"{name} at ngram {ngram_size} has no weighted shingle; check vacuous",
                    )
                    forms = expansions(weighted_shingles)
                    reference = folded(forms["reference"])
                    if name == largest and ngram_size == 5:
                        self.assertGreater(
                            len(forms["reference"]),
                            _BATCH_PASS,
                            f"{name} expands to {len(forms['reference'])} inputs, inside one "
                            f"_BATCH_PASS ({_BATCH_PASS}); multi-pass shingle fold untested",
                        )
                        # Length past one pass alone does not pin
                        # accumulation (the raw-token test above guards
                        # the same fault on its own path): a tail
                        # repeating earlier inputs folds to the first
                        # pass alone, and a whole-pass repeat folds to
                        # any single pass, so a prefix-only or
                        # reset-between-passes ``update_batch`` would
                        # still match the reference over such a stream.
                        # Require the full fold to differ from every
                        # single pass of this expansion, exactly as the
                        # raw-token guard does -- and from the fold
                        # with each pass dropped, whose middle-pass
                        # hole that guard names: a pass repeated by a
                        # later one drops away leaving the reference
                        # unchanged, so skipping it would pass here.
                        pass_digests = _pass_digests(forms["reference"])
                        for index, single_pass in enumerate(pass_digests):
                            start = index * _BATCH_PASS
                            self.assertNotEqual(
                                reference,
                                single_pass,
                                f"{name} at ngram {ngram_size}: reference equals its "
                                f"pass at input {start} alone; multi-pass shingle "
                                "accumulation is vacuous over this token stream",
                            )
                            self.assertNotEqual(
                                reference,
                                _compose_pass_digests(
                                    pass_digests[:index] + pass_digests[index + 1 :]
                                ),
                                f"{name} at ngram {ngram_size}: reference equals the "
                                f"fold without its pass at input {start}; that pass "
                                "contributes no unique lane, so a skipped middle "
                                "pass would pass vacuously",
                            )
                    for fault in ("unweighted", "k_plus_one", "repeated"):
                        # Composed from per-pass digests (see
                        # ``_pass_digests``) instead of a scalar re-fold
                        # per fault form: the guard only needs the fault
                        # fold's digest, and the scalar ``reference``
                        # above stays the anchor a broken batch lane
                        # still fails against via ``production`` below.
                        self.assertNotEqual(
                            reference,
                            _compose_pass_digests(_pass_digests(forms[fault])),
                            f"{name} at ngram {ngram_size}: reference equals its {fault} fold; "
                            "weighted expansion is vacuous over this token stream",
                        )
                    production = minhash_from_tokens(tokens, ngram_size, num_perm=128)
                    self.assertEqual(reference, production.digest().tolist())

    def test_reindex_worker_batch_matches_sequential_packed_on_corpus(self):
        """The pooled reindex worker's batch equals sequential packed bytes.

        ``_reindex_prepare`` is the pure worker ``db_reindex`` submits to
        its process pool in bands of ``batch_size`` codes; its output
        list is zipped positionally against the batch's rows, so a
        reordered, dropped or duplicated lane writes one snippet's
        fingerprint onto another.  The contract is exact (stored blobs
        are byte-identical to the sequential recomputation), so every
        blob is compared byte-for-byte, in order, against sequential
        ``code_create_minhash`` + ``minhash_pack`` -- never through a
        Jaccard, which would forgive a swapped pair of near-identical
        fingerprints.  Batch shapes cover a single code (fewer rows
        than workers), an odd count leaving a short final batch in the
        caller, and the largest file alone at a wider n-gram.

        Non-vacuity: the picked codes must pack to distinct blobs, so
        a worker that replayed its first lane (or reversed its batch)
        cannot pass; the distinctness assert is what makes the
        positional comparison a real one.  The single-code shapes are
        the exception that proves the length half only: with one row,
        distinctness, replay and reversal are all vacuous (one blob is
        always "distinct"), so those subTests pin only that the worker
        returns exactly that code's blob -- neither dropped nor
        duplicated into a second lane.  Order and replay faults are
        pinned by the multi-code shapes, whose distinctness assert is
        not vacuous.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        largest = _largest_by_tokens(files)
        picked = list(dict.fromkeys((files[0], files[len(files) // 2], files[-1], largest)))
        codes = [_read(name) for name in picked] + [""]
        # ``codes[:1]`` and ``codes[:3]`` are prefixes of the full batch,
        # and the largest file's code is already ``codes[-2]``: reusing
        # the one read list keeps a single read per picked file instead
        # of re-reading the largest file a second time for its solo shape.
        shapes = (
            (codes, 3, 128),
            (codes[:1], 3, 128),
            (codes[:3], 3, 128),
            ([codes[-2]], 5, 128),
            (codes, 5, 97),
        )
        # Expected blobs per distinct ``(ngram_size, num_perm)`` shape,
        # built once over the full code list: the prefix shapes are
        # prefixes of it and the singleton shape is its ``codes[-2]``
        # lane, so re-fingerprinting each shape's codes re-derived the
        # same blobs up to three times over.  Membership is by identity
        # of position in ``codes``, never by prefix length alone.
        expected_by_shape = {
            shape: [_blob_for_text(code, ngram_size=shape[0], num_perm=shape[1]) for code in codes]
            for shape in dict.fromkeys(
                (ngram_size, num_perm) for _c, ngram_size, num_perm in shapes
            )
        }
        code_index = {id(code): index for index, code in enumerate(codes)}
        for batch_codes, ngram_size, num_perm in shapes:
            with self.subTest(count=len(batch_codes), ngram_size=ngram_size, num_perm=num_perm):
                expected = [
                    expected_by_shape[(ngram_size, num_perm)][code_index[id(code)]]
                    for code in batch_codes
                ]
                self.assertEqual(
                    len(set(expected)),
                    len(expected),
                    "expected blobs are not distinct; positional batch check would be vacuous",
                )
                self.assertEqual(_reindex_prepare((batch_codes, ngram_size, num_perm)), expected)

    def test_banded_reindex_matches_sequential_bytes_on_corpus(self):
        """Pooled ``db_reindex`` bands equal one-thread bytes on corpus rows.

        ``_reindex_prepare`` alone (above) pins the pure worker; this
        pins the banding around it: ``db_reindex`` with ``jobs > 1``
        splits rows (keyset order) into ``batch_size`` bands submitted
        to its process pool and applies each band's blobs positionally,
        so a dropped short tail, a band starting one row late, a
        silently sequential fallback (no submit), or completion-order
        application writes one snippet's fingerprint onto another (or
        leaves noise) while reporting full success.  The synthetic
        banded pins live elsewhere; here the rows are real corpus
        files (including the largest by tokens), destinations are
        pre-filled with noise, and the expected blobs are the
        sequential packed recomputation, compared byte-for-byte.

        The pool is a counting inline executor (each submit runs
        ``_reindex_prepare`` on the submitting thread and records its
        job once, in submission order), so the banded path provably
        ran: every batch of ``ceil(rows / batch_size)`` must be
        submitted exactly once, the submitted codes must concatenate
        to the keyset row order, and ``num_reindexed`` must equal the
        row count -- a sequential fallback submits nothing and fails
        the count instead of comparing one-thread code with itself.
        Shapes cover an odd count leaving a 1-row final band, fewer
        rows than workers (``jobs=8`` over 5 rows, still parallel
        because the gate is ``rows > batch_size``), a 3-row shape, and
        a shape whose batch count reaches the in-flight cap
        (``ceil(rows / batch_size) >= 2 * jobs``): every shorter
        shape drains only through the trailing ``while in_flight``
        loop, so an in-loop ``popleft``/apply fault (wrong batch
        applied when the cap first fills) would pass all of them
        vacuously.  The cap shape's applications go through that
        in-loop branch, which the positional byte check grades.

        Non-vacuity: picked corpus blobs must be distinct, so a
        replayed or reversed band cannot pass positionally; the
        sequential worker is itself pinned against the expected blobs
        first, so the banded comparison never grades itself.

        ``db_reindex`` re-fingerprints the *stored* code, which on
        the import path is ``snippet_prepare``'s normalized text,
        not the on-disk bytes read here.  The rows below store the
        verbatim text (as the raw-find test pins per row), so that
        equivalence is asserted per row before any band runs:
        without it, a pick whose normalization is not the identity
        would pass banded-versus-sequential over verbatim text
        while neither side matches what ``resembl import`` stored.
        """
        from sqlmodel import Session, SQLModel, create_engine, select

        class _InlineCountingExecutor(concurrent.futures.ProcessPoolExecutor):
            """Pool stand-in: runs submits inline; records each job once."""

            # pylint: disable=arguments-differ,super-init-not-called,unused-argument
            def __init__(self, *args: object, **kwargs: object) -> None:
                self.submitted: list[object] = []
                # ``db_reindex`` constructs the pool with
                # ``max_workers=jobs`` (and an ``mp_context`` this
                # stand-in drops).  Record the requested width so the
                # shape loop below can refuse a construction that
                # asked for a different width: ignoring it would
                # grade inline sequential submits as the banded pool
                # the shape names, whatever width was requested.
                self.requested_workers: object = kwargs.get("max_workers")
                self.requested_context: object = kwargs.get("mp_context")

            def submit(self, fn, *args, **kwargs):
                """Record *args* once, then run the worker inline."""
                self.submitted.append(args[0] if args else None)
                fut: concurrent.futures.Future = concurrent.futures.Future()
                try:
                    fut.set_result(fn(*args, **kwargs))
                except BaseException as exc:  # pylint: disable=broad-exception-caught
                    fut.set_exception(exc)
                return fut

            def shutdown(self, wait: bool = True, **kwargs: object) -> None:
                """No workers to stop; keep the ``ProcessPoolExecutor`` shape."""
                return

            # pylint: enable=arguments-differ,super-init-not-called,unused-argument

        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        largest = _largest_by_tokens(files)
        # 11 picked rows: the four positional picks of the worker test
        # above plus the next corpus files in sorted order, so the
        # odd shape (11 at batch_size 5 -> bands 5, 5, 1) and its
        # prefixes (5 at batch_size 2, 3 at batch_size 2) all read
        # distinct real token streams.  ``dict.fromkeys`` dedupes the
        # largest file if it is already among the positional picks.
        picked = list(
            dict.fromkeys((files[0], files[len(files) // 2], files[-1], largest, *files[1:14]))
        )[:13]
        # Identity, not just count: ``len == 13`` also passes when the
        # largest file duplicates a positional pick (``dict.fromkeys``
        # dedupes it) and the slice backfills from ``files[1:14]`` --
        # the first/middle/last coverage this shape exists to pin
        # would silently narrow to fewer distinct positions while the
        # count still reads 13.  Require each positional pick present.
        for positional in (files[0], files[len(files) // 2], files[-1], largest):
            self.assertIn(
                positional,
                picked,
                f"positional pick {positional} missing; banded shapes would narrow",
            )
        self.assertEqual(len(picked), 13, "corpus pick shrank; banded shapes would change")
        texts = [_read(name) for name in picked]
        expected_blobs = [_blob_for_text(text) for text in texts]
        self.assertEqual(
            len(set(expected_blobs)),
            len(expected_blobs),
            "picked corpus blobs are not distinct; banded byte check would be vacuous",
        )
        # (row count, batch_size, jobs): 11 -> 5+5+1 short tail;
        # 5 rows with jobs=8 -> fewer rows than workers;
        # 3 -> 2+1 short tail; 13 at batch_size 2 with jobs=2 -> 7
        # batches against an in-flight cap of 2*jobs=4, so the
        # in-loop drain branch runs (the shapes above never reach
        # it and drain only after the submit loop).  ``parallel``
        # needs jobs > 1 and rows > batch_size, which every shape
        # satisfies.
        for num_rows, batch_size, jobs in ((11, 5, 2), (5, 2, 8), (3, 2, 8), (13, 2, 2)):
            with self.subTest(num_rows=num_rows, batch_size=batch_size, jobs=jobs):
                shape_texts = texts[:num_rows]
                shape_expected = expected_blobs[:num_rows]
                engine = create_engine("sqlite:///:memory:")
                SQLModel.metadata.create_all(engine)
                noise = b"noise-not-a-fingerprint"
                with Session(engine) as session:
                    for index, (name, text) in enumerate(
                        zip(picked[:num_rows], shape_texts, strict=True)
                    ):
                        session.add(
                            Snippet(
                                checksum=f"{index:064d}",
                                names=json.dumps([name]),
                                code=text,
                                minhash=noise,
                                tags="[]",
                                collection=None,
                            )
                        )
                    session.commit()
                    ordered_rows = list(
                        session.exec(select(Snippet).order_by(Snippet.checksum)).all()
                    )
                    seq_codes = [row.code for row in ordered_rows]
                    self.assertEqual(
                        seq_codes,
                        shape_texts,
                        "stored code is not the verbatim pick text; db_reindex "
                        "re-fingerprints stored code, so banded bytes would "
                        "grade a reference the import path never stored",
                    )
                    # The sequential worker must already match the
                    # expected blobs positionally, or the banded
                    # comparison below would grade the wrong reference.
                    self.assertEqual(
                        _reindex_prepare((seq_codes, 3, 128)),
                        shape_expected,
                    )

                    # One counting instance per shape: the factory
                    # binds this shape's holder as a default arg
                    # (evaluated at definition time), never the loop
                    # variable by closure, which ruff B023 refuses.
                    holder: list[_InlineCountingExecutor] = []

                    # pylint: disable=dangerous-default-value  # holder is bound per shape; sharing within one shape is the point
                    def _inline_factory(
                        *args: object,
                        _holder: list[_InlineCountingExecutor] = holder,
                        **factory_kwargs: object,
                    ) -> _InlineCountingExecutor:
                        # Forward the construction ``db_reindex`` made
                        # (``max_workers=jobs``, ``mp_context``) into
                        # the stand-in so its width record is the
                        # requested one, then hand back the one
                        # counting instance this shape grades.
                        stand_in = _InlineCountingExecutor(*args, **factory_kwargs)
                        _holder.append(stand_in)
                        return stand_in

                    # pylint: enable=dangerous-default-value
                    with patch(
                        "concurrent.futures.ProcessPoolExecutor",
                        _inline_factory,
                    ):
                        result = db_reindex(session, batch_size=batch_size, jobs=jobs)
                    self.assertIsNone(result.get("error"), f"banded reindex failed: {result}")
                    self.assertEqual(
                        len(holder),
                        1,
                        f"banded reindex built {len(holder)} pools, want exactly 1",
                    )
                    counting = holder[0]
                    # The pool must have been constructed at the
                    # shape's width: a lambda that returned the
                    # prebuilt stand-in regardless of ``max_workers``
                    # would otherwise pass a ``jobs``-mismatch (a
                    # production ``max_workers=1`` regression) as the
                    # named banded run.
                    self.assertEqual(
                        counting.requested_workers,
                        jobs,
                        f"banded reindex requested max_workers="
                        f"{counting.requested_workers!r}, want {jobs}",
                    )
                    self.assertIsNotNone(
                        counting.requested_context,
                        "banded reindex pool carried no mp_context; the "
                        "spawn-context construction was not exercised",
                    )
                    self.assertEqual(
                        result["num_reindexed"],
                        num_rows,
                        "every row must be reindexed exactly once",
                    )
                    expected_batches = -(-num_rows // batch_size)
                    self.assertEqual(
                        len(counting.submitted),
                        expected_batches,
                        f"{len(counting.submitted)} batches submitted, {expected_batches} "
                        "expected (silent fallback or dropped/duplicated job)",
                    )
                    submitted_codes: list[str] = []
                    for job in counting.submitted:
                        # ``submitted`` is ``list[object]`` (the executor
                        # stand-in records ``args[0]`` generically); pin
                        # the shape here before unpacking it.
                        self.assertIsInstance(job, tuple)
                        job_tuple: tuple[object, ...] = job  # ty: ignore[invalid-assignment]
                        self.assertEqual(len(job_tuple), 3, f"malformed job: {job!r}")
                        self.assertIsInstance(job_tuple[0], list)
                        job_codes: list[str] = job_tuple[0]  # ty: ignore[invalid-assignment]
                        submitted_codes.extend(job_codes)
                    self.assertEqual(
                        submitted_codes,
                        seq_codes,
                        "banded jobs not in row order or not every row once",
                    )
                    session.expire_all()
                    stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
                    expected_by_checksum = {
                        f"{index:064d}": blob for index, blob in enumerate(shape_expected)
                    }
                    self.assertEqual(
                        stored,
                        expected_by_checksum,
                        "banded bytes differ from sequential (noise left = unwritten row)",
                    )
                    self.assertNotIn(noise, stored.values())

    def test_banded_reindex_at_cap_applies_corpus_bands_in_submission_order(self):
        """At-cap corpus bands apply in submission, not completion, order.

        The sibling banded pin above drives its cap shape
        (13 rows at ``batch_size=2, jobs=2``) through a counting
        *inline* executor: every band completes at submit time in
        submission order, so a consumer that applied results in
        completion order (``as_completed``-style) here would apply the
        same bands in the same order and pass -- even though the
        inline shape names the completion-order fault in its docstring.
        This pin drives the same cap-reaching shape over real corpus
        rows (including the largest by tokens) through a fake pool
        that holds every band pending and runs a band only when its
        ``result()`` is first asked for, newest pending band first:
        completion order inside each in-flight window is reversed, so
        applying completions instead of the submission-order deque
        writes one band's fingerprint onto another band's rows while
        the inline pin still passes.  The reverse-completion
        machinery is the synthetic cap pin's; the rows, expected
        blobs and noise are this corpus's, so a lane-order fault that
        only surfaces on real token streams fails here at the cap too.

        Non-vacuity: the shape must reach the cap
        (``ceil(rows / batch_size) >= 2 * jobs``, so the in-loop drain
        branch runs), the pool must finish bands out of submission
        order (asserted on its finish log, or the ordering check is
        vacuous), the sequential worker must already match the
        expected blobs positionally, and picked corpus blobs must be
        distinct so a misapplied band cannot pass.  Every band must
        also be submitted exactly once in keyset row order at
        ``jobs=2`` with destinations pre-filled with noise, so a
        silent sequential fallback or an unwritten row shows as wrong
        bytes instead of grading one-thread code against itself.
        """
        from collections.abc import Callable

        from sqlmodel import Session, SQLModel, create_engine, select

        class _ReverseCompletionFuture(concurrent.futures.Future):
            """Future that finishes later siblings before answering its own result."""

            def __init__(self, pool: _ReverseCompletionPool, index: int) -> None:
                super().__init__()
                self._pool = pool
                self._index = index

            def result(self, timeout: float | None = None) -> object:  # type: ignore[override]
                self._pool.finish_through(self._index)
                return super().result(timeout)

        class _ReverseCompletionPool(concurrent.futures.ProcessPoolExecutor):
            """Pool stand-in: work runs lazily, newest pending band first."""

            # pylint: disable=arguments-differ,super-init-not-called,unused-argument
            def __init__(self, *args: object, **kwargs: object) -> None:
                # Recorded from the *production* construction only:
                # the factory below forwards ``db_reindex``'s
                # ``max_workers``/``mp_context`` into this stand-in, so
                # the asserts grading it observe the width/context the
                # caller actually requested.  Constructing the pool
                # here with ``max_workers=jobs`` and handing it back
                # through a discarding lambda would record the test's
                # own argument instead -- a wrong-width production
                # construction would then pass the width assert over
                # the named banded shape while never having run it.
                self.requested_workers: object = kwargs.get("max_workers")
                self.requested_context: object = kwargs.get("mp_context")
                self.pending: list[
                    tuple[_ReverseCompletionFuture, Callable[..., object], tuple[object, ...]]
                ] = []
                self.submitted: list[object] = []
                self.finished: list[int] = []

            def submit(
                self, fn: Callable[..., object], *args: object, **kwargs: object
            ) -> concurrent.futures.Future:
                self.submitted.append(args[0] if args else None)
                future = _ReverseCompletionFuture(self, len(self.pending))
                self.pending.append((future, fn, args))
                return future

            def finish_one(self, entry: int) -> None:
                future, fn, args = self.pending[entry]
                if future.done():
                    return
                self.finished.append(entry)
                try:
                    value = fn(*args)
                except BaseException as exc:  # pylint: disable=broad-exception-caught
                    future.set_exception(exc)
                else:
                    future.set_result(value)  # type: ignore[arg-type]

            def finish_through(self, index: int) -> None:
                """Finish every band up to *index*, newest first (reverse completion)."""
                for entry in range(len(self.pending) - 1, index - 1, -1):
                    self.finish_one(entry)

            def shutdown(self, wait: bool = True, **kwargs: object) -> None:
                return None

            # pylint: enable=arguments-differ,super-init-not-called,unused-argument

        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        largest = _largest_by_tokens(files)
        picked = list(
            dict.fromkeys((files[0], files[len(files) // 2], files[-1], largest, *files[1:14]))
        )[:13]
        for positional in (files[0], files[len(files) // 2], files[-1], largest):
            self.assertIn(
                positional,
                picked,
                f"positional pick {positional} missing; at-cap shape would narrow",
            )
        self.assertEqual(len(picked), 13, "corpus pick shrank; at-cap shape would change")
        texts = [_read(name) for name in picked]
        expected_blobs = [_blob_for_text(text) for text in texts]
        self.assertEqual(
            len(set(expected_blobs)),
            len(expected_blobs),
            "picked corpus blobs are not distinct; at-cap byte check would be vacuous",
        )
        num_rows, batch_size, jobs = 13, 2, 2
        self.assertGreaterEqual(
            -(-num_rows // batch_size),
            2 * jobs,
            "fixture never reaches the in-flight cap; cap path untested",
        )
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            noise = b"noise-not-a-fingerprint"
            for index, (name, text) in enumerate(zip(picked, texts, strict=True)):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([name]),
                        code=text,
                        minhash=noise,
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            ordered_rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
            seq_codes = [row.code for row in ordered_rows]
            self.assertEqual(
                seq_codes,
                texts,
                "stored code is not the verbatim pick text; db_reindex "
                "re-fingerprints stored code, so at-cap bytes would "
                "grade a reference the import path never stored",
            )
            self.assertEqual(
                _reindex_prepare((seq_codes, 3, 128)),
                expected_blobs,
                "sequential worker already diverges; at-cap check would be vacuous",
            )
            # No prebuilt pool: the factory forwards production's own
            # construction kwargs (``max_workers=jobs``,
            # ``mp_context=spawn``) into the stand-in on the call
            # ``db_reindex`` actually makes, exactly as the inline
            # sibling's factory does, so ``requested_workers`` below
            # grades that call instead of this test's.
            pool_holders: list[_ReverseCompletionPool] = []

            def _reverse_factory(
                *_args: object, **factory_kwargs: object
            ) -> _ReverseCompletionPool:
                stand_in = _ReverseCompletionPool(*_args, **factory_kwargs)
                pool_holders.append(stand_in)
                return stand_in

            progress_seen: list[int] = []
            with patch(
                "concurrent.futures.ProcessPoolExecutor",
                _reverse_factory,
            ):
                result = db_reindex(
                    session,
                    batch_size=batch_size,
                    jobs=jobs,
                    progress=lambda done, _total: progress_seen.append(done),
                )
            self.assertIsNone(result.get("error"), f"at-cap reindex failed: {result}")
            self.assertEqual(
                len(pool_holders),
                1,
                f"at-cap banded reindex built {len(pool_holders)} pools, want exactly 1",
            )
            pool = pool_holders[0]
            self.assertEqual(
                pool.requested_workers,
                jobs,
                f"at-cap reindex requested max_workers="
                f"{pool.requested_workers!r}, want {jobs}; the named banded "
                "shape never ran",
            )
            self.assertIsNotNone(
                pool.requested_context,
                "at-cap banded reindex pool carried no mp_context; the "
                "spawn-context construction was not exercised",
            )
            self.assertEqual(
                result["num_reindexed"], num_rows, "every row must be reindexed exactly once"
            )
            expected_batches = -(-num_rows // batch_size)
            self.assertEqual(
                len(pool.submitted),
                expected_batches,
                f"{len(pool.submitted)} batches submitted, {expected_batches} "
                "expected (silent fallback or dropped/duplicated job)",
            )
            submitted_codes: list[str] = []
            for job in pool.submitted:
                self.assertIsInstance(job, tuple)
                job_tuple: tuple[object, ...] = job  # ty: ignore[invalid-assignment]
                self.assertEqual(len(job_tuple), 3, f"malformed job: {job!r}")
                self.assertIsInstance(job_tuple[0], list)
                job_codes: list[str] = job_tuple[0]  # ty: ignore[invalid-assignment]
                submitted_codes.extend(job_codes)
            self.assertEqual(
                submitted_codes,
                seq_codes,
                "bands not submitted in row order or not every row once",
            )
            self.assertTrue(pool.finished, "fake pool never finished a job")
            self.assertNotEqual(
                pool.finished,
                sorted(pool.finished),
                "fake pool finished bands in submission order; "
                "completion-order fault would pass undetected",
            )
            # Applications must land in submission order, graded on the
            # progress sequence as well as the bytes: a consumer that
            # applies bands positionally but in completion order writes
            # the right bytes to the right rows (each band carries its
            # own rows) while the progress steps run backwards, which
            # the byte compare alone cannot see.  The inline sibling
            # above completes bands in order, so neither grading
            # catches that fault there.
            self.assertEqual(
                progress_seen,
                list(range(batch_size, num_rows + 1, batch_size))
                + ([num_rows] if num_rows % batch_size else []),
                "bands applied out of submission order (progress steps not in batch order)",
            )
            session.expire_all()
            stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
            expected_by_checksum = {
                f"{index:064d}": blob for index, blob in enumerate(expected_blobs)
            }
            self.assertEqual(
                stored,
                expected_by_checksum,
                "at-cap bytes diverged from sequential "
                "(completions applied instead of submission order, or noise left)",
            )
            self.assertNotIn(noise, stored.values())

    def test_band_buckets_match_scalar_slicing_on_corpus(self):
        """LSH band keys equal an independent scalar slicing of the lanes.

        ``band_buckets`` derives each band key by slicing ``4 * r`` bytes
        out of the packed blob at stride ``4 * r``; the reference here
        re-derives the keys from the unpacked uint32 lanes (re-packing
        each band big-endian), so a stride, base or tail fault in the
        slice arithmetic cannot hide by construction.  Shapes cover the
        default ``(25, 5)`` at 128 permutations (tail lanes 125-127
        ignored), the odd-permutation ``(19, 5)`` at 97 (tail lanes
        95-96 ignored), and a wide-band ``(9, 13)`` at threshold 0.8.

        Non-vacuity: picked blobs must pack distinct, and their full
        key lists must be distinct at every shape, so a worker replaying
        one lane's keys (or a stride fault collapsing bands) cannot pass.
        Blob distinctness is asserted once per distinct ``num_perm``
        (outside the shape loop): a blob depends only on ``num_perm``,
        never on the banding threshold, so the ``(128, 0.5)`` and
        ``(128, 0.8)`` shapes share one blob list instead of re-reading
        and re-fingerprinting the same files a second time.
        """
        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        shapes = ((128, 0.5), (97, 0.5), (128, 0.8))
        picked = files[::61]
        # At least two picks, not merely a non-empty list: distinctness
        # below is trivially true of one blob, so a replayed first
        # blob's keys would pass positionally over a single pick.
        self.assertGreaterEqual(
            len(picked), 2, "fewer than two picked blobs; band-key check would be vacuous"
        )
        blobs_by_num_perm = {
            num_perm: _corpus_blobs(picked, num_perm=num_perm)
            for num_perm in dict.fromkeys(num_perm for num_perm, _threshold in shapes)
        }
        for blobs in blobs_by_num_perm.values():
            self.assertEqual(
                len(set(blobs)),
                len(blobs),
                "picked corpus blobs are not distinct; band-key check would be vacuous",
            )
        # The (bands, rows) split each shape is meant to pin, with its
        # unused tail (num_perm - bands * rows lanes the banding
        # ignores).  Asserted exactly below: the reference slicing is
        # derived from whatever ``banding_params`` returns, so it agrees
        # with ``band_buckets`` for *any* split -- including a tail-free
        # ``(32, 4)`` at 128 permutations, where the tail lanes this
        # test exists to cover would silently stop being exercised.
        # Parallel to ``shapes`` (same order), never keyed by the
        # float threshold: a computed threshold (``0.1 + 0.4``-style
        # reassociation, a config parse) need not hash-equal the
        # literal key even when it names the same shape.
        expected_banding = ((25, 5), (19, 5), (9, 13))
        for (num_perm, threshold), want_banding in zip(shapes, expected_banding, strict=True):
            with self.subTest(num_perm=num_perm, threshold=threshold):
                blobs = blobs_by_num_perm[num_perm]
                bands, rows = banding_params(threshold, num_perm)
                self.assertEqual(
                    (bands, rows),
                    want_banding,
                    "banding split drifted from the shape this check pins",
                )
                self.assertLess(
                    bands * rows,
                    num_perm,
                    "banding now uses every lane; the ignored-tail lanes are untested",
                )
                # Lane/band formats precompiled once for this shape
                # (``(num_perm, rows)`` fix them): rebuilding the
                # format string and re-parsing it per blob (and
                # slicing each blob before unpacking) repeated
                # invariant work the precompiled ``Struct`` reads in
                # place, with ``unpack_from`` bounds-checking the
                # lane bytes instead of the slice.
                lane_struct = Struct(f">{num_perm}I")
                lanes = [lane_struct.unpack_from(blob, 8) for blob in blobs]
                band_struct = Struct(f">{rows}I")
                expected = [
                    [
                        band_struct.pack(*band).hex()
                        for band in (lane[i * rows : (i + 1) * rows] for i in range(bands))
                    ]
                    for lane in lanes
                ]
                self.assertEqual(
                    len({tuple(keys) for keys in expected}),
                    len(expected),
                    "expected band-key lists are not distinct; band check would be vacuous",
                )
                for blob, want in zip(blobs, expected, strict=True):
                    self.assertEqual(band_buckets(blob, num_perm, bands, rows), want)

    def test_average_similarity_lanes_match_exact_mean_on_corpus(self):
        """Pairwise-lane average similarity equals the exact rational mean.

        ``db_calculate_average_similarity`` counts equal lanes over all
        pairs in numpy lanes and divides once; the reference sums the
        same integer counts per pair and divides via :class:`Fraction`,
        so a float reassociation (a blocked pairwise float sum, whose
        last bit depends on the build's reduction blocking) fails at the
        non-dyadic permutation count used here.  Bit comparison, not a
        tolerance: the mean is contractually exact.

        Corpus rows are stored at 100 permutations (non-power-of-two, so
        per-pair values are non-dyadic).  Over this stride the naive
        float-sum mean lands a last bit away from the exact mean
        (asserted below), so the check cannot pass on a reassociated
        float lane.

        Non-vacuity: blobs distinct, the mean interior, and at least one
        interior and one zero pair, so a collapsed corpus (every value
        1.0 or 0.0) fails instead of passing.
        """
        from sqlmodel import Session, SQLModel, create_engine

        from resembl.diagnostics import db_calculate_average_similarity

        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        picked = files[::20]
        texts = [_read(name) for name in picked]
        # One width for every site below (blob shape, unpack format,
        # per-pair division, exact-mean denominator): hand-inlining
        # ``100`` at each site lets a one-site width edit leave the
        # reference mean computing ``count / 100`` over lanes of a
        # different width -- a wrong expected value, not a loud one.
        num_perm = 100
        blobs = _corpus_blobs(picked, num_perm=num_perm)
        self.assertEqual(
            len(set(blobs)),
            len(blobs),
            "picked corpus blobs are not distinct; average-similarity check would be vacuous",
        )
        # Lane format precompiled once for this width (as at the other
        # lane-unpack sites): rebuilding ``Struct(f">{num_perm}I")``
        # per blob re-parsed the same format string for every blob.
        lane_struct = Struct(f">{num_perm}I")
        lanes = [lane_struct.unpack_from(blob, 8) for blob in blobs]
        # Blob count is fixed once lanes are built; hoisting it replaces
        # a ``len()`` per pair in the nested ranges below.  Same pairs,
        # same order, same counts.
        num_blobs = len(blobs)
        # One pairwise pass yields both the integer lane counts (the
        # exact-mean numerator) and the per-pair values (the naive-mean
        # input and the interior/zero non-vacuity picks): ``count / num_perm``
        # is the same correctly rounded int/int division
        # ``minhash_jaccard`` performs, so the pair lanes are bit-identical
        # without a second O(pairs x lanes) rescore.
        pair_counts = [
            sum(1 for a, b in zip(lanes[i], lanes[j], strict=True) if a == b)
            for i in range(num_blobs)
            for j in range(i + 1, num_blobs)
        ]
        pair_values = [count / num_perm for count in pair_counts]
        # ``len(blobs) < 2`` leaves zero pairs: both divisions below
        # (the exact-mean ``Fraction`` and the naive float mean) divide
        # by the pair count, so name the degenerate pick instead of
        # leaking a bare ``ZeroDivisionError`` from either one.  Named
        # before the pair-value asserts: over zero pairs they would
        # fire first with a misleading interior/zero message.
        self.assertGreaterEqual(
            len(blobs), 2, "fewer than two blobs; no pair to average, check would be vacuous"
        )
        self.assertTrue(
            any(0.0 < value < 1.0 for value in pair_values),
            "no interior pair; average-similarity check would be vacuous",
        )
        self.assertTrue(
            _float_bits([0.0])[0] in _float_bits(pair_values),
            "no zero pair; the zero lane of the mean is untested",
        )
        total = sum(pair_counts)
        expected = float(Fraction(total, num_perm * (num_blobs * (num_blobs - 1) // 2)))
        self.assertTrue(0.0 < expected < 1.0, "exact mean is not interior; check would be vacuous")
        # The reassociated float mean must not already equal the exact
        # mean over this corpus, or the bit check below could not catch
        # a float-lane regression.  Compared through ``_float_bits``,
        # not a bare ``struct.pack``: a NaN naive lane packs canonically
        # and would read as merely "not equal" (or, against a NaN
        # production lane below, as equal) instead of failing loudly.
        naive = sum(pair_values) / len(pair_values)
        self.assertNotEqual(
            _float_bits([naive]),
            _float_bits([expected]),
            "naive float mean already equals the exact mean over this corpus; "
            "the bit check would not catch a reassociated float lane",
        )

        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            for index, (name, blob, text) in enumerate(zip(picked, blobs, texts, strict=True)):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([name]),
                        code=text,
                        minhash=blob,
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            result = db_calculate_average_similarity(session, sample_size=1000)
        # Through ``_float_bits`` for the same reason as the naive lane
        # above: a bare ``struct.pack`` compares a NaN production lane
        # bit-equal to a NaN expected lane and an out-of-range lane
        # (``2.0``) equal if both sides err alike.
        # A ``None`` lane here (fewer than two usable rows) is a defect
        # over this multi-row corpus, not a parity match: name it before
        # the bit check instead of letting it pack-fail opaquely. The
        # ``assert`` form (not ``assertIsNotNone``) narrows for ty.
        assert result is not None, "average similarity is None over the picked corpus"
        self.assertEqual(_float_bits([result]), _float_bits([expected]))

    def test_average_similarity_mixed_sample_matches_genuine_mean_on_corpus(self):
        """Mixed genuine/corrupt/stale sample equals the genuine-only mean.

        The clean-sample pin above stores only well-formed blobs at the
        sample width, so its lanes never pass through the drop cut:
        a fault that scored a corrupt blob's bytes (or a stale-width
        row) as a spare lane would move the joined lanes' mean while
        that pin still passes.  Here genuine perm-100 corpus lanes sit
        beside a corrupt blob and a stale perm-64 blob (checksummed
        last, so checksum order puts both drops after the genuine
        rows); the reference is the exact rational mean over the
        genuine rows only, compared as raw float64 bits, and the
        sampled count must name only those rows.
        """
        from sqlmodel import Session, SQLModel, create_engine

        from resembl.diagnostics import _similarity_estimate

        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        picked = files[::20]
        texts = [_read(name) for name in picked]
        num_perm = 100
        blobs = _corpus_blobs(picked, num_perm=num_perm)
        self.assertEqual(
            len(set(blobs)),
            len(blobs),
            "picked corpus blobs are not distinct; mixed-sample check would be vacuous",
        )
        lane_struct = Struct(f">{num_perm}I")
        lanes = [lane_struct.unpack_from(blob, 8) for blob in blobs]
        num_blobs = len(blobs)
        self.assertGreaterEqual(
            len(blobs), 2, "fewer than two blobs; no pair to average, check would be vacuous"
        )
        pair_counts = [
            sum(1 for a, b in zip(lanes[i], lanes[j], strict=True) if a == b)
            for i in range(num_blobs)
            for j in range(i + 1, num_blobs)
        ]
        pair_values = [count / num_perm for count in pair_counts]
        self.assertTrue(
            any(0.0 < value < 1.0 for value in pair_values),
            "no interior pair; mixed-sample check would be vacuous",
        )
        self.assertTrue(
            _float_bits([0.0])[0] in _float_bits(pair_values),
            "no zero pair; the zero lane of the mean is untested",
        )
        total = sum(pair_counts)
        expected = float(Fraction(total, num_perm * (num_blobs * (num_blobs - 1) // 2)))
        self.assertTrue(0.0 < expected < 1.0, "exact mean is not interior; check would be vacuous")
        # Non-vacuity: scoring the stale row as a genuine lane would
        # move the mean, so a scored-stale fault cannot pass below.
        # The fault model sums exact per-pair jaccards, so each unit
        # converts at its own width: a stale count of 32 over its 64
        # lanes is a 1/2 jaccard, not the 32/100 the genuine-width
        # denominator would record -- dividing the stale counts by
        # ``num_perm`` understates every stale pair (0.32 for 0.5)
        # and models a scored-stale fault that never existed.
        stale_num_perm = 64
        stale_blob = _corpus_blob(picked[0], num_perm=stale_num_perm)
        stale_lanes = Struct(f">{stale_num_perm}I").unpack_from(stale_blob, 8)
        stale_counts = [
            sum(1 for a, b in zip(row[:stale_num_perm], stale_lanes, strict=True) if a == b)
            for row in lanes
        ]
        with_stale = float(
            (
                Fraction(total, num_perm)
                + sum(Fraction(count, stale_num_perm) for count in stale_counts)
            )
            / (len(pair_counts) + num_blobs)
        )
        self.assertNotEqual(
            _float_bits([with_stale]),
            _float_bits([expected]),
            "scoring the stale lane would not move the mean; drop check would be vacuous",
        )
        naive = sum(pair_values) / len(pair_values)
        self.assertNotEqual(
            _float_bits([naive]),
            _float_bits([expected]),
            "naive float mean already equals the exact mean over this corpus; "
            "the bit check would not catch a reassociated float lane",
        )

        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            for index, (name, blob, text) in enumerate(zip(picked, blobs, texts, strict=True)):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([name]),
                        code=text,
                        minhash=blob,
                        tags="[]",
                        collection=None,
                    )
                )
            session.add(
                Snippet(
                    checksum="e" * 64,
                    names=json.dumps(["stale"]),
                    code=texts[0],
                    minhash=stale_blob,
                    tags="[]",
                    collection=None,
                )
            )
            session.add(
                Snippet(
                    checksum="f" * 64,
                    names=json.dumps(["corrupt"]),
                    code="MOV EAX, 1",
                    minhash=b"not-packed",
                    tags="[]",
                    collection=None,
                )
            )
            session.commit()
            result, sampled = _similarity_estimate(session, sample_size=1000)
        self.assertEqual(
            sampled,
            num_blobs,
            f"sampled count {sampled} must name only the genuine lanes ({num_blobs}), "
            "not the corrupt/stale drops",
        )
        assert result is not None, "mixed-sample similarity is None over the picked corpus"
        self.assertEqual(_float_bits([result]), _float_bits([expected]))

    def test_average_similarity_width_tie_keeps_earliest_width_on_corpus(self):
        """A width tie in the similarity sample keeps the earliest width.

        ``_similarity_estimate`` keeps only blobs at the sample's
        majority permutation count, and its docstring rule for a tie
        is earliest-width-wins: ``max`` over the width counts in
        insertion (checksum) order, so with two blobs at each width
        the width seen first decides which pair is averaged.  The
        mixed-sample pin above has a clear majority (every genuine
        row at one width), so a tie-break fault -- widest-wins or
        narrowest-wins (a ``max`` keyed on the length instead of
        the count), or last-wins -- passes it while averaging the
        wrong pair here.  Drive both orders: perm-100 pair
        checksummed first must average at 100 lanes, perm-64 pair
        first at 64, each as raw float64 bits against the exact
        rational mean of that pair alone, with the sampled count
        naming only the kept pair.  Non-vacuity: the two widths'
        pair means must differ on this corpus pair (asserted), so
        whichever width a fault keeps, its bits move.

        The same entry point's ``sample_size`` guard rides along:
        a bool, non-integer or sub-1 size must raise ``ValueError``
        before any lane is read -- ``True`` would sample one row,
        ``0``/negative would sample nothing (or, at the SQL
        ``LIMIT``, everything), and a float/NaN would truncate or
        compare false against every count.  Dropping the guard
        passes every pin above, which all pass a valid size.

        A clear-majority stale-first shape rides along beside the
        tie: one perm-64 row checksummed ahead of the genuine
        perm-100 rows, where a first-lane-width fault (keeping the
        width of the first blob instead of the majority) would
        keep the single stale row, answer ``(None, 1)``, and never
        average the genuine pairs -- while the mixed pin above,
        whose stale row checksums last, passes it verbatim.  The
        genuine rows are the mixed pin's own stride pick, so the
        expected mean is the exact rational mean over those rows
        alone, and scoring the stale row is asserted to move it
        (non-vacuity, as in the mixed pin).
        """
        from typing import Any, cast

        from sqlmodel import Session, SQLModel, create_engine

        from resembl.diagnostics import _similarity_estimate

        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        # First two picks of the mixed pin's stride family, kept
        # positional (never keyed by name): the pair below is the
        # first/middle corpus pair, so a corpus change that swaps
        # which files these name is caught by the pin above, and
        # the differing-means guard below refuses a pair whose two
        # widths happen to agree.
        picked = [files[0], files[37]]
        self.assertEqual(len(picked), 2, "corpus pick shrank; width-tie shapes would change")
        texts = [_read(name) for name in picked]
        pair_blobs = {perm: _corpus_blobs(picked, num_perm=perm) for perm in (100, 64)}
        all_blobs = pair_blobs[100] + pair_blobs[64]
        self.assertEqual(
            len(set(all_blobs)),
            len(all_blobs),
            "picked corpus blobs are not distinct; width-tie check would be vacuous",
        )
        expected_by_perm: dict[int, float] = {}
        for perm, blobs in pair_blobs.items():
            lane_struct = Struct(f">{perm}I")
            lanes = [lane_struct.unpack_from(blob, 8) for blob in blobs]
            count = sum(1 for a, b in zip(lanes[0], lanes[1], strict=True) if a == b)
            expected_by_perm[perm] = float(Fraction(count, perm))
        self.assertNotEqual(
            _float_bits([expected_by_perm[100]]),
            _float_bits([expected_by_perm[64]]),
            "perm-100 and perm-64 pair means already agree on this corpus pair; "
            "width-tie check would be vacuous",
        )
        # (earliest width, checksums in order, texts index per row):
        # both orders, so widest-wins fails the 64-first shape and
        # narrowest/last-wins fails the 100-first shape.
        shapes = (
            (100, ("0", "1", "2", "3")),
            (64, ("0", "1", "2", "3")),
        )
        for earliest_perm, digits in shapes:
            other_perm = 64 if earliest_perm == 100 else 100
            ordered_blobs = [*pair_blobs[earliest_perm], *pair_blobs[other_perm]]
            with self.subTest(earliest_perm=earliest_perm):
                engine = create_engine("sqlite:///:memory:")
                SQLModel.metadata.create_all(engine)
                with Session(engine) as session:
                    for index, (digit, blob) in enumerate(zip(digits, ordered_blobs, strict=True)):
                        session.add(
                            Snippet(
                                checksum=digit * 64,
                                names=json.dumps([picked[index % 2]]),
                                code=texts[index % 2],
                                minhash=blob,
                                tags="[]",
                                collection=None,
                            )
                        )
                    session.commit()
                    result, sampled = _similarity_estimate(session, sample_size=1000)
                self.assertEqual(
                    sampled,
                    2,
                    f"width tie at earliest perm {earliest_perm} kept {sampled} rows, "
                    "not the earliest width's pair",
                )
                assert result is not None, "width-tie similarity is None over the picked corpus"
                self.assertEqual(
                    _float_bits([result]),
                    _float_bits([expected_by_perm[earliest_perm]]),
                    f"width tie kept the wrong width (earliest perm {earliest_perm}): "
                    f"got {result!r}, want {expected_by_perm[earliest_perm]!r}",
                )
        # Clear-majority stale-first shape: the genuine perm-100
        # stride pick (the mixed pin's own ``files[::20]``) behind
        # one perm-64 row checksummed first.  Majority keeps the
        # genuine width; a first-lane-width fault keeps the stale
        # row alone and answers ``(None, 1)``.
        genuine_picked = files[::20]
        genuine_texts = [_read(name) for name in genuine_picked]
        genuine_blobs = _corpus_blobs(genuine_picked, num_perm=100)
        self.assertGreaterEqual(
            len(genuine_blobs),
            2,
            "fewer than two genuine blobs; stale-first check would be vacuous",
        )
        # Lane format precompiled once for this width (as at the other
        # lane-unpack sites): rebuilding ``Struct(">100I")`` per blob
        # re-parsed the same format string for every blob.
        genuine_lane_struct = Struct(">100I")
        genuine_lanes = [genuine_lane_struct.unpack_from(blob, 8) for blob in genuine_blobs]
        genuine_counts = [
            sum(1 for a, b in zip(genuine_lanes[i], genuine_lanes[j], strict=True) if a == b)
            for i in range(len(genuine_lanes))
            for j in range(i + 1, len(genuine_lanes))
        ]
        genuine_pairs = len(genuine_counts)
        genuine_expected = float(Fraction(sum(genuine_counts), 100 * genuine_pairs))
        self.assertTrue(
            0.0 < genuine_expected < 1.0,
            "genuine exact mean is not interior; stale-first check would be vacuous",
        )
        stale_first_blob = _corpus_blob(genuine_picked[0], num_perm=64)
        stale_first_lanes = Struct(">64I").unpack_from(stale_first_blob, 8)
        stale_first_counts = [
            sum(1 for a, b in zip(row[:64], stale_first_lanes, strict=True) if a == b)
            for row in genuine_lanes
        ]
        with_stale_first = float(
            (
                Fraction(sum(genuine_counts), 100)
                + sum(Fraction(count, 64) for count in stale_first_counts)
            )
            / (genuine_pairs + len(genuine_lanes))
        )
        self.assertNotEqual(
            _float_bits([with_stale_first]),
            _float_bits([genuine_expected]),
            "scoring the stale first lane would not move the mean; "
            "stale-first check would be vacuous",
        )
        stale_engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(stale_engine)
        with Session(stale_engine) as stale_session:
            stale_session.add(
                Snippet(
                    checksum="0" * 64,
                    names=json.dumps(["stale-first"]),
                    code=genuine_texts[0],
                    minhash=stale_first_blob,
                    tags="[]",
                    collection=None,
                )
            )
            for index, (name, blob, text) in enumerate(
                zip(genuine_picked, genuine_blobs, genuine_texts, strict=True)
            ):
                stale_session.add(
                    Snippet(
                        checksum=f"{index + 1:064d}",
                        names=json.dumps([name]),
                        code=text,
                        minhash=blob,
                        tags="[]",
                        collection=None,
                    )
                )
            stale_session.commit()
            stale_result, stale_sampled = _similarity_estimate(stale_session, sample_size=1000)
        self.assertEqual(
            stale_sampled,
            len(genuine_blobs),
            f"stale-first sample kept {stale_sampled} rows, not the genuine "
            f"majority width ({len(genuine_blobs)} rows)",
        )
        assert stale_result is not None, "stale-first similarity is None over the picked corpus"
        self.assertEqual(
            _float_bits([stale_result]),
            _float_bits([genuine_expected]),
            "stale-first similarity diverged from the genuine-only exact mean",
        )
        # ``sample_size`` guard: each unusable size refuses verbatim
        # on an empty session (no lane is read before the guard), so
        # a dropped guard answers ``(None, 0)`` here instead of
        # raising and fails.
        empty_engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(empty_engine)
        with Session(empty_engine) as session:
            for bad_size in (True, False, 0, -1, 1.5, 2.0, float("nan"), float("inf"), "2", None):
                with self.subTest(sample_size=bad_size):
                    with self.assertRaisesRegex(ValueError, "sample_size must be at least 1"):
                        _similarity_estimate(session, sample_size=cast("Any", bad_size))

    def test_raw_find_jaccards_match_scalar_bits_on_corpus(self):
        """Raw-token find lanes equal scalar bits on corpus fingerprints.

        ``_find_candidate_raw_jaccards`` re-fingerprints each candidate
        from its raw tokens (``normalize=False``, so registers and
        immediates are never folded), scores the batch through the
        vectorized lanes, and keeps only lanes reaching the threshold.
        The reference below re-derives every lane independently --
        scalar ``code_create_minhash(..., normalize=False)`` packed,
        then scalar ``minhash_jaccard`` -- so a lane keyed on the
        normalized fingerprint, a dropped/duplicated/reordered chunk
        lane, or a threshold cut applied before scoring fails here
        even though the normalized path above stays bit-exact.  Bits,
        not ``==``: a signed-zero or last-bit lane difference is a
        contract break.  Chunk sizes 1, 3 and 5 (5 leaves a short
        final batch over the 12-file pick: 5 + 5 + 2; 3 divides 12
        exactly and would leave none) and the shipped default sweep
        the chunking; every candidate must be scored exactly once,
        in order, at threshold 0.0.

        ``code_create_minhash_batch`` (the batch the raw path folds)
        is pinned digest-for-digest against scalar fingerprints in
        the same shapes, so a lane fault in the batch fold fails
        here rather than hiding behind a forgiving Jaccard.

        Non-vacuity: raw fingerprints must be distinct and differ
        from their normalized twins -- a raw path that secretly
        normalized would pass a self-comparison while scoring a
        different query -- and the expected lanes must include an
        interior value, the exact-text 1.0, and a zero, so a
        collapsed corpus cannot pass on endpoints alone.  A
        threshold of 1.0 must then keep exactly the exact-text lane.
        """
        from sqlmodel import Session, SQLModel, create_engine

        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        texts = [_read(name) for name in picked]
        # Raw scalar fingerprints (the independent reference) and their
        # normalized twins (the anti-vacuity oracle): the raw fold must
        # not be the normalized fold in disguise.
        raw_objects = _corpus_minhashes(picked, normalize=False, ngram_size=3, num_perm=128)
        raw_blobs = [minhash_pack(obj) for obj in raw_objects]
        normalized_blobs = _corpus_blobs(picked, normalize=True, ngram_size=3, num_perm=128)
        self.assertEqual(
            len(set(raw_blobs)),
            len(raw_blobs),
            "picked corpus raw blobs are not distinct; raw parity would be vacuous",
        )
        self.assertTrue(
            all(
                raw != normalized
                for raw, normalized in zip(raw_blobs, normalized_blobs, strict=True)
            ),
            "a picked raw fingerprint equals its normalized twin; "
            "the raw lane would be vacuous over a secretly normalized path",
        )
        # The batch fold the raw path uses, lane-for-lane against scalar.
        batched = code_create_minhash_batch(texts, normalize=False, ngram_size=3, num_perm=128)
        self.assertEqual(
            [obj.digest().tolist() for obj in batched],
            [obj.digest().tolist() for obj in raw_objects],
            "raw batch digests diverge from scalar raw fingerprints",
        )
        # Query is the first picked file's own text: its lane is 1.0.
        query = texts[0]
        expected = [minhash_jaccard(raw_blobs[0], blob) for blob in raw_blobs]
        self.assertEqual(
            _float_bits([expected[0]]),
            _float_bits([1.0]),
            "exact-text lane missing; raw parity would be vacuous",
        )
        self.assertTrue(
            any(0.0 < value < 1.0 for value in expected),
            "no interior raw lane; raw parity would be vacuous",
        )
        self.assertTrue(
            _float_bits([0.0])[0] in _float_bits(expected),
            "no zero raw lane; the zero lane of raw parity is untested",
        )
        expected_bits = _float_bits(expected)

        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            prepared: list[tuple[str, str, str, bytes]] = []
            for index, text in enumerate(texts):
                item = snippet_prepare(f"raw_{index}", text, 3)
                self.assertIsNotNone(
                    item, f"picked file {index} prepared to nothing; lanes would shorten"
                )
                if item is not None:
                    prepared.append(item)
            snippet_add_batch(session, prepared)
            session.commit()
            # ``snippet_prepare`` returns the checksum first, so the
            # candidate keys in pick order are known without a second
            # query -- and the stored ``code`` the raw path re-reads is
            # the (normalized) stored text that path sees in production.
            ordered_keys = [item[0] for item in prepared]
            self.assertEqual(
                len(set(ordered_keys)),
                len(ordered_keys),
                "prepared checksums are not distinct; candidate keys would collide",
            )
            # The raw path re-fingerprints the *stored* code, which is
            # the normalized text ``snippet_prepare`` kept -- not the
            # on-disk text the scalar reference above fingerprinted.
            # Corpus files are pure ASCII assembly with no NFC/BOM
            # difference to normalize away, so stored text must equal
            # the picked text; assert it per row instead of assuming
            # it, then the expected lanes stay in pick order verbatim.
            from sqlmodel import select

            stored_code_by_key = dict(session.exec(select(Snippet.checksum, Snippet.code)).all())
            for key, text in zip(ordered_keys, texts, strict=True):
                self.assertEqual(stored_code_by_key[key], text)
            expected_ordered_bits = expected_bits
            # The whole save/call/restore runs under _CHUNK_LOCK: the
            # chunk global is read by the callee per iteration, so a
            # release between set and restore lets an overlapping
            # sequence capture this test's value as its "original" and
            # permanently publish it (see _CHUNK_LOCK above).
            with _CHUNK_LOCK:
                # pylint: disable-next=protected-access
                original: int = core_module._FIND_RAW_CANDIDATE_CHUNK
                try:
                    # Count per-chunk fetches beside the lane check:
                    # over 12 candidates the bits/keys are
                    # identical whether the loop chunks at all or
                    # fetches once whole -- an unchunked rewrite passes
                    # them while the bounded-memory contract the
                    # chunking exists for is gone.  The fetch sizes
                    # must slice the candidate list exactly.
                    fetch_sizes: list[int] = []
                    # pylint: disable-next=protected-access
                    real_codes_fetch = core_module._snippet_codes_by_checksums

                    def _counting_codes_fetch(
                        fetch_session: Session, checksums: list[str]
                    ) -> dict[str, str]:
                        fetch_sizes.append(len(checksums))
                        return real_codes_fetch(fetch_session, checksums)

                    with patch.object(
                        core_module, "_snippet_codes_by_checksums", _counting_codes_fetch
                    ):
                        for chunk_size in (1, 3, 5, original):
                            with self.subTest(chunk_size=chunk_size):
                                # pylint: disable-next=protected-access
                                core_module._FIND_RAW_CANDIDATE_CHUNK = chunk_size
                                fetch_sizes.clear()
                                keys, jaccards = _find_candidate_raw_jaccards(
                                    session, ordered_keys, query, 0.0, 3, 128
                                )
                                self.assertEqual(
                                    fetch_sizes,
                                    [
                                        len(ordered_keys[start : start + chunk_size])
                                        for start in range(0, len(ordered_keys), chunk_size)
                                    ],
                                    "raw find did not fetch per chunk at the named size",
                                )
                                self.assertEqual(
                                    keys,
                                    ordered_keys,
                                    "every candidate exactly once, in order",
                                )
                                self.assertEqual(_float_bits(jaccards), expected_ordered_bits)
                    core_module._FIND_RAW_CANDIDATE_CHUNK = 3  # pylint: disable=protected-access
                    keys, jaccards = _find_candidate_raw_jaccards(
                        session, ordered_keys, query, 1.0, 3, 128
                    )
                    self.assertEqual(_float_bits(jaccards), _float_bits([1.0]))
                    self.assertEqual(keys, [ordered_keys[0]])
                    # Non-dyadic width shape: at 128 every ``count / 128``
                    # is exact in float32, so a find-local float32 lane
                    # (the batch scorer graded at 97 elsewhere does not
                    # cover a conversion planted in this path) would
                    # pass the dyadic shape bit-for-bit.  The stored
                    # codes are permutation-independent, so the same
                    # rows grade a 97-lane call whose scalar reference
                    # and float32 guard are derived from the 97 blobs.
                    blobs97 = _corpus_blobs(picked, normalize=False, ngram_size=3, num_perm=97)
                    expected97 = [minhash_jaccard(blobs97[0], blob) for blob in blobs97]
                    self.assertTrue(
                        any(0.0 < value < 1.0 for value in expected97),
                        "no interior raw lane at 97; non-dyadic check would be vacuous",
                    )
                    self.assertIn(
                        _float_bits([0.0])[0],
                        _float_bits(expected97),
                        "no zero raw lane at 97; signed-zero lane untested",
                    )
                    import numpy as np

                    # Bits, not list ``!=``: ``0.0 == -0.0`` would read
                    # a signed-zero float32 lane as matching while
                    # claiming the scalars agree, and a NaN lane would
                    # read as differing -- the raw zero lane above is
                    # exactly the lane under grade here.
                    self.assertNotEqual(
                        _float_bits([float(np.float32(value)) for value in expected97]),
                        _float_bits(expected97),
                        "float32 lanes already match scalar bits at 97 on the raw path; "
                        "the non-dyadic check would not catch a float32 find lane",
                    )
                    keys97, jaccards97 = _find_candidate_raw_jaccards(
                        session, ordered_keys, query, 0.0, 3, 97
                    )
                    self.assertEqual(keys97, ordered_keys, "97-lane raw find keys drifted")
                    self.assertEqual(
                        _float_bits(jaccards97),
                        _float_bits(expected97),
                        "97-lane raw find bits diverged from scalar lanes",
                    )
                finally:
                    # pylint: disable-next=protected-access
                    core_module._FIND_RAW_CANDIDATE_CHUNK = original

    def test_normalized_find_jaccards_match_scalar_bits_on_corpus(self):
        """Normalized find lanes equal scalar bits over corpus rows.

        ``_find_candidate_jaccards`` is the normalized twin of the
        raw-find test above: it fetches packed fingerprints per
        ``_FIND_CANDIDATE_CHUNK`` chunk, drops unusable candidates
        inside ``_candidate_blobs_scorable`` (corrupt blob, stale
        permutation count, vanished row), and scores survivors
        through ``minhash_jaccard_batch``.  The docstring promises
        ``(keys, jaccards)`` positionally aligned in candidate order
        and the caller depends on that alignment for its index-based
        tie-breaks, so a chunk-boundary drop/duplicate/reorder, a
        corrupt/stale/vanished candidate leaking into the lanes, or
        a spare lane scored against the wrong row shifts every later
        lane onto the wrong key.  This file previously pinned only
        the raw twin on the real corpus; the normalized twin was
        pinned only on synthetic blobs elsewhere.  Here the expected
        lanes are re-derived independently -- scalar
        ``minhash_jaccard`` over each survivor's stored packed
        fingerprint -- and compared as raw float64 bits at chunk
        sizes 1, 5 (short final batch over the survivors, drops
        inside chunks) and the shipped default, so a lane fault that
        only surfaces on real token streams fails here too.

        Non-vacuity: picked blobs must be distinct with interior
        and 1.0 expected lanes, and exactly the corrupt, stale and
        vanished candidates must drop out at every chunk size, so a
        collapsed corpus or a leak of a dropped lane cannot pass.
        The zero lane is refused by construction, not sampled: no
        pinned ``files[::61]`` pair scores 0.0 against the query
        (the minimum survivor lane today is 3/128), so a fault that
        clamped or zeroed a lane could not be caught here -- the
        exact zero lane of this same batch scorer is pinned by
        ``test_batch_jaccard_matches_scalar_bits_across_chunks``
        (empty-code sentinel candidate) instead of being claimed
        by this test.
        """
        from sqlmodel import Session, SQLModel, create_engine, select

        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        texts = [_read(name) for name in picked]
        blobs = _corpus_blobs(picked, num_perm=128)
        self.assertEqual(
            len(set(blobs)),
            len(blobs),
            "picked corpus blobs are not distinct; normalized parity would be vacuous",
        )
        query_packed = blobs[0]
        expected_by_blob = [minhash_jaccard(query_packed, blob) for blob in blobs]
        self.assertTrue(
            any(0.0 < value < 1.0 for value in expected_by_blob),
            "no interior expected lane; normalized parity would be vacuous",
        )
        self.assertEqual(_float_bits([expected_by_blob[0]]), _float_bits([1.0]))
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            for index, (name, text, blob) in enumerate(zip(picked, texts, blobs, strict=True)):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([name]),
                        code=text,
                        minhash=blob,
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
            self.assertEqual(len(rows), len(blobs))
            candidates = [row.checksum for row in rows]
            # Seed one drop of each kind inside the chunked range: a
            # corrupt blob (bad magic), a stale-permutation blob and
            # a vanished checksum with no row.
            corrupt_key, stale_key = candidates[2], candidates[6]
            rows_by_key = {row.checksum: row for row in rows}
            rows_by_key[corrupt_key].minhash = b"not-a-packed-fingerprint"
            stale_blob = _corpus_blob(picked[6], num_perm=64)
            rows_by_key[stale_key].minhash = stale_blob
            session.add(rows_by_key[corrupt_key])
            session.add(rows_by_key[stale_key])
            session.commit()
            vanished = "f" * 64
            self.assertNotIn(vanished, candidates)
            ordered = [*candidates[:4], vanished, *candidates[4:]]
            dropped = {corrupt_key, stale_key, vanished}
            expected_keys = [key for key in ordered if key not in dropped]
            key_index = {key: i for i, key in enumerate(candidates)}
            expected = [expected_by_blob[key_index[key]] for key in expected_keys]
            self.assertEqual(len(expected), len(blobs) - 2)
            self.assertTrue(
                any(0.0 < value < 1.0 for value in expected),
                "no interior survivor lane; normalized parity would be vacuous",
            )
            # Refuse the zero lane by construction (see docstring):
            # the pinned pick has none, so this names that boundary
            # instead of letting a future corpus edit silently start
            # claiming zero-lane coverage this test never checks
            # against a dropped/duplicated survivor.
            self.assertFalse(
                any(value == 0.0 for value in expected),
                "a survivor lane scored 0.0; zero-lane coverage belongs to the "
                "batch-scorer pin (empty-code sentinel), not this find test -- "
                "re-derive the pin and this refusal together",
            )
            self.assertIn(_float_bits([1.0])[0], _float_bits(expected))
            expected_bits = _float_bits(expected)
            with _CHUNK_LOCK:
                # pylint: disable=protected-access
                original: int = core_module._FIND_CANDIDATE_CHUNK
                try:
                    # Per-chunk fetch sizes beside the lane check,
                    # as in the raw twin: identical bits/keys over
                    # this pick whether chunked or fetched whole, so
                    # an unchunked rewrite would pass while the
                    # bounded-memory contract is gone.  Fetches must
                    # slice ``ordered`` exactly at each named size.
                    fetch_sizes = []
                    real_minhash_fetch = core_module._snippet_minhashes_by_checksums

                    def _counting_minhash_fetch(
                        fetch_session: Session, checksums: list[str]
                    ) -> dict[str, bytes]:
                        fetch_sizes.append(len(checksums))
                        return real_minhash_fetch(fetch_session, checksums)

                    with patch.object(
                        core_module, "_snippet_minhashes_by_checksums", _counting_minhash_fetch
                    ):
                        for chunk_size in (1, 5, original):
                            with self.subTest(chunk_size=chunk_size):
                                core_module._FIND_CANDIDATE_CHUNK = chunk_size
                                fetch_sizes.clear()
                                keys, jaccards = _find_candidate_jaccards(
                                    session, ordered, query_packed, 128
                                )
                                self.assertEqual(
                                    fetch_sizes,
                                    [
                                        len(ordered[start : start + chunk_size])
                                        for start in range(0, len(ordered), chunk_size)
                                    ],
                                    "normalized find did not fetch per chunk at the named size",
                                )
                                self.assertEqual(
                                    keys,
                                    expected_keys,
                                    "survivors exactly once, in order, drops excluded",
                                )
                                self.assertEqual(_float_bits(jaccards), expected_bits)
                    # Non-dyadic width shape, as in the raw twin: the
                    # 128 shape cannot see a float32 lane planted in
                    # this path (every ``count / 128`` is float32-exact
                    # and the shared batch scorer's own 97 pin does not
                    # cover a find-local conversion).  Fresh rows carry
                    # the 97-permutation blobs under checksums the
                    # 128 rows never use, so the stale-permutation cut
                    # keeps 97 against a 97 query while the 128 rows
                    # above stay graded only at their own width.
                    blobs97 = _corpus_blobs(picked, num_perm=97)
                    self.assertEqual(
                        len(set(blobs97)),
                        len(blobs97),
                        "picked corpus blobs at 97 are not distinct; check would be vacuous",
                    )
                    expected97_by_blob = [minhash_jaccard(blobs97[0], blob) for blob in blobs97]
                    self.assertTrue(
                        any(0.0 < value < 1.0 for value in expected97_by_blob),
                        "no interior expected lane at 97; normalized check would be vacuous",
                    )
                    self.assertFalse(
                        any(value == 0.0 for value in expected97_by_blob),
                        "a 97 survivor lane scored 0.0; zero-lane coverage belongs to the "
                        "batch-scorer pin, not this find test -- re-derive together",
                    )
                    import numpy as np

                    # Bits, not list ``!=``, as in the raw twin and
                    # the batch-scorer guard: a signed-zero or NaN
                    # float32 lane must not read as agreeing (or
                    # disagreeing) by ``==`` accident.
                    self.assertNotEqual(
                        _float_bits([float(np.float32(value)) for value in expected97_by_blob]),
                        _float_bits(expected97_by_blob),
                        "float32 lanes already match scalar bits at 97 on the normalized "
                        "path; the non-dyadic check would not catch a float32 find lane",
                    )
                    for index, (name, text, blob) in enumerate(
                        zip(picked, texts, blobs97, strict=True)
                    ):
                        session.add(
                            Snippet(
                                checksum=f"9{index:063d}",
                                names=json.dumps([name]),
                                code=text,
                                minhash=blob,
                                tags="[]",
                                collection=None,
                            )
                        )
                    session.commit()
                    keys97 = [f"9{index:063d}" for index in range(len(blobs97))]
                    got_keys97, got_jaccards97 = _find_candidate_jaccards(
                        session, keys97, blobs97[0], 97
                    )
                    self.assertEqual(
                        got_keys97,
                        keys97,
                        "survivors at 97 exactly once, in order",
                    )
                    self.assertEqual(
                        _float_bits(got_jaccards97),
                        _float_bits(expected97_by_blob),
                        "97-lane normalized find bits diverged from scalar lanes",
                    )
                finally:
                    core_module._FIND_CANDIDATE_CHUNK = original
                # pylint: enable=protected-access

    def test_template_cloned_lanes_match_fresh_minhash_on_corpus(self):
        """Template-cloned ``minhash_new`` lanes equal a fresh ``MinHash``.

        Every production fingerprint reaches ``minhash_new``, which
        clones a cached template's permutation tables and all-max
        ``hashvalues`` instead of drawing them fresh.  The synthetic
        pins live outside this corpus file (the template-cache unit
        test asserts boundedness/reuse, the wheel selftest asserts lane
        equality on generated items); this pins the same equality on
        real corpus token streams, folded through both the scalar
        ``update`` and the batched ``update_batch`` lanes, at the
        non-dyadic width 97 and the default 128.  A clone that shared
        or truncated the template's arrays, or drew them at the wrong
        seed, corrupts every fingerprint built through
        :func:`resembl.scoring.minhash_from_tokens` while every
        pairwise comparison in this file (both sides built through the
        same clone) still passes.

        Non-vacuity: the permutation tables must differ across lanes,
        the full digest must differ from the no-fold sentinel, and a
        fresh clone must still read all-max *after* an in-place write
        through another clone, so an aliased ``hashvalues`` array
        (``update`` rebinds via ``np.minimum``, so identity after a
        fold would pass over the fault) fails instead of passing.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        largest = _largest_by_tokens(files)
        picks = (files[0], files[len(files) // 2], largest)
        self.assertEqual(
            len(set(picks)),
            len(picks),
            "template picks not distinct; dict fold would silently drop a file",
        )
        encoded_by_file = {
            name: [token.encode("utf-8") for token in _tokens_for_file(name)] for name in picks
        }
        for values in encoded_by_file.values():
            self.assertTrue(values, "corpus file tokenized to nothing; lane check would be vacuous")
        for num_perm in (97, 128):
            with self.subTest(num_perm=num_perm):
                template_clone = minhash_new(num_perm)
                fresh = MinHash(num_perm=num_perm, seed=MINHASH_SEED)
                self.assertNotEqual(
                    template_clone.permutations[0].tolist(),
                    template_clone.permutations[1].tolist(),
                    f"num_perm={num_perm}: permutation lanes collapsed; check would be vacuous",
                )
                batched = minhash_new(num_perm)
                for values in encoded_by_file.values():
                    for item in values:
                        template_clone.update(item)
                        fresh.update(item)
                    batched.update_batch(iter(values))
                full_digest = fresh.digest().tolist()
                # The all-max sentinel list is fixed per width: built
                # once here, it serves the two sentinel asserts below
                # verbatim instead of re-derived per assert.
                sentinel_lanes = [2**32 - 1] * num_perm
                self.assertNotEqual(
                    full_digest,
                    sentinel_lanes,
                    f"num_perm={num_perm}: no corpus token moved any lane; check would be vacuous",
                )
                self.assertEqual(
                    template_clone.digest().tolist(),
                    full_digest,
                    f"num_perm={num_perm}: minhash_new scalar fold diverged from fresh MinHash",
                )
                self.assertEqual(
                    batched.digest().tolist(),
                    full_digest,
                    f"num_perm={num_perm}: minhash_new batch fold diverged from fresh MinHash",
                )
                self.assertEqual(
                    template_clone.permutations[0].tolist(),
                    fresh.permutations[0].tolist(),
                    f"num_perm={num_perm}: permutation-a lanes diverged (template copy fault)",
                )
                self.assertEqual(
                    template_clone.permutations[1].tolist(),
                    fresh.permutations[1].tolist(),
                    f"num_perm={num_perm}: permutation-b lanes diverged (template copy fault)",
                )
                # The template itself must stay at the all-max sentinel,
                # and a fresh clone must not alias the template's
                # arrays. Checked on a fresh clone *before* any fold:
                # ``update`` rebinds ``hashvalues`` via ``np.minimum``,
                # so an aliased clone that has already folded no longer
                # shares the array.
                pristine = minhash_new(num_perm)
                self.assertEqual(
                    pristine.digest().tolist(),
                    sentinel_lanes,
                    f"num_perm={num_perm}: template was mutated through a clone (shared lanes)",
                )
                fresh_clone = minhash_new(num_perm)
                fresh_clone.hashvalues[0] = 0
                perm_a, perm_b = fresh_clone.permutations
                pristine_a, pristine_b = pristine.permutations
                self.assertIsNot(
                    perm_a, pristine_a, f"num_perm={num_perm}: clones share permutation-a"
                )
                self.assertIsNot(
                    perm_b, pristine_b, f"num_perm={num_perm}: clones share permutation-b"
                )
                after_write = minhash_new(num_perm)
                self.assertEqual(
                    after_write.digest().tolist(),
                    sentinel_lanes,
                    f"num_perm={num_perm}: in-place write through a clone moved the template",
                )

    def test_batch_jaccard_refuses_malformed_candidates_like_scalar_on_corpus(self):
        """Batch lanes refuse the malformed candidate the scalar path refuses.

        ``minhash_jaccard_batch`` validates length/header before
        trusting the payload; a short/long blob or a wrong-permutation
        blob in a chunk must raise the same ``ValueError`` the scalar
        ``minhash_jaccard`` raises for that pair, with the genuine
        corpus lanes beside each refusal staying bit-exact.  Without
        this pin a validate-then-trust fault (a blob scored against
        the wrong row, or a bare reshape error) ships over the real
        128-permutation shape.  A non-packed candidate is handed to
        the scalar path and refused there too.

        Non-vacuity: the genuine corpus neighbours must score
        bit-exactly, include an interior lane and the 1.0 self-match,
        and the refused candidate's own scalar value is never
        compared, only its error type/message.
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        blobs = _corpus_blobs(picked, num_perm=128)
        self.assertEqual(len(set(blobs)), len(blobs), "picked corpus blobs are not distinct")
        query = blobs[0]
        expected = [minhash_jaccard(query, blob) for blob in blobs]
        self.assertTrue(
            any(0.0 < value < 1.0 for value in expected),
            "no interior expected lane; refusal pin would be vacuous",
        )
        self.assertEqual(
            _float_bits([expected[0]]),
            _float_bits([1.0]),
            "exact-text lane missing; refusal pin would be vacuous",
        )
        expected_bits = _float_bits(expected)
        # Genuine neighbours stay bit-exact beside every refusal shape.
        self.assertEqual(_float_bits(minhash_jaccard_batch(query, blobs)), expected_bits)

        malformed: list[tuple[str, bytes]] = []
        # Wrong payload length with the query's own header count.
        malformed.append(("truncated", blobs[1][:-4]))
        malformed.append(("extended", blobs[1] + b"\x00" * 4))
        # Self-consistent 64-permutation blob: pairing it with the
        # 128-permutation query is the mismatch, not the blob itself.
        malformed.append(("wrong-count", _corpus_blob(picked[1], num_perm=64)))
        # Non-packed (legacy) blob: must fall back to the scalar path.
        malformed.append(("non-packed", b"not-a-packed-fingerprint"))
        for label, bad in malformed:
            with self.subTest(malformed=label):
                # Scalar oracle: the same refusal, same message.
                with self.assertRaises(ValueError) as scalar_ctx:
                    minhash_jaccard(query, bad)
                scalar_message = str(scalar_ctx.exception)
                # Batch refuses identically, whichever position the bad
                # lane occupies (first, middle, short final chunk).
                for candidates in ([bad, *blobs], [*blobs[:2], bad, *blobs[2:]]):
                    with self.assertRaises(ValueError) as batch_ctx:
                        minhash_jaccard_batch(query, candidates, chunk_size=3)
                    self.assertEqual(str(batch_ctx.exception), scalar_message)
                # A wrong-count blob still validates as a blob on its
                # own (its header count is self-consistent); only the
                # pairing with the query refuses.
                if label == "wrong-count":
                    self.assertEqual(minhash_num_perm(bad), 64)
        # Empty candidate list answers empty, as the scalar fold does.
        self.assertEqual(minhash_jaccard_batch(query, []), [])

    def test_pooled_import_matches_sequential_bytes_on_corpus(self):
        """Pooled ``import`` bands equal one-thread bytes on corpus files.

        ``db_reindex`` bands are pinned above; the other banded form
        that ships -- ``resembl import --jobs > 0`` splitting files
        across a process pool -- was pinned only on synthetic
        one-line files.  Here the files are real corpus ``.asm``
        rows (including the largest by tokens): the pooled import
        (``jobs=2``) must store the same ``(checksum, names,
        minhash)`` rows in the same rowid order as the sequential
        import (``jobs=0``) of the same files, and both must match
        the per-file ``snippet_prepare`` reference positionally, so
        a completion-order application, a dropped short tail, or a
        silently sequential fallback writes one file's fingerprint
        under another's name (or drops a row) while reporting full
        success.

        The pool is a counting ``ThreadPoolExecutor`` stand-in
        (``ProcessPoolExecutor`` swapped out, ``mp_context``
        dropped): every submitted job must be recorded exactly
        once, the submitted paths must concatenate to the sorted
        file list, and more than one worker thread must have run a
        job -- a sequential fallback submits nothing and fails the
        count instead of comparing one-thread code with itself.
        (The banded-reindex pin above uses an inline executor
        because ``db_reindex`` applies results positionally from
        batch futures; ``import`` consumes preparation futures in
        submission order, so real threads exercise that ordering:
        a later file finishing first must stay queued behind its
        earlier sibling.)  Destinations start empty (fresh
        databases, no pre-seeded row), so an unwritten row shows as
        a missing entry rather than surviving noise.

        Non-vacuity: picked corpus blobs must be distinct, so a
        replayed band cannot pass positionally; the shape is an odd
        file count (13) with a 5-file prefix shape beside it, so a
        short final batch and fewer files than the in-flight window
        are both exercised.
        """
        from contextvars import Context
        from typing import cast

        from click import Command
        from click.testing import CliRunner
        from click.testing import Result as ClickResult
        from sqlmodel import Session, SQLModel, create_engine
        from typer.main import get_command

        from resembl import cli, database
        from resembl.cli import _import_prepare_file

        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        largest = _largest_by_tokens(files)
        picked = list(
            dict.fromkeys((files[0], files[len(files) // 2], files[-1], largest, *files[1:14]))
        )[:13]
        # Identity, not just count (see the banded twin above): a
        # ``len == 13`` pass over a deduped positional pick backfilled
        # from ``files[1:14]`` would narrow the pooled shapes' coverage
        # while the count still reads 13.
        for positional in (files[0], files[len(files) // 2], files[-1], largest):
            self.assertIn(
                positional,
                picked,
                f"positional pick {positional} missing; pooled shapes would narrow",
            )
        self.assertEqual(len(picked), 13, "corpus pick shrank; pooled-import shapes would change")
        texts = {name: _read(name) for name in picked}
        expected_blobs = [_blob_for_text(texts[name]) for name in picked]
        self.assertEqual(
            len(set(expected_blobs)),
            len(expected_blobs),
            "picked corpus blobs are not distinct; pooled-import byte check would be vacuous",
        )
        # Per-file sequential reference: what ``jobs=0`` must store,
        # positionally in sorted-path order (``import`` sorts its walk
        # result).  ``picked`` itself is in head/mid/tail order, so the
        # reference is built over ``sorted(picked)``; the 5-file prefix
        # shape below is likewise taken in sorted order.
        sorted_picked = sorted(picked)
        # Snapshot once through ``_test_data`` (the locked read every
        # other helper uses): a bare ``_TEST_DATA`` read here could pair
        # with a directory swapped in by a concurrent test instead of
        # the pinned corpus this test read above.
        base = _test_data()
        expected_prepared = [
            _import_prepare_file((os.path.join(base, name), 3, 128)) for name in sorted_picked
        ]
        # ``snippet_prepare`` returns ``(checksum, name, code, blob)``.
        self.assertEqual(
            [item[1] if item is not None else None for item in expected_prepared],
            [os.path.splitext(name)[0] for name in sorted_picked],
        )
        expected_rows = [
            (item[0], (item[1],), item[3]) if item is not None else None
            for item in expected_prepared
        ]
        self.assertNotIn(None, expected_rows, "a picked corpus file must prepare cleanly")
        cli_command = get_command(cli.app)

        def _snapshot(db_path: str) -> list[tuple[str, tuple[str, ...], bytes]]:
            engine = create_engine(f"sqlite:///{db_path}")
            try:
                with Session(engine) as session:
                    rows = (
                        session.connection()
                        .exec_driver_sql(
                            "SELECT checksum, names, minhash FROM snippet ORDER BY rowid"
                        )
                        .all()
                    )
                return [
                    (checksum, tuple(json.loads(names)), bytes(blob))
                    for checksum, names, blob in rows
                ]
            finally:
                engine.dispose()

        def _import_into(
            work_dir: str, shape_names: list[str], jobs: int
        ) -> tuple[ClickResult, list[object], set[int]]:
            import_dir = os.path.join(work_dir, "src")
            os.makedirs(import_dir, exist_ok=True)
            for name in shape_names:
                with open(os.path.join(import_dir, name), "w", encoding="utf-8") as handle:
                    handle.write(texts[name])
            db_path = os.path.join(work_dir, f"import-{jobs}.db")
            engine = create_engine(f"sqlite:///{db_path}")
            try:
                SQLModel.metadata.create_all(engine)
            finally:
                engine.dispose()
            submitted: list[object] = []
            worker_idents: set[int] = set()
            submitted_lock = threading.Lock()

            class _CountingPool(concurrent.futures.ThreadPoolExecutor):
                """Threaded stand-in: records each job once, tracks workers."""

                # pylint: disable=arguments-differ
                def submit(self, fn, *args, **kwargs):
                    with submitted_lock:
                        submitted.append(args[0] if args else None)

                    def _run():
                        with submitted_lock:
                            worker_idents.add(threading.get_ident())
                        return fn(*args, **kwargs)

                    return super().submit(_run)

                # pylint: enable=arguments-differ

            def _pool_factory(*_args: object, **kwargs: object):
                kwargs.pop("mp_context", None)
                max_workers = kwargs.get("max_workers")
                # The threaded stand-in must refuse a silent sequential
                # fallback the way a real pool failure would surface:
                # ``import_cmd`` catches a pool exception, logs it, and
                # redoes the work in-process -- so a factory that returned
                # a one-thread pool (or ``None``) would let the pooled
                # comparison grade sequential code against itself and
                # still pass.  Pin the requested width here instead:
                # ``max_workers`` must be exactly the ``--jobs 2`` the
                # pooled shape asked for, never an absent/None width
                # (ThreadPoolExecutor would then default to one worker
                # per CPU and hide an oversized or undersized request).
                if max_workers != jobs:
                    raise AssertionError(
                        f"pooled import requested max_workers={max_workers!r}, "
                        f"want exactly {jobs} (--jobs {jobs}); a missing or "
                        "different width would grade a different pool than named"
                    )
                return _CountingPool(max_workers=jobs)

            pool_patch = (
                patch("resembl.cli.ProcessPoolExecutor", _pool_factory) if jobs > 0 else None
            )
            if pool_patch is not None:
                pool_patch.start()
            try:
                with (
                    patch.object(database, "_engine", None),
                    patch.object(cli, "state", cli.State()),
                    patch.object(cli, "_active_session", None),
                ):
                    result = Context().run(
                        CliRunner().invoke,
                        cast("Command", cli_command),
                        f"--format json import --force --jobs {jobs} {import_dir}".split(),
                        env={"DATABASE_URL": f"sqlite:///{db_path}"},
                        catch_exceptions=False,
                    )
            finally:
                if pool_patch is not None:
                    pool_patch.stop()
            return result, submitted, worker_idents

        for shape_names in (sorted_picked, sorted_picked[:5]):
            with self.subTest(files=len(shape_names)):
                with tempfile.TemporaryDirectory() as work_dir:
                    # Sequential reference first: ``jobs=0`` must already
                    # match the per-file prepared rows positionally, or
                    # the pooled comparison grades the wrong reference.
                    seq_dir = os.path.join(work_dir, "seq")
                    os.makedirs(seq_dir)
                    seq_result, _seq_submitted, _seq_idents = _import_into(
                        seq_dir, shape_names, jobs=0
                    )
                    self.assertEqual(seq_result.exit_code, 0, seq_result.output)
                    seq_rows = _snapshot(os.path.join(seq_dir, "import-0.db"))
                    shape_expected = expected_rows[: len(shape_names)]
                    self.assertEqual(
                        seq_rows,
                        shape_expected,
                        "sequential import rows differ from snippet_prepare reference",
                    )
                    par_dir = os.path.join(work_dir, "par")
                    os.makedirs(par_dir)
                    par_result, submitted, worker_idents = _import_into(
                        par_dir, shape_names, jobs=2
                    )
                    self.assertEqual(par_result.exit_code, 0, par_result.output)
                    self.assertEqual(
                        len(submitted),
                        len(shape_names),
                        "every file must be submitted to the pool exactly once",
                    )
                    submitted_paths: list[str] = []
                    for job in submitted:
                        self.assertIsInstance(job, tuple)
                        job_tuple: tuple[object, ...] = job  # ty: ignore[invalid-assignment]
                        self.assertEqual(len(job_tuple), 3, f"malformed job: {job!r}")
                        self.assertIsInstance(job_tuple[0], str)
                        submitted_paths.append(cast("str", job_tuple[0]))
                    expected_paths = [
                        os.path.join(par_dir, "src", name) for name in sorted(shape_names)
                    ]
                    self.assertEqual(
                        submitted_paths,
                        expected_paths,
                        "pooled jobs not in sorted-path order or not every file once",
                    )
                    self.assertGreater(
                        len(worker_idents),
                        1,
                        "banded import fell back to one thread",
                    )
                    par_rows = _snapshot(os.path.join(par_dir, "import-2.db"))
                    self.assertEqual(
                        par_rows,
                        seq_rows,
                        "pooled import bytes/order differ from sequential",
                    )

    def test_hybrid_upper_bound_lanes_match_scalar_bits_on_corpus(self):
        """Batch-arm upper-bound lanes equal scalar ``score_hybrid`` bits.

        ``snippet_find_matches``' batch arm guards its scored prune
        with ``_hybrid_upper_bound(jaccard, weight)`` -- the
        Levenshtein-at-its-maximum corner of scalar ``score_hybrid``
        -- inlined instead of delegating, so a regrouped lane
        (``jaccard * (100 * weight) + 100 * (1 - weight)``) that the
        snap hides at the perfect-match corner would move the prune
        boundary beside the CLI arm's scalar value for the same pair
        and weight.  The synthetic selftest pins that equality over
        hand-built jaccards; this pin drives it over genuine corpus
        batch lanes (``minhash_jaccard_batch`` counts over 128
        permutations, scalar-checked first) at weights chosen where
        the regrouped form is asserted to diverge from the scalar
        bound on this fixture, so a regrouping planted in the copied
        arithmetic fails here instead of passing vacuously.

        Non-vacuity: picked corpus blobs must be distinct, the
        scalar-checked lanes must include an interior value, the
        exact-match 1.0 and the zero-match 0.0, and every source
        key's lane must be judged at every weight (literal count).
        """
        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        blobs = _corpus_blobs(picked, num_perm=128)
        self.assertEqual(len(set(blobs)), len(blobs), "picked corpus blobs are not distinct")
        # Batch lanes first, scalar-checked bit-for-bit: the bound
        # lanes below are only as genuine as the jaccards they read.
        lanes: list[tuple[str, list[float]]] = []
        for name, query in zip(picked, blobs, strict=True):
            scalar = [minhash_jaccard(query, blob) for blob in blobs]
            batched = minhash_jaccard_batch(query, blobs)
            self.assertEqual(
                _float_bits(batched),
                _float_bits(scalar),
                f"batch lanes for {name} diverged from scalar jaccards",
            )
            lanes.append((name, batched))
        judged = 0
        for _name, source_lanes in lanes:
            judged += len(source_lanes)
        self.assertEqual(judged, 144, f"judged {judged} corpus lanes, want 144")
        scalar_values = [value for _name, row in lanes for value in row]
        self.assertTrue(
            any(0.0 < value < 1.0 for value in scalar_values),
            "no interior corpus lane; upper-bound parity would be vacuous",
        )
        self.assertEqual(
            _float_bits([1.0])[0] in _float_bits(scalar_values),
            True,
            "exact-match 1.0 lane missing; upper-bound parity would be vacuous",
        )
        self.assertEqual(
            _float_bits([0.0])[0] in _float_bits(scalar_values),
            True,
            "zero-match 0.0 lane missing; upper-bound parity would be vacuous",
        )
        # Each weight below is one where the regrouped lane form
        # differs from the scalar corner on this fixture's lanes
        # (asserted in the non-vacuity block): 0.0646 on the interior
        # lane 0.203125 and 0.0696 on the interior lane 0.1875, both
        # after the bound's own endpoint snap and clamp, so the
        # divergence survives every step a regrouped copy of the
        # bound would keep.  0.00011 -- the one-ulp endpoint
        # undershoot the snap exists to lift -- carries no such
        # interior divergence and pins the snap itself only (the
        # ``assertEqual`` below).  The shipped default 0.4 is
        # deliberately absent: on these dyadic-over-128 lanes the
        # regrouped form agrees with the scalar corner at 0.4, so a
        # pin there could not catch the regrouping it guards against.
        for weight in (0.0646, 0.0696, 0.00011):
            # Raw bits, not ``==``: ``100.0 == 100`` (and ``True``-adjacent
            # int lanes) would pass a wrong-typed snap, and ``0.0 == -0.0``
            # hides a sign flip -- the same defects ``_bound_bits`` refuses
            # for the lanes below.
            self.assertEqual(
                _bound_bits([_hybrid_upper_bound(1.0, weight)]),
                _bound_bits([100.0]),
                f"perfect-match bound at weight {weight} must snap to 100.0",
            )

            # Non-vacuity: the regrouped lane must diverge from the
            # scalar corner (``score_hybrid`` at lev=100) somewhere on
            # this weight's corpus lanes, or the bit compare below
            # cannot catch that regrouping.  The fault model keeps
            # the bound's own endpoint snap and clamp -- only the
            # product association changes -- so a divergence found
            # only by omitting the snap (the raw form undershoots or
            # overshoots 100.0 at jaccard=1.0 at weights like 0.1234
            # and 0.00011, where the snapped copies still agree
            # everywhere on these lanes) cannot pass this guard for a
            # regrouping the snap would erase.  0.00011 is exempt: it
            # pins the snap, and its raw endpoint undershoot is the
            # fault the snap lifts, so it is graded by the snap assert
            # above, not by this divergence.  The oracle is the scalar
            # corner, not the bound under test, so a planted regrouping
            # in the bound fails the bit compare below -- at the
            # diverging lane -- instead of this guard.  Divergence is
            # compared as raw bits, not ``!=``: two NaN lanes compare
            # unequal (``!=`` fires) while two ``-0.0``/``0.0`` lanes
            # compare equal, so ``!=`` would misjudge both a garbage
            # NaN fault lane and a signed-zero divergence this pin
            # exists to catch -- the same reason every other lane
            # compare in this file packs bits.
            def _regrouped_bound(value: float, bound_weight: float) -> float:
                if value == 1.0:
                    return 100.0
                return min(
                    100.0,
                    max(0.0, value * (100 * bound_weight) + 100 * (1 - bound_weight)),
                )

            if weight != 0.00011:
                self.assertTrue(
                    any(
                        _bound_bits([_regrouped_bound(value, weight)])
                        != _bound_bits([score_hybrid(value, 100.0, weight)])
                        for value in scalar_values
                    ),
                    f"regrouped bound agrees everywhere at weight {weight}; "
                    "parity pin would be vacuous there",
                )

            for name, source_lanes in lanes:
                for index, jaccard in enumerate(source_lanes):
                    with self.subTest(source=name, lane=index, weight=weight):
                        # Scalar oracle: the perfect-Levenshtein corner
                        # of ``score_hybrid`` itself, never re-derived
                        # from the copied bound arithmetic.
                        self.assertEqual(
                            _bound_bits([_hybrid_upper_bound(jaccard, weight)]),
                            _bound_bits([score_hybrid(jaccard, 100.0, weight)]),
                        )

    def test_find_matches_lanes_match_scalar_bits_on_corpus(self):
        """``snippet_find_matches`` lanes equal scalar ``score_hybrid`` bits.

        The find ranking loop inlines two copies the scalar oracle
        never delegates to: the hoisted bound term
        ``100.0 * (1 - weight)`` fed to ``_hybrid_upper_bound`` for
        its batch prune and per-candidate prune, and the survivors'
        weighted sum ``jaccard * 100 * weight + lev * (1 - weight)``
        with its endpoint snap.  The synthetic selftest and the two
        pins above drive ``_hybrid_upper_bound`` (default form) and
        ``/score`` over corpus lanes, but nothing in the suite drives
        the real find entry point over the corpus at a weight where
        a regrouped hoisted term (``100.0 - 100.0 * weight``) or a
        regrouped survivor sum (``jaccard * (100 * weight)``) diverges
        from scalar ``score_hybrid`` on this fixture -- both faults
        are asserted divergent below, so a clean pass here would be
        vacuous.  Every returned lane is compared as raw float64 bits
        against the scalar oracle (``score_hybrid`` over scalar
        ``minhash_jaccard`` and ``fuzz.ratio``), in ranked order with
        checksum identity, at ``top_n`` sizes that also sweep the
        prune (once the heap fills, later candidates are pruned by
        the hoisted bound and never reach ``fuzz.ratio`` -- the
        oracle scores everything, so a bound a few ulps low that
        pruned a genuine top-n candidate shows as a missing or
        reordered lane).
        """
        from rapidfuzz import fuzz
        from sqlmodel import Session, SQLModel, create_engine

        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::37]
        texts = [_read(name) for name in picked]
        blobs = _corpus_blobs(picked, num_perm=128)
        self.assertEqual(
            len(set(blobs)),
            len(blobs),
            "picked corpus blobs are not distinct; find parity would be vacuous",
        )
        self.assertGreaterEqual(len(picked), 8, "find pick too small; prune sweep would be vacuous")
        # Both fault-sensitive weights the hybrid-bound pin uses.
        # At each, the regrouped hoisted bound term and the regrouped
        # survivor sum are asserted to diverge somewhere on this
        # fixture (non-vacuity), and the oracle must carry interior
        # lanes beside the perfect-match snap lane.
        for weight in (0.0646, 0.8839):
            with self.subTest(weight=weight):
                jaccards = [minhash_jaccard(blobs[0], blob) for blob in blobs]
                levenshteins = [float(fuzz.ratio(texts[0], text)) for text in texts]
                oracle = [
                    (
                        score_hybrid(jaccard, levenshtein, weight),
                        index,
                    )
                    for index, (jaccard, levenshtein) in enumerate(
                        zip(jaccards, levenshteins, strict=True)
                    )
                ]
                # Validated bits (``_bound_bits``), not bare
                # ``_PACK_LANE``: a bare pack reads two NaN lanes as
                # agreeing and a bool/int lane as its float twin, so
                # a fault guard built on it could pass over garbage
                # lanes instead of failing loudly -- the same reason
                # the hybrid-bound pin packs through ``_bound_bits``.
                bound_fault_differs = any(
                    jaccard != 1
                    and _bound_bits(
                        [
                            min(
                                100.0,
                                max(
                                    0.0,
                                    (jaccard * 100 * weight) + (100.0 - 100.0 * weight),
                                ),
                            )
                        ]
                    )
                    != _bound_bits([score_hybrid(jaccard, 100.0, weight)])
                    for jaccard in jaccards
                )
                self.assertTrue(
                    bound_fault_differs,
                    f"regrouped hoisted bound term agrees everywhere at "
                    f"weight {weight} on this fixture; find bit check "
                    "would be vacuous for the hoisted-term copy",
                )
                hybrid_fault_differs = any(
                    not (
                        (jaccard == 1 and levenshtein == 100) or (jaccard == 0 and levenshtein == 0)
                    )
                    and _bound_bits(
                        [
                            min(
                                100.0,
                                max(
                                    0.0,
                                    (jaccard * (100 * weight)) + (levenshtein * (1 - weight)),
                                ),
                            )
                        ]
                    )
                    != _bound_bits([score_hybrid(jaccard, levenshtein, weight)])
                    for jaccard, levenshtein in zip(jaccards, levenshteins, strict=True)
                )
                self.assertTrue(
                    hybrid_fault_differs,
                    f"regrouped survivor sum agrees everywhere at weight "
                    f"{weight} on this fixture; find bit check would be "
                    "vacuous for the inlined hybrid copy",
                )
                self.assertTrue(
                    any(0.0 < value < 100.0 for value, _index in oracle),
                    "no interior oracle lane; find bit check would be vacuous",
                )
                self.assertEqual(
                    _bound_bits([oracle[0][0]]),
                    _bound_bits([100.0]),
                    "identical corpus lane must score exactly 100.0; fixture would be vacuous",
                )
                engine = create_engine("sqlite:///:memory:")
                SQLModel.metadata.create_all(engine)
                with Session(engine) as session:
                    for index, (name, text, blob) in enumerate(
                        zip(picked, texts, blobs, strict=True)
                    ):
                        session.add(
                            Snippet(
                                checksum=f"{index:064d}",
                                names=json.dumps([name]),
                                code=text,
                                minhash=blob,
                                tags="[]",
                                collection=None,
                            )
                        )
                    session.commit()
                    # top_n=1 keeps only the snap lane (the prune
                    # cannot be wrong there); top_n=len(picked)
                    # scores every lane with no eviction but the
                    # prune still runs once the heap fills; the
                    # middle size evicts and prunes genuine
                    # candidates.  Threshold 0.0 bands at 128x1, so
                    # the LSH still only returns rows sharing a
                    # single-permutation bucket with the query --
                    # score the oracle over exactly that population
                    # (the index production built) instead of every
                    # stored row, and rank by position in that
                    # sorted candidate list, which is the tie-break
                    # index the production heap uses.
                    from resembl.lsh import ResemblLSH

                    # Prime the index through the real entry point
                    # (top_n=0 returns the candidate count without
                    # scoring): a direct query before any build
                    # answers over an empty bucket table.
                    primed_count, primed_matches = snippet_find_matches(
                        session,
                        texts[0],
                        top_n=0,
                        threshold=0.0,
                        num_permutations=128,
                        jaccard_weight=weight,
                    )
                    self.assertEqual(primed_matches, [])
                    candidate_keys = ResemblLSH(session, 0.0, 128).query(blobs[0])
                    self.assertEqual(
                        len(candidate_keys),
                        primed_count,
                        "primed candidate count diverged from the index "
                        "population; oracle would grade a different set",
                    )
                    self.assertGreaterEqual(
                        len(candidate_keys),
                        8,
                        "LSH returned too few candidates; find prune sweep would be vacuous",
                    )
                    # Checksums are decimal indices zero-padded, so
                    # recover the row index by exact key lookup --
                    # ``int(key, 16)`` would misread index 16 as 22.
                    key_to_index = {f"{index:064d}": index for index in range(len(picked))}
                    candidate_oracle = [
                        (
                            score_hybrid(
                                jaccards[key_to_index[key]],
                                levenshteins[key_to_index[key]],
                                weight,
                            ),
                            position,
                            key_to_index[key],
                        )
                        for position, key in enumerate(candidate_keys)
                    ]
                    self.assertTrue(
                        any(
                            _bound_bits(
                                [
                                    min(
                                        100.0,
                                        max(
                                            0.0,
                                            (jaccards[_index] * (100 * weight))
                                            + (levenshteins[_index] * (1 - weight)),
                                        ),
                                    )
                                ]
                            )
                            != _bound_bits([value])
                            for value, _position, _index in candidate_oracle
                            if not (jaccards[_index] == 1 and levenshteins[_index] == 100)
                            and not (jaccards[_index] == 0 and levenshteins[_index] == 0)
                        ),
                        "regrouped survivor sum agrees on every LSH "
                        "candidate; find bit check would be vacuous "
                        "for the inlined hybrid copy",
                    )
                    ranked_candidates = sorted(
                        candidate_oracle, key=lambda lane: (-lane[0], lane[1])
                    )
                    for top_n in (1, 3, len(candidate_keys)):
                        with self.subTest(top_n=top_n):
                            num_candidates, matches = snippet_find_matches(
                                session,
                                texts[0],
                                top_n=top_n,
                                threshold=0.0,
                                num_permutations=128,
                                jaccard_weight=weight,
                            )
                            self.assertEqual(
                                num_candidates,
                                len(candidate_keys),
                                "find candidate count diverged from the "
                                "index population at threshold 0.0; oracle "
                                "would grade lanes production never scored",
                            )
                            want = ranked_candidates[:top_n]
                            self.assertEqual(
                                len(matches),
                                len(want),
                                f"find returned {len(matches)} lanes, "
                                f"want {len(want)} at top_n={top_n}",
                            )
                            for lane, (
                                (got_snippet, got_score),
                                (want_value, _position, want_index),
                            ) in enumerate(zip(matches, want, strict=True)):
                                with self.subTest(lane=lane):
                                    self.assertEqual(
                                        got_snippet.checksum,
                                        f"{want_index:064d}",
                                        f"find lane {lane} ranked the wrong "
                                        f"candidate (got {got_snippet.checksum!r}, "
                                        f"want index {want_index})",
                                    )
                                    self.assertEqual(
                                        _bound_bits([got_score]),
                                        _bound_bits([want_value]),
                                        f"find lane {lane} bits diverged from "
                                        f"scalar score_hybrid (got {got_score!r}, "
                                        f"want {want_value!r}, weight {weight!r})",
                                    )

    def test_optimal_param_lanes_match_scalar_fsum_on_corpus_widths(self):
        """Quadrature-lane banding winner equals the scalar ``fsum`` winner.

        ``optimal_param`` builds every candidate's FP/FN terms in NumPy
        lanes (one column per ``(b, r)`` divisor split) and reduces
        each candidate with ``math.fsum``; ``banding_params`` is its
        equal-weight (0.5, 0.5) form behind every LSH build.  The
        reference below recomputes the same terms with a plain-Python
        scalar loop over the cached Gauss-Legendre nodes/weights and
        keeps the first minimum in ``(b`` ascending, ``r`` ascending)
        order, so a lane reassociation (a BLAS matmul reduction), a
        swapped FP/FN weight, a last-on-tie scan, or a dropped
        subnormal-weight normalization fails here on the widths the
        corpus actually ships.  The synthetic self-check pins this
        equality on generated cases; this file pins it at the corpus
        widths (128 default, 97 non-dyadic, 100 used by the
        similarity picks) so a quadrature change that only surfaces
        at a shipped width fails here.

        Cases include the documented near-tie flip (thresholds
        0.1406 / 0.1406009 band differently at 128 only a hair apart),
        the all-zero-weight tie (first candidate wins), and the
        subnormal-weight extremes (equal subnormals are the
        equal-weight search; a single-sided subnormal is that side's
        one-sided search -- an unnormalized ``fsum * 5e-324`` underflows
        every error to 0.0 and returns ``(1, 1)``).  Non-vacuity: the
        shipped widths are taken from real corpus fingerprints (the
        picked blobs are distinct and carry those widths), swapping
        the asymmetric weights must move the scalar winner, and the
        near-tie winners must differ from each other.
        """
        # Local imports keep the module import-light at collection
        # time, matching the sibling tests' entry points.
        from resembl.core import adaptive_worker_count, available_cpu_count
        from resembl.minhash import _quad_nodes_weights

        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        nodes, weights = _quad_nodes_weights()
        node_list = nodes.tolist()
        weight_list = weights.tolist()

        def scalar_best(
            threshold: float, num_perm: int, w_fp: float, w_fn: float
        ) -> tuple[int, int]:
            # Refuse the same domain ``optimal_param`` refuses, with
            # the same ``ValueError``: a NaN threshold/weight makes
            # every error NaN and ``err < best_err`` always False, so
            # an unguarded argmin silently returns the first candidate
            # ``(1, 1)``; a negative weight inverts the ``max`` scale
            # below and searches the wrong objective.  Mirroring the
            # production checks (finite, threshold in [0, 1], weights
            # finite and non-negative) keeps this reference an oracle
            # for the shipped contract rather than a second, laxer
            # implementation of it.
            if (
                isinstance(threshold, bool)
                or not isinstance(threshold, (int, float))
                or not math.isfinite(threshold)
                or not 0.0 <= threshold <= 1.0
            ):
                raise ValueError(f"threshold must be in [0.0, 1.0], got {threshold!r}")
            for label, weight_value in (
                ("false_positive_weight", w_fp),
                ("false_negative_weight", w_fn),
            ):
                if (
                    isinstance(weight_value, bool)
                    or not isinstance(weight_value, (int, float))
                    or not math.isfinite(weight_value)
                    or weight_value < 0.0
                ):
                    raise ValueError(
                        f"{label} must be a finite non-negative number, got {weight_value!r}"
                    )
            # Reference normalizes by the larger weight exactly as the
            # documented scale-invariance contract states (winner
            # depends only on the ratio); both-zero stays zero.
            scale = max(w_fp, w_fn)
            if scale > 0.0:
                fp_w, fn_w = w_fp / scale, w_fn / scale
            else:
                fp_w = fn_w = 0.0
            # A side whose normalized weight is zero contributes
            # ``fsum(terms) * 0.0``: every term is finite (``s`` in
            # ``[0, 1]``, inners in ``[0, 1]``, factors finite), so
            # that product is exactly ``0.0`` and building and summing
            # its terms per candidate repeats work that cannot reach
            # the error.  ``threshold == 0`` zeroes every FP factor
            # (and ``threshold == 1`` every FN factor) the same way,
            # so its terms are all ``0.0`` and its ``fsum`` is ``0.0``
            # at either weight: skip those sides too, exactly, rather
            # than re-deriving a zero per candidate.  Both-zero weights
            # then leave ``err == 0.0`` for every candidate and the
            # first-minimum scan still picks ``(1, 1)``.  The gate is
            # decided before the sides are built, so a skipped side
            # builds no ``s``/factor/inner lists it never reads.
            do_fp = fp_w != 0.0 and threshold != 0.0
            do_fn = fn_w != 0.0 and threshold != 1.0
            s_pos_list = [threshold * (node + 1.0) / 2.0 for node in node_list] if do_fp else []
            s_neg_list = (
                [threshold + (1.0 - threshold) * (node + 1.0) / 2.0 for node in node_list]
                if do_fn
                else []
            )
            fp_factor = [weight * (threshold / 2.0) for weight in weight_list] if do_fp else []
            fn_factor = (
                [weight * ((1.0 - threshold) / 2.0) for weight in weight_list] if do_fn else []
            )
            inners = {
                r: (
                    [1.0 - s_pos**r for s_pos in s_pos_list] if do_fp else [],
                    [1.0 - s_neg**r for s_neg in s_neg_list] if do_fn else [],
                )
                for r in range(1, num_perm + 1)
            }
            best_pair: tuple[int, int] | None = None
            best_err: float | None = None
            for b in range(1, num_perm + 1):
                for r in range(1, num_perm // b + 1):
                    fp_inner, fn_inner = inners[r]
                    err = 0.0
                    if do_fp:
                        err += (
                            math.fsum(
                                [
                                    fp_factor[i] * (1.0 - fp_inner[i] ** b)
                                    for i in range(len(node_list))
                                ]
                            )
                            * fp_w
                        )
                    if do_fn:
                        err += (
                            math.fsum(
                                [
                                    fn_factor[i] * (1.0 - (1.0 - fn_inner[i] ** b))
                                    for i in range(len(node_list))
                                ]
                            )
                            * fn_w
                        )
                    if best_err is None or err < best_err:
                        best_err = err
                        best_pair = (b, r)
            assert best_pair is not None
            return best_pair

        # Shipped widths, proven against real corpus fingerprints:
        # each picked blob carries its width in the packed header, so
        # the widths below grade the shapes this corpus ships, not
        # numbers typed into the test.
        for num_perm in (128, 97, 100):
            blobs = _corpus_blobs(picked, num_perm=num_perm)
            self.assertEqual(
                len(set(blobs)),
                len(blobs),
                f"picked corpus blobs at {num_perm} are not distinct; "
                "width guard would be vacuous",
            )
            self.assertEqual(
                {minhash_num_perm(blob) for blob in blobs},
                {num_perm},
                f"corpus blobs do not carry the shipped width {num_perm}",
            )

        cases = (
            (0.5, 128, 0.5, 0.5),
            (0.1406, 128, 0.5, 0.5),
            (0.1406009, 128, 0.5, 0.5),
            (0.05, 97, 0.2, 0.8),
            (0.37, 100, 0.9, 0.1),
            (0.8, 97, 1.0, 0.0),
            (0.5, 128, 0.0, 0.0),
        )
        for threshold, num_perm, w_fp, w_fn in cases:
            with self.subTest(threshold=threshold, num_perm=num_perm, weights=(w_fp, w_fn)):
                want = scalar_best(threshold, num_perm, w_fp, w_fn)
                got = optimal_param(threshold, num_perm, w_fp, w_fn)
                self.assertEqual(
                    got,
                    want,
                    f"threshold={threshold} num_perm={num_perm} weights=({w_fp}, {w_fn}): "
                    f"quadrature lanes picked {got}, scalar fsum reference picked {want}",
                )
                # The equal-weight cases also pin the shipped
                # ``banding_params`` entry point the LSH build uses.
                if w_fp == 0.5 and w_fn == 0.5:
                    self.assertEqual(
                        banding_params(threshold, num_perm),
                        want,
                        "banding_params diverged from the scalar winner",
                    )
        # Refusal parity: production rejects a non-finite or
        # out-of-domain threshold/weight with ``ValueError`` (a NaN
        # error would otherwise propagate through ``fsum`` and the
        # argmin would silently return an arbitrary banding), so the
        # scalar reference must refuse the same inputs instead of
        # fabricating a winner -- with NaN every ``err < best_err``
        # is False and the first candidate ``(1, 1)`` wins by
        # default, and with a negative weight the ``max`` scale
        # inverts the search (``(-1.0, 0.5)`` picked ``(128, 1)``).
        for bad_threshold, bad_w_fp, bad_w_fn in (
            (float("nan"), 0.5, 0.5),
            (0.5, float("nan"), 0.5),
            (0.5, 0.5, float("nan")),
            (0.5, float("inf"), 0.5),
            (1.5, 0.5, 0.5),
            (-0.5, 0.5, 0.5),
            (0.5, -1.0, 0.5),
            (0.5, 0.5, -1.0),
        ):
            with self.subTest(threshold=bad_threshold, weights=(bad_w_fp, bad_w_fn), refusal=True):
                with self.assertRaises(ValueError):
                    scalar_best(bad_threshold, 128, bad_w_fp, bad_w_fn)
                with self.assertRaises(ValueError):
                    optimal_param(bad_threshold, 128, bad_w_fp, bad_w_fn)
        # Documented near-tie flip and tie/scale corners, exact.
        self.assertEqual(optimal_param(0.1406, 128, 0.5, 0.5), (59, 2))
        self.assertEqual(optimal_param(0.1406009, 128, 0.5, 0.5), (58, 2))
        self.assertEqual(optimal_param(0.5, 128, 0.0, 0.0), (1, 1))
        self.assertEqual(optimal_param(0.5, 128, 5e-324, 5e-324), optimal_param(0.5, 128, 0.5, 0.5))
        self.assertEqual(optimal_param(0.5, 128, 0.0, 5e-324), optimal_param(0.5, 128, 0.0, 1.0))
        self.assertEqual(optimal_param(0.5, 128, 5e-324, 0.0), optimal_param(0.5, 128, 1.0, 0.0))
        # Non-vacuity: swapping FP/FN weights moves this winner, so a
        # weight swap in the lane form cannot hide behind the fixture.
        self.assertNotEqual(
            scalar_best(0.37, 100, 0.9, 0.1),
            scalar_best(0.37, 100, 0.1, 0.9),
            "swapped weights keep the winner; FP/FN pairing check would be vacuous",
        )

        # Worker-band sizing over the real corpus length: every pooled
        # form (import, db_reindex, auto-reindex in find/serve) sizes
        # its pool through ``available_cpu_count`` +
        # ``adaptive_worker_count``.  A machine-wide ``cpu_count``
        # sizing still passes the banded-byte pins (they inject their
        # own job counts) while a pinned process (``taskset``) spawns
        # more bands than cores.  Pin the affinity fallback chain and
        # the ~100-items-per-worker cap at the corpus length itself:
        # 689 files earn ``689 // 100 + 1 == 7`` uncapped bands, so a
        # cap of 3 (affinity) must return 3 and a cap of 64 must
        # return 7 -- the corpus crossing distinguishes the two.
        corpus_len = len(files)
        self.assertEqual(
            adaptive_worker_count(corpus_len, 3),
            3,
            "band count over the corpus not capped by affinity CPUs",
        )
        self.assertEqual(
            adaptive_worker_count(corpus_len, 64),
            corpus_len // 100 + 1,
            "band count over the corpus diverged from the ~100-items rule",
        )
        self.assertGreater(
            corpus_len // 100 + 1,
            3,
            "corpus too small to distinguish the affinity cap from the item rule",
        )
        with patch("resembl.core.os.process_cpu_count", return_value=0, create=True):
            self.assertEqual(available_cpu_count(), 1, "zero affinity count must floor at 1 band")
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2}, create=True),
            patch("resembl.core.os.cpu_count", return_value=64),
        ):
            self.assertEqual(
                available_cpu_count(),
                3,
                "affinity mask must cap bands below the machine-wide count",
            )
            self.assertEqual(
                adaptive_worker_count(corpus_len, available_cpu_count()),
                3,
                "pooled sizing over the corpus must cap at the affinity count",
            )
        with (
            patch("resembl.core.os.process_cpu_count", return_value=None, create=True),
            patch(
                "resembl.core.os.sched_getaffinity",
                return_value={0, 1, 2, 3},
                create=True,
            ),
            patch("resembl.core.os.cpu_count", return_value=64),
        ):
            self.assertEqual(
                available_cpu_count(),
                4,
                "indeterminable preferred count must fall through to the mask",
            )
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch(
                "resembl.core.os.sched_getaffinity",
                side_effect=OSError("no affinity"),
                create=True,
            ),
            patch("resembl.core.os.cpu_count", return_value=9),
        ):
            self.assertEqual(
                available_cpu_count(),
                9,
                "failed affinity mask must fall through to cpu_count",
            )
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value=set(), create=True),
            patch("resembl.core.os.cpu_count", return_value=0),
        ):
            self.assertEqual(
                available_cpu_count(),
                1,
                "empty mask and zero cpu_count must floor at 1",
            )

    def test_optimal_param_threshold_edges_match_scalar_fsum_on_corpus_widths(self):
        """Edge thresholds 0.0/1.0 lanes equal the scalar ``fsum`` winner.

        The sibling quadrature pin above covers thresholds strictly
        inside (0, 1) (0.05--0.8), where both FP and FN lane terms
        are live.  At the contract's inclusive edges one side
        collapses: at 0.0 every FP term is zero and the winner is
        decided by FN alone (equal/FN weights pick ``(num_perm, 1)``,
        FP-only picks the first candidate ``(1, 1)``); at 1.0 the
        mirror holds (equal/FP pick ``(1, num_perm)``, FN-only picks
        ``(1, 1)``).  A lane fault that swapped the FP/FN weights,
        substituted ``s_pos`` for ``s_neg`` (or the reverse), or
        dropped the subnormal-weight normalization therefore moves
        the edge winner while every interior case above still
        passes.  The reference recomputes the documented terms with
        a plain-Python scalar loop and ``math.fsum`` at the corpus
        widths (128 default, 97 non-dyadic, 100 similarity pick),
        proven shipped below from real corpus fingerprint headers.

        Non-vacuity: swapping the one-sided weights must move the
        scalar winner at each edge, and the equal-weight winners
        must sit at opposite corners (``(num_perm, 1)`` at 0.0,
        ``(1, num_perm)`` at 1.0), so a collapsed-edge fault cannot
        pass over a fixture whose winners coincide.
        """
        from resembl.minhash import _quad_nodes_weights

        files = _corpus_files()
        self.assertGreater(len(files), 0, "test corpus is missing")
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        nodes, weights = _quad_nodes_weights()
        node_list = nodes.tolist()
        weight_list = weights.tolist()

        def scalar_best(
            threshold: float, num_perm: int, w_fp: float, w_fn: float
        ) -> tuple[int, int]:
            # Same documented normalization and first-minimum scan as
            # the sibling pin's reference (scale by the larger weight;
            # both-zero stays zero), re-derived here so this pin
            # grades the edge lanes without sharing the sibling's
            # interior-case loop.  The sibling's domain validation is
            # mirrored too: without it a NaN threshold makes every
            # error NaN and the argmin silently keeps ``(1, 1)``, a
            # threshold past 1 searches outside the probability
            # domain, and a negative weight inverts the ``max`` scale
            # into a negative normalized weight -- a second, laxer
            # oracle than the shipped contract this pin grades.
            if (
                isinstance(threshold, bool)
                or not isinstance(threshold, (int, float))
                or not math.isfinite(threshold)
                or not 0.0 <= threshold <= 1.0
            ):
                raise ValueError(f"threshold must be in [0.0, 1.0], got {threshold!r}")
            for label, weight_value in (
                ("false_positive_weight", w_fp),
                ("false_negative_weight", w_fn),
            ):
                if (
                    isinstance(weight_value, bool)
                    or not isinstance(weight_value, (int, float))
                    or not math.isfinite(weight_value)
                    or weight_value < 0.0
                ):
                    raise ValueError(
                        f"{label} must be a finite non-negative number, got {weight_value!r}"
                    )
            scale = max(w_fp, w_fn)
            if scale > 0.0:
                fp_w, fn_w = w_fp / scale, w_fn / scale
            else:
                fp_w, fn_w = 0.0, 0.0
            # Zero-contribution sides skipped exactly as in the
            # sibling pin: a zero normalized weight multiplies a
            # finite ``fsum`` by ``0.0``, and at these edges
            # ``threshold == 0`` zeroes every FP factor while
            # ``threshold == 1`` zeroes every FN factor.  The gate is
            # decided before the sides are built, so a skipped side
            # builds no ``s``/factor/inner lists it never reads.
            do_fp = fp_w != 0.0 and threshold != 0.0
            do_fn = fn_w != 0.0 and threshold != 1.0
            s_pos_list = [threshold * (node + 1.0) / 2.0 for node in node_list] if do_fp else []
            s_neg_list = (
                [threshold + (1.0 - threshold) * (node + 1.0) / 2.0 for node in node_list]
                if do_fn
                else []
            )
            fp_factor = [weight * (threshold / 2.0) for weight in weight_list] if do_fp else []
            fn_factor = (
                [weight * ((1.0 - threshold) / 2.0) for weight in weight_list] if do_fn else []
            )
            inners = {
                r: (
                    [1.0 - s_pos**r for s_pos in s_pos_list] if do_fp else [],
                    [1.0 - s_neg**r for s_neg in s_neg_list] if do_fn else [],
                )
                for r in range(1, num_perm + 1)
            }
            best_pair: tuple[int, int] | None = None
            best_err: float | None = None
            for b in range(1, num_perm + 1):
                for r in range(1, num_perm // b + 1):
                    fp_inner, fn_inner = inners[r]
                    err = 0.0
                    if do_fp:
                        err += (
                            math.fsum(
                                [
                                    fp_factor[i] * (1.0 - fp_inner[i] ** b)
                                    for i in range(len(node_list))
                                ]
                            )
                            * fp_w
                        )
                    if do_fn:
                        err += (
                            math.fsum(
                                [
                                    fn_factor[i] * (1.0 - (1.0 - fn_inner[i] ** b))
                                    for i in range(len(node_list))
                                ]
                            )
                            * fn_w
                        )
                    if best_err is None or err < best_err:
                        best_err = err
                        best_pair = (b, r)
            assert best_pair is not None
            return best_pair

        # Shipped widths, proven against real corpus fingerprints.
        for num_perm in (128, 97, 100):
            blobs = _corpus_blobs(picked, num_perm=num_perm)
            self.assertEqual(
                len(set(blobs)),
                len(blobs),
                f"picked corpus blobs at {num_perm} are not distinct; "
                "edge width guard would be vacuous",
            )
            self.assertEqual(
                {minhash_num_perm(blob) for blob in blobs},
                {num_perm},
                f"corpus blobs do not carry the shipped width {num_perm}",
            )

        # Non-vacuity: one-sided weight swaps move the winner at
        # each edge, and the equal-weight corners are opposite.
        for threshold in (0.0, 1.0):
            self.assertNotEqual(
                scalar_best(threshold, 128, 1.0, 0.0),
                scalar_best(threshold, 128, 0.0, 1.0),
                f"one-sided weights coincide at threshold {threshold}; "
                "edge parity would be vacuous",
            )
        self.assertNotEqual(
            scalar_best(0.0, 128, 0.5, 0.5),
            scalar_best(1.0, 128, 0.5, 0.5),
            "equal-weight edge corners coincide; edge parity would be vacuous",
        )

        edge_weights = ((0.5, 0.5), (1.0, 0.0), (0.0, 1.0), (0.0, 0.0), (5e-324, 5e-324))
        cases = [
            *[
                (threshold, num_perm, w_fp, w_fn)
                for num_perm in (128, 97, 100)
                for threshold in (0.0, 1.0)
                for w_fp, w_fn in edge_weights
            ],
            (0.0, 128, 5e-324, 1.0),
            (1.0, 128, 1.0, 5e-324),
        ]
        for threshold, num_perm, w_fp, w_fn in cases:
            with self.subTest(threshold=threshold, num_perm=num_perm, weights=(w_fp, w_fn)):
                want = scalar_best(threshold, num_perm, w_fp, w_fn)
                got = optimal_param(threshold, num_perm, w_fp, w_fn)
                self.assertEqual(
                    got,
                    want,
                    f"threshold={threshold} num_perm={num_perm} weights=({w_fp}, {w_fn}): "
                    f"edge quadrature lanes picked {got}, scalar fsum reference picked {want}",
                )
                # Equal-weight edges also pin banding_params, the
                # shipped LSH entry point, at its corners.
                if (w_fp, w_fn) == (0.5, 0.5):
                    self.assertEqual(
                        banding_params(threshold, num_perm),
                        want,
                        "banding_params diverged from the scalar winner at the edge",
                    )

    def test_cfg_similarity_lanes_match_scalar_bits_on_corpus(self):
        """CFG lanes keep the scalar final-sum rounding, bit for bit.

        ``cfg_similarity`` reduces three float sub-lanes -- the block
        and edge min/max ratios and the block-size histogram cosine --
        into one score as ``(block + edge + cosine) / 3.0`` clamped to
        ``[0.0, 1.0]``.  The sibling pins elsewhere assert only lanes
        where that sum is exact or clamped (identical CFGs at 1.0,
        one-empty at 0.0, ``1.0 / 30.0``, ``1.0 / 3.0``, ``2.0 / 3.0``),
        so a regrouped final sum -- ``(block + cosine + edge)`` or
        ``* (1.0 / 3.0)`` in place of ``/ 3.0`` -- keeps every one of
        those lanes while moving interior lanes by an ulp.  This
        drives the shipped function over corpus-derived CFGs (the
        same ``files[::61]`` picks every other pin here uses) and
        compares every lane as raw float64 bits against an
        independent scalar reference that copies the shipped term
        order and the ``min``/``max`` zero cases verbatim -- never
        through a tolerance, and never through the formatted
        ``%.2f`` compare-table rendering, which quantizes the lanes
        and would hide exactly this drift.

        Non-vacuity: the fixture must contain interior lanes (strictly
        between 0.0 and 1.0, so no clamp can hide a regrouping) whose
        regrouped bits differ from the scalar bits -- counted below
        by re-evaluating the planted regrouping inline.  A corpus
        whose CFGs all score at the endpoints, or whose lanes happen
        to round identically under both orders, fails here instead
        of passing over a form it cannot grade.  The shipped lanes
        are also asserted bit-symmetric (``cfg(a, b)`` vs
        ``cfg(b, a)``): the exact-arithmetic formula is symmetric,
        and both orders round through the same integer ratios and
        integer dot products, so asymmetry is drift, not rounding.
        """
        files = _corpus_files()
        _assert_corpus_pinned(self, files)
        picked = files[::61]
        texts = [_read(name) for name in picked]
        self.assertGreaterEqual(
            len(texts), 4, "fewer than four corpus picks; CFG parity would be vacuous"
        )
        cfgs = [cfg_extract(text) for text in texts]
        self.assertEqual(
            len({(cfg["num_blocks"], cfg["num_edges"], tuple(cfg["block_sizes"])) for cfg in cfgs}),
            len(cfgs),
            "picked corpus CFGs are not distinct; parity would be vacuous",
        )

        def _ratio(a: int, b: int) -> float:
            if a == 0 and b == 0:
                return 1.0
            if a == 0 or b == 0:
                return 0.0
            return min(a, b) / max(a, b)

        def _scalar_cfg(first: dict, second: dict) -> tuple[float, tuple[float, float, float]]:
            # Mirror the shipped zero-block early returns and its
            # non-negative validation before the histogram walk: an
            # unguarded average over (block, edge, cosine) scores two
            # empty CFGs at (1.0 + 1.0 + 0.0) / 3.0 and an empty CFG
            # against a one-block CFG at 1.0 / 3.0, where the shipped
            # function returns 1.0 and 0.0 before any sub-metric; a
            # negative block size squares into the cosine in the
            # reference while the shipped function refuses it.
            counts = (
                first["num_blocks"],
                second["num_blocks"],
                first["num_edges"],
                second["num_edges"],
            )
            for count in counts:
                if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                    raise ValueError(f"CFG count must be a non-negative integer, got {count!r}")
            # ``block``/``edge`` still ride the returned tuple for the
            # regrouped-fault count below; the shipped early returns
            # fix the score, not the sub-metric components.
            block = _ratio(first["num_blocks"], second["num_blocks"])
            edge = _ratio(first["num_edges"], second["num_edges"])
            hist1: dict[int, int] = {}
            for size in first["block_sizes"]:
                if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                    raise ValueError(f"block size must be a non-negative integer, got {size!r}")
                hist1[size] = hist1.get(size, 0) + 1
            hist2: dict[int, int] = {}
            for size in second["block_sizes"]:
                if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                    raise ValueError(f"block size must be a non-negative integer, got {size!r}")
                hist2[size] = hist2.get(size, 0) + 1
            if first["num_blocks"] == 0 and second["num_blocks"] == 0:
                return 1.0, (block, edge, 0.0)
            if first["num_blocks"] == 0 or second["num_blocks"] == 0:
                return 0.0, (block, edge, 0.0)
            dot = sum(count * hist2[size] for size, count in hist1.items() if size in hist2)
            sq1 = sum(a * a for a in hist1.values())
            sq2 = sum(b * b for b in hist2.values())
            mag1 = math.sqrt(sq1)
            mag2 = math.sqrt(sq2)
            cosine = 0.0 if sq1 == 0 or sq2 == 0 else min(1.0, max(0.0, dot / (mag1 * mag2)))
            return min(1.0, max(0.0, (block + edge + cosine) / 3.0)), (block, edge, cosine)

        interior = 0
        regroup_sensitive = 0
        for i, first in enumerate(cfgs):
            for j, second in enumerate(cfgs):
                if i == j:
                    continue
                with self.subTest(first=picked[i], second=picked[j]):
                    want, (block, edge, cosine) = _scalar_cfg(first, second)
                    got = cfg_similarity(first, second)
                    self.assertEqual(
                        _float_bits([got]),
                        _float_bits([want]),
                        f"CFG lanes ({picked[i]}, {picked[j]}) diverged from scalar bits",
                    )
                    reverse = cfg_similarity(second, first)
                    self.assertEqual(
                        _float_bits([reverse]),
                        _float_bits([got]),
                        f"CFG lanes ({picked[j]}, {picked[i]}) are not bit-symmetric",
                    )
                    if 0.0 < want < 1.0:
                        interior += 1
                        regrouped = min(1.0, max(0.0, (block + cosine + edge) * (1.0 / 3.0)))
                        if _float_bits([regrouped]) != _float_bits([want]):
                            regroup_sensitive += 1
        self.assertGreater(
            interior, 0, "no interior corpus CFG lane; endpoint lanes cannot grade rounding"
        )
        self.assertGreater(
            regroup_sensitive,
            0,
            "no interior corpus CFG lane moves under a regrouped final sum; "
            "parity would be vacuous",
        )


if __name__ == "__main__":
    unittest.main()
