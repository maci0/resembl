#!/usr/bin/env python3
"""A fuzzer for the ``/find-batch`` request shape and ``/find`` query field.

``POST /find-batch`` takes a ``queries`` listing the handler validates
*before* opening the database: a bare string must not iterate per
character, an over-long listing must be refused whole (one find per
entry is unbounded work), and each entry is checked by
``_query_field_error`` so a non-string or blank query answers on its
own entry instead of crashing the lexer.  ``fuzz_find_request.py``
covers ``_read_body`` and ``_parse_find_request``; neither drives the
batch container, the per-entry query rule, nor the ``/find`` single
query rule as the handlers apply them, so a container that escapes
its guard turns one crafted body into a 500, a per-character find
storm, or a batch answered as if every entry had searched.

The harness calls the real ``_FindHandler._handle_find_batch`` on a
socketless handler that records its answers; only ``_find_one``, the
database find, is replaced, by a recorder of the entries that reach
it.  It asserts on what the handler answered, not just the absence of
a crash:

* exactly one answer per request;
* a missing or non-list ``queries`` and an over-long listing answer
  ``400`` with no entry searched, so one request cannot become
  unbounded work;
* tunables ``_parse_find_request`` refuses answer ``400`` once for the
  whole batch, before any entry is searched;
* otherwise ``200`` with one result per entry, in order: an entry
  ``_query_field_error`` rejects carries that error on its own result
  and is never searched, and every other entry is searched;
* the same body twice gets the same answer.

Inputs are generated structure-aware: ``queries`` as a proper
listing, a bare string, a scalar, an over-long listing (refused
before any find), and listings with hostile entries (non-strings,
blanks, deeply nested values); the tunables from the edge set the
``/find`` harness uses.  Seeds come from the documented batch
shape, not from captured traffic.
"""

import json
import os
import sys
import threading
from typing import Any
from unittest.mock import patch

import atheris
from sqlalchemy import create_engine
from sqlmodel import Session

with atheris.instrument_imports():
    from resembl import server as server_mod
    from resembl.config import MAX_NGRAM_SIZE, ResemblConfig
    from resembl.lsh import banding_params, lsh_meta_matches
    from resembl.scoring import MAX_NUM_PERM
    from resembl.server import (
        _MAX_TOP_N,
        MAX_BATCH_QUERIES,
        BadRequestError,
        _FindHandler,
        _FindServer,
        _parse_find_request,
        _query_field_error,
    )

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
    {"q": 1},
)


def _query(fdp: atheris.FuzzedDataProvider) -> Any:
    """Return one fuzzer-chosen query entry."""
    if fdp.ConsumeBool():
        return _QUERIES[fdp.ConsumeIntInRange(0, len(_QUERIES) - 1)]
    return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 48))


def _queries_field(fdp: atheris.FuzzedDataProvider) -> Any:
    """Return the ``queries`` field: a listing, a bare value, or over-long."""
    mode = fdp.ConsumeIntInRange(0, 4)
    if mode == 0:
        return [_query(fdp) for _ in range(fdp.ConsumeIntInRange(0, 4))]
    if mode == 1:
        # A bare string: would iterate per character if not refused.
        return _query(fdp) if isinstance(_query(fdp), str) else "mov eax, 1"
    if mode == 2:
        # A scalar or container that is not a listing.
        return _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    if mode == 3:
        # Over the cap: the handler refuses it whole, so the harness
        # models the length without building a fingerprintable list.
        return [_query(fdp) for _ in range(fdp.ConsumeIntInRange(0, 4))] + ["x"] * (
            MAX_BATCH_QUERIES + fdp.ConsumeIntInRange(1, 4)
        )
    # A listing with a hostile entry inserted: the rest must still run.
    listing = [_query(fdp) for _ in range(fdp.ConsumeIntInRange(0, 3))]
    listing.append(_EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)])
    return listing


def _build_body(fdp: atheris.FuzzedDataProvider) -> dict[str, Any]:
    """Return a ``/find-batch`` body built from *fdp*."""
    body: dict[str, Any] = {"queries": _queries_field(fdp)}
    for _ in range(fdp.ConsumeIntInRange(0, len(_PARAM_NAMES))):
        name = _PARAM_NAMES[fdp.ConsumeIntInRange(0, len(_PARAM_NAMES) - 1)]
        body[name] = _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    return body


#: Every answer the handler gave, and every entry that reached the find.
_ANSWERS: list[tuple[int, Any]] = []
_SEARCHED: list[Any] = []

#: Serializes ``_answer``: its clear/run/copy sequence over the two
#: shared lists is one case's recorder, and an interleaved run would
#: clear or copy the other's answers mid-case (``answered 2 times``).
_ANSWER_LOCK = threading.Lock()


def _searched(
    _session: Session,
    _body: dict,
    query: str,
    _params: ResemblConfig | None = None,
    request: Any = None,  # pylint: disable=unused-argument  # handler passes it; recorder ignores it
) -> dict:
    """Stand in for the database find: record the entry that reached it."""
    _SEARCHED.append(query)
    return {"lsh_candidates": 0, "matches": []}


class _RecordingHandler(_FindHandler):
    """The real handler without a socket: answers are recorded, not sent."""

    def __init__(self) -> None:  # pylint: disable=super-init-not-called  # no request to read
        self.server = _SERVER
        self.path = "/find-batch"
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


# Bound once, never served: the handler reads its engine and defaults from it.
_SERVER = _FindServer(("127.0.0.1", 0), _FindHandler)
_SERVER.engine = create_engine("sqlite://")
_SERVER.find_defaults = ResemblConfig()
# The one database step; every check before it is the shipped handler's.
patch.object(server_mod, "_find_one", _searched).start()


def _answer(body: dict[str, Any]) -> tuple[list[tuple[int, Any]], list[Any]]:
    """Run ``_handle_find_batch`` on *body*; return its answers and the searched entries."""
    with _ANSWER_LOCK:
        _ANSWERS.clear()
        _SEARCHED.clear()
        _RecordingHandler()._handle_find_batch(body)  # pylint: disable=protected-access
        return list(_ANSWERS), list(_SEARCHED)


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


#: Replace _ANSWER_LOCK, _CONTROL_LOCK with fresh lock(s) in a forked child.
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
    global _ANSWER_LOCK, _CONTROL_LOCK  # pylint: disable=global-statement
    _ANSWER_LOCK = threading.Lock()
    _CONTROL_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)


def _as_int(value: Any) -> int | None:
    """Return *value* as an exact integer, or ``None`` when it is not one.

    Mirrors the server's whole-number coercion: a boolean, a fractional
    or non-finite float, a non-decimal string and every other JSON type
    refuse; an integral float and an ASCII decimal string coerce.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        digits = text[1:] if text[:1] == "-" else text
        if digits and digits.isascii() and digits.isdecimal():
            try:
                return int(text)
            except ValueError:
                return None
    return None


def _as_float(value: Any) -> float | None:
    """Return *value* as a float, or ``None`` when it is not a JSON number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value)
    except OverflowError:
        return None


def _documented_find_refusal(body: dict[str, Any]) -> bool:
    """Return whether ``_parse_find_request`` must refuse this body.

    The production guards refuse exactly: a non-boolean ``normalize``;
    a non-whole ``top_n``/``ngram_size``/``num_permutations`` or a
    non-number ``threshold``/``jaccard_weight``; ``top_n`` below 1 or
    above the server cap; a threshold below 0 or above 1; a weight
    outside ``[0, 1]``; a permutation count outside ``[2, MAX_NUM_PERM]``;
    an n-gram size outside ``[1, MAX_NGRAM_SIZE]``; a threshold whose
    banding has fewer than 2 bands; and any request naming a
    threshold, n-gram size or permutation count other than the served
    defaults ``ResemblConfig()`` carries.  An explicit ``null`` counts
    as absent, exactly as the parser reads it.  Anything else must
    parse; a refusal outside this set fails the run instead of being
    skipped, so a parser that refused a well-formed edge value (an
    integral float, a numeric string, ``top_n=1``) cannot pass here on
    refusal alone.
    """
    params = ResemblConfig()
    provided = {key: value for key, value in body.items() if value is not None}
    if "normalize" in provided and not isinstance(provided["normalize"], bool):
        return True
    top_n = _as_int(provided.get("top_n", params.top_n))
    if top_n is None:
        return True
    threshold_raw = provided.get("threshold", params.lsh_threshold)
    threshold = _as_float(threshold_raw) if threshold_raw is not None else None
    if threshold_raw is not None and threshold is None:
        return True
    ngram_size = _as_int(provided.get("ngram_size", params.ngram_size))
    if ngram_size is None:
        return True
    num_permutations = _as_int(provided.get("num_permutations", params.num_permutations))
    if num_permutations is None:
        return True
    jaccard_weight = _as_float(provided.get("jaccard_weight", params.jaccard_weight))
    if jaccard_weight is None:
        return True
    if top_n < 1 or top_n > _MAX_TOP_N:
        return True
    effective_threshold = threshold if threshold is not None else params.lsh_threshold
    if not 0.0 <= effective_threshold <= 1.0:
        return True
    if not 0.0 <= jaccard_weight <= 1.0:
        return True
    if not 2 <= num_permutations <= MAX_NUM_PERM:
        return True
    if ngram_size < 1 or ngram_size > MAX_NGRAM_SIZE:
        return True
    try:
        bands, _rows = banding_params(effective_threshold, num_permutations)
    except ValueError:
        bands = 1
    if bands < 2:
        return True
    return ngram_size != params.ngram_size or not lsh_meta_matches(
        (params.lsh_threshold, params.num_permutations), effective_threshold, num_permutations
    )


def _check_control() -> None:
    """Assert fixed well-formed batches are searched, every run.

    Without this control a handler that answered ``400`` for every
    batch passes most inputs: a bare or over-long ``queries`` and a
    bad tunable all legitimately answer ``400`` with nothing
    searched, and only an accepted batch proves the search ran.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        answers, searched = _answer({"queries": ["mov eax, 1\nret", "ret"]})
        assert len(answers) == 1 and answers[0][0] == 200, f"control batch refused: {answers!r}"
        assert searched == ["mov eax, 1\nret", "ret"], f"control batch not searched: {searched!r}"
        over_long = {"queries": ["x"] * (MAX_BATCH_QUERIES + 1)}
        answers, searched = _answer(over_long)
        assert (
            answers[0][0] == 400 and not searched
        ), f"control over-long batch searched: {answers!r}"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    body = _build_body(fdp)
    # Round-trip through JSON so the harness sees exactly the types the
    # handler sees after ``_read_body``.  The built values are all
    # JSON-encodable by construction, so a failure here is a harness
    # bug, not a case to skip.
    body = json.loads(json.dumps(body))
    assert isinstance(body, dict)

    answers, searched = _answer(body)
    assert len(answers) == 1, f"answered {len(answers)} times"
    status, payload = answers[0]
    # The answer is a function of the body alone.
    assert _answer(body) == (answers, searched), "answer is not deterministic"

    queries = body.get("queries")
    if not isinstance(queries, list) or len(queries) > MAX_BATCH_QUERIES:
        # A bare value never iterates and an over-long listing is refused
        # whole: no entry is searched.
        assert status == 400 and not searched, f"container answered {status}"
        return
    try:
        _parse_find_request(body, ResemblConfig())
    except BadRequestError:
        # A parameter error is answered once for the batch, before any find.
        assert status == 400 and not searched, f"bad parameters answered {status}"
        assert _documented_find_refusal(body), f"undocumented refusal for {body!r}"
        return
    assert not _documented_find_refusal(body), f"accepted a body that must be refused: {body!r}"
    assert status == 200, f"a well-formed batch answered {status}: {payload!r}"
    assert isinstance(payload, dict)
    results = payload["results"]
    assert len(results) == len(queries), "a result is missing or extra"
    # One ``_query_field_error`` per entry, reused for both asserts: the
    # rule is pure and ``queries`` does not change within this input, so
    # the second call recomputed the same reasons only to re-derive the
    # searched list.  The values compared are unchanged.
    reasons = [_query_field_error(entry) for entry in queries]
    for entry, result, reason in zip(queries, results, reasons, strict=True):
        assert result["query"] is entry
        # A rejected entry carries its own error; the rest still run.
        assert result.get("error") == reason, f"entry {entry!r} answered {result!r}"
    assert searched == [
        entry for entry, reason in zip(queries, reasons, strict=True) if reason is None
    ]


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
