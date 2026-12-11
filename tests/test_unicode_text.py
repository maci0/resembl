"""Guard the encoding and normalization rules for user text.

Names are identity: a collection's primary key, a snippet alias, and the
stem of an exported file.  The text they come from is arbitrary — a
filesystem name (macOS hands out decomposed spellings, Linux composed
ones), a command-line argument, a file whose bytes are read as UTF-8 — so
these tests pin the one form every path agrees on (NFC), and the escaping
that keeps a control character from silently changing an exported rule.
"""

# pylint: disable=protected-access  # tests exercise private internals

import json
import os
import tempfile
import unicodedata
import unittest
from email.message import Message
from typing import ClassVar
from unittest.mock import patch

from sqlalchemy import func
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session as OrmSession
from sqlmodel import Session, SQLModel, create_engine, select

from resembl.core import (
    _yara_string_escape,
    collection_add_snippet,
    collection_create,
    collection_delete,
    db_merge,
    snippet_add,
    snippet_export_yara,
    snippet_name_add,
    snippet_name_remove,
    snippet_prepare,
    snippet_search_by_name,
    snippet_tag_add,
    snippet_tag_remove,
)
from resembl.models import Collection, Snippet, name_normalize
from tests import require_value

#: The composed and decomposed spellings of one filename.  macOS stores
#: the decomposed form, so this pair is the same file as far as a user is
#: concerned and must stay one name in the database.
_NFC_NAME = unicodedata.normalize("NFC", "café.asm")
_NFD_NAME = unicodedata.normalize("NFD", "café.asm")


class BaseDBTest(unittest.TestCase):
    """Base class providing an in-memory database session per test.

    The schema is created once for a module-shared engine; each test
    empties every table (child tables first, by reverse dependency order)
    instead of dropping and recreating it.  Measured: a fresh engine +
    ``create_all`` costs ~3 ms per test versus ~0.5 ms for this cleanup,
    and isolation is unchanged -- every test still starts from empty
    tables (the same pattern as ``tests/test_scaling.py``).

    Thread safety: the shared in-memory engine is safe for concurrent
    ``Session`` use only because SQLite ``:memory:`` with SQLAlchemy's
    default ``QueuePool`` would give each connection its own private
    database -- ``create_engine`` here must therefore keep the default
    pool for the single-connection case the tests run sequentially.
    Do not drive these tests from multiple threads against the shared
    engine without switching to ``StaticPool`` (one shared connection,
    serialized) or a file database: concurrent sessions on the default
    pool race ``DELETE`` cleanup in ``tearDown`` against another test's
    inserts and can observe each other's half-cleaned tables. The
    sequential unittest runner is the intended model; pytest-xdist
    workers are separate processes and do not share ``_engine``.
    """

    # Precompiled DELETE statements (child tables first, by reverse
    # dependency order): tearDown runs per test, and rebuilding a
    # TextClause per table per test was repeat parse work on the
    # suite's hottest path. Table names are fixed by the ORM metadata,
    # never user input, so interpolating them stays sound here.
    _DELETE_REVERSED: ClassVar[list] = [
        sql_text(f"DELETE FROM {table.name}") for table in reversed(SQLModel.metadata.sorted_tables)
    ]

    @classmethod
    def setUpClass(cls) -> None:
        cls._engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(cls._engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._engine.dispose()

    def setUp(self):
        self.engine = self._engine
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        with Session(self.engine) as session:
            for statement in self._DELETE_REVERSED:
                OrmSession.execute(session, statement)
            session.commit()


class TestNameNormalization(BaseDBTest):
    """A name is stored and found in one canonical form."""

    def test_spelling_pair_is_distinct_only_in_normalization_form(self):
        self.assertNotEqual(_NFC_NAME, _NFD_NAME)
        self.assertEqual(name_normalize(_NFC_NAME), name_normalize(_NFD_NAME))

    def test_add_stores_the_composed_spelling(self):
        snippet = require_value(snippet_add(self.session, _NFD_NAME, "MOV EAX, 1"))
        self.assertEqual(snippet.name_list, [_NFC_NAME])

    def test_add_twice_under_both_spellings_yields_one_alias(self):
        """The same file reached from macOS and from Linux is one alias."""
        first = require_value(snippet_add(self.session, _NFD_NAME, "MOV EAX, 1"))
        second = require_value(snippet_add(self.session, _NFC_NAME, "MOV EAX, 1"))
        self.assertEqual(first.checksum, second.checksum)
        self.assertEqual(second.name_list, [_NFC_NAME])

    def test_import_prepares_the_same_name_as_add(self):
        """The bulk-import worker must not disagree with `resembl add`."""
        prepared = snippet_prepare(_NFD_NAME, "MOV EAX, 1")
        assert prepared is not None
        self.assertEqual(prepared[1], _NFC_NAME)

    def test_get_by_name_finds_a_non_ascii_name(self):
        """`json.dumps` escapes the column, so the probe must escape too."""
        snippet = require_value(snippet_add(self.session, "résumé", "MOV EAX, 1"))
        found = Snippet.get_by_name(self.session, "résumé")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.checksum, snippet.checksum)

    def test_get_by_name_finds_a_name_stored_before_normalization(self):
        """A row written in the other canonical form still resolves."""
        snippet = require_value(snippet_add(self.session, "unused", "MOV EAX, 1"))
        snippet.names = json.dumps([_NFD_NAME])
        self.session.add(snippet)
        self.session.commit()
        found = Snippet.get_by_name(self.session, _NFC_NAME)
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.checksum, snippet.checksum)

    def test_get_by_name_still_handles_quotes_and_backslashes(self):
        """The escaping the probe does must not break these two."""
        tricky = 'we"ird\\name'
        added = require_value(snippet_add(self.session, tricky, "MOV EAX, 1"))
        found = Snippet.get_by_name(self.session, tricky)
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.checksum, added.checksum)

    def test_get_by_name_letter_wildcards_are_not_wildcards(self):
        """A name containing ``%``/``_`` matches itself, not everything."""
        snippet_add(self.session, "a_b", "MOV EAX, 1")
        self.assertIsNotNone(Snippet.get_by_name(self.session, "a_b"))
        self.assertIsNone(Snippet.get_by_name(self.session, "aXb"))

    def test_get_by_name_normalizes_the_query_once(self):
        """ASCII hits are checked against one composed query.

        The LIKE probe can admit many rows.  Composing those ASCII aliases
        again would repeat NFC on text that is already NFC.
        """
        for i in range(5):
            decoy = snippet_add(self.session, f"decoy_{i}", f"NOP\n; decoy {i}\nRET")
            # The stored JSON contains the quoted query as a substring, so
            # the LIKE probe returns the row, and the decoded name does not
            # equal the query, so verification rejects it.
            assert decoy is not None
            decoy.names = json.dumps(['x"mov_label'])
            self.session.add(decoy)
        real = require_value(snippet_add(self.session, "mov_label", "MOV EAX, 1\nRET"))
        self.session.commit()

        calls: list[str] = []

        def counting(value: str) -> str:
            calls.append(value)
            return name_normalize(value)

        with patch("resembl.models.name_normalize", side_effect=counting):
            found = Snippet.get_by_name(self.session, "mov_label")

        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.checksum, real.checksum)
        self.assertEqual(calls, ["mov_label"])

    def test_search_normalizes_the_query_once(self):
        """ASCII hits are checked against one composed pattern.

        The LIKE probe can return every alias that contains the pattern.
        Composing those ASCII aliases again would repeat NFC on text that
        is already NFC.
        """
        for i in range(12):
            snippet_add(self.session, f"mov_{i}", f"MOV EAX, {i}\nRET")
        self.session.commit()

        calls: list[str] = []

        def counting(value: str) -> str:
            calls.append(value)
            return name_normalize(value)

        with patch("resembl.core.name_normalize", side_effect=counting):
            found = snippet_search_by_name(self.session, "mov", limit=50)

        self.assertEqual(
            sorted(name for row in found for name in row.name_list),
            sorted(f"mov_{i}" for i in range(12)),
        )
        self.assertEqual(calls, ["mov"])

    def test_name_add_normalizes_the_query_once(self):
        """ASCII aliases are checked against one composed query.

        Adding a name walks every alias already on the snippet.  Composing
        those ASCII aliases again would repeat NFC on text that is already
        NFC.
        """
        snippet = snippet_add(self.session, "mov_label", "MOV EAX, 1\nRET")
        for i in range(5):
            snippet_name_add(self.session, require_value(snippet).checksum, f"alias_{i}")
        self.session.commit()

        calls: list[str] = []

        def counting(value: str) -> str:
            calls.append(value)
            return name_normalize(value)

        with patch("resembl.core.name_normalize", side_effect=counting):
            updated = snippet_name_add(self.session, require_value(snippet).checksum, "fresh_alias")

        assert updated is not None
        self.assertIn("fresh_alias", updated.name_list)
        self.assertEqual(calls, ["fresh_alias"])

    def test_name_add_is_idempotent_across_normalization_forms(self):
        snippet = require_value(snippet_add(self.session, _NFC_NAME, "MOV EAX, 1"))
        same = snippet_name_add(self.session, snippet.checksum, _NFD_NAME)
        assert same is not None
        self.assertEqual(same.name_list, [_NFC_NAME])

    def test_name_remove_accepts_either_spelling(self):
        snippet = require_value(snippet_add(self.session, "unused", "MOV EAX, 1"))
        snippet_name_add(self.session, snippet.checksum, _NFD_NAME)
        removed = snippet_name_remove(self.session, snippet.checksum, _NFC_NAME)
        assert removed is not None
        self.assertNotIn(_NFC_NAME, [name_normalize(n) for n in removed.name_list])

    def test_collection_description_is_stored_nfc(self):
        """A decomposed description must not persist as decomposed text."""
        col = collection_create(self.session, "desc-test", _NFD_NAME)
        self.assertEqual(col.description, _NFC_NAME)

    def test_collection_is_one_row_per_name(self):
        collection_create(self.session, _NFD_NAME)
        collection_create(self.session, _NFC_NAME)
        # COUNT(*) in the database instead of fetching every Collection
        # row into Python just to take its length.
        self.assertEqual(self.session.exec(select(func.count()).select_from(Collection)).one(), 1)

    def test_collection_lookup_and_delete_accept_either_spelling(self):
        snippet = require_value(snippet_add(self.session, "unused", "MOV EAX, 1"))
        collection_create(self.session, _NFC_NAME)
        added = collection_add_snippet(self.session, _NFD_NAME, snippet.checksum)
        assert added is not None
        self.assertEqual(added.collection, _NFC_NAME)
        self.assertTrue(collection_delete(self.session, _NFD_NAME))

    def test_padded_and_unicode_space_spellings_are_one_name(self):
        snippet = require_value(snippet_add(self.session, " café ", "MOV EAX, 1"))
        self.assertEqual(snippet.name_list, ["café"])
        self.assertIsNotNone(Snippet.get_by_name(self.session, " café "))
        self.assertIsNotNone(Snippet.get_by_name(self.session, "\u00a0café\u00a0"))
        self.assertEqual(
            [s.name_list for s in snippet_search_by_name(self.session, " café ")],
            [["café"]],
        )
        collection_create(self.session, "foo")
        self.assertTrue(collection_delete(self.session, " foo "))

    def test_bom_before_whitespace_does_not_leave_a_leading_space(self):
        """A BOM followed by padding is not part of the name.

        ``name_normalize`` strips surrounding whitespace and a leading BOM;
        a name spelled with the BOM first must still normalize to the bare
        name, not to a name with a leading space that no stripped lookup
        can reach.
        """
        self.assertEqual(name_normalize("\ufeff café"), "café")
        self.assertEqual(name_normalize("\ufeff  café  "), "café")
        self.assertEqual(name_normalize(" \ufeff café "), "café")
        snippet = require_value(snippet_add(self.session, "\ufeff café", "MOV EAX, 1"))
        self.assertEqual(snippet.name_list, ["café"])

    def test_merge_does_not_duplicate_a_decomposed_name(self):
        """Merging a macOS-written database creates no second alias."""
        snippet = require_value(snippet_add(self.session, "unused", "MOV EAX, 1"))
        snippet_name_add(self.session, snippet.checksum, _NFC_NAME)

        with tempfile.TemporaryDirectory() as tmpdir:
            source_path = os.path.join(tmpdir, "source.db")
            source_engine = create_engine(f"sqlite:///{source_path}")
            SQLModel.metadata.create_all(source_engine)
            with Session(source_engine) as source_session:
                source_snippet = Snippet(
                    checksum=require_value(snippet).checksum,
                    names=json.dumps([_NFD_NAME]),
                    code="MOV EAX, 1",
                    minhash=require_value(snippet).minhash,
                )
                source_session.add(source_snippet)
                source_session.commit()
            source_engine.dispose()

            result = db_merge(self.session, source_path)

        self.assertEqual(result["skipped"], 1)
        stored = self.session.exec(select(Snippet.names)).one()
        self.assertEqual(json.loads(stored), ["unused", _NFC_NAME])

    def test_merged_new_snippet_names_are_found_by_lookup(self):
        """A source row's names are written as resembl writes them, not copied verbatim.

        ``get_by_name`` probes the stored JSON spelling, so a name stored as raw
        UTF-8, padded, or with a needless escape was found by search only.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            source_path = os.path.join(tmpdir, "source.db")
            source_engine = create_engine(f"sqlite:///{source_path}")
            SQLModel.metadata.create_all(source_engine)
            with Session(source_engine) as source_session:
                source_snippet = snippet_add(source_session, "seed", "MOV EBX, 2")
                assert source_snippet is not None
                source_snippet.names = '["café", "  pad", "\\u0041bc", "café"]'
                source_session.add(source_snippet)
                source_session.commit()
            source_engine.dispose()

            result = db_merge(self.session, source_path)

        self.assertEqual(result["added"], 1)
        for name in ("café", "pad", "Abc"):
            self.assertIsNotNone(Snippet.get_by_name(self.session, name), name)
        stored = self.session.exec(select(Snippet.names)).one()
        self.assertEqual(stored, json.dumps(["café", "pad", "Abc"]))


class TestYaraStringEscape(unittest.TestCase):
    """A control character must not shorten the pattern it sits in.

    YARA reads a string literal as a C string: a raw NUL truncates.
    C1 controls (U+0080-U+009F) escape as their two UTF-8 bytes, so the
    pattern still matches the stored text. A surrogate must not render
    as a four-digit hex escape, which parses as a two-digit escape plus
    two literal characters.
    """

    def test_control_characters_are_escaped(self):
        cases = (
            ('a"b\\c\nd\re', 'a\\"b\\\\c\\nd\\re'),  # backslash, quote, newlines
            ("a\x00b", "a\\x00b"),  # NUL
            ("a\x1b[31m\x07b", "a\\x1b[31m\\x07b"),  # other controls
            ("a\x85b\x9fc", "a\\xc2\\x85b\\xc2\\x9fc"),  # C1 controls
            ("a\tb", "a\\tb"),  # tab
            ("bad\udcff", "bad?"),  # lone surrogate
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(_yara_string_escape(text), expected)

    def test_printable_text_passes_through_unchanged(self):
        for text in ("mov eax, 1", "café", "日本語", "\U0001f600", ""):
            self.assertEqual(_yara_string_escape(text), text)

    def test_exported_rule_file_carries_no_raw_control_bytes(self):
        """End to end: a snippet with control bytes still exports cleanly."""
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            snippet_add(session, "weird", "MOV EAX, 0\x00\x1b[31m\x07")
            with tempfile.TemporaryDirectory() as tmpdir:
                out_file = os.path.join(tmpdir, "rules.yara")
                result = snippet_export_yara(session, out_file)
                self.assertEqual(result["num_exported"], 1)
                with open(out_file, "rb") as handle:
                    raw = handle.read()
        engine.dispose()
        self.assertNotIn(b"\x00", raw)
        self.assertNotIn(b"\x1b", raw)
        self.assertIn(b"\\x00", raw)


class TestNameSearchCaseInsensitivity(BaseDBTest):
    """snippet_search_by_name is documented case-insensitive; the check must be."""

    def test_upper_ascii_pattern_finds_lower_name(self):
        snippet_add(self.session, "mov_label", "MOV EAX, 1")
        found = snippet_search_by_name(self.session, "MOV")
        self.assertEqual([s.name_list for s in found], [["mov_label"]])

    def test_upper_accented_pattern_finds_lower_name(self):
        snippet_add(self.session, "café", "MOV EAX, 1")
        found = snippet_search_by_name(self.session, "CAFÉ")
        self.assertEqual([s.name_list for s in found], [["café"]])

    def test_casefold_pattern_finds_sharp_s_name(self):
        """casefold (not lower) maps ß to ss, so both ASCII spellings find it."""
        snippet_add(self.session, "straße", "MOV EAX, 1")
        for pattern in ("strasse", "STRASSE", "straße"):
            found = snippet_search_by_name(self.session, pattern)
            self.assertEqual([s.name_list for s in found], [["straße"]], pattern)

    def test_like_metacharacters_in_pattern_are_literal(self):
        snippet_add(self.session, "a_b", "MOV EAX, 1")
        found = snippet_search_by_name(self.session, "a_b")
        self.assertEqual([s.name_list for s in found], [["a_b"]])

    def test_limit_bounds_verified_results(self):
        for i in range(5):
            snippet_add(self.session, f"mov_{i}", f"MOV EAX, {i}\nRET")
        found = snippet_search_by_name(self.session, "MOV", limit=2)
        self.assertEqual(len(found), 2)


class TestTagNormalizationForms(BaseDBTest):
    """Tags are identity like names: one NFC form, whichever spelling arrives."""

    def test_add_is_idempotent_across_normalization_forms(self):
        snippet = require_value(snippet_add(self.session, "s", "MOV EAX, 1"))
        snippet.tags = json.dumps([_NFD_NAME])
        self.session.add(snippet)
        self.session.commit()
        snippet_tag_add(self.session, snippet.checksum, _NFC_NAME)
        self.assertEqual(snippet.tag_list, [_NFD_NAME])

    def test_remove_accepts_either_spelling(self):
        snippet = require_value(snippet_add(self.session, "s", "MOV EAX, 1"))
        snippet.tags = json.dumps([_NFD_NAME])
        self.session.add(snippet)
        self.session.commit()
        removed = snippet_tag_remove(self.session, snippet.checksum, _NFC_NAME)
        assert removed is not None
        self.assertEqual(removed.tag_list, [])

    def test_bom_before_padding_is_not_part_of_the_tag(self):
        """A BOM followed by padding stored as a leading space before.

        ``normalize_unicode(tag.strip())`` left the space behind a BOM
        (``"\ufeff mytag"`` -> ``" mytag"``), a spelling no stripped
        lookup could reach.  Tags share the name normalization, which
        loops over BOM and whitespace together.
        """
        snippet = require_value(snippet_add(self.session, "s", "MOV EAX, 1"))
        added = snippet_tag_add(self.session, snippet.checksum, "\ufeff mytag")
        assert added is not None
        self.assertEqual(added.tag_list, ["mytag"])
        same = snippet_tag_add(self.session, snippet.checksum, "mytag")
        assert same is not None
        self.assertEqual(same.tag_list, ["mytag"])
        removed = snippet_tag_remove(self.session, snippet.checksum, "\ufeff mytag")
        assert removed is not None
        self.assertEqual(removed.tag_list, [])

    def test_remove_finds_a_tag_stored_with_leading_space(self):
        """A row written by the old BOM bug still resolves."""
        snippet = require_value(snippet_add(self.session, "s", "MOV EAX, 1"))
        snippet.tags = json.dumps([" mytag"])
        self.session.add(snippet)
        self.session.commit()
        removed = snippet_tag_remove(self.session, snippet.checksum, "mytag")
        assert removed is not None
        self.assertEqual(removed.tag_list, [])


class TestSurrogateAndLengthUnits(unittest.TestCase):
    """Lone surrogates and byte-vs-code-point limits share one rule everywhere."""

    def test_server_rejects_a_json_escaped_lone_surrogate_query(self):
        """``json.loads`` makes ``\\udcff`` a lone surrogate; the CLI refuses it."""
        from resembl.server import _query_field_error

        self.assertEqual(
            _query_field_error("bad\udcff mov eax, 1"), "query input is not valid UTF-8"
        )
        self.assertIsNone(_query_field_error("mov eax, 1"))

    def test_server_rejects_surrogates_in_score_candidates(self):
        from resembl.config import ResemblConfig
        from resembl.server import _score_payload

        with self.assertRaises(Exception) as cm:
            _score_payload({"source": "ret", "candidates": ["bad\udcff"]}, ResemblConfig())
        self.assertIn("not valid UTF-8", str(cm.exception))

    def test_server_rejects_surrogates_in_score_source(self):
        from resembl.config import ResemblConfig
        from resembl.server import _score_payload

        with self.assertRaises(Exception) as cm:
            _score_payload({"source": "bad\udcff", "candidates": []}, ResemblConfig())
        self.assertIn("not valid UTF-8", str(cm.exception))

    def test_request_id_cap_counts_bytes_not_code_points(self):
        """64 ``é`` chars are 128 bytes; the Go service refuses that id, so must the Python one."""
        from resembl.server import _FindHandler

        handler = object.__new__(_FindHandler)
        handler.request_id = "minted"
        handler.headers = Message()
        handler.headers["X-Request-Id"] = "é" * 64
        self.assertEqual(handler._correlation_id(), "minted")
        handler.headers.replace_header("X-Request-Id", "é" * 32)
        self.assertEqual(handler._correlation_id(), "é" * 32)

    def test_csv_safe_sees_other_invisible_prefixes(self):
        """Every invisible the production strip set names is stripped.

        The production set in ``resembl.cli._csv_safe`` is an explicit
        list; dropping one code point from it (e.g. U+202E RIGHT-TO-LEFT
        OVERRIDE, U+2060 WORD JOINER, U+180E) left that character as a
        live formula-prefix evasion while this test — which named only
        four of them — still passed. Pin the whole set, not a sample:
        each entry must neutralize ``<ch>=1+1``.
        """
        from resembl.cli import _csv_safe

        invisible = (
            "\ufeff",  # BOM / ZERO WIDTH NO-BREAK SPACE
            "\u200b",  # ZERO WIDTH SPACE
            "\u200c",  # ZERO WIDTH NON-JOINER
            "\u200d",  # ZERO WIDTH JOINER
            "\u2060",  # WORD JOINER
            "\u00ad",  # SOFT HYPHEN
            "\u180e",  # MONGOLIAN VOWEL SEPARATOR
            "\u061c",  # ARABIC LETTER MARK
            "\u202a",  # LEFT-TO-RIGHT EMBEDDING
            "\u202b",  # RIGHT-TO-LEFT EMBEDDING
            "\u202c",  # POP DIRECTIONAL FORMATTING
            "\u202d",  # LEFT-TO-RIGHT OVERRIDE
            "\u202e",  # RIGHT-TO-LEFT OVERRIDE
            "\u2066",  # LEFT-TO-RIGHT ISOLATE
            "\u2067",  # RIGHT-TO-LEFT ISOLATE
            "\u2068",  # FIRST STRONG ISOLATE
            "\u2069",  # POP DIRECTIONAL ISOLATE
            "\u2028",  # LINE SEPARATOR (whitespace-stripped, not in lstrip set)
        )
        for ch in invisible:
            self.assertEqual(_csv_safe(ch + "=1+1"), "'" + ch + "=1+1", repr(ch))
        # Interleaved with whitespace/BOM, as in production's loop: a
        # single-pass strip would miss "^<invisible> =1+1" orderings.
        for payload in ("\u2060 =1+1", "\ufeff\u202e=1+1", " \u180e =1+1"):
            self.assertEqual(_csv_safe(payload), "'" + payload, repr(payload))


if __name__ == "__main__":
    unittest.main()
