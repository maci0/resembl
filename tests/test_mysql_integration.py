"""MySQL/MariaDB integration test — runs when a server is available.

Set ``RESEMBL_TEST_MYSQL_URL`` (e.g.
``mysql+pymysql://user:pass@host:3306/db``) to enable; the CI workflow
provides a ``mysql:26.7`` service container.  Exercises the dialect-guarded
paths unique to MySQL: ``INSERT IGNORE`` bucket upserts, ``ON DUPLICATE
KEY UPDATE`` metadata upserts, and the indexable-hex bucket schema.
"""

import itertools
import os
import unittest
from typing import ClassVar

import resembl.models  # noqa: F401  (registers all tables with SQLModel.metadata)

RESEMBL_TEST_MYSQL_URL = os.environ.get("RESEMBL_TEST_MYSQL_URL")


@unittest.skipUnless(RESEMBL_TEST_MYSQL_URL, "RESEMBL_TEST_MYSQL_URL not set")
class TestMySQLIntegration(unittest.TestCase):
    """Full cycle against a real MySQL/MariaDB database."""

    # Precompiled DELETE statements (child tables first, by reverse
    # dependency order), built once in setUpClass instead of
    # rebuilding a TextClause per table per test in setUp -- the same
    # _DELETE_REVERSED pattern BaseDBTest in test_unicode_text /
    # test_idempotency / test_asmatch already uses for this suite's
    # hottest path. Table names are fixed by the ORM metadata, never
    # user input, so interpolating them stays sound here.
    _DELETE_REVERSED: ClassVar[list] = []

    @classmethod
    def setUpClass(cls) -> None:
        from sqlalchemy import text as sql_text
        from sqlmodel import Session, SQLModel, create_engine

        assert RESEMBL_TEST_MYSQL_URL is not None
        cls.engine = create_engine(RESEMBL_TEST_MYSQL_URL)
        SQLModel.metadata.create_all(cls.engine)
        cls.session = Session(cls.engine)
        cls._DELETE_REVERSED = [
            sql_text(f"DELETE FROM {table.name}")
            for table in reversed(SQLModel.metadata.sorted_tables)
        ]

    @classmethod
    def tearDownClass(cls) -> None:
        from sqlmodel import SQLModel

        cls.session.close()
        SQLModel.metadata.drop_all(cls.engine)
        cls.engine.dispose()

    def setUp(self) -> None:
        # ``cls.session`` is shared by both cycle tests and nothing
        # clears it between them: the import cycle's 50 rows dedup the
        # parallel test's identical preparations (content-addressed
        # ``snippet_add_batch`` merges aliases instead of inserting),
        # so the parallel test's stale-fingerprint seeding and its
        # 51-row parity count silently depend on alphabetical method
        # order -- run alone, or after a future third test, it asserts
        # over the previous test's corpus.  Empty the tables per test,
        # mirroring ``BaseDBTest`` in ``test_unicode_text``, so each
        # cycle starts from the created schema.  A fresh session per
        # test also drops the identity map test one populated.
        from sqlalchemy.orm import Session as OrmSession
        from sqlmodel import Session

        self.session.close()
        with Session(self.engine) as session:
            for statement in type(self)._DELETE_REVERSED:
                OrmSession.execute(session, statement)
            session.commit()
        type(self).session = Session(self.engine)

    def test_import_build_find_cycle(self):
        from resembl.core import (
            db_reindex,
            snippet_add_batch,
            snippet_find_matches,
            snippet_prepare,
        )
        from resembl.lsh import lsh_meta_get

        items = [
            snippet_prepare(f"f{i}", f"push ebx\nmov eax, {i}\npop ebx\nret", 3) for i in range(50)
        ]
        result = snippet_add_batch(self.session, [x for x in items if x])
        self.assertEqual(result["added"], 50)

        num_candidates, matches = snippet_find_matches(
            self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=5
        )
        # Every imported row is a candidate on the MySQL path too: a
        # bare > 0 also passed a bucket index that found one row.
        self.assertEqual(num_candidates, 50)
        self.assertEqual(len(matches), 5)
        self.assertIsNotNone(lsh_meta_get(self.session))

        result = db_reindex(self.session, jobs=1)
        self.assertEqual(result["num_reindexed"], 50)

    def test_parallel_reindex_matches_sequential_reindex(self):
        """``db_reindex(jobs=2)`` stores the same fingerprints as ``jobs=1``.

        The import cycle above reindexes single-process only, so the
        pooled path (bounded in-flight batches applied in keyset order)
        never ran against MySQL's upsert dialect.  Seed stale fingerprints
        so a batch the pooled path dropped or misapplied cannot hide
        behind identical recomputation, reindex with ``jobs=2`` at a small
        batch size (51 rows leaves a short final batch), then reindex
        ``jobs=1`` and require every stored blob byte-identical.  The
        parity half mirrors the SQLite tests in ``test_scaling``; this is
        its MySQL twin, where ``ON DUPLICATE KEY UPDATE`` batching differs.
        A counting pool proves the banded path ran (every batch submitted
        exactly once, on >1 worker thread) instead of silently falling
        back to the sequential path and comparing it with itself.
        """
        from sqlmodel import select

        from resembl.core import db_reindex, snippet_add_batch, snippet_prepare
        from resembl.models import Snippet, minhash_pack
        from resembl.scoring import code_create_minhash

        codes = [f"push ebx\nmov eax, {i}\npop ebx\nret" for i in range(50)]
        prepared = [snippet_prepare(f"f{i}", code, 3) for i, code in enumerate(codes)]
        items = [p for p in prepared if p]
        self.assertEqual(len(items), 50)
        snippet_add_batch(self.session, items)
        # One batched fetch instead of a get_by_checksum per row (N+1):
        # all 50 checksums in a single IN query, then mutate via the
        # identity map so the commit below flushes every stale blob.
        # `col()` is the SQLModel idiom the rest of the tree uses for
        # IN queries: `Snippet.checksum` is a plain str to ty, which
        # has no `in_`.
        from sqlmodel import col
        from sqlmodel import select as _select

        checksums = [checksum for checksum, _name, _code, _mh in items]
        wanted = set(checksums)
        stale_by_checksum = {
            row.checksum: row
            for row in self.session.exec(
                _select(Snippet).where(col(Snippet.checksum).in_(checksums))
            )
            if row.checksum in wanted
        }
        self.assertEqual(len(stale_by_checksum), 50)
        for checksum, _name, code, _mh in items:
            stale = stale_by_checksum[checksum]
            stale.minhash = minhash_pack(code_create_minhash(code + "\nNOP"))
        self.session.commit()
        extra = snippet_prepare("f50", "push ebx\nmov eax, 50\npop ebx\nret", 3)
        assert extra is not None
        cs, _name, extra_code, extra_mh = extra
        snippet_add_batch(
            self.session,
            [(cs, "f50", extra_code, minhash_pack(code_create_minhash(extra_code + "\nNOP")))],
        )

        def blobs():
            self.session.expire_all()
            return dict(self.session.exec(select(Snippet.checksum, Snippet.minhash)).all())

        # Prove the pooled path ran: a silent sequential fallback (pool
        # unavailable -> redo in-process) would make the parity below
        # compare the one-thread code with itself.  A thread pool stands
        # in for the process pool (submit/wait/apply-in-order is
        # executor-agnostic, and a spawn pool may be unavailable where
        # this runs); the counter proves every batch was submitted
        # exactly once -- 51 rows at batch_size 10 is 6 submissions --
        # and >1 distinct pool thread proves jobs>1 banded instead of
        # falling back.  Mirrors test_cli's parallel-import proof.
        import threading
        from concurrent.futures import ThreadPoolExecutor as _ThreadPoolExecutor

        submitted_args: list[tuple] = []
        pool_thread_idents: set[int] = set()
        submitted_lock = threading.Lock()
        # The first two batches meet here, so one thread cannot run both.
        both_threads = threading.Barrier(2, timeout=30)
        started = itertools.count()

        class _CountingExecutor(_ThreadPoolExecutor):
            # pylint: disable=arguments-differ
            def submit(self, fn, *args, **kwargs):
                with submitted_lock:
                    submitted_args.append(args)

                def _run(*run_args, **run_kwargs):
                    with submitted_lock:
                        pool_thread_idents.add(threading.get_ident())
                        first_two = next(started) < 2
                    if first_two:
                        both_threads.wait()
                    return fn(*run_args, **run_kwargs)

                return super().submit(_run, *args, **kwargs)

            # pylint: enable=arguments-differ

        def _pool_factory(*_args, **kwargs):
            kwargs.pop("mp_context", None)
            return _CountingExecutor(**kwargs)

        from unittest.mock import patch

        with patch("concurrent.futures.ProcessPoolExecutor", _pool_factory):
            parallel = db_reindex(self.session, jobs=2, batch_size=10)
        self.assertEqual(parallel["num_reindexed"], 51)
        self.assertNotIn("error", parallel)
        self.assertEqual(len(submitted_args), 6, "every batch must run exactly once")
        self.assertGreater(len(pool_thread_idents), 1, "banded path fell back to one thread")
        par_blobs = blobs()

        sequential = db_reindex(self.session, jobs=1, batch_size=10)
        self.assertEqual(sequential["num_reindexed"], 51)
        self.assertNotIn("error", sequential)
        self.assertEqual(blobs(), par_blobs)
        for checksum, _name, _code, expected in items:
            self.assertEqual(par_blobs[checksum], expected, checksum)
        self.assertEqual(par_blobs[cs], extra_mh)


if __name__ == "__main__":
    unittest.main()
