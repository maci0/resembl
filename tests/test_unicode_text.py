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
from typing import Any, ClassVar, cast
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

        The full scan verifies every alias.  Composing those ASCII
        aliases again would repeat NFC on text that is already NFC, so
        this verdict needs decoy rows verification must reject: without
        one, ``calls == ["mov"]`` passes even on code that normalizes
        every candidate, because matching ASCII rows never reach the
        compose (``stored.isascii()`` short-circuits it).
        """
        for i in range(12):
            snippet_add(self.session, f"mov_{i}", f"MOV EAX, {i}\nRET")
        # Rejected decoys: ``mo"v`` does not contain ``mov``, so the scan
        # exercises its reject path on ASCII aliases.  A decoy that
        # matched would be returned and the sorted-assert below fail.
        for i in range(3):
            decoy = snippet_add(self.session, f"decoy_{i}", f"NOP\n; decoy {i}\nRET")
            assert decoy is not None
            decoy.names = json.dumps(['mo"v'])
            self.session.add(decoy)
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


class TestSimilarityEstimateVectorLanes(unittest.TestCase):
    """Similarity-estimate lanes equal the exact rational mean, bit for bit.

    ``_similarity_estimate`` counts equal lanes vectorized
    (``frombuffer(...).reshape(n, num_perm)``) and must return the
    exact rational mean as one correctly rounded float64 division
    over integer counts -- the shipped stats output is exact, and a
    float-summing or transposing lane read reassociates/drifts off
    that mean on non-dyadic ``num_perm``.  The oracle below is an
    independent interpreted-lane ``Fraction`` count (never the
    production reshape), over asymmetric lanes whose equal counts
    tie at ``num_perm - 1`` so a per-pair float sum and the exact
    mean disagree in bits.  Fewer usable rows than the sample cap
    exercises the whole-corpus path; the verdict wrapper's
    ``1.0-for-no-pairs`` guard is checked against the same oracle's
    ``None`` on a single-row corpus, not taken as self-evident.
    """

    def test_estimate_matches_exact_rational_on_tied_lanes(self):
        """Vectorized equal-lane counts equal the Fraction oracle in bits."""
        import struct
        from fractions import Fraction

        from sqlmodel import Session, SQLModel, create_engine, select

        from resembl.core import snippet_add_batch, snippet_prepare
        from resembl.diagnostics import _similarity_estimate, db_calculate_average_similarity
        from resembl.models import Snippet

        def packed(num_perm, first, rest):
            header = b"RMLH" + struct.pack(">I", num_perm)
            lanes = [first] + [rest] * (num_perm - 1)
            return header + b"".join(struct.pack(">I", lane) for lane in lanes)

        # perm 97 (non-dyadic): every pair ties on the 96 shared lanes.
        num_perm = 97
        blobs = [packed(num_perm, lane, 7) for lane in (11, 22, 33, 44, 55)]
        # Asymmetric tail: one pair differs on many lanes, none on ties.
        tail_a = packed(num_perm, 1, 8)
        tail_b = (
            b"RMLH"
            + struct.pack(">I", num_perm)
            + b"".join(struct.pack(">I", 9 if i < 40 else 8) for i in range(num_perm))
        )
        blobs += [tail_a, tail_b]
        num_blobs = len(blobs)
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        try:
            prepared = [
                require_value(snippet_prepare(f"sim_{i}", f"MOV EAX, {i}\nRET", 3, num_perm))
                for i in range(num_blobs)
            ]
            snippet_add_batch(session, prepared)
            session.commit()
            rows = list(session.exec(select(Snippet)).all())
            self.assertEqual(len(rows), num_blobs)
            for row, blob in zip(rows, blobs, strict=True):
                row.minhash = blob
            session.commit()
            # Independent oracle: interpreted lanes, exact rationals.
            payloads = []
            fmt = f">{num_perm}I"
            for row in rows:
                values = struct.unpack(fmt, row.minhash[8:])
                payloads.append(values)
            # One length for the pair oracle: fixed once payloads are
            # built, it replaces len() in both loop bounds and the
            # pair count.  Same pairs, same order, same total.
            num_payloads = len(payloads)
            total = 0
            tied = False
            for left in range(num_payloads):
                for right in range(left + 1, num_payloads):
                    pair_equal = sum(
                        1 for a, b in zip(payloads[left], payloads[right], strict=True) if a == b
                    )
                    total += pair_equal
                    tied = tied or pair_equal == num_perm - 1
            pairs = num_payloads * (num_payloads - 1) // 2
            expected = float(Fraction(total, num_perm * pairs))
            # Non-vacuity: tied lanes really occur and the mean is
            # interior on the non-dyadic perm, so a float lane sum
            # would move bits rather than merely round at tidy values.
            self.assertGreater(total, num_perm * pairs // 4)
            self.assertLess(total, num_perm * pairs)
            self.assertTrue(0.0 < expected < 1.0)
            self.assertTrue(tied)
            got, compared = _similarity_estimate(session, 100)
            self.assertEqual(compared, num_payloads)
            self.assertIsNotNone(got)
            self.assertEqual(struct.pack(">d", require_value(got)), struct.pack(">d", expected))
            self.assertEqual(
                struct.pack(">d", db_calculate_average_similarity(session, 100)),
                struct.pack(">d", expected),
            )
            # No-pairs guard: one row -> None from both the estimate
            # and the wrapper (never the historical 1.0, which read as
            # measured perfect similarity over zero pairs).
            # Second return is the usable snippet count (0 pairs).
            session.delete(rows[1])
            session.delete(rows[2])
            session.delete(rows[3])
            session.delete(rows[4])
            session.delete(rows[5])
            session.delete(rows[6])
            session.commit()
            # COUNT(*) in the database instead of fetching every
            # remaining Snippet row (code + minhash columns included)
            # into Python just to take its length -- the same pattern
            # ``test_collection_is_one_row_per_name`` uses above.
            self.assertEqual(session.exec(select(func.count()).select_from(Snippet)).one(), 1)
            none_got, none_compared = _similarity_estimate(session, 100)
            self.assertIsNone(none_got)
            self.assertEqual(none_compared, 1)
            self.assertIsNone(db_calculate_average_similarity(session, 100))
            # Out-of-domain sample sizes raise ValueError, never a
            # silently wrong mean: 0/-1 would divide by the pair count
            # of an empty sample, bool is an int subclass (True == 1),
            # and NaN/inf would reach the LIMIT/comparison as float.
            for bad_size in (0, -1, True, 1.5, float("nan"), float("inf")):
                with self.assertRaises(ValueError):
                    cast("Any", db_calculate_average_similarity)(session, bad_size)
        finally:
            session.close()
            engine.dispose()

    def test_estimate_bits_survive_mixed_perm_and_corrupt_rows(self):
        """Skipped lanes never shift survivors; mean stays exact in bits.

        ``_similarity_estimate`` drops rows whose blob is corrupt, at a
        stale permutation count, or trailing bytes past the first row's
        count, *before* the NumPy lanes are reshaped (``diagnostics``
        docstring: a mixed-perm database must not crash ``stats``).
        The all-well-formed test above cannot see a drop that keeps
        going but misaligns the survivors: admitting a trailing row
        would reshape across a row boundary, and admitting a stale row
        would move the mean's denominator.  Oracle is an independent
        interpreted-lane ``Fraction`` mean over exactly the survivors
        at a non-dyadic perm (97); bad rows sit between survivors in
        checksum order so a shift pairs lanes with the wrong row.
        Non-vacuity: survivors include an interior pair and a zero
        pair, the mean is interior, and admitting any bad row (or the
        trailing row's extra lanes) moves the bits.
        """
        import struct
        from fractions import Fraction

        from sqlmodel import Session, SQLModel, create_engine

        from resembl.diagnostics import _similarity_estimate
        from resembl.models import Snippet

        def packed(num_perm, values):
            return (
                b"RMLH"
                + struct.pack(">I", num_perm)
                + b"".join(struct.pack(">I", lane) for lane in values)
            )

        num_perm = 97
        survivor_rows = [
            [7] * num_perm,
            [7] * 50 + [8] * 47,
            [9] * num_perm,
            [7] + [9] * 96,
        ]
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        try:
            # Checksum order interleaves bad rows with survivors.
            stored = [
                packed(num_perm, survivor_rows[0]),
                packed(4, [7] * 4),  # stale perm: skipped by length cut
                b"garbage-not-packed",  # corrupt: skipped at ensure-packed
                packed(num_perm, survivor_rows[1]),
                packed(num_perm, survivor_rows[2]) + b"XX",  # trailing: skipped
                packed(num_perm, survivor_rows[2]),
                packed(num_perm, survivor_rows[3]),
            ]
            for index, blob in enumerate(stored):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([f"mix_{index}"]),
                        code=f"MOV EAX, {index}\nRET",
                        minhash=blob,
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            # One pair pass feeds both the total and the interior
            # non-vacuity check; a second any() pass recounts every lane.
            total = 0
            interior_pair = False
            for i, left in enumerate(survivor_rows):
                for right in survivor_rows[i + 1 :]:
                    pair_equal = sum(1 for a, b in zip(left, right, strict=True) if a == b)
                    total += pair_equal
                    interior_pair = interior_pair or 0 < pair_equal < num_perm
            pairs = len(survivor_rows) * (len(survivor_rows) - 1) // 2
            expected = float(Fraction(total, num_perm * pairs))
            self.assertTrue(0.0 < expected < 1.0, "mean not interior; bits check vacuous")
            self.assertTrue(
                interior_pair, "no interior survivor pair; skipped-lane shift would hide"
            )
            got, compared = _similarity_estimate(session, 100)
            self.assertEqual(compared, len(survivor_rows))
            self.assertIsNotNone(got)
            self.assertEqual(struct.pack(">d", require_value(got)), struct.pack(">d", expected))
        finally:
            session.close()
            engine.dispose()

    def test_sampled_estimate_bits_match_exact_rational_on_sampled_lanes(self):
        """Sampled-branch lanes equal the exact rational mean over the sample.

        The whole-corpus tests above never take the
        ``count > sample_size`` branch, where ``_random_snippet_rows``
        picks a contiguous checksum run (wrapping past the key-space
        end) and only those rows reach the NumPy lanes.  A fault
        there -- lanes read over the whole corpus, a wrap that drops
        or repeats a row, or the float reassociation the
        integer-count form exists to avoid -- passes every
        whole-corpus check while the shipped ``stats`` figure (which
        samples at 100) drifts.  Oracle: an independent
        interpreted-lane ``Fraction`` mean over exactly the sampled
        rows at a non-dyadic perm (97), compared as float64 bits.
        ``_sample_key`` is pinned so the sample is the known
        contiguous run; the sampler's own seeded replay is covered
        by its own tests.  Non-vacuity: the compared count is the
        sample cap (the sampled branch really ran), an interior
        sampled pair exists, and the sampled mean's bits differ from
        the whole-corpus mean's, so reading every row cannot pass.
        """
        import random
        import struct
        from fractions import Fraction

        from sqlmodel import Session, SQLModel, create_engine

        import resembl.diagnostics as diagnostics
        from resembl.diagnostics import _similarity_estimate
        from resembl.models import Snippet

        def packed(values):
            return (
                b"RMLH"
                + struct.pack(">I", len(values))
                + b"".join(struct.pack(">I", lane) for lane in values)
            )

        def exact_mean(rows_lanes, perm):
            total = 0
            interior = False
            for index, left in enumerate(rows_lanes):
                for right in rows_lanes[index + 1 :]:
                    equal = sum(1 for a, b in zip(left, right, strict=True) if a == b)
                    total += equal
                    interior = interior or 0 < equal < perm
            pairs = len(rows_lanes) * (len(rows_lanes) - 1) // 2
            return float(Fraction(total, perm * pairs)), interior

        num_perm = 97
        sample_size = 7
        total_rows = 14
        rng = random.Random(4242)
        lanes_by_checksum = {
            f"{index:064d}": [rng.randrange(4) for _ in range(num_perm)]
            for index in range(total_rows)
        }
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        try:
            for index, (checksum, values) in enumerate(sorted(lanes_by_checksum.items())):
                session.add(
                    Snippet(
                        checksum=checksum,
                        names=json.dumps([f"samp_{index}"]),
                        code=f"MOV EAX, {index}\nRET",
                        minhash=packed(values),
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            # Pinned key inside the table: the sample is the contiguous
            # run from row 9, wrapping to the first rows to fill the cap.
            start = f"{9:064d}"
            ordered = sorted(lanes_by_checksum)
            sampled_checksums = (ordered[ordered.index(start) :] + ordered)[:sample_size]
            sampled_lanes = [lanes_by_checksum[checksum] for checksum in sampled_checksums]
            self.assertEqual(len(sampled_lanes), sample_size)
            self.assertLess(sample_size, total_rows)
            expected, interior = exact_mean(sampled_lanes, num_perm)
            self.assertTrue(interior, "no interior sampled pair; sampled-lane check vacuous")
            self.assertTrue(0.0 < expected < 1.0, "sampled mean not interior; bits check vacuous")
            whole_mean, _whole_interior = exact_mean(
                [lanes_by_checksum[checksum] for checksum in ordered], num_perm
            )
            self.assertNotEqual(
                struct.pack(">d", whole_mean),
                struct.pack(">d", expected),
                "sampled mean equals whole-corpus mean; reading every row would pass",
            )
            with patch.object(diagnostics, "_sample_key", return_value=start):
                got, compared = _similarity_estimate(session, sample_size)
            self.assertEqual(compared, sample_size)
            self.assertIsNotNone(got)
            self.assertEqual(struct.pack(">d", require_value(got)), struct.pack(">d", expected))
        finally:
            session.close()
            engine.dispose()

    def test_estimate_zero_lane_and_whole_corpus_at_sample_cap(self):
        """Zero-similarity lanes and the count==sample_size boundary stay exact.

        The tied-lane pins above keep every pair interior (>0 and
        <num_perm equal lanes), so a lane form that dropped or
        clamped the 0.0 endpoint (a zero pair read as its neighbours'
        count, or a signed-zero flip) passes them while the shipped
        ``stats`` mean drifts. Here pairs include 0-equal lanes
        (disjoint lane values), a full-equal lane and interior lanes
        at non-dyadic perm 97, compared as float64 bits against an
        independent interpreted-lane Fraction oracle. The corpus
        size equals the sample cap exactly: ``count > sample_size``
        is false at equality, so the whole-corpus branch runs; a
        ``>=`` fault would sample instead and could read a subset.
        The sampled branch is pinned by the sampled test above, so
        this boundary owns the other side of the comparison.
        Non-vacuity: zero pairs exist, the mean is interior (0, 1)
        and its bits differ from both endpoints.
        """
        import struct
        from fractions import Fraction

        from sqlmodel import Session, SQLModel, create_engine

        from resembl.diagnostics import _similarity_estimate
        from resembl.models import Snippet

        def packed(values):
            return (
                b"RMLH"
                + struct.pack(">I", len(values))
                + b"".join(struct.pack(">I", lane) for lane in values)
            )

        num_perm = 97
        # Rows: two identical (full-equal pair), one disjoint from
        # both (zero pairs), one half-shared (interior pairs).
        rows_lanes = [
            [7] * num_perm,
            [7] * num_perm,
            [9] * num_perm,
            [7] * 48 + [9] * 49,
        ]
        total = 0
        zero_pair = False
        full_pair = False
        interior_pair = False
        for i, left in enumerate(rows_lanes):
            for right in rows_lanes[i + 1 :]:
                equal = sum(1 for a, b in zip(left, right, strict=True) if a == b)
                total += equal
                zero_pair = zero_pair or equal == 0
                full_pair = full_pair or equal == num_perm
                interior_pair = interior_pair or 0 < equal < num_perm
        pairs = len(rows_lanes) * (len(rows_lanes) - 1) // 2
        expected = float(Fraction(total, num_perm * pairs))
        self.assertTrue(zero_pair, "no zero pair; 0.0 lane untested")
        self.assertTrue(full_pair, "no full pair; identical lane untested")
        self.assertTrue(interior_pair, "no interior pair; mean bits check vacuous")
        self.assertTrue(0.0 < expected < 1.0, "mean not interior; bits check vacuous")
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        try:
            for index, values in enumerate(rows_lanes):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([f"zero_{index}"]),
                        code=f"MOV EAX, {index}\nRET",
                        minhash=packed(values),
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            # count (4) == sample_size (4): whole-corpus branch.
            got, compared = _similarity_estimate(session, len(rows_lanes))
            self.assertEqual(compared, len(rows_lanes))
            self.assertIsNotNone(got)
            self.assertEqual(struct.pack(">d", require_value(got)), struct.pack(">d", expected))
            # Signed-zero lane: a disjoint two-row corpus means
            # exactly +0.0 bits, never -0.0.
            session.delete(session.get(Snippet, f"{1:064d}"))
            session.delete(session.get(Snippet, f"{3:064d}"))
            session.commit()
            zero_got, zero_compared = _similarity_estimate(session, 100)
            self.assertEqual(zero_compared, 2)
            self.assertIsNotNone(zero_got)
            self.assertEqual(
                struct.pack(">d", require_value(zero_got)),
                struct.pack(">d", 0.0),
            )
        finally:
            session.close()
            engine.dispose()

    def test_sampled_branch_skips_corrupt_and_stale_rows_inside_sample(self):
        """Sampled-branch lanes skip corrupt/stale rows inside the sample.

        The sampled pin above stores only genuine rows, and the
        mixed-sample pins drive the whole-corpus branch
        (``sample_size=1000``), so no pin puts a corrupt or
        stale-width row *inside* the sampled run: a fault in the
        sampled path that scored a corrupt blob's bytes, kept a
        stale-width row as a spare lane, or backfilled past the
        sample cap passes both while the shipped ``stats`` figure
        (``count > sample_size``) drifts.  Here the sample is the
        contiguous run starting at a corrupt row (wrapping), a
        stale row sits inside it, and the oracle is the exact
        rational mean over the surviving sampled rows only, at
        non-dyadic perm 97, compared as float64 bits.
        """
        import struct
        from fractions import Fraction

        from sqlmodel import Session, SQLModel, create_engine

        import resembl.diagnostics as diagnostics
        from resembl.diagnostics import _similarity_estimate
        from resembl.models import Snippet

        def packed(values):
            return (
                b"RMLH"
                + struct.pack(">I", len(values))
                + b"".join(struct.pack(">I", lane) for lane in values)
            )

        num_perm = 97
        sample_size = 5
        survivors = [
            [7] * num_perm,
            [7] * 50 + [8] * 47,
            [9] * num_perm,
        ]
        total = 0
        interior_pair = False
        for i, left in enumerate(survivors):
            for right in survivors[i + 1 :]:
                equal = sum(1 for a, b in zip(left, right, strict=True) if a == b)
                total += equal
                interior_pair = interior_pair or 0 < equal < num_perm
        pairs = len(survivors) * (len(survivors) - 1) // 2
        expected = float(Fraction(total, num_perm * pairs))
        self.assertTrue(interior_pair, "no interior pair; sampled drop check would be vacuous")
        self.assertTrue(0.0 < expected < 1.0, "mean not interior; bits check vacuous")
        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        session = Session(engine)
        try:
            # Eight rows, so count (8) > sample_size (5) takes the
            # sampled branch.  The pinned sample starts at row 2
            # (corrupt) and wraps: rows 2,3,4,5,6 -- corrupt, stale,
            # then the three survivors.  Rows 0,1,7 are genuine but
            # outside the sample and must not be read.
            stored = [
                packed([3] * num_perm),
                packed([4] * num_perm),
                b"garbage-not-packed",
                packed([7] * 4),
                packed(survivors[0]),
                packed(survivors[1]),
                packed(survivors[2]),
                packed([5] * num_perm),
            ]
            for index, blob in enumerate(stored):
                session.add(
                    Snippet(
                        checksum=f"{index:064d}",
                        names=json.dumps([f"sampbad_{index}"]),
                        code=f"MOV EAX, {index}\nRET",
                        minhash=blob,
                        tags="[]",
                        collection=None,
                    )
                )
            session.commit()
            with patch.object(diagnostics, "_sample_key", return_value=f"{2:064d}"):
                got, compared = _similarity_estimate(session, sample_size)
            self.assertEqual(compared, len(survivors))
            self.assertIsNotNone(got)
            self.assertEqual(struct.pack(">d", require_value(got)), struct.pack(">d", expected))
        finally:
            session.close()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
