#!/usr/bin/env python3
"""A fuzzer for the string_checksum function.

``string_checksum`` is the identity every stored snippet is keyed
by, so beyond crash-freedom its output must be the documented
64-character lowercase hex SHA-256 of the normalized string, and
the same text must checksum identically twice — or a reindex would
re-key rows, and a query would miss its own snippet.  The earlier
harness discarded the result, passing empty input and a malformed
digest without a verdict; the asserts below are the documented
definition checked against the real entry point (the normalized
form is recomputed through ``string_normalize``, the documented
input), so they hold for every string, including the empty one.

Any exception escaping the checksum is a bug the fuzzer can
see: ``ConsumeUnicode`` replaces invalid bytes and never raises,
so the decode happens outside the guarded call below.
"""

import hashlib
import os
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.scoring import string_checksum, string_normalize

#: Delete-table removing every lowercase hex digit in one C pass.
_HEX_DELETE = str.maketrans("", "", "0123456789abcdef")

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
    """Assert fixed text checksums as documented, every run.

    Without this control a checksum that answered a fixed digest for
    every text would pass on inputs that never reach the definition
    check.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        assert (
            string_checksum("ret")
            == hashlib.sha256(
                string_normalize("ret").encode("utf-8", errors="surrogatepass")
            ).hexdigest()
        ), "control checksum drifted"
        assert (
            string_checksum("") == hashlib.sha256(b"").hexdigest()
        ), "control empty checksum drifted"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    string_data = fdp.ConsumeUnicode(min(fdp.remaining_bytes(), 400))
    digest = string_checksum(string_data)
    assert isinstance(digest, str), f"string_checksum returned non-str: {type(digest)}"
    # One C-level ``translate`` where the Python
    # ``all(c in hexdigits ...)`` loop scanned 64 characters:
    # deleting every lowercase hex digit must leave nothing.
    # ``int(..., 16)`` alone would also accept a sign, whitespace
    # and uppercase, so it cannot carry this verdict by itself.
    assert len(digest) == 64 and not digest.translate(
        _HEX_DELETE
    ), f"checksum is not a lowercase hex digest: {digest!r}"
    # The documented definition, recomputed from the real
    # normalizer: SHA-256 of the normalized string's UTF-8
    # (surrogatepass, so a lone surrogate key survives).
    expected = hashlib.sha256(
        string_normalize(string_data).encode("utf-8", errors="surrogatepass")
    ).hexdigest()
    assert digest == expected, "checksum is not the SHA-256 of the normalized string"
    # Same text twice, on the fuzzed value: a checksum that drifted
    # between calls would re-key a reindexed row even while
    # matching the definition on this call.
    assert string_checksum(string_data) == digest, "checksum is not deterministic"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
