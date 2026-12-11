"""Dialect-dispatch tests for the PostgreSQL code paths.

A live PostgreSQL server is not available in every environment, so the
dialect *selection* is unit-tested here with a fake postgresql dialect, and
the full integration test (``test_pg_integration.py``) runs against a real
server when ``RESEMBL_TEST_PG_URL`` is set.
"""

import re
import threading
import unittest
from typing import ClassVar

from sqlalchemy import inspect

#: Compiled once at module scope so the DDL width check does not recompile per call.
#: Anchored to the column line (tab, name, width, NOT NULL) so the
#: ``length(bucket) <= 640`` CHECK constraint can never supply the match.
_BUCKET_WIDTH_RE = re.compile(r"(?m)^\tbucket VARCHAR\((\d+)\) NOT NULL")


class _FakePreparer:
    """Minimal stand-in for a dialect's identifier preparer."""

    def __init__(self, quote_char: str):
        self._quote_char = quote_char

    def quote(self, name: str) -> str:
        return f"{self._quote_char}{name}{self._quote_char}"


class _FakeDialect:
    def __init__(self, name: str):
        self.name = name
        # MySQL quotes identifiers with backticks, every other dialect here
        # with double quotes.
        self.identifier_preparer = _FakePreparer("`" if name == "mysql" else '"')


class _FakeBind:
    def __init__(self, name: str):
        self.dialect = _FakeDialect(name)


class _FakeSession:
    def __init__(self, name: str):
        self._bind = _FakeBind(name)

    def get_bind(self):
        return self._bind


class TestDialectDispatch(unittest.TestCase):
    """The PG-specific upsert SQL is selected by the connection dialect."""

    def test_insert_sql_selects_pg_variant(self):
        from resembl.lsh import _insert_sql

        pg = _insert_sql(_FakeSession("postgresql"))
        self.assertIn("ON CONFLICT DO NOTHING", pg)
        self.assertNotIn("INSERT OR IGNORE", pg)

    def test_insert_sql_selects_sqlite_variant(self):
        from resembl.lsh import _insert_sql

        sqlite = _insert_sql(_FakeSession("sqlite"))
        self.assertIn("INSERT OR IGNORE", sqlite)
        self.assertNotIn("ON CONFLICT", sqlite)

    def test_sqlite_gate_is_behavioral_not_source_text(self):
        """The sqlite gate is pinned by behavior, not by source substring.

        ``dialect_name`` is the single dispatch the build/reindex paths
        read; asserting the literal ``dialect.name == "sqlite"`` appears
        in a module passed even if the comparison flipped to a different
        dialect (the gated fast path would run on PG and skip on SQLite)
        and failed a correct refactor to ``dialect_name(session)``.
        ``TestDialectDispatchHelpers`` in ``test_lsh_helpers`` pins the
        dispatch result per dialect instead.
        """
        from resembl.lsh import dialect_name

        self.assertEqual(dialect_name(_FakeSession("sqlite")), "sqlite")
        self.assertEqual(dialect_name(_FakeSession("postgresql")), "postgresql")
        self.assertNotEqual(
            dialect_name(_FakeSession("postgresql")), dialect_name(_FakeSession("sqlite"))
        )

    def test_insert_sql_variants(self):
        """The bucket upsert is portable across SQLite/MySQL/PG/DuckDB."""
        from resembl.lsh import _insert_sql

        cases = {
            "sqlite": "INSERT OR IGNORE",
            "mysql": "INSERT IGNORE",
            "postgresql": "ON CONFLICT DO NOTHING",
            "duckdb": "ON CONFLICT DO NOTHING",
        }
        for dialect, needle in cases.items():
            sql = _insert_sql(_FakeSession(dialect))
            self.assertIn(needle, sql, dialect)

    def test_meta_and_version_upserts_are_portable(self):
        """Single-row upserts use ON DUPLICATE KEY on MySQL, ON CONFLICT elsewhere.

        Each case pins the conflict target and the update body, not
        only the conflict keyword: an edit that drops the target or
        the assignment while keeping ``ON CONFLICT`` would otherwise
        pass with an upsert that errors or no-ops on every repeat
        insert. MySQL carries no target (its syntax has none), so
        its cases pin the update assignment alone.
        """
        from resembl.lsh import _meta_upsert_sql, _version_upsert_sql

        for fn in (_meta_upsert_sql, _version_upsert_sql):
            self.assertIn("ON DUPLICATE KEY", fn(_FakeSession("mysql")))
            self.assertIn("ON CONFLICT", fn(_FakeSession("sqlite")))
            self.assertIn("ON CONFLICT", fn(_FakeSession("postgresql")))
            self.assertIn("ON CONFLICT", fn(_FakeSession("duckdb")))
        # Conflict targets: PG/SQLite spell ON CONFLICT("key") /
        # ON CONFLICT(id); DuckDB inserts a space before the target.
        for dialect in ("sqlite", "postgresql"):
            self.assertIn('ON CONFLICT("key")', _version_upsert_sql(_FakeSession(dialect)))
            self.assertIn("ON CONFLICT(id)", _meta_upsert_sql(_FakeSession(dialect)))
        self.assertIn('ON CONFLICT ("key")', _version_upsert_sql(_FakeSession("duckdb")))
        self.assertIn("ON CONFLICT (id)", _meta_upsert_sql(_FakeSession("duckdb")))
        # Update bodies.
        self.assertIn("`value` = :v", _version_upsert_sql(_FakeSession("mysql")))
        for dialect in ("sqlite", "postgresql", "duckdb"):
            self.assertIn('"value" = :v', _version_upsert_sql(_FakeSession(dialect)))
        self.assertIn("threshold = :t, num_perm = :n", _meta_upsert_sql(_FakeSession("mysql")))
        for dialect in ("sqlite", "postgresql", "duckdb"):
            self.assertIn("threshold = :t, num_perm = :n", _meta_upsert_sql(_FakeSession(dialect)))

    def test_version_upsert_quotes_the_reserved_key_column(self):
        """``key`` is reserved in MySQL: an unquoted reference is a syntax error."""
        from resembl.lsh import _version_upsert_sql

        mysql = _version_upsert_sql(_FakeSession("mysql"))
        self.assertIn("`key`", mysql)
        self.assertIn("`value`", mysql)
        self.assertIn('"key"', _version_upsert_sql(_FakeSession("postgresql")))
        self.assertIn('"key"', _version_upsert_sql(_FakeSession("sqlite")))

    def test_bucket_keys_are_indexable_hex(self):
        """band_buckets returns 40-char hex keys (indexable on MySQL)."""

        from resembl.core import code_create_minhash
        from resembl.lsh import band_buckets
        from resembl.models import minhash_pack

        packed = minhash_pack(code_create_minhash("push ebx; mov eax, 1; pop ebx; ret"))
        keys = band_buckets(packed, 128, 25, 5)
        self.assertEqual(len(keys), 25)
        for key in keys:
            self.assertIsInstance(key, str)
            self.assertEqual(len(key), 40)  # 20 bytes -> 40 hex chars
            int(key, 16)  # valid hex


class TestSchemaPortability(unittest.TestCase):
    """CREATE TABLE DDL must be valid on SQLite, PostgreSQL, and MySQL.

    MySQL rejects BLOB/TEXT columns in primary keys and VARCHAR columns
    without an explicit length — this pins the schema against that.
    """

    _DDL_CACHE: tuple[dict, tuple] | None = None
    # Serializes the check-then-build of ``_DDL_CACHE``: two threads
    # racing the first ``_ddl`` call could both build (harmless equal
    # values) but one could read the name between the tuple's
    # construction and its store, seeing a half-populated entry.
    _DDL_CACHE_LOCK = threading.Lock()
    # Compiled ``CREATE TABLE`` strings per dialect name: ``_ddl`` is
    # called once per test per dialect and recompiled all four tables
    # each time, so the compiled text (never mutated afterwards) is
    # cached alongside the dialects/tables it was compiled from.
    _DDL_TEXT_CACHE: ClassVar[dict[str, tuple[str, ...]]] = {}
    # Compiled ``CREATE INDEX`` string for the SnippetVersion timestamp
    # index per dialect name, built once alongside the DDL texts: the
    # index object and dialect instances are fixed class state, so
    # recompiling per test only re-paid the compile.
    _INDEX_TEXT_CACHE: ClassVar[dict[str, str]] = {}

    def _ddl(self, dialect):
        from sqlalchemy.dialects import mysql, postgresql, sqlite
        from sqlalchemy.schema import CreateTable

        from resembl.models import Collection, LSHBucket, Snippet, SnippetVersion

        # Double-checked locking: the fast-path read takes the same
        # lock that publishes ``_DDL_CACHE`` below (and in
        # ``_index_ddl``). An unlocked read races that publication on
        # a free-threaded build and can observe the class attribute
        # mid-store, so the whole check-then-build runs under the lock.
        with type(self)._DDL_CACHE_LOCK:
            cached = type(self)._DDL_CACHE
            if cached is None:
                dialects = {
                    "mysql": mysql.dialect(),
                    "postgresql": postgresql.dialect(),
                    "sqlite": sqlite.dialect(),
                }
                tables = tuple(
                    inspect(model).local_table
                    for model in (LSHBucket, Snippet, Collection, SnippetVersion)
                )
                cached = (dialects, tables)
                type(self)._DDL_CACHE = cached
        assert cached is not None  # populated above
        # The text cache is checked under the same lock that built the
        # dialect/table snapshot, so a concurrent first build cannot
        # publish a half-filled entry another thread then reads.
        with type(self)._DDL_CACHE_LOCK:
            text = type(self)._DDL_TEXT_CACHE.get(dialect)
            if text is None:
                dialects, tables = cached
                d = dialects[dialect]
                text = tuple(str(CreateTable(table).compile(dialect=d)) for table in tables)
                type(self)._DDL_TEXT_CACHE[dialect] = text
        return text

    def test_mysql_lsh_bucket_has_indexable_string_pk(self):
        ddls = self._ddl("mysql")
        self.assertEqual(len(ddls), 4, f"DDL tables changed: {len(ddls)}")
        bucket_ddl = ddls[0]
        # No BLOB in the primary key: bucket/checksum are sized VARCHARs.
        # The bucket column is wider than the default band-key size (40
        # chars): higher thresholds / permutation counts grow the key
        # (`8 * r` chars), and PostgreSQL/MySQL reject overlong inserts.
        # 640 keeps the composite PK inside InnoDB's 3072-byte key limit
        # (utf8mb4: bucket*4 + checksum 64*4 + int).  Pin the width itself:
        # a bare ``VARCHAR(\d+)`` regex and a ``VARCHAR(64)`` substring
        # (satisfied by the checksum column) passed for width 10000 too,
        # whose 40260-byte key MySQL rejects at CREATE TABLE time.
        # The pattern is anchored to the column definition (leading
        # tab + ``bucket VARCHAR(N) NOT NULL``): the CHECK constraint
        # spells its own ``length(bucket) <= 640`` bound, and a bare
        # ``bucket VARCHAR`` search that ever matched past the column
        # would read the constraint's 640 while the column itself
        # widened past the InnoDB limit.
        matches = _BUCKET_WIDTH_RE.findall(bucket_ddl)
        self.assertEqual(len(matches), 1, f"bucket column width matches: {matches}")
        match = _BUCKET_WIDTH_RE.search(bucket_ddl)
        self.assertIsNotNone(match, bucket_ddl)
        assert match is not None  # narrows for the type checker
        bucket_width = int(match.group(1))
        self.assertEqual(bucket_width, 640)
        self.assertLessEqual(bucket_width * 4 + 64 * 4 + 4, 3072)
        self.assertIn("checksum VARCHAR(64)", bucket_ddl)
        self.assertNotIn("BLOB", bucket_ddl)

    def _index_ddl(self, dialect: str) -> str:
        """Compiled ``CREATE INDEX`` for SnippetVersion's timestamp index."""
        # Text cache checked under the same lock that built the
        # dialect/table snapshot, as in ``_ddl``: a concurrent first
        # build cannot publish a half-filled entry another thread reads.
        with type(self)._DDL_CACHE_LOCK:
            text = type(self)._INDEX_TEXT_CACHE.get(dialect)
            if text is not None:
                return text
            # Build the dialect/table snapshot first (``_ddl`` takes the
            # same lock, so it cannot be called while held here): read
            # the already-published snapshot, or build it the way
            # ``_ddl`` does when this test runs first.
            cached = type(self)._DDL_CACHE
            if cached is None:
                from sqlalchemy.dialects import mysql, postgresql, sqlite

                from resembl.models import Collection, LSHBucket, Snippet, SnippetVersion

                dialects = {
                    "mysql": mysql.dialect(),
                    "postgresql": postgresql.dialect(),
                    "sqlite": sqlite.dialect(),
                }
                tables = tuple(
                    inspect(model).local_table
                    for model in (LSHBucket, Snippet, Collection, SnippetVersion)
                )
                cached = (dialects, tables)
                type(self)._DDL_CACHE = cached
            dialects, _tables = cached
            from sqlalchemy.schema import CreateIndex

            from resembl.models import SnippetVersion

            indexes = inspect(SnippetVersion).local_table.indexes
            self.assertEqual(len(indexes), 1, "SnippetVersion indexes changed")
            index = next(iter(indexes))
            text = str(CreateIndex(index).compile(dialect=dialects[dialect]))
            type(self)._INDEX_TEXT_CACHE[dialect] = text
            return text

    def test_mysql_version_index_bounds_the_text_prefix(self):
        """MySQL can create the timestamp index without changing stored values."""
        # Reuse the dialect instances the DDL cache already built instead
        # of constructing fresh ones: dialect() setup is the repeated
        # work, the compile itself is the same either way.  The compiled
        # strings are cached per dialect (see ``_index_ddl``), so a
        # repeated run re-reads them instead of recompiling.
        self.assertIn("created_at(32)", self._index_ddl("mysql"))
        for name in ("postgresql", "sqlite"):
            self.assertIn("snippet_checksum, created_at, id)", self._index_ddl(name))

    def test_mysql_long_columns_are_text(self):
        # Unpack by position only after the count is pinned: a bare
        # ``_, snippet, ...`` unpack silently rebinds if the table set
        # changes, so a new table landing second would be pinned as
        # the snippet's DDL while the real snippet went unchecked.
        ddls = self._ddl("mysql")
        self.assertEqual(len(ddls), 4, f"DDL tables changed: {len(ddls)}")
        _, snippet_ddl, collection_ddl, version_ddl = ddls
        self.assertIn("TEXT", snippet_ddl)
        # String PK has an explicit length.
        self.assertIn("VARCHAR(64)", snippet_ddl)
        # A plain `str` field renders as VARCHAR(255) on MySQL; unbounded
        # text columns must be TEXT so long values are not truncated.
        self.assertIn("description TEXT NOT NULL", collection_ddl)
        self.assertIn("created_at TEXT NOT NULL", collection_ddl)
        self.assertIn("created_at TEXT NOT NULL", version_ddl)

    def test_all_dialects_compile(self):
        for dialect in ("mysql", "postgresql", "sqlite"):
            ddls = self._ddl(dialect)
            self.assertEqual(len(ddls), 4, f"{dialect}: DDL tables changed: {len(ddls)}")
            bucket_ddl, snippet_ddl = ddls[0], ddls[1]
            self.assertTrue(
                bucket_ddl.strip().startswith("CREATE TABLE lsh_bucket"),
                f"{dialect}: bucket DDL is not the lsh_bucket table",
            )
            self.assertTrue(
                snippet_ddl.strip().startswith("CREATE TABLE snippet"),
                f"{dialect}: second DDL is not the snippet table",
            )
