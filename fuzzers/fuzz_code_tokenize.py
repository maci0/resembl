#!/usr/bin/env python3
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

Any exception escaping the tokenizer is a bug the fuzzer can
see: ``ConsumeUnicode`` replaces invalid bytes and never raises,
so the decode happens outside the guarded call below.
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
    """Assert fixed text tokenizes as documented, every run.

    Without this control a tokenizer that answered ``[]`` for every
    text would pass on token-empty fuzzed text and genuinely empty
    inputs alone.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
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
        # The default branch is the normalized one: proved here on
        # control text whose branches disagree (just asserted above),
        # not per input -- on fuzzed text where the branches coincide
        # a per-input default compare re-lexes the same string only
        # to pass vacuously exactly when the default is wrong there.
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    # Bounded: without the cap a large corpus input spends the run
    # tokenizing one huge string instead of covering branches.
    string_data = fdp.ConsumeUnicode(min(fdp.remaining_bytes(), 400))
    normalized = code_tokenize(string_data, normalize=True)
    plain = code_tokenize(string_data, normalize=False)
    # The documented default is the normalized branch: proved once
    # per process in ``_check_control`` on text whose branches
    # disagree.  No per-input default lex here -- it would re-run the
    # lexer on the same string every input and pass vacuously
    # wherever the branches coincide.
    # Determinism on the fuzzed text, not only the control: the same
    # text must tokenize identically twice or a reindex changes a
    # stored fingerprint.  This re-derives the same branches (not
    # the default), so it cannot pass on a branch never run.
    assert code_tokenize(string_data, normalize=True) == normalized, "tokenize not deterministic"
    assert code_tokenize(string_data, normalize=False) == plain, "tokenize not deterministic"
    for tokens in (normalized, plain):
        assert isinstance(tokens, list), f"code_tokenize returned non-list: {type(tokens)}"
        for token in tokens:
            assert isinstance(token, str), f"non-string token: {token!r}"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
