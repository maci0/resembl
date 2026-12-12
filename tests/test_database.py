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
from tests import require_value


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


# The recorder collapses every whitespace run (the tab/LF/CR literals in
# ck_*_code become single spaces), so the expected text is the split form.
_CODE_CHECK_COLLAPSED = (
    "length(replace(replace(replace(replace(code, ' ', ''), ' ', ''), ' ', ''), ' ', '')) > 0"
)
_SNIPPET_CODE_ALTER = (
    f"ALTER TABLE snippet ADD CONSTRAINT ck_snippet_code CHECK ({_CODE_CHECK_COLLAPSED})"
)
_SNIPPETVERSION_CODE_ALTER = (
    "ALTER TABLE snippetversion ADD CONSTRAINT ck_snippetversion_code "
    f"CHECK ({_CODE_CHECK_COLLAPSED})"
)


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
                    "CREATE INDEX ix_snippetversion_checksum_created_id "
                    "ON snippetversion (snippet_checksum, created_at(32), id)"
                ),
                "CREATE INDEX ix_snippet_collection_checksum ON snippet (collection, checksum)",
                "CREATE INDEX ix_lsh_bucket_checksum ON lsh_bucket (checksum)",
                "DROP INDEX ix_snippet_collection ON snippet",
                "DROP INDEX ix_snippetversion_snippet_checksum ON snippetversion",
                "DROP INDEX ix_snippetversion_checksum_created ON snippetversion",
                (
                    "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND CONSTRAINT_TYPE = 'CHECK'"
                ),
                "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_id CHECK (id = 1)",
                (
                    "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_num_perm_range "
                    "CHECK (num_perm >= 2 AND num_perm <= 4096)"
                ),
                (
                    "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_threshold "
                    "CHECK (threshold >= 0 AND threshold <= 1)"
                ),
                (
                    "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND CONSTRAINT_TYPE = 'CHECK'"
                ),
                (
                    "ALTER TABLE collection ADD CONSTRAINT ck_collection_created_at "
                    "CHECK (created_at <> '')"
                ),
                "ALTER TABLE collection ADD CONSTRAINT ck_collection_name CHECK (length(name) > 0)",
                (
                    "ALTER TABLE collection ADD CONSTRAINT ck_collection_name_len "
                    "CHECK (length(name) <= 128)"
                ),
                (
                    "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND CONSTRAINT_TYPE = 'CHECK'"
                ),
                "ALTER TABLE app_meta ADD CONSTRAINT ck_app_meta_key CHECK (length(key) > 0)",
                (
                    "ALTER TABLE app_meta ADD CONSTRAINT ck_app_meta_key_len "
                    "CHECK (length(key) <= 64)"
                ),
                "ALTER TABLE app_meta ADD CONSTRAINT ck_app_meta_value CHECK (length(value) > 0)",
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
                (
                    "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_checksum "
                    "CHECK (length(checksum) > 0)"
                ),
                (
                    "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_checksum_len "
                    "CHECK (length(checksum) <= 64)"
                ),
                (_SNIPPET_CODE_ALTER),
                (
                    "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_collection "
                    "CHECK (collection IS NULL OR length(collection) > 0)"
                ),
                (
                    "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_collection_len "
                    "CHECK (collection IS NULL OR length(collection) <= 128)"
                ),
                (
                    "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_minhash "
                    "CHECK (octet_length(minhash) > 0)"
                ),
                (
                    "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_names CHECK "
                    "(JSON_VALID(names) AND JSON_TYPE(names) = 'ARRAY' AND "
                    "(SELECT COUNT(*) FROM JSON_TABLE(names, '$[*]' COLUMNS "
                    "(kt JSON PATH '$')) jt WHERE JSON_TYPE(jt.kt) <> 'STRING') = 0)"
                ),
                (
                    "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_tags CHECK "
                    "(JSON_VALID(tags) AND JSON_TYPE(tags) = 'ARRAY' AND "
                    "(SELECT COUNT(*) FROM JSON_TABLE(tags, '$[*]' COLUMNS "
                    "(kt JSON PATH '$')) jt WHERE JSON_TYPE(jt.kt) <> 'STRING') = 0)"
                ),
                (
                    "ALTER TABLE snippet ADD CONSTRAINT fk_snippet_collection "
                    "FOREIGN KEY (collection) REFERENCES collection (name) ON DELETE SET NULL"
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
                (
                    "ALTER TABLE snippetversion ADD CONSTRAINT "
                    "ck_snippetversion_checksum CHECK (length(snippet_checksum) > 0)"
                ),
                (
                    "ALTER TABLE snippetversion ADD CONSTRAINT "
                    "ck_snippetversion_checksum_len CHECK (length(snippet_checksum) <= 64)"
                ),
                (_SNIPPETVERSION_CODE_ALTER),
                (
                    "ALTER TABLE snippetversion ADD CONSTRAINT ck_snippetversion_created_at "
                    "CHECK (created_at <> '')"
                ),
                (
                    "ALTER TABLE snippetversion ADD CONSTRAINT ck_snippetversion_minhash "
                    "CHECK (octet_length(minhash) > 0)"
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
                    "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_bucket_len "
                    "CHECK (length(bucket) <= 640)"
                ),
                (
                    "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_checksum "
                    "CHECK (length(checksum) > 0)"
                ),
                (
                    "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_checksum_len "
                    "CHECK (length(checksum) <= 64)"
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
                "CREATE INDEX ix_snippetversion_checksum_created_id "
                "ON snippetversion (snippet_checksum, created_at(32), id)"
            ),
            "CREATE INDEX ix_snippet_collection_checksum ON snippet (collection, checksum)",
            "CREATE INDEX ix_lsh_bucket_checksum ON lsh_bucket (checksum)",
            "DROP INDEX ix_snippet_collection ON snippet",
            "DROP INDEX ix_snippetversion_snippet_checksum ON snippetversion",
            "DROP INDEX ix_snippetversion_checksum_created ON snippetversion",
            (
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                "AND CONSTRAINT_TYPE = 'CHECK'"
            ),
            "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_id CHECK (id = 1)",
            (
                "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_num_perm_range "
                "CHECK (num_perm >= 2 AND num_perm <= 4096)"
            ),
            (
                "ALTER TABLE lsh_meta ADD CONSTRAINT ck_lsh_meta_threshold "
                "CHECK (threshold >= 0 AND threshold <= 1)"
            ),
            (
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                "AND CONSTRAINT_TYPE = 'CHECK'"
            ),
            (
                "ALTER TABLE collection ADD CONSTRAINT ck_collection_created_at "
                "CHECK (created_at <> '')"
            ),
            "ALTER TABLE collection ADD CONSTRAINT ck_collection_name CHECK (length(name) > 0)",
            (
                "ALTER TABLE collection ADD CONSTRAINT ck_collection_name_len "
                "CHECK (length(name) <= 128)"
            ),
            (
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                "AND CONSTRAINT_TYPE = 'CHECK'"
            ),
            "ALTER TABLE app_meta ADD CONSTRAINT ck_app_meta_key CHECK (length(key) > 0)",
            (
                "ALTER TABLE app_meta ADD CONSTRAINT ck_app_meta_key_len "
                "CHECK (length(key) <= 64)"
            ),
            "ALTER TABLE app_meta ADD CONSTRAINT ck_app_meta_value CHECK (length(value) > 0)",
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
            "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_checksum CHECK (length(checksum) > 0)",
            (
                "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_checksum_len "
                "CHECK (length(checksum) <= 64)"
            ),
            _SNIPPET_CODE_ALTER,
            (
                "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_collection "
                "CHECK (collection IS NULL OR length(collection) > 0)"
            ),
            (
                "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_collection_len "
                "CHECK (collection IS NULL OR length(collection) <= 128)"
            ),
            (
                "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_minhash "
                "CHECK (octet_length(minhash) > 0)"
            ),
            (
                "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_names CHECK "
                "(JSON_VALID(names) AND JSON_TYPE(names) = 'ARRAY' AND "
                "(SELECT COUNT(*) FROM JSON_TABLE(names, '$[*]' COLUMNS "
                "(kt JSON PATH '$')) jt WHERE JSON_TYPE(jt.kt) <> 'STRING') = 0)"
            ),
            (
                "ALTER TABLE snippet ADD CONSTRAINT ck_snippet_tags CHECK "
                "(JSON_VALID(tags) AND JSON_TYPE(tags) = 'ARRAY' AND "
                "(SELECT COUNT(*) FROM JSON_TABLE(tags, '$[*]' COLUMNS "
                "(kt JSON PATH '$')) jt WHERE JSON_TYPE(jt.kt) <> 'STRING') = 0)"
            ),
            (
                "ALTER TABLE snippet ADD CONSTRAINT fk_snippet_collection "
                "FOREIGN KEY (collection) REFERENCES collection (name) ON DELETE SET NULL"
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
                "ALTER TABLE snippetversion ADD CONSTRAINT "
                "ck_snippetversion_checksum CHECK (length(snippet_checksum) > 0)"
            ),
            (
                "ALTER TABLE snippetversion ADD CONSTRAINT "
                "ck_snippetversion_checksum_len CHECK (length(snippet_checksum) <= 64)"
            ),
            _SNIPPETVERSION_CODE_ALTER,
            (
                "ALTER TABLE snippetversion ADD CONSTRAINT ck_snippetversion_created_at "
                "CHECK (created_at <> '')"
            ),
            (
                "ALTER TABLE snippetversion ADD CONSTRAINT ck_snippetversion_minhash "
                "CHECK (octet_length(minhash) > 0)"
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
                "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_bucket_len "
                "CHECK (length(bucket) <= 640)"
            ),
            (
                "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_checksum "
                "CHECK (length(checksum) > 0)"
            ),
            (
                "ALTER TABLE lsh_bucket ADD CONSTRAINT ck_lsh_bucket_checksum_len "
                "CHECK (length(checksum) <= 64)"
            ),
            (
                "ALTER TABLE lsh_bucket ADD CONSTRAINT fk_lsh_bucket_checksum "
                "FOREIGN KEY (checksum) REFERENCES snippet (checksum) ON DELETE CASCADE"
            ),
        ]
        judged = 0
        for code in (1061, 1091):
            judged += 1
            with self.subTest(code=code):
                engine = _MySQLRecorder(fail_with=code)
                _ensure_indexes(cast("Engine", engine))
                self.assertEqual(engine.sent, expected)
        self.assertEqual(judged, 2, f"judged {judged} error codes, want 2 (table truncated?)")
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
                plan_rows = [
                    row[-1]
                    for row in session.connection()
                    .execute(
                        text(
                            "EXPLAIN QUERY PLAN SELECT * FROM snippet "
                            "WHERE collection = 'c1' ORDER BY checksum"
                        )
                    )
                    .all()
                ]
                # Exact plan, not a substring: the composite index exists
                # to serve both the equality and the ORDER BY, so joining
                # the rows and substring-matching would still pass if the
                # planner kept the SEARCH but added a TEMP B-TREE sort --
                # a regression the index was built to prevent reads green.
                # Pin the whole row list so the extra sort (or a dropped
                # SEARCH) fails here.
                self.assertEqual(
                    plan_rows,
                    ["SEARCH snippet USING INDEX ix_snippet_collection_checksum (collection=?)"],
                )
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


class TestLSHMetaChecks(unittest.TestCase):
    """lsh_meta permutation count is a database invariant (>= 2, as ResemblLSH)."""

    def test_num_perm_below_two_is_rejected(self):
        """A count of 1 is positive yet unusable; reject it fresh and after migration."""
        import os
        import tempfile

        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine, ensure_schema
        from resembl.models import LSHMeta

        judged = 0
        for legacy in (False, True):
            judged += 1
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "meta.db")
                eng = create_db_engine(f"sqlite:///{path}")
                try:
                    if legacy:
                        with eng.begin() as conn:
                            conn.exec_driver_sql(
                                "CREATE TABLE lsh_meta (id INTEGER NOT NULL, "
                                "threshold FLOAT NOT NULL, num_perm INTEGER NOT NULL, "
                                "PRIMARY KEY (id))"
                            )
                            conn.exec_driver_sql(
                                "INSERT INTO lsh_meta (id, threshold, num_perm) "
                                "VALUES (1, 0.5, 128)"
                            )
                        ensure_schema(eng)
                        # The renamed constraint lands; the retired bound is gone.
                        with eng.connect() as conn:
                            ddl = require_value(
                                conn.exec_driver_sql(
                                    "SELECT sql FROM sqlite_master WHERE type='table' "
                                    "AND name='lsh_meta'"
                                ).scalar()
                            )
                        self.assertIn("ck_lsh_meta_num_perm_range", ddl)
                        self.assertNotIn("num_perm >= 1", ddl)
                    else:
                        SQLModel.metadata.create_all(eng)
                    with Session(eng) as session:
                        session.add(LSHMeta(id=1, threshold=0.5, num_perm=1))
                        with self.assertRaises(IntegrityError):
                            session.commit()
                        session.rollback()
                        existing = session.get(LSHMeta, 1)
                        if existing is not None:
                            session.delete(existing)
                            session.commit()
                        session.add(LSHMeta(id=1, threshold=0.5, num_perm=2))
                        session.commit()
                finally:
                    eng.dispose()
        self.assertEqual(judged, 2, f"judged {judged} legacy modes, want 2 (table truncated?)")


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
            judged = 0
            for band, bucket in ((-1, "ab"), (0, "")):
                judged += 1
                session.add(LSHBucket(band=band, bucket=bucket, checksum="a" * 64))
                with self.assertRaises(IntegrityError):
                    session.commit()
                session.rollback()
            session.add(LSHBucket(band=0, bucket="ab", checksum="a" * 64))
            session.commit()
            self.assertEqual(
                judged, 2, f"judged {judged} corrupt bucket rows, want 2 (table truncated?)"
            )
        engine.dispose()


class TestSnippetListChecks(unittest.TestCase):
    """``snippet.names``/``tags`` JSON-list shape is a database invariant.

    Every reader decodes both columns as JSON string lists
    (``_name_list_decode`` raises otherwise), so a stored non-list or
    non-string-element value crashed every later read of that row while
    the neighbouring empty-string rule was enforced.  The CHECKs now
    require a valid JSON array of strings at the write.
    """

    def test_non_string_list_names_and_tags_are_rejected(self):
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel, select

        from resembl.database import create_db_engine
        from resembl.models import Snippet

        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            # Valid shapes (including the empty list) still store.
            session.add(
                Snippet(
                    checksum="a" * 64,
                    names='["one", "two"]',
                    code="ret",
                    minhash=b"x",
                    tags="[]",
                )
            )
            session.add(
                Snippet(checksum="b" * 64, names="[]", code="ret", minhash=b"x", tags='["t"]')
            )
            session.commit()
            judged = 0
            for field, bad in (
                ("names", "not-json"),
                ("names", ""),
                ("names", '{"a": 1}'),
                ("names", "[1]"),
                ("names", '["ok", 2]'),
                ("names", "[null]"),
                ("tags", "oops"),
                ("tags", '["ok", null]'),
            ):
                judged += 1
                kwargs = {
                    "checksum": "c" * 64,
                    "names": "[]",
                    "code": "ret",
                    "minhash": b"x",
                    "tags": "[]",
                }
                kwargs[field] = bad
                session.add(Snippet(**kwargs))
                with self.assertRaises(IntegrityError, msg=f"{field}={bad!r}"):
                    session.commit()
                session.rollback()
            self.assertEqual(
                judged, 8, f"judged {judged} corrupt list values, want 8 (table truncated?)"
            )
            self.assertEqual(len(session.exec(select(Snippet.checksum)).all()), 2)
        engine.dispose()


class TestPoolRecycle(unittest.TestCase):
    """Pooled engines recycle idle connections; the in-memory pool cannot take it."""

    def test_file_engine_recycles_idle_connections(self):
        import tempfile

        from resembl.database import create_db_engine

        with tempfile.TemporaryDirectory() as tmp:
            engine = create_db_engine(f"sqlite:///{tmp}/pool.db")
            try:
                self.assertEqual(engine.pool._recycle, 1800)  # pylint: disable=protected-access
                pool_timeout = engine.pool.__dict__["_timeout"]
                self.assertEqual(pool_timeout, 30)
            finally:
                engine.dispose()
        memory = create_db_engine("sqlite:///:memory:")
        try:
            # SingletonThreadPool has no recycle/timeout knobs; passing
            # either raises at engine creation, so the branch must omit both.
            self.assertEqual(memory.pool._recycle, -1)  # pylint: disable=protected-access
        finally:
            memory.dispose()

    def test_bare_and_uri_memory_urls_are_not_rejected(self):
        """`sqlite://` and `?mode=memory` spellings use SingletonThreadPool too."""
        import tempfile

        from resembl.database import create_db_engine

        judged = 0
        for url in (
            "sqlite://",
            "sqlite:///:memory:?cache=shared",
            "sqlite:///file.db?mode=memory&uri=true",
        ):
            judged += 1
            engine = create_db_engine(url)
            try:
                self.assertEqual(type(engine.pool).__name__, "SingletonThreadPool", url)
            finally:
                engine.dispose()
        self.assertEqual(judged, 3, f"judged {judged} memory URLs, want 3 (table truncated?)")
        with tempfile.TemporaryDirectory() as tmp:
            engine = create_db_engine(f"sqlite:///{tmp}/pool.db", pool_size=7, max_overflow=9)
            try:
                self.assertEqual(engine.pool.__dict__["_pool"].maxsize, 7)
            finally:
                engine.dispose()
        with self.assertRaisesRegex(ValueError, "not supported for in-memory SQLite"):
            create_db_engine("sqlite://", pool_size=5)

    def test_num_perm_above_max_and_empty_app_meta_value_are_rejected(self):
        """num_perm > 4096 and app_meta value='' can never be read back."""
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine
        from resembl.models import AppMeta, LSHMeta

        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            judged = 0
            for num_perm in (4097, 10**9):
                judged += 1
                session.add(LSHMeta(id=1, threshold=0.5, num_perm=num_perm))
                with self.assertRaises(IntegrityError, msg=f"num_perm={num_perm}"):
                    session.commit()
                session.rollback()
            self.assertEqual(
                judged, 2, f"judged {judged} oversize num_perm values, want 2 (table truncated?)"
            )
            session.add(LSHMeta(id=1, threshold=0.5, num_perm=4096))
            session.commit()
            session.add(AppMeta(key="k", value=""))
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()
            session.add(AppMeta(key="k", value="3"))
            session.commit()
        engine.dispose()


class TestEmptyCodeChecks(unittest.TestCase):
    """Whitespace-only code is unreachable by every writer; reject it at the write.

    ``_snippet_lex_tokens`` returns ``None`` for empty or whitespace-only
    code, so ``snippet_add``, the import batch path, and merge all refuse
    or skip such rows.  A raw write that lands one anyway would store a
    snippet no query can fingerprint, lex, or search — the empty-key
    checks' sibling, enforced on the code both ``snippet`` and
    ``snippetversion`` carry.
    """

    def test_blank_code_rows_are_rejected(self):
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine
        from resembl.models import Snippet, SnippetVersion

        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            # Ordinary row lands first: version history needs its parent,
            # and the checks must reject only the blank code.
            session.add(Snippet(checksum="a" * 64, names="[]", code="ret", minhash=b"x", tags="[]"))
            session.commit()
            session.add(
                SnippetVersion(
                    id=1,
                    snippet_checksum="a" * 64,
                    code="ret",
                    minhash=b"x",
                    created_at="2024-01-01",
                )
            )
            session.commit()
            judged = 0
            for code in ("", "   ", "\n\t"):
                judged += 1
                session.add(
                    Snippet(checksum="b" * 64, names="[]", code=code, minhash=b"x", tags="[]")
                )
                with self.assertRaises(IntegrityError, msg=f"snippet code={code!r}"):
                    session.commit()
                session.rollback()
                session.add(
                    SnippetVersion(
                        id=2,
                        snippet_checksum="a" * 64,
                        code=code,
                        minhash=b"x",
                        created_at="2024-01-01",
                    )
                )
                with self.assertRaises(IntegrityError, msg=f"version code={code!r}"):
                    session.commit()
                session.rollback()
            self.assertEqual(judged, 3, f"judged {judged} blank codes, want 3 (table truncated?)")
        engine.dispose()


class TestEmptyKeyChecks(unittest.TestCase):
    """Empty primary keys are unreachable by every lookup; reject them at the write."""

    def test_empty_collection_snippet_and_app_meta_keys_are_rejected(self):
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine
        from resembl.models import AppMeta, Collection, Snippet

        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        corrupt_writes = (
            lambda: Collection(name="", description="", created_at="2024-01-01T00:00:00Z"),
            lambda: Snippet(checksum="", names="[]", code="ret", minhash=b"x", tags="[]"),
            lambda: AppMeta(key="", value="x"),
        )
        with Session(engine) as session:
            judged = 0
            for write in corrupt_writes:
                judged += 1
                session.add(write())
                with self.assertRaises(IntegrityError):
                    session.commit()
                session.rollback()
            # Ordinary rows still land: the checks reject only the empty key.
            session.add(Collection(name="c1", description="", created_at="2024-01-01T00:00:00Z"))
            session.add(AppMeta(key="stamp", value="v"))
            session.add(Snippet(checksum="a" * 64, names="[]", code="ret", minhash=b"x", tags="[]"))
            session.commit()
            self.assertEqual(
                judged, 3, f"judged {judged} corrupt writes, want 3 (table truncated?)"
            )
        engine.dispose()

    def test_empty_snippet_collection_is_rejected_but_null_lands(self):
        """``collection=''`` is a third state beside NULL and a name (ck_snippet_collection).

        No writer stores it (`collection_create` rejects empty names,
        delete/remove write NULL) and no lookup reaches it, so the
        CHECK rejects it at the write even on a raw connection with
        foreign keys off, while NULL (ungrouped) still lands.
        """
        from sqlalchemy import create_engine, text
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel

        from resembl.models import Snippet

        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(
                Snippet(
                    checksum="a" * 64,
                    names="[]",
                    code="ret",
                    minhash=b"x",
                    tags="[]",
                    collection="",
                )
            )
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()
            session.add(Snippet(checksum="a" * 64, names="[]", code="ret", minhash=b"x", tags="[]"))
            session.commit()
        # The CHECK fires without the FK pragma too: it is the only
        # collection rule a raw/Sqlite-default connection enforces.
        with self.assertRaises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO snippet VALUES "
                        "('bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb','[]',"
                        "'ret',X'78','[]','')"
                    )
                )
        engine.dispose()

    def test_empty_child_checksums_are_rejected_without_fk(self):
        """Empty ``snippetversion``/``lsh_bucket`` keys land nowhere, FK or not.

        On DuckDB the FKs are not created at all and raw SQLite
        connections default to FK off, so only these CHECKs keep an
        empty child key — unreachable by any ``get_by_checksum`` /
        ``find`` probe, yet counted by ``db_verify`` — out.
        """
        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine
        from resembl.models import Snippet

        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Snippet(checksum="a" * 64, names="[]", code="ret", minhash=b"x", tags="[]"))
            session.commit()
        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            judged = 0
            for stmt in (
                "INSERT INTO snippetversion VALUES (1, '', 'ret', x'01', '2024-01-01T00:00:00Z')",
                "INSERT INTO lsh_bucket VALUES (0, 'ab', '')",
            ):
                judged += 1
                with self.assertRaises(IntegrityError, msg=stmt):
                    with conn.begin_nested():
                        conn.execute(text(stmt))
            conn.execute(
                text(
                    "INSERT INTO snippetversion VALUES "
                    "(1, :c, 'ret', x'01', '2024-01-01T00:00:00Z')"
                ),
                {"c": "a" * 64},
            )
            conn.execute(text("INSERT INTO lsh_bucket VALUES (0, 'ab', :c)"), {"c": "a" * 64})
            self.assertEqual(
                judged, 2, f"judged {judged} child-checksum inserts, want 2 (table truncated?)"
            )
        engine.dispose()

    def test_legacy_database_gains_checks_and_version_index(self):
        """db_create backfills the new CHECKs/index on a pre-constraint database.

        Rows survive the rebuilds (including a non-SHA256 legacy checksum,
        which the empty-key check must not refuse), the superseded
        two-column version index is dropped, and re-running is a no-op.
        """
        import tempfile

        from sqlalchemy import create_engine, inspect, text
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import SQLModel

        from resembl.database import _ensure_indexes

        with tempfile.TemporaryDirectory() as tmp:
            path = f"{tmp}/legacy.db"
            engine = create_engine(f"sqlite:///{path}")
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "CREATE TABLE collection (name VARCHAR(128) NOT NULL PRIMARY KEY, "
                        "description TEXT NOT NULL, created_at TEXT NOT NULL)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TABLE app_meta (key VARCHAR(64) NOT NULL PRIMARY KEY, "
                        "value TEXT NOT NULL)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TABLE snippet (checksum VARCHAR(64) NOT NULL PRIMARY KEY, "
                        "names TEXT NOT NULL, code TEXT NOT NULL, minhash BLOB NOT NULL, "
                        "tags TEXT NOT NULL, collection VARCHAR(128))"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TABLE snippetversion (id INTEGER NOT NULL PRIMARY KEY, "
                        "snippet_checksum VARCHAR(64) NOT NULL, code TEXT NOT NULL, "
                        "minhash BLOB NOT NULL, created_at TEXT NOT NULL)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX ix_snippetversion_checksum_created "
                        "ON snippetversion (snippet_checksum, created_at)"
                    )
                )
                conn.execute(
                    text("INSERT INTO collection VALUES ('c1','d','2024-01-01T00:00:00Z')")
                )
                conn.execute(text("INSERT INTO app_meta VALUES ('stamp','v')"))
                conn.execute(
                    text("INSERT INTO snippet VALUES ('legacy1','[]','ret',X'78','[]','c1')")
                )
                conn.execute(
                    text(
                        "INSERT INTO snippetversion VALUES (1,'legacy1','ret',X'78',"
                        "'2024-01-01T00:00:00Z')"
                    )
                )
            engine.dispose()

            engine = create_engine(f"sqlite:///{path}")
            SQLModel.metadata.create_all(engine)
            _ensure_indexes(engine)
            _ensure_indexes(engine)  # second run is a no-op
            insp = inspect(engine)
            version_indexes = {
                idx["name"]: idx["column_names"] for idx in insp.get_indexes("snippetversion")
            }
            self.assertEqual(
                version_indexes.get("ix_snippetversion_checksum_created_id"),
                ["snippet_checksum", "created_at", "id"],
            )
            self.assertNotIn("ix_snippetversion_checksum_created", version_indexes)
            with engine.begin() as conn:
                self.assertEqual(conn.execute(text("SELECT name FROM collection")).all(), [("c1",)])
                self.assertEqual(conn.execute(text("SELECT key FROM app_meta")).all(), [("stamp",)])
                self.assertEqual(
                    conn.execute(text("SELECT checksum FROM snippet")).all(), [("legacy1",)]
                )
                self.assertEqual(conn.execute(text("SELECT id FROM snippetversion")).all(), [(1,)])
                judged = 0
                for sql in (
                    "INSERT INTO collection VALUES ('','d','2024-01-01T00:00:00Z')",
                    "INSERT INTO collection VALUES ('c2','d','')",
                    "INSERT INTO snippet VALUES ('','[]','x',X'78','[]',NULL)",
                    "INSERT INTO snippet VALUES ('b1','[]','   ',X'78','[]',NULL)",
                    "INSERT INTO snippet VALUES ('b1','','ret',X'78','[]',NULL)",
                    "INSERT INTO snippet VALUES ('b1','[]','ret',X'78','',NULL)",
                    "INSERT INTO snippet VALUES ('b1','[]','ret',X'','[]',NULL)",
                    "INSERT INTO app_meta VALUES ('','v')",
                    (
                        "INSERT INTO snippetversion VALUES (2,'legacy1','',X'78',"
                        "'2024-01-01T00:00:00Z')"
                    ),
                    ("INSERT INTO snippetversion VALUES (2,'legacy1','ret',X'78','')"),
                    (
                        "INSERT INTO snippetversion VALUES (2,'legacy1','ret',X'',"
                        "'2024-01-01T00:00:00Z')"
                    ),
                ):
                    judged += 1
                    with self.assertRaises(IntegrityError):
                        with engine.begin() as conn2:
                            conn2.execute(text(sql))
                self.assertEqual(
                    judged, 11, f"judged {judged} CHECK inserts, want 11 (table truncated?)"
                )
            engine.dispose()


class TestLegacyRebuildWithExistingIndexes(unittest.TestCase):
    """A pre-CHECK database that already carries the model indexes must open.

    The constraint rebuild renames the table to ``<table>__old``; SQLite
    renames its indexes with it, so the replacement table's DDL (which
    includes the model's indexes) collided with "index ... already
    exists" and aborted the migration.  This is the shipped
    ``assembly.db`` shape: ``ix_snippet_collection_checksum`` and the
    ``ix_lsh_bucket_checksum`` present, no ``ck_*`` constraints yet.
    """

    def test_legacy_database_with_model_indexes_migrates(self):
        import tempfile

        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError
        from sqlmodel import Session, SQLModel

        from resembl.database import create_db_engine, ensure_schema
        from resembl.models import Snippet

        with tempfile.TemporaryDirectory() as tmp:
            path = f"{tmp}/legacy.db"
            engine = create_db_engine(f"sqlite:///{path}")
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "CREATE TABLE collection (name VARCHAR(128) NOT NULL PRIMARY KEY, "
                        "description TEXT NOT NULL, created_at TEXT NOT NULL)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TABLE app_meta (key VARCHAR(64) NOT NULL PRIMARY KEY, "
                        "value TEXT NOT NULL)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TABLE snippet (checksum VARCHAR(64) NOT NULL PRIMARY KEY, "
                        "names TEXT NOT NULL, code TEXT NOT NULL, minhash BLOB NOT NULL, "
                        "tags TEXT NOT NULL, collection VARCHAR(128))"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX ix_snippet_collection_checksum "
                        "ON snippet (collection, checksum)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TABLE snippetversion (id INTEGER NOT NULL PRIMARY KEY, "
                        "snippet_checksum VARCHAR(64) NOT NULL, code TEXT NOT NULL, "
                        "minhash BLOB NOT NULL, created_at TEXT NOT NULL)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX ix_snippetversion_checksum_created "
                        "ON snippetversion (snippet_checksum, created_at)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE TABLE lsh_bucket (band INTEGER NOT NULL, "
                        "bucket VARCHAR(640) NOT NULL, checksum VARCHAR(64) NOT NULL, "
                        "PRIMARY KEY (band, bucket, checksum))"
                    )
                )
                conn.execute(text("CREATE INDEX ix_lsh_bucket_checksum ON lsh_bucket (checksum)"))
                conn.execute(
                    text(
                        "CREATE TABLE lsh_meta (id INTEGER NOT NULL PRIMARY KEY, "
                        "threshold FLOAT NOT NULL, num_perm INTEGER NOT NULL)"
                    )
                )
                conn.execute(
                    text("INSERT INTO collection VALUES ('c1','d','2024-01-01T00:00:00Z')")
                )
                conn.execute(
                    text("INSERT INTO snippet VALUES ('legacy1','[]','ret',X'78','[]','c1')")
                )
                conn.execute(
                    text(
                        "INSERT INTO snippetversion VALUES (1,'legacy1','ret',X'78',"
                        "'2024-01-01T00:00:00Z')"
                    )
                )
            engine.dispose()

            engine = create_db_engine(f"sqlite:///{path}")
            SQLModel.metadata.create_all(engine)
            ensure_schema(engine)
            ensure_schema(engine)  # second run is a no-op
            with Session(engine) as session:
                snippet = session.get(Snippet, "legacy1")
                assert snippet is not None
                self.assertEqual(snippet.collection, "c1")
                # The rebuild landed the CHECKs: a blank-code write is
                # refused at the database, not only in Python.
                session.add(Snippet(checksum="b1", names="[]", code="   ", minhash=b"x", tags="[]"))
                with self.assertRaises(IntegrityError):
                    session.commit()
                session.rollback()
            engine.dispose()


def _reopen(path: str):
    from sqlalchemy import create_engine

    return create_engine(f"sqlite:///{path}")


class TestLegacyRebuildHealsDerivedShapes(unittest.TestCase):
    """A legacy table shape the copy cannot take verbatim must still open.

    The rebuild copies by column name, so a ``snippetversion`` created
    before its fingerprint column existed (or ``lsh_bucket`` rows a
    crash duplicated before its unique constraint landed) aborted the
    whole copy and left the database unable to open.  History without a
    fingerprint and duplicate bucket rows are derived data: the rebuild
    fills history's fingerprint from its snippet and collapses
    duplicate bucket rows, and drops version rows whose snippet is
    gone (orphans the new FK would otherwise bless silently).  Primary
    content that violates a CHECK still refuses the migration.
    """

    def _legacy_engine(self, tmp: str, bucket_ddl: str, version_ddl: str):
        from sqlalchemy import create_engine, text

        path = f"{tmp}/legacy.db"
        engine = create_engine(f"sqlite:///{path}")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE collection (name VARCHAR(128) NOT NULL PRIMARY KEY, "
                    "description TEXT NOT NULL, created_at TEXT NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE app_meta (key VARCHAR(64) NOT NULL PRIMARY KEY, "
                    "value TEXT NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE snippet (checksum VARCHAR(64) NOT NULL PRIMARY KEY, "
                    "names TEXT NOT NULL, code TEXT NOT NULL, minhash BLOB NOT NULL, "
                    "tags TEXT NOT NULL, collection VARCHAR(128))"
                )
            )
            conn.execute(text(version_ddl))
            conn.execute(text(bucket_ddl))
            conn.execute(
                text(
                    "CREATE TABLE lsh_meta (id INTEGER NOT NULL PRIMARY KEY, "
                    "threshold FLOAT NOT NULL, num_perm INTEGER NOT NULL)"
                )
            )
            conn.execute(text("INSERT INTO snippet VALUES ('legacy1','[]','ret',X'78','[]',NULL)"))
        return engine, path

    def test_version_without_mingerprint_column_gains_it_from_snippet(self):
        import tempfile

        from sqlalchemy import text
        from sqlmodel import Session, select

        from resembl.database import ensure_schema
        from resembl.models import SnippetVersion

        with tempfile.TemporaryDirectory() as tmp:
            engine, path = self._legacy_engine(
                tmp,
                "CREATE TABLE lsh_bucket (band INTEGER NOT NULL, bucket VARCHAR(640) NOT NULL, "
                "checksum VARCHAR(64) NOT NULL, PRIMARY KEY (band, bucket, checksum))",
                "CREATE TABLE snippetversion (id INTEGER NOT NULL PRIMARY KEY, "
                "snippet_checksum VARCHAR(64) NOT NULL, code TEXT NOT NULL, "
                "created_at TEXT NOT NULL)",
            )
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO snippetversion VALUES "
                        "(1,'legacy1','ret','2024-01-01T00:00:00Z')"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO snippetversion VALUES (2,'gone','ret','2024-01-01T00:00:00Z')"
                    )
                )
            engine.dispose()
            engine = _reopen(path)
            ensure_schema(engine)
            with Session(engine) as session:
                versions = session.exec(select(SnippetVersion)).all()
                self.assertEqual(
                    [(v.id, v.snippet_checksum, v.minhash) for v in versions],
                    [(1, "legacy1", b"x")],
                )
            engine.dispose()

    def test_duplicate_bucket_rows_collapse(self):
        import tempfile

        from sqlalchemy import text
        from sqlmodel import Session, select

        from resembl.database import ensure_schema
        from resembl.models import LSHBucket

        with tempfile.TemporaryDirectory() as tmp:
            engine, path = self._legacy_engine(
                tmp,
                "CREATE TABLE lsh_bucket (id INTEGER NOT NULL PRIMARY KEY, "
                "band INTEGER NOT NULL, bucket VARCHAR(640) NOT NULL, "
                "checksum VARCHAR(64) NOT NULL)",
                "CREATE TABLE snippetversion (id INTEGER NOT NULL PRIMARY KEY, "
                "snippet_checksum VARCHAR(64) NOT NULL, code TEXT NOT NULL, "
                "minhash BLOB NOT NULL, created_at TEXT NOT NULL)",
            )
            with engine.begin() as conn:
                conn.execute(
                    text("INSERT INTO lsh_bucket (band,bucket,checksum) VALUES (0,'ab','legacy1')")
                )
                conn.execute(
                    text("INSERT INTO lsh_bucket (band,bucket,checksum) VALUES (0,'ab','legacy1')")
                )
                conn.execute(
                    text("INSERT INTO lsh_bucket (band,bucket,checksum) VALUES (0,'ab','gone')")
                )
            engine.dispose()
            engine = _reopen(path)
            ensure_schema(engine)
            with Session(engine) as session:
                rows = session.exec(select(LSHBucket)).all()
                self.assertEqual(
                    [(r.band, r.bucket, r.checksum) for r in rows], [(0, "ab", "legacy1")]
                )
            engine.dispose()

    def test_blank_snippet_code_still_refuses(self):
        import tempfile

        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError

        from resembl.database import ensure_schema

        with tempfile.TemporaryDirectory() as tmp:
            engine, path = self._legacy_engine(
                tmp,
                "CREATE TABLE lsh_bucket (band INTEGER NOT NULL, bucket VARCHAR(640) NOT NULL, "
                "checksum VARCHAR(64) NOT NULL, PRIMARY KEY (band, bucket, checksum))",
                "CREATE TABLE snippetversion (id INTEGER NOT NULL PRIMARY KEY, "
                "snippet_checksum VARCHAR(64) NOT NULL, code TEXT NOT NULL, "
                "minhash BLOB NOT NULL, created_at TEXT NOT NULL)",
            )
            with engine.begin() as conn:
                conn.execute(
                    text("INSERT INTO snippet VALUES ('blank1','[]','   ',X'78','[]',NULL)")
                )
            engine.dispose()
            engine = _reopen(path)
            with self.assertRaises(IntegrityError):
                ensure_schema(engine)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
