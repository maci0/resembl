#!/usr/bin/env python3
"""A fuzzer for the LSH fingerprint band-slicing over stored blobs.

The packed fingerprint (``RMLH`` magic + uint32 count + uint32 values) is
the stored form every snippet carries, and :func:`resembl.lsh.band_buckets`
turns it into the bucket hex keys the database index looks up.  Both
halves of that step read blobs this process does not control: a hostile
``merge`` source or a hand-edited database supplies the bytes, while the
callers of :func:`band_buckets` supply ``b``/``r``.  ``banding_params``
never produces a split that overhangs the fingerprint, but ``_band_keys_payload``
exposes ``bands``/``rows`` on ``POST /band-keys`` to any caller, and a
corrupt row must be refused by the documented ``ValueError`` instead of
slicing past the end of the blob and collapsing every over-long band to
the empty key ``""`` — the shape where every snippet in the index would
answer every query.

The harness drives the real entry point with structure-aware inputs and
asserts the invariants the rest of the system relies on, not just the
absence of a crash:

* the only rejection is ``ValueError``; any other exception type
  escaping is a bug the fuzzer can see;
* an accepted answer has exactly ``b`` keys, each a lowercase hex string
  of exactly ``8 * r`` characters — a short or empty key means a slice
  overran the blob, the documented failure this harness exists to see;
* two blobs that differ only in the ignored tail (``b * r < num_perm``)
  yield the same keys, exactly as the packed format documents;
* a well-formed blob at the caller's own ``(threshold, num_perm)``
  banding yields keys a second call reproduces byte-for-byte;
* every accepted key equals an independent scalar slicing of the
  packed lanes (re-packed big-endian per band), so a changed base,
  step or byte order in the band slicer fails even though key shape
  and length still hold — shape checks alone cannot see wrong lanes.

Inputs are generated structure-aware: real packed fingerprints from the
committed tokenizer (so the accepted path is reached), blobs whose
encoded count contradicts their length in both directions, blobs with
a near-miss magic or an implausible count, raw junk bytes, and
``b``/``r`` drawn from the accepted range and from below/above it.
Seeds come from the documented packed shape, not from captured traffic.
"""

import os
import re
import struct
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.lsh import band_buckets, banding_params
    from resembl.scoring import (
        MAX_NUM_PERM,
        MINHASH_MAGIC,
        code_create_minhash,
        minhash_num_perm,
        minhash_pack,
    )

#: A real packed fingerprint, the shape a stored row has.
_CONTROL = minhash_pack(code_create_minhash("mov eax, 1\nret"))

#: Counts worth spending runs on: the range bounds and the real configs.
_INTERESTING_COUNTS = (0, 1, 2, 3, 4, 8, 16, 64, 127, 128, 129, 1024, 4096, 4097)

#: A band key is lowercase hex: one pre-compiled check instead of a
#: per-character Python generator over ``8 * r`` characters per key.
_HEX_KEY_RE = re.compile(r"[0-9a-f]*")

#: Pre-parsed ``">I"`` packer for header counts: ``struct.pack``
#: re-parsed the format on every candidate this harness built.
_COUNT_PACK = struct.Struct(">I").pack

#: Pre-parsed ``">I"`` unpacker for header counts: ``struct.unpack``
#: re-parsed the format on every refusal check this harness ran.
_COUNT_UNPACK = struct.Struct(">I").unpack

#: Pre-parsed 128-lane unpacker for the fixed control blob:
#: ``struct.unpack(">128I", ...)`` re-parsed the format on the
#: once-per-process control check.
_CONTROL_UNPACK = struct.Struct(">128I").unpack

#: Pre-parsed 5-lane packer for the control's ``(4, 5)`` bands:
#: ``struct.Struct(">5I")`` re-parsed on the control check.
_FIVE_PACK = struct.Struct(">5I").pack

#: Permutation count of ``_CONTROL``, read through the production header
#: parser: ``(len - 8) // 4`` would silently truncate a payload whose
#: length is not a multiple of 4, and the ``or 128`` fallback would invent
#: a count for an empty blob, so a header/length disagreement would pass
#: self-consistently instead of failing the control.
_CONTROL_NUM_PERM = minhash_num_perm(_CONTROL)

#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


#: Replace _CONTROL_LOCK with fresh lock(s) in a forked child.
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
    global _CONTROL_LOCK  # pylint: disable=global-statement
    _CONTROL_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)

#: Bytewise ``^ 0xFF`` table: ``bytes.translate`` inverts a tail in C
#: instead of a Python generator over every payload byte per input.
_INVERT_TABLE = bytes(range(255, -1, -1))


def _build_blob(fdp: atheris.FuzzedDataProvider) -> bytes:
    """Return one fingerprint blob (or junk) built from *fdp*."""
    mode = fdp.ConsumeIntInRange(0, 4)
    if mode == 0:
        # A well-formed blob: a real fingerprint, maybe with its tail
        # extended — the tail the banding is documented to ignore.
        mode2 = fdp.ConsumeIntInRange(0, 2)
        if mode2 == 0:
            return _CONTROL
        if mode2 == 1:
            return _CONTROL + fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 32))
        return _CONTROL[:-1] if len(_CONTROL) > 1 else _CONTROL
    if mode == 1:
        # A plausible header whose payload contradicts the count,
        # in both directions.
        num_perm = _INTERESTING_COUNTS[fdp.ConsumeIntInRange(0, len(_INTERESTING_COUNTS) - 1)]
        payload = fdp.ConsumeBytes(4 * num_perm)
        delta = fdp.ConsumeIntInRange(-8, 8)
        # Append on a positive delta: slicing past the end leaves a
        # well-formed blob, so the too-long direction never builds.
        sized = payload[: max(0, len(payload) + delta)]
        if delta > 0:
            sized += b"\x00" * (len(payload) + delta - len(sized))
        return MINHASH_MAGIC + _COUNT_PACK(num_perm) + sized
    if mode == 2:
        # No magic, or a near-miss magic: refused by the header check.
        return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 600))
    if mode == 3:
        # A plausible header and a well-formed payload but an
        # implausible count: refused by the range check.
        num_perm = _INTERESTING_COUNTS[fdp.ConsumeIntInRange(0, len(_INTERESTING_COUNTS) - 1)]
        return MINHASH_MAGIC + _COUNT_PACK(num_perm) + fdp.ConsumeBytes(4 * num_perm)
    # A valid fingerprint whose count was rewritten: the header
    # count disagrees with the number the caller passes below.
    num_perm = _CONTROL_NUM_PERM
    return MINHASH_MAGIC + _COUNT_PACK(num_perm + fdp.ConsumeIntInRange(-4, 4)) + _CONTROL[8:]


def _documented_refusal(blob: bytes, num_perm: int, b_value: int, r_value: int) -> bool:
    """Return whether ``band_buckets`` must refuse this call.

    The production guards refuse exactly: a blob shorter than the
    header or without ``RMLH`` magic, a header count that disagrees
    with *num_perm* (including a header ``minhash_num_perm`` itself
    rejects), and a banding with ``b < 1``/``r < 1`` or
    ``b * r > num_perm``.  Anything else must produce keys; a refusal
    outside this set fails the run instead of being skipped, so a
    ``band_buckets`` that refused everything cannot pass here.
    """
    if len(blob) < 8 or not blob.startswith(MINHASH_MAGIC):
        return True
    header_count = _COUNT_UNPACK(blob[4:8])[0]
    if not (2 <= header_count <= MAX_NUM_PERM) or len(blob) != 8 + 4 * header_count:
        return True
    if header_count != num_perm:
        return True
    return b_value < 1 or r_value < 1 or b_value * r_value > num_perm


def _check_band_buckets(blob: bytes, fdp: atheris.FuzzedDataProvider) -> None:
    """Assert ``band_buckets`` holds its contract for one blob and split."""
    num_perm = fdp.ConsumeIntInRange(0, 260)
    b_value = fdp.ConsumeIntInRange(-2, 260)
    r_value = fdp.ConsumeIntInRange(-2, 260)
    try:
        keys = band_buckets(blob, num_perm, b_value, r_value)
    except ValueError as exc:
        if not _documented_refusal(blob, num_perm, b_value, r_value):
            raise AssertionError(
                f"undocumented refusal: num_perm={num_perm} b={b_value} r={r_value} "
                f"blob[:8]={blob[:8]!r} len={len(blob)}"
            ) from exc
        return
    assert not _documented_refusal(blob, num_perm, b_value, r_value), (
        f"accepted a banding that must be refused: num_perm={num_perm} "
        f"b={b_value} r={r_value} blob[:8]={blob[:8]!r} len={len(blob)}"
    )

    assert isinstance(keys, list), f"band_buckets returned non-list: {keys!r}"
    assert len(keys) == b_value, f"band count {len(keys)} disagrees with b {b_value}"
    for key in keys:
        assert isinstance(key, str), f"non-string key: {key!r}"
        assert _HEX_KEY_RE.fullmatch(key), f"non-hex key: {key!r}"
        assert (
            len(key) == 8 * r_value
        ), f"key length {len(key)} disagrees with r {r_value}: a slice overran the blob"
    # Exact lanes, not just shape: derive every key straight from the
    # stored bytes (one hex pass over the used range, chunked at
    # ``8 * r`` -- hex is per-byte, so this is the stored big-endian
    # run per band).  A slicer with a wrong base or step (or
    # little-endian packing) still returns b lowercase hex keys of
    # length 8*r and still passes the tail and fixed-point checks
    # below, so only this comparison catches it.  The unpack +
    # per-band ``Struct`` re-pack it replaces re-parsed the lane
    # format and re-packed every band per input (``b_value`` up to
    # 260), where this is one C hex pass over ``4 * b * r`` bytes.
    width = 8 * r_value
    encoded = blob[8 : 8 + b_value * width].hex()
    expected_keys = [encoded[i * width : (i + 1) * width] for i in range(b_value)]
    assert (
        keys == expected_keys
    ), f"band keys disagree with scalar lane slicing: {keys!r} vs {expected_keys!r}"
    # Fixed point: the same blob and split yield the same keys.
    assert band_buckets(blob, num_perm, b_value, r_value) == keys, "banding is not a fixed point"


def _check_tail_ignored(fdp: atheris.FuzzedDataProvider) -> None:
    """Assert the tail past ``b * r`` does not change the keys."""
    num_perm = _CONTROL_NUM_PERM
    threshold = fdp.ConsumeIntInRange(0, 100) / 100.0
    b_value, r_value = banding_params(threshold, num_perm)
    if b_value * r_value >= num_perm:
        return  # No ignored tail to compare.
    used = 8 + 4 * b_value * r_value
    extended = _CONTROL[:used] + _CONTROL[used:].translate(_INVERT_TABLE)
    assert band_buckets(_CONTROL, num_perm, b_value, r_value) == band_buckets(
        extended, num_perm, b_value, r_value
    ), "an ignored tail changed the bucket keys"


def _check_control() -> None:
    """Assert the fixed well-formed blob bands, every run.

    Most fuzzed splits are refused before any accepted-path assert
    runs; without this control a ``band_buckets`` that refused every
    valid split would pass on those inputs alone.  ``(4, 5)`` over
    the control blob's 128 permutations is the documented shape.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        keys = band_buckets(_CONTROL, 128, 4, 5)
        assert len(keys) == 4 and all(
            len(key) == 40 for key in keys
        ), f"control banding drifted: {keys!r}"
        # The control must also pin exact lanes: a base/step fault keeps
        # this shape check green on every run, including runs whose
        # fuzzed split is refused before the per-call exact check.
        control_lanes = _CONTROL_UNPACK(_CONTROL[8 : 8 + 4 * 128])
        assert keys == [
            _FIVE_PACK(*control_lanes[i * 5 : (i + 1) * 5]).hex() for i in range(4)
        ], f"control band keys disagree with scalar lane slicing: {keys!r}"
        # Pin each documented refusal and the ignored-tail lane
        # against fixed shapes, not only against
        # ``_documented_refusal``: the mirror and the slicer share
        # the production guards, so a fault that moved both (a
        # dropped size or banding guard, a tail read past ``b*r``)
        # read as agreement on fuzzed draws while these refused.
        for blob, num_perm, b_value, r_value in (
            (_CONTROL, 128, 0, 5),
            (_CONTROL, 128, 4, 0),
            (_CONTROL, 128, 5, 26),
            (_CONTROL, 0, 4, 5),
            (b"", 128, 4, 5),
            (b"XXXX" + _CONTROL[4:], 128, 4, 5),
            (_CONTROL[:-4], 128, 4, 5),
            (_CONTROL, 127, 4, 5),
        ):
            try:
                band_buckets(blob, num_perm, b_value, r_value)
            except ValueError:
                pass
            else:
                raise AssertionError(
                    f"control refused shape accepted: num_perm={num_perm} "
                    f"b={b_value} r={r_value} len={len(blob)}"
                )
        # ``banding_params(0.3, 128)`` is ``(37, 3)``: 111 lanes used,
        # 17 ignored.  Inverting the tail must not move any key.
        tail_b, tail_r = banding_params(0.3, 128)
        assert (tail_b, tail_r) == (37, 3), "control banding params drifted"
        used = 8 + 4 * tail_b * tail_r
        extended = _CONTROL[:used] + _CONTROL[used:].translate(_INVERT_TABLE)
        assert band_buckets(_CONTROL, 128, tail_b, tail_r) == band_buckets(
            extended, 128, tail_b, tail_r
        ), "control ignored tail changed the bucket keys"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    """The entry point for the fuzzer."""
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    blob = _build_blob(fdp)
    _check_band_buckets(blob, fdp)
    _check_tail_ignored(fdp)


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
