"""Tests for resembl's text-encoding and Unicode contract.

Covers:
- NFC is the one form snippets are stored, hashed and compared in, so the
  NFD and NFC spellings of the same text are one snippet and one alias.
- Filenames that carry a byte no encoding can decode (a lone surrogate, as
  POSIX permits and ``os.fsdecode`` produces) export instead of crashing.
- Astral-plane and combining characters survive a full store/find round-trip.
- Every text boundary names its encoding, and output is UTF-8 whatever the
  host's locale is.
"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from unittest.mock import patch

import typer.main
from sqlalchemy import func
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select
from typer.core import TyperGroup, TyperOption

from resembl import cli
from resembl.core import (
    _EXPORT_STEM_MAX_BYTES,
    _export_safe_filename,
    collection_create,
    snippet_add,
    snippet_get,
    snippet_name_add,
    snippet_name_remove,
    snippet_prepare,
    snippet_search_by_name,
    snippet_tag_add,
    snippet_tag_remove,
    string_checksum,
)
from resembl.models import Collection, Snippet
from resembl.paths import console_utf8_reconfigure
from resembl.scoring import code_tokenize, normalize_unicode
from tests import require_value

#: The same assembly snippet written two ways: ``café`` precomposed (NFC)
#: and ``cafe`` + U+0301 combining acute (NFD).  macOS produces the second
#: spelling for any filename containing an accented character.
_NFC_CODE = 'mov rax, 0\ndb "café", 0'
_NFD_CODE = unicodedata.normalize("NFD", _NFC_CODE)


def _cli_run(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """Run ``python -m resembl.cli <args>`` in a child process, as a user would.

    Each child gets its own config/cache scratch (``mkdtemp``, removed on
    exit): a fixed shared ``/tmp/resembl-no-*`` path races when children run
    concurrently (``import`` + ``find`` pairs, or xdist workers) -- both
    ``makedirs`` the directory and write/remove config and cache files in it,
    so one child's cleanup or write can tear another's. A per-call directory
    keeps the "no real config/cache" isolation without the shared mutable
    state; ``env`` may still override either variable explicitly.
    """
    scratch = tempfile.mkdtemp(prefix="resembl-cli-")
    try:
        return subprocess.run(
            [sys.executable, "-m", "resembl.cli", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            env={
                **os.environ,
                "PYTHONPATH": os.path.join(os.getcwd(), "."),
                "RESEMBL_CONFIG_DIR": os.path.join(scratch, "config"),
                "RESEMBL_CACHE_DIR": os.path.join(scratch, "cache"),
                **(env or {}),
            },
            timeout=60,
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


class TestNormalizeUnicode(unittest.TestCase):
    """The ingestion-time normalization helper itself."""

    def test_nfd_and_nfc_spellings_collapse(self):
        self.assertEqual(normalize_unicode(_NFC_CODE), normalize_unicode(_NFD_CODE))

    def test_nfc_is_the_idempotent_fixed_point(self):
        once = normalize_unicode(_NFD_CODE)
        self.assertEqual(once, unicodedata.normalize("NFC", once))

    def test_ascii_is_unchanged(self):
        self.assertEqual(normalize_unicode("MOV EAX, 1"), "MOV EAX, 1")

    def test_a_leading_bom_is_not_part_of_the_text(self):
        """A UTF-8 file read as utf-8 carries its BOM as U+FEFF.

        It survives NFC, so code stored from such a file started with a
        character a query without one did not, for one checksum.
        """
        self.assertEqual(normalize_unicode("\ufeffmov eax, 1"), "mov eax, 1")
        self.assertEqual(normalize_unicode("a\ufeffb"), "a\ufeffb")

    def test_compatibility_characters_are_not_folded(self):
        """NFKC would rewrite these; NFC must leave them alone.

        Folding a fullwidth or superscript digit changes the text the user
        wrote rather than its spelling, so a snippet containing one must not
        silently become its ASCII equivalent.  Spelled as escapes so the
        intent survives an editor that normalizes the literals.
        """
        judged = 0
        for text in ("\uff12", "\u00b9\u00b2", "\u216b"):
            judged += 1
            self.assertEqual(normalize_unicode(text), text)
            self.assertNotEqual(unicodedata.normalize("NFKC", text), text)
        self.assertEqual(judged, 3, f"judged {judged} texts, want 3 (table truncated?)")


class TestChecksumIdentity(unittest.TestCase):
    """The checksum is the snippet's primary key, so its input must be canonical."""

    def test_nfd_and_nfc_code_hash_the_same(self):
        self.assertEqual(string_checksum(_NFC_CODE), string_checksum(_NFD_CODE))

    def test_nfd_and_nfc_code_tokenize_the_same(self):
        tokens = code_tokenize(_NFC_CODE)
        # A tokenize returning [] for both spellings would pass the
        # equality having judged no token: pin the non-empty stream.
        self.assertTrue(tokens, "NFC code tokenized to nothing; equality would be vacuous")
        self.assertEqual(tokens, code_tokenize(_NFD_CODE))

    def test_different_code_still_hashes_differently(self):
        """The normalization must not collapse genuinely different snippets."""
        self.assertNotEqual(string_checksum(_NFC_CODE), string_checksum("mov rax, 1"))


_SHARED_ENGINE = None


def _shared_engine():
    """Return one process-wide in-memory engine, schema created once.

    A fresh engine plus ``create_all`` per test paid ~3 ms of DDL and
    pool setup in every ``setUp`` (measured: engine+create_all+dispose
    averaged 3.26 ms over 20 builds, bare ``create_engine`` 0.11 ms).
    One ``StaticPool`` engine serves every subclass below; per-test
    isolation comes from clearing every table in ``setUp``, not from
    engine identity -- the same sharing ``test_property`` already
    applies to its hypothesis examples.  The engine is never disposed:
    it is a process-lifetime test fixture, and disposing it per test
    would re-create the cost this avoids.  ``unittest`` runs these
    methods serially within a process (xdist workers are separate
    processes, each with its own global), so no lock is needed.
    """
    global _SHARED_ENGINE
    if _SHARED_ENGINE is None:
        _SHARED_ENGINE = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(_SHARED_ENGINE)
    return _SHARED_ENGINE


class _InMemoryDbTestCase(unittest.TestCase):
    """A session on the shared in-memory database, emptied per test."""

    def setUp(self):
        self.session = Session(_shared_engine())
        # Reverse dependency order: child rows before parents.
        for table in reversed(SQLModel.metadata.sorted_tables):
            self.session.exec(table.delete())
        self.session.commit()
        self.addCleanup(self.session.close)


class TestSnippetRoundTrip(_InMemoryDbTestCase):
    """Both spellings must reach the database as a single row."""

    def test_adding_both_spellings_stores_one_snippet(self):
        first = snippet_add(self.session, "nfc", _NFC_CODE)
        second = require_value(snippet_add(self.session, "nfd", _NFD_CODE))
        assert first is not None
        self.assertEqual(first.checksum, second.checksum)
        self.assertEqual(
            self.session.exec(select(func.count()).select_from(Snippet)).one(),
            1,
        )

    def test_stored_code_is_the_normalized_form_that_was_hashed(self):
        snippet = require_value(snippet_add(self.session, "nfd", _NFD_CODE))
        self.assertEqual(snippet.code, normalize_unicode(_NFD_CODE))

    def test_prepare_normalizes_name_and_code(self):
        checksum, name, code, _minhash = require_value(snippet_prepare("cafe\u0301", _NFD_CODE, 3))
        self.assertEqual(checksum, string_checksum(_NFC_CODE))
        self.assertEqual(name, "café")
        self.assertEqual(code, _NFC_CODE)

    def test_nfd_name_spelling_is_idempotent_against_an_nfc_one(self):
        """macOS hands back NFD names; adding the NFD spelling must not alias twice."""
        snippet = require_value(snippet_add(self.session, "café", "MOV EAX, 1"))
        snippet_name_add(self.session, snippet.checksum, "second")
        same = snippet_name_add(self.session, snippet.checksum, "cafe\u0301")
        self.assertEqual(snippet.name_list, ["café", "second"])
        self.assertIsNotNone(same)

        # And the NFD spelling still finds the row to remove.
        self.assertIsNotNone(snippet_name_remove(self.session, snippet.checksum, "café"))

    def test_tags_collapse_the_same_way(self):
        snippet = require_value(snippet_add(self.session, "s", "MOV EAX, 1"))
        snippet_tag_add(self.session, snippet.checksum, "café")
        snippet_tag_add(self.session, snippet.checksum, "café")
        self.assertEqual(snippet.tag_list, ["café"])

    def test_tag_add_is_idempotent_against_a_legacy_nfd_tag(self):
        """A tag stored decomposed must not gain a composed twin."""
        snippet = require_value(snippet_add(self.session, "s", "MOV EAX, 1"))
        snippet.tags = json.dumps(["cafe\u0301"])
        self.session.add(snippet)
        self.session.commit()
        result = snippet_tag_add(self.session, snippet.checksum, "café")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(len(result.tag_list), 1)

    def test_tag_remove_accepts_nfc_against_a_legacy_nfd_tag(self):
        snippet = require_value(snippet_add(self.session, "s", "MOV EAX, 1"))
        snippet.tags = json.dumps(["cafe\u0301"])
        self.session.add(snippet)
        self.session.commit()
        result = snippet_tag_remove(self.session, snippet.checksum, "café")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.tag_list, [])

    def test_readding_code_does_not_alias_a_legacy_nfd_name(self):
        """Re-adding stored code under its composed name adds no second alias."""
        snippet = snippet_add(self.session, "unused", "MOV EAX, 1")
        assert snippet is not None
        snippet.names = json.dumps(["cafe\u0301"])
        self.session.add(snippet)
        self.session.commit()
        again = snippet_add(self.session, "café", "MOV EAX, 1")
        self.assertIsNotNone(again)
        assert again is not None
        self.assertEqual(len(again.name_list), 1)

    def test_astral_and_combining_characters_survive_the_round_trip(self):
        code = 'db "\U0001f600é", 0'
        snippet = snippet_add(self.session, "\U0001f600-combining", code)
        assert snippet is not None
        stored = require_value(snippet_get(self.session, snippet.checksum))
        self.assertEqual(stored.code, code)
        self.assertEqual(stored.name_list, ["\U0001f600-combining"])


def _filesystem_holds_undecodable_names() -> bool:
    """Whether this filesystem can hold a name with a byte that is not UTF-8.

    POSIX filesystems are byte-oriented, but the capability is not "is POSIX":
    macOS' APFS refuses the byte outright (``OSError`` Errno 92) and Windows
    cannot even build the bytes path (``os.fsencode``/``ntpath.join`` raise
    ``UnicodeDecodeError``).  Probed once, rather than assumed from
    ``os.name``, so the round trip runs wherever the filesystem allows it.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        try:
            raw = os.path.join(os.fsencode(temp_dir), b"probe\xff.asm")
            with open(raw, "wb"):
                pass
        except OSError, UnicodeError, ValueError:
            return False
        os.remove(raw)
    return True


#: Probed at import: the undecodable-filename round trip needs a byte-oriented
#: filesystem, which APFS and NTFS are not.
_HOLDS_UNDECODABLE_NAMES = _filesystem_holds_undecodable_names()


class TestSafeFilenameSurrogates(unittest.TestCase):
    """POSIX filenames are bytes; an undecodable one must still export."""

    def test_lone_surrogate_in_a_name_does_not_crash_the_export(self):
        stem = _export_safe_filename("bad\udcff.asm")
        self.assertTrue(stem)
        self.assertNotIn("\udcff", stem)
        # The result must be encodable: that was the crash.
        self.assertIsInstance(stem.encode("utf-8"), bytes)

    @unittest.skipUnless(
        _HOLDS_UNDECODABLE_NAMES,
        "this filesystem stores names as text and refuses a byte that is not "
        "valid UTF-8 (APFS and NTFS both do)",
    )
    def test_a_real_undecodable_filename_exports(self):
        """The import path, end to end, with a byte no encoding can decode.

        Gated on the capability it needs rather than deleted: a lone surrogate
        can only reach a name where the filesystem is bytes (see
        ``os.fsdecode``), which is the platform this contract is about.  The
        sanitizer's handling of such a name still runs everywhere, in
        ``test_lone_surrogate_in_a_name_does_not_crash_the_export``.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            raw = os.path.join(os.fsencode(temp_dir), b"bad\xff.asm")
            with open(raw, "wb") as handle:
                handle.write(b"mov eax, 1\n")
            name = os.path.splitext(os.path.basename(os.fsdecode(raw)))[0]
            self.assertIn("\udcff", name)
            self.assertTrue(_export_safe_filename(name))

    def test_astral_characters_still_survive_sanitization(self):
        self.assertEqual(_export_safe_filename("caf\U0001f600"), "caf\U0001f600")

    def test_the_byte_bound_still_holds_for_surrogate_names(self):
        # Exact stem, not just the bound: 界 is 3 bytes, so the
        # maximal whole-grapheme stem is floor(MAX/3) copies. A
        # bound-only check also passes at half that (or empty), so
        # a truncation that wastes the budget goes unseen.
        stem = _export_safe_filename("界" * 300)
        self.assertEqual(stem, "界" * (_EXPORT_STEM_MAX_BYTES // 3))

    def test_truncation_does_not_split_a_decomposed_grapheme(self):
        """The cut must land inside the cluster, not before it.

        ``q`` + U+0301 has no precomposed form, so NFC keeps it as two
        code points in one grapheme cluster (3 UTF-8 bytes). At
        ``MAX - 2`` ``a`` bytes the cluster starts inside the budget but
        does not fit whole (over by one), so the whole cluster is
        dropped and the stem ends in ``a`` -- never a lone ``q`` from
        a code-point or byte cut. At ``MAX - 3`` it fits exactly.
        The ``a`` counts are derived from the byte bound, not literals:
        a literal assumes the bound's value a second time, and the two
        copies drift apart silently when it changes.
        """
        cluster = "q\u0301"
        stem = _export_safe_filename("a" * (_EXPORT_STEM_MAX_BYTES - 2) + cluster)
        self.assertEqual(stem, "a" * (_EXPORT_STEM_MAX_BYTES - 2))
        self.assertLessEqual(len(stem.encode("utf-8")), _EXPORT_STEM_MAX_BYTES)
        fitting = _export_safe_filename("a" * (_EXPORT_STEM_MAX_BYTES - 3) + cluster)
        self.assertTrue(fitting.endswith(cluster))
        self.assertEqual(len(fitting.encode("utf-8")), _EXPORT_STEM_MAX_BYTES)

    def test_truncation_does_not_leave_a_dangling_zwj(self):
        # Man (4B) + ZWJ (3B) + woman (4B) = 11 bytes; at MAX-7 the
        # joined cluster overflows whole and is dropped, never split
        # after the ZWJ.
        stem = _export_safe_filename(
            "a" * (_EXPORT_STEM_MAX_BYTES - 7) + "\U0001f468\u200d\U0001f469"
        )
        self.assertFalse(stem.endswith("\u200d"))
        self.assertEqual(stem, "a" * (_EXPORT_STEM_MAX_BYTES - 7))

    def test_truncation_does_not_leave_a_lone_regional_indicator(self):
        # A flag pair is 8 bytes; at MAX-4 it overflows whole and is
        # dropped, never split between the two indicators.
        stem = _export_safe_filename("a" * (_EXPORT_STEM_MAX_BYTES - 4) + "\U0001f1fa\U0001f1f8")
        self.assertFalse(stem.endswith("\U0001f1fa"))
        self.assertEqual(stem, "a" * (_EXPORT_STEM_MAX_BYTES - 4))

    def test_a_grapheme_that_fits_is_kept_whole(self):
        stem = _export_safe_filename("a" * (_EXPORT_STEM_MAX_BYTES - 8) + "\U0001f1fa\U0001f1f8")
        self.assertTrue(stem.endswith("\U0001f1fa\U0001f1f8"))
        self.assertEqual(len(stem.encode("utf-8")), _EXPORT_STEM_MAX_BYTES)


class TestCollectionIdentity(_InMemoryDbTestCase):
    """A collection name is a primary key, so its form is part of its identity."""

    def test_nfd_create_finds_the_existing_nfc_collection(self):
        """The lookup runs on the normalized name, so it cannot miss the row."""
        first = collection_create(self.session, "café")
        again = collection_create(self.session, "café")
        self.assertEqual(first.name, "café")
        self.assertEqual(again.name, "café")
        self.assertEqual(
            self.session.exec(select(func.count()).select_from(Collection)).one(),
            1,
        )


class TestNameSearch(_InMemoryDbTestCase):
    """A name search looks stored text up, so it must run on the stored form."""

    def test_nfd_pattern_finds_the_nfc_name(self):
        """The pattern macOS and a copy-paste hand over: the base letter plus
        a combining acute, a sequence no stored row contains."""
        snippet = snippet_add(self.session, "café", "MOV EAX, 1")
        assert snippet is not None
        found = snippet_search_by_name(self.session, "cafe\u0301")
        self.assertEqual([s.checksum for s in found], [snippet.checksum])

    def test_a_pattern_no_name_contains_still_matches_nothing(self):
        snippet_add(self.session, "café", "MOV EAX, 1")
        self.assertEqual(snippet_search_by_name(self.session, "tea"), [])

    def test_search_is_case_insensitive(self):
        """The documented search is case-insensitive, verification included."""
        snippet = snippet_add(self.session, "café", "MOV EAX, 1")
        assert snippet is not None
        found = snippet_search_by_name(self.session, "CAFÉ")
        self.assertEqual([s.checksum for s in found], [snippet.checksum])

    def test_search_finds_a_name_stored_before_normalization(self):
        """A legacy decomposed row must be reachable, not just verifiable."""
        snippet = require_value(snippet_add(self.session, "unused", "MOV EAX, 1"))
        assert snippet is not None
        snippet.names = json.dumps(["cafe\u0301"])
        self.session.add(snippet)
        self.session.commit()
        found = snippet_search_by_name(self.session, "café")
        self.assertEqual([s.checksum for s in found], [snippet.checksum])

    def test_a_name_lookup_finds_a_non_ascii_name(self):
        """The LIKE probe has to spell the name the way the column stores it:
        ``json.dumps`` escapes every non-ASCII character, so the character
        itself matches no row."""
        snippet = snippet_add(self.session, "café", "MOV EAX, 1")
        assert snippet is not None
        found = Snippet.get_by_name(self.session, "café")
        assert found is not None
        self.assertEqual(found.checksum, snippet.checksum)

    def test_a_name_lookup_still_finds_a_name_with_a_quote(self):
        snippet = snippet_add(self.session, 'say "hi"', "MOV EAX, 1")
        assert snippet is not None
        found = Snippet.get_by_name(self.session, 'say "hi"')
        assert found is not None
        self.assertEqual(found.checksum, snippet.checksum)


class TestEncodingBoundaries(unittest.TestCase):
    """Both text boundaries name UTF-8: the file a query is read from, and the
    stream a name is printed to."""

    def test_query_file_options_declare_utf8(self):
        """``--file`` must not inherit the platform's locale.

        ``resembl import`` has always read snippets as UTF-8.  A query file
        read with the locale's encoding decodes the same bytes to different
        text, so the query stops matching the snippet that same file imports
        as, and a file outside the local code page is refused outright.
        """
        command = typer.main.get_command(cli.app)
        assert isinstance(command, TyperGroup)
        judged = 0
        for name in ("find", "find-batch"):
            judged += 1
            sub = command.commands[name]
            file_param = next(p for p in sub.params if p.name == "file")
            assert isinstance(file_param, TyperOption)
            self.assertEqual(file_param.type_descriptor.parameter_info.encoding, "utf-8", name)
        # A truncated name tuple would pass having judged only one
        # command's --file: require both names ran.
        self.assertEqual(judged, 2, f"judged {judged} commands, want 2 (table truncated?)")

    def test_a_utf8_query_file_matches_the_imported_snippet(self):
        """End to end, with the child's locale defaulting to plain ASCII."""
        code = 'mov eax, 1\ndb "café", 0\n'
        with tempfile.TemporaryDirectory() as temp_dir:
            query_path = os.path.join(temp_dir, "query.asm")
            with open(query_path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(code)

            db_url = f"sqlite:///{os.path.join(temp_dir, 'test.db')}"
            added = _cli_run("import", query_path, "--force", env={"DATABASE_URL": db_url})
            self.assertEqual(added.returncode, 0, added.stderr)

            # The C locale with coercion off is the platform default a
            # ``--file`` read used to inherit: ANSI_X3.4-1968, which cannot
            # decode the file at all.
            found = _cli_run(
                "--format",
                "json",
                "find",
                "--file",
                query_path,
                env={
                    "DATABASE_URL": db_url,
                    "LC_ALL": "C",
                    "LANG": "C",
                    "PYTHONCOERCECLOCALE": "0",
                    "PYTHONUTF8": "0",
                },
            )
            self.assertEqual(found.returncode, 0, found.stderr)
            self.assertEqual(len(json.loads(found.stdout)["matches"]), 1, found.stdout)

    def test_output_is_utf8_whatever_the_locale_says(self):
        """A locale-encoded stdout raises on the first name it cannot draw,
        losing the whole report instead of one character."""
        raw = io.BytesIO()
        legacy = io.TextIOWrapper(raw, encoding="cp1252")
        with patch("sys.stdout", legacy), patch("sys.stderr", legacy):
            console_utf8_reconfigure()
            self.assertEqual(sys.stdout.encoding, "utf-8")
            print("日本語")
            sys.stdout.flush()
        self.assertEqual(raw.getvalue().decode("utf-8"), "日本語\n")

    def test_stdin_is_reconfigured_to_utf8(self):
        """A UTF-8 query piped under a C locale decodes as UTF-8, not ASCII.

        Without this, ``resembl find < query.asm`` under ``LC_ALL=C``
        surrogates every non-ASCII byte and searches for text that was
        never in the corpus.
        """
        raw_in = io.BytesIO(b'db "caf\xc3\xa9", 0\n')
        legacy_in = io.TextIOWrapper(raw_in, encoding="ascii")
        legacy_out = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
        with (
            patch("sys.stdin", legacy_in),
            patch("sys.stdout", legacy_out),
            patch("sys.stderr", legacy_out),
        ):
            console_utf8_reconfigure()
            self.assertEqual(sys.stdin.encoding, "utf-8")
            self.assertEqual(sys.stdin.read(), 'db "café", 0\n')

    def test_a_utf8_stream_is_left_alone(self):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="utf-8")
        with patch("sys.stdout", stream), patch("sys.stderr", stream):
            console_utf8_reconfigure()
        self.assertEqual(stream.encoding, "utf-8")
        stream.detach()

    def test_stdin_is_utf8_whatever_the_locale_says(self):
        """A piped UTF-8 query must decode as UTF-8, not the locale.

        Under a C locale the standard stdin decodes bytes as ASCII with
        ``surrogateescape``, so ``café`` arrived as two lone surrogates and
        fingerprinted to nothing -- the query matched no snippet.
        """
        raw = io.BytesIO()
        legacy = io.TextIOWrapper(raw, encoding="ascii", errors="surrogateescape")
        with patch("sys.stdin", legacy):
            console_utf8_reconfigure()
            self.assertEqual(sys.stdin.encoding, "utf-8")
        legacy.detach()

    def test_a_name_the_local_code_page_cannot_print_still_lists(self):
        """The shipped report, with the child's stdout pinned to cp1252: this
        raised ``UnicodeEncodeError`` and printed nothing at all."""
        with tempfile.TemporaryDirectory() as temp_dir:
            db_url = f"sqlite:///{os.path.join(temp_dir, 'test.db')}"
            env = {"DATABASE_URL": db_url, "PYTHONIOENCODING": "cp1252"}
            added = _cli_run("add", "日本語", 'db "café", 0', env=env)
            self.assertEqual(added.returncode, 0, added.stderr)
            listed = _cli_run("--format", "json", "list", env=env)
            self.assertEqual(listed.returncode, 0, listed.stderr)
            self.assertEqual(json.loads(listed.stdout)["items"][0]["names"], ["日本語"])


if __name__ == "__main__":
    unittest.main()
