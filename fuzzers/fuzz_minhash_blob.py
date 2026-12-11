#!/usr/bin/env python3
# pylint: disable=import-error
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
  (``chunk_size=1``) and raw float64 bits (``-0.0`` lanes included).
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

#: Serializes the ``mock.patch.object`` scalar-fallback guard in
#: ``test_one_input``: the patch swaps a module global every
#: threaded caller resolves through, so two concurrent inputs
#: would each displace the other's counting wrapper and read the
#: other's (or the original's) count as their own.
_PATCH_LOCK = threading.Lock()

#: Bytewise ``^ 0xFF`` table: ``bytes.translate`` inverts the payload
#: in C instead of a Python generator over every byte per input.
_INVERT_TABLE = bytes(range(255, -1, -1))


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
            + struct.pack(">I", _OVERSIZED_COUNT)
            + fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 32))
        )
    num_perm = _INTERESTING_COUNTS[fdp.ConsumeIntInRange(0, len(_INTERESTING_COUNTS) - 1)]
    payload = _payload(fdp, 4 * num_perm)
    if mode == 2:
        # Length matches the encoded count: this is an acceptable blob.
        return MINHASH_MAGIC + struct.pack(">I", num_perm) + payload
    if mode == 3:
        # Length contradicts the encoded count, in both directions.
        # A positive delta must append bytes: slicing past the end
        # would leave a well-formed blob and never build the
        # too-long shape this mode claims to cover.
        delta = fdp.ConsumeIntInRange(-8, 8)
        sized = payload[: max(0, len(payload) + delta)]
        if delta > 0:
            sized += b"\x00" * (len(payload) + delta - len(sized))
        return MINHASH_MAGIC + struct.pack(">I", num_perm) + sized
    # Valid header, a real blob's hash values, near-miss magic or count.
    # Slice by the payload length the count names, not ``[-4 * n:]``:
    # at n == 0 that is ``[0:]`` — the whole payload under a zero
    # header, the opposite of the empty payload the count describes —
    # and past the payload's end it silently stops growing.  Naming
    # the length keeps every count's shape what its header claims.
    return MINHASH_MAGIC + struct.pack(">I", num_perm) + _CONTROL[8:][: 4 * num_perm]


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
    count = struct.unpack(">I", candidate[4:8])[0]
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
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        _CONTROL_PID = os.getpid()
        num_perm = _CONTROL_NUM_PERM
        assert len(_CONTROL) == 8 + 4 * num_perm, "control blob header disagrees with its length"
        assert (
            minhash_pack(minhash_unpack(_CONTROL)) == _CONTROL
        ), "control blob does not round-trip"


def test_one_input(data):
    """The entry point for the fuzzer."""
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    candidate = _build_candidate(fdp)

    if _documented_blob_refusal(candidate):
        try:
            minhash_num_perm(candidate)
        except ValueError:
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
    # on the non-empty lanes below.
    assert minhash_jaccard_batch(candidate, []) == [], "empty batch did not answer empty"
    if num_perm == _CONTROL_NUM_PERM:
        for bad_chunk in (True, 0, -1, 1.5):
            try:
                # ty: ignore[invalid-argument-type] - probing the runtime guard
                minhash_jaccard_batch(candidate, [_CONTROL], chunk_size=bad_chunk)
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
    flipped = bytearray(_CONTROL)
    flipped[-1] ^= 0xFF
    # A zero-match candidate (every hash value flipped) guarantees a
    # nontrivial lane even when ``candidate`` is the control itself, as
    # the control-payload mode makes it: the three lanes then cover a
    # partial, self and zero match rather than three self-scores.
    zeroed = MINHASH_MAGIC + _CONTROL[4:8] + _CONTROL[8:].translate(_INVERT_TABLE)
    candidates = [_CONTROL, candidate, bytes(flipped), zeroed]
    expected = [minhash_jaccard(candidate, c) for c in candidates]
    expected_bits = [struct.pack(">d", value) for value in expected]
    for chunk_size in (1, 50_000):
        batch = minhash_jaccard_batch(candidate, candidates, chunk_size=chunk_size)
        assert len(batch) == len(
            candidates
        ), f"batch length {len(batch)} at chunk_size={chunk_size}"
        assert (
            batch == expected
        ), f"batch jaccard disagrees with the scalar jaccard at chunk_size={chunk_size}"
        assert [
            struct.pack(">d", value) for value in batch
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


def _check_scalar_fallback(candidate: bytes, candidates: list[bytes]) -> None:
    """Assert the packed batch runs no scalar fallback; caller holds ``_PATCH_LOCK``."""
    scalar_calls = 0
    count_lock = threading.Lock()
    original_scalar = _scoring_module.minhash_jaccard

    def _counting_scalar(a: bytes, b: bytes) -> float:
        nonlocal scalar_calls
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
