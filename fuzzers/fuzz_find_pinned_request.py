#!/usr/bin/env python3
"""A fuzzer for the ``/find-pinned`` request gate and ``/find-batch`` shape.

``POST /find-pinned`` is the one unauthenticated endpoint whose body
mixes identity fields (``artifact_sha256``, ``generation``,
``index_sha256``) with the find tunables, and ``_handle_find_pinned``
decides — before any database work — whether the caller has named a
verified runtime, a well-formed index digest, and a usable query.
``fuzz_pinned_snapshot.py`` covers the digest *computation* and
``fuzz_runtime_manifest.py`` the manifest *reader*; neither drives the
handler's own guards, so a guard that escapes its documented answer
(a 503 for an unverified runtime, a 400 for a malformed digest or
query) turns one crafted body into a 500, a hung writer fence, or a
pinned query answered for an index that was never verified.

The harness calls the real ``_FindHandler._handle_find_pinned`` on a
socketless handler that records its answers.  The configured manifest
path is fuzzer-chosen, and ``verify_runtime``, the first step past the
gates, is replaced by a recorder that stops the request there, so no
database is opened.  It asserts on what the handler answered, not just
the absence of a crash:

* exactly one answer per request;
* ``artifact_sha256`` not a string, ``generation`` not the server's,
  or no manifest configured answers ``503`` ``runtime identity
  unavailable`` and checks no runtime;
* an ``index_sha256`` that is not 64 lowercase hex digits, or a query
  ``_query_field_error`` rejects, answers ``400`` and checks no
  runtime, so a pinned query can never take the writer fence for a
  digest the snapshot could not have produced;
* a body that passes every gate checks the runtime once, against the
  configured manifest and the caller's artifact;
* the same body twice gets the same answer.

Inputs are generated structure-aware: identity fields drawn from
edge scalars, real and near-miss digests (right length but uppercase,
non-hex, or one char short), a matching generation or a near-miss
one, queries that are blank, non-string, or realistic assembly, and
the find tunables from the edge set the ``/find`` harness uses.
Seeds come from the documented pinned-query shape, not from captured
traffic.
"""

import json
import os
import re
import sys
import threading
from typing import Any
from unittest.mock import patch

import atheris

with atheris.instrument_imports():
    from resembl import runtime_attestation
    from resembl import server as server_mod
    from resembl.config import ResemblConfig
    from resembl.server import BadRequestError, _FindHandler, _FindServer, _query_field_error

#: Values that are legal JSON but hostile to ``int()``/``float()``, plus
#: the range edges each parameter is checked against.
_EDGE_VALUES: tuple[Any, ...] = (
    0,
    1,
    -1,
    2,
    0.0,
    0.5,
    1.0,
    1.5,
    2.0,
    -0.5,
    float("inf"),
    float("-inf"),
    float("nan"),
    True,
    False,
    None,
    "",
    "0.9",
    "abc",
    10**30,
    -(10**30),
    1 << 62,
    [],
    {},
    [1, 2],
    {"a": 1},
)

#: The find tunables a caller may send, shared with the ``/find`` path.
_PARAM_NAMES = (
    "top_n",
    "threshold",
    "normalize",
    "ngram_size",
    "num_permutations",
    "jaccard_weight",
)

#: Digest spellings worth spending runs on: the well-formed shape the
#: snapshot produces, plus every near-miss the gate must refuse.
_DIGEST_SPELLINGS: tuple[str, ...] = (
    "0" * 64,
    "0123456789abcdef" * 4,
    "A" * 64,
    "a" * 63,
    "a" * 65,
    "g" * 64,
    "z" * 64,
    "",
    "abc",
)

#: Queries worth spending runs on: realistic assembly, blanks, and
#: non-strings that must not reach the lexer.
_QUERIES: tuple[Any, ...] = (
    "mov eax, 1\nret",
    "push ebp\nmov ebp, esp\nret",
    "",
    "   ",
    "\x00\x01",
    "héllo",
    None,
    123,
    [],
    {},
)

_GENERATION = "fuzz-generation"

#: An ``index_sha256`` is 64 lowercase hex digits, compiled once instead
#: of re-parsing the pattern on every gate check.
_DIGEST_RE = re.compile(r"[0-9a-f]{64}")


def _digest(fdp: atheris.FuzzedDataProvider) -> str:
    """Return a fuzzer-chosen digest spelling."""
    if fdp.ConsumeBool():
        return _DIGEST_SPELLINGS[fdp.ConsumeIntInRange(0, len(_DIGEST_SPELLINGS) - 1)]
    return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 72))


def _build_body(fdp: atheris.FuzzedDataProvider) -> dict[str, Any]:
    """Return a ``/find-pinned`` body built from *fdp*."""
    body: dict[str, Any] = {}
    # Identity fields: usually present, sometimes hostile.
    body["artifact_sha256"] = (
        _digest(fdp)
        if fdp.ConsumeBool()
        else _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    )
    if fdp.ConsumeBool():
        body["generation"] = (
            _GENERATION
            if fdp.ConsumeBool()
            else _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
        )
    body["index_sha256"] = _digest(fdp)
    body["query"] = (
        _QUERIES[fdp.ConsumeIntInRange(0, len(_QUERIES) - 1)]
        if fdp.ConsumeBool()
        else fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 64))
    )
    for _ in range(fdp.ConsumeIntInRange(0, len(_PARAM_NAMES))):
        name = _PARAM_NAMES[fdp.ConsumeIntInRange(0, len(_PARAM_NAMES) - 1)]
        body[name] = _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    return body


#: Every answer the handler gave, and every runtime check it reached.
_ANSWERS: list[tuple[int, Any]] = []
_VERIFIED: list[tuple[str, str]] = []
#: The manifest path ``runtime_manifest_path_get`` returns for this run.
_MANIFEST: list[str | None] = [None]

#: Serializes one case's manifest/answer/verified recording: the
#: manifest slot is written before the run and read inside it, and the
#: two recorder lists follow the same clear/run/copy pattern, so an
#: interleaved case would swap manifests or merge answers mid-run.
_CASE_LOCK = threading.Lock()


#: Replace _CASE_LOCK with fresh lock(s) in a forked child.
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
    global _CASE_LOCK  # pylint: disable=global-statement
    _CASE_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)

#: The answer the runtime-check stub produces; no gate answers it.
_STOPPED = "stopped at the runtime check"


class _StoppedAtRuntimeCheckError(BadRequestError):
    """Raised where the handler leaves its gates for the database.

    A ``BadRequestError`` so the handler answers it as a quiet 400 carrying
    :data:`_STOPPED`, not a logged 503 on every run.
    """


def _verified(manifest_path: str, expected: str) -> None:
    """Stand in for the runtime check: record it, then stop before the database."""
    _VERIFIED.append((manifest_path, expected))
    raise _StoppedAtRuntimeCheckError(_STOPPED)


class _RecordingHandler(_FindHandler):
    """The real handler without a socket: answers are recorded, not sent."""

    def __init__(self) -> None:  # pylint: disable=super-init-not-called  # no request to read
        self.server = _SERVER
        self.path = "/find-pinned"
        self.request_id = "fuzz"

    def _respond(
        self,
        status: int,
        payload: dict[str, Any] | str,
        extra_headers: dict[str, str] | None = None,
        *,
        send_body: bool = True,
        content_type: str = "application/json",
    ) -> None:
        _ANSWERS.append((status, payload))


# Bound once, never served: the handler reads its generation from it.
_SERVER = _FindServer(("127.0.0.1", 0), _FindHandler)
_SERVER.engine = None
_SERVER.runtime_generation = _GENERATION
_SERVER.find_defaults = ResemblConfig()
patch.object(server_mod, "runtime_manifest_path_get", lambda: _MANIFEST[0]).start()
patch.object(runtime_attestation, "verify_runtime", _verified).start()


def _answer(body: dict[str, Any]) -> tuple[list[tuple[int, Any]], list[tuple[str, str]]]:
    """Run ``_handle_find_pinned`` on *body*; return its answers and runtime checks.

    Callers hold ``_CASE_LOCK`` across the manifest write and both
    ``_answer`` calls of one case, so the manifest the handler reads
    is the one the case set.
    """
    _ANSWERS.clear()
    _VERIFIED.clear()
    _RecordingHandler()._handle_find_pinned(body)  # pylint: disable=protected-access
    return list(_ANSWERS), list(_VERIFIED)


def test_one_input(data):
    fdp = atheris.FuzzedDataProvider(data)
    body = _build_body(fdp)
    # Round-trip through JSON so the harness sees exactly the types the
    # handler sees after ``_read_body``.  The built values are all
    # JSON-encodable by construction, so a failure here is a harness
    # bug, not a case to skip.
    body = json.loads(json.dumps(body))
    assert isinstance(body, dict)
    with _CASE_LOCK:
        _check_control()
        _run_case(body, "manifest.json" if fdp.ConsumeBool() else None)


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1


def _check_control() -> None:
    """Assert fixed gated and passing bodies answer as documented.

    Without this control a handler that answered ``503`` for every
    body passes most inputs: a missing manifest and a hostile
    identity field legitimately answer ``503`` with no runtime
    check, and only a body past every gate proves the check ran.
    Caller holds ``_CASE_LOCK`` (see ``test_one_input``).
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    artifact = "a" * 64
    good = {
        "artifact_sha256": artifact,
        "generation": _GENERATION,
        "index_sha256": "0" * 64,
        "query": "mov eax, 1\nret",
    }
    _MANIFEST[0] = "manifest.json"
    answers, verified = _answer(good)
    assert verified == [("manifest.json", artifact)], f"control runtime not checked: {verified!r}"
    assert answers == [(400, {"error": _STOPPED})], f"control passing body drifted: {answers!r}"
    _MANIFEST[0] = None
    answers, verified = _answer(good)
    assert answers == [(503, {"error": "runtime identity unavailable"})], answers
    assert not verified
    _CONTROL_PID = os.getpid()


def _run_case(body: dict[str, Any], manifest: str | None) -> None:
    """Assert one pinned case; caller holds ``_CASE_LOCK``."""
    _MANIFEST[0] = manifest

    answers, verified = _answer(body)
    assert len(answers) == 1, f"answered {len(answers)} times"
    status = answers[0][0]
    # The answer is a function of the body alone.
    assert _answer(body) == (answers, verified), "answer is not deterministic"

    artifact = body.get("artifact_sha256")
    if (
        not isinstance(artifact, str)
        or _MANIFEST[0] is None
        or body.get("generation") != (_GENERATION)
    ):
        assert answers == [(503, {"error": "runtime identity unavailable"})], answers
        assert not verified
        return
    expected = body.get("index_sha256")
    if not isinstance(expected, str) or _DIGEST_RE.fullmatch(expected) is None:
        # Only a digest the snapshot could produce reaches the fence.
        assert status == 400 and not verified, f"digest {expected!r} answered {status}"
        return
    if _query_field_error(body.get("query")) is not None:
        assert status == 400 and not verified, f"query answered {status}"
        return
    # Every gate passed: the runtime is checked against the caller's
    # artifact, where the stub stops the request.
    assert verified == [("manifest.json", artifact)], verified
    assert answers == [(400, {"error": _STOPPED})], answers


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
