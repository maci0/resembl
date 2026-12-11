#!/usr/bin/env python3
"""A fuzzer for the packed MinHash blob readers (the stored-fingerprint format).

Every fingerprint this project persists is a self-describing byte blob
(``RMLH`` magic + big-endian uint32 permutation count + uint32 hash values)
and every read of it goes back through :func:`minhash_num_perm` /
:func:`minhash_unpack`.  The bytes come from places this process does not
control: another database opened by ``merge``, a database file edited on
disk, a fingerprint written by a differently-configured older build.  So the
blob is an untrusted-input parser, and a malformed one that escapes as
``struct.error``, ``IndexError`` or a 4 GB allocation takes down the
caller instead of the row it came from.

The harness asserts the invariants the callers rely on, not just the absence
of a crash:

* the readers reject malformed blobs with ``ValueError`` only (the callers
  catch exactly that and heal the row by recomputing the fingerprint);
* a blob that *is* accepted round-trips byte-for-byte through
  :func:`minhash_pack` — nothing is silently dropped on the way through the
  database;
* the encoded permutation count always equals the digest length, so no
  caller can size a banding structure from one number and fill it from
  another;
* Jaccard stays in [0, 1], is 1.0 for a blob against itself, and is
  symmetric — the vectorized batch path must agree with the scalar one
  position for position, since the two are used interchangeably on the same
  candidate set, including for non-self queries and short final chunks
  (``chunk_size=1``) and raw float64 bits (``-0.0`` lanes included), and
  including the non-packed fallback form (a candidate without ``RMLH``
  magic must refuse with the scalar ``ValueError`` message, never a bare
  NumPy error or a scored lane);
* the same bit agreement at a non-dyadic permutation count (97): at the
  control's 128 perms every ``count / 128`` ratio is exact even in
  float32 (128 is a power of two), so a narrower or reassociated lane
  division passes there while corrupting every odd-width fingerprint a
  configured ``num_perm`` produces — the batch and object-lane checks
  below therefore also run at 97, with non-vacuity (an interior lane
  reached) so the comparison cannot pass over a collapsed candidate set;
* the object lane (``MinHash.jaccard`` over unpacked digests, the
  ``count_nonzero`` path) agrees bit-for-bit with the scalar packed
  path at that width — the two are used interchangeably and only the
  packed forms were compared here before;
* small-domain tied lanes at an odd width (values 0..3, so interior
  match counts are forced, not just the endpoints): uniform random
  lanes almost never tie, so every count is 0 (or the full
  self-match) and a float32/reassociated lane division passes there
  while corrupting tied lanes — the check asserts a float32 form
  differs on this fixture, so the bit compare cannot pass over a
  cheaper lane form;
* the diagnostics pairwise lane (``db_calculate_average_similarity``:
  NumPy equality counts over every pair, one integer total, one final
  division) is exactly the rational mean of the lane matches — the
  documented exact-mean property — including skipping a stale-width
  row instead of comparing across widths.  No fuzzer reached this
  form before; the unit tests cover it, this harness must not pass
  having never run it.  The public lane also covers the sampled
  branch (more rows than ``sample_size``): the sample count is
  asserted, never which rows the seeded draw kept, so no
  reproducibility claim rests on a version-specific permutation;
* the worker-band sizing (``available_cpu_count`` capped by
  ``adaptive_worker_count``) never hands a pinned process more
  bands than the CPUs it may run on and never below one, including
  the indeterminable-count fall-through to the affinity mask.
  ``available_cpu_count`` reads ``os.process_cpu_count`` first, so
  the control patches this module's own ``os`` namespace (the
  global ``os`` the production function resolves), never a copy;
* the batch lane across a chunk boundary into a short final chunk
  (``chunk_size=2`` over five candidates: chunks 2+2+1): a fault
  that scores only the first chunk, or misaligns the lanes after
  the boundary, passes every one-chunk and single-candidate chunk
  shape above while corrupting every candidate past the first
  frame a crowded find scores;
* a malformed lane *past* the first chunk (genuine lanes fill
  chunk 1 at ``chunk_size=2``, each malformed variant -- truncated
  or over-long payload, a header count contradicting the length,
  bad magic at full length, a sub-header stub -- opens chunk 2):
  the scalar ``ValueError`` type and message must match verbatim
  with no scored prefix returned, and the genuine first-chunk
  lanes alone stay bit-exact beside the refusal, and also when a
  malformed lane sits in a later chunk (no scored prefix may ship);
* the pairwise lane with corrupt/stale rows interleaved (checksummed
  last, so drop order is pinned): the mean must be over genuine rows
  only, as raw float64 bits, or a drop-before-join fault that scores
  a corrupt blob's bytes as a lane ships silently.
"""

import os
import struct
import sys
import threading
from unittest import mock

import atheris

with atheris.instrument_imports():
    from resembl import scoring as _scoring_module
    from resembl.scoring import (
        MAX_NUM_PERM,
        MINHASH_MAGIC,
        code_create_minhash,
        minhash_ensure_packed,
        minhash_jaccard,
        minhash_jaccard_batch,
        minhash_num_perm,
        minhash_pack,
        minhash_unpack,
    )

#: A blob with a valid header and a payload, the shape a stored row has.
_CONTROL = minhash_pack(code_create_minhash("mov eax, 1\nret"))

#: Counts worth spending runs on: the bounds of the accepted range, the
#: values that make the length check disagree with the header, and the
#: counts real configurations use.  Drawn from uniformly, a 4-byte count is
#: accepted only in 4094 of 2**32 possibilities, so the accepted path would
#: never be reached.  The oversized count is kept off the payload path
#: (see ``_build_candidate``): materializing its 4 MiB payload per input
#: spent the run on bytes the header check rejects unread.
_INTERESTING_COUNTS = (0, 1, 2, 3, 4, 8, 16, 64, 127, 128, 129, 1024, 4095, 4096, 4097)

#: A count far past ``MAX_NUM_PERM``: only its header is ever built.
_OVERSIZED_COUNT = 1 << 20

#: Permutation count of ``_CONTROL``, read once: ``minhash_num_perm``
#: re-validated the fixed blob's header twice per input.
_CONTROL_NUM_PERM = minhash_num_perm(_CONTROL)

#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()

#: Serializes every process-wide patch in this harness: the
#: ``mock.patch.object`` scalar-fallback guard in ``test_one_input``
#: (the patch swaps a module global every threaded caller resolves
#: through, so two concurrent inputs would each displace the other's
#: counting wrapper and read the other's (or the original's) count as
#: their own) and the ``os.process_cpu_count`` / ``sched_getaffinity``
#: / ``cpu_count`` patches in ``_check_worker_band_sizing`` (they swap
#: attributes on the shared ``os`` module, so two concurrent runs
#: restore out of order and each reads the other's patched chain).
_PATCH_LOCK = threading.Lock()


#: Replace _CONTROL_LOCK, _PATCH_LOCK with fresh lock(s) in a forked child.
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
    global _CONTROL_LOCK, _PATCH_LOCK  # pylint: disable=global-statement
    _CONTROL_LOCK = threading.Lock()
    _PATCH_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)

#: Bytewise ``^ 0xFF`` table: ``bytes.translate`` inverts the payload
#: in C instead of a Python generator over every byte per input.
_INVERT_TABLE = bytes(range(255, -1, -1))

#: ``_CONTROL`` with its last byte flipped, and with every payload byte
#: inverted: fixed candidates, built once instead of per input. The
#: zero-match form keeps the control header verbatim (magic + count),
#: so only the payload is translated.
_CONTROL_FLIPPED_LAST = _CONTROL[:-1] + bytes((_CONTROL[-1] ^ 0xFF,))
_CONTROL_ZEROED = MINHASH_MAGIC + _CONTROL[4:8] + _CONTROL[8:].translate(_INVERT_TABLE)

#: Pre-parsed ``">d"`` packer: ``struct.pack`` re-parses the format
#: string on every call, and the lane checks pack every lane per input.
_DOUBLE_PACK = struct.Struct(">d").pack

#: Pre-parsed 97-lane packer for the odd-width fixtures below: every
#: ``packed`` call re-parsed ``">97I"`` per blob.
_LANES_97_PACK = struct.Struct(">97I").pack

#: Pre-parsed ``">I"`` packer for header counts: ``struct.pack``
#: re-parsed the format on every candidate the harness built, and
#: the header is built per input on the mode-2/3/4 draws.
_COUNT_PACK = struct.Struct(">I").pack

#: Pre-parsed ``">I"`` unpacker for header counts: ``struct.unpack``
#: re-parsed the format on every refusal check this harness ran.
_COUNT_UNPACK = struct.Struct(">I").unpack

#: Fixed 97-lane header (magic + count): the odd-width and tied-lane
#: checks build it per call from a constant width.
_HEADER_97 = MINHASH_MAGIC + _COUNT_PACK(97)

#: Header carrying the impossible count 99: the later-chunk refusal
#: fixture built it per call with ``struct.pack`` re-parsing ``">I"``.
_HEADER_99 = MINHASH_MAGIC + _COUNT_PACK(99)


def _packed(lanes: list[int]) -> bytes:
    """Return a packed blob carrying *lanes*.

    One shared builder for the fixed pairwise/multichunk fixtures:
    each local ``packed`` re-parsed ``">I"`` and ``f">{n}I"`` per blob,
    where the header is the pre-parsed ``_COUNT_PACK`` and the lane
    format is built once per call here rather than at every call
    site.  Bytes are identical: magic + big-endian count + lanes.
    """
    count = len(lanes)
    return MINHASH_MAGIC + _COUNT_PACK(count) + struct.Struct(f">{count}I").pack(*lanes)


def _payload(fdp: atheris.FuzzedDataProvider, length: int) -> bytes:
    """Return *length* fuzzer-chosen hash-value bytes."""
    return fdp.ConsumeBytes(length)


def _build_candidate(fdp: atheris.FuzzedDataProvider) -> bytes:
    """Build a plausible fingerprint blob from *fdp*.

    Random bytes almost never reach the header checks (they fail the magic
    test immediately), so the interesting inputs are a blob built around a
    real header: a count that is out of range, a payload whose length
    contradicts the count, or a well-formed blob carrying junk hash values.
    """
    mode = fdp.ConsumeIntInRange(0, 4)
    if mode == 0:
        # Bounded: a valid blob is at most 8 + 4 * MAX_NUM_PERM bytes,
        # so bytes past that spend the run on a header check alone.
        return fdp.ConsumeBytes(min(fdp.remaining_bytes(), 8 + 4 * MAX_NUM_PERM))
    if mode == 1:
        # No magic: a payload-only blob, which must be refused by header.
        return fdp.ConsumeBytes(min(fdp.remaining_bytes(), 8 + 4 * MAX_NUM_PERM))
    if fdp.ConsumeBool():
        # An oversized count with a short payload: the header is
        # refused before the length is compared, so no matching
        # payload is ever materialized.
        return (
            MINHASH_MAGIC
            + _COUNT_PACK(_OVERSIZED_COUNT)
            + fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 32))
        )
    num_perm = _INTERESTING_COUNTS[fdp.ConsumeIntInRange(0, len(_INTERESTING_COUNTS) - 1)]
    payload = _payload(fdp, 4 * num_perm)
    if mode == 2:
        # Length matches the encoded count: this is an acceptable blob.
        return MINHASH_MAGIC + _COUNT_PACK(num_perm) + payload
    if mode == 3:
        # Length contradicts the encoded count, in both directions.
        # A positive delta must append bytes: slicing past the end
        # would leave a well-formed blob and never build the
        # too-long shape this mode claims to cover.
        delta = fdp.ConsumeIntInRange(-8, 8)
        sized = payload[: max(0, len(payload) + delta)]
        if delta > 0:
            sized += b"\x00" * (len(payload) + delta - len(sized))
        return MINHASH_MAGIC + _COUNT_PACK(num_perm) + sized
    # Valid header, a real blob's hash values, near-miss magic or count.
    # Slice by the payload length the count names, not ``[-4 * n:]``:
    # at n == 0 that is ``[0:]`` — the whole payload under a zero
    # header, the opposite of the empty payload the count describes —
    # and past the payload's end it silently stops growing.  Naming
    # the length keeps every count's shape what its header claims.
    return MINHASH_MAGIC + _COUNT_PACK(num_perm) + _CONTROL[8:][: 4 * num_perm]


def _documented_blob_refusal(candidate: bytes) -> bool:
    """Return whether *candidate* fails the documented header checks.

    ``minhash_num_perm`` refuses exactly: shorter than the 8-byte
    header, missing ``RMLH`` magic, a count outside
    ``2..MAX_NUM_PERM``, or a length that contradicts the count.  A
    refusal outside that set -- or an acceptance inside it -- is a
    production bug: without this check a reader that refused every
    blob would pass every input, because the harness returned on
    ``ValueError`` before any accepted-path assert.
    """
    if len(candidate) < 8 or not candidate.startswith(MINHASH_MAGIC):
        return True
    count = _COUNT_UNPACK(candidate[4:8])[0]
    return not (2 <= count <= MAX_NUM_PERM) or len(candidate) != 8 + 4 * count


def _check_control() -> None:
    """Assert the fixed well-formed blob is accepted, every run.

    Most fuzzed candidates are malformed and take the refusal return
    in ``test_one_input``; without this control a reader that
    refused every blob would pass on those inputs alone.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        num_perm = _CONTROL_NUM_PERM
        assert len(_CONTROL) == 8 + 4 * num_perm, "control blob header disagrees with its length"
        assert (
            minhash_pack(minhash_unpack(_CONTROL)) == _CONTROL
        ), "control blob does not round-trip"
        # Pin each documented header refusal against a fixed shape:
        # ``_documented_blob_refusal`` and ``minhash_num_perm`` share
        # the production guards, so a dropped short/magic/count/
        # length guard moved mirror and reader together on fuzzed
        # candidates while the round-trip above stayed green.
        for refused in (
            b"",
            b"RML",
            b"XXXX" + _CONTROL[4:],
            MINHASH_MAGIC + (1).to_bytes(4, "big") + b"1234",
            MINHASH_MAGIC + (0).to_bytes(4, "big"),
            MINHASH_MAGIC + (2).to_bytes(4, "big") + b"1234567",
            _CONTROL + b"xxxx",
            _CONTROL[:-4],
        ):
            assert _documented_blob_refusal(refused) is True, "control mirror accepts refused blob"
            try:
                minhash_num_perm(refused)
            except ValueError:
                pass
            else:
                raise AssertionError(f"control refused blob accepted: len={len(refused)}")
        _check_odd_width_lanes_fixed()
        _check_tied_lanes_fixed()
        _check_nonpacked_batch_refusal()
        _check_malformed_batch_past_first_chunk()
        _check_pairwise_average()
        _check_pairwise_sampled()
        _check_multichunk_batch()
        _check_worker_band_sizing()
        _check_later_chunk_batch_refusal()
        _check_pairwise_mixed_corrupt_lanes()
        _check_pairwise_majority_tie()
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    """The entry point for the fuzzer."""
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    candidate = _build_candidate(fdp)

    if _documented_blob_refusal(candidate):
        try:
            minhash_num_perm(candidate)
        except ValueError:
            # The odd-width and tied lanes below build their own blobs,
            # so they do not need an accepted candidate either: run them
            # on this draw too, or a mostly-refused corpus (random bytes
            # almost never form a valid header) leaves those lanes to the
            # once-per-process fixed control alone.
            fuzz_lanes = tuple(fdp.ConsumeIntInRange(0, 2**32 - 1) for _ in range(97))
            _check_odd_width_lanes(fuzz_lanes)
            tied_lanes = tuple(fdp.ConsumeIntInRange(0, 3) for _ in range(97))
            _check_tied_lanes(tied_lanes, _tied_candidates(tied_lanes))
            return
        raise AssertionError(f"malformed blob was accepted: {candidate[:16]!r}")
    try:
        num_perm = minhash_num_perm(candidate)
    except ValueError as exc:
        raise AssertionError(
            f"well-formed blob was refused: len={len(candidate)} head={candidate[:8]!r}"
        ) from exc

    # An accepted header must describe the whole blob and a real count.
    assert 2 <= num_perm <= MAX_NUM_PERM, f"accepted implausible count {num_perm}"
    assert len(candidate) == 8 + 4 * num_perm, "accepted a blob whose length contradicts its count"

    # The batch contract covers the empty candidate list and an
    # invalid chunk size; both are checked here so a batch that
    # scored nothing (or accepted a bool chunk size as 1) cannot pass
    # on the non-empty lanes below.  The chunk-size guard runs on
    # every accepted blob, not only control-width ones: gating it on
    # ``num_perm == _CONTROL_NUM_PERM`` left other widths (the shapes
    # odd configurations store) able to accept a bad chunk size
    # without a verdict.
    assert minhash_jaccard_batch(candidate, []) == [], "empty batch did not answer empty"
    for bad_chunk in (True, 0, -1, 1.5):
        try:
            # ty: ignore[invalid-argument-type] - probing the runtime guard
            # The candidate is the query itself: a mismatched-width
            # candidate raises ``ValueError`` for the width, which
            # would mask a batch that accepted the bad chunk size.
            minhash_jaccard_batch(candidate, [candidate], chunk_size=bad_chunk)
        except ValueError:
            pass
        else:
            raise AssertionError(f"batch accepted chunk_size={bad_chunk!r}")
    unpacked = minhash_unpack(candidate)
    assert len(unpacked.digest()) == num_perm, "unpacked digest length disagrees with the header"
    # Persistence round trip: what goes into the database must come back out.
    assert minhash_pack(unpacked) == candidate, "pack(unpack(blob)) changed the blob"
    # The heal path must accept the blob untouched, never repack it.
    assert minhash_ensure_packed(candidate) == candidate, "ensure_packed rewrote a valid blob"

    jaccard_self = minhash_jaccard(candidate, candidate)
    assert jaccard_self == 1.0, f"a blob scored {jaccard_self} against itself"
    # Blobs of different permutation counts are not comparable: that is a
    # ValueError by contract, in both the scalar and the batched path, and
    # the fuzzer must not read a count mismatch as a crash.
    if num_perm != _CONTROL_NUM_PERM:
        for comparison in (
            lambda: minhash_jaccard(candidate, _CONTROL),
            lambda: minhash_jaccard_batch(candidate, [_CONTROL]),
        ):
            try:
                comparison()
            except ValueError:
                pass
            else:
                raise AssertionError("mismatched permutation counts were scored")
        # The odd-width and tied lanes below build their own blobs at
        # width 97, so they do not need a same-width candidate: run them
        # on this draw too, or a corpus that rarely draws the control
        # width leaves those lanes to the once-per-process fixed
        # control alone and the fuzzed draws never reach them.
        fuzz_lanes = tuple(fdp.ConsumeIntInRange(0, 2**32 - 1) for _ in range(97))
        _check_odd_width_lanes(fuzz_lanes)
        tied_lanes = tuple(fdp.ConsumeIntInRange(0, 3) for _ in range(97))
        _check_tied_lanes(tied_lanes, _tied_candidates(tied_lanes))
        return
    forward = minhash_jaccard(candidate, _CONTROL)
    backward = minhash_jaccard(_CONTROL, candidate)
    assert 0.0 <= forward <= 1.0, f"jaccard out of range: {forward}"
    assert forward == backward, f"jaccard is not symmetric: {forward} vs {backward}"
    # The batched path is the scoring hot path and must match the scalar one
    # bit-for-bit.  The self-query above only proves the trivial 1.0 lane;
    # here a non-self query is scored against distinct candidates (the
    # control, the candidate itself, and a byte-flipped copy of the control
    # at the same permutation count), every lane compared as raw float64
    # bytes so a ``-0.0``/``+0.0`` or last-bit regrouping cannot hide behind
    # ``==``.  ``chunk_size=1`` forces a short final batch per candidate, so
    # a reshape that reads past the end or appends spare lanes fails here
    # rather than only in a >50k-candidate run the fuzzer never reaches.
    # A zero-match candidate (every hash value flipped) guarantees a
    # nontrivial lane even when ``candidate`` is the control itself, as
    # the control-payload mode makes it: the three lanes then cover a
    # partial, self and zero match rather than three self-scores. The
    # flipped/zeroed controls are fixed blobs, built once at import.
    candidates = [_CONTROL, candidate, _CONTROL_FLIPPED_LAST, _CONTROL_ZEROED]
    expected = [minhash_jaccard(candidate, c) for c in candidates]
    expected_bits = [_DOUBLE_PACK(value) for value in expected]
    for chunk_size in (1, 50_000):
        batch = minhash_jaccard_batch(candidate, candidates, chunk_size=chunk_size)
        assert len(batch) == len(
            candidates
        ), f"batch length {len(batch)} at chunk_size={chunk_size}"
        assert (
            batch == expected
        ), f"batch jaccard disagrees with the scalar jaccard at chunk_size={chunk_size}"
        assert [
            _DOUBLE_PACK(value) for value in batch
        ] == expected_bits, (
            f"batch jaccard bits disagree with the scalar jaccard at chunk_size={chunk_size}"
        )
    # Guard: the batch form must actually have run the vectorized pass, not
    # silently fallen back to per-blob scalar calls (which would make the
    # comparisons above compare the scalar code with itself).  The fallback
    # triggers only for a non-packed blob, so wrap the scalar entry point
    # and require zero calls for an all-packed batch.  Patch
    # ``resembl.scoring.minhash_jaccard`` -- the module whose globals
    # ``minhash_jaccard_batch`` resolves its fallback through -- not this
    # fuzzer's globals: assigning ``globals()["minhash_jaccard"]`` here
    # never intercepted a scoring-internal call, so the guard passed
    # vacuously even when the batch took the scalar path for every lane.
    with _PATCH_LOCK:
        _check_scalar_fallback(candidate, candidates)
    fuzz_lanes = tuple(fdp.ConsumeIntInRange(0, 2**32 - 1) for _ in range(97))
    _check_odd_width_lanes(fuzz_lanes)
    # Small-domain tied lanes on fuzzed draws: 32-bit fuzz lanes almost
    # never tie, so the interior counts this check needs are built
    # from the fuzzed draws reduced mod 4, not drawn uniform.
    tied_lanes = tuple(fdp.ConsumeIntInRange(0, 3) for _ in range(97))
    _check_tied_lanes(tied_lanes, _tied_candidates(tied_lanes))


def _check_odd_width_lanes_fixed() -> None:
    """Run the odd-width lane check over fixed lanes (the per-process control).

    Fixed lanes keep the check deterministic and guaranteed to run
    once per process: behind only the fuzzed count equalling 128, a
    corpus of draws that never lands on 128 would leave the
    odd-width lanes unexamined in every run.
    """
    lanes = tuple((i * 2654435761 + 97) % (2**32) for i in range(97))
    _check_odd_width_lanes(lanes)


def _check_odd_width_lanes(query_lanes: tuple[int, ...]) -> None:
    """Assert batch and object lanes keep scalar bits at a non-dyadic width.

    The comparisons above run only when the fuzzed count equals the
    control's 128 — a power of two, where every ``count / 128`` ratio
    is exact in float32 as well as float64, so a lane that divided in
    float32 (or reassociated its count) would pass every lane there
    while corrupting odd-width fingerprints.  This check builds its
    own packed blobs at 97 permutations from *query_lanes* (match
    counts fixed by construction, so interior lanes are reached
    whatever the lanes are), then compares every lane of the
    vectorized batch and of ``MinHash.jaccard`` over the unpacked
    objects against scalar ``minhash_jaccard`` as raw float64 bits,
    at a chunk size that leaves a short final batch.
    """
    width = 97
    # Header carries the fixed width; the lane packer is the
    # module-level pre-parsed ``>97I`` (see ``_LANES_97_PACK``) and
    # the header itself is the module-level ``_HEADER_97``.
    header = _HEADER_97

    def packed(lanes: tuple[int, ...]) -> bytes:
        """Return a packed blob carrying *lanes* at the odd width."""
        return header + _LANES_97_PACK(*lanes)

    query = packed(query_lanes)
    # Flipping the low bit always differs (including the 2**32-1 -> 2**32-2
    # case), so each candidate matches in a known number of lanes.
    flipped = tuple(lane ^ 1 for lane in query_lanes)
    candidates = [
        query,  # every lane matches: 1.0
        packed(flipped),  # no lane matches: 0.0 (the signed-zero lane)
        packed((*query_lanes[: width - 1], flipped[-1])),  # all but one: interior
        packed((query_lanes[0], *flipped[1:])),  # exactly one: interior
    ]
    expected = [minhash_jaccard(query, candidate) for candidate in candidates]
    expected_bits = [_DOUBLE_PACK(value) for value in expected]
    assert any(
        0.0 < value < 1.0 for value in expected
    ), "odd-width lanes collapsed to endpoints; bit compare would be vacuous"
    for chunk_size in (3, 50_000):
        batch = minhash_jaccard_batch(query, candidates, chunk_size=chunk_size)
        assert len(batch) == len(candidates), f"odd-width batch length at chunk_size={chunk_size}"
        assert [
            _DOUBLE_PACK(value) for value in batch
        ] == expected_bits, (
            f"odd-width batch lanes disagree with scalar bits at chunk_size={chunk_size}"
        )
    # Object lane: MinHash.jaccard counts equal lanes via count_nonzero
    # and divides in float64; it must land on the same bits.  Unpacking
    # first also pins the unpacked digest lanes to the packed ones.
    query_obj = minhash_unpack(query)
    for candidate, expected_value in zip(candidates, expected, strict=True):
        assert _DOUBLE_PACK(query_obj.jaccard(minhash_unpack(candidate))) == _DOUBLE_PACK(
            expected_value
        ), "object MinHash.jaccard lanes disagree with scalar bits at odd width"


def _check_tied_lanes_fixed() -> None:
    """Run the tied-lane check over fixed small-domain lanes (control).

    Fixed lanes keep the check deterministic and guaranteed to run
    once per process: a fuzzed corpus of 32-bit lanes almost never
    ties, so the tied form alone could pass over endpoints.
    """
    query_lanes = tuple((i * 7 + i // 3) % 4 for i in range(97))
    _check_tied_lanes(query_lanes, _tied_candidates(query_lanes))


def _tied_candidates(query_lanes: tuple[int, ...]) -> list[tuple[int, ...]]:
    """Return small-domain candidates tying the query in known fractions.

    Rotating every lane by a constant ties only at shift 0, so
    interior counts come from lane-wise shifts: half the lanes
    shifted (49 ties), a third shifted, and a rotating shift by
    index, plus the self-match and no-tie endpoints.
    """
    width = len(query_lanes)
    return [
        query_lanes,
        tuple((value + 1) % 4 for value in query_lanes),
        tuple(
            value if index % 2 == 0 else (value + 1) % 4 for index, value in enumerate(query_lanes)
        ),
        tuple(value if index % 3 else (value + 1) % 4 for index, value in enumerate(query_lanes)),
        tuple((value + index) % 4 for index, value in enumerate(query_lanes)),
        tuple((value + index // 2) % 4 for index, value in enumerate(query_lanes)),
        tuple(
            value if index < width // 2 else (value + 2) % 4
            for index, value in enumerate(query_lanes)
        ),
    ]


def _check_tied_lanes(query_lanes: tuple[int, ...], candidates: list[tuple[int, ...]]) -> None:
    """Assert batch lanes keep scalar bits where lanes tie in bulk.

    Oracle is scalar ``minhash_jaccard``, compared lane-by-lane as
    raw float64 bits, never through a reducing checksum.  Non-
    vacuity: interior lanes present, several distinct counts, each
    scalar lane exactly ``count / perm``, and a float32 lane form
    asserted to differ on at least one lane (else the bit compare
    could not catch a cheaper lane form).
    """
    import numpy as np

    width = len(query_lanes)
    # Callers pass 97-wide lanes; the lane packer is the
    # module-level pre-parsed ``>97I`` (see ``_LANES_97_PACK``) and
    # the header itself is the module-level ``_HEADER_97``.
    header = _HEADER_97

    def packed(lanes: tuple[int, ...]) -> bytes:
        """Return a packed blob carrying *lanes* at the odd width."""
        return header + _LANES_97_PACK(*lanes)

    query = packed(query_lanes)
    blobs = [packed(candidate) for candidate in candidates]
    expected = [minhash_jaccard(query, blob) for blob in blobs]
    expected_bits = [_DOUBLE_PACK(value) for value in expected]
    interior = [value for value in expected if 0.0 < value < 1.0]
    assert len(interior) >= 5, f"tied lanes gave few interior counts: {expected}"
    assert len(set(interior)) > 1, f"interior lanes collapsed to one count: {expected}"
    assert (
        0.0 in expected and 1.0 in expected
    ), f"endpoint lanes missing; check would be vacuous: {expected}"
    counts = [
        sum(1 for a, b in zip(query_lanes, candidate, strict=True) if a == b)
        for candidate in candidates
    ]
    for count, value in zip(counts, expected, strict=True):
        # ``count / width`` here is the exact rational rounded once to
        # float64; comparing bits (not ``==``) also pins -0.0 vs 0.0,
        # which ``==`` conflates while their serializations differ.
        assert _DOUBLE_PACK(value) == _DOUBLE_PACK(
            count / width
        ), f"lane {value!r}: scalar reference is not the exact rational count/perm"
    float32_lanes = [float(np.float32(count) / np.float32(width)) for count in counts]
    assert [
        _DOUBLE_PACK(value) for value in float32_lanes
    ] != expected_bits, "float32 lanes already match scalar bits; bit check would be vacuous"
    batch = minhash_jaccard_batch(query, blobs, chunk_size=3)
    assert len(batch) == len(blobs), "tied-lane batch length disagrees"
    assert [
        _DOUBLE_PACK(value) for value in batch
    ] == expected_bits, "batch jaccard lanes diverged from scalar bits (tied/short-final chunk)"


def _check_pairwise_average() -> None:
    """Assert the pairwise diagnostics lane is the exact rational mean.

    ``db_calculate_average_similarity`` counts equal lanes over every
    pair with NumPy, accumulates one Python-int total, and divides
    once — the documented property that the result is the exact
    rational mean on every build, however the lanes are blocked.
    Recompute that mean with :class:`fractions.Fraction` over
    hand-built packed blobs (one stale-width row included: it must be
    skipped, not compared across widths) and compare raw float64
    bits.  A lane form that averaged per-pair floats would drift
    from the rational; this asserts it does not.  Runs from the
    once-per-process control so no fuzzed corpus can pass having
    never reached the form.
    """
    from fractions import Fraction

    from sqlmodel import Session, SQLModel, create_engine

    from resembl.diagnostics import db_calculate_average_similarity
    from resembl.models import Snippet

    packed = _packed

    rows = [
        [1, 2, 3],
        [1, 9, 9],  # one match against each of the identical rows
        [1, 2, 3],
        [7, 7],  # stale width: skipped, never compared
    ]
    kept = [row for row in rows if len(row) == len(rows[0])]
    total = sum(
        sum(1 for a, b in zip(left, right, strict=True) if a == b)
        for i, left in enumerate(kept)
        for right in kept[i + 1 :]
    )
    pairs = len(kept) * (len(kept) - 1) // 2
    expected = float(Fraction(total, len(rows[0]) * pairs))
    assert (
        0.0 < expected < 1.0
    ), "pairwise control collapsed to an endpoint; compare would be vacuous"

    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for index, lanes in enumerate(rows):
            session.add(
                Snippet(checksum=f"pair{index}", names="[]", code="ret", minhash=packed(lanes))
            )
        session.commit()
        got = db_calculate_average_similarity(session, sample_size=1000)
    assert _DOUBLE_PACK(got) == _DOUBLE_PACK(
        expected
    ), f"pairwise average {got!r} is not the exact rational mean {expected!r}"


def _check_pairwise_sampled() -> None:
    """Assert the sampled pairwise lane stays exact at the sample cap.

    ``db_calculate_average_similarity`` samples when rows exceed
    ``sample_size``; the all-rows control above never samples.
    Rows are read back from the database and the returned sample
    count asserted, but which rows the seeded draw kept is not
    pinned (a version-specific permutation) — only that sampling
    engaged (count == sample_size, mean differs from the all-rows
    mean on this fixture) and the value is the exact rational mean
    of *some* ``sample_size``-row subset: recomputed Fraction
    means over every subset must contain the returned bits, so a
    per-pair float lane, a wrong sample count, or a cross-width
    compare fails without pinning the draw.
    """
    import itertools
    import json as _json
    from fractions import Fraction

    from sqlmodel import Session, SQLModel, create_engine

    from resembl.diagnostics import _similarity_estimate
    from resembl.models import Snippet

    packed = _packed

    rows = [
        [0] * 100,
        [1] * 100,
        [0] * 50 + [1] * 50,
        [0] * 25 + [1] * 75,
        [1] * 25 + [0] * 75,
        [2] * 100,
        [0] * 10 + [2] * 90,
        [3] * 100,
        [0] * 33 + [3] * 67,
        [1] * 17 + [2] * 83,
    ]
    sample_size = 6
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for index, lanes in enumerate(rows):
            session.add(
                Snippet(
                    checksum=f"{index:064d}",
                    names=_json.dumps([f"row_{index}"]),
                    code=f"MOV EAX, {index}",
                    minhash=packed(lanes),
                    tags="[]",
                    collection=None,
                )
            )
        session.commit()
        result, sampled = _similarity_estimate(session, sample_size=sample_size)
        all_result, all_sampled = _similarity_estimate(session, sample_size=1000)
    assert sampled == sample_size, f"sampled count {sampled} != cap {sample_size}"
    assert all_sampled == len(rows), "all-rows fixture shrank; sampled compare would be vacuous"
    assert result is not None and all_result is not None
    assert _DOUBLE_PACK(result) != _DOUBLE_PACK(
        all_result
    ), "sampled lane returned the all-rows mean; sampling never engaged"
    perm = len(rows[0])
    # ``pairs`` is fixed for this call: compute it once, not per subset.
    pairs = sample_size * (sample_size - 1) // 2
    subset_means = set()
    for subset in itertools.combinations(rows, sample_size):
        total = sum(
            sum(1 for a, b in zip(left, right, strict=True) if a == b)
            for i, left in enumerate(subset)
            for right in subset[i + 1 :]
        )
        subset_means.add(_DOUBLE_PACK(float(Fraction(total, perm * pairs))))
    assert _DOUBLE_PACK(result) in subset_means, (
        "sampled pairwise mean is not the exact rational mean of any "
        f"{sample_size}-row subset: {result!r}"
    )


def _check_worker_band_sizing() -> None:
    """Assert band sizing respects affinity and never drops below one.

    ``available_cpu_count`` caps every ``ProcessPoolExecutor`` band
    (import, reindex): a pinned process handed more bands than
    cores oversubscribes, and a zero would hand back a broken pool.
    Patch this module's ``os`` — the same module object
    ``resembl.core`` resolves — so the fall-through chain is
    exercised without pinning to the host.  ``adaptive_worker_count``
    is asserted at its thresholds (one worker per ~100 items).
    """
    from unittest.mock import patch as _uc_patch

    from resembl.core import adaptive_worker_count, available_cpu_count

    # ``_PATCH_LOCK`` serializes the ``os`` patches: they swap
    # attributes on the shared ``os`` module every thread resolves
    # through, so concurrent runs would restore out of order and
    # each read the other's patched fall-through chain.
    with _PATCH_LOCK:
        with _uc_patch("os.process_cpu_count", return_value=0, create=True):
            assert available_cpu_count() == 1, "zero process count must floor at one band"
        with (
            _uc_patch("os.process_cpu_count", None, create=True),
            _uc_patch("os.sched_getaffinity", return_value={0, 1, 2}, create=True),
            _uc_patch("os.cpu_count", return_value=64),
        ):
            assert available_cpu_count() == 3, "affinity mask must cap bands below machine width"
        with (
            _uc_patch("os.process_cpu_count", return_value=None, create=True),
            _uc_patch("os.sched_getaffinity", return_value={0, 1, 2, 3}, create=True),
            _uc_patch("os.cpu_count", return_value=64),
        ):
            assert available_cpu_count() == 4, "indeterminable count must fall through to affinity"
        with (
            _uc_patch("os.process_cpu_count", None, create=True),
            _uc_patch("os.sched_getaffinity", side_effect=OSError("no affinity"), create=True),
            _uc_patch("os.cpu_count", return_value=9),
        ):
            assert available_cpu_count() == 9, "failed affinity must fall through to cpu_count"
    assert adaptive_worker_count(10_000, 3) == 3, "band count not capped by available CPUs"
    assert adaptive_worker_count(10_000, 0) == 1, "zero-CPU caller must still get one band"
    assert adaptive_worker_count(0, 8) == 1, "empty job must still get one band"
    assert adaptive_worker_count(99, 8) == 1, "sub-threshold job must stay single-process"
    assert adaptive_worker_count(100, 8) == 2, "threshold crossing must add a band"


def _check_nonpacked_batch_refusal() -> None:
    """Assert the non-packed batch fallback refuses exactly like scalar.

    ``minhash_jaccard_batch`` documents that a query or candidate
    without ``RMLH`` magic falls back to repeated scalar
    ``minhash_jaccard``.  Those blobs are legacy/hostile payloads
    (pickles included) that ``minhash_unpack`` refuses without ever
    deserializing them, so the batch form must surface the scalar
    ``ValueError`` -- same type, same message -- for a non-packed
    candidate alone, mid-chunk beside genuine packed lanes, and for
    a non-packed query, at a chunk size that leaves a short final
    batch.  A batch that scored such a lane, or raised a bare NumPy
    reshape/header error instead, fails here even though every
    all-packed lane above stays bit-exact.  The genuine lane beside
    each refusal stays exact, so the check cannot pass by refusing
    everything.
    """

    def _refusal(run) -> tuple[str, str]:
        """Return the ``(type, message)`` of the ``ValueError`` *run* raises."""
        try:
            run()
        except ValueError as exc:
            return (type(exc).__name__, str(exc))
        raise AssertionError("non-packed blob was scored instead of refused")

    query = _CONTROL
    genuine = _CONTROL_FLIPPED_LAST
    nonpacked = b"not-a-packed-fingerprint"
    assert genuine != query, "genuine lane must differ from the query; refusal check vacuous"
    want = _refusal(lambda: minhash_jaccard(query, nonpacked))
    for label, run in (
        ("candidate alone", lambda: minhash_jaccard_batch(query, [nonpacked])),
        (
            "candidate mid-chunk",
            lambda: minhash_jaccard_batch(query, [genuine, nonpacked, genuine], chunk_size=3),
        ),
        (
            "candidate short-final chunk",
            lambda: minhash_jaccard_batch(query, [genuine, nonpacked], chunk_size=1),
        ),
        ("query", lambda: minhash_jaccard_batch(nonpacked, [genuine])),
    ):
        got = _refusal(run)
        assert got == want, f"non-packed batch refusal ({label}): {got!r} != scalar {want!r}"
    # Query-side fallback: scalar refuses the non-packed query the same way.
    want_query = _refusal(lambda: minhash_jaccard(nonpacked, genuine))
    assert (
        _refusal(lambda: minhash_jaccard_batch(nonpacked, [genuine])) == want_query
    ), "non-packed query batch refusal differs from scalar"
    # The genuine lane beside every refusal stays bit-exact.
    expected_genuine = _DOUBLE_PACK(minhash_jaccard(query, genuine))
    assert (
        _DOUBLE_PACK(minhash_jaccard_batch(query, [genuine], chunk_size=1)[0]) == expected_genuine
    ), "genuine lane beside a non-packed refusal diverged from scalar bits"


def _check_malformed_batch_past_first_chunk() -> None:
    """Assert a malformed lane past chunk 1 refuses like scalar, verbatim.

    ``_check_nonpacked_batch_refusal`` judges refusals inside one
    chunk (alone, mid-chunk at ``chunk_size=3``, short-final at
    ``chunk_size=1``): a fault that scored and kept its first chunk,
    then raised a bare reshape error -- or returned the scored
    prefix -- on a malformed lane in a later chunk would pass
    those shapes while shipping partial scores on every crowded
    find past the first frame.  Genuine lanes fill chunk 1
    (``chunk_size=2``); each malformed variant opens chunk 2.  The
    scalar ``(type, message)`` must match verbatim for every
    variant -- truncated and over-long payloads, a header count
    that contradicts the length, bad magic at full length, a
    sub-header stub -- and the genuine first-chunk lanes alone
    must stay bit-exact beside the refusal, so the check cannot
    pass by refusing everything.
    """

    def _refusal(run) -> tuple[str, str]:
        """Return the ``(type, message)`` of the ``ValueError`` *run* raises."""
        try:
            run()
        except ValueError as exc:
            return (type(exc).__name__, str(exc))
        raise AssertionError("malformed lane in a later chunk was scored instead of refused")

    query = _packed([10, 20, 30, 40])
    genuine = _packed([10, 99, 99, 99])
    assert genuine != query, "genuine lane must differ from the query; refusal check vacuous"
    malformed = {
        "truncated payload": genuine[:-4],
        "over-long payload": genuine + b"XX",
        "header count contradicts length": _HEADER_99 + genuine[8:],
        "bad magic at full length": b"XXXX" + genuine[4:],
        "sub-header stub": genuine[:6],
    }
    expected_genuine_bits = _DOUBLE_PACK(minhash_jaccard(query, genuine))
    assert expected_genuine_bits == _DOUBLE_PACK(
        0.25
    ), "genuine lane is an endpoint; later-chunk refusal check would be vacuous"
    for label, bad in malformed.items():
        # Non-vacuity: the bad lane genuinely differs from a genuine
        # one and sits past the first chunk (index 2 at chunk_size=2).
        assert bad != genuine, f"malformed variant {label!r} equals the genuine lane"
        candidates = [genuine, genuine, bad, genuine]
        assert len(candidates) // 2 == 2, "fixture has no second chunk; check vacuous"
        want = _refusal(lambda bad=bad: minhash_jaccard(query, bad))
        got = _refusal(
            lambda candidates=candidates: minhash_jaccard_batch(query, candidates, chunk_size=2)
        )
        assert got == want, f"malformed later-chunk refusal ({label}): {got!r} != scalar {want!r}"
    # The genuine first-chunk lanes alone stay bit-exact beside the refusal.
    first_chunk = minhash_jaccard_batch(query, [genuine, genuine], chunk_size=2)
    assert [_DOUBLE_PACK(value) for value in first_chunk] == [
        expected_genuine_bits,
        expected_genuine_bits,
    ], "genuine first-chunk lanes beside a later-chunk refusal diverged from scalar bits"


def _check_multichunk_batch() -> None:
    """Assert batch lanes stay bit-exact across a chunk boundary.

    Every other bit compare here runs in a single chunk
    (``chunk_size=1``, a ``chunk_size`` past the candidate count, or
    the default over a handful of candidates): a fault that stops
    after the first ``chunk_size`` lanes, or scores the short final
    chunk against the wrong rows, passes all of them while
    corrupting every candidate a crowded find scores past the
    first frame.  Five candidates at ``chunk_size=2`` (2+2+1) is
    the shortest shape with a boundary and a short final chunk;
    match counts are fixed by construction (one lane flipped per
    step), so every frame carries an interior lane and the compare
    cannot pass over collapsed endpoints.  Compared as raw float64
    bits against scalar ``minhash_jaccard``, never through a
    reducing checksum.
    """

    packed = _packed

    query_lanes = [1, 2, 3, 4]
    # Candidate k matches the query in k lanes, so each chunk frame
    # (lanes 0-1, 2-3, 4 alone) holds a distinct interior/endpoint
    # value and a shift across the boundary moves at least one bit.
    candidates = [
        packed([9, 9, 9, 9]),
        packed([1, 9, 9, 9]),
        packed([1, 2, 9, 9]),
        packed([1, 2, 3, 9]),
        packed([1, 2, 3, 4]),
    ]
    assert len(candidates) == 5, "multichunk fixture must span three frames at chunk_size=2"
    expected = [minhash_jaccard(packed(query_lanes), candidate) for candidate in candidates]
    assert expected == [
        0.0,
        0.25,
        0.5,
        0.75,
        1.0,
    ], f"match-count fixture drifted: {expected!r}; boundary compare would be vacuous"
    expected_bits = [_DOUBLE_PACK(value) for value in expected]
    batch = minhash_jaccard_batch(packed(query_lanes), candidates, chunk_size=2)
    assert len(batch) == len(candidates), (
        f"multichunk batch length {len(batch)} over {len(candidates)} candidates "
        "(lanes past the first chunk dropped or spare lanes appended)"
    )
    assert [_DOUBLE_PACK(value) for value in batch] == expected_bits, (
        f"multichunk batch lanes diverged from scalar bits past the chunk "
        f"boundary: {batch!r} vs {expected!r}"
    )


def _check_later_chunk_batch_refusal() -> None:
    """Assert a malformed lane in chunk 2 refuses verbatim; no prefix ships.

    The non-packed refusal pins above drive each bad blob as the sole
    lane or inside one chunk.  Production chunks at ``chunk_size``
    candidates: a fault that scored and kept the first chunk, then
    returned the scored prefix (or raised a bare NumPy error) on the
    bad lane in the next chunk would pass those pins while shipping
    partial scores.  Genuine lanes fill chunk 1 (``chunk_size=2``),
    the non-packed lane opens chunk 2, and the scalar refusal
    ``(type, message)`` must match verbatim; the genuine lanes alone
    stay bit-exact beside the refusal.
    """

    def _refusal(run) -> tuple[str, str]:
        """Return the ``(type, message)`` of the ``ValueError`` *run* raises."""
        try:
            run()
        except ValueError as exc:
            return (type(exc).__name__, str(exc))
        raise AssertionError("malformed later-chunk lane was scored or returned as a prefix")

    query = _CONTROL
    genuine = _CONTROL_FLIPPED_LAST
    other = _CONTROL_ZEROED
    bad = b"not-a-packed-fingerprint"
    want = _refusal(lambda: minhash_jaccard(query, bad))
    got = _refusal(
        lambda: minhash_jaccard_batch(query, [genuine, other, bad, genuine], chunk_size=2)
    )
    assert got == want, f"later-chunk batch refusal: {got!r} != scalar {want!r}"
    # Prefix-shaped fault guard: the call must raise, never return the
    # two chunk-1 scores (checked above by refusal), and the genuine
    # lanes alone stay exact.
    expected = [_DOUBLE_PACK(minhash_jaccard(query, lane)) for lane in (genuine, other)]
    batch = minhash_jaccard_batch(query, [genuine, other], chunk_size=2)
    assert [
        _DOUBLE_PACK(value) for value in batch
    ] == expected, "genuine chunk-1 lanes diverged beside the later-chunk refusal"


def _check_pairwise_mixed_corrupt_lanes() -> None:
    """Assert the pairwise lane drops corrupt/stale rows before the join.

    The clean and sampled pairwise pins carry no dropped lane: a
    fault in the drop-before-join cut (scoring a corrupt blob's
    bytes, or a stale-width row, as a genuine lane) would move the
    joined mean while those pins still pass.  Genuine rows sit beside
    a corrupt blob and a stale perm-7 row, checksummed last so
    checksum order puts both drops after the genuine rows; the
    reference is the exact rational mean over genuine rows only,
    compared as raw float64 bits, and the sampled count must name
    only those rows.  Non-vacuity: the naive float mean differs in
    the last bit, and scoring the stale row as a genuine lane moves
    the mean, so neither form can pass.
    """
    import json as _json
    import random as _random
    from fractions import Fraction

    from sqlmodel import Session, SQLModel, create_engine

    from resembl.diagnostics import _similarity_estimate
    from resembl.models import Snippet

    packed = _packed

    width = 100
    rng = _random.Random(11)
    rows = [[rng.randrange(4) for _ in range(width)] for _ in range(10)]
    rows.append([(value % 4 + 1) % 4 for value in rows[0]])
    pair_counts = [
        sum(1 for a, b in zip(rows[i], rows[j], strict=True) if a == b)
        for i in range(len(rows))
        for j in range(i + 1, len(rows))
    ]
    assert any(0 < count < width for count in pair_counts), "no interior pair; check vacuous"
    assert any(count == 0 for count in pair_counts), "no zero pair; check vacuous"
    expected = float(Fraction(sum(pair_counts), width * len(pair_counts)))
    naive = sum(count / width for count in pair_counts) / len(pair_counts)
    assert _DOUBLE_PACK(naive) != _DOUBLE_PACK(
        expected
    ), "naive float mean already equals exact mean; bit check vacuous"
    stale_row = [0] * 7
    stale_counts = [
        sum(1 for a, b in zip(row[:7], stale_row, strict=True) if a == b) for row in rows
    ]
    with_stale = float(
        Fraction(sum(pair_counts) + sum(stale_counts), width * (len(pair_counts) + len(rows)))
    )
    assert _DOUBLE_PACK(with_stale) != _DOUBLE_PACK(
        expected
    ), "scoring the stale lane would not move the mean; drop check vacuous"

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for index, lanes in enumerate(rows):
            session.add(
                Snippet(
                    checksum=f"{index:064d}",
                    names=_json.dumps([f"row_{index}"]),
                    code=f"MOV EAX, {index}",
                    minhash=packed(lanes),
                    tags="[]",
                    collection=None,
                )
            )
        session.add(
            Snippet(
                checksum="e" * 64,
                names=_json.dumps(["stale"]),
                code="MOV EAX, 254",
                minhash=packed(stale_row),
                tags="[]",
                collection=None,
            )
        )
        session.add(
            Snippet(
                checksum="f" * 64,
                names=_json.dumps(["corrupt"]),
                code="MOV EAX, 255",
                minhash=b"not-packed",
                tags="[]",
                collection=None,
            )
        )
        session.commit()
        result, sampled = _similarity_estimate(session, sample_size=1000)
    assert sampled == len(rows), (
        f"sampled count {sampled} must name only genuine lanes ({len(rows)}), "
        "not the corrupt/stale drops"
    )
    assert result is not None
    assert _DOUBLE_PACK(result) == _DOUBLE_PACK(
        expected
    ), "mixed-sample similarity lanes diverged from the genuine-only exact rational mean"


def _check_pairwise_majority_tie() -> None:
    """Assert the pairwise majority-width tie keeps the earliest width.

    The mixed-corrupt pin has a clear majority (11 genuine rows
    against one stale row), so a tie-break fault in the
    ``width_counts`` argmax -- last width wins, or widest wins --
    passes it while shipping a different sample (and a different
    exact mean) over a tied corpus.  The documented contract keeps
    the earliest blob's width on a tie (first-lane cut), so two
    perm-100 rows checksummed before two perm-50 rows must score
    over the perm-100 lanes alone.  Non-vacuity: the perm-50 pair's
    mean (1.0) differs from the perm-100 pair's (0.5), so either
    tie-break passes only if it keeps the earliest width.
    """
    import json as _json
    from fractions import Fraction

    from sqlmodel import Session, SQLModel, create_engine

    from resembl.diagnostics import _similarity_estimate
    from resembl.models import Snippet

    packed = _packed

    early = [[0] * 100, [0] * 50 + [1] * 50]
    late = [[0] * 25 + [1] * 25, [0] * 25 + [1] * 25]
    expected = float(Fraction(50, 100))
    wrong_tie = float(Fraction(50, 50))
    assert _DOUBLE_PACK(expected) != _DOUBLE_PACK(
        wrong_tie
    ), "tie fixture means collapse; tie-break check would be vacuous"

    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for index, lanes in enumerate([*early, *late]):
            session.add(
                Snippet(
                    checksum=f"{index:064d}",
                    names=_json.dumps([f"row_{index}"]),
                    code=f"MOV EAX, {index}",
                    minhash=packed(lanes),
                    tags="[]",
                    collection=None,
                )
            )
        session.commit()
        result, sampled = _similarity_estimate(session, sample_size=1000)
    assert sampled == 2, f"tie sample kept {sampled} rows, want the 2 earliest-width rows"
    assert result is not None
    assert _DOUBLE_PACK(result) == _DOUBLE_PACK(
        expected
    ), "majority tie did not keep the earliest width's exact rational mean"


def _check_scalar_fallback(candidate: bytes, candidates: list[bytes]) -> None:
    """Assert the packed batch runs no scalar fallback; caller holds ``_PATCH_LOCK``."""
    scalar_calls = 0
    count_lock = threading.Lock()
    original_scalar = _scoring_module.minhash_jaccard

    # Only this check's own batch calls count: the patch swaps a
    # module global every thread resolves through, so a concurrent
    # thread calling ``minhash_jaccard`` while the patch is installed
    # would inflate the count and fail the zero-call assert below on
    # a batch that never fell back.  The batch fallback runs on this
    # thread (``minhash_jaccard_batch`` is synchronous), so gate the
    # increment on thread identity; ``count_lock`` still guards the
    # shared counter itself.
    owner = threading.get_ident()

    def _counting_scalar(a: bytes, b: bytes) -> float:
        nonlocal scalar_calls
        if threading.get_ident() == owner:
            with count_lock:
                scalar_calls += 1
        return original_scalar(a, b)

    with mock.patch.object(_scoring_module, "minhash_jaccard", _counting_scalar):
        # Non-vacuity control: a non-packed batch must reach the wrapped
        # scalar (the documented fallback), proving the counter fires
        # before the zero-call assert below means anything.  The scalar
        # path then refuses the non-packed blobs, so the call raises.
        # Patch the defining module, not this harness's globals: the
        # batch's fallback calls ``minhash_jaccard`` through
        # ``resembl.scoring``'s globals, so wrapping the name imported
        # here can never observe a fallback and the guard below could
        # not fail.
        try:
            _scoring_module.minhash_jaccard_batch(b"not-packed", [b"also-not-packed"])
        except ValueError:
            pass
        assert scalar_calls == 1, "internal scalar fallback did not reach the counting wrapper"
        # ``count_lock`` covers the reset too: the wrapper increments
        # under it, so an unlocked reset racing a late fallback call
        # would be overwritten by that call's increment and the
        # shipped assert below would read a stale count.
        with count_lock:
            scalar_calls = 0
        minhash_jaccard_batch(candidate, candidates)
    assert scalar_calls == 0, "minhash_jaccard_batch fell back to the scalar path for packed blobs"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
