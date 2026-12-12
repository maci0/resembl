"""Tests for collections, versioning, merge, tags, search, and config dict-compat."""

# pylint: disable=protected-access  # tests exercise private internals
# pylint: disable=consider-using-with  # a test keeps a temp file, a temp
# directory or a child process open for the whole test body on purpose

import json
import os
import tempfile
import unittest
from typing import ClassVar
from unittest.mock import patch

from sqlalchemy.orm import Session as OrmSession
from sqlmodel import Session, SQLModel, col, create_engine, select, text, update

from resembl.config import ResemblConfig
from resembl.core import (
    collection_add_snippet,
    collection_create,
    collection_delete,
    collection_list,
    collection_remove_snippet,
    db_merge,
    snippet_add,
    snippet_get,
    snippet_lex,
    snippet_search_by_name,
    snippet_tag_add,
    snippet_tag_remove,
    snippet_version_list,
    string_checksum,
)
from resembl.models import (
    CLOCK_ENV_VAR,
    Collection,
    Snippet,
    SnippetVersion,
    timestamp_normalize,
    timestamp_now,
)
from tests import counting_selects, require_value


class BaseDBTest(unittest.TestCase):
    """Base class providing an in-memory database session per test.

    One module-level engine with the schema created once; each test
    starts from empty tables (child tables first, reverse dependency
    order) instead of paying ``create_engine`` + ``create_all`` +
    ``drop_all`` per test. Measured on this machine: new-engine
    create+drop median 2.54 ms vs shared-engine delete-all median
    0.47 ms per test, and the per-test engine also paid pool churn
    the shared engine avoids. Isolation is unchanged: every test
    still starts from, and leaves behind, empty tables. A test that
    drops a table outright on *its own* engine is unaffected (the
    dropped-table merge tests build throwaway source engines);
    ``create_all`` in setUp restores any table a test dropped on the
    shared engine, exactly as the scaling base's tearDown does.
    ``FileDBTest`` (file-backed, for backup) overrides setUp/tearDown
    wholesale and never touches the shared engine.
    """

    _SHARED_ENGINE = create_engine("sqlite:///:memory:")
    _TABLES_REVERSED: ClassVar[list[str]] = [
        table.name for table in reversed(SQLModel.metadata.sorted_tables)
    ]
    # Probe-gated restore, as in BaseScalingTest: one sqlite_master
    # lookup (~0.08 ms) instead of an unconditional create_all walk
    # (~0.19 ms) on every setUp/tearDown; create_all runs only when a
    # table is actually missing.
    _TABLE_NAMES: ClassVar[frozenset[str]] = frozenset(
        table.name for table in SQLModel.metadata.sorted_tables
    )

    @classmethod
    def _restore_missing_tables(cls) -> None:
        """Recreate any table a test dropped on the shared engine."""
        with Session(cls._SHARED_ENGINE) as session:
            rows = OrmSession.execute(
                session, text("SELECT name FROM sqlite_master WHERE type = 'table'")
            ).all()
        present = {row[0] for row in rows}
        if not present >= cls._TABLE_NAMES:
            SQLModel.metadata.create_all(cls._SHARED_ENGINE)

    @classmethod
    def setUpClass(cls) -> None:
        SQLModel.metadata.create_all(cls._SHARED_ENGINE)

    def setUp(self):
        self.engine = self._SHARED_ENGINE
        # Probe-gated restore first: a prior test that dropped a table
        # outright on the shared engine must not make the DELETE below
        # fail on the missing table.
        self._restore_missing_tables()
        with Session(self.engine) as session:
            for name in self._TABLES_REVERSED:
                OrmSession.execute(session, text(f"DELETE FROM {name}"))
            session.commit()
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        # Leave empty tables behind for the next test, mirroring setUp:
        # no drop_all, so the schema (and the engine's pool) survives.
        self._restore_missing_tables()
        with Session(self.engine) as session:
            for name in self._TABLES_REVERSED:
                OrmSession.execute(session, text(f"DELETE FROM {name}"))
            session.commit()

    def _create_source_db(self, snippets, collections=None):
        """Helper: create a source DB file and return its path.

        *snippets* is a list of ``(name, code, tags, collection)`` tuples;
        *collections* a list of ``(name, description)`` pairs.
        """
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        source_url = f"sqlite:///{tmp.name}"
        source_engine = create_engine(source_url)
        SQLModel.metadata.create_all(source_engine)
        with Session(source_engine) as src_session:
            if collections:
                src_session.add_all(
                    [Collection(name=name, description=desc) for name, desc in collections]
                )
                src_session.commit()
            # One batched insert (one commit, one index sync) instead of a
            # ``snippet_add`` commit per row; the dominant lex cost is
            # unchanged, the per-row transaction is not.
            from resembl.core import snippet_add_batch, snippet_prepare

            prepared = [p for p in (snippet_prepare(n, c, 3) for n, c, _t, _col in snippets) if p]
            snippet_add_batch(src_session, prepared)
            by_name = {p[1]: p[0] for p in prepared}
            tag_rows = [
                (by_name[name], t)
                for name, _code, tags, _col in snippets
                if name in by_name
                for t in tags
            ]
            if tag_rows:
                # Bulk-apply tags in one commit: snippet_tag_add commits
                # (and refreshes) per tag, so a many-tag source paid one
                # transaction per tag for fixture state only. Preserve
                # per-snippet tag order and dedup as snippet_tag_add does.
                tags_by_checksum: dict[str, list[str]] = {}
                for checksum, t in tag_rows:
                    tags_by_checksum.setdefault(checksum, []).append(t)
                # One chunked IN fetch for every tagged row instead of one
                # ``get`` SELECT per checksum (N+1): a missing checksum
                # simply yields no row, exactly as the per-row ``get``
                # miss was skipped below. Chunked at 500 like the
                # collection UPDATE below so no IN list exceeds SQLite's
                # variable bound.
                rows_by_checksum: dict[str, Snippet] = {}
                checksums = list(tags_by_checksum)
                for start in range(0, len(checksums), 500):
                    chunk = checksums[start : start + 500]
                    rows_by_checksum.update(
                        {
                            row.checksum: row
                            for row in src_session.exec(
                                select(Snippet).where(col(Snippet.checksum).in_(chunk))
                            ).all()
                        }
                    )
                for checksum, tags in tags_by_checksum.items():
                    row = rows_by_checksum.get(checksum)
                    if row is None:
                        continue
                    existing = row.tag_list
                    for t in tags:
                        if t not in existing:
                            existing.append(t)
                    row.tags = json.dumps(existing)
                    src_session.add(row)
                src_session.commit()
            # Bulk collection assignment in one commit: collection_add_snippet
            # does two SELECTs, an UPDATE, a commit and a refresh per row, so
            # a many-collection source paid one transaction (and WAL
            # checkpoint) per snippet for fixture state only. Names are
            # normalized exactly as collection_add_snippet does before lookup,
            # and a collection with no row is skipped exactly as its
            # ``quiet=False`` lookup miss left the snippet unassigned.
            from resembl.models import name_normalize

            collection_rows = [
                (name_normalize(col), by_name[name])
                for name, _code, _tags, col in snippets
                if col and name in by_name
            ]
            if collection_rows:
                known = {
                    name_normalize(row)
                    for row in src_session.exec(select(col(Collection.name))).all()
                }
                # One UPDATE per distinct collection, not one per snippet,
                # chunked so no IN list exceeds SQLite's variable bound.
                by_collection: dict[str, list[str]] = {}
                for col_name, checksum in collection_rows:
                    if col_name in known:
                        by_collection.setdefault(col_name, []).append(checksum)
                for col_name, checksums in by_collection.items():
                    for start in range(0, len(checksums), 500):
                        src_session.exec(
                            update(Snippet)
                            .where(col(Snippet.checksum).in_(checksums[start : start + 500]))
                            .values(collection=col_name)
                        )
                src_session.commit()
        source_engine.dispose()
        return tmp.name


def _create_legacy_source_db(rows) -> str:
    """A source database whose ``snippet`` table predates the JSON CHECKs.

    Corrupt ``names``/``tags`` rows (``test_merge_skips_corrupt_metadata_rows``)
    can no longer be written through the current schema --
    ``ck_snippet_names``/``ck_snippet_tags`` reject them at the
    write -- so they are planted in a legacy-shaped table (the only
    ``length(...) > 0`` rule) exactly as a pre-constraint database
    would carry them.  Merge must still skip them, destination
    CHECKs notwithstanding.
    """
    import sqlite3

    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    conn = sqlite3.connect(tmp.name)
    try:
        conn.execute(
            "CREATE TABLE snippet (checksum VARCHAR(64) NOT NULL PRIMARY KEY, "
            "names TEXT NOT NULL, code TEXT NOT NULL, minhash BLOB NOT NULL, "
            "tags TEXT NOT NULL, collection VARCHAR(128))"
        )
        # Merge/search read the sibling tables too; an empty legacy
        # shape for each keeps the helper a drop-in source database.
        conn.execute(
            "CREATE TABLE collection (name VARCHAR(128) NOT NULL PRIMARY KEY, "
            "description TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE snippetversion (id INTEGER NOT NULL PRIMARY KEY, "
            "snippet_checksum VARCHAR(64) NOT NULL, code TEXT NOT NULL, "
            "minhash BLOB NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE lsh_bucket (band INTEGER NOT NULL, bucket VARCHAR(640) NOT NULL, "
            "checksum VARCHAR(64) NOT NULL, PRIMARY KEY (band, bucket, checksum))"
        )
        conn.execute(
            "CREATE TABLE lsh_meta (id INTEGER NOT NULL PRIMARY KEY, "
            "threshold FLOAT NOT NULL, num_perm INTEGER NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE app_meta (key VARCHAR(64) NOT NULL PRIMARY KEY, value TEXT NOT NULL)"
        )
        conn.executemany(
            "INSERT INTO snippet (checksum, names, code, minhash, tags, collection) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    row["checksum"],
                    row["names"],
                    row["code"],
                    row["minhash"],
                    row.get("tags", "[]"),
                    row.get("collection"),
                )
                for row in rows
            ],
        )
        conn.commit()
    finally:
        conn.close()
    return tmp.name


def _seed_current_stamps(session: Session) -> None:
    """Stamp *session*'s database as current-format, ngram 3, 128 perms.

    Pre-merge state for the stamp-clearing tests: ``db_merge`` must leave
    these alone when it only merges aliases/tags, and clear them when new
    rows land.
    """
    from resembl.lsh import (
        fingerprint_ngram_set,
        fingerprint_perm_set,
        fingerprint_version_set,
    )
    from resembl.models import FINGERPRINT_VERSION

    fingerprint_version_set(session, FINGERPRINT_VERSION)
    fingerprint_ngram_set(session, 3)
    fingerprint_perm_set(session, 128)


class TestCollections(BaseDBTest):
    """Tests for collection CRUD operations."""

    def test_create_collection(self):
        """A new collection should be retrievable by name."""
        col = collection_create(self.session, "crypto", description="Crypto routines")
        self.assertEqual(col.name, "crypto")
        self.assertEqual(col.description, "Crypto routines")
        fetched = Collection.get_by_name(self.session, "crypto")
        self.assertIsNotNone(fetched)

    def test_delete_collection_unassigns_snippets(self):
        """Deleting a collection should unassign its snippets."""
        collection_create(self.session, "libc")
        snippet = require_value(snippet_add(self.session, "memcpy", "REP MOVSB"))
        collection_add_snippet(self.session, "libc", snippet.checksum)
        self.assertEqual(
            require_value(snippet_get(self.session, snippet.checksum)).collection, "libc"
        )
        result = collection_delete(self.session, "libc")
        self.assertTrue(result)
        s = snippet_get(self.session, snippet.checksum)
        assert s is not None
        self.assertIsNone(s.collection)

    def test_delete_nonexistent_collection(self):
        """Deleting a nonexistent collection should return False."""
        self.assertFalse(collection_delete(self.session, "nope", quiet=True))

    def test_collection_list_with_counts(self):
        """collection_list should include snippet counts."""
        collection_create(self.session, "group_a")
        snippet = require_value(snippet_add(self.session, "func1", "NOP"))
        collection_add_snippet(self.session, "group_a", snippet.checksum)
        result = collection_list(self.session)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "group_a")
        self.assertEqual(result[0]["snippet_count"], 1)

    def test_add_snippet_to_nonexistent_collection(self):
        """Adding to a nonexistent collection should return None."""
        snippet = require_value(snippet_add(self.session, "func", "RET"))
        result = collection_add_snippet(self.session, "missing", snippet.checksum, quiet=True)
        self.assertIsNone(result)

    def test_add_nonexistent_snippet_to_collection(self):
        """Adding a nonexistent snippet should return None."""
        collection_create(self.session, "col")
        result = collection_add_snippet(self.session, "col", "deadbeef", quiet=True)
        self.assertIsNone(result)

    def test_remove_snippet_from_collection(self):
        """Removing a snippet from its collection should set collection to None."""
        collection_create(self.session, "test_col")
        snippet = require_value(snippet_add(self.session, "f", "PUSH EBP"))
        collection_add_snippet(self.session, "test_col", snippet.checksum)
        result = collection_remove_snippet(self.session, snippet.checksum)
        assert result is not None
        self.assertIsNone(result.collection)

    def test_remove_nonexistent_snippet(self):
        """Removing a nonexistent snippet should return None."""
        result = collection_remove_snippet(self.session, "bad", quiet=True)
        self.assertIsNone(result)


class TestTagCore(BaseDBTest):
    """Tests for tag add/remove core functions."""

    def test_tag_add(self):
        """Adding a tag should persist."""
        snippet = require_value(snippet_add(self.session, "func", "XOR EAX, EAX"))
        result = snippet_tag_add(self.session, snippet.checksum, "crypto")
        assert result is not None
        self.assertIn("crypto", result.tag_list)

    def test_tag_add_duplicate(self):
        """Adding the same tag twice should be idempotent."""
        snippet = require_value(snippet_add(self.session, "func", "XOR EAX, EAX"))
        snippet_tag_add(self.session, snippet.checksum, "crypto")
        result = snippet_tag_add(self.session, snippet.checksum, "crypto")
        assert result is not None
        self.assertEqual(result.tag_list.count("crypto"), 1)

    def test_tag_remove(self):
        """Removing a tag should persist."""
        snippet = require_value(snippet_add(self.session, "func", "XOR EAX, EAX"))
        snippet_tag_add(self.session, snippet.checksum, "malware")
        result = snippet_tag_remove(self.session, snippet.checksum, "malware")
        assert result is not None
        self.assertNotIn("malware", result.tag_list)

    def test_tag_remove_nonexistent(self):
        """Removing a tag that doesn't exist should return the snippet unchanged."""
        snippet = require_value(snippet_add(self.session, "func", "XOR EAX, EAX"))
        snippet_tag_add(self.session, snippet.checksum, "keep")
        result = snippet_tag_remove(self.session, snippet.checksum, "nosuch")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.checksum, snippet.checksum)
        self.assertEqual(result.tag_list, ["keep"])

    def test_tag_add_to_nonexistent_snippet(self):
        """Adding a tag to a nonexistent snippet should return None."""
        result = snippet_tag_add(self.session, "nope", "tag", quiet=True)
        self.assertIsNone(result)

    def test_tag_remove_from_nonexistent_snippet(self):
        """Removing a tag from a nonexistent snippet should return None."""
        result = snippet_tag_remove(self.session, "nope", "tag", quiet=True)
        self.assertIsNone(result)


class TestSearch(BaseDBTest):
    """Tests for snippet_search_by_name."""

    def test_search_finds_matching_names(self):
        """Searching should find snippets whose names match the pattern."""
        snippet_add(self.session, "memcpy", "REP MOVSB")
        snippet_add(self.session, "memset", "REP STOSB")
        snippet_add(self.session, "strcmp", "CMPSB")
        results = snippet_search_by_name(self.session, "mem")
        self.assertEqual(len(results), 2)

    def test_search_no_match(self):
        """Searching for a nonexistent name should return empty list."""
        snippet_add(self.session, "func", "RET")
        results = snippet_search_by_name(self.session, "zzz")
        self.assertEqual(len(results), 0)

    def test_search_negative_limit_returns_empty(self):
        """A non-positive limit bounds the result to zero rows.

        ``checksums[:-1]`` would silently drop only the last match, so a
        negative limit must not leak matches.
        """
        snippet_add(self.session, "memcpy", "REP MOVSB")
        snippet_add(self.session, "memset", "REP STOSB")
        results = snippet_search_by_name(self.session, "mem", limit=-1)
        self.assertEqual(results, [])
        self.assertEqual(snippet_search_by_name(self.session, "mem", limit=0), [])

    def test_malformed_alias_rows_do_not_hide_valid_search_results(self):
        """Corrupt aliases neither crash readers nor consume a verified result slot."""
        good = snippet_add(self.session, "healthy", "RET")
        # Non-empty fingerprint: empty blobs are rejected by ck_snippet_minhash.
        # Malformed names text is likewise rejected at the write on the
        # current schema (ck_snippet_names requires a JSON string list),
        # so this test runs against a legacy-shaped database (the
        # pre-CHECK table) — the corrupt shapes model rows written
        # before the CHECK existed, and every reader must still skip
        # them instead of crashing.
        import os as _os

        legacy_path = _create_legacy_source_db(
            [
                {
                    "checksum": "f" * 64,
                    "names": '["healthy"]',
                    "code": "RET",
                    "minhash": b"x",
                    "tags": "[]",
                },
                {"checksum": "0" * 64, "names": "[]", "code": "bad", "minhash": b"x", "tags": "[]"},
            ]
        )
        legacy_engine = create_engine(f"sqlite:///{legacy_path}")
        # The good row above already carries the healthy snippet verbatim;
        # drop the duplicate the main session's add created by pointing
        # the searches at the legacy session from here on.
        legacy_session = Session(legacy_engine)
        corrupt = legacy_session.get(Snippet, "0" * 64)
        assert corrupt is not None
        good = legacy_session.get(Snippet, "f" * 64)
        assert good is not None
        try:
            for stored in ("null", '"needle"', '["needle", 1]', "[" * 2000 + "]" * 2000):
                with self.subTest(stored=stored[:40]):
                    OrmSession.execute(
                        legacy_session,
                        text("UPDATE snippet SET names = :n WHERE checksum = :c"),
                        {"n": stored, "c": corrupt.checksum},
                    )
                    legacy_session.commit()
                    legacy_session.refresh(corrupt)
                    with self.assertRaises(ValueError):
                        _ = corrupt.name_list
                    from resembl.core import snippet_name_add

                    with self.assertRaises(ValueError):
                        snippet_name_add(legacy_session, corrupt.checksum, "new-alias")
                    self.assertIsNone(Snippet.get_by_name(legacy_session, "needle"))
                    self.assertEqual(snippet_search_by_name(legacy_session, "", limit=1), [good])
                    self.assertEqual(corrupt.names, stored)
        finally:
            legacy_session.close()
            legacy_engine.dispose()
            _os.unlink(legacy_path)


class TestTimestampNormalize(unittest.TestCase):
    """Tests for the canonical created_at form used for string ordering."""

    def test_offsets_outside_the_utc_range_are_preserved(self):
        """An unrepresentable UTC instant is refused without rewriting stored text."""
        from resembl.clock import parse_instant

        for value in ("0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00"):
            with self.subTest(value=value):
                self.assertIsNone(parse_instant(value))
                self.assertEqual(timestamp_normalize(value), value)

    def test_aware_utc_passthrough(self):
        """Already-canonical UTC values round-trip unchanged."""
        self.assertEqual(
            timestamp_normalize("2024-06-01T10:00:00+00:00"), "2024-06-01T10:00:00+00:00"
        )

    def test_parse_instant_returns_utc_offset(self):
        """parse_instant re-expresses an aware instant in UTC, not verbatim."""
        from datetime import UTC

        from resembl.clock import parse_instant

        moment = parse_instant("2024-06-01T12:00:00+02:00")
        self.assertIsNotNone(moment)
        if moment is not None:
            self.assertEqual(moment.tzinfo, UTC)
            self.assertEqual(moment.isoformat(), "2024-06-01T10:00:00+00:00")

    def test_lowercase_z_is_normalized_to_utc(self):
        """A lowercase ``z`` (valid ISO 8601) is not left verbatim.

        ``datetime.fromisoformat`` rejects ``z`` while accepting ``Z``;
        leaving a foreign ``...z`` row verbatim would break the string
        ordering ``SnippetVersion.get_by_checksum`` relies on, because
        ``z`` sorts after every ``+00:00`` value.
        """
        self.assertEqual(timestamp_normalize("2024-06-01T10:00:00z"), "2024-06-01T10:00:00+00:00")
        self.assertEqual(
            timestamp_normalize("2024-06-01T10:00:00.123z"),
            "2024-06-01T10:00:00.123000+00:00",
        )

    def test_lowercase_t_separator_is_normalized(self):
        """A lowercase ``t`` separator (valid ISO 8601) parses to UTC."""
        self.assertEqual(timestamp_normalize("2024-06-01t10:00:00Z"), "2024-06-01T10:00:00+00:00")

    def test_offset_converted_to_utc(self):
        """A foreign offset is re-expressed in UTC so ordering stays valid.

        ``SnippetVersion.get_by_checksum`` orders by raw string comparison,
        which matches chronological order only when every value carries the
        same offset; a verbatim +02:00 value would sort wrongly against
        +00:00 rows.
        """
        self.assertEqual(
            timestamp_normalize("2024-06-01T12:00:00+02:00"), "2024-06-01T10:00:00+00:00"
        )

    def test_naive_interpreted_as_utc(self):
        """Naive values (legacy writer format) are stamped as UTC, not shifted."""
        self.assertEqual(timestamp_normalize("2024-06-01T10:00:00"), "2024-06-01T10:00:00+00:00")

    def test_unparseable_returned_verbatim(self):
        """Garbage input is never fabricated into a timestamp."""
        self.assertEqual(timestamp_normalize("not-a-date"), "not-a-date")

    def test_null_passes_through(self):
        """A NULL column has no instant to convert and is not a parse error."""
        self.assertIsNone(timestamp_normalize(None))

    def test_date_only_is_not_an_instant(self):
        """A bare date names no time of day, so it is never midnight UTC.

        ``datetime.fromisoformat`` accepts ``2024-06-01`` and would fabricate
        ``2024-06-01T00:00:00+00:00``, inventing an instant (and a sort
        position) the foreign row never stated.
        """
        self.assertEqual(timestamp_normalize("2024-06-01"), "2024-06-01")

    def test_week_date_and_basic_format_are_not_instants(self):
        """Week dates and basic format are left verbatim, not fabricated."""
        self.assertEqual(timestamp_normalize("2024-W01-1"), "2024-W01-1")
        self.assertEqual(timestamp_normalize("20240601T100000"), "20240601T100000")

    def test_unknown_offset_is_not_an_instant(self):
        """``-00:00`` is ISO 8601's unknown offset, not UTC.

        ``datetime.fromisoformat`` maps it to UTC, so normalizing it would
        stamp a foreign row whose instant is genuinely unknown as if it
        were known to the minute -- inventing a sort position (and, on
        import, a wrong ordering) the source never stated.  It is left
        verbatim like a date-only value, in every accepted spelling.
        """
        self.assertEqual(
            timestamp_normalize("2024-06-01T10:00:00-00:00"), "2024-06-01T10:00:00-00:00"
        )
        self.assertEqual(
            timestamp_normalize("2024-06-01T10:00:00-0000"), "2024-06-01T10:00:00-0000"
        )
        self.assertEqual(timestamp_normalize("2024-06-01T10:00:00-00"), "2024-06-01T10:00:00-00")

    def test_nanoseconds_truncate_to_microseconds(self):
        """Sub-microsecond precision cannot be stored; it truncates."""
        self.assertEqual(
            timestamp_normalize("2024-06-01T10:00:00.999999999+00:00"),
            "2024-06-01T10:00:00.999999+00:00",
        )


class TestTimestampNow(unittest.TestCase):
    """Tests for the injectable clock behind every created_at value."""

    def test_wall_clock_when_unset(self):
        """With no override the real clock is read, as it always was.

        Parse it back: ``endswith('+00:00')`` passes ``'now+00:00'`` or a
        local wall time with a UTC suffix.  Require a parseable UTC
        instant between the bracketing reads.
        """
        from datetime import UTC, datetime, timedelta

        from resembl.clock import parse_instant

        with patch.dict(os.environ):
            os.environ.pop(CLOCK_ENV_VAR, None)
            before = datetime.now(UTC)
            stamp = timestamp_now()
            after = datetime.now(UTC)
            parsed = require_value(parse_instant(stamp))
            self.assertEqual(parsed.utcoffset(), timedelta(0))
            self.assertLessEqual(before, parsed, stamp)
            self.assertLessEqual(parsed, after, stamp)

    def test_env_override_pins_the_stamp(self):
        """A pinned clock makes two runs write identical created_at values."""
        with patch.dict(os.environ, {CLOCK_ENV_VAR: "2024-06-01T10:00:00+00:00"}):
            self.assertEqual(timestamp_now(), "2024-06-01T10:00:00+00:00")
            self.assertEqual(timestamp_now(), timestamp_now())

    def test_env_override_is_re_expressed_in_utc(self):
        """A foreign offset is converted, so string ordering stays valid."""
        with patch.dict(os.environ, {CLOCK_ENV_VAR: "2024-06-01T12:00:00+02:00"}):
            self.assertEqual(timestamp_now(), "2024-06-01T10:00:00+00:00")

    def test_naive_override_is_read_as_utc(self):
        """A naive pin means UTC, never the host's local zone."""
        with patch.dict(os.environ, {CLOCK_ENV_VAR: "2024-06-01T10:00:00"}):
            self.assertEqual(timestamp_now(), "2024-06-01T10:00:00+00:00")

    def test_unparseable_override_fails_loud(self):
        """A bad override is not silently ignored: it would defeat the point."""
        with patch.dict(os.environ, {CLOCK_ENV_VAR: "not-a-date"}):
            with self.assertRaisesRegex(ValueError, CLOCK_ENV_VAR):
                timestamp_now()

    def test_monotonic_now_rejects_unparseable_override(self):
        """The duration clock fails fast on a bad pin instead of pinning to 0.

        Read paths (stats, server latency) call ``monotonic_now`` without
        ever stamping a row, so an unparseable ``RESEMBL_NOW`` there used to
        silently pin every elapsed value to 0.0 with no error anywhere.
        """
        from resembl.models import monotonic_now

        with patch.dict(os.environ, {CLOCK_ENV_VAR: "not-a-date"}):
            with self.assertRaisesRegex(ValueError, CLOCK_ENV_VAR):
                monotonic_now()
        with patch.dict(os.environ, {CLOCK_ENV_VAR: "2024-06-01T10:00:00+00:00"}):
            self.assertEqual(monotonic_now(), 0.0)

    def test_clock_pinned_and_retry_sleep_follow_the_pin(self):
        """``clock_pinned`` names a valid pin; ``_retry_sleep`` fails fast on a bad one.

        Health/metrics label pinned durations via ``clock_pinned``: a
        mutation always returning False would print 0.0 durations as real
        measurements. ``_retry_sleep`` under a typo'd pin must raise (like
        ``monotonic_now``) instead of silently skipping the wait on retry
        paths that never stamp a row; under a valid pin it must not sleep.
        """
        from unittest.mock import patch as _patch

        from resembl.clock import _retry_sleep, clock_pinned

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(CLOCK_ENV_VAR, None)
            self.assertFalse(clock_pinned())
        with patch.dict(os.environ, {CLOCK_ENV_VAR: "  "}):
            self.assertFalse(clock_pinned())
        with patch.dict(os.environ, {CLOCK_ENV_VAR: "2024-06-01T10:00:00+00:00"}):
            self.assertTrue(clock_pinned())
            with _patch("resembl.clock.time.sleep") as sleep:
                _retry_sleep(30.0)
            sleep.assert_not_called()
        with patch.dict(os.environ, {CLOCK_ENV_VAR: "not-a-date"}):
            with self.assertRaisesRegex(ValueError, CLOCK_ENV_VAR):
                clock_pinned()
            with self.assertRaisesRegex(ValueError, CLOCK_ENV_VAR):
                _retry_sleep(0.0)
        # Unpinned, the wait really sleeps (mocked: no wall-clock cost).
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(CLOCK_ENV_VAR, None)
            with _patch("resembl.clock.time.sleep") as sleep:
                _retry_sleep(0.25)
            sleep.assert_called_once_with(0.25)

    def test_avg_time_per_item_guards(self):
        """Unusable elapsed/count readings yield None, never NaN/negative/ZeroDivision.

        Callers print this average beside a verdict and serialize it to
        JSON: a NaN/Inf elapsed (poisoned clock reading), a negative
        reading, a huge-int elapsed overflowing ``math.isfinite``, a
        non-numeric elapsed, or a non-positive count must read None --
        deciding nothing, not the instant-looking 0.0 every budget
        accepts.  Dropping any guard propagates that value (or raises)
        into ``avg_time_per_snippet`` on export/reindex paths.
        """
        from resembl.clock import avg_time_per_item

        # Exact values: 9/3 and 1/4 are exact in binary
        # floating point, so ``==`` is the correct comparison here,
        # and these two pin the division itself, not an epsilon band.
        self.assertEqual(avg_time_per_item(9.0, 3), 3.0)
        self.assertEqual(avg_time_per_item(1, 4), 0.25)
        # The inexact case itself: 1/3 must not collapse to integer
        # division (0) or a truncated decimal. The production
        # division is one correctly rounded float division, so the
        # result is exactly the double ``1.0 / 3`` -- pin that with
        # ``==``, not ``assertAlmostEqual(places=15)``: the places=15
        # band (``round(|diff|, 15) == 0``, i.e. |diff| < 5e-16) also
        # passes a result one ulp off (0.33333333333333337) and a
        # truncated decimal (0.333333333333333), both wrong last-bit
        # quotients the exact equality refuses.
        self.assertEqual(avg_time_per_item(1, 3), 1.0 / 3)
        # -0.0 seconds is a real reading (a clock that has not moved):
        # ``-0.0 < 0`` is false, and ``usable_elapsed`` folds it to
        # +0.0 (``+ 0.0``), so the quotient is +0.0. Pin the sign bit:
        # ``assertEqual`` alone cannot tell -0.0 from +0.0, and a
        # "-0.0" in JSON output is a distinct (wrong) shipped value.
        import math

        neg_zero_avg = avg_time_per_item(-0.0, 5)
        self.assertIsNotNone(neg_zero_avg)
        assert neg_zero_avg is not None
        self.assertEqual(math.copysign(1.0, neg_zero_avg), 1.0)
        # Subnormal depth: the smallest positive double divided by 2
        # rounds to zero (round-half-even at the subnormal floor) --
        # pinned so a future switch to decimal division is a visible
        # behavior change, not a silent drift in printed averages.
        self.assertEqual(avg_time_per_item(5e-324, 2), 0.0)
        _bad_readings = (
            (10.0, 0),
            (10.0, -2),
            (float("nan"), 5),
            (float("inf"), 5),
            (float("-inf"), 5),
            (-3.0, 5),
            (10**400, 5),
            ("not-a-number", 5),
            # Count-type guards: a bool is an int subclass (``True``
            # would read as a one-item count and invent 10.0), a float
            # count divides fractionally, and a huge-int count
            # overflows the int-to-float conversion -- each is a
            # caller bug that must read None like the other unusable
            # readings instead of fabricating an average.
            (10.0, True),
            (10.0, False),
            (10.0, 2.0),
            (10.0, 2.5),
            (10.0, 10**400),
        )
        # Judge every unusable reading, not an emptied table: a loop
        # over zero cases passes with every guard dropped, printing
        # no verdict over the NaN/negative/bool readings this gate
        # exists to refuse.
        judged = 0
        for elapsed, count in _bad_readings:
            judged += 1
            with self.subTest(elapsed=elapsed, count=count):
                # ty: ignore[invalid-argument-type]: non-numeric probe
                result = avg_time_per_item(elapsed, count)
                self.assertIsNone(result)
        self.assertEqual(judged, len(_bad_readings))
        self.assertGreater(judged, 0, "no unusable reading judged: table truncated?")


class TestDBMerge(BaseDBTest):
    """Tests for the db_merge function."""

    def test_merge_normalizes_foreign_created_at(self):
        """Imported collection timestamps are re-expressed in UTC.

        A source database written with a non-UTC offset (or naively) must
        not leak verbatim into the local DB: rows are ordered by string
        comparison elsewhere, which only matches chronological order while
        every stored value carries the same offset.
        """
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        source_engine = create_engine(f"sqlite:///{tmp.name}")
        SQLModel.metadata.create_all(source_engine)
        with Session(source_engine) as src_session:
            src_session.add(
                Collection(
                    name="offset_col",
                    description="d",
                    created_at="2024-06-01T12:00:00+02:00",
                )
            )
            src_session.commit()
        source_engine.dispose()
        try:
            result = db_merge(self.session, tmp.name)
            self.assertEqual(result["added"], 0)
            merged = Collection.get_by_name(self.session, "offset_col")
            assert merged is not None
            self.assertEqual(merged.created_at, "2024-06-01T10:00:00+00:00")
        finally:
            os.unlink(tmp.name)

    def test_merge_stamps_null_created_at(self):
        """A source collection with a NULL created_at is stamped on import.

        The column is NOT NULL locally, so passing the NULL through aborts the
        whole merge on an IntegrityError; an empty string would store but sort
        the collection ahead of every real one.
        """
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        source_engine = create_engine(f"sqlite:///{tmp.name}")
        SQLModel.metadata.create_all(source_engine)
        # A source whose collection table predates the NOT NULL constraint
        # (hand-built, or written by another tool) can hold a NULL timestamp.
        with source_engine.begin() as conn:
            conn.execute(text("DROP TABLE collection"))
            conn.execute(
                text(
                    "CREATE TABLE collection ("
                    "name VARCHAR(128) PRIMARY KEY, "
                    "description VARCHAR NOT NULL, "
                    "created_at VARCHAR)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO collection (name, description, created_at) "
                    "VALUES ('null_col', 'd', NULL)"
                )
            )
        source_engine.dispose()
        try:
            result = db_merge(self.session, tmp.name)
            self.assertNotIn("error", result)
            merged = Collection.get_by_name(self.session, "null_col")
            assert merged is not None
            self.assertEqual(timestamp_normalize(merged.created_at), merged.created_at)
        finally:
            os.unlink(tmp.name)

    def test_merge_new_snippets(self):
        """Merging a source with unique snippets should add them."""
        source_path = self._create_source_db(
            [
                ("func_a", "MOV EAX, 1", [], None),
                ("func_b", "MOV EBX, 2", [], None),
            ]
        )
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["added"], 2)
            self.assertEqual(result["updated"], 0)
            self.assertEqual(result["skipped"], 0)
        finally:
            os.unlink(source_path)

    def test_merge_duplicate_snippets_skipped(self):
        """Merging identical snippets should skip them."""
        snippet_add(self.session, "func_a", "MOV EAX, 1")
        source_path = self._create_source_db(
            [
                ("func_a", "MOV EAX, 1", [], None),
            ]
        )
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["added"], 0)
            self.assertEqual(result["skipped"], 1)
        finally:
            os.unlink(source_path)

    def test_alias_only_merge_keeps_fingerprint_stamps(self):
        """A merge that adds no snippets leaves the fingerprint stamps alone.

        The stamps vouch for the whole stored fingerprint population; only
        new rows can change it (merge updates touch names/tags only).
        Clearing them on an alias-only merge would force the next ``find``
        into a full reindex for nothing.
        """
        from resembl.lsh import (
            fingerprint_ngram_get,
            fingerprint_perm_get,
            fingerprint_version_get,
        )
        from resembl.models import FINGERPRINT_VERSION

        _seed_current_stamps(self.session)
        snippet_add(self.session, "original", "MOV EAX, 1")
        source_path = self._create_source_db([("alias", "MOV EAX, 1", [], None)])
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["added"], 0)
            self.assertEqual(result["updated"], 1)
            self.assertEqual(fingerprint_version_get(self.session), FINGERPRINT_VERSION)
            self.assertEqual(fingerprint_ngram_get(self.session), 3)
            self.assertEqual(fingerprint_perm_get(self.session), 128)
        finally:
            os.unlink(source_path)

    def test_merge_with_additions_clears_fingerprint_stamps(self):
        """A merge that lands new rows still clears the stamps.

        Source blobs are copied verbatim and may carry a foreign format or
        permutation count, so the stamps must go whenever anything was
        added; the next ``find`` then reindexes once and normalizes.
        """
        from resembl.lsh import (
            fingerprint_ngram_get,
            fingerprint_perm_get,
            fingerprint_version_get,
        )

        _seed_current_stamps(self.session)
        source_path = self._create_source_db([("new_func", "MOV ECX, 9", [], None)])
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["added"], 1)
            self.assertIsNone(fingerprint_version_get(self.session))
            self.assertIsNone(fingerprint_ngram_get(self.session))
            self.assertIsNone(fingerprint_perm_get(self.session))
        finally:
            os.unlink(source_path)

    def test_merge_adds_new_names(self):
        """Merging should add new names to existing snippets."""
        snippet_add(self.session, "original_name", "MOV EAX, 1")
        source_path = self._create_source_db(
            [
                ("alias_name", "MOV EAX, 1", [], None),
            ]
        )
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["updated"], 1)
            checksum = string_checksum("MOV EAX, 1")
            s = require_value(snippet_get(self.session, checksum))
            self.assertIn("original_name", s.name_list)
            self.assertIn("alias_name", s.name_list)
        finally:
            os.unlink(source_path)

    def test_merge_preserves_primary_name(self):
        """A merge must not reassign the snippet's primary name.

        ``name_list[0]`` is the primary name: it drives display, export
        filenames, and YARA rule names.  New aliases are appended after the
        existing names (same convention as ``snippet_add_batch``), so the
        original primary name keeps its slot instead of being reordered by a
        sorted union.
        """
        snippet_add(self.session, "zeta_primary", "MOV EAX, 2")
        source_path = self._create_source_db(
            [
                ("alpha_alias", "MOV EAX, 2", [], None),
                ("beta_alias", "MOV EAX, 2", [], None),
            ]
        )
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["updated"], 1)
            s = require_value(snippet_get(self.session, string_checksum("MOV EAX, 2")))
            self.assertEqual(s.name_list[0], "zeta_primary")
            self.assertEqual(s.name_list[1:], ["alpha_alias", "beta_alias"])
        finally:
            os.unlink(source_path)

    def test_merge_adds_new_tags_independently(self):
        """Merging should add tags even if names didn't change (bug fix verification)."""
        snippet = snippet_add(self.session, "func", "MOV EAX, 1")
        source_path = self._create_source_db(
            [
                ("func", "MOV EAX, 1", ["new_tag"], None),
            ]
        )
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["updated"], 1)
            s = require_value(snippet_get(self.session, require_value(snippet).checksum))
            self.assertIn("new_tag", s.tag_list)
        finally:
            os.unlink(source_path)

    def test_merge_overlap_batches_local_lookups(self):
        """Merging heavily-overlapping databases must not do one SELECT per overlap.

        The overlap path used ``session.get`` once per matching checksum (an
        N+1 when consolidating two databases that mostly contain the same
        content).  Local rows are now fetched in chunked IN batches; assert
        the local SELECT count stays bounded while merging 120 overlaps.
        """
        # Seed the local database with 120 snippets (one batched insert).
        from resembl.core import snippet_add_batch, snippet_prepare

        prepared = [
            p
            for p in (
                snippet_prepare(f"s{i}", f"PUSH EBP\nMOV EAX, {i}\nPOP EBP\nRET", 3)
                for i in range(120)
            )
            if p
        ]
        # The SELECT bound below is meaningless if seeding dropped rows
        # (snippet_prepare filters empties): prove all 120 overlaps exist
        # before counting merge SELECTs, or a short seed passes by timing
        # less work (§4 never-reached-work).
        self.assertEqual(len(prepared), 120)
        snippet_add_batch(self.session, prepared)

        # Source: the same 120 codes under new names (forces merges) + 10 new.
        source_snippets = [
            (f"s{i}_src", f"PUSH EBP\nMOV EAX, {i}\nPOP EBP\nRET", [], None) for i in range(120)
        ] + [(f"t{i}", f"PUSH ECX\nMOV EBX, {i}\nPOP ECX\nRET", [], None) for i in range(10)]
        source_path = self._create_source_db(source_snippets)

        try:
            with counting_selects(self.engine) as counts:
                result = db_merge(self.session, source_path)
        finally:
            os.unlink(source_path)

        self.assertEqual(result["added"], 10)
        self.assertEqual(result["updated"], 120)
        # 120 overlaps resolved via chunked IN fetches, not 120 SELECTs.
        # Exact pin (measured 3), not a bound: any count in (3, 6] passes
        # a plain upper bound while proving less chunked work ran, and
        # any count in [1, 3) passes a floor while a listener that fired
        # once on unrelated work (a seed select) and then died would
        # still read as a passing gate over a merge that skipped its
        # lookups. Equality proves the listener fired on the full
        # chunked path; a per-overlap regression (120) fails it by far.
        # A legitimate extra fetch moves this pin on purpose, with its
        # reason, instead of sliding inside a bound.
        self.assertEqual(
            counts["select"],
            3,
            "merge SELECT count drifted from the chunked path (3); "
            "120 means per-overlap N+1, <3 means a lookup was skipped",
        )

    def test_merge_heals_corrupt_source_blob_from_code(self):
        """A corrupt source blob is recomputed from its code, never deserialized.

        Source databases are untrusted input: a non-packed fingerprint blob
        (corrupt or hostile pickle) must not be unpickled.  The row is healed
        by recomputing the fingerprint from the source row's code instead of
        skipping it.
        """
        source_path = self._create_source_db(
            [
                ("a", "MOV EAX, 1", [], None),
                ("b", "MOV EBX, 2", [], None),
                ("c", "MOV ECX, 3", [], None),
            ]
        )
        try:
            src_engine = create_engine(f"sqlite:///{source_path}")
            with Session(src_engine) as ss:
                row = require_value(ss.exec(select(Snippet)).first())
                row.minhash = b"corrupt-blob"
                corrupted_checksum = row.checksum
                ss.add(row)
                ss.commit()
            src_engine.dispose()

            result = db_merge(self.session, source_path)
            self.assertEqual(result["added"], 3)  # every row imported
            self.assertEqual(result["skipped"], 0)
            healed = Snippet.get_by_checksum(self.session, corrupted_checksum)
            assert healed is not None
            self.assertTrue(healed.minhash.startswith(b"RMLH"))
        finally:
            os.unlink(source_path)

    def test_merge_imports_collections(self):
        """Merging should create collections from the source if missing."""
        source_path = self._create_source_db(
            snippets=[("func", "MOV EAX, 1", [], "imported_col")],
            collections=[("imported_col", "From source DB")],
        )
        try:
            db_merge(self.session, source_path)
            col = Collection.get_by_name(self.session, "imported_col")
            assert col is not None
            self.assertEqual(col.description, "From source DB")
        finally:
            os.unlink(source_path)


class TestVersioning(BaseDBTest):
    """Tests for snippet version history."""

    def test_version_list_empty(self):
        """A snippet with no versions should return empty list."""
        snippet = require_value(snippet_add(self.session, "func", "RET"))
        versions = snippet_version_list(self.session, snippet.checksum)
        self.assertEqual(len(versions), 0)

    def test_version_list_after_manual_insert(self):
        """Manually inserted versions should be retrievable."""
        snippet = require_value(snippet_add(self.session, "func", "RET"))
        v = SnippetVersion(
            id=1,
            snippet_checksum=snippet.checksum,
            code="old code",
            minhash=snippet.minhash,
        )
        self.session.add(v)
        self.session.commit()
        versions = snippet_version_list(self.session, snippet.checksum)
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["snippet_checksum"], snippet.checksum)


class TestResemblConfig(unittest.TestCase):
    """Tests for ResemblConfig dict-like interface."""

    def test_defaults(self):
        cfg = ResemblConfig()
        self.assertEqual(cfg.top_n, 5)

    def test_items(self):
        cfg = ResemblConfig()
        items = cfg.items()
        keys = [k for k, v in items]
        self.assertIn("lsh_threshold", keys)
        self.assertIn("top_n", keys)

    def test_update_from_dict(self):
        cfg = ResemblConfig()
        cfg.update({"top_n": 15, "format": "json"})
        self.assertEqual(cfg.top_n, 15)
        self.assertEqual(cfg.format, "json")

    def test_update_from_config(self):
        cfg1 = ResemblConfig(top_n=100)
        cfg2 = ResemblConfig()
        cfg2.update(cfg1)
        self.assertEqual(cfg2.top_n, 100)

    def test_to_dict(self):
        cfg = ResemblConfig()
        d = cfg.to_dict()
        self.assertIsInstance(d, dict)
        self.assertEqual(d["top_n"], 5)


class TestModelMethods(BaseDBTest):
    """Tests for model class methods not covered elsewhere."""

    def test_snippet_get_by_name(self):
        """Snippet.get_by_name should find snippets by their alias."""
        added = require_value(snippet_add(self.session, "my_function", "PUSH EBP; MOV EBP, ESP"))
        found = Snippet.get_by_name(self.session, "my_function")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.checksum, added.checksum)

    def test_snippet_get_by_name_special_characters(self):
        """Names with quotes, backslashes, or LIKE wildcards stay findable.

        The stored names are JSON-encoded, so a name containing ``"`` is
        persisted as ``\\"``: a probe built from the raw name could never
        match its own stored form.  ``%`` and ``_`` must match themselves,
        not widen the SQL pattern.
        """
        for name in ('quote"name', "back\\slash", "percent%name", "under_score"):
            added = require_value(snippet_add(self.session, name, f"NOP  # {name}"))
            found = Snippet.get_by_name(self.session, name)
            self.assertIsNotNone(found, name)
            assert found is not None, name
            self.assertEqual(found.checksum, added.checksum, name)

    def test_snippet_get_by_collection_empty(self):
        """get_by_collection should return empty for nonexistent collection."""
        results = Snippet.get_by_collection(self.session, "none")
        self.assertEqual(len(results), 0)

    def test_collection_get_all(self):
        """Collection.get_all should return all collections."""
        collection_create(self.session, "a")
        collection_create(self.session, "b")
        all_cols = Collection.get_all(self.session)
        self.assertEqual(len(all_cols), 2)

    def test_collection_get_all_limit_bounds(self):
        """get_all caps at *limit* and a non-positive limit returns nothing.

        The ``limit <= 0`` guard is the boundary: without it the capped
        query would hand the backend a LIMIT 0/-1 clause (SQLite treats
        a negative LIMIT as unbounded, returning every collection for a
        caller that asked for none).
        """
        for name in ("c", "a", "b"):
            collection_create(self.session, name)
        self.assertEqual([c.name for c in Collection.get_all(self.session)], ["a", "b", "c"])
        self.assertEqual([c.name for c in Collection.get_all(self.session, 2)], ["a", "b"])
        self.assertEqual(Collection.get_all(self.session, 0), [])
        self.assertEqual(Collection.get_all(self.session, -1), [])

    def test_snippet_version_get_by_checksum(self):
        """SnippetVersion.get_by_checksum should return versions newest first."""
        snippet = require_value(snippet_add(self.session, "func", "NOP"))
        v1 = SnippetVersion(
            id=1,
            snippet_checksum=snippet.checksum,
            code="v1",
            minhash=snippet.minhash,
            created_at="2024-01-01T00:00:00+00:00",
        )
        v2 = SnippetVersion(
            id=2,
            snippet_checksum=snippet.checksum,
            code="v2",
            minhash=snippet.minhash,
            created_at="2025-01-01T00:00:00+00:00",
        )
        self.session.add_all([v1, v2])
        self.session.commit()
        versions = SnippetVersion.get_by_checksum(self.session, snippet.checksum)
        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[0].code, "v2")


class TestDBMergeFailure(unittest.TestCase):
    """Error paths of ``db_merge``: partial state stays usable and healable."""

    def setUp(self):
        # Same shared-engine shape as BaseDBTest (see its docstring):
        # schema once, empty tables per test, no per-test engine churn.
        BaseDBTest.setUpClass()  # idempotent; the probe below gates repeats
        self.engine = BaseDBTest._SHARED_ENGINE  # pylint: disable=protected-access
        BaseDBTest._restore_missing_tables()  # pylint: disable=protected-access
        with Session(self.engine) as session:
            for name in BaseDBTest._TABLES_REVERSED:  # pylint: disable=protected-access
                OrmSession.execute(session, text(f"DELETE FROM {name}"))
            session.commit()
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        BaseDBTest._restore_missing_tables()  # pylint: disable=protected-access
        with Session(self.engine) as session:
            for name in BaseDBTest._TABLES_REVERSED:  # pylint: disable=protected-access
                OrmSession.execute(session, text(f"DELETE FROM {name}"))
            session.commit()

    def _raw_row(self, i: int) -> dict:
        """Build one raw source row dict: its code's checksum, an empty fingerprint."""
        from resembl.minhash import MinHash
        from resembl.scoring import minhash_pack

        code = f"MOV EAX, {i}"
        lexed = snippet_lex(code)
        assert lexed is not None
        return {
            "checksum": lexed[0],
            "names": json.dumps([f"snippet_{i}"]),
            "code": code,
            "minhash": minhash_pack(MinHash(num_perm=128)),
        }

    def _create_raw_source_db(self, rows) -> str:
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        engine = create_engine(f"sqlite:///{tmp.name}")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as src_session:
            src_session.add_all([Snippet(**kwargs) for kwargs in rows])
            src_session.commit()
        engine.dispose()
        return tmp.name

    def test_merge_failure_rolls_back_and_clears_stamps(self):
        """A crash between committed chunks leaves a usable, healable database.

        ``flush_new_rows`` commits each filled chunk, so a failure midway
        strands earlier chunks in the destination.  The error handler must
        roll back the aborted transaction (the caller's session keeps
        working) and clear the fingerprint stamps whenever rows landed:
        the copied blobs may be foreign-format, and an unchanged stamp
        would vouch for them — every later find would skip those snippets
        as stale instead of healing them with one reindex.
        """
        from sqlmodel import func

        from resembl.lsh import fingerprint_ngram_get, fingerprint_version_get

        rows = [self._raw_row(i) for i in range(5001)]
        source_path = self._create_raw_source_db(rows)
        _seed_current_stamps(self.session)

        import resembl.core as core_mod

        real_insert = core_mod._insert_snippet_rows
        calls = {"n": 0}

        def flaky_insert(session, insert_rows, batch_size=500):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("simulated disk full")
            real_insert(session, insert_rows, batch_size)

        try:
            with patch.object(core_mod, "_insert_snippet_rows", side_effect=flaky_insert):
                result = db_merge(self.session, source_path)
            self.assertIn("error", result)
            # The first chunk (merge_flush_size rows) was committed before
            # the failure; it must still be readable through this session.
            count = self.session.exec(select(func.count(col(Snippet.checksum)))).one()
            self.assertEqual(count, 5000)
            # Rows landed, so the stamps must have been cleared: the next
            # find reindexes once over the partial merge.
            self.assertIsNone(fingerprint_version_get(self.session))
            self.assertIsNone(fingerprint_ngram_get(self.session))
        finally:
            os.unlink(source_path)

    def test_merge_skips_corrupt_metadata_rows(self):
        """Source rows whose names/tags are not JSON arrays are skipped.

        The columns are copied verbatim into the destination; one poisoned
        row would otherwise crash every later read of the merged snippet
        (and abort future merges touching it) with a raw JSONDecodeError.
        """
        good = self._raw_row(1)
        bad_names = self._raw_row(2)
        bad_names["names"] = "not json"
        bad_tags = self._raw_row(3)
        bad_tags["tags"] = "{nope"
        nested_names = self._raw_row(4)
        # A deeply nested document recurses in the JSON decoder and
        # raises RecursionError, which is not a ValueError: the merge
        # must skip that row like any other corrupt metadata row.
        nested_names["names"] = "[" * 200000 + "]" * 200000
        source_path = _create_legacy_source_db([good, bad_names, bad_tags, nested_names])

        # A local row sharing the corrupt-names checksum exercises the
        # existing-row branch of the merge as well as the new-row one.
        shared_key = bad_names["checksum"]
        self.session.add(
            Snippet(
                checksum=shared_key,
                names=json.dumps(["local_2"]),
                code="MOV EAX, 999",
                minhash=self._raw_row(2)["minhash"],
            )
        )
        self.session.commit()
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["added"], 1)
            self.assertEqual(result["skipped"], 3)
            # Every stored names column still parses: reads cannot crash
            # on metadata, and the pre-existing row kept its own names.
            stored = {
                checksum: json.loads(names)
                for checksum, names in self.session.exec(
                    select(Snippet.checksum, Snippet.names)
                ).all()
            }
            self.assertIn("local_2", stored[shared_key])
        finally:
            os.unlink(source_path)

    def test_merge_drops_empty_alias_and_tag_entries(self):
        """Empty names/tags in a source row never reach the destination.

        Writers refuse empty aliases and tags, but a source row storing
        ``[""]`` or ``[" "]`` passes the JSON-list shape check; copying it
        verbatim (or unioning it in) left an unreachable empty primary
        name (new-row branch) and an empty tag (both branches) stored.
        """
        new_row = self._raw_row(1)
        new_row["names"] = json.dumps(["", "  ", "real_name"])
        new_row["tags"] = json.dumps(["", "realtag"])
        existing_row = self._raw_row(2)
        existing_row["names"] = json.dumps(["second_name"])
        existing_row["tags"] = json.dumps(["  "])
        source_path = self._create_raw_source_db([new_row, existing_row])
        self.session.add(
            Snippet(
                checksum=existing_row["checksum"],
                names=json.dumps(["local_2"]),
                code=existing_row["code"],
                minhash=existing_row["minhash"],
                tags=json.dumps(["localtag"]),
            )
        )
        self.session.commit()
        try:
            result = db_merge(self.session, source_path)
            self.assertEqual(result["added"], 1)
            self.assertEqual(result["updated"], 1)
            added = snippet_get(self.session, new_row["checksum"])
            self.assertIsNotNone(added)
            assert added is not None
            self.assertEqual(added.name_list, ["real_name"])
            self.assertEqual(added.tag_list, ["realtag"])
            updated = snippet_get(self.session, existing_row["checksum"])
            self.assertIsNotNone(updated)
            assert updated is not None
            self.assertEqual(updated.name_list, ["local_2", "second_name"])
            self.assertEqual(updated.tag_list, ["localtag"])
        finally:
            os.unlink(source_path)

    def test_merge_disposes_source_engine_when_session_open_fails(self):
        """A source engine whose session fails to open is disposed, not leaked.

        ``db_merge`` returns the error without reaching the ``finally``
        that disposes the source engine; the engine created just before
        the failure must still release its pool.
        """
        source_path = self._create_raw_source_db([self._raw_row(1)])
        created = []
        dispose_calls = []
        real_create = __import__("resembl.database", fromlist=["create_db_engine"]).create_db_engine

        def capturing_create(url, **kwargs):
            engine = real_create(url, **kwargs)
            real_dispose = engine.dispose

            def counting_dispose(*a, **k):
                dispose_calls.append(1)
                return real_dispose(*a, **k)

            engine.dispose = counting_dispose
            created.append(engine)
            return engine

        try:
            with (
                patch("resembl.database.create_db_engine", side_effect=capturing_create),
                patch("resembl.core.Session", side_effect=RuntimeError("boom")),
            ):
                result = db_merge(self.session, source_path)
            self.assertIn("error", result)
            self.assertEqual(len(created), 1)
            # The engine built just before the failure must be disposed:
            # without it its pool (and any connection it later opens) is
            # pinned for the life of the process.  A disposed SQLAlchemy
            # engine silently recreates its pool on a fresh connect, so
            # pin the dispose call itself rather than a connect failure.
            self.assertEqual(dispose_calls, [1])
        finally:
            os.unlink(source_path)


class TestCountingSelectsClassification(unittest.TestCase):
    """The SELECT fast path must classify exactly like the full scan.

    ``counting_selects`` accepts a bare ``SELECT`` on a six-character
    fast path and runs comment stripping plus the WITH verb hunt only
    otherwise. Each statement below pins one lane of that split: a
    bare select (fast path), a comment-led select and a leading-space
    select (fall through to stripping), a CTE select (verb hunt,
    counted) and a CTE insert (verb hunt, not counted), plus plain
    writes (never counted). A fast path that swallowed a comment-led
    select as a write, or counted a CTE insert, would let a per-row
    regression pass the bounded-SELECT gates vacuously or false-fail
    a batched merge -- the verdicts are counts, not timings.
    """

    def test_classification_lanes_agree_with_the_scan(self):
        engine = create_engine("sqlite:///:memory:")
        try:
            SQLModel.metadata.create_all(engine)
            with Session(engine) as session:
                OrmSession.execute(session, text("CREATE TABLE probe (x INTEGER)"))
                session.commit()
            counted = [
                "SELECT 1",
                "select 1",
                "/* led */ SELECT 1",
                "-- led\nSELECT 1",
                "  SELECT 1",
                "WITH p AS (SELECT 1) SELECT * FROM p",
            ]
            uncounted = [
                "INSERT INTO probe VALUES (1)",
                "WITH p AS (SELECT 1) INSERT INTO probe SELECT * FROM p",
                "UPDATE probe SET x = 2",
                "DELETE FROM probe",
            ]
            with Session(engine) as session, counting_selects(engine) as counts:
                for stmt in counted:
                    OrmSession.execute(session, text(stmt)).all()
                    session.commit()
                for stmt in uncounted:
                    # INSERT/UPDATE/DELETE return no rows, so there is
                    # nothing to fetch; executing still passes the
                    # statement through the listener.
                    OrmSession.execute(session, text(stmt))
                    session.commit()
                self.assertEqual(counts["select"], len(counted))
            # Direct classifier verdicts for statement shapes sqlite
            # will not execute (the lookalikes above would be syntax
            # errors, never reaching the listener as text): the
            # fast path and the stripped scan must agree that a verb
            # prefix glued to an identifier character is not the verb.
            from tests import _statement_is_select

            for stmt in counted:
                self.assertTrue(_statement_is_select(stmt), stmt)
            for stmt in (
                "SELECTX1",
                "  SELECTX1",
                "/*x*/ SELECTX1",
                "SELECT1",
                "WITHX p AS (SELECT 1) SELECT * FROM p",
                "WITH p AS (SELECT 1) SELECTX * FROM p",
                "WITH p AS (SELECT 1) INSERTX INTO probe SELECT * FROM p",
                "WITH p AS (SELECT 1) UPDATE_X probe SET x = 2",
                # Unmatched close at depth zero refuses, never a read.
                "WITH p AS (SELECT 1)) SELECT * FROM p",
            ):
                self.assertFalse(_statement_is_select(stmt), stmt)
            # Parens in literals, quoted identifiers and comments are
            # not grouping: a stray ')' there drove depth negative and
            # hid the main SELECT (zero count, vacuous gate), a stray
            # '(' hid it at depth 1. Doubled quotes escape inside.
            for stmt in (
                "WITH p AS (SELECT ')') SELECT * FROM p",
                "WITH p AS (SELECT '(') SELECT * FROM p",
                "WITH p AS (SELECT 'a(b') SELECT * FROM p",
                'WITH p AS (SELECT "a)b") SELECT * FROM p',
                "WITH p AS (SELECT `x)y`) SELECT * FROM p",
                "WITH p AS (SELECT [x)y]) SELECT * FROM p",
                "WITH p AS (SELECT 'it''s ) x') SELECT * FROM p",
                'WITH p AS (SELECT "a""b)c") SELECT * FROM p',
                "WITH p AS (SELECT 1 -- )\n) SELECT * FROM p",
                "WITH p AS (SELECT 1 /* ) */) SELECT * FROM p",
            ):
                self.assertTrue(_statement_is_select(stmt), stmt)
            for stmt in (
                "WITH p AS (SELECT ')') INSERT INTO probe SELECT * FROM p",
                "WITH p AS (SELECT '(') INSERT INTO probe SELECT * FROM p",
            ):
                self.assertFalse(_statement_is_select(stmt), stmt)
        finally:
            engine.dispose()


class TestCountingSelectsFreeze(unittest.TestCase):
    """``counting_selects`` verdicts must not move after the ``with`` exits.

    The listener increments on the executing thread while the caller
    reads after the context manager has removed it.  Without the
    teardown freeze an in-flight dispatch (worker thread still inside
    its SELECT when the body returns) lands after ``remove`` and
    changes the verdict under the caller; with it, the frozen count
    is stable however long the workers keep running.
    """

    def test_count_is_frozen_after_context_exit_while_workers_run(self):
        import threading
        import time

        from sqlalchemy.pool import StaticPool

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        SQLModel.metadata.create_all(engine)
        stop = threading.Event()
        # Worker failures must fail the test, not die silently in a
        # daemon thread: without capture, a worker that raises on its
        # first SELECT leaves the other worker to satisfy the
        # count>0 verdict and the dead thread passes the is_alive
        # check below.  Collect and re-raise in the finally.
        worker_errors: list[BaseException] = []
        worker_errors_lock = threading.Lock()
        # Selects the workers actually executed (incremented after each
        # SELECT returns), so the post-freeze verdict below can wait
        # for proof the workers kept running instead of sleeping a
        # fixed interval a loaded runner may starve.
        executed: list[int] = [0]
        executed_lock = threading.Lock()

        # Hoisted out of the worker loop: ``text("SELECT 1")`` parses
        # the clause on every call, and the workers re-issue it for the
        # whole freeze window.  One clause, reused, is the same
        # statement through the same listener.
        _select_one = text("SELECT 1")

        def _work() -> None:
            # A connection-level ``SELECT 1`` (the file's DROP TABLE
            # precedent): ``Session.exec(text(...))`` matches no
            # overload, and the listener keys on the statement text
            # either way.  Consume lazily: ``.all()`` on a scalar
            # select raises in the worker, which pytest would surface
            # as an unhandled thread exception rather than a failure
            # at the verdict.
            try:
                with engine.connect() as worker:
                    # Throttle the spin: an unbounded SELECT loop burns a
                    # core per worker and floods the listener lock for the
                    # full post-freeze window; the verdict only needs
                    # the listener firing, not millions of executions.
                    while not stop.wait(0.001):
                        worker.execute(_select_one).all()
                        with executed_lock:
                            executed[0] += 1
            except BaseException as exc:  # re-raised in finally below
                with worker_errors_lock:
                    worker_errors.append(exc)

        workers = [threading.Thread(target=_work, daemon=True) for _ in range(2)]
        try:
            with counting_selects(engine) as counts:
                for worker in workers:
                    worker.start()
                # Bounded spin for the verdict to be live (proves the
                # listener fired), not a fixed sleep: both workers must
                # have executed a select AND the listener count must be
                # live before the freeze is asked to hold it. Polling
                # ``counts`` alone accepts a verdict the first worker
                # satisfied while the second never ran (its failure
                # surfaces only in ``worker_errors`` at teardown, after
                # the freeze verdict already passed); requiring one
                # executed select per worker proves each thread
                # challenged the listener before the freeze was judged.
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    with executed_lock:
                        executed_now = executed[0]
                    with worker_errors_lock:
                        errors_now = len(worker_errors)
                    if errors_now:
                        break
                    if executed_now >= len(workers) and counts["select"] > 0:
                        break
                    time.sleep(0.001)
                with executed_lock:
                    executed_at_live = executed[0]
                self.assertGreaterEqual(
                    executed_at_live,
                    len(workers),
                    "workers did not each execute a select; freeze verdict unchallenged",
                )
                self.assertGreater(counts["select"], 0, "SELECT counter never fired")
            frozen = counts["select"]
            # Workers still running and still selecting: every later
            # read must return the frozen verdict. Wait until the
            # workers have provably executed selects after the freeze
            # (a separate counter the listener cannot see), not a
            # fixed interval a loaded runner can starve past: 20 worker
            # iterations (10 per worker past the freeze) proves each
            # worker kept selecting after the freeze -- a broken freeze
            # would move on the first post-freeze increment -- while
            # paying ~20ms at the 1ms throttle instead of 200ms for a
            # witness ten times larger than the verdict needs.
            with executed_lock:
                executed_at_freeze = executed[0]
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                with executed_lock:
                    if executed[0] >= executed_at_freeze + 20:
                        break
                time.sleep(0.001)
            else:
                self.fail("workers did not select after the freeze; verdict unchallenged")
            self.assertEqual(counts["select"], frozen)
            self.assertEqual(counts.get("select"), frozen)
        finally:
            stop.set()
            for worker in workers:
                worker.join(timeout=5)
            self.assertFalse(
                any(worker.is_alive() for worker in workers), "worker thread outlived its test"
            )
            engine.dispose()
            if worker_errors:
                raise worker_errors[0]

    def test_every_dict_path_takes_the_counter_lock(self):
        """No dict entry point bypasses ``counts_lock``.

        The listener increments under the lock; a verdict read through
        ``in``/``==``/``repr``/``copy`` or a write through
        ``counts["select"] = ...``/``setdefault``/``pop``/``update``/
        ``clear`` must take the same lock, or it races the increment
        (torn snapshot free-threaded, mid-increment verdict under the
        GIL). Holding the lock from this thread makes every unlocked
        path block, so each operation runs in a worker joined with a
        timeout: a path that skips the lock finishes while the lock
        is held and fails, a deadlock fails on the join timeout.
        """
        import threading

        from tests import counting_selects as _counting_selects

        engine = create_engine("sqlite:///:memory:")
        try:
            SQLModel.metadata.create_all(engine)
            with _counting_selects(engine) as counts:
                operations = [
                    ("contains", lambda: "select" in counts),
                    # pylint: disable-next=use-implicit-booleaness-not-comparison
                    ("eq", lambda: counts == {}),
                    # pylint: disable-next=use-implicit-booleaness-not-comparison
                    ("ne", lambda: counts != {}),
                    ("repr", lambda: repr(counts)),
                    ("str", lambda: str(counts)),
                    ("copy", counts.copy),
                    ("setitem", lambda: counts.__setitem__("select", 1)),
                    ("setdefault", lambda: counts.setdefault("select", 0)),
                    ("update", lambda: counts.update({"select": 1})),
                    ("pop", lambda: counts.pop("missing", -1)),
                    ("popitem", counts.popitem),
                    ("delitem", lambda: counts.__delitem__("select")),
                    ("clear", counts.clear),
                    # ``__reversed__`` must snapshot like ``__iter__`` and
                    # ``|=`` must take the lock like ``update``; both
                    # otherwise reach the live dict unlocked.
                    ("reversed", lambda: list(reversed(counts))),
                    ("ior", lambda: counts.__ior__({"select": 1})),
                    # ``|`` merges through keys()/__getitem__ per key:
                    # without an atomic snapshot it tears across a
                    # listener increment (see ``__or__`` in tests).
                    ("or", lambda: counts | {"select": 1}),
                    ("ror", lambda: {"select": 1} | counts),
                ]
                for name, operation in operations:
                    counts["select"] = 1
                    counts_lock = counts._lock  # ty: ignore[missing-attribute]
                    started = threading.Event()
                    finished = threading.Event()
                    # ``reached_op`` fires inside the probe wrapper just
                    # before the operation call (after ``started``), so the
                    # blocked check below can wait on the *next* event the
                    # probe would set after the operation rather than a
                    # fixed window -- see the comment at ``blocked``.
                    reached_op = threading.Event()
                    errors: list[BaseException] = []
                    # Set by the probe itself only when it completes
                    # while the main thread still holds counts_lock
                    # (``held`` is cleared after the with-block, so a
                    # completion after release cannot set it). The
                    # bounded window below can miss an unlocked path
                    # whose completion lands just after 10ms (a loaded
                    # runner scheduling the trivial op late), reading
                    # ``blocked`` true over work that ran unlocked;
                    # this entrant-recorded witness survives that gap
                    # and is judged after the join below, when every
                    # completion is published.
                    finished_while_held = threading.Event()
                    held = threading.Event()
                    held.set()

                    def probe(  # pylint: disable=dangerous-default-value
                        _operation=operation,
                        _started=started,
                        _finished=finished,
                        _errors=errors,
                        _held=held,
                        _finished_while_held=finished_while_held,
                        _reached_op=reached_op,
                    ):
                        _started.set()
                        _reached_op.set()
                        try:
                            _operation()
                        except BaseException as exc:
                            _errors.append(exc)
                        finally:
                            if _held.is_set():
                                _finished_while_held.set()
                            _finished.set()

                    worker = threading.Thread(target=probe, daemon=True)
                    try:
                        with counts_lock:
                            worker.start()
                            # The witness must be the probe reaching the
                            # operation, not the wall clock: ``finished``
                            # staying unset also reads true when the
                            # worker was never scheduled, so an unlocked
                            # path on a starved runner passed without
                            # ever running. Require the probe to have
                            # reached the operation (``reached_op``, set
                            # immediately before the call, inside the lock
                            # window) and still not finished: it is then
                            # provably at the operation, held only by the
                            # lock. An unlocked path runs to ``finished``
                            # at once, so poll ``finished`` for a short
                            # window *after* ``reached_op`` -- the probe is
                            # already at the call, so no scheduling wait
                            # is left to pay -- instead of a fixed wait
                            # that also paid when the worker had not yet
                            # been scheduled. 17 operations at 0.05s each
                            # were ~all of this test's wall time.
                            reached = started.wait(5) and reached_op.wait(5)
                            blocked = not finished.is_set()
                            if reached and blocked:
                                # Probe is at the operation: give an
                                # unlocked path its (immediate) chance to
                                # finish, bounded small; a locked path
                                # stays blocked on counts_lock.
                                blocked = not finished.wait(0.01)
                            # Clear inside the lock window: clearing after
                            # the with-block released counts_lock lets a
                            # just-unblocked locked probe complete and
                            # observe held unset, so finished_while_held
                            # never records a finish that began while held.
                            held.clear()
                        self.assertTrue(
                            reached,
                            f"{name} probe never started under counts_lock; verdict unchallenged",
                        )
                        self.assertTrue(
                            blocked,
                            f"{name} bypassed counts_lock while the listener could increment",
                        )
                        worker.join(timeout=5)
                        self.assertFalse(worker.is_alive(), f"{name} deadlocked on counts_lock")
                        # Entrant-recorded re-check after the join: a
                        # completion after the 10ms window but before
                        # release set finished_while_held, and the join
                        # publishes it. Either witness failing refuses
                        # the pass.
                        self.assertFalse(
                            finished_while_held.is_set(),
                            f"{name} finished while counts_lock was held (late entrant)",
                        )
                        if errors and name != "popitem":
                            raise errors[0]
                    finally:
                        if worker.is_alive():
                            worker.join(timeout=5)
        finally:
            engine.dispose()

    def test_self_update_and_self_ior_do_not_deadlock(self):
        """``counts.update(counts)`` / ``counts |= counts`` must terminate.

        ``dict.update``/``dict.__ior__`` merge a dict-subclass peer
        through its ``keys()``/``__getitem__``, which take the same
        non-reentrant lock the wrapper already holds: forwarding
        ``self`` into the ``super()`` call deadlocked outright (plain
        ``dict`` self-update is a no-op, so the wrapper regressed it).
        Run each shape in a joined worker so a deadlock fails on the
        join timeout instead of hanging the suite.
        """
        import threading

        from tests import counting_selects as _counting_selects

        engine = create_engine("sqlite:///:memory:")
        try:
            SQLModel.metadata.create_all(engine)
            with _counting_selects(engine) as counts:
                counts["select"] = 7
                for name, operation in [
                    ("self-update", lambda: counts.update(counts)),
                    ("self-ior", lambda: counts.__ior__(counts)),
                ]:
                    errors: list[BaseException] = []

                    def run(  # pylint: disable=dangerous-default-value
                        _operation=operation, _errors=errors
                    ) -> None:
                        try:
                            _operation()
                        except BaseException as exc:  # re-raised below
                            _errors.append(exc)

                    worker = threading.Thread(target=run, daemon=True)
                    worker.start()
                    worker.join(timeout=5)
                    self.assertFalse(
                        worker.is_alive(), f"{name} deadlocked re-acquiring counts_lock"
                    )
                    if errors:
                        raise errors[0]
                    self.assertEqual(counts["select"], 7, f"{name} changed the count")
        finally:
            engine.dispose()

    def test_cross_update_between_counters_does_not_deadlock(self):
        """Concurrent ``a.update(b)`` / ``b.update(a)`` must not invert locks.

        Merging a peer under ``self``'s lock while the peer's merge
        reads through the peer's lock inverts acquisition order when
        both directions run at once. The peer is snapshotted under
        its own lock first (one lock at a time); this test drives
        both directions concurrently and requires both to finish.
        """
        import threading

        from tests import _SelectCounts

        first = _SelectCounts(threading.Lock())
        second = _SelectCounts(threading.Lock())
        dict.__setitem__(first, "select", 1)
        dict.__setitem__(second, "select", 2)
        errors: list[BaseException] = []
        errors_lock = threading.Lock()

        def cross(src: _SelectCounts, dst: _SelectCounts) -> None:
            try:
                for _ in range(200):
                    src.update(dst)
            except BaseException as exc:  # re-raised below
                with errors_lock:
                    errors.append(exc)

        workers = [
            threading.Thread(target=cross, args=(first, second), daemon=True),
            threading.Thread(target=cross, args=(second, first), daemon=True),
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=10)
        self.assertFalse(
            any(worker.is_alive() for worker in workers),
            "cross-update deadlocked on inverted lock order",
        )
        if errors:
            raise errors[0]


if __name__ == "__main__":
    unittest.main()
