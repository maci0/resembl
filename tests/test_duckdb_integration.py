"""DuckDB integration test — runs when ``duckdb-engine`` is installed.

DuckDB is embedded (no server), so this runs in the normal test suite once
the ``duckdb`` / ``duckdb-engine`` packages are present (they are dev
dependencies), exercising the full import -> build -> find -> reindex cycle
against a real DuckDB engine.
"""

import json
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
except ImportError:
    _HAS_DUCKDB = False


@unittest.skipUnless(_HAS_DUCKDB, "duckdb / duckdb-engine not installed")
class TestDuckDBIntegration(unittest.TestCase):
    """Full cycle against a real DuckDB database."""

    def setUp(self):
        from sqlmodel import Session, SQLModel, create_engine

        _fd, self._db = tempfile.mkstemp(suffix=".duckdb")
        os.close(_fd)
        # DuckDB refuses a pre-existing empty file (see test_scaling).
        os.unlink(self._db)
        self.engine = create_engine(f"duckdb:///{self._db}")
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        self.engine.dispose()
        if os.path.exists(self._db):
            os.remove(self._db)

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
        self.assertGreater(num_candidates, 0)
        self.assertEqual(len(matches), 5)
        self.assertIsNotNone(lsh_meta_get(self.session))

        result = db_reindex(self.session, jobs=1)
        self.assertEqual(result["num_reindexed"], 50)

        num_candidates, matches = snippet_find_matches(
            self.session, "push ebx\nmov eax, 5\npop ebx\nret", top_n=5
        )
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
        # is TEXT, but the parent row is not).
        col_strategy = st.none() | st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs",),
                blacklist_characters="\x00",
            ),
            max_size=20,
        )

        @given(
            code=arbitrary,
            name=arbitrary,
            checksum=checksum,
            blob=st.binary(max_size=64),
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
            OrmSession.execute(
                self.session, sqltext("DELETE FROM snippet WHERE checksum = :c"), {"c": checksum}
            )
            self.session.commit()
            # snippet.collection is a foreign key to collection.name, so a
            # non-null collection needs its parent row first; repeat
            # examples may reuse the same name, hence the duplicate guard.
            if col is not None:
                try:
                    OrmSession.execute(
                        self.session,
                        sqltext(
                            "INSERT INTO collection (name, description, created_at) "
                            "VALUES (:n, '', '2024-01-01T00:00:00+00:00')"
                        ),
                        {"n": col},
                    )
                    self.session.commit()
                except Exception:
                    self.session.rollback()
            # Go through the real production fast path — this is the exact
            # statement builder that import/merge use, so escaping bugs (and
            # text() bind-marker misreads of literal ``$1`` / ``:0``) surface
            # here rather than in a hand-rolled replica.
            _insert_snippet_rows(
                self.session,
                [
                    {
                        "checksum": checksum,
                        "names": json.dumps([name]),
                        "code": code,
                        "minhash": blob,
                        "tags": "[]",
                        "collection": col,
                    }
                ],
            )
            self.session.commit()
            row = OrmSession.execute(
                self.session,
                sqltext("SELECT names, code, minhash, collection FROM snippet WHERE checksum = :c"),
                params={"c": checksum},
            ).one()
            self.assertEqual(row[0], json.dumps([name]))
            self.assertEqual(row[1], code)
            self.assertEqual(bytes(row[2]), blob)
            self.assertEqual(row[3], col)

        # Arguments are injected by hypothesis's @given decorator.
        _roundtrip()  # pylint: disable=no-value-for-parameter


if __name__ == "__main__":
    unittest.main()
