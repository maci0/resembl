#!/usr/bin/env python3
"""A fuzzer for the code_create_minhash function.

``code_create_minhash`` is the fingerprint entry point, so beyond
crash-freedom each normalization branch must answer a digest of
exactly ``NUM_PERMUTATIONS`` entries (the count every caller sizes
bands from), deterministically, and the default branch must
be ``normalize=True``.  The earlier harness discarded both digests,
passing empty input and a wrong-length fingerprint without a
verdict; the asserts below hold on the documented behavior for
every string, including the empty one (whose fingerprint is the
documented joined-token fallback digest).  Parameter edges live in
``fuzz_minhash_params.py``.

Any exception escaping the construction is a bug the fuzzer can
see: ``ConsumeUnicode`` replaces invalid bytes and never raises,
so the decode happens outside the guarded call below.
"""

import os
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.scoring import NUM_PERMUTATIONS, code_create_minhash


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
    """Assert fixed text fingerprints distinctly per branch, every run.

    Without this control a construction that answered an empty/short
    digest for an ordinary text would pass on inputs that never reach
    the length check, and length alone passes for a construction that
    hashed nothing: the two branches must also disagree on this text.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        normalized = code_create_minhash("mov eax, 1", normalize=True).digest()
        plain = code_create_minhash("mov eax, 1", normalize=False).digest()
        assert len(normalized) == NUM_PERMUTATIONS, "control digest drifted"
        assert (
            len(code_create_minhash("mov eax, 1").digest()) == NUM_PERMUTATIONS
        ), "control digest drifted"
        assert not (normalized == plain).all(), "control branches collapsed to one fingerprint"
        # The default branch is the normalized one.  Asserted here, on
        # text whose branches are known to disagree (just proved
        # above), once per process -- not per input: on most fuzzed
        # text the two branches coincide, so a per-input
        # default-vs-normalized compare rebuilds a third full digest
        # (a second lex of the same string) and still passes vacuously
        # exactly when the default is wrong on that input.
        assert (
            code_create_minhash("mov eax, 1").digest() == normalized
        ).all(), "default branch is not normalize=True"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    string_data = fdp.ConsumeUnicode(min(fdp.remaining_bytes(), 400))
    # Both normalization branches must accept arbitrary input and
    # answer a full-size, deterministic digest.
    normalized = code_create_minhash(string_data, normalize=True).digest()
    plain = code_create_minhash(string_data, normalize=False).digest()
    for digest in (normalized, plain):
        assert (
            len(digest) == NUM_PERMUTATIONS
        ), f"digest length {len(digest)} disagrees with NUM_PERMUTATIONS {NUM_PERMUTATIONS}"
    # The default branch is the normalized one: proved once per
    # process in ``_check_control`` on text whose branches disagree.
    # No per-input default compare here -- it would rebuild a third
    # full digest of the same string every input, and pass vacuously
    # wherever the branches coincide.
    # Determinism on the fuzzed text: a second construction of the
    # same text must fingerprint identically, or a reindex re-keys
    # rows.  Re-derives the same explicit branches (not the
    # default), so it cannot pass on a branch never run.
    assert (
        code_create_minhash(string_data, normalize=True).digest() == normalized
    ).all(), "minhash is not deterministic"
    assert (
        code_create_minhash(string_data, normalize=False).digest() == plain
    ).all(), "minhash is not deterministic"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
