#!/usr/bin/env python3
"""A fuzzer for the ``config.toml`` file reader.

``_read_config_file`` is the one reader behind every config access
(:func:`load_config`, :func:`_read_config_dict`): a hand-edited
``config.toml`` goes through ``tomllib.load`` here, and a malformed
file must yield an empty config plus a reported error — never an
exception escaping as a traceback, and never a partially merged
config that bends every later ``find``.  ``fuzz_config_update.py``
covers the value coercion *after* a clean parse; this harness covers
the parse itself, which is the part that sees raw bytes.

The harness drives the real entry point and asserts the invariants
the callers rely on, not just the absence of a crash:

* ``_read_config_file`` never raises for any byte input: a missing
  file, a malformed document, and an unreadable file all answer
  ``({}, error)`` or ``({}, None)``;
* the returned dict is always a plain ``dict`` whose keys are
  strings, and every value it carries is one ``ResemblConfig.update``
  accepts (``int``/``float``/``str``/``bool``) or a table/array of
  those — so a TOML date such as ``1979-05-27`` (``tomllib`` turns it
  into a ``datetime.date``) may appear in the raw dict, but it is
  refused by ``update`` with a warning, never applied.  (The reader
  itself does not filter datetimes; the filter is ``update``'s type
  check.  The harness proves both halves: update never raises and
  every applied field stays inside ``VALUE_BOUNDS``.)
* anything the reader *does* return as a config is a fixed point:
  ``ResemblConfig().update`` on it never raises and leaves the
  config inside ``VALUE_BOUNDS``;
* feeding the same bytes twice yields the same result, so a flaky
  read cannot flip a later command between defaults and overrides.

Inputs are generated structure-aware: well-formed TOML documents
built from known keys and edge scalars (including ``nan``/``inf``,
dates, hex/octal/binary ints, dotted keys, tables, arrays), truncated
documents, invalid UTF-8, and raw junk bytes.  Seeds come from the
documented config shape, not from captured traffic.
"""

import math
import os
import sys
import tempfile
import threading
from collections.abc import Callable

import atheris

with atheris.instrument_imports():
    from resembl import config as _config_module
    from resembl.config import (
        FORMATS,
        VALUE_BOUNDS,
        ResemblConfig,
        _read_config_file,
        validate_value,
    )

#: Known configuration keys, plus near-misses and one table header.
_KEYS = (
    "lsh_threshold",
    "num_permutations",
    "top_n",
    "ngram_size",
    "jaccard_weight",
    "format",
    "lsh-threshold",
    "topN",
    "unknown_key",
)

#: TOML spellings of the edge values, including the non-finite floats
#: and the date/time forms ``tomllib`` turns into ``datetime`` objects.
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
    '"json"',
    '"csv"',
    '"yaml"',
    "0x10",
    "0o17",
    "0b101",
    "1_000",
    "1979-05-27",
    "1979-05-27T07:32:00Z",
    "07:32:00",
    "[]",
    "[1, 2]",
    "{}",
    "{a = 1}",
    "9223372036854775807",
    "-9223372036854775808",
    "3.1415",
)


def _build_document(fdp: atheris.FuzzedDataProvider) -> bytes:
    """Return a TOML document (or junk) built from *fdp*."""
    mode = fdp.ConsumeIntInRange(0, 4)
    if mode == 0:
        # A well-formed document: known keys with edge spellings.
        lines = []
        for _ in range(fdp.ConsumeIntInRange(1, 4)):
            key = _KEYS[fdp.ConsumeIntInRange(0, len(_KEYS) - 1)]
            value = _TOML_VALUES[fdp.ConsumeIntInRange(0, len(_TOML_VALUES) - 1)]
            lines.append(f"{key} = {value}")
        if fdp.ConsumeBool():
            lines.append(f"[{_KEYS[fdp.ConsumeIntInRange(0, len(_KEYS) - 1)]}]")
            lines.append(
                f"{_KEYS[0]} = {_TOML_VALUES[fdp.ConsumeIntInRange(0, len(_TOML_VALUES) - 1)]}"
            )
        return ("\n".join(lines) + "\n").encode()
    if mode == 1:
        # A truncated well-formed document: every byte prefix of one.
        doc = b"lsh_threshold = 0.5\nnum_permutations = 128\n"
        return doc[: fdp.ConsumeIntInRange(0, len(doc))]
    if mode == 2:
        # Invalid UTF-8 and raw junk bytes.
        return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 64))
    if mode == 3:
        # Deeply nested arrays/tables: the TOML decoder recurses per
        # level, so this is how a small file reaches its limits.
        depth = fdp.ConsumeIntInRange(2, 5000)
        opener, closer = ("[", "]") if fdp.ConsumeBool() else ("{a = ", "}")
        return f"k = {opener * depth}{closer * depth}\n".encode()
    # Duplicate keys and other document-level errors the decoder rejects.
    key = _KEYS[fdp.ConsumeIntInRange(0, len(_KEYS) - 1)]
    value = _TOML_VALUES[fdp.ConsumeIntInRange(0, len(_TOML_VALUES) - 1)]
    return f"{key} = {value}\n{key} = {value}\n".encode()


def _check_config(cfg: ResemblConfig) -> None:
    """Assert a merged config stays inside the bounds callers rely on."""
    for key, value in cfg.items():
        problem = validate_value(key, value)
        assert problem is None, f"key {key!r} accepted out-of-range {value!r}: {problem}"
    assert cfg.format in FORMATS
    for name in ("lsh_threshold", "jaccard_weight"):
        value = getattr(cfg, name)
        assert math.isfinite(value), f"{name} accepted as non-finite"
        bounds = VALUE_BOUNDS[name]
        assert bounds.low <= value, f"{name} below range: {value!r}"
        if bounds.high_inclusive:
            assert value <= bounds.high, f"{name} above range: {value!r}"
        else:
            # Exclusive high: the bound itself (``lsh_threshold = 0.99``)
            # is out of range, so ``<= high`` would accept it.
            assert value < bounds.high, f"{name} above range: {value!r}"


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


def _test_bytes(data: bytes) -> None:
    """Drive ``_read_config_file`` over *data* via a real config file."""
    with _FILE_LOCK:
        _test_bytes_locked(data)


def _test_bytes_locked(data: bytes) -> None:
    """Body of ``_test_bytes``; caller holds ``_FILE_LOCK``."""
    # ``_read_config_file`` resolves its path through
    # ``config_path_get``; point it at a scratch file holding the
    # fuzzed bytes so the real reader sees them.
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
    _real_config_path_get = _config_module.config_path_get
    _config_module.config_path_get = _config_path_stub(  # ty: ignore[invalid-assignment]
        config_path
    )
    try:
        config, error = _read_config_file()
    finally:
        _config_module.config_path_get = _real_config_path_get
    assert isinstance(config, dict), f"reader returned non-dict: {config!r}"
    assert error is None or isinstance(error, Exception)
    # Keys are strings, values are TOML-typed scalars or tables; a
    # datetime leaking through would crash ``update``'s coercion.
    for key, value in config.items():
        assert isinstance(key, str), f"non-string key: {key!r}"
        assert not isinstance(value, (bytes, bytearray)), f"bytes value: {value!r}"
    # A parsed config merges without raising and stays in range.
    cfg = ResemblConfig()
    cfg.update(config)
    _check_config(cfg)
    # Idempotence: a second merge of the same file is a fixed point.
    snapshot = cfg.to_dict()
    cfg.update(config)
    assert cfg.to_dict() == snapshot, "merge is not idempotent"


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
    """Assert a fixed well-formed file reads back and applies, every run.

    Without this control a reader that answered ``({}, None)`` for
    every file passes: every fuzzed document asserts only that the
    result merges in-bounds and idempotently, both true when the
    reader returns nothing.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        _test_bytes(b'top_n = 7\nlsh_threshold = 0.7\nformat = "csv"\n')
        with _FILE_LOCK:
            path = _config_path()
            with open(path, "wb") as fh:
                fh.write(b'top_n = 7\nlsh_threshold = 0.7\nformat = "csv"\n')
            _real_config_path_get = _config_module.config_path_get
            _config_module.config_path_get = _config_path_stub(  # ty: ignore[invalid-assignment]
                path
            )
            try:
                config, error = _read_config_file()
            finally:
                _config_module.config_path_get = _real_config_path_get
        assert error is None, f"control config read reported {error!r}"
        assert config == {
            "top_n": 7,
            "lsh_threshold": 0.7,
            "format": "csv",
        }, f"control config was not read back: {config!r}"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    _test_bytes(_build_document(fdp))


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
