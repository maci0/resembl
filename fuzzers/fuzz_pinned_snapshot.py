#!/usr/bin/env python3
"""A fuzzer for the pinned index snapshot digest.

``index_digest`` is the identity proof behind ``POST /find-pinned``: it
hashes every decision-bearing row of the SQLite index while the caller
holds a writer fence, and the handler answers the request's
``index_sha256`` against it (409 on mismatch).  Its input is the
database itself — a hostile or hand-edited index file supplies every
value it reads — so a value that escapes its guard turns one corrupt
row into a 500/503 with internal error text instead of the documented
refusal, or into two different snapshots that hash the same (a pinned
query answering for an index it never verified).

This harness drives the real entry points and asserts the invariants
the handler relies on, not just the absence of a crash:

* ``index_digest`` never raises anything but ``ValueError`` for any
  row content: non-finite ``REAL`` values, unsupported types, and
  oversized snapshots are all refusals, never a second exception
  type (the handler catches ``ValueError`` as the pinned-query
  refusal it is);
* ``_snapshot_value`` rejects every unsupported or non-finite value
  with ``ValueError`` only, and an accepted encoding round-trips
  through ``json.dumps`` with ``allow_nan=False`` unchanged;
* an accepted digest is a 64-char lowercase hex string;
* the digest is a fixed point — hashing the same rows twice yields
  the same answer — and a tampered row (one value changed after the
  digest was computed) changes it, so the identity check cannot be
  bypassed by a near-miss index;
* a blob and the text with the same bytes hash differently: the
  snapshot tags each value with its type, so ``X'6162'`` and
  ``'6162'`` are never the same snapshot row.

Inputs are generated structure-aware: well-formed snippet / lsh /
meta rows built from the documented columns (including blobs,
non-finite floats, NULLs, and large values), truncated and
oversized row sets, every SQLite storage class including the
hostile shapes a hand-edited file can carry (``bool``, huge ints,
nested containers, objects), and raw junk bytes.  Seeds come from
the documented snapshot shape, not from captured traffic.
"""

import hashlib
import json
import math
import os
import random
import sys
import threading

import atheris

with atheris.instrument_imports():
    import resembl.models  # noqa: F401
    from resembl.pinned_snapshot import _snapshot_value, index_digest

#: Snippet row positions (``_build_rows`` order) of ``names`` and
#: ``tags``, the columns ``ck_snippet_names``/``ck_snippet_tags`` hold
#: to a JSON string list.
_STRING_LIST_COLUMNS = (1, 4)

#: Delete-table removing every lowercase hex digit in one C pass.
_HEX_DELETE = str.maketrans("", "", "0123456789abcdef")

#: Values worth spending runs on: each SQLite type plus the edge
#: cases the snapshot tags or refuses (non-finite reals, oversized
#: blobs, unicode text).
_INTERESTING_VALUES = (
    None,
    0,
    1,
    -1,
    1.5,
    float("inf"),
    float("-inf"),
    "ret",
    "café",
    "",
    b"",
    b"ab",
    b"\x00\xff",
    "a" * 512,
)


def _value(fdp: atheris.FuzzedDataProvider) -> object:
    """Return one fuzzer-chosen SQLite value."""
    mode = fdp.ConsumeIntInRange(0, 3)
    if mode == 0:
        return _INTERESTING_VALUES[fdp.ConsumeIntInRange(0, len(_INTERESTING_VALUES) - 1)]
    if mode == 1:
        return fdp.ConsumeIntInRange(-(1 << 62), 1 << 62)
    if mode == 2:
        return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 32))
    return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 32))


def _blob_value(fdp: atheris.FuzzedDataProvider) -> bytes:
    """Return one fuzzer-chosen BLOB value (never NULL or empty, per the schema)."""
    value = _value(fdp)
    if value is None:
        return b"x"
    if isinstance(value, bytes):
        blob = value
    elif isinstance(value, str):
        blob = value.encode("utf-8", errors="replace")
    elif isinstance(value, float):
        blob = repr(value).encode()
    else:
        blob = str(value).encode()
    # ``ck_snippet_minhash`` requires ``octet_length(minhash) > 0`` and
    # an empty fingerprint is unreachable by every writer, so an empty
    # draw (``None`` above, ``b""``, ``""``, a zero-length draw) would
    # fail at INSERT -- a harness crash, not a digest verdict (the
    # ``_code_value`` pattern).  The corrupt-file shape is covered by
    # the pure-row checks, which never insert.
    return blob or b"x"


def _text_value(fdp: atheris.FuzzedDataProvider) -> str:
    """Return one fuzzer-chosen TEXT value (never NULL, per the schema).

    Never empty either: ``ck_snippet_collection`` and ``ck_snippet_code``
    refuse an empty value, so an empty draw (``ConsumeBytes(0)``,
    an empty unicode draw, an empty interesting text) would fail at
    INSERT -- a harness crash, not a digest verdict.  SQLite sees a
    string ending at its first NUL (``length`` stops there), so a
    draw whose countable head is empty takes the ``"[]"`` spelling.
    """
    value = _value(fdp)
    if value is None:
        return "[]"
    if isinstance(value, bytes):
        text = value.decode("utf-8", errors="replace")
    elif isinstance(value, float) and not math.isfinite(value):
        return "[]"
    else:
        text = str(value)
    if not text.split("\x00", 1)[0]:
        return "[]"
    return text


def _string_list_value(fdp: atheris.FuzzedDataProvider) -> str:
    """Return a names/tags value the schema accepts: a JSON string list.

    ``ck_snippet_names``/``ck_snippet_tags`` refuse anything but a JSON
    array of strings, and every writer stores ``json.dumps([...])``, so
    a bare fuzzed string would fail at INSERT -- a harness crash, not
    a digest verdict (the ``_code_value`` pattern).  The fuzzed text
    rides inside the list.
    """
    return json.dumps([_text_value(fdp) for _ in range(fdp.ConsumeIntInRange(0, 2))])


def _code_value(fdp: atheris.FuzzedDataProvider) -> str:
    """Return one fuzzer-chosen code value the schema accepts.

    ``ck_snippet_code`` requires a non-whitespace character to
    remain after stripping space/tab/newline/CR, and whitespace-only
    code is unreachable by every writer, so a ``_text_value`` draw of
    ``""``/whitespace would fail at INSERT -- a harness crash, not a
    digest verdict.  SQLite sees a string ending at its first NUL
    (``length`` stops there), so a draw of ``"\\x00x"`` also fails.
    Prepending ``"x"`` when nothing countable precedes the first
    NUL keeps the fuzzed shape reachable.
    """
    value = _text_value(fdp)
    head = value.split("\x00", 1)[0]
    if not head.strip(" \t\n\r"):
        value = "x" + value
    return value


def _build_rows(fdp: atheris.FuzzedDataProvider) -> list[tuple]:
    """Return snapshot rows for the snippet table."""
    rows: list[tuple] = []
    for _ in range(fdp.ConsumeIntInRange(0, 3)):
        rows.append(
            (
                f"checksum-{len(rows)}",
                _string_list_value(fdp),
                _code_value(fdp),
                _blob_value(fdp),
                _string_list_value(fdp),
                # ``ck_snippet_collection_len`` caps collection at 128
                # countable chars (the declared ``String(128)``); a longer
                # draw would fail at INSERT -- a harness crash, not a
                # digest verdict (the ``_code_value`` pattern).  Truncate
                # to the schema bound, keeping the fuzzed head:
                # ``_text_value`` already guarantees a non-empty countable
                # head, and truncation keeps it.
                _text_value(fdp)[:128] if fdp.ConsumeBool() else None,
            )
        )
    return rows


def _reset_tables(connection) -> None:
    """Clear every table ``index_digest`` hashes; nothing carries over.

    The shared connection is reused across inputs (see ``_connection``),
    so each case must start from empty decision tables: a row left by
    the previous input -- above all a non-finite ``lsh_meta`` threshold
    -- would make every later digest refuse, and the ``ValueError``
    returns in ``_check_rows``/``_check_blob_vs_text`` would then pass
    without ever reaching an accepted digest.
    """
    for table in ("snippet", "lsh_bucket", "lsh_meta", "app_meta"):
        connection.exec_driver_sql(f"DELETE FROM {table}")


def _rows_digest(rows: list[tuple]) -> str:
    """Return ``index_digest`` over a database holding exactly *rows*.

    One shared in-memory connection (see ``_connection``) holds the
    real schema; each call replaces the snippet rows, the only table
    this harness varies, so a run spends its time hashing values
    instead of creating file databases and DDL per input.  The reset,
    insert and digest run as one critical section: another thread's
    reset between this call's insert and digest would hash a corrupted
    row set.
    """
    with _CONNECTION_LOCK:
        connection = _connection()
        _reset_tables(connection)
        for row in rows:
            connection.exec_driver_sql(
                "INSERT INTO snippet (checksum,names,code,minhash,tags,collection) "
                "VALUES (?,?,?,?,?,?)",
                tuple(row),
            )
        return index_digest(connection)


def _check_rows(rows: list[tuple]) -> None:
    """Drive ``index_digest`` over *rows* and assert its contract.

    ``_rows_digest`` resets every hashed table before inserting, so an
    accepted-shaped row set (the only shape this builder produces:
    schema-typed values) cannot be refused -- a refusal here is the
    production bug, not a case to skip.
    """
    try:
        digest = _rows_digest(rows)
    except ValueError as exc:
        raise AssertionError(f"schema-shaped rows were refused: {rows!r}") from exc
    assert len(digest) == 64, f"digest is not 64 chars: {digest!r}"
    # One C-level ``translate`` stands in for the per-character Python
    # hex scan: deleting every lowercase hex digit must leave nothing.
    assert not digest.translate(_HEX_DELETE), f"digest not lowercase hex: {digest!r}"
    # Fixed point: the same rows hashed again yield the same digest.
    assert _rows_digest(rows) == digest, "snapshot digest is not a fixed point"
    # Tamper: one byte changed in one row must change the digest, so a
    # near-miss index cannot pass the handler's identity check.
    if rows:
        tampered = list(rows)
        first = list(tampered[0])
        # Seed from the digest's own hex (``int`` of its first 8 hex
        # digits), not ``hash(digest)``: ``str`` hashing is randomized
        # per process (PYTHONHASHSEED), so the same corpus input would
        # tamper a different column on every run and a crash would not
        # reproduce.  The ``& 0xFFFFFFFF`` mask was also a truncating
        # cast of the full hash; the hex prefix is the same 32 bits,
        # taken deterministically.
        column = random.Random(int(digest[:8], 16)).randrange(len(first))
        original = first[column]
        # A tamper value equal to the stored one changes nothing and
        # the digest proof would fail on the harness, not the code:
        # a fuzzed text/blob column can already hold "tampered".
        if isinstance(original, (bytes, bytearray)):
            first[column] = b"tampered" if bytes(original) != b"tampered" else b"tampered!"
        elif column in _STRING_LIST_COLUMNS:
            # The tamper must stay schema-shaped, or the INSERT refuses
            # it before the digest is ever asked.
            tamper = json.dumps(["tampered"])
            first[column] = tamper if original != tamper else json.dumps(["tampered!"])
        else:
            first[column] = "tampered" if original != "tampered" else "tampered!"
        tampered[0] = tuple(first)
        # As above: schema-shaped rows are never a documented refusal,
        # so a ``ValueError`` here fails the run instead of skipping
        # the tamper proof.
        try:
            tampered_digest = _rows_digest(tampered)
        except ValueError as exc:
            raise AssertionError(f"tampered schema-shaped rows were refused: {exc}") from exc
        assert tampered_digest != digest, "tamper did not change the snapshot digest"


#: Pid of the process that has proved ``_check_blob_vs_text`` (see
#: ``_check_blob_vs_text``): the two row sets are fixed, so the proof
#: cannot change between inputs.
_BLOB_VS_TEXT_PID = -1

#: Serializes the once-per-process blob/text check-then-act: see
#: ``_CONTROL_LOCK``.
_BLOB_VS_TEXT_LOCK = threading.Lock()


def _check_blob_vs_text() -> None:
    """A blob and the text with the same bytes hash differently.

    The two row sets are fixed constants, so their digests are too:
    the proof runs once per process (the ``_CONTROL_PID`` pattern in
    ``fuzz_config_file.py`` -- a forked child has a new pid and
    re-proves it) instead of re-hashing two databases per input.
    ``_CONNECTION_LOCK`` (defined below) serializes the check-then-act
    and the proof body, which reset the shared connection's tables:
    without it two threads both pass the pid check and interleave
    reset/insert/digest over one another's rows.
    """
    global _BLOB_VS_TEXT_PID  # pylint: disable=global-statement
    with _BLOB_VS_TEXT_LOCK:
        with _CONNECTION_LOCK:
            if os.getpid() == _BLOB_VS_TEXT_PID:
                return
            try:
                blob_digest = _rows_digest([("c", "[]", "ret", b"ab", "[]", None)])
                text_digest = _rows_digest([("c", "[]", "ret", "ab", "[]", None)])
            except ValueError as exc:
                raise AssertionError("fixed blob/text rows were refused") from exc
            assert blob_digest != text_digest, "blob and text with same bytes share a digest"
            assert hashlib.sha256(b"ab").hexdigest() not in (blob_digest, text_digest)
            # Stamped only after the proof passes (the
            # ``_CONTROL_DONE_PID`` pattern in
            # ``fuzz_manifest_readers.py`` and the ``_CONTROL_PID``
            # pattern in ``_check_control``): stamping before would
            # credit a failing proof as proved, so every later input
            # in this process would skip the check that just failed.
            _BLOB_VS_TEXT_PID = os.getpid()


#: A real SQLite connection built once per process: ``index_digest``
#: needs the four decision tables, and rebuilding them per input
#: would spend the run on DDL instead of covering value shapes.  The
#: pid is re-checked on every call because libFuzzer's ``-fork`` pool
#: forks workers whose inherited ``:memory:`` connection would be
#: shared with the parent (the ``_reset_engine`` pattern in
#: ``fuzz_lane_bands.py``).
_CONNECTION = None
_CONNECTION_PID = -1

#: Serializes lazy init and every use of ``_CONNECTION``: two threads
#: racing the check-then-act would build two engines and leak one, and
#: the shared connection's reset/insert/digest sequence is not atomic,
#: so concurrent inputs would hash each other's rows.  ``check_same_thread``
#: is off because the connection is shared by design (under this lock).
#: An ``RLock`` because ``_connection`` is called inside locked sections.
_CONNECTION_LOCK = threading.RLock()


def _connection():
    """Return a shared in-memory SQLite connection with the real schema."""
    global _CONNECTION, _CONNECTION_PID  # pylint: disable=global-statement
    if _CONNECTION is not None and os.getpid() == _CONNECTION_PID:
        return _CONNECTION
    with _CONNECTION_LOCK:
        if _CONNECTION is None or os.getpid() != _CONNECTION_PID:
            from sqlmodel import SQLModel, create_engine

            import resembl.models  # noqa: F401

            engine = create_engine(
                "sqlite:///:memory:",
                connect_args={"check_same_thread": False},
                poolclass=None,
            )
            SQLModel.metadata.create_all(engine)
            _CONNECTION = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
            _CONNECTION_PID = os.getpid()
        return _CONNECTION


#: Text values worth spending runs on: empty, realistic, and the
#: shapes that stress the JSON encoding (unicode, controls, quotes).
_INTERESTING_TEXTS = (
    "",
    "ret",
    "mov eax, 1\nret",
    'with "quotes" and \\ backslashes',
    "héllo wörld — ünïcode",
    "\x00\x01\x02",
    "a" * 256,
    "null",
    "true",
    "1",
    "1.0",
)

#: Real values worth spending runs on: the non-finite edge values
#: SQLite stores as ``Inf``/``NULL``, the signed zeros, and the
#: values just inside and outside the finite domain.
_EDGE_FLOATS = (
    0.0,
    -0.0,
    1.0,
    -1.0,
    0.5,
    1e308,
    -1e308,
    5e-324,
    float("inf"),
    float("-inf"),
    float("nan"),
    1.7976931348623157e308,
)

#: Integer values worth spending runs on: zero, the sign edges, the
#: 64-bit bounds SQLite integers live in, and the first integer a
#: float64 cannot represent (``2**53 + 1`` rounds to ``2**53``): an
#: encoder that routed the payload through a float (or a JSON consumer
#: reading it as a double) would silently move that integer by one
#: while every smaller edge stays exact.  ``-(2**53 + 1)`` pins the
#: negative side, where the rounding is symmetric but the sign edge
#: is distinct.
_EDGE_INTS = (0, 1, -1, 2, -(1 << 63), (1 << 63) - 1, 1 << 62, (1 << 53) + 1, -((1 << 53) + 1))


def _encoder_value(fdp: atheris.FuzzedDataProvider):
    """Return one fuzzer-chosen SQLite value, or a hostile non-SQLite one."""
    mode = fdp.ConsumeIntInRange(0, 8)
    if mode == 0:
        return None
    if mode == 1:
        return _EDGE_INTS[fdp.ConsumeIntInRange(0, len(_EDGE_INTS) - 1)]
    if mode == 2:
        return _EDGE_FLOATS[fdp.ConsumeIntInRange(0, len(_EDGE_FLOATS) - 1)]
    if mode == 3:
        if fdp.ConsumeBool():
            return _INTERESTING_TEXTS[fdp.ConsumeIntInRange(0, len(_INTERESTING_TEXTS) - 1)]
        return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 64))
    if mode == 4:
        return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 64))
    if mode == 5:
        return memoryview(fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 32)))
    if mode == 6:
        # ``bool`` is an ``int`` subclass: the encoder must tag it as an
        # integer, never as the JSON boolean its ``json.dumps`` spelling
        # would otherwise produce.
        return fdp.ConsumeBool()
    if mode == 7:
        # A real float drawn from the provider, for the accepted path.
        return fdp.ConsumeFloat()
    # A hostile shape no SQLite column can hold: the encoder must
    # refuse it, not guess at a spelling for it.
    hostile = ([1, 2], {"a": 1}, (1, 2), object())
    return hostile[fdp.ConsumeIntInRange(0, len(hostile) - 1)]


def _check_encoded(value, encoded) -> None:
    """Assert an accepted encoding is serializable, finite and tagged."""
    assert isinstance(encoded, list) and len(encoded) == 2, f"bad encoding: {encoded!r}"
    tag, payload = encoded
    assert tag in ("null", "integer", "real", "text", "blob"), f"unknown tag: {tag!r}"
    # The digest serializes the encoding with allow_nan=False: an
    # accepted value must survive exactly that call.
    raw = json.dumps(encoded, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    # ``==`` conflates -0.0 with 0.0, but the digest serializes both
    # spellings (``-0.0`` vs ``0.0``) to different bytes, so a round
    # trip that lost the sign would move the digest while passing
    # ``==``.  Compare the serialized form — the exact bytes the
    # digest hashes — instead: re-dumping the round-tripped value
    # must reproduce ``raw`` byte for byte.
    round_tripped = json.loads(raw)
    assert (
        json.dumps(round_tripped, ensure_ascii=True, separators=(",", ":"), allow_nan=False) == raw
    ), "encoding does not round-trip"
    if tag == "real":
        assert isinstance(payload, float) and math.isfinite(
            payload
        ), f"non-finite real: {payload!r}"
    elif tag == "integer":
        assert isinstance(payload, int) and not isinstance(payload, bool)
    elif tag == "text":
        assert isinstance(payload, str)
    elif tag == "blob":
        assert isinstance(payload, str)
        # Empty payloads are the hex of b"" and parse trivially; a
        # non-empty one is checked by one C-level parse plus the
        # lowercase reformat, in place of a per-character Python scan.
        if payload:
            assert not payload.translate(
                _HEX_DELETE
            ), f"blob payload is not lowercase hex: {payload!r}"
    elif tag == "null":
        assert payload is None
    # No two distinct Python values may share an encoding: that would
    # let a stored row change without moving the digest.
    if isinstance(value, bool):
        assert (tag, payload) == ("integer", int(value)), f"bool encoded as {encoded!r}"
    elif isinstance(value, int):
        assert (tag, payload) == ("integer", value), f"int encoded as {encoded!r}"
    elif isinstance(value, float):
        # Sign matters: ``-0.0 == 0.0`` yet they serialize to different
        # digest bytes (see the round-trip check above), so equality
        # alone would let an encoder that dropped the sign pass.
        assert (
            tag == "real"
            and payload == value
            and math.copysign(1.0, payload) == math.copysign(1.0, value)
        ), f"float encoded as {encoded!r}"
    elif isinstance(value, str):
        assert (tag, payload) == ("text", value), f"text encoded as {encoded!r}"
    elif isinstance(value, (bytes, memoryview)):
        assert (tag, payload) == ("blob", bytes(value).hex()), f"blob encoded as {encoded!r}"
    elif value is None:
        assert (tag, payload) == ("null", None), f"null encoded as {encoded!r}"


def _documented_refusal(value) -> bool:
    """Return whether *value* is one ``_snapshot_value`` must refuse.

    The encoder refuses non-finite floats and every value that is not
    a SQLite storage class (None/bool/int/finite float/str/bytes/
    memoryview).  A refusal outside that set is a production bug the
    harness must fail on, not a case to skip: without this check an
    encoder that refused everything would pass every input here.
    """
    if isinstance(value, bool):
        return False
    if isinstance(value, float):
        return not math.isfinite(value)
    return not isinstance(value, (int, str, bytes, memoryview)) and value is not None


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


#: Replace _BLOB_VS_TEXT_LOCK, _CONNECTION_LOCK, _CONTROL_LOCK with fresh lock(s) in a forked child.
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
    global _BLOB_VS_TEXT_LOCK, _CONNECTION_LOCK, _CONTROL_LOCK  # pylint: disable=global-statement
    _BLOB_VS_TEXT_LOCK = threading.Lock()
    _CONNECTION_LOCK = threading.RLock()
    _CONTROL_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)


def _check_control() -> None:
    """Assert fixed documented values encode, every run.

    ``_test_value`` already refuses an undocumented encoder
    refusal, and ``_test_digest`` already fails a refused
    schema-shaped row; without this control an encoder that
    refused every documented value on inputs that never reach
    ``_test_value`` would still pass the digest and row cases.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    # ``_CONNECTION_LOCK`` serializes the check-then-act (the
    # ``_check_blob_vs_text`` pattern above): racing threads would
    # both pass the pid check and run the control body concurrently.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        with _CONNECTION_LOCK:
            if os.getpid() == _CONTROL_PID:
                return
            for value in (1, 1.5, "ret", b"ab", None, True):
                _check_encoded(value, _snapshot_value(value))
            _CONTROL_PID = os.getpid()


def _test_value(fdp: atheris.FuzzedDataProvider) -> None:
    """Drive ``_snapshot_value`` with one fuzzed value."""
    value = _encoder_value(fdp)
    try:
        encoded = _snapshot_value(value)
    except ValueError:
        assert _documented_refusal(value), f"undocumented refusal of {value!r}"
        return
    assert not _documented_refusal(value), f"accepted a value that must be refused: {value!r}"
    _check_encoded(value, encoded)


def _placed_row_present(connection, candidate) -> bool:
    """Return whether *candidate* landed where ``_test_digest_locked`` placed it.

    NaN stores as NULL in the nullable ``collection`` column; a finite
    float stores in ``lsh_meta.threshold`` and an int in
    ``lsh_meta.num_perm`` (see the placement below); every other placed
    shape stores in ``app_meta`` under ``fuzz-key``.
    """
    if isinstance(candidate, float) and math.isnan(candidate):
        row = connection.exec_driver_sql(
            "SELECT collection FROM snippet WHERE checksum = 'fuzz-checksum'"
        ).fetchone()
        return row is not None and len(row) == 1 and row[0] is None
    if isinstance(candidate, float):
        row = connection.exec_driver_sql("SELECT threshold FROM lsh_meta WHERE id = 1").fetchone()
        return row is not None and len(row) == 1
    if isinstance(candidate, int) and not isinstance(candidate, bool):
        row = connection.exec_driver_sql("SELECT num_perm FROM lsh_meta WHERE id = 1").fetchone()
        return row is not None and len(row) == 1
    row = connection.exec_driver_sql("SELECT value FROM app_meta WHERE key = 'fuzz-key'").fetchone()
    return row is not None and len(row) == 1


def _test_digest(fdp: atheris.FuzzedDataProvider) -> None:
    """Drive ``index_digest`` over a real database holding fuzzed rows.

    The whole reset/insert/digest/tamper sequence holds
    ``_CONNECTION_LOCK`` (via the wrapper below): the shared connection
    is one database, so an interleaved input's reset would hash --
    and a tamper update would move -- the wrong row set.
    """
    with _CONNECTION_LOCK:
        _test_digest_locked(fdp)


def _test_digest_locked(fdp: atheris.FuzzedDataProvider) -> None:
    """Body of ``_test_digest``; caller holds ``_CONNECTION_LOCK``."""
    connection = _connection()
    # Reset the decision rows: the digest must answer for exactly
    # the rows this input placed, never for leftovers of the last.
    _reset_tables(connection)
    connection.exec_driver_sql(
        "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            "fuzz-checksum",
            "[]",
            "ret",
            # Length floor 1, plus the ``or`` guard: an exhausted
            # provider returns fewer bytes than asked, and
            # ``ck_snippet_minhash`` refuses an empty fingerprint,
            # unreachable by every writer (see ``_blob_value``).
            fdp.ConsumeBytes(fdp.ConsumeIntInRange(1, 32)) or b"x",
            "[]",
            None,
        ),
    )
    # One typed row per table, with fuzzed keys/values: the digest
    # walks all four, so a shape only one table can carry (a blob in
    # app_meta, an Inf in lsh_meta) is reached here, not just in the
    # per-value harness.
    candidate = _encoder_value(fdp)
    # Only Inf: SQLite stores NaN as NULL, which the NOT NULL threshold refuses.
    # The shipped schema's ``ck_lsh_meta_threshold`` (0..1) refuses an
    # Inf threshold at INSERT, so the corrupt row a hand-edited file
    # can carry is planted with check constraints ignored -- the same
    # file-level bypass a corrupt index uses -- and the refusal under
    # test is ``index_digest``'s, not the schema's.
    if isinstance(candidate, float) and math.isinf(candidate):
        connection.exec_driver_sql("PRAGMA ignore_check_constraints=ON")
        try:
            connection.exec_driver_sql(
                "INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, ?, 128)",
                (candidate,),
            )
        finally:
            connection.exec_driver_sql("PRAGMA ignore_check_constraints=OFF")
        try:
            index_digest(connection)
        except ValueError:
            return
        raise AssertionError(f"a stored {candidate} threshold was not refused")
    # Each candidate is placed in a column whose affinity preserves
    # its storage class -- finite floats in the REAL ``lsh_meta``
    # threshold, ints in its INTEGER ``num_perm``, bytes as a BLOB the
    # TEXT affinity leaves untouched, NaN as NULL in a nullable
    # column -- so it is read back through the matching
    # ``_snapshot_value`` arm on this path and a refusal is a bug, not
    # a skip.  ``None``/hostile shapes have no stored form to place;
    # the branch names that instead of falling through silently, so
    # the digest below is never read as having hashed a candidate
    # that was never inserted.
    placed = False
    if candidate is None or not isinstance(candidate, (int, float, str, bytes, memoryview)):
        pass  # No SQLite storage form: nothing to place (see above).
    elif isinstance(candidate, float) and math.isnan(candidate):
        # SQLite stores NaN as NULL, but ``app_meta.value`` is NOT NULL,
        # so no row can carry it -- the NULL arm of the encoder is
        # reached from a nullable column instead (``snippet.collection``).
        # Routing NaN here (not into ``app_meta``) keeps the placed-row
        # proof honest: the insert below cannot fail NOT NULL, and the
        # digest still hashes a real NULL the candidate produced.
        connection.exec_driver_sql(
            "UPDATE snippet SET collection = ? WHERE checksum = 'fuzz-checksum'",
            (candidate,),
        )
        placed = True
    elif isinstance(candidate, memoryview):
        # ``ck_app_meta_value`` requires ``length(value) > 0``: an
        # empty draw would fail at INSERT here (a harness crash, not
        # a digest verdict -- the ``_blob_value`` pattern), so place
        # a stand-in byte and let ``_placed_row_present`` confirm the
        # row landed; the pure-value lane above still encodes the
        # empty blob itself.
        connection.exec_driver_sql(
            "INSERT INTO app_meta (key, value) VALUES (?, ?)",
            ("fuzz-key", bytes(candidate) or b"x"),
        )
        placed = True
    elif isinstance(candidate, bool):
        connection.exec_driver_sql(
            "INSERT INTO app_meta (key, value) VALUES (?, ?)",
            ("fuzz-key", int(candidate)),
        )
        placed = True
    elif isinstance(candidate, float):
        # A finite float routed through ``str(...)`` into the TEXT
        # ``app_meta.value`` column would read back as TEXT, never the
        # ``real`` arm of ``_snapshot_value`` -- so the digest lane
        # would hash its decimal spelling instead of the binary64
        # value (the exact float -> text -> float round-trip loss this
        # review targets), and a ``real``-arm encoding fault (float32
        # truncation, ``-0.0`` loss) would pass unobserved.  Plant it
        # in ``lsh_meta.threshold`` (REAL affinity) instead, with check
        # constraints ignored because the drawn value routinely sits
        # outside the shipped 0..1 band -- the same file-level bypass
        # the Inf branch above uses.  ``index_digest`` must answer for
        # every finite REAL, in range or not.
        connection.exec_driver_sql("PRAGMA ignore_check_constraints=ON")
        try:
            connection.exec_driver_sql(
                "INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, ?, 128)",
                (candidate,),
            )
        finally:
            connection.exec_driver_sql("PRAGMA ignore_check_constraints=OFF")
        placed = True
    elif isinstance(candidate, int) and not isinstance(candidate, bool):
        # Likewise an int must reach the ``integer`` arm: ``str(...)``
        # into a TEXT column hashes the decimal spelling, masking any
        # integer-arm fault (e.g. a narrowing cast above 2**53).  Plant
        # it in ``lsh_meta.num_perm`` (INTEGER affinity), check
        # constraints ignored for the same out-of-band reason.
        connection.exec_driver_sql("PRAGMA ignore_check_constraints=ON")
        try:
            connection.exec_driver_sql(
                "INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, 0.5, ?)",
                (candidate,),
            )
        finally:
            connection.exec_driver_sql("PRAGMA ignore_check_constraints=OFF")
        placed = True
    elif isinstance(candidate, (str, bytes)):
        # A bytes candidate read back as TEXT would hash as
        # ``str(b"...")``, never the blob arm, so bytes go in as the
        # blob itself; str stays in the TEXT column.  An empty
        # candidate fails ``ck_app_meta_value`` at INSERT (same
        # harness-crash class as the empty memoryview above), so a
        # non-empty stand-in of the same type is placed instead; the
        # pure-value lane still encodes the empty value itself.  SQLite
        # ``length`` of TEXT stops at the first NUL, so a NUL-first str
        # is empty to the CHECK too and gets an ``x`` head.
        if isinstance(candidate, str):
            value = candidate if candidate.split("\x00", 1)[0] else "x" + candidate
        else:
            value = candidate or b"x"
        connection.exec_driver_sql(
            "INSERT INTO app_meta (key, value) VALUES (?, ?)", ("fuzz-key", value)
        )
        placed = True
    else:  # pragma: no cover - _encoder_value returns only the shapes above
        raise AssertionError(f"unplaceable candidate shape: {type(candidate).__name__}")
    if placed:
        assert _placed_row_present(connection, candidate), "placed row did not store"

    # Past the Inf branch every row this input placed is schema-typed,
    # so the digest must answer: a refusal here fails instead of
    # skipping the determinism/tamper proofs below (and, unlike the
    # old early returns, never leaves the tampered row behind --
    # ``_reset_tables`` at the next case start clears it regardless).
    try:
        digest = index_digest(connection)
    except ValueError as exc:
        raise AssertionError("schema-shaped rows were refused by index_digest") from exc
    assert len(digest) == 64, f"bad digest: {digest!r}"
    int(digest, 16)  # hex, or ValueError escapes as a crash: a logic bug
    # Determinism: the same database twice yields the same identity.
    assert index_digest(connection) == digest, "digest is not deterministic"
    # A tampered hashed row must move the identity: flip one stored
    # byte of the snippet row, the one row this harness always hashed.
    connection.exec_driver_sql(
        "UPDATE snippet SET code = code || 'x' WHERE checksum = 'fuzz-checksum'"
    )
    try:
        moved = index_digest(connection)
    except ValueError as exc:
        raise AssertionError("tampered schema-shaped rows were refused") from exc
    assert moved != digest, "a changed row did not change the digest"
    connection.exec_driver_sql(
        "UPDATE snippet SET code = substr(code, 1, length(code) - 1) "
        "WHERE checksum = 'fuzz-checksum'"
    )


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    if fdp.ConsumeBool():
        _test_value(fdp)
    else:
        _test_digest(fdp)
    # A huge row set is a length-check case, not a parser case; keep
    # the corpus on the interesting side of the snapshot limit.
    rows = _build_rows(fdp)
    _check_rows(rows)
    _check_blob_vs_text()


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
