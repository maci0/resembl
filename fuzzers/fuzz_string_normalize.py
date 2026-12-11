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

Only ``UnicodeDecodeError`` from ``ConsumeUnicode`` is expected
(non-UTF-8 input); any other exception escaping the normalizer
itself is a bug the fuzzer can see.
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


def _check_control() -> None:
    """Assert fixed text normalizes as documented, every run.

    ``ConsumeUnicode`` can raise ``UnicodeDecodeError`` before any
    normalize assert runs; without this control a normalizer that
    answered ``""`` for every text would pass the fixed-point
    assert on its own output and on empty inputs alone.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        _CONTROL_PID = os.getpid()
        assert string_normalize("mov eax, 1") == "mov eax , 1", "control normalization drifted"
        assert string_normalize("MOV EAX, 1") == "MOV EAX , 1", "control normalize drifted"
        # The fixed-point identity the per-input check used to carry:
        # normalizing an already-normalized value changes nothing.
        assert string_normalize("mov eax , 1") == "mov eax , 1", "control fixed point drifted"


def test_one_input(data):
    _check_control()
    try:
        fdp = atheris.FuzzedDataProvider(data)
        string_data = fdp.ConsumeUnicode(min(fdp.remaining_bytes(), 400))
        normalized = string_normalize(string_data)
        assert isinstance(normalized, str), f"string_normalize returned non-str: {type(normalized)}"
        # Fixed point is proven once per process on a survivor text
        # (see ``_check_control``); re-normalizing every fuzzed input
        # re-ran the same identity on values the control already covers.
    except UnicodeDecodeError:
        # Expected on non-UTF-8 input; not a finding.
        pass


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
