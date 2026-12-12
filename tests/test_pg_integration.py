"""PostgreSQL integration test — runs when a server is available.

Set ``RESEMBL_TEST_PG_URL`` (e.g. ``postgresql+pg8000://user:pass@host/db``)
to enable; otherwise the tests are skipped so the suite stays green without
a PostgreSQL server.

Exercises the dialect-guarded code paths that SQLite never hits: the
``ON CONFLICT DO NOTHING`` bucket upserts, the single-commit index build
(no sqlite page-cache pragma), and the full import/build/find cycle.
"""

import os
import unittest

import resembl.models  # noqa: F401  (registers all tables with SQLModel.metadata)
from tests import require_value

RESEMBL_TEST_PG_URL = os.environ.get("RESEMBL_TEST_PG_URL")


@unittest.skipUnless(RESEMBL_TEST_PG_URL, "RESEMBL_TEST_PG_URL not set")
class TestPostgresIntegration(unittest.TestCase):
    """Full cycle against a real PostgreSQL database."""

    @classmethod
    def setUpClass(cls) -> None:
        from sqlmodel import Session, SQLModel, create_engine

        assert RESEMBL_TEST_PG_URL is not None
        cls.engine = create_engine(RESEMBL_TEST_PG_URL)
        SQLModel.metadata.create_all(cls.engine)
        cls.session = Session(cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        from sqlmodel import SQLModel

        cls.session.close()
        SQLModel.metadata.drop_all(cls.engine)
        cls.engine.dispose()

    def test_import_build_find_cycle(self):
        from resembl.core import (
            snippet_add_batch,
            snippet_find_matches,
            snippet_prepare,
        )
        from resembl.lsh import lsh_meta_get

        items = [
            snippet_prepare(f"f{i}", f"push ebx\nmov eax, {i}\npop ebx\nret", 3) for i in range(50)
        ]
        # Refuse a run that never reached the compared work: filtering
        # ``None`` prepares away would let a lexer change that empties
        # every snippet pass if the counts below still lined up, and a
        # duplicate checksum would collapse two cases into one row.
        self.assertEqual(len(items), 50)
        self.assertTrue(
            all(item is not None for item in items),
            "snippet_prepare returned None; refusing a cycle over fewer than 50 cases",
        )
        checksums = [require_value(item)[0] for item in items]
        self.assertEqual(len(set(checksums)), 50, "duplicate checksum collapsed two cases into one")
        result = snippet_add_batch(self.session, [x for x in items if x])
        self.assertEqual(result["added"], 50)

        # The build runs with the PG dialect (single commit, no sqlite pragma).
        # ``top_n=5`` caps the result, so ``len(matches) == 5`` alone only
        # proves at least five candidates survived scoring; require the
        # exact-match snippet (f5, score 100) first, that every score is
        # in range, and that the kept rows are distinct snippets -- a
        # duplicated top row would still read as five matches.
        num_candidates, matches = snippet_find_matches(
            self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=5
        )
        # Exact count, not a range: every one of the 50 seeded snippets
        # shares push/pop/ret bands (the query's band buckets) with the
        # query, so the candidate set is the whole corpus / seed size,
        # as the DuckDB and MySQL twins pin. A [1, 50] range passed a
        # query path that returned a single candidate (or double-counted
        # past the population only at the top end) while len(matches)==5
        # still held; pin the count the seeded fixture determines.
        self.assertEqual(num_candidates, 50)
        self.assertEqual(len(matches), 5)
        self.assertEqual(matches[0][0].name_list, ["f5"])
        # Exact equality is sound only because score_hybrid clamps to
        # [0, 100] (the perfect-match corner sums a hair past 100 in
        # binary float for some weights); a near-match scores < 100.
        # The range check below is chained, so a NaN score makes it
        # False and fails -- it cannot slip through as all() of a
        # vacuously-true comparison.
        self.assertEqual(matches[0][1], 100.0)
        # ``100 == 100.0`` in Python: pin the float type too, or a
        # score path returning int 100 passes while shipping ``100``
        # where clients/tests read ``100.0``.
        self.assertIs(type(matches[0][1]), float)
        self.assertEqual(len({m[0].checksum for m in matches}), 5)
        import math

        self.assertTrue(
            all(math.isfinite(score) and 0.0 <= score <= 100.0 for _s, score in matches),
            f"non-finite or out-of-range score in {matches!r}",
        )
        self.assertIsNotNone(lsh_meta_get(self.session))

    def test_parallel_reindex_broken_pool_heals_sequentially(self):
        """A pool that raises on submit heals with the one-thread bytes.

        ``test_parallel_reindex_matches_sequential`` proves the happy
        pooled path, but ``_db_reindex`` also catches any pool
        exception, logs it, and redoes every batch sequentially.
        A heal that skipped a batch, re-ran one, or left a stale row
        behind would pass every happy-path shape; this one makes
        the first ``submit`` raise (the pool may be unavailable, e.g.
        spawned from a stdin script) and requires the healed table
        to match the dialect-independent recomputation byte-for-byte,
        exactly as the sequential control below must.  Stale seeded
        blobs make an unwritten row visible, and the recording pool
        proves the parallel path was attempted (else the test
        compares one-thread code with itself).
        """
        import json as _json
        from unittest.mock import patch

        from sqlalchemy.orm import Session as _OrmSession
        from sqlmodel import select as _select
        from sqlmodel import text as _text

        from resembl.core import db_reindex, snippet_prepare
        from resembl.models import Snippet as _Snippet

        # Distinct fingerprints per row: a bare immediate normalizes
        # away (one distinct blob for 31 rows), which would let a band
        # scored against the wrong row pass by agreeing with itself.
        # Vary the instruction tail per row, as the _lane_contract
        # selftest fixture does.
        codes = [
            "\n".join(
                [f"mov eax, {j % (i % 9 + 3)}" for j in range(20)]
                + [f"op_{i % 13} reg{j}" for j in range(i % 17)]
                + [f"extra_{i} eax"]
            )
            for i in range(31)
        ]
        raw_prepared = [snippet_prepare(f"fn_{i}", c, 3) for i, c in enumerate(codes)]
        self.assertTrue(
            all(p is not None for p in raw_prepared),
            "snippet_prepare returned None; refusing a reindex over fewer than 31 cases",
        )
        prepared = [p for p in raw_prepared if p]
        self.assertEqual(len(prepared), 31)
        self.assertEqual(
            len({p[0] for p in prepared}), 31, "duplicate checksum collapsed reindex cases"
        )
        self.assertEqual(
            len({p[3] for p in prepared}),
            31,
            "distinctness: expected blobs collapsed; byte compare would be vacuous",
        )
        # Judged-case guard: the 31-case table above is the unit count
        # for every row/band verdict below; pin it here so a truncated
        # codes list fails at the count, not as a smaller passing run.
        self.assertEqual(len(codes), 31, f"judged {len(codes)} codes, want 31")
        expected = {cs: mh for cs, _n, _code, mh in prepared}

        # Stale blobs derived from the prepared ones (flip one hash byte
        # past the 8-byte RMLH header, as the DuckDB twin does): identical
        # recomputation is a no-op a dropped batch could hide behind.
        # Re-lexing+re-hashing every code to make a stale blob would redo
        # the prepare work per seed; the flip needs no second lex.
        def _stale(cache: dict[str, bytes], cs: str, mh: bytes) -> bytes:
            blob = cache.get(cs)
            if blob is None:
                blob = mh[:8] + bytes([mh[8] ^ 0xFF]) + mh[9:]
                cache[cs] = blob
            return blob

        stale_cache: dict[str, bytes] = {}
        # Row payloads are loop-invariant across seed_stale() calls
        # (names/code/checksum fixed per prepared row): precompute the
        # JSON once per row instead of re-encoding on every re-seed.
        stale_rows = [
            {
                "checksum": cs,
                "names": _json.dumps([name]),
                "code": code,
                "minhash": _stale(stale_cache, cs, mh),
                "tags": "[]",
                "collection": None,
            }
            for cs, name, code, mh in prepared
        ]

        def seed_stale() -> None:
            _OrmSession.execute(self.session, _text("DELETE FROM snippet"))
            self.session.commit()
            rows = stale_rows
            _OrmSession.execute(
                self.session,
                _text(
                    "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
                    "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
                ),
                rows,
            )
            self.session.commit()

        class _BrokenPool:
            """Executor-shaped pool whose every submit raises."""

            def __init__(self) -> None:
                self.submitted = 0

            def __enter__(self):
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(self, _fn, _arg):
                self.submitted += 1
                raise RuntimeError("planted pool failure")

        pools: list[_BrokenPool] = []

        def make_broken_pool(*_args: object, **_kwargs: object) -> _BrokenPool:
            pools.append(_BrokenPool())
            return pools[-1]

        seed_stale()
        with patch("concurrent.futures.ProcessPoolExecutor", make_broken_pool):
            with self.assertLogs("resembl.core", level="WARNING"):
                result = db_reindex(self.session, ngram_size=3, batch_size=10, jobs=2)
        self.assertEqual(result["num_reindexed"], 31)
        # The parallel path really was attempted: a silent sequential
        # run (pool never constructed) would leave this empty and
        # compare one-thread code with itself.
        self.assertEqual(len(pools), 1)
        # Exactly one submit: the first raise leaves the pool loop for
        # the sequential heal, so a second submit means the loop kept
        # feeding batches to a broken pool and counted them as pooled
        # work. A >=1 floor passed both a pool attempted for only part
        # of the batches and one that retried every batch before
        # healing, timing a different path than the heal it names.
        self.assertEqual(pools[0].submitted, 1)

        self.session.expire_all()
        healed_rows = self.session.exec(_select(_Snippet.checksum, _Snippet.minhash)).all()
        self.assertEqual(len(healed_rows), 31, "healed row count != submitted cases")
        healed = dict(healed_rows)
        # Healed bytes equal the recomputation, and equal the
        # one-thread (jobs=1) bytes over the same stale seed: a heal
        # that dropped the 1-row tail batch (31 at batch_size=10)
        # leaves a stale blob this comparison catches.
        self.assertEqual(healed, expected)
        seed_stale()
        db_reindex(self.session, ngram_size=3, batch_size=10, jobs=1)
        self.session.expire_all()
        sequential_rows = self.session.exec(_select(_Snippet.checksum, _Snippet.minhash)).all()
        self.assertEqual(len(sequential_rows), 31)
        self.assertEqual(dict(sequential_rows), healed)

    def test_parallel_reindex_matches_sequential(self):
        """Banded (pool) reindex bytes equal the one-thread bytes on PostgreSQL.

        The SQLite suite pins this parity; PostgreSQL is the dialect the
        parallel loop exists for (single-commit apply, no periodic
        SQLite commit), so a pool that silently fell back to sequential
        -- or dropped the short final batch -- is invisible to the
        ``jobs=1`` cycle test above.  31 rows at ``batch_size=10``
        leaves a 1-row tail; stale seeded blobs make a missed row
        visible, and the counting executor proves the pool actually ran
        (else the test compares one-thread code with itself).
        """
        import json as _json
        from concurrent.futures import Future
        from typing import Self
        from unittest.mock import patch

        from sqlalchemy.orm import Session as _OrmSession
        from sqlmodel import select as _select
        from sqlmodel import text as _text

        from resembl.core import db_reindex, snippet_prepare
        from resembl.models import Snippet as _Snippet

        # Distinct fingerprints per row: a bare immediate normalizes
        # away (one distinct blob for 31 rows), which would let a band
        # scored against the wrong row pass by agreeing with itself.
        # Vary the instruction tail per row, as the _lane_contract
        # selftest fixture does.
        codes = [
            "\n".join(
                [f"mov eax, {j % (i % 9 + 3)}" for j in range(20)]
                + [f"op_{i % 13} reg{j}" for j in range(i % 17)]
                + [f"extra_{i} eax"]
            )
            for i in range(31)
        ]
        # Same refusal as the cycle test: a dropped prepare must fail
        # here, not shrink the batch and still satisfy the tail guard.
        raw_prepared = [snippet_prepare(f"fn_{i}", c, 3) for i, c in enumerate(codes)]
        self.assertTrue(
            all(p is not None for p in raw_prepared),
            "snippet_prepare returned None; refusing a reindex over fewer than 31 cases",
        )
        prepared = [p for p in raw_prepared if p]
        self.assertEqual(len(prepared), 31)
        self.assertEqual(
            len({p[0] for p in prepared}), 31, "duplicate checksum collapsed reindex cases"
        )
        self.assertEqual(
            len({p[3] for p in prepared}),
            31,
            "distinctness: expected blobs collapsed; byte compare would be vacuous",
        )
        # Deliberately stale fingerprints: identical recomputation is a
        # no-op a dropped batch could hide behind. Derived from the
        # prepared blob (flip one hash byte past the 8-byte RMLH header,
        # as the DuckDB twin does) instead of re-lexing+re-hashing every
        # code a second (and, per shape below, fourth) time here.
        stale_by_checksum = {
            cs: mh[:8] + bytes([mh[8] ^ 0xFF]) + mh[9:] for cs, _n, _c, mh in prepared
        }
        # Precompute the full insert payload once: the shape loop below
        # re-inserts prefixes of this same list, so re-encoding names
        # JSON per shape paid json.dumps per row per shape.
        stale_rows_all = [
            {
                "checksum": cs,
                "names": _json.dumps([name]),
                "code": code,
                "minhash": stale_by_checksum[cs],
                "tags": "[]",
                "collection": None,
            }
            for cs, name, code, _mh in prepared
        ]
        _OrmSession.execute(
            self.session,
            _text("DELETE FROM snippet"),
        )
        self.session.commit()
        rows = stale_rows_all
        _OrmSession.execute(
            self.session,
            _text(
                "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
                "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
            ),
            rows,
        )
        self.session.commit()
        # ``prepared`` already holds each code's packed MinHash (from
        # ``snippet_prepare``'s single lex); reuse it instead of re-lexing
        # every code a second time here.
        expected = {cs: mh for cs, _n, _code, mh in prepared}

        submitted: list[tuple[str, ...]] = []

        class _CountingExecutor:
            """Runs each submitted batch in-process, deterministically.

            A real ``ProcessPoolExecutor`` needs POSIX semaphores, which
            sandboxed CI runners deny; the production code resolves the
            executor from ``concurrent.futures`` at call time, so this
            stands in without spawning.  It still exercises the real
            submit / bounded-in-flight / apply-in-order loop and counts
            submissions, so a sequential fallback cannot pass silently.
            """

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(self, fn, arg):
                # Record the batch's identities, not only its count:
                # ``db_reindex`` submits ``_reindex_prepare`` with one
                # ``(codes, ngram, perm)`` tuple, so a duplicated band
                # beside a dropped tail keeps the count at 4 while
                # a row runs twice and another never runs.
                submitted.append(tuple(arg[0]))
                future: Future = Future()
                future.set_result(fn(arg))
                return future

        def make_pool(*_args: object, **_kwargs: object) -> _CountingExecutor:
            return _CountingExecutor()

        # Every row starts with a stale blob, so an unwritten row is
        # detected by the byte comparison below.
        with patch("concurrent.futures.ProcessPoolExecutor", make_pool):
            result = db_reindex(self.session, ngram_size=3, batch_size=10, jobs=2)
        # 31 rows at batch_size=10 is 4 batches (10, 10, 10, 1): every
        # batch -- including the 1-row tail the test exists to guard --
        # must reach the pool.  A count of >=1 would pass a pool that
        # dropped the tail and let the sequential retry in db_reindex
        # hide it, comparing one-thread code with itself.
        self.assertEqual(len(submitted), 4, "parallel path must submit every batch")
        # Every job exactly once, by identity: the submitted bands
        # must partition the 31 codes (10, 10, 10, 1 in submission
        # order), so a replayed band can no longer hide behind the
        # count above, matching the SQLite twin's partition check.
        self.assertEqual(
            [len(band) for band in submitted],
            [10, 10, 10, 1],
            "parallel path submitted band sizes differ from batch_size=10 over 31 rows",
        )
        flat_submitted = [code for band in submitted for code in band]
        # ``iter_batches`` is keyset-ordered by checksum, so the flat
        # submission equals the seeding codes ordered by their
        # prepared checksum -- not seeding order.
        expected_submission = [
            code for _cs, code in sorted(zip((p[0] for p in prepared), codes, strict=True))
        ]
        self.assertEqual(
            flat_submitted,
            expected_submission,
            "parallel path bands do not cover every row once, in keyset order",
        )
        self.assertEqual(len(flat_submitted), len(set(flat_submitted)), "a row ran in two bands")
        self.assertEqual(result["num_reindexed"], 31)
        self.session.expire_all()
        stored_rows = self.session.exec(_select(_Snippet.checksum, _Snippet.minhash)).all()
        # ``dict(...)`` would collapse a duplicated checksum row into
        # one entry, so a dropped row beside a duplicated one could
        # still compare equal; count the rows first.
        self.assertEqual(len(stored_rows), 31, "stored row count != submitted cases")
        stored = dict(stored_rows)
        self.assertEqual(stored, expected)

        # One-thread bytes must be identical: recompute sequentially and
        # compare every blob (the banded output contract is exact).
        db_reindex(self.session, ngram_size=3, batch_size=10, jobs=1)
        self.session.expire_all()
        sequential_rows = self.session.exec(_select(_Snippet.checksum, _Snippet.minhash)).all()
        self.assertEqual(len(sequential_rows), 31)
        sequential = dict(sequential_rows)
        self.assertEqual(sequential, stored)

        # The sequential half is not its own oracle: it must also match
        # the dialect-independent recomputation, or a fault shared by
        # both paths (``_reindex_prepare`` fed the wrong codes) passes
        # by agreeing with itself.  The SQLite twin in
        # ``test_scaling`` covers the fewer-batches-than-jobs and
        # single-batch shapes; PostgreSQL must hold them too, because
        # only the PG dialect takes the single-commit apply path, so a
        # shape that never submits here reads as parallel while writing
        # sequentially.  Re-seed the same stale blobs before each shape
        # so an unwritten row shows at every shape.
        self.assertEqual(sequential, expected)
        judged_shapes = 0

        # Hoisted out of the shape loop: redefining the class per subTest
        # paid class creation per shape for a loop-invariant shape.
        class _ShapeCountingExecutor:
            """Runs each submitted batch in-process, deterministically."""

            def __init__(self) -> None:
                self.submitted: list[tuple[str, ...]] = []

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(self, fn, arg):
                self.submitted.append(tuple(arg[0]))
                future: Future = Future()
                future.set_result(fn(arg))
                return future

        def make_shape_pool_factory(
            shape_pools: list[_ShapeCountingExecutor],
        ) -> object:
            """Return a pool factory recording into ``shape_pools``."""

            def make_shape_pool_recording(
                *_args: object, **_kwargs: object
            ) -> _ShapeCountingExecutor:
                pool = _ShapeCountingExecutor()
                shape_pools.append(pool)
                return pool

            return make_shape_pool_recording

        for num_rows, batch_size, jobs, expected_submits in (
            (5, 10, 4, 0),
            (3, 2, 8, 2),
        ):
            judged_shapes += 1
            with self.subTest(num_rows=num_rows, batch_size=batch_size, jobs=jobs):
                shape_codes = codes[:num_rows]
                # ``prepared`` is already in ``codes`` order (built by
                # enumerating it), so the prefix slice is those rows:
                # ``p[2] in shape_codes`` was a linear scan per row over
                # the same list, O(n^2) on the shape loop.
                shape_prepared = prepared[:num_rows]
                self.assertEqual([p[2] for p in shape_prepared], shape_codes)
                self.assertEqual(len(shape_prepared), num_rows)
                _OrmSession.execute(self.session, _text("DELETE FROM snippet"))
                self.session.commit()
                _OrmSession.execute(
                    self.session,
                    _text(
                        "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
                        "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
                    ),
                    stale_rows_all[:num_rows],
                )
                self.session.commit()

                shape_pools: list[_ShapeCountingExecutor] = []

                with patch(
                    "concurrent.futures.ProcessPoolExecutor",
                    make_shape_pool_factory(shape_pools),
                ):
                    shape_result = db_reindex(
                        self.session, ngram_size=3, batch_size=batch_size, jobs=jobs
                    )
                # ``db_reindex`` only parallels when rows > batch_size:
                # the single-batch shape must submit nothing and still
                # heal every row; the 2-batch shape at 8 jobs must submit
                # both batches (the 1-row tail included).
                self.assertEqual(sum(len(pool.submitted) for pool in shape_pools), expected_submits)
                # Every job exactly once, in keyset (checksum) order,
                # including the 1-row tail shapes above: a shape
                # executor that records only counts passes a replayed
                # band beside a dropped row.
                shape_flat = [
                    code for pool in shape_pools for band in pool.submitted for code in band
                ]
                # A single-batch shape submits nothing (asserted above) and
                # heals in-process, so its bands are empty, not every row.
                shape_expected_submission = (
                    [
                        code
                        for _cs, code in sorted(
                            zip((p[0] for p in shape_prepared), shape_codes, strict=True)
                        )
                    ]
                    if expected_submits
                    else []
                )
                self.assertEqual(
                    shape_flat,
                    shape_expected_submission,
                    "shape bands do not cover every row once, in keyset order",
                )
                self.assertEqual(
                    len({p[3] for p in shape_prepared}),
                    num_rows,
                    "distinctness: shape expected blobs collapsed; byte compare would be vacuous",
                )
                self.assertEqual(shape_result["num_reindexed"], num_rows)
                self.session.expire_all()
                shape_rows = self.session.exec(_select(_Snippet.checksum, _Snippet.minhash)).all()
                self.assertEqual(len(shape_rows), num_rows)
                self.assertEqual(
                    dict(shape_rows),
                    {cs: mh for cs, _n, _code, mh in shape_prepared},
                )
        self.assertEqual(judged_shapes, 2, f"judged {judged_shapes} shapes, want 2")


if __name__ == "__main__":
    unittest.main()
