#!/usr/bin/env python3
"""A fuzzer for the stored snippet-name readers.

The ``names`` column of a snippet row is a JSON-encoded string list that
a hostile ``merge`` source or a hand-edited database file supplies
verbatim. The shared string-list decoder used by ``Snippet.name_list``,
``Snippet.get_by_name`` and ``core.snippet_search_by_name`` must refuse
malformed values without rewriting them. Direct property reads refuse bad
metadata so mutations cannot overwrite it; read-only lookups skip corrupt rows.

The harness drives the three real readers over one in-memory database
with structure-aware inputs and asserts the invariants the callers
rely on, not just the absence of a crash:

* lookup and search never raise for any stored text: a missing, malformed,
  deeply nested, non-list, or list-of-non-strings value is the row's
  fault, not a crash;
* a value that *is* read back is a list of ``str`` that survives a
  ``json.dumps``/``json.loads`` round trip unchanged, so rendering it
  cannot lose a name;
* reading the same row twice yields the same answer, so a flaky read
  cannot flip a lookup between hit and miss;
* the search probe and the name lookup agree: in a row spelled the way
  resembl writes names (``json.dumps`` of NFC, stripped names), each name
  the reader accepts is found by ``get_by_name`` and by the name search.
  Other spellings are only read: the lookup's ``LIKE`` probe reproduces
  the writer's spelling, so it cannot find them.

Inputs are generated structure-aware: realistic JSON string lists
drawn from the committed corpus shapes (realistic alias names,
unicode, whitespace, NFC/NFD spellings), hostile shapes (non-list
documents, lists with non-string entries, truncated documents,
deeply nested arrays and objects, surrogate escapes, duplicate
entries), and raw junk bytes.  Seeds come from the documented column
shape, not from captured traffic.  No snippet value the fuzzer draws
is ever written to a file outside a temporary directory the harness
owns and deletes.
"""

import json
import os
import sys
import threading

import atheris

with atheris.instrument_imports():
    from sqlmodel import Session, SQLModel

    from resembl.core import snippet_search_by_name
    from resembl.models import Snippet, name_normalize

#: One in-memory database reused by every input: creating a file
#: database and its schema per input spent the run on DDL instead
#: of on the readers.  ``test_one_input`` deletes the row it
#: inserted, so the next input starts empty.  The pid is re-checked
#: on every call because libFuzzer's ``-fork`` pool forks workers
#: whose inherited ``:memory:`` connection would be shared with the
#: parent (the ``_reset_engine`` pattern in ``fuzz_lane_bands.py``).
_ENGINE = None
_ENGINE_PID = -1

#: Serializes lazy init and every session over ``_ENGINE``: racing
#: threads would each build an engine on the same ``:memory:`` URL
#: (distinct databases, one leaked), and two interleaved cases would
#: delete/insert/read each other's single ``fuzz-checksum`` row.  The
#: engine uses a ``StaticPool`` (one shared connection) so every
#: session sees the same in-memory database; the lock is what makes
#: sharing that connection across threads safe.
_ENGINE_LOCK = threading.Lock()

#: Realistic alias spellings worth spending runs on.
_INTERESTING_NAMES = (
    "ret",
    "mov eax, 1",
    "a" * 64,
    "café",
    "cafe\u0301",
    "\uff21\uff22\uff23",
    "",
    "  ",
    "\x00\x01",
    "héllo wörld",
    "bad\ud800",
    "a/b",
    "a\\b",
    '"quoted"',
)

#: JSON documents that are not a string list, plus near-misses.
_NON_LIST_DOCUMENTS = (
    "null",
    "123",
    '"just a string"',
    "true",
    '{"a": 1}',
    '{"names": ["ret"]}',
    "[1, 2, 3]",
    "[null]",
    "[true, false]",
    '[["nested"]]',
    '[{"a": "b"}]',
    "",
    "   ",
    "not json",
    '["unterminated',
    '["a",]',
    '["a"] trailing',
    "[]extra",
)


def _build_document(fdp: atheris.FuzzedDataProvider) -> str:
    """Return one stored ``names`` value built from *fdp*."""
    mode = fdp.ConsumeIntInRange(0, 4)
    if mode == 0:
        # A well-formed string list: realistic names, maybe hostile ones.
        names = [
            _INTERESTING_NAMES[fdp.ConsumeIntInRange(0, len(_INTERESTING_NAMES) - 1)]
            for _ in range(fdp.ConsumeIntInRange(0, 4))
        ]
        return json.dumps(names)
    if mode == 1:
        # A non-list document or a list with the wrong element types.
        return _NON_LIST_DOCUMENTS[fdp.ConsumeIntInRange(0, len(_NON_LIST_DOCUMENTS) - 1)]
    if mode == 2:
        # Deeply nested: the decoder recurses once per level.
        depth = fdp.ConsumeIntInRange(2, 5000)
        opener, closer = ("[", "]") if fdp.ConsumeBool() else ('{"a":', "}")
        return f"{opener * depth}{closer * depth}"
    if mode == 3:
        # A JSON string built from raw unicode, surrogates included.
        text = fdp.ConsumeUnicode(fdp.ConsumeIntInRange(0, 32))
        return json.dumps([text])
    # Raw junk bytes that decode as UTF-8 with replacement where they can.
    raw = fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 64))
    return raw.decode("utf-8", errors="replace")


def _check_snippet_names(stored: str) -> list[str]:
    """Assert the three readers hold their contracts for one stored value."""
    snippet = Snippet(checksum="fuzz-checksum", code="ret", names=stored, minhash=b"", tags="[]")
    try:
        names = snippet.name_list
    except ValueError:
        try:
            document = json.loads(stored)
        except ValueError, RecursionError:
            return []
        assert not isinstance(document, list) or any(not isinstance(name, str) for name in document)
        return []
    assert isinstance(names, list), f"name_list returned non-list: {names!r}"
    assert all(isinstance(item, str) for item in names), f"non-string name: {names!r}"
    # Persistence round trip: what the reader read must survive the
    # write back into the column.
    assert json.loads(json.dumps(names)) == names, "accepted list does not round-trip"
    # Fixed point: the same stored bytes read twice.
    assert snippet.name_list == names, "name_list is not a fixed point"
    return names


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


#: Replace _ENGINE_LOCK, _CONTROL_LOCK with fresh lock(s) in a forked child.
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
    global _ENGINE_LOCK, _CONTROL_LOCK  # pylint: disable=global-statement
    _ENGINE_LOCK = threading.Lock()
    _CONTROL_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)


def _check_control() -> None:
    """Assert fixed well-formed rows read back, every run.

    Most fuzzed documents are malformed and take the refusal return
    in ``_check_snippet_names`` (``[]``), so without this control a
    decoder that refused every value would pass here:
    ``_check_snippet_names`` returns ``[]`` on refusal and the
    database asserts are then conditional on the stored spelling
    matching the (empty) accepted names, while a reader that
    refused every row -- or accepted only ``[]`` -- would pass on
    those inputs alone while ``get_by_name``/search never reached
    an accepted row.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        control = Snippet(
            checksum="fuzz-checksum", code="ret", names='["ret"]', minhash=b"", tags="[]"
        )
        try:
            decoded = control.name_list
        except ValueError as exc:
            raise AssertionError("control name list was refused") from exc
        assert decoded == ["ret"], "control name list drifted"
        stored = json.dumps(["ret"])
        assert _check_snippet_names(stored) == [
            "ret"
        ], "control name_list refused a well-formed row"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    stored = _build_document(fdp)
    names = _check_snippet_names(stored)

    # The database readers share the same stored value; the reused
    # in-memory database keeps them off the operator's real database
    # (see ``_ENGINE``).  The lock covers init and the whole
    # delete/insert/check/delete case: the single shared row is the
    # case's fixture, and an interleaved case would replace it
    # mid-check.
    global _ENGINE, _ENGINE_PID  # pylint: disable=global-statement
    with _ENGINE_LOCK:
        if _ENGINE is None or os.getpid() != _ENGINE_PID:
            # ``create_db_engine``'s SQLite pool is a singleton-thread
            # pool: each thread would get its own empty ``:memory:``
            # database (no tables -- the ``no such table`` failure).
            # A ``StaticPool`` hands every session the one shared
            # connection; the lock above serializes its use.
            from sqlalchemy.pool import StaticPool
            from sqlmodel import create_engine as _create_engine

            _ENGINE = _create_engine(
                "sqlite:///:memory:",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            SQLModel.metadata.create_all(_ENGINE)
            _ENGINE_PID = os.getpid()
        _run_stored_case(fdp, stored, names)


def _run_stored_case(fdp, stored: str, names: list[str]) -> None:
    """Run one stored-row case; caller holds ``_ENGINE_LOCK``.

    An empty ``stored`` document never reaches the readers: the
    schema's ``ck_snippet_names`` requires ``length(names) > 0``, so
    inserting it fails at the harness's own INSERT -- a crash, not a
    reader verdict.  Every writer spells a name list as JSON (``"[]"``
    at minimum), so an empty draw takes that spelling here; the
    readers still see every non-empty hostile document verbatim.
    """
    if not stored:
        stored = "[]"
        names = []
    # ``ck_snippet_names`` (``length(names) > 0``) refuses a NUL-first
    # spelling too: SQLite ``length`` stops at the first NUL, so
    # ``"\x00..."`` is empty to the constraint, and no writer stores
    # one.  The pure reader lane above already covered that shape.
    if stored.split("\x00", 1)[0] == "":
        return
    with Session(_ENGINE) as session:
        # Drop the previous input's row, if any: the reused database
        # must hold exactly this input's row.  The row is removed
        # again in ``finally`` below, so an assert failure mid-case
        # cannot leave it behind for the next input's searches.
        previous = session.get(Snippet, "fuzz-checksum")
        if previous is not None:
            session.delete(previous)
            session.commit()
        # ``ck_snippet_names`` refuses any document but a JSON string
        # list, and these readers exist for rows that got past it (a
        # hand-edited file, a database from before the CHECK): place the
        # row the way such a file holds it, CHECKs off for this INSERT.
        session.connection().exec_driver_sql("PRAGMA ignore_check_constraints=ON")
        try:
            session.add(
                Snippet(
                    checksum="fuzz-checksum",
                    code="ret",
                    names=stored,
                    minhash=b"fuzz",
                    tags="[]",
                )
            )
            session.commit()
        finally:
            session.connection().exec_driver_sql("PRAGMA ignore_check_constraints=OFF")
        try:
            _check_stored_row(session, fdp, stored, names)
        finally:
            row = session.get(Snippet, "fuzz-checksum")
            if row is not None:
                session.delete(row)
                session.commit()


def _check_stored_row(
    session, fdp: atheris.FuzzedDataProvider, stored: str, names: list[str]
) -> None:
    """Assert the per-row searches hold for the stored row in *session*.

    ``get_by_name`` must not raise for the stored value, and the name
    search must not raise either: both decode the column per
    candidate and per row, respectively.
    """
    probe = fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 16))
    found = Snippet.get_by_name(session, probe)
    assert found is None or isinstance(found, Snippet), f"get_by_name returned {found!r}"
    hits = snippet_search_by_name(session, probe, limit=5)
    assert isinstance(hits, list), f"name search returned non-list: {hits!r}"
    # A second read of the same row through the search agrees.
    assert (
        snippet_search_by_name(session, probe, limit=5) == hits
    ), "name search is not a fixed point"
    if stored == json.dumps(names) and all(n == name_normalize(n) for n in names):
        for name in names:
            found = Snippet.get_by_name(session, name)
            assert found is not None, f"get_by_name missed stored name {name!r}"
            hits = snippet_search_by_name(session, name, limit=5)
            assert [s.checksum for s in hits] == [
                "fuzz-checksum"
            ], f"name search missed stored name {name!r}"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
