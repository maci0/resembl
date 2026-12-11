"""The index migration ``db_create`` runs, as the SQL a MySQL server would receive.

No MySQL server runs in the unit suite (``tests/test_mysql_integration.py`` needs
``RESEMBL_TEST_MYSQL_URL`` and builds its schema without ``db_create``), so these
tests compile each statement with SQLAlchemy's MySQL dialect and compare the text.
"""

import contextlib
import unittest
from typing import cast

from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from resembl.database import _ensure_indexes


class _MySQLRecorder:
    """Stands in for a MySQL engine: records each statement compiled for MySQL."""

    def __init__(self, fail_with: int | None = None) -> None:
        self.dialect = mysql.dialect()
        self.sent: list[str] = []
        self._fail_with = fail_with

    @contextlib.contextmanager
    def begin(self):
        yield self

    def execute(self, statement, params=None):  # pylint: disable=unused-argument
        self.sent.append(" ".join(str(statement.compile(dialect=self.dialect)).split()))
        if self._fail_with is not None:
            raise OperationalError(self.sent[-1], {}, Exception(self._fail_with, "refused"))
        return self

    def all(self):
        """Recorder results read as empty, so every named constraint is missing."""
        return []


class TestEnsureIndexesOnMySQL(unittest.TestCase):
    def test_statements_are_mysql_ddl(self):
        """MySQL has no CREATE INDEX IF NOT EXISTS, needs a TEXT prefix length,
        and DROP INDEX names its table."""
        engine = _MySQLRecorder()
        _ensure_indexes(cast("Engine", engine))
        self.assertEqual(
            engine.sent,
            [
                (
                    "CREATE INDEX ix_snippetversion_checksum_created "
                    "ON snippetversion (snippet_checksum, created_at(32))"
                ),
                "CREATE INDEX ix_snippet_collection_checksum ON snippet (collection, checksum)",
                "CREATE INDEX ix_lsh_bucket_checksum ON lsh_bucket (checksum)",
                "DROP INDEX ix_snippet_collection ON snippet",
                "DROP INDEX ix_snippetversion_snippet_checksum ON snippetversion",
                (
                    "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND CONSTRAINT_TYPE = 'CHECK'"
                ),
                "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_id CHECK (id = 1)",
                "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_num_perm CHECK (num_perm >= 1)",
                (
                    "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_threshold "
                    "CHECK (threshold >= 0 AND threshold <= 1)"
                ),
                (
                    "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME, DELETE_RULE "
                    "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                    "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s"
                ),
                (
                    "SELECT CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_COLUMN_NAME "
                    "FROM information_schema.KEY_COLUMN_USAGE "
                    "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND REFERENCED_TABLE_NAME IS NOT NULL ORDER BY ORDINAL_POSITION"
                ),
                (
                    "ALTER TABLE snippet ADD CONSTRAINT fk_snippet_collection "
                    "FOREIGN KEY (collection) REFERENCES collection (name) ON DELETE SET NULL"
                ),
                (
                    "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME, DELETE_RULE "
                    "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                    "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s"
                ),
                (
                    "SELECT CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_COLUMN_NAME "
                    "FROM information_schema.KEY_COLUMN_USAGE "
                    "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND REFERENCED_TABLE_NAME IS NOT NULL ORDER BY ORDINAL_POSITION"
                ),
                (
                    "ALTER TABLE snippetversion ADD CONSTRAINT fk_snippetversion_snippet_checksum "
                    "FOREIGN KEY (snippet_checksum) REFERENCES snippet (checksum) ON DELETE CASCADE"
                ),
                (
                    "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND CONSTRAINT_TYPE = 'CHECK'"
                ),
                (
                    "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME, DELETE_RULE "
                    "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                    "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s"
                ),
                (
                    "SELECT CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_COLUMN_NAME "
                    "FROM information_schema.KEY_COLUMN_USAGE "
                    "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND REFERENCED_TABLE_NAME IS NOT NULL ORDER BY ORDINAL_POSITION"
                ),
                "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_band CHECK (band >= 0)",
                (
                    "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_bucket "
                    "CHECK (length(bucket) > 0)"
                ),
                (
                    "ALTER TABLE lsh_bucket ADD CONSTRAINT fk_lsh_bucket_checksum "
                    "FOREIGN KEY (checksum) REFERENCES snippet (checksum) ON DELETE CASCADE"
                ),
            ],
        )

    def test_index_already_as_wanted_is_not_an_error(self):
        """1061 (key name exists) and 1091 (nothing to drop) are MySQL's IF [NOT] EXISTS.

        The recorder fails every statement with *code*, so exact text and
        order are pinned here, not just a count: a bare length check
        passes a migration that drops the indexes before creating them,
        or swaps a create for a drop, as long as the statements run.
        """
        expected = [
            (
                "CREATE INDEX ix_snippetversion_checksum_created "
                "ON snippetversion (snippet_checksum, created_at(32))"
            ),
            "CREATE INDEX ix_snippet_collection_checksum ON snippet (collection, checksum)",
            "CREATE INDEX ix_lsh_bucket_checksum ON lsh_bucket (checksum)",
            "DROP INDEX ix_snippet_collection ON snippet",
            "DROP INDEX ix_snippetversion_snippet_checksum ON snippetversion",
            (
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                "AND CONSTRAINT_TYPE = 'CHECK'"
            ),
            "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_id CHECK (id = 1)",
            "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_num_perm CHECK (num_perm >= 1)",
            (
                "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_threshold "
                "CHECK (threshold >= 0 AND threshold <= 1)"
            ),
            (
                "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME, DELETE_RULE "
                "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s"
            ),
            (
                "ALTER TABLE snippet ADD CONSTRAINT fk_snippet_collection "
                "FOREIGN KEY (collection) REFERENCES collection (name) ON DELETE SET NULL"
            ),
            (
                "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME, DELETE_RULE "
                "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s"
            ),
            (
                "ALTER TABLE snippetversion ADD CONSTRAINT fk_snippetversion_snippet_checksum "
                "FOREIGN KEY (snippet_checksum) REFERENCES snippet (checksum) ON DELETE CASCADE"
            ),
            (
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                "AND CONSTRAINT_TYPE = 'CHECK'"
            ),
            (
                "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME, DELETE_RULE "
                "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s"
            ),
            "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_band CHECK (band >= 0)",
            "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_bucket CHECK (length(bucket) > 0)",
            (
                "ALTER TABLE lsh_bucket ADD CONSTRAINT fk_lsh_bucket_checksum "
                "FOREIGN KEY (checksum) REFERENCES snippet (checksum) ON DELETE CASCADE"
            ),
        ]
        for code in (1061, 1091):
            with self.subTest(code=code):
                engine = _MySQLRecorder(fail_with=code)
                _ensure_indexes(cast("Engine", engine))
                self.assertEqual(engine.sent, expected)
        with self.assertRaises(OperationalError):
            _ensure_indexes(cast("Engine", _MySQLRecorder(fail_with=1146)))  # no such table


class TestTableEnsureBackfillsIndexes(unittest.TestCase):
    """The serve-path fallback must apply the same index migration as ``db_create``.

    ``create_all`` is check-first: on a database created before an index
    existed it creates missing tables but never the missing index, so
    opening such a database only through ``table_ensure`` (``serve``)
    left ``get_by_collection`` a full scan indefinitely.
    """

    def test_table_ensure_creates_indexes_on_existing_database(self):
        import tempfile

        from sqlmodel import Session, text

        from resembl.database import create_db_engine
        from resembl.lsh import table_ensure

        with tempfile.TemporaryDirectory() as tmp:
            engine = create_db_engine(f"sqlite:///{tmp}/old.db")
            # Old-schema database: tables exist, the model's indexes do not.
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "CREATE TABLE snippet (checksum VARCHAR(64) NOT NULL, "
                        "names TEXT NOT NULL, code TEXT NOT NULL, minhash BLOB NOT NULL, "
                        "tags TEXT NOT NULL, collection VARCHAR(128), "
                        "PRIMARY KEY (checksum), "
                        "FOREIGN KEY(collection) REFERENCES collection (name))"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TABLE collection (name VARCHAR(128) NOT NULL, "
                        "description TEXT NOT NULL, created_at TEXT NOT NULL, "
                        "PRIMARY KEY (name))"
                    )
                )
            with Session(engine) as session:
                table_ensure(session)
                indexes = {
                    row[0]
                    for row in session.connection()
                    .execute(
                        text(
                            "SELECT name FROM sqlite_master WHERE type='index' "
                            "AND tbl_name='snippet'"
                        )
                    )
                    .all()
                }
                self.assertIn("ix_snippet_collection_checksum", indexes)
                plan = " ".join(
                    row[-1]
                    for row in session.connection()
                    .execute(
                        text(
                            "EXPLAIN QUERY PLAN SELECT * FROM snippet "
                            "WHERE collection = 'c1' ORDER BY checksum"
                        )
                    )
                    .all()
                )
                self.assertIn("SEARCH snippet USING INDEX ix_snippet_collection_checksum", plan)
            engine.dispose()

    def test_index_clear_removes_meta_before_dropping_buckets(self):
        """A crash mid-clear must not leave meta claiming a complete index.

        Crashing at the recreate step (``table_ensure`` raising stands in
        for the process dying there) must already have cleared the meta
        row: with meta cleared last instead, the crash left ``lsh_meta``
        advertising a complete index over a dropped ``lsh_bucket``, and
        ``find`` trusted it and silently returned no matches.
        """
        import tempfile
        from unittest.mock import patch

        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine
        from resembl.lsh import lsh_index_clear, lsh_meta_get, lsh_meta_set

        with tempfile.TemporaryDirectory() as tmp:
            engine = create_db_engine(f"sqlite:///{tmp}/idx.db")
            with Session(engine) as session:
                SQLModel.metadata.create_all(engine)
                lsh_meta_set(session, 0.7, 128)
                self.assertIsNotNone(lsh_meta_get(session))
                with patch(
                    "resembl.lsh.table_ensure", side_effect=RuntimeError("crash at recreate")
                ):
                    with self.assertRaises(RuntimeError):
                        lsh_index_clear(session)
                session.rollback()
                self.assertIsNone(lsh_meta_get(session))
            engine.dispose()


class TestLSHBucketChecks(unittest.TestCase):
    """``lsh_bucket`` band/bucket shape is a database invariant, not a writer convention."""

    def test_corrupt_bucket_rows_are_rejected(self):
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine
        from resembl.models import LSHBucket, Snippet

        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Snippet(checksum="a" * 64, names="[]", code="ret", minhash=b"x", tags="[]"))
            session.commit()
            for band, bucket in ((-1, "ab"), (0, "")):
                session.add(LSHBucket(band=band, bucket=bucket, checksum="a" * 64))
                with self.assertRaises(IntegrityError):
                    session.commit()
                session.rollback()
            session.add(LSHBucket(band=0, bucket="ab", checksum="a" * 64))
            session.commit()
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
