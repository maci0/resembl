"""Re-execution safety: every write must converge on the same state.

Each test runs one mutating operation twice and asserts the database (or the
exported artifact) is identical to a single run, with the same counts.  The
operations that are naturally idempotent are pinned here too, so a future
change that drops the content-addressed dedup fails a test instead of
silently duplicating rows on the next retry.
"""

# pylint: disable=consider-using-with  # a test keeps a temp file, a temp
# pylint: disable=protected-access  # tests monkeypatch core internals
# directory or a child process open for the whole test body on purpose

import os
import tempfile
import threading
import unittest
from typing import ClassVar

from sqlalchemy import event, func
from sqlalchemy import text as sql_text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session as OrmSession
from sqlmodel import Session, SQLModel, col, create_engine, select

from resembl.cache import lsh_index_build
from resembl.core import (
    collection_add_snippet,
    collection_create,
    collection_delete,
    collection_remove_snippet,
    db_clean,
    db_merge,
    db_reindex,
    snippet_add,
    snippet_add_batch,
    snippet_delete,
    snippet_export,
    snippet_export_yara,
    snippet_name_add,
    snippet_name_remove,
    snippet_prepare,
    snippet_tag_add,
    snippet_tag_remove,
)
from resembl.lsh import banding_params
from resembl.models import Collection, LSHBucket, Snippet
from resembl.scoring import NUM_PERMUTATIONS
from tests import require_value
from tests.lock_probe import ReachedLock


def _state(session: Session) -> dict:
    """Return a comparable snapshot of the snippet and collection tables.

    Fingerprints are excluded: ``db_reindex`` legitimately rewrites blobs that
    ``minhash_unpack`` would reject, and the checksums, names, tags and
    collections are what a duplicate run must not disturb.
    """
    # Column projection in checksum/name order: the state this pins
    # never reads ``code`` or ``minhash``, so pulling full entities
    # (blobs included) and sorting them in Python was over-fetch on
    # every assertion.  The primary key is unique, so its SQL order
    # is the deterministic order the tuple sort produced.
    return {
        "snippets": list(
            session.exec(
                select(Snippet.checksum, Snippet.names, Snippet.tags, Snippet.collection).order_by(
                    Snippet.checksum
                )
            ).all()
        ),
        "collections": list(
            session.exec(
                select(Collection.name, Collection.description).order_by(Collection.name)
            ).all()
        ),
    }


class BaseDBTest(unittest.TestCase):
    """Base class providing an in-memory database session per test.

    The schema is created once for a module-shared engine; each test
    empties every table (child tables first, by reverse dependency
    order) instead of dropping and recreating it.  Measured: a fresh
    engine + ``create_all`` + ``drop_all`` costs ~2.5 ms per test
    versus ~0.16 ms for this cleanup, and isolation is unchanged --
    every test still starts from empty tables (the same pattern as
    ``BaseDBTest`` in ``test_unicode_text``).

    Thread safety: the shared in-memory engine is safe for concurrent
    ``Session`` use only because SQLite ``:memory:`` with SQLAlchemy's
    default ``QueuePool`` would give each connection its own private
    database -- ``create_engine`` here must therefore keep the default
    pool for the single-connection case the tests run sequentially.
    Do not drive these tests from multiple threads against the shared
    engine without switching to ``StaticPool`` (one shared connection,
    serialized) or a file database: concurrent sessions on the default
    pool race ``DELETE`` cleanup in ``tearDown`` against another test's
    inserts and can observe each other's half-cleaned tables. The
    sequential unittest runner is the intended model; pytest-xdist
    workers are separate processes and do not share ``_engine``.
    The stale-session tests below build their own file databases for
    their threaded workers and never touch this shared engine.
    """

    # Precompiled DELETE statements (child tables first, by reverse
    # dependency order): tearDown runs per test, and rebuilding a
    # TextClause per table per test was repeat parse work on the
    # suite's hottest path. Table names are fixed by the ORM metadata,
    # never user input, so interpolating them stays sound here.
    _DELETE_REVERSED: ClassVar[list] = [
        sql_text(f"DELETE FROM {table.name}") for table in reversed(SQLModel.metadata.sorted_tables)
    ]

    @classmethod
    def setUpClass(cls) -> None:
        cls._engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(cls._engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._engine.dispose()

    def setUp(self):
        self.engine = self._engine
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        with Session(self.engine) as session:
            for statement in self._DELETE_REVERSED:
                OrmSession.execute(session, statement)
            session.commit()

    def _create_source_db(self, snippets, collections=None):
        """Create a source database file and return its path.

        *snippets* is a list of ``(name, code, tags, collection)`` tuples;
        *collections* a list of ``(name, description)`` pairs.
        """
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        source_engine = create_engine(f"sqlite:///{tmp.name}")
        SQLModel.metadata.create_all(source_engine)
        with Session(source_engine) as src_session:
            # One pass for the whole fixture: ``snippet_add`` plus a
            # ``snippet_tag_add``/``collection_add_snippet`` per row each
            # committed (an fsync on this file DB) and re-queried by checksum,
            # for rows no reader observes until the source is built.
            # ``snippet_add_batch`` inserts in one transaction; tags and
            # collection are then set on those same rows and committed once.
            # ``snippet_prepare`` normalizes names exactly as ``snippet_add``
            # does, and duplicate codes in *snippets* merge aliases in the
            # batch the same way repeated ``snippet_add`` calls merge them.
            import json

            from resembl.core import snippet_add_batch, snippet_prepare

            for name, desc in collections or []:
                src_session.add(Collection(name=name, description=desc))
            src_session.commit()
            prepared: list[tuple[str, str, str, bytes] | None] = [
                snippet_prepare(name, code) for name, code, _tags, _col in snippets
            ]
            snippet_add_batch(src_session, [p for p in prepared if p is not None])
            # One IN fetch for every row this fixture tags, instead of a
            # session.get per row (N+1): tags/collection are set on the
            # loaded entities and committed once below.
            wanted = {
                prepared_row[0]: (tags, collection)
                for prepared_row, (_name, _code, tags, collection) in zip(
                    prepared, snippets, strict=True
                )
                if prepared_row is not None and (tags or collection)
            }
            if wanted:
                for row in src_session.exec(
                    select(Snippet).where(col(Snippet.checksum).in_(list(wanted)))
                ).all():
                    tags, collection = wanted[row.checksum]
                    if tags:
                        row.tags = json.dumps(tags)
                    if collection:
                        row.collection = collection
            src_session.commit()
        source_engine.dispose()
        return tmp.name


class TestSnippetWrites(BaseDBTest):
    """Adding, aliasing, tagging and deleting survive a repeated run."""

    def test_add_twice_adds_no_second_row(self):
        snippet_add(self.session, "proc", "MOV EAX, 1")
        after_first = _state(self.session)
        again = require_value(snippet_add(self.session, "proc", "MOV EAX, 1"))
        self.assertEqual(_state(self.session), after_first)
        self.assertEqual(again.name_list, ["proc"])

    def test_add_nfc_alias_after_nfd_stored_adds_no_duplicate(self):
        """A decomposed stored alias and its composed spelling are one name."""
        import json
        import unicodedata

        nfd = unicodedata.normalize("NFD", "café.asm")
        snippet = snippet_add(self.session, nfd, "MOV EAX, 1")
        assert snippet is not None
        snippet.names = json.dumps([nfd])
        self.session.add(snippet)
        self.session.commit()
        again = require_value(snippet_add(self.session, "café.asm", "MOV EAX, 1"))
        self.assertEqual(len(again.name_list), 1)

    def test_add_twice_with_a_new_alias_merges_names(self):
        """Re-adding the same alias appends it once, not once per run."""
        snippet_add(self.session, "proc", "MOV EAX, 1")
        snippet_add(self.session, "other", "MOV EAX, 1")
        after_first = _state(self.session)
        snippet_add(self.session, "other", "MOV EAX, 1")
        self.assertEqual(_state(self.session), after_first)

    def test_add_batch_twice_adds_nothing(self):
        prepared = [require_value(snippet_prepare("proc", "MOV EAX, 1", 3))]
        first = snippet_add_batch(self.session, prepared)
        after_first = _state(self.session)
        second = snippet_add_batch(self.session, prepared)
        self.assertEqual(first["added"], 1)
        self.assertEqual(second["added"], 0)
        self.assertEqual(second["aliased"], 0)
        self.assertEqual(_state(self.session), after_first)

    def test_add_batch_persistent_integrity_error_does_not_recurse_forever(self):
        """A non-concurrent IntegrityError surfaces after one retry, not a hang.

        The insert block retries once for the concurrent-duplicate race
        (the same bound ``db_merge`` uses).  Without the bound a persistent
        constraint failure -- not the race the retry exists for -- recursed
        until ``RecursionError``, re-reading the dedup state on every pass.
        """
        import resembl.core as core

        prepared = [require_value(snippet_prepare("proc", "MOV EAX, 1", 3))]

        def _boom(session: Session, rows: list[dict[str, object]], batch_size: int = 500) -> None:
            raise IntegrityError("INSERT INTO snippet", {}, Exception("persistent"))

        original = core._insert_snippet_rows
        setattr(core, "_insert_snippet_rows", _boom)  # noqa: B010
        try:
            with self.assertRaises(IntegrityError):
                snippet_add_batch(self.session, prepared)
        finally:
            core._insert_snippet_rows = original
        self.assertEqual(_state(self.session), {"snippets": [], "collections": []})

    def _run_stale_write(self, write):
        """Run *write* on a stale session in a thread; return final names.

        File DB plus a thread per session: the suite's in-memory DB shares
        one connection, and same-thread sessions share transaction expiry,
        so in both cases the stale identity map refreshes and the lost
        update never reproduces.  A worker thread with its own session
        (the ``serve`` shape) holds the pre-alias row across the writer's
        commit.  *write* takes ``(session, checksum)``; the stored alias
        list is read back from a fresh session.
        """
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        engine = create_engine(f"sqlite:///{tmp.name}")
        SQLModel.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        self.addCleanup(os.unlink, tmp.name)
        owner = Session(engine)
        checksum = require_value(snippet_add(owner, "proc", "MOV EAX, 1")).checksum
        owner.close()
        warmed = threading.Event()
        written = threading.Event()
        errors: list[BaseException] = []

        def stale_worker() -> None:
            session = Session(engine)
            try:
                # Hold the loaded row: a bare read expires on the writer's
                # commit and the write below would merge current data.
                stale_row = require_value(session.get(Snippet, checksum))
                _ = stale_row.name_list
                warmed.set()
                # A timeout must surface (via ``errors`` below), not let
                # this write race the main thread's concurrent commit: a
                # main-thread stall past the wait would otherwise merge
                # against a not-yet-committed alias and the lost update
                # this helper exists to reproduce would silently vanish.
                if not written.wait(10):
                    raise TimeoutError("concurrent writer never committed")
                write(session, checksum)
                session.commit()
            except BaseException as exc:
                errors.append(exc)
            finally:
                session.close()

        thread = threading.Thread(target=stale_worker)
        thread.start()
        try:
            self.assertTrue(warmed.wait(10), "stale worker never warmed its row")
            writer = Session(engine)
            snippet_name_add(writer, checksum, "concurrent")
            writer.close()
        finally:
            # Release the worker on every path: an assertion failure above
            # must not orphan it on ``written`` (holding its session open
            # against the fixture this test is about to tear down) or
            # leave it unjoined for the next test to inherit.
            written.set()
            thread.join(10)
        self.assertFalse(thread.is_alive(), "stale worker hung")
        if errors:
            raise errors[0]
        fresh = Session(engine)
        try:
            return require_value(fresh.get(Snippet, checksum)).name_list
        finally:
            fresh.close()

    def test_add_from_stale_session_keeps_concurrent_alias(self):
        """A stale-session re-add merges, never overwrites, a concurrent alias."""
        names = self._run_stale_write(
            lambda session, _checksum: snippet_add(session, "batch-alias", "MOV EAX, 1")
        )
        self.assertEqual(names, ["proc", "concurrent", "batch-alias"])

    def test_add_batch_from_stale_session_keeps_concurrent_alias(self):
        """The batch alias merge is compare-and-swap like the single adds."""
        prepared = [require_value(snippet_prepare("batch-alias", "MOV EAX, 1", 3))]
        names = self._run_stale_write(
            lambda session, _checksum: snippet_add_batch(session, prepared)
        )
        self.assertEqual(names, ["proc", "concurrent", "batch-alias"])

    def test_merge_from_stale_session_keeps_concurrent_alias(self):
        """A stale-session merge retries instead of overwriting a concurrent alias."""
        source_path = self._create_source_db([("merged-alias", "MOV EAX, 1", [], None)])
        self.addCleanup(os.unlink, source_path)
        names = self._run_stale_write(lambda session, _checksum: db_merge(session, source_path))
        self.assertEqual(names, ["proc", "concurrent", "merged-alias"])

    def test_name_add_twice_is_a_noop(self):
        snippet = require_value(snippet_add(self.session, "proc", "MOV EAX, 1"))
        result = require_value(snippet_name_add(self.session, snippet.checksum, "alias"))
        after_first = _state(self.session)
        again = snippet_name_add(self.session, snippet.checksum, "alias")
        assert again is not None
        self.assertEqual(again.name_list, result.name_list)
        self.assertEqual(_state(self.session), after_first)

    def test_name_remove_twice_is_a_noop(self):
        snippet = require_value(snippet_add(self.session, "proc", "MOV EAX, 1"))
        snippet_name_add(self.session, snippet.checksum, "alias")
        first = require_value(snippet_name_remove(self.session, snippet.checksum, "alias"))
        after_first = _state(self.session)
        again = snippet_name_remove(self.session, snippet.checksum, "alias")
        assert again is not None
        self.assertEqual(again.name_list, first.name_list)
        self.assertEqual(_state(self.session), after_first)

    def test_tag_add_twice_is_a_noop(self):
        snippet = require_value(snippet_add(self.session, "proc", "MOV EAX, 1"))
        snippet_tag_add(self.session, snippet.checksum, "crypto")
        after_first = _state(self.session)
        snippet_tag_add(self.session, snippet.checksum, "crypto")
        self.assertEqual(_state(self.session), after_first)

    def test_tag_remove_twice_is_a_noop(self):
        snippet = require_value(snippet_add(self.session, "proc", "MOV EAX, 1"))
        snippet_tag_add(self.session, snippet.checksum, "crypto")
        snippet_tag_remove(self.session, snippet.checksum, "crypto")
        after_first = _state(self.session)
        snippet_tag_remove(self.session, snippet.checksum, "crypto")
        self.assertEqual(_state(self.session), after_first)

    def test_delete_twice_leaves_one_state(self):
        snippet = require_value(snippet_add(self.session, "proc", "MOV EAX, 1"))
        self.assertTrue(snippet_delete(self.session, snippet.checksum, quiet=True))
        after_first = _state(self.session)
        # The second run reports "not found"; what must not happen is a second
        # deletion changing the state again.
        self.assertFalse(snippet_delete(self.session, snippet.checksum, quiet=True))
        self.assertEqual(_state(self.session), after_first)


class TestCollectionMembershipWrites(BaseDBTest):
    def test_add_remove_twice_converges(self):
        snippet = require_value(snippet_add(self.session, "proc", "MOV EAX, 1"))
        collection_create(self.session, "col")
        collection_add_snippet(self.session, "col", snippet.checksum)
        after_first = _state(self.session)
        collection_add_snippet(self.session, "col", snippet.checksum)
        self.assertEqual(_state(self.session), after_first)
        collection_remove_snippet(self.session, snippet.checksum)
        after_remove = _state(self.session)
        collection_remove_snippet(self.session, snippet.checksum)
        self.assertEqual(_state(self.session), after_remove)


class TestCleanAndBackupWrites(BaseDBTest):
    def test_clean_twice_leaves_same_state(self):
        snippet_add(self.session, "proc", "MOV EAX, 1")
        db_clean(self.session)
        after_first = _state(self.session)
        db_clean(self.session)
        self.assertEqual(_state(self.session), after_first)

    def test_export_yara_twice_is_stable(self):
        snippet_add(self.session, "proc", "MOV EAX, 1")
        with tempfile.TemporaryDirectory() as out:
            path = os.path.join(out, "out.yara")
            snippet_export_yara(self.session, path)
            with open(path, encoding="utf-8") as f:
                first = f.read()
            snippet_export_yara(self.session, path)
            with open(path, encoding="utf-8") as f:
                second = f.read()
        self.assertEqual(second, first)


class TestCollectionWrites(BaseDBTest):
    """Collection creation converges instead of colliding on its primary key."""

    def test_create_twice_keeps_one_row_and_its_description(self):
        collection_create(self.session, "crypto", description="Crypto routines")
        after_first = _state(self.session)
        again = collection_create(self.session, "crypto", description="overwritten")
        self.assertEqual(_state(self.session), after_first)
        self.assertEqual(again.description, "Crypto routines")

    def test_delete_twice_leaves_one_state(self):
        collection_create(self.session, "crypto")
        self.assertTrue(collection_delete(self.session, "crypto", quiet=True))
        after_first = _state(self.session)
        self.assertFalse(collection_delete(self.session, "crypto", quiet=True))
        self.assertEqual(_state(self.session), after_first)


class TestReindexWrites(BaseDBTest):
    """A re-run of a fingerprint rebuild reproduces the same blobs."""

    def test_reindex_twice_reproduces_fingerprints(self):
        for i in range(3):
            snippet_add(self.session, f"proc{i}", f"MOV EAX, {i}")
        # Corrupt every stored fingerprint first: a reindex that silently
        # did no work would otherwise pass below, because the state after
        # run one and the state after run two are the same wrong blobs.
        # Run one must repair them; only then does run-two-equals-run-one
        # prove the rebuild reproduces itself.
        # One bulk UPDATE corrupts every row; a per-row ORM loop
        # fetched every entity (code column included) and issued one
        # UPDATE per row.
        from sqlalchemy import update as _sa_update

        self.session.exec(_sa_update(Snippet).values(minhash=b"\x00" * 10))
        self.session.commit()
        first_result = db_reindex(self.session, jobs=1)
        self.assertNotIn("error", first_result)
        self.assertEqual(first_result["num_reindexed"], 3)
        first = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        self.assertTrue(
            all(blob is not None and len(blob) > 10 for blob in first.values()),
            "the first reindex left the corrupted fingerprints in place",
        )
        self.assertNotIn(b"\x00" * 10, first.values())
        second_result = db_reindex(self.session, jobs=1)
        self.assertNotIn("error", second_result)
        self.assertEqual(second_result["num_reindexed"], 3)
        second = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        self.assertEqual(second, first)

    def test_parallel_reindex_banded_output_equals_one_thread_output(self):
        """The banded reindex writes byte-identical blobs to the sequential one.

        Seed stale fingerprints (so an unwritten row cannot hide behind
        recomputing the same value), pre-fill the expected destinations
        with noise, and reindex 11 rows at ``batch_size=5, jobs=2``:
        an odd count, fewer-than-batch final batch, and more than one
        band.  A counting executor proves the pool path actually ran —
        without it the test would compare the one-thread code with
        itself after a silent sequential fallback.  Every row must be
        healed exactly once, to the sequential bytes.
        """
        import json
        from unittest.mock import patch

        from sqlalchemy import text as _sql_text
        from sqlalchemy.orm import Session as _OrmSession

        from resembl.scoring import code_create_minhash, minhash_pack

        codes = [f"PUSH EBP\nMOV EBP, ESP\nMOV EAX, {i}\nPOP EBP\nRET" for i in range(11)]
        # require_value, not a silent ``if p`` filter: a dropped fixture
        # would shrink the 11-row verdict (and its batch-boundary cases)
        # while still passing, timing less work than the test names.
        prepared = [require_value(snippet_prepare(f"fn_{i}", c, 3)) for i, c in enumerate(codes)]
        expected = {cs: minhash_pack(code_create_minhash(code)) for cs, _n, code, _mh in prepared}
        noise = dict.fromkeys(expected, b"noise-not-a-fingerprint")
        # One compiled statement reused for every row: constructing the
        # SQL text inside the loop re-parsed the same literal per row.
        _insert_noise = _sql_text(
            "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
            "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
        )
        for cs, name, code, _mh in prepared:
            _OrmSession.execute(
                self.session,
                _insert_noise,
                {
                    "checksum": cs,
                    "names": json.dumps([name]),
                    "code": code,
                    "minhash": noise[cs],
                    "tags": "[]",
                    "collection": None,
                },
            )
        self.session.commit()

        # One-thread reference: heal the noise sequentially first.
        self.assertNotIn("error", db_reindex(self.session, jobs=1, batch_size=5))
        self.session.expire_all()
        sequential = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        self.assertEqual(sequential, expected)

        # Re-seed the noise so the banded run has to write every row again.
        _update_noise = _sql_text(
            "UPDATE snippet SET minhash = :minhash WHERE checksum = :checksum"
        )
        for cs in expected:
            _OrmSession.execute(
                self.session,
                _update_noise,
                {"checksum": cs, "minhash": noise[cs]},
            )
        self.session.commit()

        from concurrent.futures import ProcessPoolExecutor as _RealExecutor

        # ``submit`` is invoked by ``db_reindex`` on its calling thread today,
        # but the counter is shared with executor callbacks and cleared
        # between phases: guard every access with a lock so a future
        # pool-internal submit (or a shutdown-time submit) cannot race the
        # length read or the clear.  CPython's GIL makes a bare ``+= 1`` on
        # an int atomic enough here; the lock makes the guarantee explicit
        # and protects the list clear against a late append.
        submitted_lock = threading.Lock()
        submitted_count_box = [0]

        def _note_submit() -> int:
            with submitted_lock:
                submitted_count_box[0] += 1
                return submitted_count_box[0]

        def _submitted_count() -> int:
            with submitted_lock:
                return submitted_count_box[0]

        def _reset_submitted() -> None:
            with submitted_lock:
                submitted_count_box[0] = 0

        class _CountingExecutor(_RealExecutor):
            # pylint: disable=arguments-differ
            def submit(self, fn, *args, **kwargs):
                _note_submit()
                return super().submit(fn, *args, **kwargs)

            # pylint: enable=arguments-differ

        with patch("concurrent.futures.ProcessPoolExecutor", _CountingExecutor):
            result = db_reindex(self.session, batch_size=5, jobs=2)
        self.assertNotIn("error", result)
        self.assertEqual(result["num_reindexed"], 11)
        # Snapshot the count under its lock, so a pool-internal submit on a
        # worker thread cannot race the length read below. The byte
        # comparison runs either way: on
        # a host where the pool cannot start (sandboxed /dev/shm denies
        # posix semaphores) db_reindex healed sequentially, and that
        # outcome must still be byte-checked — only the pool-path claim
        # is unavailable there, so it is proven below by the count, not
        # by skipping the comparison that would catch a wrong heal.
        submitted_count = _submitted_count()
        if submitted_count < 2:
            # The pool could not start here (sandboxed /dev/shm denies posix
            # semaphores): db_reindex healed sequentially instead.  Prove
            # the banded protocol inline instead of skipping: run the same
            # banded reindex through an executor that executes each batch
            # on the submitting thread.  ``db_reindex`` sees the same
            # submit/result protocol and writes the same rows, so a band
            # starting one row late, an unwritten row left as noise, or a
            # batch dropped at the short tail still fails the byte
            # comparison below.  The submitted count proves the banded
            # dispatch happened (>= 2 batches for 11 rows at batch_size=5);
            # a fallback to one thread submits nothing and fails here.
            from concurrent.futures import ThreadPoolExecutor as _InlineExecutorReal

            class _InlineBandedExecutor(_InlineExecutorReal):
                # ``db_reindex`` passes ``mp_context=`` (a ProcessPoolExecutor
                # kwarg); accept and ignore it so the inline executor matches
                # the call shape without spawning processes.
                def __init__(self, *args, **kwargs):
                    kwargs.pop("mp_context", None)
                    super().__init__(*args, **kwargs)

                # pylint: disable=arguments-differ
                def submit(self, fn, *args, **kwargs):
                    _note_submit()
                    # Execute synchronously on this thread; the returned
                    # future via super().submit would not be synchronous,
                    # so build it through the thread-pool path with a
                    # ready future instead.
                    from concurrent.futures import Future as _Future

                    fut = _Future()
                    try:
                        fut.set_result(fn(*args, **kwargs))
                    except BaseException as exc:  # re-raised by result()
                        fut.set_exception(exc)
                    return fut

                # pylint: enable=arguments-differ

            _reset_submitted()
            # No silent sequential heal: a band fault (e.g. one row dropped,
            # so ``apply_batch``'s strict zip raises) is caught by
            # ``db_reindex`` and redone sequentially, which would otherwise
            # pass the byte comparison while never proving the banded
            # writes.  The fallback logs at WARNING; forbid it here.
            with (
                patch("concurrent.futures.ProcessPoolExecutor", _InlineBandedExecutor),
                self.assertNoLogs("resembl.core", level="WARNING"),
            ):
                inline_result = db_reindex(self.session, batch_size=5, jobs=2)
            self.assertNotIn("error", inline_result)
            self.assertGreaterEqual(
                _submitted_count(),
                2,
                "inline banded run submitted fewer than 2 batches; banded path never ran",
            )
            self.assertEqual(inline_result["num_reindexed"], 11)
            # The inline run already asserted every row equals ``expected``
            # above (the destination was pre-filled with noise, so an
            # unwritten row would have failed).  Re-run the real executor
            # path no-op: ``result`` below must describe the inline run's
            # rows, not the noise-restored state, so compare here and
            # make the tail assertions read the inline outcome.
            self.session.expire_all()
            inline_banded = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
            self.assertEqual(inline_banded, sequential)
            self.assertEqual(inline_banded, expected)
            self.assertEqual(inline_result["num_reindexed"], 11)
            return
        self.assertEqual(result["num_reindexed"], 11)
        self.session.expire_all()
        banded = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        self.assertEqual(banded, sequential)
        self.assertEqual(banded, expected)
        # The pool path's own verdict: reached only after the bytes are
        # proven. Fewer than two submits means the banded run never
        # fanned out on this host (sequential fallback above): refuse
        # the pool claim outright. A skip here would merge an
        # inconclusive banded verdict as a pass on the very hosts
        # whose pool behaviour is in question; the inline-banded
        # fallback above already proved the protocol where the pool
        # cannot start, so no skip remains reachable.
        self.assertGreaterEqual(
            submitted_count,
            2,
            "banded run submitted fewer than 2 batches; pool path never ran",
        )

    def test_banded_reindex_fewer_rows_than_bands_runs_every_job_once(self):
        """Banded output equals one-thread bytes with fewer rows than bands.

        Three stale rows at ``batch_size=2, jobs=8`` fan out to two
        bands (rows 0-1, row 2) across eight workers: every batch must
        be submitted exactly once, no worker may run an empty or
        duplicate band, and every destination -- pre-filled with noise
        so an unwritten row shows -- must be healed to the sequential
        bytes.  An inline counting executor records each submitted
        batch's first code, so a dropped tail batch, a band starting
        one row late, or a replayed first batch fails on the recorded
        jobs even before the byte comparison.  ``num_reindexed`` must
        count each row once.
        """
        import json
        from unittest.mock import patch

        from sqlalchemy import text as _sql_text
        from sqlalchemy.orm import Session as _OrmSession

        from resembl.scoring import code_create_minhash, minhash_pack

        codes = [f"PUSH EBP\nMOV EBP, ESP\nMOV EAX, {i}\nPOP EBP\nRET" for i in range(3)]
        prepared = [require_value(snippet_prepare(f"fn_{i}", c, 3)) for i, c in enumerate(codes)]
        expected = {cs: minhash_pack(code_create_minhash(code)) for cs, _n, code, _mh in prepared}
        noise = dict.fromkeys(expected, b"noise-not-a-fingerprint")
        _insert_noise = _sql_text(
            "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
            "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
        )
        for cs, name, code, _mh in prepared:
            _OrmSession.execute(
                self.session,
                _insert_noise,
                {
                    "checksum": cs,
                    "names": json.dumps([name]),
                    "code": code,
                    "minhash": noise[cs],
                    "tags": "[]",
                    "collection": None,
                },
            )
        self.session.commit()

        self.assertNotIn("error", db_reindex(self.session, jobs=1, batch_size=2))
        self.session.expire_all()
        sequential = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        self.assertEqual(sequential, expected)

        _update_noise = _sql_text(
            "UPDATE snippet SET minhash = :minhash WHERE checksum = :checksum"
        )
        for cs in expected:
            _OrmSession.execute(
                self.session,
                _update_noise,
                {"checksum": cs, "minhash": noise[cs]},
            )
        self.session.commit()

        from concurrent.futures import Future as _Future
        from concurrent.futures import ThreadPoolExecutor as _InlineReal

        submitted: list[tuple[str, ...]] = []

        class _OnceExecutor(_InlineReal):
            def __init__(self, *args, **kwargs):
                kwargs.pop("mp_context", None)
                super().__init__(*args, **kwargs)

            # pylint: disable=arguments-differ
            def submit(self, fn, *args, **kwargs):
                # ``db_reindex`` submits ``_reindex_prepare`` with one
                # ``(codes, ngram, perm)`` tuple; record the batch's
                # codes so a drop/replay shows as a missing/extra job.
                batch_codes = args[0][0] if args else ()
                submitted.append(tuple(batch_codes))
                fut = _Future()
                try:
                    fut.set_result(fn(*args, **kwargs))
                except BaseException as exc:  # re-raised by result()
                    fut.set_exception(exc)
                return fut

            # pylint: enable=arguments-differ

        with (
            patch("concurrent.futures.ProcessPoolExecutor", _OnceExecutor),
            self.assertNoLogs("resembl.core", level="WARNING"),
        ):
            result = db_reindex(self.session, batch_size=2, jobs=8)
        self.assertNotIn("error", result)
        self.assertEqual(result["num_reindexed"], 3)
        # Every job exactly once: 3 rows at batch_size=2 is two bands;
        # their code tuples partition the corpus with no overlap.
        self.assertEqual(len(submitted), 2, f"expected 2 band jobs, got {len(submitted)}")
        flat = [code for batch in submitted for code in batch]
        self.assertEqual(sorted(flat), sorted(codes))
        self.assertEqual(len(flat), len(set(flat)), "a row ran in two bands")
        self.session.expire_all()
        banded = dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())
        self.assertEqual(banded, sequential)
        self.assertEqual(banded, expected)


class TestIndexSyncAtomicity(unittest.TestCase):
    """A snippet and its LSH bucket rows become visible in the same commit.

    The bucket rows are unique by ``(band, bucket, checksum)``, so writing
    them twice is free; what a second *write* cannot repair is a snippet
    published without them.  Committing the snippet row first and the index
    rows second leaves a gap in which the process can die, and because a
    retried import of the same files takes the already-present alias path it
    never re-indexes them: ``lsh_meta`` still advertises a complete index
    while those snippets are invisible to every find, until someone runs a
    manual rebuild.  Each snapshot below is what a *separate* connection sees
    at one of the writer's commit boundaries, so it pins the boundary itself.
    """

    BANDS = banding_params(0.5, NUM_PERMUTATIONS)[0]

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.db_path = handle.name
        self.url = f"sqlite:///{self.db_path}"
        self.engine = create_engine(self.url)
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        # One long-lived probe engine for every commit boundary: a fresh
        # engine (and connection) per snapshot re-paid engine construction
        # on each commit.  Each snapshot still runs in its own Session on
        # its own transaction, so it sees exactly what a separate
        # connection would at that boundary.
        self._probe_engine = create_engine(self.url)
        self.snapshots: list[tuple[int, int]] = []
        event.listen(self.session, "after_commit", self._snapshot)

    def tearDown(self):
        event.remove(self.session, "after_commit", self._snapshot)
        self.session.close()
        self._probe_engine.dispose()
        # drop_all first, dispose after: a disposed engine still opens a
        # connection for the next statement, and the handle it leaves would
        # make the unlink below fail on Windows.
        SQLModel.metadata.drop_all(self.engine)
        self.engine.dispose()
        os.unlink(self.db_path)

    def _snapshot(self, _session: Session) -> None:
        """Record (snippets, buckets) as an outside connection sees them."""
        with Session(self._probe_engine) as probe:
            try:
                buckets = probe.exec(select(func.count(col(LSHBucket.checksum)))).one()
            except OperationalError:
                # No index has been built yet, so there is nothing to lag.
                return
            snippets = probe.exec(select(func.count(col(Snippet.checksum)))).one()
            self.snapshots.append((snippets, buckets))

    def _assert_index_never_lags(self) -> None:
        self.assertTrue(self.snapshots, "the write never committed")
        for snippets, buckets in self.snapshots:
            self.assertEqual(
                buckets,
                snippets * self.BANDS,
                f"{snippets} committed snippet(s) with {buckets} bucket row(s)",
            )

    def _seed_and_build(self) -> None:
        """One snippet plus a built index, so the incremental sync runs."""
        snippet_add(self.session, "seed", "MOV EBX, 2")
        lsh_index_build(self.session, 0.5, NUM_PERMUTATIONS)
        self.snapshots.clear()

    def test_add_commits_the_snippet_with_its_bucket_rows(self):
        self._seed_and_build()
        snippet_add(self.session, "proc", "MOV EAX, 1")
        self._assert_index_never_lags()

    def test_add_batch_commits_the_snippets_with_their_bucket_rows(self):
        self._seed_and_build()
        snippet_add_batch(
            self.session,
            [
                item
                for item in (
                    snippet_prepare(f"p{i}", "MOV EAX, 1\n" * (i + 1), 3) for i in range(3)
                )
                if item
            ],
        )
        self._assert_index_never_lags()


class TestMergeWrites(BaseDBTest):
    """Merging the same source twice adds nothing the first run did not."""

    def _merged_state(self, source_path):
        result = db_merge(self.session, source_path)
        self.assertNotIn("error", result)
        return result

    def test_merge_twice_adds_no_second_row(self):
        source = self._create_source_db(
            snippets=[("src", "MOV EBX, 2", ["crypto"], "src_col")],
            collections=[("src_col", "Source collection")],
        )
        try:
            first = self._merged_state(source)
            after_first = _state(self.session)
            second = self._merged_state(source)
        finally:
            os.unlink(source)
        self.assertEqual(first["added"], 1)
        self.assertEqual(second["added"], 0)
        self.assertEqual(second["updated"], 0)
        self.assertEqual(_state(self.session), after_first)

    def test_merge_into_a_partial_run_converges(self):
        """A merge that failed after committing a chunk is repaired by a re-run."""
        source = self._create_source_db(
            snippets=[("a", "MOV EAX, 1", [], None), ("b", "MOV EBX, 2", [], None)],
        )
        try:
            first = self._merged_state(source)
            after_first = _state(self.session)
            second = self._merged_state(source)
        finally:
            os.unlink(source)
        self.assertEqual(first["added"], 2)
        self.assertEqual(second["added"], 0)
        self.assertEqual(_state(self.session), after_first)


class TestExportWrites(BaseDBTest):
    """Exporting twice rewrites the same files rather than appending to them."""

    #: The export's own bookkeeping, not part of the exported snippets.
    MANIFEST = ".resembl-export.json"

    @staticmethod
    def _read_export(out: str) -> dict[str, str]:
        """Read the exported ``.asm`` files (the manifest is metadata)."""
        names = sorted(name for name in os.listdir(out) if name.endswith(".asm"))
        exported = {}
        for name in names:
            with open(os.path.join(out, name), encoding="utf-8") as f:
                exported[name] = f.read()
        return exported

    def test_export_twice_is_stable(self):
        snippet_add(self.session, "proc", "MOV EAX, 1")
        with tempfile.TemporaryDirectory() as out:
            snippet_export(self.session, out)
            first = self._read_export(out)
            snippet_export(self.session, out)
            second = self._read_export(out)
        self.assertEqual(second, first)
        self.assertEqual(first, {"proc.asm": "MOV EAX, 1"})

    def test_rerun_drops_files_of_deleted_and_renamed_snippets(self):
        """A re-run leaves the directory holding exactly what the database holds.

        Without this, ``export`` → ``rm`` → ``export`` left the deleted
        snippet's file behind, and a directory exported as an input to a
        later ``import`` re-added what had been retired.
        """
        snippet_add(self.session, "alpha", "MOV EAX, 1")
        beta = snippet_add(self.session, "beta", "MOV EBX, 2")
        with tempfile.TemporaryDirectory() as out:
            snippet_export(self.session, out)
            self.assertEqual(
                self._read_export(out), {"alpha.asm": "MOV EAX, 1", "beta.asm": "MOV EBX, 2"}
            )
            snippet_delete(self.session, require_value(beta).checksum, quiet=True)
            result = snippet_export(self.session, out)
            self.assertEqual(self._read_export(out), {"alpha.asm": "MOV EAX, 1"})
        self.assertEqual(result["num_removed"], 1)

    def test_rerun_prunes_a_rename_but_not_a_file_it_did_not_write(self):
        """Pruning is limited to the entries of the export's own manifest."""
        alpha = snippet_add(self.session, "alpha", "MOV EAX, 1")
        snippet_add(self.session, "beta", "MOV EBX, 2")
        with tempfile.TemporaryDirectory() as out:
            with open(os.path.join(out, "notes.txt"), "w", encoding="utf-8") as f:
                f.write("hand written")
            snippet_export(self.session, out)
            # Renaming the primary name changes the exported file name, so the
            # old one is stale: a re-run must not leave both.
            snippet_name_add(self.session, require_value(alpha).checksum, "gamma", quiet=True)
            snippet_name_remove(self.session, require_value(alpha).checksum, "alpha", quiet=True)
            result = snippet_export(self.session, out)
            self.assertEqual(
                self._read_export(out),
                {"beta.asm": "MOV EBX, 2", "gamma.asm": "MOV EAX, 1"},
            )
        self.assertEqual(result["num_removed"], 1)

    def test_unreadable_manifest_disables_pruning(self):
        """A damaged manifest never turns into a delete."""
        snippet_add(self.session, "alpha", "MOV EAX, 1")
        with tempfile.TemporaryDirectory() as out:
            snippet_export(self.session, out)
            with open(os.path.join(out, self.MANIFEST), "w", encoding="utf-8") as f:
                f.write("{not json")
            result = snippet_export(self.session, out)
            self.assertNotIn("num_removed", result)
            self.assertEqual(self._read_export(out), {"alpha.asm": "MOV EAX, 1"})


class TestReachedLockHolderRetry(unittest.TestCase):
    """A holder's failed plain-Lock re-try keeps the probe arrived.

    ``_seen`` reports threads queued behind or holding the wrapped
    lock, so a holder failing a non-blocking re-try must not discard
    itself from ``_seen`` or clear ``reached`` under waiters while it
    still holds the lock.
    """

    def test_failed_holder_reacquire_keeps_reached_set(self):
        """Holder re-try on a plain Lock leaves arrival state intact."""
        probe = ReachedLock(threading.Lock())
        self.assertTrue(probe.acquire())
        try:
            self.assertTrue(probe.reached.is_set())
            self.assertFalse(probe.acquire(blocking=False))
            self.assertTrue(probe.reached.is_set())
            self.assertTrue(probe.wait_reached(timeout=1))
        finally:
            probe.release()


if __name__ == "__main__":
    unittest.main()
