#!/usr/bin/env python3
"""A fuzzer for the HTTP request body and find-parameter validation.

``POST /find`` and ``POST /find-batch`` take their whole input from the
network: the ``Content-Length`` header, the raw body bytes, and the JSON
object decoded from them.  Every other byte is untrusted, so this is the
widest attack surface the project has — a parse that escapes its guard turns
a hostile request into a 500 with internal error text, or into a handler
thread that dies without answering at all.

The harness drives the two real entry points, in the order the handler
drives them:

* :meth:`_FindHandler._read_body` reads the declared length and the body,
  parses JSON, and rejects anything that is not an object.  It is called
  with a stub supplying only ``headers`` and ``rfile``, the two attributes
  it touches, so the fuzzed length/body pair goes through shipped code
  rather than a copy of it.
* :func:`_parse_find_request` coerces and range-checks the tunables.  The
  harness asserts it answers *either* a request whose fields hold the
  documented bounds or a ``BadRequestError`` — never a second exception
  type, which is the shape a bug takes here: a type the handlers do not
  catch, escaping as an unhandled 500.

Bodies are generated structure-aware: one of the parameter names gets a
fuzzer-chosen JSON scalar (including strings, bools, null, and the
values that overflow ``int()``/``float()``), plus nesting, non-object
documents, truncation, and length/body disagreement.
"""

import io
import json
import math
import os
import sys
import threading
from typing import Any, cast

import atheris

with atheris.instrument_imports():
    from resembl.config import MAX_NGRAM_SIZE, ResemblConfig
    from resembl.lsh import banding_params, lsh_meta_matches
    from resembl.scoring import MAX_NUM_PERM
    from resembl.server import (
        _MAX_BODY_BYTES,
        _MAX_TOP_N,
        BadRequestError,
        _FindHandler,
        _parse_find_request,
    )

#: The find tunables a caller may send, and the type each one is coerced to.
_PARAM_NAMES = (
    "top_n",
    "threshold",
    "normalize",
    "ngram_size",
    "num_permutations",
    "jaccard_weight",
)

#: Values that are legal JSON but hostile to ``int()``/``float()``, plus the
#: range edges each parameter is checked against.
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


class _StubHandler:
    """The two attributes :meth:`_FindHandler._read_body` reads."""

    def __init__(self, content_length: str, body: bytes) -> None:
        self.headers = {"Content-Length": content_length}
        self.rfile = io.BytesIO(body)


def _build_body(fdp: atheris.FuzzedDataProvider) -> Any:
    """Return a JSON body, or raw bytes to send verbatim."""
    mode = fdp.ConsumeIntInRange(0, 5)
    if mode == 0:
        # Bounded by the handler's own body cap: past it every byte is
        # refused unread, so it covers no more branches.
        return fdp.ConsumeBytes(min(fdp.remaining_bytes(), _MAX_BODY_BYTES))
    if mode == 1:
        # Deeply nested: the JSON decoder recurses per level, so this is how
        # a small body reaches the interpreter's recursion limit.  The
        # depth is capped at the body cap: 200k levels allocated a
        # 400 KB string (and a RecursionError traceback) to reach a
        # limit the handler already refuses at 8 MiB.
        depth = fdp.ConsumeIntInRange(2, 2000)
        opener, closer = ("[", "]") if fdp.ConsumeBool() else ('{"a":', "}")
        return f"{opener * depth}{closer * depth}".encode()
    if mode == 2:
        # A well-formed document that is not an object.
        return json.dumps(fdp.ConsumeUnicodeNoSurrogates(min(fdp.remaining_bytes(), 256))).encode()
    body: dict[str, Any] = {"query": fdp.ConsumeUnicodeNoSurrogates(32)}
    if mode == 3:
        body["queries"] = [
            fdp.ConsumeUnicodeNoSurrogates(16) for _ in range(fdp.ConsumeIntInRange(0, 4))
        ]
    for _ in range(fdp.ConsumeIntInRange(1, len(_PARAM_NAMES))):
        name = _PARAM_NAMES[fdp.ConsumeIntInRange(0, len(_PARAM_NAMES) - 1)]
        body[name] = _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    return json.dumps(body).encode()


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


def _check_controls() -> None:
    """Assert the documented happy paths answer, every run.

    A fixed well-formed body must parse (``_read_body``) and coerce
    (``_parse_find_request``) identically on every input.  Most
    fuzzed bodies are refused before either assert below runs, so
    without this control a change that refused every well-formed
    request would pass without a verdict.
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
        good = json.dumps({"query": "mov eax, 1"}).encode()
        parsed = _FindHandler._read_body(  # pylint: disable=protected-access
            cast("_FindHandler", _StubHandler(str(len(good)), good))
        )
        assert parsed == {"query": "mov eax, 1"}, f"control body was refused: {parsed!r}"
        request = _parse_find_request(parsed, ResemblConfig())
        assert request.top_n == 5, f"control request drifted: {request!r}"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    """The entry point for the fuzzer."""
    _check_controls()
    fdp = atheris.FuzzedDataProvider(data)
    body = _build_body(fdp)
    if isinstance(body, str):  # pragma: no cover - _build_body returns bytes
        body = body.encode()

    # Fuzz the declared length independently of the body: a lying
    # Content-Length, a negative one, and a non-numeric one are all inputs.
    length_mode = fdp.ConsumeIntInRange(0, 5)
    if length_mode == 0:
        content_length = str(len(body))
    elif length_mode == 1:
        content_length = str(max(0, len(body) + fdp.ConsumeIntInRange(-4, 4)))
    elif length_mode == 2:
        content_length = f"-{fdp.ConsumeIntInRange(1, 1 << 40)}"
    elif length_mode == 3:
        content_length = fdp.ConsumeUnicodeNoSurrogates(8)
    elif length_mode == 4:
        content_length = str(fdp.ConsumeIntInRange(0, 1 << 30))
    else:
        content_length = ""

    # A malformed body answers None, never an exception: the handler turns
    # that into a clean 400.
    parsed = _FindHandler._read_body(  # pylint: disable=protected-access
        cast("_FindHandler", _StubHandler(content_length, body))
    )
    assert parsed is None or isinstance(
        parsed, dict
    ), "read_body returned a non-object, non-None body"
    if parsed is None:
        return

    try:
        request = _parse_find_request(parsed, ResemblConfig())
    except BadRequestError as exc:
        if not _documented_find_refusal(parsed):
            raise AssertionError(f"undocumented refusal for {parsed!r}") from exc
        return
    assert not _documented_find_refusal(parsed), f"accepted a body that must be refused: {parsed!r}"

    # An accepted request must satisfy the bounds the handler advertised:
    # every one of them is used to size a query, a banding structure, or a
    # cached MinHash template, so a value slipping through here is a memory
    # or a ranking bug downstream.
    assert isinstance(request.top_n, int) and not isinstance(
        request.top_n, bool
    ), f"top_n is not an int: {request.top_n!r}"
    # Both ceilings size downstream work (result rows, shingle windows):
    # ``top_n`` above the server cap or an over-large n-gram must be a
    # 400, not an accepted request the handler then has to absorb.
    assert 1 <= request.top_n <= _MAX_TOP_N, f"top_n out of range: {request.top_n}"
    assert (
        1 <= request.ngram_size <= MAX_NGRAM_SIZE
    ), f"ngram_size out of range: {request.ngram_size}"
    assert (
        2 <= request.num_permutations <= MAX_NUM_PERM
    ), f"num_permutations out of range: {request.num_permutations}"
    # Non-finite must be checked before the range asserts: ``0.0 <= nan
    # <= 1.0`` is False, so a range assert first would report an accepted
    # NaN as a range failure, not name it; ``+inf``/``-inf`` would pass a
    # NaN-only gate the same way.  ``math.isfinite`` on an int beyond
    # float range raises OverflowError, so gate on float first — the
    # fields are floats by construction (``_as_float``), but the harness
    # must not be the thing that raises.
    for name in ("jaccard_weight", "effective_threshold", "threshold"):
        value = getattr(request, name)
        assert (
            value is None or not isinstance(value, float) or math.isfinite(value)
        ), f"{name} was accepted as non-finite: {value!r}"
    assert (
        0.0 <= request.jaccard_weight <= 1.0
    ), f"jaccard_weight out of range: {request.jaccard_weight}"
    assert (
        0.0 <= request.effective_threshold <= 1.0
    ), f"effective_threshold out of range: {request.effective_threshold}"
    if request.threshold is not None:
        assert 0.0 <= request.threshold <= 1.0, f"threshold out of range: {request.threshold}"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
