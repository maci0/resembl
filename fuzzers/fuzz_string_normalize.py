#!/usr/bin/env python3
"""A fuzzer for the string_normalize function.

``string_normalize`` is the canonical form every checksum is taken
over, so beyond crash-freedom its output must be a string and a
fixed point: normalizing an already-normalized value changes
nothing, or two spellings of the same snippet would store different
checksums depending on which path wrote them.  The earlier harness
discarded the result, passing empty input and a non-string answer
without a verdict; the asserts below hold on the documented
behavior for every string, including the empty one, so no accepted
input is skipped.  Tokenizer disagreement is covered by
``fuzz_code_tokenize.py`` and ``fuzz_minhash_params.py``.

Any exception escaping the normalizer is a bug the fuzzer can
see: ``ConsumeUnicode`` replaces invalid bytes and never raises,
so the decode happens outside the guarded call below.
"""

import os
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.scoring import string_normalize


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


def _check_control() -> None:
    """Assert fixed text normalizes as documented, every run.

    Without this control a normalizer that answered ``""`` for every
    text would pass the fixed-point assert on its own output and on
    empty inputs alone.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        assert string_normalize("mov eax, 1") == "mov eax , 1", "control normalization drifted"
        assert string_normalize("MOV EAX, 1") == "MOV EAX , 1", "control normalize drifted"
        # The fixed-point identity the per-input check used to carry:
        # normalizing an already-normalized value changes nothing.
        assert string_normalize("mov eax , 1") == "mov eax , 1", "control fixed point drifted"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    string_data = fdp.ConsumeUnicode(min(fdp.remaining_bytes(), 400))
    normalized = string_normalize(string_data)
    assert isinstance(normalized, str), f"string_normalize returned non-str: {type(normalized)}"
    # Fixed point on every fuzzed value, not only the control text:
    # a normalizer correct on the control text but not idempotent
    # elsewhere would otherwise pass the whole run.
    assert string_normalize(normalized) == normalized, "normalization is not a fixed point"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
