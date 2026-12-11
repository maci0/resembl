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

    def execute(self, statement):
        self.sent.append(" ".join(str(statement.compile(dialect=self.dialect)).split()))
        if self._fail_with is not None:
            raise OperationalError(self.sent[-1], {}, Exception(self._fail_with, "refused"))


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
            ],
        )

    def test_index_already_as_wanted_is_not_an_error(self):
        """1061 (key name exists) and 1091 (nothing to drop) are MySQL's IF [NOT] EXISTS."""
        for code in (1061, 1091):
            with self.subTest(code=code):
                engine = _MySQLRecorder(fail_with=code)
                _ensure_indexes(cast("Engine", engine))
                self.assertEqual(len(engine.sent), 5)
        with self.assertRaises(OperationalError):
            _ensure_indexes(cast("Engine", _MySQLRecorder(fail_with=1146)))  # no such table


if __name__ == "__main__":
    unittest.main()
