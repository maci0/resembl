"""DuckDB integration test — runs when ``duckdb-engine`` is installed.

DuckDB is embedded (no server), so this runs in the normal test suite once
the ``duckdb`` / ``duckdb-engine`` packages are present (they are dev
dependencies), exercising the full import -> build -> find -> reindex cycle
against a real DuckDB engine.
"""

import json
import math
import os
import tempfile
import unittest

from sqlalchemy.orm import Session as OrmSession
from sqlmodel import col

import resembl.models  # noqa: F401  (registers all tables with SQLModel.metadata)
from tests import require_value

try:
    import duckdb  # noqa: F401
    import duckdb_engine  # noqa: F401

    _HAS_DUCKDB = True
    _DUCKDB_IMPORT_ERROR: ImportError | None = None
except ImportError as exc:
    _HAS_DUCKDB = False
    _DUCKDB_IMPORT_ERROR = exc


def _require_duckdb() -> None:
    """Fail (not skip) when the declared dev extra lacks duckdb.

    ``duckdb`` / ``duckdb-engine`` are dev dependencies
    (``pyproject.toml``'s ``duckdb`` extra, pulled by ``dev``), so a
    missing import in the normal suite is a broken environment, not
    an optional platform: ``skipUnless`` read it as a green run that
    did no work, letting the whole DuckDB cycle regress unseen on
    every runner that forgot the extra. Raise with the import error
    named so the verdict fails loud instead of skipping silent.
    """
    if not _HAS_DUCKDB:
        raise AssertionError(
            "duckdb / duckdb-engine not installed (declared dev extra); "
            f"refusing a silent skip of the DuckDB integration verdict: {_DUCKDB_IMPORT_ERROR!r}"
        )


class _CountingExecutor:
    """Runs each submitted batch in-process, deterministically.

    A real ``ProcessPoolExecutor`` needs POSIX semaphores, which
    sandboxed CI runners deny; the production code resolves the
    executor from ``concurrent.futures`` at call time, so this
    stands in without spawning.  It still exercises the real
    submit / bounded-in-flight / apply-in-order loop and records
    each batch's identities, so a sequential fallback (or a dropped
    tail beside a duplicated band) cannot pass silently.
    """

    def __init__(self) -> None:
        self.submitted: list[tuple[str, ...]] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def submit(self, fn, arg):
        from concurrent.futures import Future

        # ``db_reindex`` submits ``_reindex_prepare`` with one
        # ``(codes, ngram, perm)`` tuple, so record the batch's
        # code identities, not only the submission count.
        self.submitted.append(tuple(arg[0]))
        future: Future = Future()
        future.set_result(fn(arg))
        return future


class TestDuckDBIntegration(unittest.TestCase):
    """Full cycle against a real DuckDB database."""

    def setUp(self):
        _require_duckdb()
        from sqlmodel import Session, SQLModel, create_engine

        # A private directory whose database path does not exist yet:
        # DuckDB refuses a pre-existing empty file (see test_scaling),
        # and ``mkstemp`` + ``unlink`` would free the exclusive name
        # for another process to plant a file (or symlink) in the
        # window before DuckDB creates it.  Inside a ``mkdtemp``
        # directory (mode 0700) the absent path stays absent until
        # DuckDB creates it, with no unlink window to race.
        self._db_dir = tempfile.mkdtemp(suffix=".duckdb-dir")
        self._db = os.path.join(self._db_dir, "test.duckdb")
        self.engine = create_engine(f"duckdb:///{self._db}")
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        self.engine.dispose()
        # DuckDB leaves a ``.wal`` sidecar beside the database; remove
        # the whole private directory so neither file survives the test.
        import shutil

        shutil.rmtree(self._db_dir, ignore_errors=True)

    def test_import_build_find_reindex_cycle(self):
        from resembl.core import (
            db_reindex,
            db_stats,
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
        # Exact count, not a bare >0: every one of the 50 seeded snippets
        # shares push/pop/ret bands (the query's band buckets) with the
        # query, so the candidate set is the whole corpus / seed size.
        # A >0 check passed a query path that returned a single candidate
        # (or double-counted past the corpus) while len(matches)==5 still
        # held, and passes a search that scans one row and still finds a
        # match by luck; pin the count the seeded fixture determines.
        self.assertEqual(num_candidates, 50)
        self.assertEqual(len(matches), 5)
        # Perfect-match verdict, mirroring the Postgres twin: the
        # query is byte-identical to f5's stored code, so f5 must rank
        # first at exactly 100.0. A bare count/length check passed a
        # DuckDB verdict whose top score was a near-match (< 100) or
        # a different snippet first, with the same counts. Exact
        # equality is sound only because score_hybrid clamps to
        # [0, 100] (the raw sum can overshoot by an ulp in binary
        # float for some weights); a near-match scores < 100. The
        # range check is chained, so a NaN score makes it false
        # rather than passing vacuously.
        self.assertEqual(require_value(matches[0][0].name_list[0]), "f5")
        self.assertEqual(matches[0][1], 100.0)
        # ``100 == 100.0`` in Python: pin the float type too, or a
        # score path returning int 100 passes both checks here while
        # shipping ``100`` where clients/tests read ``100.0``.
        self.assertIs(type(matches[0][1]), float)
        self.assertTrue(
            all(math.isfinite(score) and 0.0 <= score <= 100.0 for _s, score in matches),
            f"non-finite or out-of-range score in {matches!r}",
        )
        self.assertEqual(len({s.checksum for s, _sc in matches}), len(matches))
        self.assertIsNotNone(lsh_meta_get(self.session))

        result = db_reindex(self.session, jobs=1)
        self.assertEqual(result["num_reindexed"], 50)

        num_candidates, matches = snippet_find_matches(
            self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=5
        )
        self.assertEqual(num_candidates, 50)
        self.assertEqual(len(matches), 5)

        stats = db_stats(self.session)
        self.assertEqual(stats["num_snippets"], 50)

    def test_insert_rows_multi_values(self):
        """The DuckDB fast path (multi-row VALUES) inserts rows correctly.

        The index build writes through ``insert_rows``, which uses
        multi-row VALUES statements on DuckDB (13x faster than executemany)
        instead of the parameterized template.  Verify both the plain build
        variant and the ``ON CONFLICT DO NOTHING`` incremental variant,
        across the 1000-row statement boundary.
        """
        from sqlmodel import func, select

        from resembl.lsh import insert_rows, lsh_index_clear
        from resembl.models import LSHBucket

        # The index build in the sibling test leaves rows in lsh_bucket;
        # start from a clean table so the counts are order-independent.
        lsh_index_clear(self.session)

        # lsh_bucket.checksum is a foreign key to snippet.checksum, so the
        # parent snippet rows must exist before their bucket rows.
        from resembl.models import Snippet as _Snippet

        self.session.add_all(
            [
                _Snippet(
                    checksum=f"{i:064x}",
                    names='["x"]',
                    code="ret",
                    minhash=b"123",
                    tags="[]",
                    collection=None,
                )
                for i in range(2500)
            ]
        )
        self.session.commit()
        rows = [
            {
                "band": i % 5,
                "bucket": f"{i:040x}",
                "checksum": f"{i:064x}",
            }
            for i in range(2500)
        ]
        # Plain variant (one-time index build).
        insert_rows(
            self.session,
            "INSERT INTO lsh_bucket (band, bucket, checksum) VALUES (:band, :bucket, :checksum)",
            rows,
        )
        self.session.commit()
        count = self.session.exec(select(func.count(col(LSHBucket.band)))).one()
        self.assertEqual(count, 2500)

        # Incremental variant with conflict handling: duplicates are no-ops.
        insert_rows(
            self.session,
            "INSERT INTO lsh_bucket (band, bucket, checksum) VALUES "
            "(:band, :bucket, :checksum) ON CONFLICT DO NOTHING",
            rows[:100],
        )
        self.session.commit()
        count = self.session.exec(select(func.count(col(LSHBucket.band)))).one()
        self.assertEqual(count, 2500)

    def test_insert_rows_hostile_checksum_cannot_break_out(self):
        """A merged checksum carrying SQL syntax stays one literal value.

        ``insert_rows`` interpolates bucket/checksum into multi-row
        VALUES on DuckDB (a merged source database can carry an
        arbitrary checksum string, unlike the hex digests this build
        writes).  ``test_insert_rows_multi_values`` and
        ``test_literal_builder_roundtrips_arbitrary_text`` only feed
        clean hex checksums / snippet columns through this path, so
        dropping ``sql_text_literal`` quoting in the bucket INSERT
        would pass both while letting ``x'), ('999', 'pwned', 'y') --``
        insert a second row or error the build.
        """
        from sqlmodel import select

        from resembl.lsh import insert_rows, lsh_index_clear
        from resembl.models import LSHBucket
        from resembl.models import Snippet as _Snippet

        lsh_index_clear(self.session)
        hostile = "x'), ('999', 'pwned', 'y') --"
        hostile_bucket = "b'), ('0', 'pwned', 'y') --"
        self.session.add(
            _Snippet(
                checksum=hostile,
                names='["x"]',
                code="ret",
                minhash=b"123",
                tags="[]",
                collection=None,
            )
        )
        self.session.commit()
        insert_rows(
            self.session,
            "INSERT INTO lsh_bucket (band, bucket, checksum) VALUES (:band, :bucket, :checksum)",
            [{"band": 0, "bucket": hostile_bucket, "checksum": hostile}],
        )
        self.session.commit()
        rows = self.session.exec(select(LSHBucket)).all()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].bucket, hostile_bucket)
        self.assertEqual(rows[0].checksum, hostile)

    def test_add_batch_tricky_content_roundtrips(self):
        """The DuckDB multi-VALUES snippet insert survives hostile content.

        Snippet code and names are arbitrary user text; the fast path
        interpolates values into SQL, so quotes, backslashes, and binary
        fingerprint bytes must round-trip exactly (and inject nothing).
        """
        from resembl.core import snippet_add_batch, snippet_get, snippet_prepare

        tricky_code = "mov eax, 'q' \\ ; it's a test\npush 'x'\nret"
        tricky_name = 'it\'s a \\ snippet "with" quotes'
        items = [
            snippet_prepare(tricky_name, tricky_code, 3),
            snippet_prepare("plain", "push ebx\nmov eax, 1\npop ebx\nret", 3),
        ]
        result = snippet_add_batch(self.session, [x for x in items if x])
        self.assertEqual(result["added"], 2)

        stored = snippet_get(self.session, require_value(items[0])[0])
        assert stored is not None
        self.assertEqual(stored.code, tricky_code)
        self.assertIn(tricky_name, stored.name_list)
        # Binary payload survived verbatim (blob via FROM_HEX).
        self.assertEqual(stored.minhash, require_value(items[0])[3])

    def test_parallel_reindex_matches_sequential(self):
        """Banded (pool) reindex bytes equal the one-thread bytes on DuckDB.

        The SQLite suite pins this parity; DuckDB reaches a different
        ``apply_batch`` commit path (no periodic commit), so a pool that
        silently fell back to sequential -- or dropped the short final
        batch -- would pass the ``jobs=1`` cycle test above.  31 rows at
        ``batch_size=10`` leaves a 1-row tail; stale seeded blobs make a
        missed row visible, and the counting executor proves the pool
        actually ran (else the test compares one-thread code with itself).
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
            len({p[3] for p in prepared}),
            31,
            "distinctness: expected blobs collapsed; byte compare would be vacuous",
        )
        self.assertEqual(
            len({p[0] for p in prepared}), 31, "duplicate checksum collapsed reindex cases"
        )
        # Deliberately stale fingerprints: identical recomputation is a
        # no-op a dropped batch could hide behind. Derived from the
        # prepared blob (flip one hash byte past the 8-byte RMLH header)
        # instead of re-lexing/re-hashing every code a second time here.
        rows = [
            {
                "checksum": cs,
                "names": _json.dumps([name]),
                "code": code,
                "minhash": mh[:8] + bytes([mh[8] ^ 0xFF]) + mh[9:],
                "tags": "[]",
                "collection": None,
            }
            for cs, name, code, mh in prepared
        ]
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

        pools: list[_CountingExecutor] = []

        def make_pool(*_args: object, **_kwargs: object) -> _CountingExecutor:
            pool = _CountingExecutor()
            pools.append(pool)
            return pool

        # Every row starts with a stale blob, so an unwritten row is
        # detected by the byte comparison below.
        with patch("concurrent.futures.ProcessPoolExecutor", make_pool):
            result = db_reindex(self.session, ngram_size=3, batch_size=10, jobs=2)
        # 31 rows at batch_size=10 is 4 batches (10, 10, 10, 1): every
        # batch -- including the 1-row tail the test exists to guard --
        # must reach the pool.  A count of >=1 would pass a pool that
        # dropped the tail and let the sequential retry in db_reindex
        # hide it, comparing one-thread code with itself.
        self.assertEqual(len(pools[0].submitted), 4, "parallel path must submit every batch")
        # Every job exactly once, by identity: the submitted bands
        # must partition the 31 codes (10, 10, 10, 1 in submission
        # order), so a replayed band can no longer hide behind the
        # count above, matching the PostgreSQL twin's partition check.
        self.assertEqual(
            [len(band) for band in pools[0].submitted],
            [10, 10, 10, 1],
            "parallel path submitted band sizes differ from batch_size=10 over 31 rows",
        )
        flat_submitted = [code for band in pools[0].submitted for code in band]
        # Every job exactly once, in submission (keyset) order: bands
        # partition the corpus by checksum, so the flat submission
        # must equal the codes ordered by their prepared checksum --
        # a set compare alone would pass a reordered band.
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
        self.assertEqual(sequential, expected)

    def test_parallel_reindex_fewer_rows_than_bands(self):
        """Odd shape: fewer rows than bands must still pool and match bytes.

        6 rows at ``batch_size=5, jobs=4`` is two short batches with
        more pool slots than bands (pool engages only above
        batch_size) -- the shape the 31-row test cannot reach: spare
        workers and a 1-row tail. Stale blobs make an unwritten row
        visible; the counting executor proves both bands submitted.
        """
        import json as _json
        from unittest.mock import patch

        from sqlalchemy.orm import Session as _OrmSession
        from sqlmodel import select as _select
        from sqlmodel import text as _text

        from resembl.core import db_reindex, snippet_prepare
        from resembl.models import Snippet as _Snippet

        codes = [
            "\n".join(
                [f"mov eax, {j % (i % 9 + 3)}" for j in range(20)]
                + [f"op_{i % 13} reg{j}" for j in range(i % 17)]
                + [f"extra_{i} eax"]
            )
            for i in range(6)
        ]
        raw_prepared = [snippet_prepare(f"fn_{i}", c, 3) for i, c in enumerate(codes)]
        self.assertTrue(
            all(p is not None for p in raw_prepared),
            "snippet_prepare returned None; refusing a reindex over fewer than 6 cases",
        )
        prepared = [p for p in raw_prepared if p]
        self.assertEqual(len(prepared), 6)
        self.assertEqual(
            len({p[3] for p in prepared}),
            6,
            "distinctness: expected blobs collapsed; byte compare would be vacuous",
        )
        # Stale blob derived from the prepared one (see sibling test):
        # flipping one hash byte past the header avoids a second lex+hash.
        rows = [
            {
                "checksum": cs,
                "names": _json.dumps([name]),
                "code": code,
                "minhash": mh[:8] + bytes([mh[8] ^ 0xFF]) + mh[9:],
                "tags": "[]",
                "collection": None,
            }
            for cs, name, code, mh in prepared
        ]
        _OrmSession.execute(
            self.session,
            _text(
                "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
                "VALUES (:checksum, :names, :code, :minhash, :tags, :collection)"
            ),
            rows,
        )
        self.session.commit()
        expected = {cs: mh for cs, _n, _code, mh in prepared}
        pools: list[_CountingExecutor] = []

        def make_pool(*_args: object, **_kwargs: object) -> _CountingExecutor:
            pool = _CountingExecutor()
            pools.append(pool)
            return pool

        with patch("concurrent.futures.ProcessPoolExecutor", make_pool):
            result = db_reindex(self.session, ngram_size=3, batch_size=5, jobs=4)
        self.assertEqual(len(pools[0].submitted), 2, "parallel path must submit both short bands")
        self.assertEqual(
            [len(band) for band in pools[0].submitted],
            [5, 1],
            "parallel path submitted band sizes differ from batch_size=5 over 6 rows",
        )
        flat_submitted = [code for band in pools[0].submitted for code in band]
        expected_submission = [
            code for _cs, code in sorted(zip((p[0] for p in prepared), codes, strict=True))
        ]
        self.assertEqual(
            flat_submitted,
            expected_submission,
            "parallel path bands do not cover every row once, in keyset order",
        )
        self.assertEqual(len(flat_submitted), len(set(flat_submitted)), "a row ran in two bands")
        self.assertEqual(result["num_reindexed"], 6)
        self.session.expire_all()
        stored_rows = self.session.exec(_select(_Snippet.checksum, _Snippet.minhash)).all()
        self.assertEqual(len(stored_rows), 6, "stored row count != submitted cases")
        stored = dict(stored_rows)
        self.assertEqual(stored, expected)
        db_reindex(self.session, ngram_size=3, batch_size=5, jobs=1)
        self.session.expire_all()
        sequential_rows = self.session.exec(_select(_Snippet.checksum, _Snippet.minhash)).all()
        self.assertEqual(len(sequential_rows), 6)
        sequential = dict(sequential_rows)
        self.assertEqual(sequential, stored)
        self.assertEqual(sequential, expected)

    def test_parallel_reindex_broken_pool_heals_sequentially(self):
        """A pool that raises on submit heals with the one-thread bytes.

        Mirrors the PostgreSQL twin for DuckDB's single-commit apply
        path (``commit_interval`` is 0 off SQLite): ``_db_reindex``
        catches a pool failure, rolls back, and redoes every batch
        sequentially.  A heal that skipped a batch after the rollback
        -- or left a stale row behind -- passes both happy-path shapes
        above, so this one makes every ``submit`` raise and requires
        the healed table to match the recomputation byte-for-byte and
        the ``jobs=1`` control over the same stale seed.  The seeded
        stale blobs make an unwritten row visible, and the recording
        pool proves the parallel path was attempted (else the test
        compares one-thread code with itself).
        """
        import json as _json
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
        raw_prepared = [snippet_prepare(f"fn_{i}", c, 3) for i, c in enumerate(codes)]
        self.assertTrue(
            all(p is not None for p in raw_prepared),
            "snippet_prepare returned None; refusing a reindex over fewer than 31 cases",
        )
        prepared = [p for p in raw_prepared if p]
        self.assertEqual(len(prepared), 31)
        self.assertEqual(
            len({p[3] for p in prepared}),
            31,
            "distinctness: expected blobs collapsed; heal compare would be vacuous",
        )
        self.assertEqual(
            len({p[0] for p in prepared}), 31, "duplicate checksum collapsed reindex cases"
        )
        expected = {cs: mh for cs, _n, _code, mh in prepared}

        def seed_stale() -> None:
            _OrmSession.execute(self.session, _text("DELETE FROM snippet"))
            self.session.commit()
            rows = [
                {
                    "checksum": cs,
                    "names": _json.dumps([name]),
                    "code": code,
                    "minhash": mh[:8] + bytes([mh[8] ^ 0xFF]) + mh[9:],
                    "tags": "[]",
                    "collection": None,
                }
                for cs, name, code, mh in prepared
            ]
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

            def __enter__(self) -> Self:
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
        # The parallel path really was attempted: a pool never
        # constructed would leave this empty and compare one-thread
        # code with itself.
        self.assertEqual(len(pools), 1)
        # Exactly one submit: the first raise leaves the pool loop for
        # the sequential heal, so a second submit means the loop kept
        # feeding batches to a broken pool and counted them as pooled
        # work. A >=1 floor passed both a pool attempted for only part
        # of the batches and one that retried every batch before
        # healing, timing a different path than the heal it names.
        self.assertEqual(pools[0].submitted, 1)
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

    def test_literal_builder_roundtrips_arbitrary_text(self):
        """Randomized round-trip through the DuckDB SQL literal builder.

        The multi-VALUES fast path interpolates user text into SQL, so the
        escaping must survive arbitrary strings: quotes, backslashes,
        unicode, and control characters must all round-trip exactly, and
        never break out of the literal.
        """
        from hypothesis import given, settings
        from hypothesis import strategies as st
        from sqlmodel import text as sqltext

        from resembl.core import _insert_snippet_rows

        arbitrary = st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs",),  # no surrogates
                blacklist_characters="\x00",  # NUL cannot appear in filenames
            ),
            max_size=200,
        )
        checksum = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)
        # collection.name is VARCHAR(128) and the FK target, so the random
        # collection value must fit that bound (the snippet column itself
        # is TEXT, but the parent row is not).  Empty is excluded: the
        # application rejects empty collection names, and the ck_collection_name
        # CHECK now enforces the same at the database level.
        col_strategy = st.none() | st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs",),
                blacklist_characters="\x00",
            ),
            min_size=1,
            max_size=20,
        )

        # Code must carry a non-whitespace character: the application
        # lexes empty/whitespace-only code to no row, and ck_snippet_code
        # now enforces the same at the database level (the sibling of the
        # empty-collection exclusion in col_strategy below).
        code_strategy = st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs",),
                blacklist_characters="\x00",
            ),
            min_size=1,
            max_size=200,
        ).filter(lambda s: s.strip(" \t\n\r"))

        # One TextClause per literal statement, reused for every example:
        # sqltext() construction parses the literal on each call.  The
        # literals are verbatim copies of the inline sqltext(...) calls
        # this replaces; the {"c": checksum} / {"n": col} params stay
        # per-example because they carry the example's values.
        _delete_snippet = sqltext("DELETE FROM snippet WHERE checksum = :c")
        _insert_collection = sqltext(
            "INSERT INTO collection (name, description, created_at) "
            "VALUES (:n, '', '2024-01-01T00:00:00+00:00')"
        )
        _select_snippet = sqltext(
            "SELECT names, code, minhash, collection FROM snippet WHERE checksum = :c"
        )

        @given(
            code=code_strategy,
            name=arbitrary,
            checksum=checksum,
            # Non-empty: ck_snippet_minhash (octet_length > 0) rejects an
            # empty fingerprint, as every production writer packs one.
            blob=st.binary(min_size=1, max_size=64),
            col=col_strategy,
        )
        # No deadline: each example is a real DuckDB commit round-trip, so
        # wall-clock speed is a property of the machine and its load, not of
        # the escaping under test.  Under load the default 200ms deadline
        # failed the run at 396ms.
        @settings(max_examples=60, deadline=None)
        def _roundtrip(code, name, checksum, blob, col):
            # Hypothesis shrinks toward degenerate values (e.g. an all-zeros
            # checksum), which can repeat across examples — clear any prior
            # row with this checksum so each example is self-contained.
            # One commit per example, not three: the delete, the parent
            # collection insert and the snippet insert are now flushed
            # into the single transaction the snippet commit closes.
            # The prior-row delete proved to be dead work when it ran
            # uncommitted in the same transaction -- DuckDB's FK check
            # against the last committed snapshot would still see the
            # prior row -- so the delete keeps its own commit only when
            # it actually removed a row (``rowcount``); the common
            # fresh-checksum path then pays one commit per example
            # instead of three, which at 60 examples was the test's
            # whole wall time under load.
            from sqlalchemy.exc import IntegrityError

            deleted = OrmSession.execute(self.session, _delete_snippet, {"c": checksum})
            # ty: ignore[missing-attribute]: DML Result carries rowcount at runtime
            if deleted.rowcount:
                self.session.commit()
            # snippet.collection is a foreign key to collection.name, so a
            # non-null collection needs its parent row first; repeat
            # examples may reuse the same name, hence the duplicate guard.
            if col is not None:
                # Duplicate-name only: a broad ``except Exception`` here
                # also swallowed escaping/bind failures in the INSERT
                # itself, then the snippet insert failed later -- or,
                # worse, passed against a collection row left by an
                # earlier example -- hiding the very escaping bug this
                # test exists to surface.  Anything but the expected
                # duplicate must fail the example.  The parent insert
                # is flushed, not committed (see above); a duplicate
                # rolls back only this example's uncommitted work, and
                # the delete+snippet path below re-runs from a clean
                # session state on the next example.
                try:
                    OrmSession.execute(self.session, _insert_collection, {"n": col})
                    self.session.flush()
                except IntegrityError:
                    self.session.rollback()
                    # The rollback undid the delete above as well; redo
                    # it (flushed) so the snippet insert below cannot
                    # collide with a prior row on this checksum.
                    OrmSession.execute(self.session, _delete_snippet, {"c": checksum})
                    self.session.flush()
            # Go through the real production fast path — this is the exact
            # statement builder that import/merge use, so escaping bugs (and
            # text() bind-marker misreads of literal ``$1`` / ``:0``) surface
            # here rather than in a hand-rolled replica.
            # json.dumps([name]) was computed twice per example (stored row
            # and its assertion below); bound once, used for both.
            names_json = json.dumps([name])
            _insert_snippet_rows(
                self.session,
                [
                    {
                        "checksum": checksum,
                        "names": names_json,
                        "code": code,
                        "minhash": blob,
                        "tags": "[]",
                        "collection": col,
                    }
                ],
            )
            self.session.commit()
            row = OrmSession.execute(self.session, _select_snippet, params={"c": checksum}).one()
            self.assertEqual(row[0], names_json)
            self.assertEqual(row[1], code)
            self.assertEqual(bytes(row[2]), blob)
            self.assertEqual(row[3], col)

        # Arguments are injected by hypothesis's @given decorator.
        _roundtrip()  # pylint: disable=no-value-for-parameter

    def test_snippet_and_collection_delete_after_index_build(self):
        """Deletes work on DuckDB after an index build (the cycle above never deletes).

        DuckDB rejects ``ON DELETE`` actions, and its spare FKs are
        checked against the last committed snapshot, so the
        same-transaction child cleanup in ``snippet_delete`` (bucket
        purge + version delete, one commit) and ``collection_delete``
        (bulk unassign, then delete) both failed with "still
        referenced by a foreign key in a different table" despite the
        children being gone.  DuckDB tables therefore carry no FKs
        (see ``_fk_constraints_stripped``); the explicit cleanup is
        the enforcement, and this pins that it leaves no orphans and
        still unassigns collection members.
        """
        from sqlmodel import select

        from resembl.cache import lsh_index_build
        from resembl.core import (
            collection_add_snippet,
            collection_create,
            collection_delete,
            snippet_add_batch,
            snippet_delete,
            snippet_get,
            snippet_prepare,
        )
        from resembl.models import LSHBucket

        items = [
            snippet_prepare(f"f{i}", f"push ebx\nmov eax, {i}\npop ebx\nret", 3) for i in range(5)
        ]
        prepared = [item for item in items if item]
        self.assertEqual(len(prepared), 5)
        snippet_add_batch(self.session, prepared)
        self.assertIsNotNone(lsh_index_build(self.session, 0.5, 128))

        doomed = prepared[1][0]
        self.assertTrue(snippet_delete(self.session, doomed))
        self.assertIsNone(snippet_get(self.session, doomed))
        orphans = self.session.exec(select(LSHBucket).where(LSHBucket.checksum == doomed)).all()
        self.assertEqual(orphans, [])

        keep = prepared[0][0]
        collection_create(self.session, "c1")
        collection_add_snippet(self.session, "c1", keep)
        stored = snippet_get(self.session, keep)
        assert stored is not None
        self.assertEqual(stored.collection, "c1")
        self.assertTrue(collection_delete(self.session, "c1"))
        self.session.expire_all()
        stored = snippet_get(self.session, keep)
        assert stored is not None
        self.assertIsNone(stored.collection)


if __name__ == "__main__":
    unittest.main()
