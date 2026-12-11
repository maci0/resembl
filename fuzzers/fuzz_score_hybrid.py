#!/usr/bin/env python3
"""A fuzzer for the hybrid score combiner.

``score_hybrid`` folds a Jaccard similarity (0-1) and a Levenshtein
ratio (0-100) into the single 0-100 score every ``find`` ranking
and every ``compare`` output is built on.  Its inputs come from
request tunables (``jaccard_weight``) and computed similarities, so
a non-finite or out-of-domain value that slips through turns a
hostile request into a NaN score that poisons every comparison it
takes part in, or into a second exception type the handlers do not
catch.

The harness drives the real entry point with structure-aware
inputs and asserts the invariants the callers rely on, not just the
absence of a crash:

* the only rejection is ``ValueError`` (the documented guard); any
  other exception type escaping is a bug the fuzzer can see;
* an accepted score is finite and in ``[0, 100]`` — the hybrid is
  capped by construction, so an out-of-range or NaN score is a
  logic bug, not a finding;
* the score is the documented weighted sum of its inputs, so a
  mis-wired weight cannot silently re-rank candidates;
* ``jaccard_weight`` 0.0 is pure Levenshtein and 1.0 is pure
  Jaccard — the two documented endpoints of the balance;
* the score is monotone in each input over its domain, so a
  better Jaccard or Levenshtein never lowers a candidate's rank.

Parameter values are drawn from an edge set (domain bounds,
just-outside values, NaN/inf, huge ints) rather than uniformly: a
uniformly drawn float is almost never a valid one, so the accepted
path would never be reached.
"""

import math
import os
import struct
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.scoring import score_hybrid

#: Raw big-endian float64 bits: ``==`` conflates ``-0.0`` with ``0.0``,
#: but the two serialize to different JSON bytes (``-0.0`` vs ``0.0``),
#: so an equality-only oracle cannot see a signed-zero flip.
_DOUBLE_PACK = struct.Struct(">d").pack


def _bits(value: float) -> bytes:
    """Return the big-endian float64 bits of *value*, sign of zero included."""
    return _DOUBLE_PACK(value)


#: Values that are legal floats/ints in Python but hostile to the
#: domain checks, plus the range edges each parameter is checked
#: against.
_EDGE_VALUES: tuple[float, ...] = (
    0.0,
    1.0,
    0.5,
    100.0,
    -0.0,
    1e-300,
    1e300,
    float("inf"),
    float("-inf"),
    float("nan"),
    -1.0,
    2.0,
    0.9999999999999999,
    1.0000000000000002,
    99.99999999999999,
    100.00000000000001,
    float(1 << 62),
)


def _value(fdp: atheris.FuzzedDataProvider) -> float:
    """Return one fuzzer-chosen parameter value from the edge set or raw."""
    if fdp.ConsumeBool():
        return _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    return fdp.ConsumeFloat()


def _documented_refusal(jaccard: float, levenshtein: float, weight: float) -> bool:
    """Return whether ``score_hybrid`` must refuse these inputs.

    The production guard refuses exactly: a bool or non-number, a
    non-finite value (a huge int overflows ``math.isfinite`` and is
    refused), and any input outside its domain (jaccard/weight in
    [0, 1], levenshtein in [0, 100]).  A refusal outside this set
    fails the run instead of being skipped, so a ``score_hybrid``
    that refused everything cannot pass here.
    """
    for value in (jaccard, levenshtein, weight):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return True
        try:
            if not math.isfinite(value):
                return True
        except OverflowError:
            return True
    return not (0.0 <= jaccard <= 1.0 and 0.0 <= levenshtein <= 100.0 and 0.0 <= weight <= 1.0)


#: Pid of the process that has proved the fixed controls (a forked
#: child has a new pid and re-proves them).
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


def _check_controls() -> None:
    """Assert fixed in-domain inputs score as documented, every run.

    The fuzzed draw is usually out of domain, so without a fixed
    control the accepted path (weighted sum, endpoints, clamp) could
    die -- every call refusing -- and no fuzzed input would fail.
    These calls hold on the documented definition for all inputs.
    """
    # The fixed controls cannot change between inputs: prove them once
    # per process (a forked child has a new pid and re-proves them),
    # not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        assert score_hybrid(1.0, 100.0, 0.4) == 100.0
        assert score_hybrid(0.0, 0.0, 0.4) == 0.0
        assert score_hybrid(0.5, 40.0, 0.4) == 44.0
        assert score_hybrid(0.5, 40.0, 0.0) == 40.0
        assert score_hybrid(0.5, 40.0, 1.0) == 50.0
        # Pin the documented corners the weighted-sum asserts cannot
        # reach: the perfect-match snap at weights whose raw sum
        # misses 100 either way, the signed-zero collapse, plain
        # ints, and numpy scalars (accepted) versus a numpy bool
        # (refused).  A dropped snap moved every fuzzed draw's
        # mirror with it while the sum above stayed green.
        assert score_hybrid(1.0, 100.0, 0.0004) == 100.0, "control perfect-match snap drifted"
        assert score_hybrid(1.0, 100.0, 0.00011) == 100.0, "control perfect-match snap drifted"
        assert score_hybrid(1, 100, 1) == 100.0, "control int inputs drifted"
        assert score_hybrid(-0.0, -0.0, 0.4) == 0.0, "control signed-zero snap drifted"
        assert (
            math.copysign(1.0, score_hybrid(-0.0, -0.0, 0.4)) == 1.0
        ), "control signed-zero result is negative"
        assert _documented_refusal(0.5, 40.0, 0.4) is False
        assert _documented_refusal(1.0, 100.0, 1e-07) is False
        for refused in (
            (2.0, 40.0, 0.4),
            (-1.0, 40.0, 0.4),
            (0.5, 101.0, 0.4),
            (0.5, -1.0, 0.4),
            (0.5, 40.0, 1.5),
            (0.5, 40.0, -1.0),
            (float("inf"), 40.0, 0.4),
            (0.5, float("nan"), 0.4),
            (True, 40.0, 0.4),
            (1 << 62, 40.0, 0.4),
        ):
            assert _documented_refusal(*refused) is True, f"mirror accepts refused {refused!r}"
            try:
                score_hybrid(*refused)
            except ValueError:
                pass
            else:
                raise AssertionError(f"control refused shape accepted: {refused!r}")
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    """The entry point for the fuzzer."""
    _check_controls()
    fdp = atheris.FuzzedDataProvider(data)
    jaccard = _value(fdp)
    levenshtein = _value(fdp)
    weight = _value(fdp)

    try:
        score = score_hybrid(jaccard, levenshtein, weight)
    except ValueError as exc:
        if not _documented_refusal(jaccard, levenshtein, weight):
            raise AssertionError(
                f"undocumented refusal: jaccard={jaccard!r} "
                f"levenshtein={levenshtein!r} weight={weight!r}"
            ) from exc
        return
    assert not _documented_refusal(jaccard, levenshtein, weight), (
        f"accepted out-of-domain inputs: jaccard={jaccard!r} "
        f"levenshtein={levenshtein!r} weight={weight!r}"
    )

    assert math.isfinite(score), f"accepted a non-finite score: {score!r}"
    assert 0.0 <= score <= 100.0, f"score out of range: {score!r}"
    # The documented weighted sum, clamped to [0, 100] exactly as
    # ``score_hybrid`` clamps it: the unclamped sum a hair past 100 in
    # binary floating point (jaccard=levenshtein perfect match,
    # weight=1e-07 gives 100.00000000000001) is the corner the clamp
    # exists for, so asserting equality with the raw sum reports the
    # documented clamp as a mis-wired weight.
    expected = min(100.0, max(0.0, (jaccard * 100 * weight) + (levenshtein * (1 - weight))))
    # ``score_hybrid`` also snaps the exact endpoints: a perfect match
    # (both inputs at their maxima) is exactly 100.0 and a zero match
    # exactly 0.0, where the raw clamped sum can land one ulp short
    # (weight 0.00011: 99.99999999999999).  Mirror that snap here, or
    # the documented endpoint reads as a mis-wired weight.
    if jaccard == 1 and levenshtein == 100:
        expected = 100.0
    elif jaccard == 0 and levenshtein == 0:
        expected = 0.0
    # Bit-exact, not ``==``: a signed-zero flip (``-0.0`` accepted where
    # ``0.0`` is documented, or vice-versa) compares equal yet serializes
    # to different JSON bytes downstream.  The edge set draws ``-0.0``
    # for both inputs and the weight, so the sign is reachable.
    assert _bits(score) == _bits(
        expected
    ), f"score {score!r} is not the documented weighted sum ({expected!r})"

    # The documented endpoints: weight 0.0 is pure Levenshtein, 1.0 pure
    # Jaccard.  Compared bit-exact against the same clamped/snap formula
    # at the endpoint weight, never against the raw input: at a signed
    # zero the formula's ``+ 0.0`` term yields ``+0.0`` where the raw
    # ``-0.0`` input would survive an ``==`` compare undetected.
    for endpoint_weight in (0.0, 1.0):
        endpoint_expected = min(
            100.0,
            max(
                0.0,
                (jaccard * 100 * endpoint_weight) + (levenshtein * (1 - endpoint_weight)),
            ),
        )
        if jaccard == 1 and levenshtein == 100:
            endpoint_expected = 100.0
        elif jaccard == 0 and levenshtein == 0:
            endpoint_expected = 0.0
        endpoint_score = score_hybrid(jaccard, levenshtein, endpoint_weight)
        assert _bits(endpoint_score) == _bits(endpoint_expected), (
            f"weight={endpoint_weight}: score {endpoint_score!r} is not the "
            f"documented pure endpoint ({endpoint_expected!r}) for "
            f"jaccard={jaccard!r}, levenshtein={levenshtein!r}"
        )

    # Monotonicity in each input over its domain: a better input never
    # lowers the score, which is what keeps ranking stable.
    lower_jaccard = max(0.0, jaccard - 0.25)
    assert score_hybrid(lower_jaccard, levenshtein, weight) <= score
    lower_levenshtein = max(0.0, levenshtein - 25.0)
    assert score_hybrid(jaccard, lower_levenshtein, weight) <= score


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
