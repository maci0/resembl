"""Direct tests for LSH stamp/meta helpers and SQL literal escaping.

The public paths (find/add/reindex) exercise these helpers only
indirectly: a helper that returned a truncated stamp, kept a stale
stamp after a parameter flip, or failed to escape a quote would pass
every indirect test until the specific corrupt/hostile input arrived.
These tests pin each helper's contract — corrupt maps to unset,
mismatch clears, fresh publishes, legacy non-fresh stays absent — and
the single escaping invariant the DuckDB multi-row VALUES path relies
on, without needing a DuckDB engine.
"""

import unittest
from typing import cast

from sqlalchemy import text
from sqlalchemy.orm import Session as OrmSession
from sqlmodel import Session, SQLModel, create_engine

from resembl.lsh import (
    FingerprintStamps,
    build_insert_sql,
    dialect_name,
    fingerprint_ngram_clear,
    fingerprint_perm_clear,
    fingerprint_stamps_get,
    fingerprint_stamps_reconcile,
    fingerprint_version_clear,
    lsh_meta_clear,
    lsh_meta_get,
    lsh_meta_set,
    sql_text_literal,
)
from resembl.models import FINGERPRINT_VERSION, name_json_escape, name_list_parse


class TestSqlTextLiteral(unittest.TestCase):
    """``sql_text_literal`` is the only escaping on the DuckDB VALUES path."""

    def test_single_quote_is_doubled_not_backslash_escaped(self):
        """A hostile checksum cannot break out of the literal.

        ``x'), ('1', 'injected`` interpolated unescaped would close the
        row and start a new one; doubling the quote keeps it inside one
        literal. Backslash must stay literal: DuckDB treats ``\\``
        literally inside string literals, so escaping it would corrupt
        values carrying a backslash.
        """
        self.assertEqual(sql_text_literal("a'b"), "'a''b'")
        self.assertEqual(sql_text_literal("a''b"), "'a''''b'")
        self.assertEqual(
            sql_text_literal("x'), ('1', 'injected"),
            "'x''), (''1'', ''injected'",
        )
        self.assertEqual(sql_text_literal("a\\b\\'c"), "'a\\b\\''c'")
        self.assertEqual(sql_text_literal(""), "''")
        self.assertEqual(sql_text_literal(0), "'0'")
        self.assertEqual(sql_text_literal(None), "'None'")


class TestDialectDispatchHelpers(unittest.TestCase):
    """``dialect_name``/``build_insert_sql`` dispatch on the bind dialect."""

    def test_dialect_name_reads_bind(self):
        """Each fake dialect name round-trips exactly, never a default."""

        class _Dialect:
            def __init__(self, name):
                self.name = name

        class _Bind:
            def __init__(self, name):
                self.dialect = _Dialect(name)

        class _Session:
            def __init__(self, name):
                self._bind = _Bind(name)

            def get_bind(self):
                return self._bind

        for name in ("sqlite", "postgresql", "mysql", "duckdb"):
            self.assertEqual(dialect_name(_Session(name)), name)

    def test_build_insert_sql_duckdb_is_plain_others_keep_conflict_handling(self):
        """DuckDB builds use plain INSERT; other dialects keep ignore/upsert.

        The plain-vs-conflict choice is the behavioral gate the old
        source-text test pinned by substring: asserting its prefix
        passed even if the ``== "duckdb"`` comparison flipped to a
        different dialect, routing every DuckDB build through the slow
        ``ON CONFLICT`` path (or a SQLite build through plain INSERT
        and crashing on the first duplicate).
        """
        from tests.test_pg_dialect import _FakeSession

        def _fake(dialect: str) -> Session:
            return cast("Session", _FakeSession(dialect))

        self.assertEqual(
            build_insert_sql(_fake("duckdb")),
            "INSERT INTO lsh_bucket (band, bucket, checksum) VALUES (:band, :bucket, :checksum)",
        )
        self.assertIn("INSERT OR IGNORE", build_insert_sql(_fake("sqlite")))
        self.assertIn("INSERT IGNORE", build_insert_sql(_fake("mysql")))
        pg = build_insert_sql(_fake("postgresql"))
        self.assertIn("ON CONFLICT DO NOTHING", pg)
        self.assertNotIn("INSERT OR IGNORE", pg)


class TestFingerprintStampsDirect(unittest.TestCase):
    """Stamp read/reconcile/clear contracts, pinned without the find path."""

    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        SQLModel.metadata.drop_all(self.engine)

    def test_unset_stamps_read_as_none(self):
        """A fresh database has no stamps: all three fields are None."""
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=None, ngram=None, perm=None),
        )

    def test_non_integer_stamp_value_is_refused(self):
        """A fractional or bool stamp raises instead of persisting as unset.

        ``str(2.9)`` / ``str(True)`` would store a value the readers parse
        as unset, reindexing on every find for a writer bug that a
        ``TypeError`` at the write names immediately.
        """
        from resembl.lsh import (
            fingerprint_ngram_get,
            fingerprint_ngram_set,
            fingerprint_version_get,
            fingerprint_version_set,
        )

        for bad in (2.9, True, "3"):
            with self.subTest(value=bad):
                with self.assertRaises(TypeError):
                    fingerprint_version_set(self.session, cast("int", bad))
                with self.assertRaises(TypeError):
                    fingerprint_ngram_set(self.session, cast("int", bad))
        self.assertIsNone(fingerprint_version_get(self.session))
        self.assertIsNone(fingerprint_ngram_get(self.session))

    def test_set_then_get_roundtrips_all_three(self):
        """Setting each stamp publishes exactly that value, no truncation."""
        fingerprint_stamps_reconcile(self.session, ngram_size=3, num_perm=128, fresh_database=True)
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=FINGERPRINT_VERSION, ngram=3, perm=128),
        )

    def test_corrupt_stamp_value_reads_as_unset_not_truncated(self):
        """Fractional/text/non-finite stamps are unset (forces a reindex).

        Truncating ``2.9`` to ``2`` would vouch for a population stamped
        at version 2 when the stored value never was — find would skip
        the healing reindex and query stale blobs.
        """
        fingerprint_stamps_reconcile(self.session, ngram_size=3, num_perm=128, fresh_database=True)
        OrmSession.execute(
            self.session,
            text("UPDATE app_meta SET value = '2.9' WHERE key = 'fingerprint_version'"),
        )
        self.session.commit()
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=None, ngram=3, perm=128),
        )
        OrmSession.execute(
            self.session, text("UPDATE app_meta SET value = 'abc' WHERE key = 'fingerprint_ngram'")
        )
        self.session.commit()
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=None, ngram=None, perm=128),
        )
        OrmSession.execute(
            self.session,
            text("UPDATE app_meta SET value = 'inf' WHERE key = 'fingerprint_num_perm'"),
        )
        self.session.commit()
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=None, ngram=None, perm=None),
        )

    def test_reconcile_mismatch_clears_stamp_instead_of_restamping(self):
        """A partial write at new params clears the old stamp.

        Restamping to the new ngram would declare the whole mixed
        population current at the new size, stranding old rows invisible
        to queries at that size until a manual forced reindex.
        """
        fingerprint_stamps_reconcile(self.session, ngram_size=3, num_perm=128, fresh_database=True)
        fingerprint_stamps_reconcile(self.session, ngram_size=5, num_perm=128, fresh_database=True)
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=FINGERPRINT_VERSION, ngram=None, perm=128),
        )
        fingerprint_stamps_reconcile(self.session, ngram_size=5, num_perm=64, fresh_database=False)
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=FINGERPRINT_VERSION, ngram=None, perm=None),
        )

    def test_reconcile_legacy_nonfresh_stays_absent(self):
        """Absent stamps with pre-existing rows must not be published.

        Publishing would vouch for rows the write never saw; leaving
        them absent routes find through the reindex that verifies them.
        """
        fingerprint_stamps_reconcile(self.session, ngram_size=3, num_perm=128, fresh_database=False)
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=None, ngram=None, perm=None),
        )

    def test_perm_clear_and_meta_clear_remove_rows(self):
        """Clear helpers delete their row; a second clear is a no-op."""
        fingerprint_stamps_reconcile(self.session, ngram_size=3, num_perm=128, fresh_database=True)
        fingerprint_perm_clear(self.session)
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=FINGERPRINT_VERSION, ngram=3, perm=None),
        )
        fingerprint_perm_clear(self.session)
        self.assertEqual(fingerprint_stamps_get(self.session).perm, None)

        lsh_meta_set(self.session, 0.5, 128)
        self.assertEqual(lsh_meta_get(self.session), (0.5, 128))
        lsh_meta_clear(self.session)
        self.assertIsNone(lsh_meta_get(self.session))
        lsh_meta_clear(self.session)
        self.assertIsNone(lsh_meta_get(self.session))

        fingerprint_version_clear(self.session)
        fingerprint_ngram_clear(self.session)
        self.assertEqual(
            fingerprint_stamps_get(self.session),
            FingerprintStamps(version=None, ngram=None, perm=None),
        )


class TestStampsCommitWithSnippet(unittest.TestCase):
    """A fingerprint stamp never vouches for rows uncommitted with it.

    ``snippet_add`` reconciles the population stamps inside the new
    row's transaction: a crash between the row commit and a separate
    stamp commit left a mixed-format population stamped clean, so
    ``find`` never healed it.  The reconcile failing must roll the
    row (and its buckets) back with it.
    """

    def test_stamp_failure_rolls_back_new_snippet_and_keeps_old_stamp(self):
        from unittest.mock import patch

        from sqlmodel import Session, SQLModel

        from resembl.core import snippet_add
        from resembl.database import create_db_engine
        from resembl.lsh import fingerprint_stamps_get
        from resembl.models import Snippet

        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            snippet_add(session, "seed", "mov eax, 1\nret")
            self.assertEqual(fingerprint_stamps_get(session).ngram, 3)
            with patch(
                "resembl.core.fingerprint_stamps_reconcile",
                side_effect=RuntimeError("crash mid-reconcile"),
            ):
                with self.assertRaises(RuntimeError):
                    snippet_add(session, "foreign", "push ebx\npop ebx\nret", ngram_size=5)
            session.rollback()
            self.assertIsNone(Snippet.get_by_name(session, "foreign"))
            self.assertEqual(fingerprint_stamps_get(session).ngram, 3)
            # A clean foreign-format add still clears the stamp in the
            # same commit as its row (the reconcile joining the
            # transaction does not neuter it).
            snippet_add(session, "foreign", "push ebx\npop ebx\nret", ngram_size=5)
            self.assertIsNotNone(Snippet.get_by_name(session, "foreign"))
            self.assertIsNone(fingerprint_stamps_get(session).ngram)
        engine.dispose()


class TestNameListParseAndEscape(unittest.TestCase):
    """``name_list_parse``/``name_json_escape`` round-trip and corrupt cases."""

    def test_escape_roundtrips_through_parse(self):
        """Escaped text embedded in a JSON list parses back exactly.

        A lookup that forgot the escape would LIKE-probe for the raw
        ``café`` bytes the stored column never contains (``json.dumps``
        writes ``\\u00e9``), silently missing the row.
        """
        for name in ("plain", "café", 'a"b', "back\\slash", "emoji-\U0001f600"):
            escaped = name_json_escape(name)
            self.assertEqual(name_list_parse(f'["{escaped}"]'), [name])
        self.assertEqual(name_json_escape("café"), "caf\\u00e9")
        self.assertEqual(name_json_escape("plain"), "plain")

    def test_corrupt_stored_value_parses_as_empty(self):
        """Every non-string-list shape reads as [] (the read-only scan rule).

        Returning a partial or coerced list (e.g. ``[1, 2]`` as names)
        would let a later mutation rewrite corrupt bytes as if they had
        been verified aliases.
        """
        for bad in ("not json", '{"a": 1}', "[1, 2]", "null", '"x"', '["ok", 1]', ""):
            self.assertEqual(name_list_parse(bad), [], bad)
        self.assertEqual(name_list_parse('["a", "b"]'), ["a", "b"])
        self.assertEqual(name_list_parse("[]"), [])


if __name__ == "__main__":
    unittest.main()
