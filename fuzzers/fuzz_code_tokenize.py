#!/usr/bin/env python3
# pylint: disable=import-error
"""A fuzzer for the code_tokenize function.

``code_tokenize`` is the lexer-facing entry point every fingerprint
and checksum is built on, so its output contract matters beyond
crash-freedom: both normalization branches must answer a list of
string tokens, the normalized branch must be the default, and the
same text must tokenize identically twice (a reindex must never
change a stored fingerprint by re-lexing differently).  The earlier
harness discarded every result, so it passed empty input, a branch
that never ran, and a result of the wrong type without a verdict;
the asserts below close those holes by construction — they hold on
the documented behavior for every string, including token-empty
ones, so no accepted input is skipped.

Only ``UnicodeDecodeError`` from ``ConsumeUnicode`` is expected
(non-UTF-8 input); any other exception escaping the tokenizer
itself is a bug the fuzzer can see.
"""

import os
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.scoring import code_tokenize


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


def _check_control() -> None:
    """Assert fixed text tokenizes as documented, every run.

    ``ConsumeUnicode`` can raise ``UnicodeDecodeError`` before any
    tokenize assert runs; without this control a tokenizer that
    answered ``[]`` for every text would pass on token-empty fuzzed
    text and genuinely empty inputs alone.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        _CONTROL_PID = os.getpid()
        assert code_tokenize("mov eax, 1", normalize=False) == [
            "MOV",
            "EAX",
            "1",
        ], "control plain tokenization drifted"
        assert code_tokenize("mov eax, 1", normalize=True) == [
            "MOV",
            "REG",
            "IMM",
        ], "control normalized tokenization drifted"
        assert code_tokenize("mov eax, 1") == ["MOV", "REG", "IMM"], "control tokenize drifted"


def test_one_input(data):
    _check_control()
    try:
        fdp = atheris.FuzzedDataProvider(data)
        # Bounded: without the cap a large corpus input spends the run
        # tokenizing one huge string instead of covering branches.
        string_data = fdp.ConsumeUnicode(min(fdp.remaining_bytes(), 400))
        normalized = code_tokenize(string_data, normalize=True)
        plain = code_tokenize(string_data, normalize=False)
        # The documented default is the normalized branch.
        assert code_tokenize(string_data) == normalized, "default branch is not normalize=True"
        # Tokenizing the same text twice is a fixed point, so a
        # reindex cannot change a stored fingerprint.
        assert (
            code_tokenize(string_data, normalize=True) == normalized
        ), "tokenize is not deterministic"
        assert code_tokenize(string_data, normalize=False) == plain, "tokenize is not deterministic"
        for tokens in (normalized, plain):
            assert isinstance(tokens, list), f"code_tokenize returned non-list: {type(tokens)}"
            for token in tokens:
                assert isinstance(token, str), f"non-string token: {token!r}"
    except UnicodeDecodeError:
        # Expected on non-UTF-8 input; not a finding.
        pass


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
