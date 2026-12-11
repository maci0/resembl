"""MySQL/MariaDB integration test — runs when a server is available.

Set ``RESEMBL_TEST_MYSQL_URL`` (e.g.
``mysql+pymysql://user:pass@host:3306/db``) to enable; the CI workflow
provides a ``mysql:26.7`` service container.  Exercises the dialect-guarded
paths unique to MySQL: ``INSERT IGNORE`` bucket upserts, ``ON DUPLICATE
KEY UPDATE`` metadata upserts, and the indexable-hex bucket schema.
"""

import os
import unittest

import resembl.models  # noqa: F401  (registers all tables with SQLModel.metadata)

RESEMBL_TEST_MYSQL_URL = os.environ.get("RESEMBL_TEST_MYSQL_URL")


@unittest.skipUnless(RESEMBL_TEST_MYSQL_URL, "RESEMBL_TEST_MYSQL_URL not set")
class TestMySQLIntegration(unittest.TestCase):
    """Full cycle against a real MySQL/MariaDB database."""

    @classmethod
    def setUpClass(cls):
        from sqlmodel import Session, SQLModel, create_engine

        assert RESEMBL_TEST_MYSQL_URL is not None
        cls.engine = create_engine(RESEMBL_TEST_MYSQL_URL)
        SQLModel.metadata.create_all(cls.engine)
        cls.session = Session(cls.engine)

    @classmethod
    def tearDownClass(cls):
        from sqlmodel import SQLModel

        cls.session.close()
        SQLModel.metadata.drop_all(cls.engine)
        cls.engine.dispose()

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
        """
        from sqlmodel import select

        from resembl.core import db_reindex, snippet_add_batch, snippet_prepare
        from resembl.models import Snippet, minhash_pack
        from resembl.scoring import code_create_minhash

        codes = [f"push ebx\nmov eax, {i}\npop ebx\nret" for i in range(50)]
        prepared = [snippet_prepare(f"f{i}", code, 3) for i, code in enumerate(codes)]
        items = [p for p in prepared if p]
        self.assertEqual(len(items), 50)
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
                _select(Snippet).where(col(Snippet.checksum).in_(checksums))  # type: ignore[attr-defined]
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

        parallel = db_reindex(self.session, jobs=2, batch_size=10)
        self.assertEqual(parallel["num_reindexed"], 51)
        self.assertNotIn("error", parallel)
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
