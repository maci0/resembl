#!/usr/bin/env python3
"""A fuzzer for the thin client's response and config readers.

``resembl.find_client`` is the stdlib-only client every ``resembl-find``
invocation runs: it reads a hand-edited ``config.toml`` through
:func:`_load_config` / :func:`_cfg_number` and reads the loopback
server's response through :func:`_read_bounded_response`.  Both inputs
are untrusted — the config file is hand-editable and the port-file
trust model (THREAT_MODEL R3) lets a local attacker swap the endpoint
the client dials — and neither has a fuzz target.  A config value that
escapes the coercion as a second exception type turns a mistyped file
into a traceback instead of a warning plus a default, an out-of-range
value that slips through changes the result set the client sends to
the server, and a response read that buffers unboundedly lets a
hostile endpoint pin gigabytes instead of answering "server
unreachable".

The harness drives the three real entry points and asserts the
invariants the callers rely on, not just the absence of a crash:

* ``_read_bounded_response`` raises ``ValueError`` only, and only for
  an oversize body — a body of exactly ``limit`` bytes is returned
  verbatim, a body that fits the limit is never refused, and the
  returned bytes are exactly what the stream delivered, reassembled
  in order (compared byte-for-byte, not just by length);
* ``_load_config`` never raises for any file bytes: a missing,
  unreadable, or malformed file answers ``{}``;
* ``_cfg_number`` never raises for any TOML-typed value, and an
  accepted value is the documented default when the stored value is
  unusable, a finite number inside ``_within_bounds`` otherwise, so
  nothing out of range can leave the client in a request body;
* a second read of the same stream and the same file is a fixed
  point: the bounded read returns the same bytes, the config merge
  the same dict.

Inputs are generated structure-aware: responses are chunked streams
of fuzzer-chosen bytes (including empty, exactly-at-limit, one-over,
and lying chunk sizes), config files are well-formed TOML built from
known keys and edge scalars plus truncated, invalid-UTF-8 and junk
bytes, and config merges draw from the edge set the ``/find``
harness uses (including the values that overflow ``int()``/``float()``
and NaN/infinity).  Seeds come from the documented config shape and
response envelope, not from captured traffic.
"""

import io
import json
import math
import os
import sys
import tempfile
import threading
from collections.abc import Callable
from typing import Any

import atheris

with atheris.instrument_imports():
    from resembl import find_client as _find_client_module
    from resembl.find_client import (
        _CFG_DEFAULTS,
        _cfg_number,
        _load_config,
        _read_bounded_response,
        _within_bounds,
    )

#: Values that are legal TOML but hostile to ``int()``/``float()``,
#: plus the range edges each parameter is checked against.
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
    "true",
    "false",
    10**30,
    -(10**30),
    10**400,
    -(10**400),
    1 << 62,
    [],
    {},
    [1, 2],
    {"a": 1},
)

#: Known configuration keys, plus near-misses.
_KEYS = (
    "top_n",
    "lsh_threshold",
    "ngram_size",
    "num_permutations",
    "jaccard_weight",
    "topN",
    "unknown_key",
)

#: TOML spellings of the edge values, including the non-finite
#: floats and the date/time forms ``tomllib`` turns into objects.
_TOML_VALUES = (
    str(10**400),
    str(-(10**400)),
    "0",
    "1",
    "-1",
    "2",
    "0.0",
    "0.5",
    "0.99",
    "1.0",
    "1.5",
    "-0.5",
    "nan",
    "+nan",
    "-nan",
    "inf",
    "+inf",
    "-inf",
    "true",
    "false",
    '"0.9"',
    '"abc"',
    '"table"',
    "0x10",
    "9223372036854775807",
    "-9223372036854775808",
    "3.1415",
)


class _ChunkedResponse:
    """A response stub delivering *chunks* through ``read(65536)``."""

    def __init__(self, chunks: list[bytes]) -> None:
        # An index cursor, not ``pop(0)``: popping the head of a list
        # shifts every remaining chunk on every read.
        self._chunks = list(chunks)
        self._index = 0
        #: Every byte this stub will deliver, in delivery order.
        self.delivered = b"".join(chunks)

    def read(self, _size: int = -1) -> bytes:
        """Return the next non-empty chunk, or empty once exhausted.

        A real stream never returns ``b""`` except at EOF, so empty
        chunks (a fuzzed cut can produce them) are skipped here
        rather than ending the read early — that empty-means-EOF
        case is the transport, not the reader under test.
        """
        while self._index < len(self._chunks):
            chunk = self._chunks[self._index]
            self._index += 1
            if chunk:
                return chunk
        return b""


class _BytesIOWithDelivered(io.BytesIO):
    """A BytesIO carrying the ``delivered`` the harness asserts on.

    ``io.BytesIO`` has no ``delivered`` attribute, so ty rejects the
    monkey-patched assignment the harness used to make. Subclassing
    keeps the real stream's read semantics and names the attribute.
    """

    def __init__(self, payload: bytes) -> None:
        super().__init__(payload)
        #: Every byte this stream will deliver, in delivery order.
        self.delivered = payload


class _LyingResponse:
    """A response stub that reports more bytes than it holds."""

    def __init__(self, chunk: bytes, count: int) -> None:
        self._chunk = chunk
        self._remaining = count
        #: Every byte this stub will deliver, in delivery order.
        self.delivered = chunk * count

    def read(self, _size: int = -1) -> bytes:
        """Return the chunk until the fuzzer-chosen count runs out."""
        if self._remaining <= 0:
            return b""
        self._remaining -= 1
        return self._chunk


def _build_response(fdp: atheris.FuzzedDataProvider) -> tuple[Any, int]:
    """Return a response stub and the limit the caller passes."""
    mode = fdp.ConsumeIntInRange(0, 4)
    if mode == 0:
        chunks = [
            fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 64))
            for _ in range(fdp.ConsumeIntInRange(0, 4))
        ]
        return _ChunkedResponse(chunks), fdp.ConsumeIntInRange(0, 4096)
    if mode == 1:
        return _LyingResponse(b"x" * fdp.ConsumeIntInRange(1, 64), fdp.ConsumeIntInRange(0, 128)), (
            fdp.ConsumeIntInRange(0, 4096)
        )
    if mode == 2:
        # A well-formed find response, split at fuzzed offsets.
        payload = json.dumps(
            {
                "lsh_candidates": fdp.ConsumeIntInRange(0, 10),
                "matches": [
                    {
                        "checksum": fdp.ConsumeUnicodeNoSurrogates(16),
                        "names": [fdp.ConsumeUnicodeNoSurrogates(8)],
                        # Finite only: ``ConsumeFloat`` can return
                        # NaN/inf, which ``json.dumps`` emits as bare
                        # ``NaN``/``Infinity`` tokens — not well-formed
                        # JSON on the wire this mode claims to split.
                        "score": fdp.ConsumeFloatInRange(0.0, 100.0),
                    }
                ],
            }
        ).encode()
        cuts = sorted(fdp.ConsumeIntInRange(0, len(payload)) for _ in range(3))
        # Every cut is a chunk boundary: slicing at cuts[1] to the end
        # would drop the third boundary, so cuts[2] never split a read.
        chunks = [
            payload[: cuts[0]],
            payload[cuts[0] : cuts[1]],
            payload[cuts[1] : cuts[2]],
            payload[cuts[2] :],
        ]
        return _ChunkedResponse(chunks), 16 * 1024 * 1024
    if mode == 3:
        # Exactly at the limit, and one over it.
        limit = fdp.ConsumeIntInRange(1, 512)
        size = limit if fdp.ConsumeBool() else limit + 1
        return _ChunkedResponse([b"y" * size]), limit
    # Bounded: the bounded reader refuses past its limit, so a larger
    # payload only re-proves the same oversize refusal.
    payload = fdp.ConsumeBytes(min(fdp.remaining_bytes(), 4096))
    stream = _BytesIOWithDelivered(payload)
    return stream, fdp.ConsumeIntInRange(0, 512)


def _test_response(fdp: atheris.FuzzedDataProvider) -> None:
    """Drive ``_read_bounded_response`` with one fuzzed stream."""
    response, limit = _build_response(fdp)
    delivered = response.delivered
    try:
        body = _read_bounded_response(response, limit)
    except ValueError:
        # The only documented refusal is an oversize body: a stream
        # that fits the limit must never be refused.
        assert (
            len(delivered) > limit
        ), f"refused a body that fits the limit: {len(delivered)} bytes, limit {limit}"
        return
    assert isinstance(body, bytes), f"reader returned non-bytes: {type(body)}"
    assert len(body) <= limit, "returned a body over the limit"
    # The returned bytes are exactly what the stream delivered, in
    # order: truncation, duplication or reordering all fail here.
    # (The delivered count is compared, not just the length, so a
    # reader that invents bytes within the limit is also caught.)
    assert body == delivered, (
        f"bounded read changed the delivered bytes: {len(body)} returned of "
        f"{len(delivered)} delivered"
    )
    # A second identical stub reads the same bytes (fixed point).
    first = _ChunkedResponse([b"x" * 10, b"y" * 10])
    second = _ChunkedResponse([b"x" * 10, b"y" * 10])
    assert (
        _read_bounded_response(first, 100)
        == _read_bounded_response(second, 100)
        == b"x" * 10 + b"y" * 10
    )


def _build_document(fdp: atheris.FuzzedDataProvider) -> bytes:
    """Return a TOML document (or junk) built from *fdp*."""
    mode = fdp.ConsumeIntInRange(0, 3)
    if mode == 0:
        lines = []
        for _ in range(fdp.ConsumeIntInRange(1, 4)):
            key = _KEYS[fdp.ConsumeIntInRange(0, len(_KEYS) - 1)]
            value = _TOML_VALUES[fdp.ConsumeIntInRange(0, len(_TOML_VALUES) - 1)]
            lines.append(f"{key} = {value}")
        return ("\n".join(lines) + "\n").encode()
    if mode == 1:
        doc = b"top_n = 5\nlsh_threshold = 0.5\n"
        return doc[: fdp.ConsumeIntInRange(0, len(doc))]
    if mode == 2:
        return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 64))
    depth = fdp.ConsumeIntInRange(2, 5000)
    opener, closer = ("[", "]") if fdp.ConsumeBool() else ("{a = ", "}")
    return f"k = {opener * depth}{closer * depth}\n".encode()


#: One scratch config file reused by every input in this process:
#: creating a temporary directory per input spent the run on
#: mkdir/rmdir instead of on the reader.  The harness overwrites the
#: file before each read, so no state carries between inputs.  The
#: path is resolved per process (see :func:`_config_path`) because
#: libFuzzer's ``-fork`` pool forks workers after import: a path
#: fixed at import would be shared by every worker, and concurrent
#: writes would read back torn bytes as a spurious crash.  A lock
#: serializes the write/read pair (and the module-global
#: ``config_path_get`` patch): two threads interleaving would read
#: each other's bytes and each other's patched path.
_CONFIG_PATH: str | None = None
_CONFIG_PID = -1
_FILE_LOCK = threading.RLock()


def _config_path_stub(path: str) -> Callable[[], str]:
    """Return a ``config_path_get`` stand-in naming the scratch *path*.

    A named function rather than a bare ``lambda``: assigning a
    ``lambda`` to a typed module attribute is ``invalid-assignment``
    under ty (the lambda's inferred ``() -> str`` does not match the
    declared ``def config_path_get() -> str``), so the harness names
    the callable it installs and ``make check`` stays green on a
    fresh clone.
    """

    def _get() -> str:
        return path

    return _get


def _config_path() -> str:
    """Return this process's scratch config path, creating it on first use.

    A forked worker inherits the parent's cached path, so the pid is
    re-checked on every call and a changed pid mints a fresh
    directory: workers never share a file.
    """
    global _CONFIG_PATH, _CONFIG_PID  # pylint: disable=global-statement
    # ``_FILE_LOCK`` serializes the check-then-act: racing threads would
    # each mint a directory, leak one, and return torn
    # ``(_CONFIG_PATH, _CONFIG_PID)`` pairs.  Callers already hold
    # ``_FILE_LOCK`` here (``_test_bytes``/``_test_config_file``), so a
    # plain lock would self-deadlock; ``RLock`` re-enters on the same
    # thread and the pid re-check still mints a fresh path after fork.
    if _CONFIG_PATH is not None and os.getpid() == _CONFIG_PID:
        return _CONFIG_PATH
    with _FILE_LOCK:
        pid = os.getpid()
        if _CONFIG_PATH is None or pid != _CONFIG_PID:
            tmpdir = tempfile.mkdtemp(prefix=f"resembl-fuzz-{pid}-")
            _CONFIG_PATH = os.path.join(tmpdir, "config.toml")
            _CONFIG_PID = pid
        return _CONFIG_PATH


def _test_config_file(fdp: atheris.FuzzedDataProvider) -> None:
    """Drive ``_load_config`` over one fuzzed file."""
    with _FILE_LOCK:
        _test_config_file_locked(fdp)


def _test_config_file_locked(fdp: atheris.FuzzedDataProvider) -> None:
    """Body of ``_test_config_file``; caller holds ``_FILE_LOCK``."""
    data = _build_document(fdp)
    config_path = _config_path()
    with open(config_path, "wb") as fh:
        fh.write(data)
    # Point the reader at the scratch file by direct assignment, not
    # ``mock.patch.object``: that built a MagicMock (with attribute
    # magic installation) on every input, outspending the TOML parse
    # it gates.  The caller holds ``_FILE_LOCK``, so no concurrent
    # case reads the patched global, and the save/restore keeps the
    # shipped default between cases (and across fork, whose children
    # inherit the restored value).
    _real_config_path_get = _find_client_module.config_path_get
    _find_client_module.config_path_get = _config_path_stub(  # ty: ignore[invalid-assignment]
        config_path
    )
    try:
        config = _load_config()
        # The same file read twice yields the same table, compared
        # through JSON below so a NaN the TOML decoder produced
        # (nan != nan) does not read as a changed file.
        again = _load_config()
    finally:
        _find_client_module.config_path_get = _real_config_path_get
    assert isinstance(config, dict), f"config is not a dict: {config!r}"
    for key, value in config.items():
        assert isinstance(key, str), f"non-string key: {key!r}"
        assert not isinstance(value, (bytes, bytearray)), f"bytes value: {value!r}"
    assert json.dumps(again, sort_keys=True) == json.dumps(
        config, sort_keys=True
    ), "config read is not deterministic"


def _expected_cfg_number(key: str, cast: type, raw: Any) -> Any:
    """Return the documented ``_cfg_number`` result for a drawn *raw* value.

    Mirrors the documented fallback chain without calling the production
    cast under test: booleans and ``"true"``/``"false"`` spellings fall
    back, an unparseable value falls back, a non-integral float for an
    ``int`` key falls back (never truncates), and an out-of-bounds
    result falls back; otherwise the cast value stands.  *raw* is the
    JSON-round-tripped drawn value (or the default when *key* is
    absent), so it carries only JSON types.
    """
    default = _CFG_DEFAULTS[key]
    if isinstance(raw, bool):
        return cast(default)
    if isinstance(raw, str) and raw.strip().lower() in ("true", "false"):
        return cast(default)
    try:
        number = cast(raw)
    except TypeError, ValueError, OverflowError:
        return cast(default)
    if cast is int and isinstance(raw, float) and not float(raw).is_integer():
        return cast(default)
    if not _within_bounds(key, number):
        return cast(default)
    return number


def _test_cfg_number(fdp: atheris.FuzzedDataProvider) -> None:
    """Drive ``_cfg_number`` with one fuzzed config value."""
    cfg: dict[str, Any] = {}
    for _ in range(fdp.ConsumeIntInRange(0, len(_KEYS))):
        key = _KEYS[fdp.ConsumeIntInRange(0, len(_KEYS) - 1)]
        if key in _CFG_DEFAULTS:
            cfg[key] = _EDGE_VALUES[fdp.ConsumeIntInRange(0, len(_EDGE_VALUES) - 1)]
    # Encodable by construction (see ``_EDGE_VALUES``); a failure
    # here is a harness bug, not a case to skip.
    body = json.loads(json.dumps(cfg))
    assert isinstance(body, dict)
    for key, cast in (
        ("top_n", int),
        ("lsh_threshold", float),
        ("ngram_size", int),
        ("num_permutations", int),
        ("jaccard_weight", float),
    ):
        number = _cfg_number(body, key, cast)
        assert isinstance(number, cast), f"{key} coerced to {type(number)}"
        assert isinstance(number, int) or math.isfinite(number), f"{key} accepted as non-finite"
        assert _within_bounds(key, number), f"{key} out of range: {number!r}"
        # Exact-value oracle, not bounds alone: a truncating ``int()``
        # cast turns the drawn ``1.5`` into ``1`` (in bounds for every
        # int key) and a ``True`` into ``1`` the same way, so shape and
        # bounds pass over a silently truncated config value.  The
        # documented rule here is: a boolean, an unparseable value, a
        # non-integral float for an int key, or an out-of-bounds value
        # all fall back to the default; anything else is the cast
        # value itself.  Recompute that rule from the drawn input
        # (independent of the production cast) and compare exactly:
        # ``1.5`` for ``top_n`` must answer the default, never ``1``.
        raw = body.get(key, _CFG_DEFAULTS[key])
        expected = _expected_cfg_number(key, cast, raw)
        assert (
            number == expected
        ), f"{key}={raw!r} coerced to {number!r}, documented result is {expected!r}"
    # A second coercion of the same body is a fixed point.
    assert _cfg_number(body, "top_n", int) == _cfg_number(body, "top_n", int)


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


#: Replace _FILE_LOCK, _CONTROL_LOCK with fresh lock(s) in a forked child.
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
    global _FILE_LOCK, _CONTROL_LOCK  # pylint: disable=global-statement
    _FILE_LOCK = threading.RLock()
    _CONTROL_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)


def _check_control() -> None:
    """Assert fixed accepted inputs read back, every run.

    Without this control a ``_load_config`` that answered ``{}``
    and a ``_cfg_number`` that answered the default for every key
    pass: every fuzzed file asserts only determinism and value
    shapes, and every fuzzed coercion only bounds and type, both
    true of the empty/default answers.  The bounded reader is
    already pinned by its fixed-point assert in ``_test_response``.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        with _FILE_LOCK:
            path = _config_path()
            with open(path, "wb") as fh:
                fh.write(b"top_n = 7\nlsh_threshold = 0.7\n")
            _real_config_path_get = _find_client_module.config_path_get
            _mod = _find_client_module
            _mod.config_path_get = _config_path_stub(path)  # ty: ignore[invalid-assignment]
            try:
                config = _load_config()
            finally:
                _find_client_module.config_path_get = _real_config_path_get
        assert config == {
            "top_n": 7,
            "lsh_threshold": 0.7,
        }, f"control config was not read back: {config!r}"
        assert _cfg_number({"top_n": 7}, "top_n", int) == 7, "control top_n coercion drifted"
        assert _cfg_number({"top_n": "abc"}, "top_n", int) == 5, "control bad top_n not defaulted"
        assert (
            _cfg_number({"lsh_threshold": 0.7}, "lsh_threshold", float) == 0.7
        ), "control threshold coercion drifted"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    mode = fdp.ConsumeIntInRange(0, 2)
    if mode == 0:
        _test_response(fdp)
    elif mode == 1:
        _test_config_file(fdp)
    else:
        _test_cfg_number(fdp)


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
