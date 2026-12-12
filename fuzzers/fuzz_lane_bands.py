#!/usr/bin/env python3
"""A fuzzer for the chunked find lanes and the banded reindex pool.

Two shipped forms split work across bands and claim the one-thread
result byte-for-byte, and no fuzzer reached either before:

* :func:`resembl.core._find_candidate_jaccards` (the normalized find
  lanes, chunked at ``_FIND_CANDIDATE_CHUNK``) and its raw twin
  :func:`resembl.core._find_candidate_raw_jaccards` (chunked at
  ``_FIND_RAW_CANDIDATE_CHUNK``) return ``(keys, jaccards)``
  positionally aligned with the scorable candidates.  A
  chunk-boundary drop, duplicate or reorder, a corrupt/stale/vanished
  candidate leaking into the lanes, or a spare lane scored against
  the wrong row corrupts every ranking built on them while the
  batch Jaccard underneath stays correct.
* :func:`resembl.core.db_reindex` with ``jobs > 1`` splits the
  recomputation into process-pool batches.  A dropped or duplicated
  batch, a band starting one row late, or a silent sequential
  fallback leaves stale fingerprints in place while reporting
  success.

The harness drives the real entry points with structure-aware code
(fuzzed token streams built from a small mnemonic/register/immediate
vocabulary, so rows fingerprint distinctly) and asserts, lane by
lane as raw float64 bits and byte for byte:

* find lanes are chunk-independent (chunk sizes 1, an odd size
  leaving a short final batch over the row count, and the shipped
  default), equal scalar ``minhash_jaccard`` over the stored
  fingerprints, every surviving candidate scored exactly once in
  candidate order, and corrupt/stale/vanished candidates (seeded
  inside the chunked range on the normalized twin) absent from the
  lanes at every chunk size; the scorable filter
  (:func:`resembl.core._candidate_blobs_scorable`) behind those
  lanes refuses every unusable permutation count (out of range,
  bool/float/str/None, numpy lookalikes) by dropping every
  candidate instead of raising, and keeps a genuine lane -- int
  and numpy-integer widths included, at the floor and cap widths --
  beside stale/legacy/missing blobs;
* banded reindex submits every batch of ``ceil(rows / batch_size)``
  exactly once and in row order through a counting inline executor
  (a silent sequential fallback submits nothing and fails), and
  writes byte-identical fingerprints to the one-thread
  recomputation over destinations pre-filled with noise (an
  unwritten row keeps its noise, a band one row late writes the
  wrong fingerprint; at exactly ``rows == batch_size`` the pool
  must not engage at all (its entry threshold is ``rows >
  batch_size``, asserted in the fixed control — a flipped ``>=``
  engages the pool there and submits a batch); at the in-flight
  cap (``ceil(rows / batch_size) >= 2 * jobs``, so the in-loop
  drain branch runs) bands are applied in submission order even
  when a reverse-completion fake pool finishes newest first —
  every shorter shape drains only after the submit loop, so an
  in-loop completion-order apply fault would pass them all; past
  the SQLite periodic-commit interval (every 10 batches) the
  in-flight batches must survive the commit — 21 one-row batches
  at ``jobs=2`` trip it mid-flight, so a commit that detaches or
  drops queued batches (noticed only on a long reindex) fails here
  while every shorter shape passes with a single final commit;
* the import pool (``resembl.cli.import_cmd`` with ``jobs > 1``)
  banded over files submits every file exactly once, consumes
  results in submission order even when workers finish newest
  first, and writes byte-identical rows (row order,
  ``names``/alias order, stored code, fingerprints) to the
  one-thread import with ``jobs = 0``.  The fuzzer drives the real
  ``import_cmd`` loop through a recording in-process pool fake (the
  real worker ``_import_prepare_file`` runs for every submission,
  the fake ``wait`` finishes the newest pending future first), so
  a silent sequential fallback submits nothing and fails, and
  fewer files than bands / a short final window still run every
  job once;
* a pooled form whose pool fails mid-run (reindex and import) or
  up front (import) falls back to sequential and still lands
  byte-identical rows: the reindex lane and the import lane fail
  the first ``future.result()`` after submissions were consumed
  (so each redo must roll back, reset and re-apply, not keep a
  partial count or double-counted rejects), the import lane also
  fails the pool constructor (so the redo runs with no submitted
  job at all), and the stored rows compare byte-for-byte with
  the one-thread import.
  Shapes stay small: the alias-order case there uses
  identical content under two names in one small window, never
  the 10,000-row flush-straddling corpus the unit tests own.

No fuzzer input is needed for the assertions to mean anything: the
once-per-process fixed controls run the same checks over fixed
distinct codes, so a corpus that never draws a scorable shape
cannot pass with the lanes unexamined.  Chunk globals are restored
whatever the checks raise.
"""

import concurrent.futures
import json
import os
import struct
import sys
import threading
from collections.abc import Callable
from unittest.mock import patch

import atheris

with atheris.instrument_imports():
    from sqlmodel import Session, SQLModel, create_engine, delete, select

    from resembl import core as _core_module
    from resembl.core import (
        _candidate_blobs_scorable,
        _find_candidate_jaccards,
        _find_candidate_raw_jaccards,
        _reindex_prepare,
        code_create_minhash,
        db_reindex,
        snippet_add_batch,
        snippet_prepare,
    )
    from resembl.models import Snippet, minhash_jaccard, minhash_pack

#: Mnemonics/registers/immediates the fuzzed codes draw from: small
#: enough that generated listings overlap (interior Jaccard lanes
#: exist) and large enough that rows fingerprint distinctly.
_OPS = ("mov", "add", "op", "push", "call", "ret", "nop", "xor")
_REGS = ("eax", "ebx", "ecx", "edx", "esp", "ebp", "esi", "edi")

#: One in-memory engine reused by every check in this process:
#: creating an engine and its schema per check spent ~5 ms per
#: call on DDL instead of on the lanes.  Every check empties the
#: snippet table on entry (``_reset_engine``), so no state carries
#: between checks.  ``_CASE_LOCK`` serializes every case over the
#: shared engine; the pid is re-checked because libFuzzer's
#: ``-fork`` pool forks workers whose inherited ``:memory:``
#: connection would be shared with the parent.
_ENGINE = None
_ENGINE_PID = -1


def _reset_engine():
    """Return the shared engine with an empty snippet table.

    Caller holds ``_CASE_LOCK`` (directly or via ``_CONTROL_LOCK``).
    """
    global _ENGINE, _ENGINE_PID  # pylint: disable=global-statement
    pid = os.getpid()
    if _ENGINE is None or pid != _ENGINE_PID:
        # A ``StaticPool`` hands every session the one shared
        # connection: the default singleton-thread pool gives each
        # thread its own empty ``:memory:`` database (no tables --
        # the ``no such table`` failure _CASE_LOCK cannot prevent,
        # since pool affinity is per-thread).  Mirrors
        # ``fuzz_snippet_names.py``.
        from sqlalchemy.pool import StaticPool

        _ENGINE = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(_ENGINE)
        _ENGINE_PID = pid
    with Session(_ENGINE) as session:
        session.exec(delete(Snippet))
        session.commit()
    return _ENGINE


class _SkipCaseErrorError(Exception):
    """The fuzzed fixture cannot prove this lane; skip the case.

    Raised by the find helpers when the fuzzed codes' Jaccard lanes
    are too collapsed to prove bit parity (near-identical listings
    quantize to a handful of lanes at 128 permutations).  The
    per-input lane pass catches it and moves on -- the shape is a
    legitimate fuzz draw, not a production verdict -- while the
    fixed control (``_check_controls``) does not catch it, so a
    vacuous control still fails loudly.
    """


#: Pre-parsed ``">d"`` packer: ``struct.pack`` re-parses the format
#: string on every call, and this runs per lane per chunk size.
_DOUBLE_PACK = struct.Struct(">d").pack


def _float_bits(values: list[float]) -> list[bytes]:
    """Raw big-endian float64 bits per lane, sign of zero included."""
    return [_DOUBLE_PACK(value) for value in values]


def _fuzzed_codes(fdp: atheris.FuzzedDataProvider, count: int) -> list[str]:
    """Return *count* fuzzed listings with distinct token streams.

    Each listing varies its length and its mnemonic/register/
    immediate draws; a trailing per-row line guarantees distinct
    fingerprints even when the draws collide, so the byte compares
    below cannot pass over a collapsed corpus.
    """
    codes = []
    for row in range(count):
        lines = []
        for _ in range(fdp.ConsumeIntInRange(4, 24)):
            op = _OPS[fdp.ConsumeIntInRange(0, len(_OPS) - 1)]
            reg = _REGS[fdp.ConsumeIntInRange(0, len(_REGS) - 1)]
            imm = fdp.ConsumeIntInRange(0, 9)
            lines.append(f"{op} {reg}, {imm}")
        lines.append(f"extra_{row} eax")
        codes.append("\n".join(lines))
    return codes


def _distinct_codes(count: int) -> list[str]:
    """Return *count* fixed listings with distinct fingerprints.

    Varies instruction tails per row (the same shape the shipped
    lane self-test uses): a bare immediate normalizes away, which
    would collapse every fingerprint to one and vacate the compares.
    """
    return [
        "\n".join(
            [f"mov eax, {j % (i % 9 + 3)}" for j in range(20)]
            + [f"op_{i % 13} reg{j}" for j in range(i % 17)]
            + [f"extra_{i} eax"]
        )
        for i in range(count)
    ]


def _check_normalized_find(codes: list[str]) -> None:
    """Assert normalized find lanes are chunk-exact vs scalar bits.

    Drops are seeded inside the chunked range: a corrupt blob (bad
    magic), a stale-permutation blob and a vanished checksum (no
    row) must leave the lanes without them, at every chunk size.
    Non-vacuity: fingerprints distinct, at least one interior lane
    below 1.0 plus the exact-text lane at 1.0.
    """
    # Hold ``_CASE_LOCK`` for the whole check: ``_reset_engine`` empties
    # the shared engine and the chunk-global swap below is process-wide,
    # so two concurrent checks would delete each other's rows and score
    # at each other's chunk size (a spurious lane mismatch).
    with _CASE_LOCK:
        _check_normalized_find_locked(codes)


def _check_normalized_find_locked(codes: list[str]) -> None:
    """Body of ``_check_normalized_find``; caller holds ``_CASE_LOCK``."""
    query = codes[0]
    engine = _reset_engine()
    with Session(engine) as session:
        prepared = []
        for index, code in enumerate(codes):
            item = snippet_prepare(f"norm_{index}", code, 3, 128)
            assert item is not None
            prepared.append(item)
        snippet_add_batch(session, prepared)
        session.commit()
        rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
        assert len(rows) == len(codes), "fixture rows missing; check would be vacuous"
        query_packed = minhash_pack(code_create_minhash(query, ngram_size=3, num_perm=128))
        candidates = [row.checksum for row in rows]
        # Seed the drops inside the chunked range, never on the query
        # row: a fixed checksum-sorted position (2/6) can land on the
        # exact-text row -- whose 1.0 lane the asserts below require --
        # whenever its checksum sorts there, including when two fuzzed
        # codes normalize to one fingerprint (dedup keeps one row).
        # Exclude the query key, taken from its prepared checksum so a
        # normalized stored code still matches (``row.code == query``
        # would miss a row whose stored code differs by BOM/NFD), then
        # walk the candidate slots in preference order (2, 6, then the
        # nearest remaining slots).  Pick one drop on each side of the
        # chunk-5 boundary in ``ordered`` below (vanished inserted at
        # 4): the first preferred slot before it for the corrupt drop
        # and the first at/after it for the stale drop, so the drops
        # always straddle that chunk (both in the earlier chunk would
        # leave the boundary crossing unexamined, and the clamped
        # droppable offsets alone can collapse at the minimum row
        # count).  At every row count the callers use (>= 7) and every
        # query position both sides exist and are distinct.
        query_key = prepared[0][0]
        preferred_slots = [
            slot
            for slot in (2, 6, 3, 7, 4, 8, 5, 9, 1, 10, 0)
            if slot < len(candidates) and candidates[slot] != query_key
        ]
        early_slots = [slot for slot in preferred_slots if slot < 4]
        late_slots = [slot for slot in preferred_slots if slot >= 4]
        corrupt_key = candidates[early_slots[0] if early_slots else preferred_slots[0]]
        stale_key = candidates[late_slots[0] if late_slots else preferred_slots[1]]
        rows_by_key = {row.checksum: row for row in rows}
        rows_by_key[corrupt_key].minhash = b"not-a-packed-fingerprint"
        stale_obj = code_create_minhash(rows_by_key[stale_key].code, ngram_size=3, num_perm=64)
        rows_by_key[stale_key].minhash = minhash_pack(stale_obj)
        session.add(rows_by_key[corrupt_key])
        session.add(rows_by_key[stale_key])
        session.commit()
        vanished = "0" * 64
        assert vanished not in candidates
        ordered = [*candidates[:4], vanished, *candidates[4:]]
        dropped = {corrupt_key, stale_key, vanished}
        expected_keys = [key for key in ordered if key not in dropped]
        expected_by_key = {}
        # Reuse the rows already fetched (with the two drop blobs
        # written onto them) instead of a second full-table select.
        for row in rows:
            if row.checksum in dropped:
                continue
            expected_by_key[row.checksum] = minhash_jaccard(query_packed, row.minhash)
        expected = [expected_by_key[key] for key in expected_keys]
        assert len(expected) == len(codes) - 2, "drop fixture shrank the wrong rows"
        if not any(0.0 < value < 1.0 for value in expected):
            raise _SkipCaseErrorError("no interior expected lane")
        assert 1.0 in expected, "exact-text lane missing; check would be vacuous"
        if len({expected_by_key[key] for key in expected_keys}) < 5:
            raise _SkipCaseErrorError("expected lanes collapsed below 5 distinct counts")
        # ``expected`` is loop-invariant: pack its bits once, not per chunk size.
        expected_bits = _float_bits(expected)
        original: int = _core_module._FIND_CANDIDATE_CHUNK  # pylint: disable=protected-access
        try:
            for chunk_size in (1, 5, original):
                _core_module._FIND_CANDIDATE_CHUNK = chunk_size  # pylint: disable=protected-access
                keys, jaccards = _find_candidate_jaccards(session, ordered, query_packed, 128)
                assert keys == expected_keys, (
                    f"chunk_size={chunk_size}: normalized keys dropped/duplicated/"
                    f"reordered or leaked a corrupt/stale/vanished candidate "
                    f"({len(keys)} kept, {len(expected_keys)} expected)"
                )
                assert _float_bits(jaccards) == expected_bits, (
                    f"chunk_size={chunk_size}: normalized jaccard lanes diverged "
                    f"from scalar bits: {jaccards} vs {expected}"
                )
        finally:
            _core_module._FIND_CANDIDATE_CHUNK = original  # pylint: disable=protected-access


def _check_raw_find(codes: list[str]) -> None:
    """Assert raw-token find lanes are chunk-exact vs scalar bits.

    Every surviving candidate must be scored exactly once, in
    candidate order, at chunk sizes 1, 3 (short final batch) and the
    default; each surviving Jaccard must equal scalar
    ``minhash_jaccard`` over the raw-token fingerprint, compared as
    raw float64 bits.  A vanished checksum (no row: deleted between
    the index query and the code fetch) inserted inside the chunked
    range must drop out at every chunk size, exactly as the
    normalized twin drops it -- a raw lane that scored a spare lane
    against the wrong row, or kept the vanished key with a shifted
    Jaccard, fails the key and bit compares.  A threshold above
    every score must keep none, pinning the ``jaccard >= threshold``
    cut on the raw path.
    """
    # Hold ``_CASE_LOCK`` for the whole check: ``_reset_engine`` empties
    # the shared engine and the chunk-global swap below is process-wide,
    # so two concurrent checks would delete each other's rows and score
    # at each other's chunk size (a spurious lane mismatch).
    with _CASE_LOCK:
        _check_raw_find_locked(codes)


def _check_raw_find_locked(codes: list[str]) -> None:
    """Body of ``_check_raw_find``; caller holds ``_CASE_LOCK``."""
    query = codes[-1]
    engine = _reset_engine()
    with Session(engine) as session:
        prepared = []
        for index, code in enumerate(codes):
            item = snippet_prepare(f"raw_{index}", code, 3, 128)
            assert item is not None
            prepared.append(item)
        snippet_add_batch(session, prepared)
        session.commit()
        # One row fetch serves both lanes: candidate order comes from
        # the rows themselves, so the checksum-only select plus a
        # second full-row select fold into a single query.
        rows = list(session.exec(select(Snippet)).all())
        candidates = [row.checksum for row in rows]
        assert len(candidates) == len(codes), "fixture rows missing; check would be vacuous"
        expected_by_checksum = {}
        query_packed = minhash_pack(code_create_minhash(query, False, ngram_size=3, num_perm=128))
        for row in rows:
            stored = minhash_pack(code_create_minhash(row.code, False, ngram_size=3, num_perm=128))
            expected_by_checksum[row.checksum] = minhash_jaccard(query_packed, stored)
        expected = [expected_by_checksum[key] for key in candidates]
        if not any(0.0 < value < 1.0 for value in expected):
            raise _SkipCaseErrorError("no interior expected lane")
        assert 1.0 in expected, "exact-text lane missing; raw parity would be vacuous"
        # Seed a vanished checksum inside the chunked range (position
        # 4, as on the normalized twin): with no row behind it the raw
        # path must drop it, leaving every other lane aligned.  At
        # chunk size 3 it lands in the second chunk, so a boundary
        # leak into that chunk's lanes is caught at every size.
        vanished = "0" * 64
        assert vanished not in candidates
        ordered = [*candidates[:4], vanished, *candidates[4:]]
        # ``expected`` is loop-invariant: pack its bits once, not per chunk size.
        expected_bits = _float_bits(expected)
        original: int = _core_module._FIND_RAW_CANDIDATE_CHUNK  # pylint: disable=protected-access
        try:
            for chunk_size in (1, 3, original):
                # pylint: disable-next=protected-access
                _core_module._FIND_RAW_CANDIDATE_CHUNK = chunk_size
                keys, jaccards = _find_candidate_raw_jaccards(session, ordered, query, 0.0, 3, 128)
                assert keys == candidates, (
                    f"chunk_size={chunk_size}: raw keys dropped/duplicated/reordered "
                    f"or leaked the vanished candidate "
                    f"({len(keys)} of {len(candidates)} kept)"
                )
                assert (
                    _float_bits(jaccards) == expected_bits
                ), f"chunk_size={chunk_size}: raw jaccard lanes diverged from scalar bits"
            _core_module._FIND_RAW_CANDIDATE_CHUNK = 3  # pylint: disable=protected-access
            keys, jaccards = _find_candidate_raw_jaccards(session, ordered, query, 1.0, 3, 128)
            assert _float_bits(jaccards) == _float_bits(
                [1.0]
            ), "threshold=1.0 must keep exactly the exact-text lane"
            assert len(keys) == 1 and expected_by_checksum[keys[0]] == 1.0
        finally:
            _core_module._FIND_RAW_CANDIDATE_CHUNK = original  # pylint: disable=protected-access


def _check_candidate_scorable_counts() -> None:
    """Assert the scorable-lane filter refuses unusable counts, keeps genuine.

    ``_find_candidate_jaccards`` scores only blobs
    :func:`_candidate_blobs_scorable` keeps: its fast header path
    decides most candidates by one length plus header compare, the
    slow path keeps the per-blob ``minhash_ensure_packed`` verdict.
    Outside the accepted count range (0, 1, above 4096) every
    candidate is stale/corrupt and must drop, and a non-integer
    count (bool, float, str, None) must drop every candidate the
    same way instead of leaking a bare ``TypeError`` /
    ``AttributeError`` from ``8 + 4 * count`` or
    ``count.to_bytes`` into the chunk loop -- a find that raised
    there would crash the whole query on one rotten config value,
    while a filter that kept everything would feed stale-width
    blobs to the batch lanes, which then reshape-fail or score a
    lane against the wrong row.  The shipped selftest pins this
    contract from a wheel; no fuzzer reached it before, so a corpus
    that never drew an unusable count passed with the filter's
    refusal lanes unexamined.  A genuine int at the query width and
    a numpy integer naming the same width still keep their one lane
    exactly, beside a stale-width blob, a wrong-header blob at the
    right length, a ``None`` blob and a missing key.
    """
    import numpy as np

    def _packed(lanes: list[int]) -> bytes:
        """Return a packed ``RMLH`` blob carrying *lanes*."""
        return b"RMLH" + struct.pack(">I", len(lanes)) + struct.pack(f">{len(lanes)}I", *lanes)

    genuine = _packed(list(range(128)))
    stale = _packed([7] * 64)
    bad_header = genuine[:4] + struct.pack(">I", 9999) + genuine[8:]
    # A sub-header stub and a legacy (non-packed) pickle-shaped blob:
    # both take the slow path, whose verdict the fast path must match.
    stub = b"RML"
    legacy = b"\x80\x04\x95\x03\x00\x00\x00\x00\x00\x00\x00."
    blobs: dict[str, bytes | None] = {
        "g": genuine,
        "s": stale,
        "b": bad_header,
        "stub": stub,
        "legacy": legacy,
        "m": None,
    }
    # Interleave drops before the genuine lane so a filter that
    # stopped at the first refusal (or kept a prefix) fails the
    # exact kept list, not just the count.
    keys = ["s", "b", "m", "missing", "stub", "legacy", "g"]
    kept, kept_keys = _candidate_blobs_scorable(keys, blobs, 128)
    assert kept_keys == ["g"] and kept == [
        genuine
    ], f"genuine lane beside refusals must stay exact; got keys={kept_keys!r}"
    assert _candidate_blobs_scorable(keys, blobs, np.int64(128)) == (
        [genuine],
        ["g"],
    ), "numpy integer width must name the same genuine lane"
    assert _candidate_blobs_scorable(keys, blobs, np.uint32(128)) == (
        [genuine],
        ["g"],
    ), "numpy unsigned width must name the same genuine lane"
    # Boundary widths beside the genuine lane: a blob at width 2
    # (the packed floor) scores only against a width-2 query, and
    # one at 4096 (the cap) only against a width-4096 query.
    floor = _packed([1, 2])
    cap = _packed([3] * 4096)
    edge_blobs: dict[str, bytes | None] = {"floor": floor, "cap": cap, "g": genuine}
    assert _candidate_blobs_scorable(["floor", "g"], edge_blobs, 2) == (
        [floor],
        ["floor"],
    ), "floor-width lane must score against a floor-width query only"
    assert _candidate_blobs_scorable(["cap", "g"], edge_blobs, 4096) == (
        [cap],
        ["cap"],
    ), "cap-width lane must score against a cap-width query only"
    for unusable in (0, 1, 4097, -1, True, False, 128.0, 2.5, "128", None):
        assert _candidate_blobs_scorable(keys, blobs, unusable) == (
            [],
            [],
        ), f"unusable count {unusable!r} must drop every candidate, not raise or keep"
    for unusable in (np.int64(0), np.int64(4097), np.float64(128.0)):
        assert _candidate_blobs_scorable(keys, blobs, unusable) == (
            [],
            [],
        ), f"numpy unusable count {unusable!r} must drop every candidate"


class _InlineCountingExecutor(concurrent.futures.ProcessPoolExecutor):
    """Pool stand-in: runs submits inline; records each batch once."""

    # pylint: disable=arguments-differ,super-init-not-called,unused-argument
    def __init__(self, *args: object, **kwargs: object) -> None:
        self.submitted: list[object] = []

    def submit(self, fn, *args, **kwargs):
        self.submitted.append(args[0] if args else None)
        fut: concurrent.futures.Future = concurrent.futures.Future()
        try:
            fut.set_result(fn(*args, **kwargs))
        except BaseException as exc:  # pylint: disable=broad-exception-caught
            fut.set_exception(exc)
        return fut

    def shutdown(self, wait: bool = True, **kwargs: object) -> None:
        return None

    # pylint: enable=arguments-differ,super-init-not-called,unused-argument


class _FailFirstResultExecutor(_InlineCountingExecutor):
    """Counting executor whose first ``result()`` raises, mid-run.

    Submits run inline exactly like :class:`_InlineCountingExecutor`,
    but the first future's ``result()`` raises ``RuntimeError``
    instead of answering, so a pooled reindex fails after its first
    submission -- the sequential redo must still heal every noise
    row and report the full count.
    """

    def submit(self, fn, *args, **kwargs):
        fut = super().submit(fn, *args, **kwargs)
        if len(self.submitted) == 1:

            class _FailingFuture(concurrent.futures.Future):
                """Future whose ``result()`` raises the planted pool failure."""

                def result(self, timeout=None):  # type: ignore[override]
                    raise RuntimeError("planted pool failure")

            fut = _FailingFuture()
        return fut


def _check_banded_reindex(codes: list[str], batch_size: int, jobs: int) -> None:
    """Run the ``_check_banded_reindex`` check under ``_CASE_LOCK``.

    The check resets and rewrites the one shared engine (and any
    process-wide patch it installs), so concurrent callers would
    interleave row writes and read each other's fixture state.
    Delegates to ``_check_banded_reindex_locked``; ``_CASE_LOCK`` is reentrant, so
    the control path's existing hold composes.
    """
    with _CASE_LOCK:
        _check_banded_reindex_locked(codes, batch_size, jobs)


def _check_banded_reindex_locked(codes: list[str], batch_size: int, jobs: int) -> None:
    """Assert banded reindex equals one-thread bytes, every job once.

    Pre-fills destinations with noise over odd shapes, then
    reindexes with ``jobs>1`` through the counting inline executor
    (each submitted batch runs ``_reindex_prepare`` on the submitting
    thread, so batches are recorded in submission order).  Every
    batch of ``ceil(rows / batch_size)`` must be submitted exactly
    once, in keyset row order, and every stored blob must equal the
    sequential recomputation byte-for-byte: an unwritten row keeps
    its noise, a band starting one row late writes the wrong
    fingerprint, a dropped short tail stays noise, and a silent
    sequential fallback submits nothing and fails the count.
    """
    assert len(set(codes)) == len(codes), "distinctness: codes collapsed; check vacuous"
    engine = _reset_engine()
    with Session(engine) as session:
        noise = b"noise-not-a-fingerprint"
        expected: dict[str, bytes] = {}
        for index, code in enumerate(codes):
            item = snippet_prepare(f"band_{index}", code, 3)
            assert item is not None
            checksum, name, stored_code, _mh = item
            # ``_mh`` is the fingerprint ``code_create_minhash(code)``
            # would answer (same lex, same default parameters): reuse
            # it instead of re-lexing every code for the expected map.
            expected[checksum] = _mh
            session.add(
                Snippet(
                    checksum=checksum,
                    names=json.dumps([name]),
                    code=stored_code,
                    minhash=noise,
                    tags="[]",
                    collection=None,
                )
            )
        session.commit()
        ordered_rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
        seq_codes = [row.code for row in ordered_rows]
        seq_blobs = _reindex_prepare((seq_codes, 3, 128))
        assert seq_blobs == [
            expected[row.checksum] for row in ordered_rows
        ], "sequential worker already diverges; banded check would be vacuous"
        counting = _InlineCountingExecutor()
        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, _c=counting, **k: _c,
        ):
            result = db_reindex(session, batch_size=batch_size, jobs=jobs)
        assert result.get("error") is None, f"banded reindex failed: {result}"
        assert result["num_reindexed"] == len(
            codes
        ), f"rows={len(codes)}: every row must be reindexed exactly once"
        expected_batches = -(-len(codes) // batch_size)
        assert len(counting.submitted) == expected_batches, (
            f"rows={len(codes)} batch_size={batch_size} jobs={jobs}: "
            f"{len(counting.submitted)} batches submitted, {expected_batches} "
            "expected (silent fallback or dropped/duplicated job)"
        )
        submitted_codes: list[str] = []
        for job in counting.submitted:
            assert isinstance(job, tuple) and len(job) == 3, f"malformed job: {job!r}"
            job_codes = job[0]
            assert isinstance(job_codes, list)
            submitted_codes.extend(job_codes)
        assert (
            submitted_codes == seq_codes
        ), f"rows={len(codes)}: banded jobs not in row order or not every row once"
        session.expire_all()
        stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        assert stored == expected, (
            f"rows={len(codes)} batch_size={batch_size} jobs={jobs}: "
            "banded bytes differ from sequential (noise left = unwritten row)"
        )
        assert noise not in stored.values(), "noise survived: a row was never written"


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
    """Pool stand-in: work runs lazily, newest pending band first.

    Holds every band pending and runs a band only when its
    ``result()`` is first asked for — later bands first — so its
    completion order is the reverse of submission order within
    each window.  A consumer applying completions instead of the
    submission-order deque writes one band's fingerprint onto
    another band's rows here, while the inline counting executor
    above (completing every band at submit time, in order) cannot
    catch it.
    """

    # pylint: disable=arguments-differ,super-init-not-called,unused-argument
    def __init__(self, *args: object, **kwargs: object) -> None:
        self.requested_workers: object = kwargs.get("max_workers")
        self.pending: list[
            tuple[_ReverseCompletionFuture, Callable[..., object], tuple[object, ...]]
        ] = []
        self.submitted: list[object] = []
        self.finished: list[int] = []

    def submit(
        self, fn: Callable[..., object], *args: object, **kwargs: object
    ) -> _ReverseCompletionFuture:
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
            future.set_result(value)

    def finish_through(self, index: int) -> None:
        """Finish every band up to *index*, newest first (reverse completion)."""
        for entry in range(len(self.pending) - 1, index - 1, -1):
            self.finish_one(entry)

    def shutdown(self, wait: bool = True, **kwargs: object) -> None:
        return None

    # pylint: enable=arguments-differ,super-init-not-called,unused-argument


def _check_banded_reindex_at_cap(codes: list[str]) -> None:
    """Run the ``_check_banded_reindex_at_cap`` check under ``_CASE_LOCK``.

    The check resets and rewrites the one shared engine (and any
    process-wide patch it installs), so concurrent callers would
    interleave row writes and read each other's fixture state.
    Delegates to ``_check_banded_reindex_at_cap_locked``; ``_CASE_LOCK`` is reentrant, so
    the control path's existing hold composes.
    """
    with _CASE_LOCK:
        _check_banded_reindex_at_cap_locked(codes)


def _check_banded_reindex_at_cap_locked(codes: list[str]) -> None:
    """Assert cap-reaching bands apply in submission, not completion, order.

    12 rows at ``batch_size=2, jobs=2`` submit 6 full bands against an
    in-flight cap of ``2 * jobs == 4`` (uniform band sizes, so a
    completion-order misapply cannot trip the strict-zip length
    guard and fall back to sequential with correct bytes), so the in-loop drain branch
    runs (the shorter shapes in :func:`_check_banded_reindex` drain
    only after the submit loop).  The reverse-completion fake pool
    finishes every later band first when a band is asked for, so
    applying completions instead of submission order writes one
    band's fingerprint onto another band's rows while the inline
    counting form above still passes.  Destinations are pre-filled
    with noise, every band must be submitted exactly once in
    keyset row order, and the pool must have been built once at
    ``jobs=2``, so a silent sequential fallback fails instead of
    comparing one-thread code with itself.
    """
    batch_size, jobs = 2, 2
    assert -(-len(codes) // batch_size) >= 2 * jobs, "fixture never reaches the in-flight cap"
    assert len(set(codes)) == len(codes), "distinctness: codes collapsed; check vacuous"
    engine = _reset_engine()
    with Session(engine) as session:
        noise = b"noise-not-a-fingerprint"
        expected: dict[str, bytes] = {}
        for index, code in enumerate(codes):
            item = snippet_prepare(f"cap_{index}", code, 3)
            assert item is not None
            checksum, name, stored_code, _mh = item
            expected[checksum] = _mh
            session.add(
                Snippet(
                    checksum=checksum,
                    names=json.dumps([name]),
                    code=stored_code,
                    minhash=noise,
                    tags="[]",
                    collection=None,
                )
            )
        session.commit()
        assert len(set(expected.values())) == len(
            codes
        ), "distinctness: expected blobs collapsed; byte compare would be vacuous"
        ordered_rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
        seq_codes = [row.code for row in ordered_rows]
        seq_blobs = _reindex_prepare((seq_codes, 3, 128))
        assert seq_blobs == [
            expected[row.checksum] for row in ordered_rows
        ], "sequential worker already diverges; cap check would be vacuous"
        pool = _ReverseCompletionPool(max_workers=jobs)
        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, **k: pool,
        ):
            result = db_reindex(session, batch_size=batch_size, jobs=jobs)
        expected_batches = -(-len(codes) // batch_size)
        assert result.get("error") is None, f"cap-shaped reindex failed: {result}"
        assert len(pool.finished) == expected_batches, (
            f"pool ran only {len(pool.finished)} of {expected_batches} bands; "
            "the sequential fallback would mask a banded fault"
        )
        assert pool.requested_workers == jobs, (
            f"pool built at max_workers={pool.requested_workers!r}, want {jobs}; "
            "the banded shape named here never ran"
        )
        assert result["num_reindexed"] == len(codes), "every row must be reindexed exactly once"
        assert len(pool.submitted) == expected_batches, (
            f"{len(pool.submitted)} batches submitted, {expected_batches} expected "
            "(silent fallback or dropped/duplicated job)"
        )
        submitted_codes: list[str] = []
        for job in pool.submitted:
            assert isinstance(job, tuple) and len(job) == 3, f"malformed job: {job!r}"
            job_codes = job[0]
            assert isinstance(job_codes, list)
            submitted_codes.extend(job_codes)
        assert submitted_codes == seq_codes, "bands not submitted in row order / not every row once"
        assert pool.finished and pool.finished != sorted(pool.finished), (
            "fake pool finished bands in submission order; completion-order "
            "fault would pass undetected"
        )
        assert pool.finished[0] == 2 * jobs - 1, (
            f"first finished band is {pool.finished[0]}, want {2 * jobs - 1}: the "
            "in-loop drain never asked for the oldest band while newer bands "
            "were pending (completion-order apply would pass undetected)"
        )
        session.expire_all()
        stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        assert stored == expected, (
            "banded bytes differ from sequential at the in-flight cap "
            "(completions applied instead of submission order, or noise left)"
        )
        assert noise not in stored.values(), "noise survived: a row was never written"


def _check_pooled_import(codes: list[str], jobs: int) -> None:
    """Run the ``_check_pooled_import`` check under ``_CASE_LOCK``.

    The check resets and rewrites the one shared engine (and any
    process-wide patch it installs), so concurrent callers would
    interleave row writes and read each other's fixture state.
    Delegates to ``_check_pooled_import_locked``; ``_CASE_LOCK`` is reentrant, so
    the control path's existing hold composes.
    """
    with _CASE_LOCK:
        _check_pooled_import_locked(codes, jobs)


def _check_pooled_import_locked(codes: list[str], jobs: int) -> None:
    """Assert pooled import equals sequential import, every job once.

    Drives the real ``import_cmd`` loop (submission, bounded window,
    ready-prefix consumption, flush) at ``jobs`` against the same
    loop at ``jobs=0``.  Workers are replaced by a recording fake
    whose ``wait`` finishes the newest pending future first, so
    completion order is deterministically reverse window order;
    the real ``_import_prepare_file`` worker runs for every
    submission.  Asserts the recording saw every file exactly once
    in submission order (a silent sequential fallback submits
    nothing and fails, so this never compares the sequential code
    with itself), completions really arrived out of order, and
    the stored rows are byte-identical as ``(names, code, minhash)``
    in row order.  The first two codes share one body under two
    names, whose alias merge order is submission-order sensitive:
    a consumer applying results in completion order records the
    names reversed and fails the row compare.  Empty bodies cover
    the ``None`` prepare (reject) lane on both sides.
    """
    import tempfile
    from collections.abc import Collection
    from concurrent.futures import Future
    from contextvars import Context
    from pathlib import Path

    from typer.testing import CliRunner

    from resembl import cli as _cli
    from resembl import database as _database

    class _ReversePool:
        """Recording pool fake; ``wait_latest`` finishes newest first."""

        def __init__(self) -> None:
            self.pending: list[
                tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]]
            ] = []
            self.submitted: list[tuple[str, int, int]] = []

        def __enter__(self):
            """Return the fake for the ``with`` block."""
            return self

        def __exit__(self, *_args: object) -> None:
            """Leave the ``with`` block without suppressing."""
            return

        def submit(
            self, fn: Callable[[tuple[str, int, int]], object], arg: tuple[str, int, int]
        ) -> Future:
            """Record one submission and hold its future pending."""
            future: Future = Future()
            self.pending.append((future, fn, arg))
            self.submitted.append(arg)
            return future

    pools: list[_ReversePool] = []
    finished: list[str] = []

    def _make_pool(*_args: object, **_kwargs: object) -> _ReversePool:
        """Build one recording pool and remember it."""
        pools.append(_ReversePool())
        return pools[-1]

    def _wait_latest(futures: Collection, return_when: str):
        """Run the real worker for the newest pending future first."""
        from concurrent.futures import FIRST_COMPLETED

        assert return_when == FIRST_COMPLETED, "pool wait must yield on first completion"
        assert len(pools) == 1, "import pool not constructed exactly once"
        wanted = set(futures)
        waiting = []
        seen: set = set()
        for entry in reversed(pools[0].pending):
            if entry[0] in wanted and entry[0] not in seen:
                waiting.append(entry)
                seen.add(entry[0])
                if len(waiting) >= len(futures):
                    break
        waiting.reverse()
        future, fn, arg = next(e for e in reversed(waiting) if not e[0].done())
        future.set_result(fn(arg))
        finished.append(os.path.basename(arg[0]))
        done = {e[0] for e in waiting if e[0].done()}
        return done, {e[0] for e in waiting} - done

    def _snapshot(db_path: str) -> list[tuple[tuple[str, ...], str, bytes]]:
        """Return stored ``(names, code, minhash)`` rows in row order."""
        engine = create_engine(f"sqlite:///{db_path}")
        try:
            with Session(engine) as session:
                from sqlalchemy import text as _text
                from sqlalchemy.orm import Session as _OrmSession

                rows = _OrmSession.execute(
                    session,
                    _text("SELECT names, code, minhash FROM snippet ORDER BY rowid"),
                ).all()
        finally:
            engine.dispose()
        return [(tuple(json.loads(r[0])), r[1], bytes(r[2])) for r in rows]

    def _run_import(  # pylint: disable=protected-access
        db_path: str, src: Path, run_jobs: int, *, parallel: bool
    ) -> None:
        """Run one real ``import`` against *db_path* at *run_jobs*."""
        patches = [
            patch.object(_database, "_engine", None),
            patch.object(_cli, "state", _cli.State()),
            patch.object(_cli, "_active_session", None),
        ]
        if parallel:
            patches.extend(
                [
                    patch.object(_cli, "ProcessPoolExecutor", _make_pool),
                    patch.object(_cli, "wait", _wait_latest),
                ]
            )
        for patcher in patches:
            patcher.start()
        try:
            result = Context().run(
                CliRunner().invoke,
                _cli.app,
                ["--format", "json", "import", "--force", "--jobs", str(run_jobs), str(src)],
                env={"DATABASE_URL": f"sqlite:///{db_path}"},
                catch_exceptions=False,
            )
        finally:
            _cli._close_active_session()
            if _database._engine is not None:
                _database._engine.dispose()
            for patcher in reversed(patches):
                patcher.stop()
        assert result.exit_code == 0, f"import jobs={run_jobs} failed: {result.stderr}"

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        src.mkdir()
        # First two files: same body, two names (alias merge on
        # checksum, order = submission order).  Last file empty
        # (rejected prepare).  Every body distinct otherwise.
        bodies = [codes[0], codes[0] + "\n; twin\n"] if codes else []
        bodies += list(codes[1:])
        names = [f"s{i:02d}.asm" for i in range(len(bodies))]
        for name, body in zip(names, bodies, strict=True):
            (src / name).write_text(body, encoding="utf-8")
        (src / "s99.asm").write_text("", encoding="utf-8")
        expected_names = sorted([*names, "s99.asm"])

        seq_db = os.path.join(tmp, "seq.db")
        _run_import(seq_db, src, 0, parallel=False)
        expected = _snapshot(seq_db)

        pools.clear()
        finished.clear()
        par_db = os.path.join(tmp, "par.db")
        _run_import(par_db, src, jobs, parallel=True)
        assert len(pools) == 1, "pooled import constructed no pool (silent fallback?)"
        submitted = [os.path.basename(arg[0]) for arg in pools[0].submitted]
        assert submitted == expected_names, (
            f"jobs={jobs} files={len(bodies) + 1}: pooled submissions "
            f"{submitted} != every file once in order {expected_names}"
        )
        assert len(finished) == len(expected_names), "pooled jobs did not every run once"
        assert finished != sorted(
            finished
        ), "completions arrived in order: out-of-order consumption unexamined"
        assert (
            _snapshot(par_db) == expected
        ), f"jobs={jobs} files={len(bodies) + 1}: pooled rows differ from sequential"


def _check_banded_reindex_pool_failure(codes: list[str]) -> None:
    """Run the ``_check_banded_reindex_pool_failure`` check under ``_CASE_LOCK``.

    The check resets and rewrites the one shared engine (and any
    process-wide patch it installs), so concurrent callers would
    interleave row writes and read each other's fixture state.
    Delegates to ``_check_banded_reindex_pool_failure_locked``; ``_CASE_LOCK`` is reentrant, so
    the control path's existing hold composes.
    """
    with _CASE_LOCK:
        _check_banded_reindex_pool_failure_locked(codes)


def _check_banded_reindex_pool_failure_locked(codes: list[str]) -> None:
    """Assert a mid-run pool failure still heals every row byte-for-byte.

    Drives ``db_reindex`` past its parallel threshold (rows >
    batch_size, jobs=2) through a pool whose first ``result()``
    raises after the first band was submitted.  The fallback must
    roll back, reset, and redo every batch sequentially: the
    result reports every row reindexed, the pool saw at least one
    submission (so the failure really came from the pooled lane,
    not a threshold that never engaged it), and every noise-filled
    destination ends byte-identical to the sequential
    recomputation -- a redo that kept the partial count, skipped
    the rollback, or stopped after the failed band leaves noise (or
    a short count) behind and fails here.
    """
    batch_size, jobs = 2, 2
    assert len(codes) > batch_size, "fixture never crosses the parallel threshold"
    assert len(set(codes)) == len(codes), "distinctness: codes collapsed; check vacuous"
    engine = _reset_engine()
    with Session(engine) as session:
        noise = b"noise-not-a-fingerprint"
        expected: dict[str, bytes] = {}
        for index, code in enumerate(codes):
            item = snippet_prepare(f"poolfail_{index}", code, 3)
            assert item is not None
            checksum, name, stored_code, _mh = item
            expected[checksum] = _mh
            session.add(
                Snippet(
                    checksum=checksum,
                    names=json.dumps([name]),
                    code=stored_code,
                    minhash=noise,
                    tags="[]",
                    collection=None,
                )
            )
        session.commit()
        failing = _FailFirstResultExecutor()
        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, _c=failing, **k: _c,
        ):
            result = db_reindex(session, batch_size=batch_size, jobs=jobs)
        assert failing.submitted, "pool failure never engaged; fallback check would be vacuous"
        assert result.get("error") is None, f"pool-failure reindex failed: {result}"
        assert result["num_reindexed"] == len(
            codes
        ), "sequential redo dropped a row (partial count kept or rollback skipped)"
        session.expire_all()
        stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        assert stored == expected, (
            "pool-failure redo bytes differ from sequential (noise left = "
            "a batch the redo skipped or never rolled back)"
        )
        assert noise not in stored.values(), "noise survived: a row was never rewritten"


def _check_pooled_import_pool_failure(codes: list[str]) -> None:
    """Run the ``_check_pooled_import_pool_failure`` check under ``_CASE_LOCK``.

    The check resets and rewrites the one shared engine (and any
    process-wide patch it installs), so concurrent callers would
    interleave row writes and read each other's fixture state.
    Delegates to ``_check_pooled_import_pool_failure_locked``; ``_CASE_LOCK`` is reentrant, so
    the control path's existing hold composes.
    """
    with _CASE_LOCK:
        _check_pooled_import_pool_failure_locked(codes)


def _check_pooled_import_pool_failure_locked(codes: list[str]) -> None:
    """Assert a pool that cannot start still imports byte-identical rows.

    Drives the real ``import_cmd`` loop at ``jobs=2`` with a pool
    constructor that raises before any submission.  The fallback
    must redo every file sequentially in-process: the failed
    constructor was reached (so the redo really came from the
    pooled lane failing, not a shape that never pooled), the run
    exits 0, and the stored rows are byte-identical as ``(names,
    code, minhash)`` in row order to the one-thread import at
    ``jobs=0`` -- a redo that dropped the pending prepares, kept a
    stale counter, or stopped after the failed construction leaves
    rows missing or reordered and fails here.  The first two codes
    share one body under two names (alias merge order), and an
    empty body covers the ``None`` prepare (reject) lane on both
    sides, as in :func:`_check_pooled_import`.
    """
    import tempfile
    from contextvars import Context
    from pathlib import Path

    from typer.testing import CliRunner

    from resembl import cli as _cli
    from resembl import database as _database

    constructions: list[tuple[object, ...]] = []

    def _broken_pool(*args: object, **kwargs: object) -> object:
        """Record the construction, then fail it like an unspawnable pool."""
        constructions.append((args, kwargs))
        raise RuntimeError("planted pool failure")

    def _snapshot(db_path: str) -> list[tuple[tuple[str, ...], str, bytes]]:
        """Return stored ``(names, code, minhash)`` rows in row order."""
        engine = create_engine(f"sqlite:///{db_path}")
        try:
            with Session(engine) as session:
                from sqlalchemy import text as _text
                from sqlalchemy.orm import Session as _OrmSession

                rows = _OrmSession.execute(
                    session,
                    _text("SELECT names, code, minhash FROM snippet ORDER BY rowid"),
                ).all()
        finally:
            engine.dispose()
        return [(tuple(json.loads(r[0])), r[1], bytes(r[2])) for r in rows]

    def _run_import(  # pylint: disable=protected-access
        db_path: str, src: Path, jobs_arg: int, *, broken: bool
    ) -> None:
        """Run one real ``import`` against *db_path* at *jobs_arg*."""
        patches = [
            patch.object(_database, "_engine", None),
            patch.object(_cli, "state", _cli.State()),
            patch.object(_cli, "_active_session", None),
        ]
        if broken:
            patches.append(patch.object(_cli, "ProcessPoolExecutor", _broken_pool))
        for patcher in patches:
            patcher.start()
        try:
            result = Context().run(
                CliRunner().invoke,
                _cli.app,
                ["--format", "json", "import", "--force", "--jobs", str(jobs_arg), str(src)],
                env={"DATABASE_URL": f"sqlite:///{db_path}"},
                catch_exceptions=False,
            )
        finally:
            _cli._close_active_session()
            if _database._engine is not None:
                _database._engine.dispose()
            for patcher in reversed(patches):
                patcher.stop()
        assert result.exit_code == 0, f"import jobs={jobs_arg} failed: {result.stderr}"

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        src.mkdir()
        bodies = [codes[0], codes[0] + "\n; twin\n"] if codes else []
        bodies += list(codes[1:])
        names = [f"s{i:02d}.asm" for i in range(len(bodies))]
        for name, body in zip(names, bodies, strict=True):
            (src / name).write_text(body, encoding="utf-8")
        (src / "s99.asm").write_text("", encoding="utf-8")

        seq_db = os.path.join(tmp, "seq.db")
        _run_import(seq_db, src, 0, broken=False)
        expected = _snapshot(seq_db)

        constructions.clear()
        par_db = os.path.join(tmp, "par.db")
        _run_import(par_db, src, 2, broken=True)
        assert constructions, "broken pool was never constructed; fallback check would be vacuous"
        assert (
            _snapshot(par_db) == expected
        ), "pool-failure import rows differ from sequential (redo dropped/duplicated a file)"


def _check_pooled_import_midrun_failure(codes: list[str]) -> None:
    """Run the ``_check_pooled_import_midrun_failure`` check under ``_CASE_LOCK``.

    The check rewrites files and databases under a temporary
    directory and installs process-wide pool patches, so concurrent
    callers would interleave submissions and read each other's
    fixture state.  Delegates to
    ``_check_pooled_import_midrun_failure_locked``; ``_CASE_LOCK``
    is reentrant, so the control path's existing hold composes.
    """
    with _CASE_LOCK:
        _check_pooled_import_midrun_failure_locked(codes)


def _check_pooled_import_midrun_failure_locked(codes: list[str]) -> None:
    """Assert a mid-run import pool failure redoes byte-identical rows.

    The constructor-failure lane above never submits a job, so a
    redo that kept the partial reject count, kept the pending
    prepares, or stopped after the failed future passes it.  Drive
    the real ``import_cmd`` at ``jobs=2`` through a recording fake
    pool (real ``_import_prepare_file`` workers, newest-first
    completions like :func:`_check_pooled_import_locked`) whose
    fourth submitted future raises from ``result()``: before it,
    the ready prefix has already consumed the empty leading file
    (one reject) and two prepares.  The fallback must roll back,
    reset the reject counter and pending prepares, and redo every
    file sequentially: every file submitted exactly once in order
    by the first pass (a shape that never pooled fails here), the
    stored rows byte-identical to the one-thread import, and the
    shipped ``num_imported``/``aliased``/``skipped`` counters equal
    to the sequential run's -- a redo that kept the partial count
    reports ``skipped=2``.
    """
    import tempfile
    from collections.abc import Collection
    from concurrent.futures import Future
    from contextvars import Context
    from pathlib import Path

    from typer.testing import CliRunner

    from resembl import cli as _cli
    from resembl import database as _database

    assert len(codes) >= 2, "fixture needs the alias twin pair; check would be vacuous"
    assert len(set(codes)) == len(codes), "distinctness: codes collapsed; check vacuous"

    class _MidRunFailFuture(Future):
        """Future marked done whose ``result()`` raises the planted failure."""

        def result(self, timeout=None):  # type: ignore[override]
            """Raise the planted mid-run pool failure."""
            raise RuntimeError("planted mid-run pool failure")

    class _ReversePool:
        """Recording pool fake; the fourth submission fails mid-run."""

        def __init__(self) -> None:
            self.pending: list[
                tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]]
            ] = []
            self.submitted: list[tuple[str, int, int]] = []

        def __enter__(self):
            """Return the fake for the ``with`` block."""
            return self

        def __exit__(self, *_args: object) -> None:
            """Leave the ``with`` block without suppressing."""
            return

        def submit(
            self, fn: Callable[[tuple[str, int, int]], object], arg: tuple[str, int, int]
        ) -> Future:
            """Record one submission; the fourth future fails on ``result()``."""
            self.submitted.append(arg)
            future: Future = _MidRunFailFuture() if len(self.submitted) == 4 else Future()
            self.pending.append((future, fn, arg))
            return future

    pools: list[_ReversePool] = []
    finished: list[str] = []

    def _make_pool(*_args: object, **_kwargs: object) -> _ReversePool:
        """Build one recording pool and remember it."""
        pools.append(_ReversePool())
        return pools[-1]

    def _wait_latest(futures: Collection, return_when: str):
        """Run the real worker for the newest pending future first."""
        from concurrent.futures import FIRST_COMPLETED

        assert return_when == FIRST_COMPLETED, "pool wait must yield on first completion"
        assert len(pools) == 1, "import pool not constructed exactly once"
        wanted = set(futures)
        waiting = []
        seen: set = set()
        for entry in reversed(pools[0].pending):
            if entry[0] in wanted and entry[0] not in seen:
                waiting.append(entry)
                seen.add(entry[0])
                if len(waiting) >= len(futures):
                    break
        waiting.reverse()
        future, fn, arg = next(e for e in reversed(waiting) if not e[0].done())
        if isinstance(future, _MidRunFailFuture):
            # Mark the planted future done without a value: its
            # ``result()`` raises when the consumer reaches it in
            # submission order, after the ready prefix before it.
            future.set_result(None)
        else:
            future.set_result(fn(arg))
        finished.append(os.path.basename(arg[0]))
        done = {e[0] for e in waiting if e[0].done()}
        return done, {e[0] for e in waiting} - done

    def _snapshot(db_path: str) -> list[tuple[tuple[str, ...], str, bytes]]:
        """Return stored ``(names, code, minhash)`` rows in row order."""
        engine = create_engine(f"sqlite:///{db_path}")
        try:
            with Session(engine) as session:
                from sqlalchemy import text as _text
                from sqlalchemy.orm import Session as _OrmSession

                rows = _OrmSession.execute(
                    session,
                    _text("SELECT names, code, minhash FROM snippet ORDER BY rowid"),
                ).all()
        finally:
            engine.dispose()
        return [(tuple(json.loads(r[0])), r[1], bytes(r[2])) for r in rows]

    def _run_import(  # pylint: disable=protected-access
        db_path: str, src: Path, run_jobs: int, *, parallel: bool
    ) -> dict:
        """Run one real ``import`` against *db_path*; return its JSON payload."""
        patches = [
            patch.object(_database, "_engine", None),
            patch.object(_cli, "state", _cli.State()),
            patch.object(_cli, "_active_session", None),
        ]
        if parallel:
            patches.extend(
                [
                    patch.object(_cli, "ProcessPoolExecutor", _make_pool),
                    patch.object(_cli, "wait", _wait_latest),
                ]
            )
        for patcher in patches:
            patcher.start()
        try:
            result = Context().run(
                CliRunner().invoke,
                _cli.app,
                ["--format", "json", "import", "--force", "--jobs", str(run_jobs), str(src)],
                env={"DATABASE_URL": f"sqlite:///{db_path}"},
                catch_exceptions=False,
            )
        finally:
            _cli._close_active_session()
            if _database._engine is not None:
                _database._engine.dispose()
            for patcher in reversed(patches):
                patcher.stop()
        assert result.exit_code == 0, f"import jobs={run_jobs} failed: {result.stderr}"
        return json.loads(result.stdout)

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        src.mkdir()
        # The empty file sorts first, so its reject is consumed
        # before the planted failure; the first two bodies share
        # one checksum (alias merge), as in the pooled lane above.
        (src / "a00.asm").write_text("", encoding="utf-8")
        bodies = [codes[0], codes[0] + "\n; twin\n", *codes[1:]]
        names = [f"s{i:02d}.asm" for i in range(len(bodies))]
        for name, body in zip(names, bodies, strict=True):
            (src / name).write_text(body, encoding="utf-8")
        expected_names = ["a00.asm", *names]

        seq_db = os.path.join(tmp, "seq.db")
        seq_payload = _run_import(seq_db, src, 0, parallel=False)
        expected = _snapshot(seq_db)
        assert seq_payload["num_imported"] == len(codes), "sequential import dropped a row"
        # Within one flush the twin names merge into the new row
        # (``aliased`` counts only merges against pre-existing rows),
        # so pin the merge in the snapshot itself.
        twin_names = [row_names for row_names, _code, _mh in expected if len(row_names) == 2]
        assert twin_names == [("s00", "s01")], "alias twin did not merge in order; check vacuous"
        assert seq_payload["skipped"] == 1, "empty file was not the one reject"

        pools.clear()
        finished.clear()
        par_db = os.path.join(tmp, "par.db")
        redo_payload = _run_import(par_db, src, 2, parallel=True)
        assert len(pools) == 1, "pooled import constructed no pool (silent fallback?)"
        submitted = [os.path.basename(arg[0]) for arg in pools[0].submitted]
        assert submitted == expected_names, (
            f"midrun-failure submissions {submitted} != every file once in "
            f"order {expected_names} (pool never engaged, or a job was "
            "dropped/duplicated before the failure)"
        )
        assert finished != sorted(
            finished
        ), "completions arrived in order: failure after ready-prefix consumption unexamined"
        assert (
            redo_payload["num_imported"] == seq_payload["num_imported"]
            and redo_payload["aliased"] == seq_payload["aliased"]
            and redo_payload["skipped"] == seq_payload["skipped"]
        ), (
            f"mid-run redo counters differ from sequential: {redo_payload!r} "
            f"vs {seq_payload!r} (partial reject/prepare state kept)"
        )
        assert _snapshot(par_db) == expected, (
            "mid-run pool-failure rows differ from sequential "
            "(redo dropped/duplicated a file or kept partial prepares)"
        )


def _check_reindex_threshold_boundary() -> None:
    """Run the ``_check_reindex_threshold_boundary`` check under ``_CASE_LOCK``.

    The check resets and rewrites the one shared engine (and any
    process-wide patch it installs), so concurrent callers would
    interleave row writes and read each other's fixture state.
    Delegates to ``_check_reindex_threshold_boundary_locked``; ``_CASE_LOCK`` is reentrant, so
    the control path's existing hold composes.
    """
    with _CASE_LOCK:
        _check_reindex_threshold_boundary_locked()


def _check_reindex_threshold_boundary_locked() -> None:
    """Assert rows == batch_size never engages the pool, rows heal anyway.

    ``db_reindex`` parallelises only when ``rows > batch_size``; the
    banded shapes above all sit past that threshold, so a flipped
    ``>=`` would engage the pool on a single batch and pass every
    byte compare.  At the boundary the counting executor must see
    zero submissions while every noise-filled destination is still
    healed byte-for-byte by the sequential path.
    """
    codes = _distinct_codes(5)
    engine = _reset_engine()
    with Session(engine) as session:
        noise = b"noise-not-a-fingerprint"
        expected: dict[str, bytes] = {}
        for index, code in enumerate(codes):
            item = snippet_prepare(f"thresh_{index}", code, 3)
            assert item is not None
            checksum, name, stored_code, _mh = item
            session.add(
                Snippet(
                    checksum=checksum,
                    names=json.dumps([name]),
                    code=stored_code,
                    minhash=noise,
                    tags="[]",
                    collection=None,
                )
            )
            # ``_mh`` is ``minhash_pack(code_create_minhash(code))``:
            # reuse the prepare fingerprint instead of re-lexing.
            expected[checksum] = _mh
        session.commit()
        counting = _InlineCountingExecutor()
        with patch(
            "concurrent.futures.ProcessPoolExecutor",
            lambda *a, _c=counting, **k: _c,
        ):
            result = db_reindex(session, batch_size=5, jobs=2)
        assert (
            not counting.submitted
        ), "rows == batch_size engaged the pool; entry threshold flipped to >="
        assert result["num_reindexed"] == len(codes), "boundary reindex dropped a row"
        session.expire_all()
        stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        assert stored == expected, "boundary sequential reindex left noise behind"


def _check_banded_reindex_past_commit_interval() -> None:
    """Run the ``_check_banded_reindex_past_commit_interval`` check under ``_CASE_LOCK``.

    The check resets and rewrites the one shared engine (and any
    process-wide patch it installs), so concurrent callers would
    interleave row writes and read each other's fixture state.
    Delegates to ``_check_banded_reindex_past_commit_interval_locked``;
    ``_CASE_LOCK`` is reentrant, so the control path's existing hold composes.
    """
    with _CASE_LOCK:
        _check_banded_reindex_past_commit_interval_locked()


def _check_banded_reindex_past_commit_interval_locked() -> None:
    """Assert banded reindex past the periodic commit keeps every batch.

    On SQLite ``_db_reindex`` commits every 10 applied batches so the
    WAL stays bounded, while the parallel path holds up to
    ``2 * jobs`` batches in flight.  Every shorter banded shape here
    finishes under one final commit, so a commit that detaches or
    drops the queued in-flight batches — the failure the inline
    ``session.expunge`` (not ``expunge_all``) exists to prevent —
    would pass them all and lose fingerprints only on a long
    reindex.  21 rows at ``batch_size=1, jobs=2`` span 21 batches:
    the periodic commit fires twice mid-flight, the in-loop cap
    drain runs throughout, and every stored blob must still equal
    the sequential recomputation byte-for-byte over noise-filled
    destinations, with every batch submitted exactly once in row
    order through the counting executor (a silent fallback fails).
    """
    codes = _distinct_codes(21)
    batch_size, jobs = 1, 2
    assert len(codes) > 10, "fixture never trips the periodic commit"
    assert -(-len(codes) // batch_size) >= 2 * jobs, "fixture never reaches the in-flight cap"
    engine = _reset_engine()
    with Session(engine) as session:
        noise = b"noise-not-a-fingerprint"
        expected: dict[str, bytes] = {}
        for index, code in enumerate(codes):
            item = snippet_prepare(f"commit_{index}", code, 3)
            assert item is not None
            checksum, name, stored_code, _mh = item
            expected[checksum] = _mh
            session.add(
                Snippet(
                    checksum=checksum,
                    names=json.dumps([name]),
                    code=stored_code,
                    minhash=noise,
                    tags="[]",
                    collection=None,
                )
            )
        session.commit()
        ordered_rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
        seq_codes = [row.code for row in ordered_rows]
        seq_blobs = _reindex_prepare((seq_codes, 3, 128))
        assert seq_blobs == [
            expected[row.checksum] for row in ordered_rows
        ], "sequential worker already diverges; commit-interval check would be vacuous"
        counting = _InlineCountingExecutor()
        commits = 0
        real_commit = session.commit

        def _counting_commit() -> None:
            """Count periodic-reindex commits, then run the real one.

            Only the call site inside ``apply_batch`` (the periodic
            commit) counts: setup, index-clear and stamp commits in
            the same run would otherwise satisfy the assert below
            with the interval silenced.
            """
            nonlocal commits
            caller = sys._getframe(1)  # pylint: disable=protected-access
            if caller.f_code.co_name == "apply_batch":
                commits += 1
            real_commit()

        # Record commits from the reindex window only (zero the
        # counter after the setup commit above): byte equality alone
        # would also pass with the interval silenced (one final
        # commit writes the same bytes).
        commits = 0
        session.commit = _counting_commit  # type: ignore[method-assign]
        try:
            with patch(
                "concurrent.futures.ProcessPoolExecutor",
                lambda *a, _c=counting, **k: _c,
            ):
                result = db_reindex(session, batch_size=batch_size, jobs=jobs)
        finally:
            session.commit = real_commit  # type: ignore[method-assign]
        assert result.get("error") is None, f"commit-interval reindex failed: {result}"
        # 21 batches at interval 10: periodic commits at batch 10
        # and 20, both mid-flight with batches still queued.
        assert commits == 2, (
            f"periodic commit fired {commits} times, want 2 (batches 10 and 20); "
            "the interval never tripped mid-flight, so in-flight survival is unproved"
        )
        assert result["num_reindexed"] == len(
            codes
        ), "every row must be reindexed exactly once past the periodic commit"
        expected_batches = -(-len(codes) // batch_size)
        assert len(counting.submitted) == expected_batches, (
            f"{len(counting.submitted)} batches submitted, {expected_batches} expected "
            "(silent fallback or dropped/duplicated job past the commit)"
        )
        submitted_codes: list[str] = []
        for job in counting.submitted:
            assert isinstance(job, tuple) and len(job) == 3, f"malformed job: {job!r}"
            job_codes = job[0]
            assert isinstance(job_codes, list)
            submitted_codes.extend(job_codes)
        assert submitted_codes == seq_codes, "banded jobs not in row order past the commit"
        session.expire_all()
        stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        assert stored == expected, (
            "banded bytes differ from sequential past the periodic commit "
            "(noise left = unwritten row; in-flight batch detached/dropped)"
        )
        assert noise not in stored.values(), "noise survived past the periodic commit"


def _check_banded_reindex_nondefault_params() -> None:
    """Assert banded reindex forwards non-default params to every band.

    Every other banded shape here runs the shipped defaults
    (``ngram_size=3, num_perm=128``): a pooled submit that dropped
    the caller's ``ngram_size``/``num_perm`` (or hardened the job
    tuple to the defaults) would still land the default-width bytes
    those shapes expect, while a configured ``db_reindex`` wrote
    wrong-width fingerprints onto every row.  Drive ``jobs=2`` at
    ``ngram_size=5, num_perm=97`` over noise-filled destinations:
    every submitted job tuple must carry ``(codes, 5, 97)``, every
    batch must run exactly once in keyset order, and stored blobs
    must equal the sequential recomputation at those params
    byte-for-byte (a defaults-hardened band writes a 128-wide blob
    and fails the byte compare; a dropped band leaves noise).
    """
    codes = _distinct_codes(7)
    ngram_size, num_perm, batch_size, jobs = 5, 97, 3, 2
    assert len(codes) > batch_size, "fixture never crosses the parallel threshold"
    assert len(set(codes)) == len(codes), "distinctness: codes collapsed; check vacuous"
    with _CASE_LOCK:
        engine = _reset_engine()
        with Session(engine) as session:
            noise = b"noise-not-a-fingerprint"
            expected: dict[str, bytes] = {}
            for index, code in enumerate(codes):
                item = snippet_prepare(f"nondefault_{index}", code, ngram_size, num_perm)
                assert item is not None
                checksum, name, stored_code, fingerprint = item
                expected[checksum] = fingerprint
                session.add(
                    Snippet(
                        checksum=checksum,
                        names=json.dumps([name]),
                        code=stored_code,
                        minhash=noise,
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            assert len(set(expected.values())) == len(
                codes
            ), "expected blobs collapsed; byte compare would be vacuous"
            # Non-default width is load-bearing: a default-width band
            # blob is a different length, so the byte compare can see it.
            assert all(
                len(blob) == 8 + 4 * num_perm for blob in expected.values()
            ), "expected blobs are not at the non-default width; check would be vacuous"
            ordered_rows = list(session.exec(select(Snippet).order_by(Snippet.checksum)).all())
            seq_codes = [row.code for row in ordered_rows]
            seq_blobs = _reindex_prepare((seq_codes, ngram_size, num_perm))
            assert seq_blobs == [
                expected[row.checksum] for row in ordered_rows
            ], "sequential worker already diverges; non-default check would be vacuous"
            counting = _InlineCountingExecutor()
            with patch(
                "concurrent.futures.ProcessPoolExecutor",
                lambda *a, _c=counting, **k: _c,
            ):
                result = db_reindex(
                    session,
                    ngram_size=ngram_size,
                    batch_size=batch_size,
                    jobs=jobs,
                    num_perm=num_perm,
                )
            assert result.get("error") is None, f"non-default banded reindex failed: {result}"
            assert result["num_reindexed"] == len(
                codes
            ), "every row must be reindexed exactly once at non-default params"
            expected_batches = -(-len(codes) // batch_size)
            assert len(counting.submitted) == expected_batches, (
                f"{len(counting.submitted)} batches submitted, {expected_batches} "
                "expected (silent fallback or dropped/duplicated job)"
            )
            submitted_codes: list[str] = []
            for job in counting.submitted:
                assert isinstance(job, tuple) and len(job) == 3, f"malformed job: {job!r}"
                assert job[1:] == (ngram_size, num_perm), (
                    f"banded job dropped non-default params: {job[1:]!r} "
                    f"!= {(ngram_size, num_perm)!r}"
                )
                job_codes = job[0]
                assert isinstance(job_codes, list)
                submitted_codes.extend(job_codes)
            assert submitted_codes == seq_codes, "banded jobs not in row order / not every row once"
            session.expire_all()
            stored = dict(session.exec(select(Snippet.checksum, Snippet.minhash)).all())
            assert stored == expected, (
                "banded bytes differ from sequential at non-default params "
                "(noise left = unwritten row; wrong width = params not forwarded)"
            )
            assert noise not in stored.values(), "noise survived: a row was never written"


#: Pid of the process that has proved the fixed controls (a forked
#: child has a new pid and re-proves them).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()

#: Serializes one case's chunk-global swaps and ``ProcessPoolExecutor``
#: patch: both are process-wide, so concurrent cases would restore a
#: chunk size another case set (scoring at the wrong chunk and
#: misattributing the failure) and displace each other's counting
#: executor.  An ``RLock`` because ``_check_controls`` calls the same
#: helpers while holding ``_CONTROL_LOCK``.
_CASE_LOCK = threading.RLock()


#: Replace _CONTROL_LOCK, _CASE_LOCK with fresh lock(s) in a forked child.
#:
#: libFuzzer's ``-fork`` pool forks after import, possibly
#: while a thread holds one of these locks (a control, case,
#: engine, or file check in flight): the child keeps only the
#: calling thread, so a lock inherited in the held state can
#: never be released and every later acquire in the child
#: deadlocks.  Fresh locks lose nothing -- the pid checks
#: remain the sole re-prove/re-mint triggers in the child.
def _reset_locks_after_fork() -> None:
    """Replace the harness locks with fresh ones after fork."""
    global _CONTROL_LOCK, _CASE_LOCK  # pylint: disable=global-statement
    _CONTROL_LOCK = threading.Lock()
    _CASE_LOCK = threading.RLock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)


def _check_controls() -> None:
    """Assert the fixed find/banded shapes hold, every run.

    Fixed distinct codes at the shipped shapes (23 rows with drops
    inside the chunked range; 11 rows at batch 5 / jobs 2 and 3 rows
    at batch 2 / jobs 8, fewer rows than bands; pooled imports at
    23 files / jobs 4, 19 files / jobs 2 -- a 16-slot window with a
    4-file short final tail -- and 3 files / jobs 8, fewer files
    than bands): a fuzzed corpus that never draws a scorable shape
    must not pass with the lanes or the bands unexamined.
    """
    # The fixed controls cannot change between inputs: prove them once
    # per process (a forked child has a new pid and re-proves them),
    # not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK, _CASE_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        _check_candidate_scorable_counts()
        _check_normalized_find(_distinct_codes(23))
        _check_raw_find(
            [f"MOV EAX, {i}\nMOV EBX, 2\nADD EAX, EBX\nRET" for i in range(22)]
            + ["MOV EAX, 999\nMOV EBX, 2\nADD EAX, EBX\nRET"]
        )
        _check_banded_reindex(_distinct_codes(11), batch_size=5, jobs=2)
        _check_banded_reindex(_distinct_codes(3), batch_size=2, jobs=8)
        _check_banded_reindex_at_cap(_distinct_codes(12))
        _check_banded_reindex_past_commit_interval()
        _check_banded_reindex_nondefault_params()
        _check_reindex_threshold_boundary()
        _check_banded_reindex_pool_failure(_distinct_codes(7))
        _check_pooled_import_pool_failure(_distinct_codes(7))
        _check_pooled_import_midrun_failure(_distinct_codes(7))
        _check_pooled_import(_distinct_codes(23), jobs=4)
        _check_pooled_import(_distinct_codes(19), jobs=2)
        _check_pooled_import(_distinct_codes(3), jobs=8)
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    """The entry point for the fuzzer."""
    _check_controls()
    with _CASE_LOCK:
        _test_one_input_locked(data)


def _test_one_input_locked(data) -> None:
    """Body of ``test_one_input`` under ``_CASE_LOCK``."""
    fdp = atheris.FuzzedDataProvider(data)
    row_count = fdp.ConsumeIntInRange(7, 23)
    codes = _fuzzed_codes(fdp, row_count)
    # Distinctness is built in per row (trailing ``extra_<row>`` line),
    # so the byte compares below cannot pass over collapsed rows.
    # A collapsed-lane fixture skips only this input's find lanes
    # (see ``_SkipCaseError``); the banded/pooled lanes below still run.
    try:
        _check_normalized_find(codes)
    except _SkipCaseErrorError:
        pass
    try:
        _check_raw_find(codes)
    except _SkipCaseErrorError:
        pass
    # Odd shapes over the fuzzed row count: a short final batch and
    # fewer rows than bands, both with noise-filled destinations.
    _check_banded_reindex(codes, batch_size=5, jobs=2)
    if row_count > 2:
        _check_banded_reindex(codes[:3], batch_size=2, jobs=8)
    # Cap shape on the fuzzed codes padded to the 12-row form the
    # fixed control runs: 6 full batches at batch_size 2 against a
    # cap of 4, so the in-loop drain branch runs on every fuzzed input.
    # Distinctness is built in per row (trailing ``extra_<row>``), so
    # padding by index keeps the byte compare non-vacuous.
    cap_codes = [*codes, *(f"extra_cap_{i} eax" for i in range(max(0, 12 - len(codes))))][:12]
    _check_banded_reindex_at_cap(cap_codes)
    _check_banded_reindex_pool_failure(codes)
    _check_pooled_import_pool_failure(codes)
    _check_pooled_import_midrun_failure(codes)
    _check_pooled_import(codes, jobs=2)
    # Short final window: 18 files + the empty reject = 19 jobs over a
    # ``max(jobs * 4, 16)`` = 16-slot window leaves a 3-file tail at
    # ``jobs=2``, so the refill/drain path runs on every fuzzed input,
    # not only in the fixed control.
    if len(codes) >= 18:
        _check_pooled_import(codes[:18], jobs=2)


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
