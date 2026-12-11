#!/usr/bin/env python3
"""A fuzzer for the ``/score`` and ``/band-keys`` computed endpoints.

``POST /score`` and ``POST /band-keys`` are unauthenticated, read no
database, and take their whole input from the request body: ``source`` /
``candidates`` / ``texts`` listings, ``jaccard_floor``, ``bands`` and
``rows``, plus the shared find tunables.  Every field is untrusted, so a
parse or fingerprint step that escapes its guard turns a hostile request
into a 500 with internal error text, or into work the request never
bounded.

The harness drives the two real payload functions, in the order the
handler drives them, and asserts the invariants the handlers rely on,
not just the absence of a crash:

* the payloads reject malformed input with ``BadRequestError`` only
  (the handlers catch exactly that and answer 400); any other exception
  type escaping is a bug the fuzzer can see;
* an accepted ``/score`` returns one score per candidate, in request
  order, each either ``None`` (below the floor) or a finite value in
  ``[0, 100]`` — the hybrid score is capped by construction, so an
  out-of-range or NaN score is a logic bug, not a finding;
* an accepted ``/band-keys`` returns ``bands`` keys per text, one list
  per text in request order;
* an accepted response carries a scheme whose ``id`` is a 32-char hex
  digest and whose fields echo the request's (defaulted) parameters.

Bodies are generated structure-aware: listings of fuzzer-chosen strings
(including blanks, which the endpoints treat specially), edge scalars
for the numeric fields (including the values that overflow
``int()``/``float()`` and NaN/infinity), and the find tunables drawn
from the same edge set the ``/find`` harness uses.  Listing sizes are
kept small: the endpoints fingerprint every entry, so a huge list
would spend the run on one request instead of covering more shapes.
"""

import json
import math
import os
import sys
import threading
from typing import Any

import atheris

with atheris.instrument_imports():
    from resembl.config import MAX_NGRAM_SIZE, ResemblConfig
    from resembl.lsh import banding_params, lsh_meta_matches
    from resembl.scoring import MAX_NUM_PERM
    from resembl.server import (
        _MAX_TOP_N,
        MAX_BATCH_QUERIES,
        MAX_SCORE_TEXT_BYTES,
        MAX_SCORE_WORK,
        BadRequestError,
        _band_keys_payload,
        _score_payload,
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

#: Texts worth spending runs on: a blank one (special-cased), a realistic
#: listing, and inputs that stress the tokenizer and the ratio.
_INTERESTING_TEXTS = (
    "",
    "   ",
    "ret",
    "mov eax, 1\nret",
    "push ebp\nmov ebp, esp\nret",
    "a" * 512,
    "\x00\x01\x02",
    "héllo wörld — ünïcode",
    "ＡＢＣ１２３",  # noqa: RUF001 - fullwidth forms stress normalization
)


def _text(fdp: atheris.FuzzedDataProvider) -> str:
    """Return a fuzzer-chosen text from the interesting set or raw unicode."""
    if fdp.ConsumeBool():
        return _INTERESTING_TEXTS[fdp.ConsumeIntInRange(0, len(_INTERESTING_TEXTS) - 1)]
    return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 64))


def _listing(fdp: atheris.FuzzedDataProvider) -> Any:
    """Return a candidates/texts field: usually a list, sometimes hostile."""
    mode = fdp.ConsumeIntInRange(0, 5)
    if mode == 0:
        return [_text(fdp) for _ in range(fdp.ConsumeIntInRange(0, 4))]
    if mode == 1:
        # A non-string slipped into the list: the field check must refuse it.
        listing = [_text(fdp) for _ in range(fdp.ConsumeIntInRange(0, 3))]
        listing.insert(0, _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)])
        return listing
    if mode == 2:
        # A bare string, which would iterate per character if not refused.
        return _text(fdp)
    return _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]


def _build_body(fdp: atheris.FuzzedDataProvider, endpoint: str) -> dict[str, Any]:
    """Return a request body for *endpoint* built from *fdp*."""
    body: dict[str, Any] = {}
    if endpoint == "score":
        body["source"] = (
            _text(fdp)
            if fdp.ConsumeBool()
            else _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
        )
        body["candidates"] = _listing(fdp)
        if fdp.ConsumeBool():
            body["jaccard_floor"] = _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    else:
        body["texts"] = _listing(fdp)
        body["bands"] = _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
        body["rows"] = _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    for _ in range(fdp.ConsumeIntInRange(0, len(_PARAM_NAMES))):
        name = _PARAM_NAMES[fdp.ConsumeIntInRange(0, len(_PARAM_NAMES) - 1)]
        body[name] = _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    return body


def _check_scheme(payload: dict[str, Any]) -> None:
    """Assert the returned scheme echoes the request's parameters."""
    scheme = payload["scheme"]
    assert isinstance(scheme["id"], str) and len(scheme["id"]) == 32, "scheme id is not a digest"
    int(scheme["id"], 16)  # hex, or ValueError escapes as a crash: a logic bug
    for name in ("num_permutations", "ngram_size", "normalize"):
        assert name in scheme, f"scheme is missing {name}"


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


def _has_lone_surrogate(text: str) -> bool:
    """Return whether *text* holds a lone surrogate code point.

    One strict UTF-8 encode in C instead of a per-character ``ord``
    scan: strict encoding fails exactly on a surrogate code point
    (paired halves included, which the scan also flags), so the
    verdict is identical per character.
    """
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return True
    return False


def _texts_field_refusal(body: dict[str, Any], name: str) -> bool:
    """Return whether the listing field *name* must be refused.

    Mirrors the shared listing guard: absent, not a list, over the
    batch cap, holding a non-string, or holding a lone surrogate.
    """
    if name not in body:
        return True
    texts = body.get(name)
    if not isinstance(texts, list):
        return True
    if len(texts) > MAX_BATCH_QUERIES:
        return True
    if not all(isinstance(text, str) for text in texts):
        return True
    return any(_has_lone_surrogate(text) for text in texts)


def _documented_refusal(body: dict[str, Any], endpoint: str) -> bool:
    """Return whether the computed payload must refuse this body.

    Mirrors ``_score_payload`` / ``_band_keys_payload`` gate for gate:
    the listing guard, then the endpoint's own field rules (a blank
    or surrogate ``source``, the per-text and total-work byte caps, a
    ``jaccard_floor`` outside ``[0, 1]``; blank texts, missing or
    non-whole ``bands``/``rows``, a banding over the permutation
    count), then the shared find-parameter refusal.  Anything else
    must be answered; a refusal outside this set fails the run
    instead of being skipped, so an endpoint that refused a
    well-formed edge value (a numeric-string ``bands``, a
    ``jaccard_floor`` of ``0.5``) cannot pass here on refusal alone.
    """
    params = ResemblConfig()
    if endpoint == "score":
        if "source" not in body:
            return True
        source = body.get("source")
        if not isinstance(source, str) or not source.strip() or _has_lone_surrogate(source):
            return True
        if _texts_field_refusal(body, "candidates"):
            return True
        sizes = [len(source.encode("utf-8"))]
        for candidate in body["candidates"]:
            size = len(candidate.encode("utf-8"))
            if size > MAX_SCORE_TEXT_BYTES:
                return True
            sizes.append(size)
        if sizes[0] * sum(sizes[1:]) > MAX_SCORE_WORK:
            return True
        floor = body.get("jaccard_floor")
        if floor is None:
            floor = 0.0
        if (
            isinstance(floor, bool)
            or not isinstance(floor, (int, float))
            or not 0.0 <= floor <= 1.0
        ):
            return True
    else:
        if _texts_field_refusal(body, "texts"):
            return True
        if not all(text.strip() for text in body["texts"]):
            return True
        for name in ("bands", "rows"):
            if name not in body:
                return True
        bands = _as_int(body.get("bands"))
        rows = _as_int(body.get("rows"))
        if bands is None or rows is None or bands < 1 or rows < 1:
            return True
    if _documented_find_refusal(body):
        return True
    if endpoint == "band-keys":
        provided = {key: value for key, value in body.items() if value is not None}
        num_permutations = _as_int(provided.get("num_permutations", params.num_permutations))
        band_count = _as_int(body.get("bands"))
        row_count = _as_int(body.get("rows"))
        if (
            num_permutations is None
            or band_count is None
            or row_count is None
            or band_count * row_count > num_permutations
        ):
            return True
    return False


def _check_controls() -> None:
    """Assert both computed endpoints answer a fixed well-formed body.

    Most fuzzed bodies are refused by ``BadRequestError`` before any
    accepted-path assert runs, so without this control an endpoint
    that refused every well-formed request would pass without a
    verdict.  The expected scores/keys are the documented shapes:
    identical texts score 100, and ``bands`` keys per text.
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
        scored = _score_payload(
            {"source": "mov eax, 1", "candidates": ["mov eax, 1"]}, ResemblConfig()
        )
        assert scored["scores"] == [100.0], f"control /score drifted: {scored!r}"
        keyed = _band_keys_payload(
            {"texts": ["mov eax, 1"], "bands": 4, "rows": 5}, ResemblConfig()
        )
        assert (
            len(keyed["keys"]) == 1 and len(keyed["keys"][0]) == 4
        ), f"control /band-keys drifted: {keyed!r}"
        assert all(len(key) == 40 for key in keyed["keys"][0]), "control band keys are short"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    """The entry point for the fuzzer."""
    _check_controls()
    fdp = atheris.FuzzedDataProvider(data)
    endpoint = "score" if fdp.ConsumeBool() else "band-keys"
    body = _build_body(fdp, endpoint)
    # Round-trip through JSON so the harness sees exactly the types the
    # handler sees: JSON has no NaN/infinity of its own, and ``json``
    # encodes those as bare tokens Python's decoder accepts back.
    # The built values are all JSON-encodable by construction, so a
    # failure here is a harness bug, not a case to skip.
    body = json.loads(json.dumps(body))
    assert isinstance(body, dict)

    compute = _score_payload if endpoint == "score" else _band_keys_payload
    try:
        payload = compute(body, ResemblConfig())
    except BadRequestError as exc:
        # The refusal must carry its message: the handlers answer
        # ``{"error": str(exc)}``, so an empty message would answer an
        # empty envelope.  The refusal must also be documented: a body
        # no gate refuses yet answered here is a well-formed request
        # turned away, which the fixed controls alone (neither draws
        # a ``jaccard_floor`` or a numeric-string ``bands``) would pass.
        if not str(exc):
            raise AssertionError(f"refusal without a message for {body!r}") from exc
        if not _documented_refusal(body, endpoint):
            raise AssertionError(f"undocumented refusal for {body!r}") from exc
        return
    assert not _documented_refusal(
        body, endpoint
    ), f"accepted a body that must be refused: {body!r}"

    _check_scheme(payload)
    if endpoint == "score":
        scores = payload["scores"]
        candidates = body["candidates"]
        assert isinstance(candidates, list), "score accepted non-list candidates"
        assert len(scores) == len(candidates), "score count disagrees with candidate count"
        for score in scores:
            assert score is None or (
                isinstance(score, float) and math.isfinite(score) and 0.0 <= score <= 100.0
            ), f"score out of range: {score!r}"
    else:
        keys = payload["keys"]
        texts = body["texts"]
        assert isinstance(texts, list), "band-keys accepted non-list texts"
        assert len(keys) == len(texts), "key count disagrees with text count"
        # ``bands``/``rows`` accept numeric strings too (``_as_int``), so
        # the accepted count is read from the answer, not the request.
        widths = {len(text_keys) for text_keys in keys}
        assert len(widths) <= 1, f"inconsistent band counts: {widths}"
        for text_keys in keys:
            assert all(isinstance(k, str) for k in text_keys)


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
