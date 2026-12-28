"""CLI integration tests for collection, version, merge, and search commands."""

# pylint: disable=protected-access  # tests exercise private internals
# pylint: disable=consider-using-with  # a test keeps a temp file, a temp
# directory or a child process open for the whole test body on purpose

import io
import json
import json.scanner
import os
import subprocess
import sys
import tempfile
import unittest
from typing import Any
from unittest.mock import patch

import typer
from sqlalchemy.orm import Session as OrmSession
from sqlmodel import Session

from resembl.core import collection_create, snippet_add, string_checksum
from tests import process_stop, require_value, serve_stop_flags
from tests.test_cli import REPO_ROOT, BaseCLITest

#: Checksums the code at ``975156c^`` (after 3.12.0, the last before 4.0.0 collapsed
#: whitespace) gives the two merge-test listings, computed by that code itself.
_PRE_4_CHECKSUM_PUSH_ESI = "043d4ca40fb93e7d50ebc5441080f736ef8145f655beda9435a8d96e5464828e"
_PRE_4_CHECKSUM_MOV_EAX_2 = "c9727a64f06ca54e0599941dae6a96d73fd397ff133b6dce94bf578874e946a7"


class TestCLIFindBatch(BaseCLITest):
    """find-batch processes many queries in one invocation."""

    def test_find_batch_matches_individual_finds(self):
        import tempfile

        from resembl.core import snippet_add

        with Session(self.engine) as session:
            snippet_add(session, "f1", "MOV EAX, 1\nRET")
            snippet_add(session, "f2", "MOV EAX, 2\nRET")
            snippet_add(session, "f3", "XOR EBX, EBX\nRET")

        _fd, queries_file = tempfile.mkstemp(suffix=".txt")

        os.close(_fd)
        with open(queries_file, "w", encoding="utf-8") as f:
            f.write("MOV EAX, 1; RET\nMOV EAX, 2; RET\n# a comment\nXOR EBX, EBX; RET\n")

        try:
            result = self.run_command(f"--format json find-batch --file {queries_file}")
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)["items"]
            self.assertEqual(len(payload), 3)  # comments are skipped
            by_query = {d["query"]: d for d in payload}
            self.assertGreater(by_query["MOV EAX, 1\n RET"]["lsh_candidates"], 0)
            # ';' on a single line is converted to a newline, like `find --query`.
            self.assertGreater(by_query["MOV EAX, 2\n RET"]["lsh_candidates"], 0)
            self.assertGreater(by_query["XOR EBX, EBX\n RET"]["lsh_candidates"], 0)

            # Per-query results match individual `find` calls.
            single = self.run_command("--format json find --query 'MOV EAX, 1; RET'")
            self.assertEqual(single.returncode, 0, single.stderr)
            single_payload = json.loads(single.stdout)
            self.assertEqual(
                by_query["MOV EAX, 1\n RET"]["lsh_candidates"],
                single_payload["lsh_candidates"],
            )
        finally:
            if os.path.exists(queries_file):
                os.remove(queries_file)

    def test_find_batch_renders_per_query_server_errors(self):
        """A per-query server error entry renders instead of crashing the batch.

        The server isolates one failing query as ``{"query": ..., "error":
        ...}``; table mode used to crash with KeyError('lsh_candidates') on
        such entries and csv mode with a DictWriter field mismatch, turning
        one isolated failure into a lost whole-batch result.
        """
        import contextlib
        import io
        from unittest.mock import patch

        import resembl.cli as cli

        results = [
            {
                "query": "MOV EAX, 1\n RET",
                "lsh_candidates": 3,
                "matches": [{"checksum": "a" * 64, "names": ["f1"], "score": 91.0}],
            },
            {"query": "bad query", "error": "boom: internal failure"},
        ]
        for fmt in ("table", "csv", "json"):
            with self.subTest(format=fmt):
                stdout, stderr = io.StringIO(), io.StringIO()
                saved = (cli.state.format, cli.state.quiet)
                cli.state.format, cli.state.quiet = fmt, False
                try:
                    with patch.object(cli, "_find_batch_via_server", return_value=results):
                        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                            cli.find_batch(
                                file=typer.FileText(io.BytesIO(b"MOV EAX, 1; RET\n")),
                                top_n=None,
                                threshold=None,
                            )
                finally:
                    cli.state.format, cli.state.quiet = saved
                out = stdout.getvalue()
                self.assertIn("bad query", out)
                self.assertIn("f1", out)
                if fmt == "table":
                    # The isolated failure surfaces on stderr, visibly.
                    self.assertIn("boom: internal failure", stderr.getvalue())
                if fmt == "csv":
                    # The heterogeneous rows render under a union header.
                    self.assertTrue(out.splitlines()[0].endswith(",error"))


class TestCSVFormulaGuard(unittest.TestCase):
    """CSV cells that spreadsheets would evaluate as formulas are neutralized."""

    def test_csv_safe_prefixes_formula_characters(self):
        """Every formula-triggering leading character gets a text-forcing quote."""
        from resembl.cli import _csv_safe

        for payload in ("=1+1", "+2", "-x", "@SUM(A1)", "\tTAB", "\r\nCRLF"):
            self.assertEqual(_csv_safe(payload), "'" + payload)
        # A formula hiding behind any Unicode space is just as live.
        for payload in ("\u00a0=1+1", "\u3000=1+1", "\u200b=1+1", "\ufeff=1+1"):
            self.assertEqual(_csv_safe(payload), "'" + payload, repr(payload))
        # Interleaved invisible characters and whitespace are just as live:
        # a BOM followed by a space left the space behind a single
        # lstrip().lstrip(BOM) pass, so the check saw " =1+1".
        for payload in (
            "\ufeff =1+1",
            " \ufeff =1+1",
            "\u200b =1+1",
            "\ufeff \u200b=1+1",
            "\ufeff\u200b =1+1",
        ):
            self.assertEqual(_csv_safe(payload), "'" + payload, repr(payload))
        # Safe values pass through unchanged (including non-strings).
        self.assertEqual(_csv_safe("plain name"), "plain name")
        self.assertEqual(_csv_safe(""), "")
        self.assertEqual(_csv_safe(91.0), 91.0)

    def test_find_csv_output_neutralizes_formula_names(self):
        """A merge-sourced name like '=HYPERLINK(...)' is not a live CSV formula.

        Snippet names are arbitrary text from merge sources; without the
        guard the CSV cell opens as a spreadsheet formula (data exfiltration
        via WEBSERVICE, command execution via DDE).
        """
        import contextlib
        import io

        import resembl.cli as cli

        results = [
            {
                "query": "MOV EAX, 1\n RET",
                "lsh_candidates": 1,
                "matches": [
                    {
                        "checksum": "a" * 64,
                        "names": ['=HYPERLINK("http://evil")'],
                        "score": 91.0,
                    }
                ],
            }
        ]
        stdout, stderr = io.StringIO(), io.StringIO()
        saved = (cli.state.format, cli.state.quiet)
        cli.state.format, cli.state.quiet = "csv", False
        try:
            with patch.object(cli, "_find_batch_via_server", return_value=results):
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    cli.find_batch(
                        file=typer.FileText(io.BytesIO(b"MOV EAX, 1; RET\n")),
                        top_n=None,
                        threshold=None,
                    )
        finally:
            cli.state.format, cli.state.quiet = saved
        out = stdout.getvalue()
        self.assertIn("'=HYPERLINK", out)
        # No unguarded formula cell remains anywhere in the output.
        self.assertNotIn("=HYPERLINK", out.replace("'=HYPERLINK", ""))


class TestCLICollections(BaseCLITest):
    """Integration tests for the collection command group."""

    def test_collection_create(self):
        """Creating a collection should succeed."""
        result = self.run_command("collection create test_col --description 'Test collection'")
        self.assertEqual(result.returncode, 0)
        self.assertIn("test_col", result.stdout)

    def test_collection_create_twice_exits_zero(self):
        """A repeated create converges instead of failing on the primary key."""
        first = self.run_command("collection create twice_col --description 'Original'")
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.run_command("collection create twice_col --description 'Overwritten'")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("already exists", second.stdout)
        with Session(self.engine) as session:
            from resembl.models import Collection

            rows = Collection.get_all(session)
            self.assertEqual([row.name for row in rows].count("twice_col"), 1)
            self.assertEqual(
                require_value(Collection.get_by_name(session, "twice_col")).description, "Original"
            )

    def test_name_add_twice_exits_zero(self):
        """A repeated `name add` is a no-op, like `tag add`."""
        with Session(self.engine) as session:
            snippet = require_value(snippet_add(session, "rerun_proc", "MOV ECX, 9"))
            checksum = snippet.checksum
        first = self.run_command(f"name add {checksum} alias")
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.run_command(f"name add {checksum} alias")
        self.assertEqual(second.returncode, 0, second.stderr)
        with Session(self.engine) as session:
            from resembl.core import snippet_get

            self.assertEqual(
                require_value(snippet_get(session, checksum)).name_list.count("alias"), 1
            )

    def test_collection_list(self):
        """Listing collections should show created ones."""
        with Session(self.engine) as session:
            collection_create(session, "my_col", description="A test")
        result = self.run_command("collection list")
        self.assertEqual(result.returncode, 0)
        self.assertIn("my_col", result.stdout)

    def test_collection_show(self):
        """Showing a collection should list its snippets."""
        with Session(self.engine) as session:
            collection_create(session, "group")
            from resembl.core import collection_add_snippet
            from resembl.models import Snippet

            s = require_value(Snippet.get_by_name(session, "test_snippet"))
            collection_add_snippet(session, "group", s.checksum)
        result = self.run_command("collection show group")
        self.assertEqual(result.returncode, 0)
        self.assertIn("test_snippet", result.stdout)

    def test_collection_delete(self):
        """Deleting a collection should succeed."""
        with Session(self.engine) as session:
            collection_create(session, "to_delete")
        result = self.run_command("collection delete --force to_delete")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Deleted collection", result.stdout)
        self.assertIn("to_delete", result.stdout)
        with Session(self.engine) as session:
            from resembl.models import Collection

            self.assertIsNone(Collection.get_by_name(session, "to_delete"))

    def test_collection_add_snippet(self):
        """Adding a snippet to a collection via CLI."""
        with Session(self.engine) as session:
            collection_create(session, "target_col")
            from resembl.models import Snippet

            s = require_value(Snippet.get_by_name(session, "test_snippet"))
            checksum = s.checksum
        result = self.run_command(f"collection add target_col {checksum}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("target_col", result.stdout)
        with Session(self.engine) as session:
            from resembl.models import Snippet

            self.assertEqual(
                require_value(Snippet.get_by_checksum(session, checksum)).collection, "target_col"
            )

    def test_collection_remove_snippet(self):
        """Removing a snippet from its collection via CLI."""
        with Session(self.engine) as session:
            collection_create(session, "my_col")
            from resembl.core import collection_add_snippet
            from resembl.models import Snippet

            s = require_value(Snippet.get_by_name(session, "test_snippet"))
            collection_add_snippet(session, "my_col", s.checksum)
            checksum = s.checksum
        result = self.run_command(f"collection remove {checksum}")
        self.assertEqual(result.returncode, 0, result.stderr)
        with Session(self.engine) as session:
            from resembl.models import Snippet

            self.assertIsNone(require_value(Snippet.get_by_checksum(session, checksum)).collection)

    def test_collection_list_quiet(self):
        """--quiet should suppress collection list output."""
        with Session(self.engine) as session:
            collection_create(session, "quiet_col")
        result = self.run_command("--quiet collection list")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")

    def test_empty_collection_output_stays_machine_readable(self):
        """An empty result set renders as an empty document, not prose.

        "No collections found." on stdout is not JSON; a script piping
        `--format json` into a parser had to special-case it.
        """
        result = self.run_command("--format json collection list")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"items": [], "total": 0})

        result = self.run_command("--format json collection show absent")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"items": [], "total": 0})

        # CSV's "no rows" is no output: there are no columns to name.
        result = self.run_command("--format csv collection list")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")


class TestCLIMerge(BaseCLITest):
    """Integration tests for the merge command."""

    def _create_source_db(self):
        """Create a source DB with a unique snippet."""
        from sqlmodel import SQLModel, create_engine

        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        src_engine = create_engine(f"sqlite:///{tmp.name}")
        SQLModel.metadata.create_all(src_engine)
        with Session(src_engine) as session:
            snippet_add(session, "source_func", "PUSH EBP; MOV EBP, ESP; POP EBP")
        src_engine.dispose()
        return tmp.name

    def test_merge_command(self):
        """Merging a source DB should report results."""
        source_path = self._create_source_db()
        try:
            result = self.run_command(f"merge --force {source_path}")
            self.assertEqual(result.returncode, 0)
            self.assertRegex(result.stdout, r"Added +1\b")
        finally:
            os.unlink(source_path)

    def test_merge_json_format(self):
        """Merging with --format json should produce valid JSON."""
        source_path = self._create_source_db()
        try:
            result = self.run_command(f"--format json merge --force {source_path}")
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            # Exact counts, not key presence: the source holds one new
            # snippet entering an empty target, so added==1/updated==0.
            # ``assertIn("added")`` passed with added=0 (a merge that
            # silently dropped the source snippet still under test
            # above only via the text-mode sibling).
            self.assertEqual(data["added"], 1)
            self.assertEqual(data["updated"], 0)
        finally:
            os.unlink(source_path)

    def test_merge_new_snippet_lands_in_the_normalized_collection(self):
        """A source collection spelled NFD and padded merges under its NFC name."""
        from sqlalchemy import text
        from sqlmodel import SQLModel, create_engine

        from resembl.models import Snippet

        spelled = "café "
        source_path = self._create_source_db()
        src_engine = create_engine(f"sqlite:///{source_path}")
        SQLModel.metadata.create_all(src_engine)
        with src_engine.begin() as connection:
            connection.execute(
                text("INSERT INTO collection (name, description, created_at) VALUES (:n, '', :t)"),
                {"n": spelled, "t": "2026-01-01T00:00:00+00:00"},
            )
            connection.execute(text("UPDATE snippet SET collection = :n"), {"n": spelled})
        src_engine.dispose()
        try:
            result = self.run_command(f"--format json merge --force --no-backup {source_path}")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["added"], 1)
            with Session(self.engine) as session:
                self.assertEqual(
                    require_value(Snippet.get_by_name(session, "source_func")).collection, "café"
                )
        finally:
            os.unlink(source_path)

    def test_merge_skips_a_row_whose_checksum_is_not_its_code(self):
        """A source row keyed by another code's checksum cannot capture that code."""
        from sqlalchemy import text
        from sqlmodel import create_engine

        from resembl.core import snippet_lex
        from resembl.models import Snippet

        lexed = snippet_lex("mov ecx, 7\nret")
        assert lexed is not None
        planted_key = lexed[0]
        source_path = self._create_source_db()
        src_engine = create_engine(f"sqlite:///{source_path}")
        with src_engine.begin() as connection:
            connection.execute(text("UPDATE snippet SET checksum = :c"), {"c": planted_key})
        src_engine.dispose()
        try:
            result = self.run_command(f"--format json merge --force --no-backup {source_path}")
            self.assertEqual(result.returncode, 0, result.stderr)
            reply = json.loads(result.stdout)
            self.assertEqual((reply["added"], reply["skipped"]), (0, 1))
            with Session(self.engine) as session:
                self.assertIsNone(session.get(Snippet, planted_key))
        finally:
            os.unlink(source_path)

    def _legacy_source_db(self, rows: list[tuple[str, str, str]]) -> str:
        """A source DB holding ``(name, code, checksum)`` rows under the given keys."""
        from sqlalchemy import text
        from sqlmodel import SQLModel, create_engine

        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        src_engine = create_engine(f"sqlite:///{tmp.name}")
        SQLModel.metadata.create_all(src_engine)
        # One compiled statement reused for every row: constructing the
        # SQL text inside the loop re-parsed the same literal per row.
        _rekey_row = text("UPDATE snippet SET checksum = :new WHERE checksum = :old")
        for name, code, checksum in rows:
            with Session(src_engine) as session:
                added = snippet_add(session, name, code)
                assert added is not None
                current = added.checksum
            with src_engine.begin() as connection:
                connection.execute(
                    _rekey_row,
                    {"new": checksum, "old": current},
                )
        src_engine.dispose()
        return tmp.name

    def test_merge_moves_a_pre_4_row_to_its_current_checksum(self):
        """A row stored before 4.0.0 under the old whitespace rule merges, re-keyed."""
        from resembl.core import snippet_lex
        from resembl.models import Snippet

        code = "push    esi\nmov     esi, dword [esp+0CH]\npop     esi\nret\n"
        lexed = snippet_lex(code)
        assert lexed is not None
        source_path = self._legacy_source_db([("legacy_routine", code, _PRE_4_CHECKSUM_PUSH_ESI)])
        try:
            result = self.run_command(f"--format json merge --force --no-backup {source_path}")
            self.assertEqual(result.returncode, 0, result.stderr)
            reply = json.loads(result.stdout)
            self.assertEqual((reply["added"], reply["skipped"]), (1, 0))
            with Session(self.engine) as session:
                self.assertIsNone(session.get(Snippet, _PRE_4_CHECKSUM_PUSH_ESI))
                self.assertEqual(
                    require_value(session.get(Snippet, lexed[0])).name_list, ["legacy_routine"]
                )
        finally:
            os.unlink(source_path)

    def test_merge_keeps_a_pre_4_key_the_destination_also_holds(self):
        """A pre-4.0.0 row merges into the destination's row under the same old key."""
        from sqlalchemy import text

        from resembl.models import Snippet

        code = "push    esi\nmov     esi, dword [esp+0CH]\npop     esi\nret\n"
        with Session(self.engine) as session:
            current = require_value(snippet_add(session, "local_routine", code)).checksum
        with self.engine.begin() as connection:
            connection.execute(
                text("UPDATE snippet SET checksum = :new WHERE checksum = :old"),
                {"new": _PRE_4_CHECKSUM_PUSH_ESI, "old": current},
            )
        source_path = self._legacy_source_db([("legacy_routine", code, _PRE_4_CHECKSUM_PUSH_ESI)])
        try:
            result = self.run_command(f"--format json merge --force --no-backup {source_path}")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["added"], 0)
            with Session(self.engine) as session:
                merged = require_value(session.get(Snippet, _PRE_4_CHECKSUM_PUSH_ESI))
                self.assertEqual(merged.name_list, ["local_routine", "legacy_routine"])
                self.assertIsNone(session.get(Snippet, current))
        finally:
            os.unlink(source_path)

    def test_merge_joins_a_pre_4_row_and_its_reimport(self):
        """A legacy row and its post-4.0.0 re-import in one source become one snippet."""
        from resembl.core import snippet_lex
        from resembl.models import Snippet

        spaced, plain = "mov  eax,  2 ; set\nret", "mov eax, 2\nret"
        lexed = snippet_lex(plain)
        assert lexed is not None
        self.assertEqual(require_value(snippet_lex(spaced))[0], lexed[0])
        source_path = self._legacy_source_db(
            [("old_name", spaced, _PRE_4_CHECKSUM_MOV_EAX_2), ("new_name", plain, lexed[0])]
        )
        try:
            result = self.run_command(f"--format json merge --force --no-backup {source_path}")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["added"], 1)
            with Session(self.engine) as session:
                names = require_value(session.get(Snippet, lexed[0])).name_list
            self.assertEqual(sorted(names), ["new_name", "old_name"])
        finally:
            os.unlink(source_path)

    def test_merge_nonexistent_file(self):
        """Merging a nonexistent file should fail."""
        # Built from the platform temp dir so the path is nonexistent
        # everywhere (a literal /tmp/... is meaningless on Windows).
        missing = os.path.join(tempfile.gettempdir(), "resembl_nonexistent_db.db")
        result = self.run_command(f"merge {missing}")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Error", result.stderr)

    def test_merge_takes_pre_merge_backup(self):
        """``merge`` writes a verified pre-merge backup before merging."""
        source_path = self._create_source_db()
        # Tests run with the repo root as cwd (the CLI's default
        # backup dir is relative to cwd); point backup_dir at an
        # absolute temp path so the artifact can be inspected.
        backup_dir = os.path.join(os.path.dirname(self.db_name), "pre-merge")
        try:
            result = self.run_command(f"merge --force --backup-dir {backup_dir} {source_path}")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertRegex(result.stdout, r"Added +1\b")
            backups = [
                n for n in os.listdir(backup_dir) if n.startswith("assembly-") and n.endswith(".db")
            ]
            self.assertEqual(len(backups), 1, os.listdir(backup_dir))
            # The backup must verify, even after the merge it guards:
            # its manifest and config sidecar are beside it, and the
            # merged corpus must not have polluted it.
            from resembl.core import db_verify_backup

            with Session(self.engine) as session:
                check = db_verify_backup(session, os.path.join(backup_dir, backups[0]))
            self.assertTrue(check["ok"], check)
        finally:
            os.unlink(source_path)

    def test_merge_no_backup_skips_pre_merge_backup(self):
        """``merge --no-backup`` writes no backup."""
        source_path = self._create_source_db()
        backup_dir = os.path.join(os.path.dirname(self.db_name), "pre-merge-none")
        try:
            result = self.run_command(
                f"merge --force --no-backup --backup-dir {backup_dir} {source_path}"
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(os.path.exists(backup_dir) and os.listdir(backup_dir))
        finally:
            os.unlink(source_path)


class TestCLIBackupSharedVolume(BaseCLITest):
    """A backup beside the live database fails unless the operator accepts the risk by name."""

    def test_force_alone_keeps_a_shared_volume_an_error(self):
        directory = os.path.join(os.path.dirname(self.db_name), "backups")
        result = self.run_command(f"backup {directory} --force")
        self.assertEqual(result.returncode, 1, result.stdout)
        message = " ".join(result.stderr.split())
        self.assertIn("on the volume of the database", message)
        self.assertIn("--allow-shared-volume", message)

    def test_allow_shared_volume_accepts_it(self):
        directory = os.path.join(os.path.dirname(self.db_name), "backups")
        result = self.run_command(f"backup {directory} --force --allow-shared-volume")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("on the volume of the database", " ".join(result.stderr.split()))


class TestCLIVersion(BaseCLITest):
    """Integration tests for the version command."""

    def test_version_command(self):
        """version should return results (possibly empty)."""
        with Session(self.engine) as session:
            from resembl.models import Snippet

            s = require_value(Snippet.get_by_name(session, "test_snippet"))
            checksum = s.checksum
        result = self.run_command(f"version {checksum}")
        self.assertEqual(result.returncode, 0, result.stderr)
        # The base fixture added no version rows, so the human form says so.
        self.assertIn("No earlier version of this snippet is stored.", result.stdout)

    def test_version_without_history_is_empty_not_an_error(self):
        """No recorded version is a message in table mode, empty in the
        machine formats, and an exit code of 0 in all three."""
        with Session(self.engine) as session:
            from resembl.models import Snippet

            checksum = require_value(Snippet.get_by_name(session, "test_snippet")).checksum

        table = self.run_command(f"version {checksum}")
        self.assertEqual(table.returncode, 0)
        self.assertIn("No earlier version of this snippet is stored.", table.stdout)

        as_json = self.run_command(f"--format json version {checksum}")
        self.assertEqual(as_json.returncode, 0, as_json.stderr)
        self.assertEqual(json.loads(as_json.stdout), {"items": [], "total": 0})

        as_csv = self.run_command(f"--format csv version {checksum}")
        self.assertEqual(as_csv.returncode, 0, as_csv.stderr)
        self.assertEqual(as_csv.stdout.strip(), "")


class TestCLISearch(BaseCLITest):
    """Integration tests for the search command."""

    def test_search_by_name(self):
        """search command should find snippets by name pattern."""
        with Session(self.engine) as session:
            snippet_add(session, "memcpy_impl", "REP MOVSB")
            snippet_add(session, "strcmp_impl", "CMPSB")
        result = self.run_command("search mem")
        self.assertEqual(result.returncode, 0)
        self.assertIn("memcpy_impl", result.stdout)
        self.assertNotIn("strcmp_impl", result.stdout)

    def test_search_limit(self):
        """--limit bounds the results, and a cut list says so."""
        with Session(self.engine) as session:
            for i in range(5):
                snippet_add(session, f"mem_{i}", f"REP MOVSB {i}")
        result = self.run_command("search mem --limit 2")
        self.assertEqual(result.returncode, 0)
        self.assertIn("First 2 matches. --limit prints more.", result.stdout)
        result = self.run_command("search mem --limit 10")
        self.assertIn("mem_4", result.stdout)
        self.assertNotIn("--limit", result.stdout)

    def test_search_no_match_names_the_next_step(self):
        """A search that matches nothing says what to try, not just how many."""
        result = self.run_command("search zzz_no_such_name")
        self.assertEqual(result.returncode, 0)
        self.assertIn("No name contains 'zzz_no_such_name'.", result.stdout)
        self.assertIn("shorter pattern", result.stdout)
        self.assertIn("resembl list", result.stdout)


class TestCLIEmptyResults(BaseCLITest):
    """Empty results say so, and point at the command that fills them."""

    def setUp(self):
        super().setUp()
        from sqlalchemy import delete as _delete

        from resembl.models import Snippet

        with Session(self.engine) as session:
            # One bulk DELETE clears the template row, instead of
            # materializing every full Snippet entity (code + minhash
            # bodies) to delete them one by one. Same pattern as the
            # subTest cleanup in test_coverage_full.py.
            session.exec(_delete(Snippet))
            session.commit()

    def test_list_on_empty_database_says_so(self):
        """`list` on an empty database used to print nothing at all."""
        result = self.run_command("list")
        self.assertEqual(result.returncode, 0)
        self.assertIn("No snippets.", result.stdout)
        self.assertIn("resembl add", result.stdout)

    def test_list_empty_json_is_still_a_document(self):
        """The empty-state line is table output only; JSON stays a document."""
        result = self.run_command("--format json list")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"items": [], "total": 0})

    def test_list_range_past_the_end_says_so(self):
        """An out-of-window --range names the range, not a bare empty table."""
        result = self.run_command("list --range 5-10")
        self.assertEqual(result.returncode, 0)
        self.assertIn("No snippets in range 5-10.", result.stdout)


class TestCLIFormatFlag(BaseCLITest):
    """Integration tests for --format json/csv."""

    def test_stats_json(self):
        """stats --format json reports the snippets the database holds."""
        result = self.run_command("--format json stats")
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        # setUp seeds exactly one snippet, so the count is pinned rather than
        # merely "a key exists": a stats that always reported 0 or a constant
        # would otherwise pass.
        self.assertEqual(data["num_snippets"], 1)

    def test_list_json(self):
        """list --format json streams one document per snippet."""
        result = self.run_command("--format json list")
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertEqual(data["total"], 1)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["names"], ["test_snippet"])
        self.assertEqual(data["items"][0]["checksum"], string_checksum("MOV EAX, 1"))

    def test_list_csv(self):
        """list --format csv parses back into the rows it wrote."""
        import csv
        import io

        result = self.run_command("--format csv list")
        self.assertEqual(result.returncode, 0)
        rows = list(csv.DictReader(io.StringIO(result.stdout)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(list(rows[0]), ["checksum", "names"])
        self.assertEqual(rows[0]["names"], "test_snippet")
        self.assertEqual(rows[0]["checksum"], string_checksum("MOV EAX, 1"))

    def test_csv_records_terminate_with_lf_only(self):
        """CSV records end in a bare LF, never a CR, on any platform.

        ``csv`` defaults to ``"\r\n"`` and the writers target ``sys.stdout``,
        a text stream that rewrites every ``"\n"`` to ``os.linesep``.  On
        Windows that stacks into ``"\r\r\n"``, and every CSV reader then
        parses the stray ``\r`` as a field of its own.  Pinning the absence
        of ``\r`` keeps the fix from being reverted on a Linux-only run,
        where the bug is invisible.
        """
        import csv
        import io

        for command in ("--format csv list", "--format csv stats"):
            with self.subTest(command=command):
                result = self.run_command(command)
                self.assertEqual(result.returncode, 0)
                self.assertNotIn("\r", result.stdout)
                rows = list(csv.reader(io.StringIO(result.stdout)))
                self.assertGreaterEqual(len(rows), 1)
                # Every record carries exactly the header's fields: a stray
                # terminator would show up here as an extra empty field.
                self.assertTrue(all(len(row) == len(rows[0]) for row in rows[1:]))

    def test_collection_show_csv_terminates_with_lf_only(self):
        """``collection show --format csv`` ends records with a bare LF too.

        Its writer is built inline rather than through the shared CSV helper,
        so it is the one place the ``lineterminator`` can silently be left at
        ``csv``'s ``"\\r\\n"`` default.  A Linux-only run cannot see the
        difference on the wire, but the absent argument is visible here.
        """
        import csv
        import io

        with Session(self.engine) as session:
            collection_create(session, "csv_col")
            from resembl.core import collection_add_snippet
            from resembl.models import Snippet

            snippet = require_value(Snippet.get_by_name(session, "test_snippet"))
            collection_add_snippet(session, "csv_col", snippet.checksum)

        result = self.run_command("--format csv collection show csv_col")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("\r", result.stdout)
        rows = list(csv.DictReader(io.StringIO(result.stdout)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["collection"], "csv_col")
        self.assertEqual(rows[0]["checksum"], require_value(snippet).checksum)

    def test_find_json(self):
        """find --format json should produce valid JSON with matches key."""
        result = self.run_command("--format json find --query 'MOV EAX, 1'")
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertIn("matches", data)
        self.assertIsInstance(data["matches"], list)

    def test_find_query_semicolon_separator(self):
        """Inline --query uses ';' as a statement separator (documented format).

        Without the fix, the pygments lexer treats ';' as a comment and the
        query would silently truncate to just the first instruction.
        """
        with Session(self.engine) as session:
            snippet_add(session, "multi", "PUSH EBP\nMOV EBP, ESP\nPOP EBP\nRET")
        result = self.run_command(
            "--format json find --query 'PUSH EBP; MOV EBP, ESP; POP EBP; RET'"
        )
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        # The only stored snippet is the match, exactly once: a query
        # truncated at the first ';' would score a partial match here,
        # and a duplicated row would still pass a >= 1 gate.
        self.assertEqual(len(data["matches"]), 1)
        self.assertEqual(data["matches"][0]["names"], ["multi"])

    def test_find_no_normalization_skips_token_folding(self):
        """--no-normalization stops registers and immediates being folded.

        The stored snippet is ``MOV EAX, 1``; a query renaming the register
        and changing the immediate still matches once both sides are folded
        to REG/IMM, and no longer matches when the folding is skipped.
        """
        result = self.run_command("--format json find --query 'MOV ECX, 9'")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            [m["names"] for m in json.loads(result.stdout)["matches"]], [["test_snippet"]]
        )

        result = self.run_command("--format json find --no-normalization --query 'MOV ECX, 9'")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["matches"], [])

    def test_add_inline_semicolons_separate_statements_as_find_does(self):
        """``add "a; b"`` stores both statements, and ``find --query "a; b"`` finds it."""
        plain = self.run_command('--format json add plain "mov ecx, ebx"')
        self.assertEqual(plain.returncode, 0, plain.stderr)
        both = self.run_command('--format json add memcpy "mov ecx, ebx; add eax, 1"')
        self.assertEqual(both.returncode, 0, both.stderr)
        both_data = json.loads(both.stdout)
        self.assertNotEqual(json.loads(plain.stdout)["checksum"], both_data["checksum"])
        self.assertEqual(both_data["names"], ["memcpy"])
        found = self.run_command("--format json find --query 'mov ecx, ebx; add eax, 1'")
        self.assertEqual(found.returncode, 0, found.stderr)
        top = json.loads(found.stdout)["matches"][0]
        self.assertEqual(top["names"], ["memcpy"])
        # Perfect score via score_hybrid(1.0, 100.0, w) lands one ulp
        # below 100 for some weights (w=0.0007: 99.99999999999999);
        # ``== 100.0`` would fail a genuine self-match. Mirrors
        # benchmarks.benchmark._is_perfect_score (ulp-scaled, not a
        # bare 1e-9 which admits a real ~70,000-ulp shortfall): the
        # tolerance is one-sided below 100 because score_hybrid clamps
        # to [0, 100], and a huge int score is refused by range
        # compare before isfinite can overflow on it.
        from benchmarks.benchmark import _is_perfect_score

        self.assertTrue(_is_perfect_score(top["score"]), top["score"])

    def test_find_no_normalization_finds_the_exact_text(self):
        """--no-normalization still finds a stored snippet's exact text.

        The index holds normalized fingerprints only, so a raw-token query
        fingerprint probed into it shares no shingle with anything stored.
        """
        routine = "PUSH EBP\nMOV EBP, ESP\nMOV EAX, DWORD PTR [EBP+8]\nADD EAX, 4\nPOP EBP\nRET"
        with Session(self.engine) as session:
            snippet_add(session, "routine", routine)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "routine.asm")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(routine)
            result = self.run_command(f"--format json find --no-normalization --file '{path}'")
        self.assertEqual(result.returncode, 0, result.stderr)
        matches = json.loads(result.stdout)["matches"]
        self.assertEqual(matches[0]["names"], ["routine"])
        # Same ulp-scaled tolerance as above: score_hybrid perfect-match
        # can round to 99.99999999999999, never assume == 100.0. NaN
        # fails the ``<=`` comparison by accident only; ``isfinite``
        # refuses it (and inf) by name. Delegates to the one helper so
        # the range/overflow verdicts cannot drift between the copies.
        from benchmarks.benchmark import _is_perfect_score

        self.assertTrue(_is_perfect_score(matches[0]["score"]), matches[0]["score"])

    def test_find_reports_lazy_index_build(self):
        """Table-mode find announces the one-time LSH index build."""
        result = self.run_command("find --query 'MOV EAX, 1'")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Building the search index", result.stdout)
        # Second find uses the built index — no announcement.
        result = self.run_command("find --query 'MOV EAX, 1'")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("Building the search index", result.stdout)


class TestCLIServeWarnings(BaseCLITest):
    """The bind warning the serve story requires.

    ``serve`` blocks in ``serve_forever`` once it is listening, so each
    command is pointed at a port this process already holds: the bind
    fails, the command exits 1, and the warning is on stdout by then.

    The port is held on the same address the command is given, not always
    on 127.0.0.1.  A wildcard bind shares a port a specific-address
    listener holds on macOS, so ``--host 0.0.0.0`` used to bind, enter
    ``serve_forever`` and leave the harness waiting on a server that never
    exits.  An exact address-and-port conflict is refused on macOS, Linux
    and Windows alike.
    """

    def run_serve(self, host):
        """Run ``serve --host host`` on a port already in use; return the result."""
        import socket

        with socket.socket() as taken:
            taken.bind((host, 0))
            port = taken.getsockname()[1]
            taken.listen(1)
            result = self.run_command(f"serve --host {host} --port {port}")
        self.assertEqual(result.returncode, 1, result.stderr)
        return result

    def test_non_loopback_bind_refused_without_flag(self):
        """Binding a routable interface is refused without the explicit flag."""
        result = self.run_serve("0.0.0.0")
        self.assertIn("non-loopback", result.stderr)
        self.assertIn("--allow-unauthenticated", result.stderr)
        self.assertNotIn("the server has no authentication", result.stdout)

    def test_non_loopback_bind_warns_with_flag(self):
        """With the flag, binding a routable interface warns it is unauthenticated."""
        import socket

        with socket.socket() as taken:
            taken.bind(("0.0.0.0", 0))
            port = taken.getsockname()[1]
            taken.listen(1)
            result = self.run_command(f"serve --host 0.0.0.0 --port {port} --allow-unauthenticated")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("the server has no authentication", result.stdout)
        self.assertIn("other machines can reach it", result.stdout)

    def test_token_is_refused_without_stateless(self):
        """RESEMBL_SERVE_TOKEN gates the stateless server only.

        A database serve refuses it at startup, before the bind, rather than
        serving a corpus the token was meant to protect without it.
        """
        token = "k" * 40
        result = self.run_command(
            "serve --host 0.0.0.0 --port 0", extra_env={"RESEMBL_SERVE_TOKEN": token}
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("RESEMBL_SERVE_TOKEN applies to serve --stateless only", result.stderr)
        self.assertNotIn(token, result.stderr + result.stdout)
        self.assertNotIn("listening", result.stdout)

    def test_loopback_bind_does_not_warn(self):
        """The default loopback bind is the safe one, so it stays quiet."""
        result = self.run_serve("127.0.0.1")
        self.assertNotIn("unauthenticated", result.stdout)

    def test_port_out_of_range_is_a_usage_error(self):
        """A --port the find clients would not dial exits 2 before binding.

        ``bind()`` raises OverflowError for a port outside 0-65535, which is
        not an OSError: the command used to dump a rich traceback and exit 1.
        A privileged port (1-1023) is refused too: both find clients dial only
        1024-65535 (``resembl.paths.server_port_allowed``), so a server there
        would never be used.
        """
        for bad_port in ("-1", "1", "80", "1023", "65536", "99999"):
            result = self.run_command(f"serve --port {bad_port}")
            self.assertEqual(result.returncode, 2, (bad_port, result.stdout, result.stderr))
            self.assertIn("--port must be 0 or between 1024 and 65535", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertNotIn("Traceback", result.stdout)


class TestCLITagEdgeCases(BaseCLITest):
    """Edge-case tests for tag commands."""

    def test_tag_add_idempotent(self):
        """Adding the same tag twice should succeed both times (idempotent)."""
        with Session(self.engine) as session:
            from resembl.models import Snippet

            s = require_value(Snippet.get_by_name(session, "test_snippet"))
            checksum = s.checksum
        result1 = self.run_command(f"tag add {checksum} 'crypto'")
        self.assertEqual(result1.returncode, 0)
        result2 = self.run_command(f"tag add {checksum} 'crypto'")
        self.assertEqual(result2.returncode, 0)
        # Idempotent means one stored tag, not a second append.
        with Session(self.engine) as session:
            from resembl.models import Snippet

            stored = require_value(Snippet.get_by_name(session, "test_snippet"))
            self.assertEqual(stored.tag_list.count("crypto"), 1)


class TestCLIShowCommand(BaseCLITest):
    """Tests for the show command."""

    def test_show_by_checksum(self):
        """show should display snippet details."""
        with Session(self.engine) as session:
            from resembl.models import Snippet

            s = require_value(Snippet.get_by_name(session, "test_snippet"))
            checksum = s.checksum
        result = self.run_command(f"show {checksum}")
        self.assertEqual(result.returncode, 0)
        self.assertIn("test_snippet", result.stdout)

    def test_show_by_partial_checksum(self):
        """show should work with checksum prefix."""
        with Session(self.engine) as session:
            from resembl.models import Snippet

            s = require_value(Snippet.get_by_name(session, "test_snippet"))
            prefix = s.checksum[:8]
        result = self.run_command(f"show {prefix}")
        self.assertEqual(result.returncode, 0, result.stderr)
        # The prefix resolved to the snippet, not to an empty page.
        self.assertIn("test_snippet", result.stdout)
        self.assertIn("MOV EAX, 1", result.stdout)

    def test_show_nonexistent(self):
        """show with invalid checksum should fail."""
        result = self.run_command("show ffffffffffffffff")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No snippet found", result.stderr)

    def test_compare_corrupt_blob_heals_from_code(self):
        """compare on a corrupt fingerprint heals it from code, never a traceback.

        Stored blobs are never deserialized in non-packed formats; a corrupt
        one is recomputed from the snippet's own code (same self-healing
        semantics as ``find``), so the comparison still succeeds cleanly.
        """
        from sqlmodel import Session, text

        with Session(self.engine) as session:
            row = OrmSession.execute(session, text("SELECT checksum FROM snippet LIMIT 1")).one()
            checksum = row[0]
            OrmSession.execute(
                session,
                text("UPDATE snippet SET minhash = :m WHERE checksum = :c"),
                {"m": b"corrupt-blob", "c": checksum},
            )
            session.commit()

        result = self.run_command(f"compare {checksum} {checksum}")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("Traceback", result.stdout)


class TestImportJobs(BaseCLITest):
    """The adaptive default worker count for imports."""

    def test_default_jobs_scales_with_directory(self):
        # The import command derives its default from
        # core.adaptive_worker_count (one worker per ~100 files, capped at
        # the CPU count).
        from resembl.core import adaptive_worker_count as d

        self.assertEqual(d(0, 32), 1)
        self.assertEqual(d(50, 32), 1)  # small dirs: no pool spawn at all
        # The ``// 100`` boundary: the 100th item already earns a second
        # worker (``100 // 100 + 1 == 2``), so 99 is the last single-
        # worker size; pinning only 50 and 300 would let an off-by-one
        # to ``(n + 99) // 100`` pass undetected at both.
        self.assertEqual(d(99, 32), 1)
        self.assertEqual(d(100, 32), 2)
        self.assertEqual(d(199, 32), 2)
        self.assertEqual(d(200, 32), 3)
        self.assertEqual(d(300, 32), 4)
        self.assertEqual(d(1000, 32), 11)
        self.assertEqual(d(10000, 32), 32)  # large dirs: capped at CPU count
        self.assertEqual(d(10_000, 4), 4)

    def test_available_cpu_count_respects_affinity(self):
        """A pinned process caps workers at its affinity, not machine CPUs."""
        from resembl.core import adaptive_worker_count, available_cpu_count

        with (
            patch("resembl.core.os.process_cpu_count", return_value=2, create=True),
            patch("resembl.core.os.cpu_count", return_value=32),
        ):
            self.assertEqual(available_cpu_count(), 2)
            self.assertEqual(adaptive_worker_count(10000, available_cpu_count()), 2)

    def test_available_cpu_count_fallback_chain_caps_bands(self):
        """Indeterminable counts fall through; the band count never floors at 0.

        ``available_cpu_count`` sizes every worker band (import, reindex,
        corpus generation): a ``process_cpu_count()`` returning ``None``
        must fall through to the affinity mask rather than crash on
        ``int(None)`` or floor to one band, an affinity failure must
        fall through to ``cpu_count``, and a zero/None ``cpu_count``
        still floors at one band. Dropping any link re-expands a pinned
        process to machine CPUs (or zeroes its pool).
        """
        from resembl.core import available_cpu_count

        # None from process_cpu_count -> affinity mask wins over cpu_count.
        with (
            patch("resembl.core.os.process_cpu_count", return_value=None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1, 2}, create=True),
            patch("resembl.core.os.cpu_count", return_value=32),
        ):
            self.assertEqual(available_cpu_count(), 3)
        # Missing process_cpu_count -> affinity mask wins.
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value={0, 1}, create=True),
            patch("resembl.core.os.cpu_count", return_value=32),
        ):
            self.assertEqual(available_cpu_count(), 2)
        # Affinity raises -> cpu_count wins.
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch(
                "resembl.core.os.sched_getaffinity",
                side_effect=OSError("no affinity"),
                create=True,
            ),
            patch("resembl.core.os.cpu_count", return_value=9),
        ):
            self.assertEqual(available_cpu_count(), 9)
        # Empty affinity and zero cpu_count floor at one band, never zero.
        with (
            patch("resembl.core.os.process_cpu_count", None, create=True),
            patch("resembl.core.os.sched_getaffinity", return_value=set(), create=True),
            patch("resembl.core.os.cpu_count", return_value=0),
        ):
            self.assertEqual(available_cpu_count(), 1)

    def test_parallel_import_preserves_submission_order(self):
        """Pool results land in file order even when workers finish reversed.

        The pool and its ``wait`` are replaced so each round finishes exactly
        one pending file, the latest submitted: s5 completes first and s0
        last, every run. Rows must still be written in sorted-file order (the
        documented replay contract), which a consumer that yields each
        finished batch would break. Jobs are forced to 4 so the pool path runs.
        """
        from collections.abc import Callable, Collection
        from concurrent.futures import FIRST_COMPLETED, Future
        from typing import Self

        class _Pool:
            """Holds submitted work until ``wait_reversed`` finishes it."""

            def __init__(self) -> None:
                self.pending: list[
                    tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]]
                ] = []

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(
                self, fn: Callable[[tuple[str, int, int]], object], arg: tuple[str, int, int]
            ) -> Future:
                future: Future = Future()
                self.pending.append((future, fn, arg))
                return future

        pools: list[_Pool] = []
        finished: list[str] = []

        def make_pool(*_args: object, **_kwargs: object) -> _Pool:
            pools.append(_Pool())
            return pools[-1]

        def wait_reversed(
            futures: Collection[Future], return_when: str
        ) -> tuple[set[Future], set[Future]]:
            self.assertEqual(return_when, FIRST_COMPLETED)
            self.assertEqual(len(pools), 1)
            waiting = [entry for entry in pools[0].pending if entry[0] in futures]
            future, fn, arg = [entry for entry in waiting if not entry[0].done()][-1]
            future.set_result(fn(arg))
            finished.append(os.path.basename(arg[0]))
            done = {entry[0] for entry in waiting if entry[0].done()}
            return done, {entry[0] for entry in waiting} - done

        with tempfile.TemporaryDirectory() as import_dir:
            for i in range(6):
                with open(os.path.join(import_dir, f"s{i}.asm"), "w", encoding="utf-8") as f:
                    f.write(f"MOV EAX, {i}\nRET")

            with (
                patch("resembl.cli.ProcessPoolExecutor", make_pool),
                patch("resembl.cli.wait", wait_reversed),
            ):
                result = self.run_command(f"--format json import --force --jobs 4 {import_dir}")
            self.assertEqual(finished, [f"s{i}.asm" for i in reversed(range(6))])
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["num_imported"], 6)

            from sqlmodel import Session as _Session
            from sqlmodel import text as _text

            with _Session(self.engine) as session:
                rows = OrmSession.execute(
                    session, _text("SELECT names FROM snippet ORDER BY rowid")
                ).all()
            names = []
            for row in rows:
                first = json.loads(row[0])[0]
                if first != "test_snippet":
                    names.append(first)
            self.assertEqual(names, [f"s{i}" for i in range(6)])

    def test_parallel_import_matches_sequential_import_byte_for_byte(self):
        """The pooled import stores exactly what the sequential import stores.

        ``import --jobs N`` splits file preparation across a process pool
        and applies the results in submission order; the replay contract
        is that the resulting database is byte-identical to the one the
        one-process path writes.  Name order alone (the reversed-completion
        test above) passes even if a worker computed a different
        fingerprint per file, so compare every stored row -- checksum,
        names, code and MinHash bytes, in row order -- between a
        ``--jobs 1`` run and a ``--jobs 4`` run over an odd count (5 files:
        a short final submission window), into two scratch databases.

        The pool is the in-process fake the sibling test uses: it runs the
        real ``_import_prepare_file`` worker for every submission, so the
        fingerprints compared are the production ones, while a machine
        whose ``/dev/shm`` refuses named semaphores (a sandbox, some
        containers) never has to spawn a process to run this test.  The
        fake records every submission, so the test cannot pass by falling
        back to the sequential path: it requires all five files submitted.
        """
        from collections.abc import Callable
        from concurrent.futures import Future
        from typing import Self

        from sqlmodel import Session as _Session
        from sqlmodel import create_engine as _create_engine
        from sqlmodel import text as _text

        class _RecordingPool:
            """Runs each submitted worker inline and records the submission."""

            def __init__(self) -> None:
                self.submitted: list[tuple[str, int, int]] = []

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(
                self, fn: Callable[[tuple[str, int, int]], object], arg: tuple[str, int, int]
            ) -> Future:
                self.submitted.append(arg)
                future: Future = Future()
                future.set_result(fn(arg))
                return future

        pools: list[_RecordingPool] = []

        def make_pool(*_args: object, **_kwargs: object) -> _RecordingPool:
            pools.append(_RecordingPool())
            return pools[-1]

        def snapshot(db_path):
            engine = _create_engine(f"sqlite:///{db_path}")
            try:
                with _Session(engine) as session:
                    rows = OrmSession.execute(
                        session,
                        _text("SELECT checksum, names, code, minhash FROM snippet ORDER BY rowid"),
                    ).all()
            finally:
                engine.dispose()
            return [(r[0], r[1], r[2], bytes(r[3])) for r in rows]

        with tempfile.TemporaryDirectory() as import_dir:
            for i in range(5):
                with open(os.path.join(import_dir, f"s{i}.asm"), "w", encoding="utf-8") as f:
                    f.write(f"MOV EAX, {i}\nPUSH EBX\nRET\n")

            work_dir = os.path.dirname(self.db_name)
            seq_db = os.path.join(work_dir, "seq.db")
            result_seq = self.run_command(
                f"--format json import --force --jobs 1 {import_dir}",
                extra_env={"DATABASE_URL": f"sqlite:///{seq_db}"},
            )
            self.assertEqual(result_seq.returncode, 0, result_seq.stderr)
            self.assertEqual(json.loads(result_seq.stdout)["num_imported"], 5)
            expected = snapshot(seq_db)
            self.assertEqual(len(expected), 5)

            par_db = os.path.join(work_dir, "par.db")
            with patch("resembl.cli.ProcessPoolExecutor", make_pool):
                result_par = self.run_command(
                    f"--format json import --force --jobs 4 {import_dir}",
                    extra_env={"DATABASE_URL": f"sqlite:///{par_db}"},
                )
            self.assertEqual(result_par.returncode, 0, result_par.stderr)
            self.assertEqual(json.loads(result_par.stdout)["num_imported"], 5)
            self.assertEqual(len(pools), 1)
            self.assertEqual(len(pools[0].submitted), 5)
            self.assertEqual(snapshot(par_db), expected)

    def test_parallel_import_window_refill_matches_sequential_bytes(self):
        """In-flight window refills keep every job once, in order, byte-equal.

        The pool above never crosses the in-flight submission window
        (``max(jobs * 4, 16)``), so ``_submit_next`` only ran during the
        initial fill: a refill that skipped a file, submitted one twice,
        or let a late completion overtake an earlier slot would pass both
        sibling tests.  21 files at ``--jobs 4`` force refills.  The fake
        pool finishes the latest pending future first on every ``wait``
        (reversed completion inside each window, including refilled
        windows) and records submissions, so the test fails if the
        pooled path fell back to sequential, if any file was submitted
        other than exactly once, or if stored rows differ from the
        one-thread ``--jobs 1`` bytes.
        """
        from collections.abc import Callable, Collection
        from concurrent.futures import FIRST_COMPLETED, Future
        from typing import Self

        from sqlmodel import Session as _Session
        from sqlmodel import create_engine as _create_engine
        from sqlmodel import text as _text

        num_files = 21

        class _ReversedWindowPool:
            """Holds work pending; ``wait`` finishes the latest pending first."""

            def __init__(self) -> None:
                self.pending: list[
                    tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]]
                ] = []
                self.submitted: list[tuple[str, int, int]] = []

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(
                self, fn: Callable[[tuple[str, int, int]], object], arg: tuple[str, int, int]
            ) -> Future:
                future: Future = Future()
                self.pending.append((future, fn, arg))
                self.submitted.append(arg)
                return future

        pools: list[_ReversedWindowPool] = []
        finished: list[str] = []

        def make_pool(*_args: object, **_kwargs: object) -> _ReversedWindowPool:
            pools.append(_ReversedWindowPool())
            return pools[-1]

        def wait_latest(
            futures: Collection[Future], return_when: str
        ) -> tuple[set[Future], set[Future]]:
            self.assertEqual(return_when, FIRST_COMPLETED)
            self.assertEqual(len(pools), 1)
            waiting = [entry for entry in pools[0].pending if entry[0] in futures]
            future, fn, arg = [entry for entry in waiting if not entry[0].done()][-1]
            future.set_result(fn(arg))
            finished.append(os.path.basename(arg[0]))
            done = {entry[0] for entry in waiting if entry[0].done()}
            return done, {entry[0] for entry in waiting} - done

        def snapshot(db_path):
            engine = _create_engine(f"sqlite:///{db_path}")
            try:
                with _Session(engine) as session:
                    rows = OrmSession.execute(
                        session,
                        _text("SELECT checksum, names, code, minhash FROM snippet ORDER BY rowid"),
                    ).all()
            finally:
                engine.dispose()
            return [(r[0], r[1], r[2], bytes(r[3])) for r in rows]

        with tempfile.TemporaryDirectory() as import_dir:
            for i in range(num_files):
                with open(os.path.join(import_dir, f"s{i:02d}.asm"), "w", encoding="utf-8") as f:
                    f.write(f"MOV EAX, {i}\nPUSH EBX\nRET\n")

            work_dir = os.path.dirname(self.db_name)
            seq_db = os.path.join(work_dir, "seq-window.db")
            result_seq = self.run_command(
                f"--format json import --force --jobs 1 {import_dir}",
                extra_env={"DATABASE_URL": f"sqlite:///{seq_db}"},
            )
            self.assertEqual(result_seq.returncode, 0, result_seq.stderr)
            self.assertEqual(json.loads(result_seq.stdout)["num_imported"], num_files)
            expected = snapshot(seq_db)
            self.assertEqual(len(expected), num_files)

            par_db = os.path.join(work_dir, "par-window.db")
            with (
                patch("resembl.cli.ProcessPoolExecutor", make_pool),
                patch("resembl.cli.wait", wait_latest),
            ):
                result_par = self.run_command(
                    f"--format json import --force --jobs 4 {import_dir}",
                    extra_env={"DATABASE_URL": f"sqlite:///{par_db}"},
                )
            self.assertEqual(result_par.returncode, 0, result_par.stderr)
            self.assertEqual(json.loads(result_par.stdout)["num_imported"], num_files)
            self.assertEqual(len(pools), 1)
            # Every job exactly once: no skipped or duplicated submission
            # across the initial fill and the window refills.
            submitted_names = [os.path.basename(arg[0]) for arg in pools[0].submitted]
            self.assertEqual(submitted_names, [f"s{i:02d}.asm" for i in range(num_files)])
            self.assertEqual(len(finished), num_files)
            self.assertEqual(snapshot(par_db), expected)

    def test_parallel_import_window_refill_alias_merge_matches_sequential(self):
        """A duplicate straddling the refill window aliases in order, byte-equal.

        The refill pin above uses distinct bodies, so every file is its
        own row: a consumer that applied completions instead of the
        ready prefix would still be caught by row order there, but the
        alias merge itself is not exercised -- a duplicate pair
        straddling the in-flight window (``max(jobs*4, 16)`` == 16 at
        ``--jobs 4``) merges names onto the first row, and a
        completion-order consumer would flip or drop that merge while
        distinct-body rows stay byte-equal in count.  File 16 twins
        file 0 (same normalized tokens, comment padding), so
        ``snippet_add_batch`` must alias ``s16`` onto ``s00``'s row in
        that order, and the pooled bytes must equal the ``--jobs 1``
        bytes with every job submitted exactly once.
        """
        from collections.abc import Callable, Collection
        from concurrent.futures import FIRST_COMPLETED, Future
        from typing import Self

        from sqlmodel import Session as _Session
        from sqlmodel import create_engine as _create_engine
        from sqlmodel import text as _text

        num_files = 21

        class _ReversedWindowPool:
            """Holds work pending; ``wait`` finishes the latest pending first."""

            def __init__(self) -> None:
                self.pending: list[
                    tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]]
                ] = []
                self.submitted: list[tuple[str, int, int]] = []

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(
                self, fn: Callable[[tuple[str, int, int]], object], arg: tuple[str, int, int]
            ) -> Future:
                future: Future = Future()
                self.pending.append((future, fn, arg))
                self.submitted.append(arg)
                return future

        pools: list[_ReversedWindowPool] = []
        finished: list[str] = []

        def make_pool(*_args: object, **_kwargs: object) -> _ReversedWindowPool:
            pools.append(_ReversedWindowPool())
            return pools[-1]

        def wait_latest(
            futures: Collection[Future], return_when: str
        ) -> tuple[set[Future], set[Future]]:
            self.assertEqual(return_when, FIRST_COMPLETED)
            self.assertEqual(len(pools), 1)
            waiting = [entry for entry in pools[0].pending if entry[0] in futures]
            future, fn, arg = [entry for entry in waiting if not entry[0].done()][-1]
            future.set_result(fn(arg))
            finished.append(os.path.basename(arg[0]))
            done = {entry[0] for entry in waiting if entry[0].done()}
            return done, {entry[0] for entry in waiting} - done

        def snapshot(db_path):
            engine = _create_engine(f"sqlite:///{db_path}")
            try:
                with _Session(engine) as session:
                    rows = OrmSession.execute(
                        session,
                        _text("SELECT checksum, names, code, minhash FROM snippet ORDER BY rowid"),
                    ).all()
            finally:
                engine.dispose()
            return [(r[0], tuple(json.loads(r[1])), r[2], bytes(r[3])) for r in rows]

        with tempfile.TemporaryDirectory() as import_dir:
            bodies = [
                f"MOV EAX, {i}\nPUSH EBX\nADD EAX, EBX\nMOV ECX, {i % 5}\nRET\n"
                for i in range(num_files)
            ]
            bodies[0] = "MOV EAX, 700001\nPUSH EBX\nADD EAX, 1\nRET\n"
            # File 16 twins file 0: same normalized tokens (comment
            # padding), so it aliases onto file 0's row.  Index 16 is
            # past the initial 16-wide window, so the twin is submitted
            # only on a refill.
            bodies[16] = bodies[0] + "; pad\n" * 64
            paths: list[str] = []
            for index, body in enumerate(bodies):
                path = os.path.join(import_dir, f"s{index:02d}.asm")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(body)
                paths.append(path)
            # Non-vacuity: distinct checksums except the twin pair, or a
            # dropped/duplicated job could hide behind a collapsed corpus.
            from resembl.cli import _import_prepare_file

            prepared = [_import_prepare_file((path, 3, 128)) for path in paths]
            self.assertTrue(all(item is not None for item in prepared))
            checksums = [item[0] for item in prepared if item is not None]
            self.assertEqual(checksums[16], checksums[0])
            self.assertEqual(len(set(checksums)), num_files - 1)

            work_dir = os.path.dirname(self.db_name)
            seq_db = os.path.join(work_dir, "seq-alias.db")
            result_seq = self.run_command(
                f"--format json import --force --jobs 1 {import_dir}",
                extra_env={"DATABASE_URL": f"sqlite:///{seq_db}"},
            )
            self.assertEqual(result_seq.returncode, 0, result_seq.stderr)
            self.assertEqual(json.loads(result_seq.stdout)["num_imported"], num_files - 1)
            expected = snapshot(seq_db)
            self.assertEqual(len(expected), num_files - 1)

            par_db = os.path.join(work_dir, "par-alias.db")
            with (
                patch("resembl.cli.ProcessPoolExecutor", make_pool),
                patch("resembl.cli.wait", wait_latest),
            ):
                result_par = self.run_command(
                    f"--format json import --force --jobs 4 {import_dir}",
                    extra_env={"DATABASE_URL": f"sqlite:///{par_db}"},
                )
            self.assertEqual(result_par.returncode, 0, result_par.stderr)
            self.assertEqual(json.loads(result_par.stdout)["num_imported"], num_files - 1)
            self.assertEqual(len(pools), 1)
            submitted_names = [os.path.basename(arg[0]) for arg in pools[0].submitted]
            self.assertEqual(submitted_names, [f"s{i:02d}.asm" for i in range(num_files)])
            self.assertEqual(len(finished), num_files)
            self.assertNotEqual(finished, [f"s{i:02d}.asm" for i in range(num_files)])
            stored = snapshot(par_db)
            self.assertEqual(stored, expected)
            twin_names = next(names for _c, names, _code, _mh in stored if "s00" in names)
            self.assertEqual(twin_names, ("s00", "s16"))

    def test_parallel_import_broken_pool_redo_matches_sequential_bytes(self):
        """A dead pool's in-process redo stores the one-thread bytes exactly.

        ``import --jobs N`` catches a pool failure, warns, and redoes
        every file sequentially (``prepare_sequential``): the redo is a
        second execution of the banded work, so its stored rows ---
        checksum, names, code and MinHash bytes, in row order --- must
        equal the ``--jobs 1`` run byte-for-byte.  The sibling pooled
        tests prove the pool path itself; the existing main/cli tests
        prove the fallback is *absent* on spawn-capable hosts.  Neither
        pins the redo's bytes: a redo that double-prepared, dropped
        the short tail, or wrote rows in completion order passes a
        count-only check.
        """
        from sqlmodel import Session as _Session
        from sqlmodel import create_engine as _create_engine
        from sqlmodel import text as _text

        def snapshot(db_path):
            engine = _create_engine(f"sqlite:///{db_path}")
            try:
                with _Session(engine) as session:
                    rows = OrmSession.execute(
                        session,
                        _text("SELECT checksum, names, code, minhash FROM snippet ORDER BY rowid"),
                    ).all()
            finally:
                engine.dispose()
            return [(r[0], r[1], r[2], bytes(r[3])) for r in rows]

        with tempfile.TemporaryDirectory() as import_dir:
            for i in range(5):
                with open(os.path.join(import_dir, f"s{i}.asm"), "w", encoding="utf-8") as f:
                    f.write(f"MOV EAX, {i}\nPUSH EBX\nRET\n")

            work_dir = os.path.dirname(self.db_name)
            seq_db = os.path.join(work_dir, "seq-redo.db")
            result_seq = self.run_command(
                f"--format json import --force --jobs 1 {import_dir}",
                extra_env={"DATABASE_URL": f"sqlite:///{seq_db}"},
            )
            self.assertEqual(result_seq.returncode, 0, result_seq.stderr)
            self.assertEqual(json.loads(result_seq.stdout)["num_imported"], 5)
            expected = snapshot(seq_db)
            self.assertEqual(len(expected), 5)

            redo_db = os.path.join(work_dir, "redo.db")
            with patch(
                "resembl.cli.ProcessPoolExecutor",
                side_effect=OSError("planted: pool unavailable"),
            ):
                result_redo = self.run_command(
                    f"--format json import --force --jobs 4 {import_dir}",
                    extra_env={"DATABASE_URL": f"sqlite:///{redo_db}"},
                )
            self.assertEqual(result_redo.returncode, 0, result_redo.stderr)
            self.assertEqual(json.loads(result_redo.stdout)["num_imported"], 5)
            self.assertIn("Parallel import preparation failed", result_redo.stderr)
            self.assertEqual(snapshot(redo_db), expected)

    def test_parallel_import_fewer_rows_than_bands_matches_sequential_bytes(self):
        """Fewer files than workers still lands the sequential bytes once each.

        Every sibling pooled pin uses at least as many files as workers
        (5@4, 6@4, 21@4), so the banded consumer's short shapes are
        unpinned: a window sized ``min(window, len(file_paths))`` that
        over-submits, an idle-band path that waits on a future nobody
        submitted, or a ready-prefix scan that reads past the queued
        futures would pass those pins while hanging or dropping the
        tail of a 2-file import at ``--jobs 8``. The replay contract is
        the same byte-exact one as the sibling: stored rows equal the
        ``--jobs 1`` bytes, the recording pool proves the banded path
        ran (every file submitted exactly once, in order -- a silent
        sequential fallback would compare the one-thread code with
        itself), and the shapes cross one file at four workers too.
        """
        from collections.abc import Callable
        from concurrent.futures import Future
        from typing import Self

        from sqlmodel import Session as _Session
        from sqlmodel import create_engine as _create_engine
        from sqlmodel import text as _text

        class _RecordingPool:
            """Runs each submitted worker inline and records the submission."""

            def __init__(self) -> None:
                self.submitted: list[tuple[str, int, int]] = []

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def submit(
                self, fn: Callable[[tuple[str, int, int]], object], arg: tuple[str, int, int]
            ) -> Future:
                self.submitted.append(arg)
                future: Future = Future()
                future.set_result(fn(arg))
                return future

        def snapshot(db_path):
            engine = _create_engine(f"sqlite:///{db_path}")
            try:
                with _Session(engine) as session:
                    rows = OrmSession.execute(
                        session,
                        _text("SELECT checksum, names, code, minhash FROM snippet ORDER BY rowid"),
                    ).all()
            finally:
                engine.dispose()
            return [(r[0], r[1], r[2], bytes(r[3])) for r in rows]

        pools: list[_RecordingPool] = []

        def make_pool(*_args: object, **_kwargs: object) -> _RecordingPool:
            pools.append(_RecordingPool())
            return pools[-1]

        for num_files, jobs in ((2, 8), (1, 4)):
            with self.subTest(num_files=num_files, jobs=jobs):
                pools.clear()

                with tempfile.TemporaryDirectory() as import_dir:
                    for i in range(num_files):
                        path = os.path.join(import_dir, f"s{i}.asm")
                        with open(path, "w", encoding="utf-8") as f:
                            f.write(f"MOV EAX, {i}\nPUSH EBX\nRET\n")

                    work_dir = os.path.dirname(self.db_name)
                    seq_db = os.path.join(work_dir, f"seq-fewer{num_files}.db")
                    result_seq = self.run_command(
                        f"--format json import --force --jobs 1 {import_dir}",
                        extra_env={"DATABASE_URL": f"sqlite:///{seq_db}"},
                    )
                    self.assertEqual(result_seq.returncode, 0, result_seq.stderr)
                    self.assertEqual(json.loads(result_seq.stdout)["num_imported"], num_files)
                    expected = snapshot(seq_db)
                    self.assertEqual(len(expected), num_files)

                    par_db = os.path.join(work_dir, f"par-fewer{num_files}.db")
                    with patch("resembl.cli.ProcessPoolExecutor", make_pool):
                        result_par = self.run_command(
                            f"--format json import --force --jobs {jobs} {import_dir}",
                            extra_env={"DATABASE_URL": f"sqlite:///{par_db}"},
                        )
                    self.assertEqual(result_par.returncode, 0, result_par.stderr)
                    self.assertEqual(json.loads(result_par.stdout)["num_imported"], num_files)
                    self.assertEqual(len(pools), 1)
                    self.assertEqual(
                        [os.path.basename(arg[0]) for arg in pools[0].submitted],
                        [f"s{i}.asm" for i in range(num_files)],
                    )
                    self.assertEqual(snapshot(par_db), expected)


class TestCLIServeLifecycle(BaseCLITest):
    """End-to-end: a real ``resembl serve`` subprocess answers warm finds.

    Unlike the in-process server tests, these exercise the actual CLI
    entry points: ``resembl serve`` starts, writes its port file, ``find``
    and ``find-batch`` route through the thin client, and the stop signal a
    service manager sends on this platform — SIGTERM, or CTRL_BREAK_EVENT on
    Windows, which has no SIGTERM — shuts the process down cleanly.
    """

    def run_command(self, command, input_data=None, extra_env=None):
        """Keep the thin client's process boundary in the server lifecycle tests."""
        return self.run_process(command, input_data, extra_env)

    def _serve_env(self, cache_dir):
        return {
            **os.environ,
            "PYTHONPATH": REPO_ROOT,
            "DATABASE_URL": f"sqlite:///{self.db_name}",
            "RESEMBL_CACHE_DIR": cache_dir,
        }

    def _start_serve(self, cache_dir):
        # DEVNULL, not PIPE: nothing here reads the child's streams --
        # ``_wait_for_port_file`` reports a dead serve by exit code --
        # and an undrained PIPE deadlocks a chatty serve: once the
        # ~64 KiB pipe buffer fills (slow-request warnings go to
        # stderr), the child blocks in write(2) forever while this
        # parent blocks in ``wait`` -- the stop signal is never even
        # sent.  ``benchmarks/benchmark_scale.py`` keeps serve stderr
        # on a tempfile for the same reason.  The pipes also stayed
        # open after ``wait`` (only GC closed the fds).
        return subprocess.Popen(
            [sys.executable, "-m", "resembl.cli", "serve"],
            env=self._serve_env(cache_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            **serve_stop_flags(),
        )

    def _wait_for_port_file(self, port_file, timeout=30, proc=None):
        """Block until the serve process writes its port file.

        Polls on a monotonic deadline.  If *proc* is given, a process that
        exits before writing the file fails immediately with its exit
        code, instead of burning the whole budget and reporting a plain
        timeout: the verdict must say the serve never advertised, not
        that it was merely slow.
        """
        import math
        import time

        from resembl.paths import server_port_allowed

        # A NaN/inf/negative budget must fail closed here, not poll
        # forever (inf) or expire instantly with a misleading verdict
        # (NaN compares false against every monotonic read). Compare
        # before converting: bool is an int subclass, and
        # ``math.isfinite`` on a huge int (10**400) raises
        # OverflowError instead of the promised AssertionError shape.
        # ``repr`` on an int past CPython's 4300-digit conversion limit
        # raises a bare ``ValueError`` instead of that shape
        # (``timeout=-(10**5000)``), so a huge int is named by bit
        # length, as in ``benchmarks.benchmark._named_number``.
        def _named(value):
            if isinstance(value, int) and not isinstance(value, bool) and value.bit_length() > 64:
                return f"<{value.bit_length()}-bit int>"
            return repr(value)

        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise AssertionError(f"port-file wait timeout must be a number, got {_named(timeout)}")
        if timeout < 0:
            raise AssertionError(
                f"port-file wait timeout must be finite and non-negative, got {_named(timeout)}"
            )
        if isinstance(timeout, float) and (math.isnan(timeout) or math.isinf(timeout)):
            raise AssertionError(
                f"port-file wait timeout must be finite and non-negative, got {_named(timeout)}"
            )
        # Cap like lock_probe._valid_timeout: a huge finite int/float
        # overflows ``monotonic() + timeout`` (and the ``:g`` verdict).
        timeout = min(timeout, 86_400.0)
        deadline = time.monotonic() + timeout
        poll_interval = 0.05
        while time.monotonic() < deadline:
            try:
                with open(port_file, encoding="utf-8") as f:
                    # Bounded read, as in benchmarks/benchmark_scale.py:
                    # a valid port file is short, so an oversized planted
                    # file must not cost a full read+strip per poll.
                    port = f.read(64).strip()
                # ASCII digits only: ``str.isdigit`` also admits
                # superscripts (``int('²³')`` raises ValueError, which
                # escaped this loop instead of polling on) and
                # non-ASCII decimal spellings the ASCII port file a
                # serve writes can never contain.
                # Length first: a port is at most 5 digits (65535), so a
                # longer digit run can never be an allowed port -- and
                # ``int()`` on a >4300-digit run raises ValueError
                # instead of polling. Leading zeros on a short run
                # still parse as before.
                digits = port.lstrip("0") or "0"
                if port.isascii() and port.isdigit() and len(digits) <= 5:
                    advertised = int(digits)
                    # ``isdigit`` alone admits ``0`` and any value past
                    # 65535 (``99999`` parses fine); a stale/planted port
                    # file naming one is not a live serve, and returning
                    # it would let the caller assert ``> 0`` over a port
                    # no client may dial. Keep polling until the budget
                    # expires, as the production client loop does.
                    if server_port_allowed(advertised):
                        return advertised
            except OSError, UnicodeDecodeError:
                # Undecodable bytes are never a port file serve wrote
                # (ASCII digits only): keep polling to the budget
                # verdict instead of escaping as a bare codec error.
                pass
            if proc is not None and proc.poll() is not None:
                raise AssertionError(
                    f"serve exited with {proc.returncode} before writing {port_file}"
                )
            # Doubling poll (0.05s up to 0.5s), as in benchmark_scale:
            # the file appears within the first second in practice, so
            # this adds at most ~25ms mean latency while spending ~10x
            # fewer syscalls when startup stalls to the full budget.
            time.sleep(poll_interval)
            poll_interval = min(poll_interval * 2, 0.5)
        raise AssertionError(f"serve did not write {port_file} within {timeout:g}s")

    def test_start_serve_does_not_deadlock_on_child_output(self):
        """A serve that floods its streams must still shut down.

        The shape is pinned with a stand-in child: the old
        ``_start_serve`` wired stdout/stderr to PIPEs nobody drained,
        so a serve emitting more than the pipe buffer (slow-request
        warnings on stderr) blocked in write(2) while the parent
        blocked in ``wait`` -- and ``process_stop`` was never reached.
        Flood-then-sleep proves the parent's stop/wait path completes:
        under PIPEs this child never exits and the ``fail`` fires.
        The config assertion below is what pins ``_start_serve``: the
        stand-in proves the shape, the ``assertIs`` proves the helper
        still wires it.
        """
        started = self._start_serve(tempfile.mkdtemp())
        try:
            self.assertIs(started.stdout, None, "_start_serve must not PIPE stdout")
            self.assertIs(started.stderr, None, "_start_serve must not PIPE stderr")
            process_stop(started)
            try:
                started.wait(timeout=15)
            except subprocess.TimeoutExpired:
                started.kill()
                started.wait(timeout=5)
                self.fail("serve did not exit after the stop request")
        finally:
            # Reap on every path: a failed assertion above (or a
            # kill-wait that itself times out) otherwise left this
            # serve running past the test, holding its port file and
            # database while later tests ran.
            if started.poll() is None:
                started.kill()
                started.wait(timeout=5)
        proc = subprocess.Popen(
            [
                sys.executable,
                "-c",
                (
                    "import sys, time;"
                    "sys.stdout.write('x' * 200000); sys.stdout.flush();"
                    "sys.stderr.write('y' * 200000); sys.stderr.flush();"
                    "time.sleep(30)"
                ),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            **serve_stop_flags(),
        )
        try:
            # Give the flood time to fill any pipe buffer, then ask
            # the child to stop exactly as the serve tests do.
            import time

            time.sleep(1)
            process_stop(proc)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.fail("flooding child did not exit after the stop request")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

    def test_wait_for_port_file_oversized_digits_poll_to_timeout(self):
        """A >4300-digit port file polls to the verdict, never crashes.

        ``int()`` refuses digit runs past ``sys.get_int_max_str_digits``
        (4300) with ``ValueError``; the helper caught only ``OSError``,
        so a planted 5000-digit file escaped as a bare ValueError
        instead of the timeout AssertionError every other
        unpublished/out-of-range spelling gets. A port is at most
        5 digits, so the overlong run is never parsed at all.
        """
        with tempfile.TemporaryDirectory() as cache_dir:
            port_file = os.path.join(cache_dir, "server_x.port")
            with open(port_file, "w", encoding="utf-8") as f:
                f.write("9" * 5000)
            with self.assertRaisesRegex(AssertionError, "did not write"):
                self._wait_for_port_file(port_file, timeout=1)
            # A short leading-zero spelling still parses to its port.
            with open(port_file, "wb") as f:
                f.write(b"\xff\xfe1024")
            with self.assertRaisesRegex(AssertionError, "did not write"):
                self._wait_for_port_file(port_file, timeout=1)
            with open(port_file, "w", encoding="utf-8") as f:
                f.write("0001024")
            self.assertEqual(self._wait_for_port_file(port_file, timeout=1), 1024)
            # A huge-int budget refuses by name without spelling the
            # int: ``{timeout!r}`` past the 4300-digit conversion limit
            # raised a bare ``ValueError`` instead of this verdict.
            with self.assertRaisesRegex(
                AssertionError, "port-file wait timeout must be finite and non-negative"
            ):
                self._wait_for_port_file(port_file, timeout=-(10**5000))

    def test_lock_probe_huge_timeout_ints_refuse_by_name(self):
        """Huge timeout ints name their refusal, never leak ValueError.

        ``_valid_timeout(-(10**5000))`` formatted the value with
        ``{timeout!r}``, which raises ``ValueError`` past the
        4300-digit string limit -- masking the AssertionError the
        guard exists to give. The positive huge int still caps at
        one day, and a co-signature huge ``threads`` count in
        ``ReachedLock`` refuses the same way.
        """
        import threading

        from tests.lock_probe import ReachedLock, _valid_timeout

        with self.assertRaisesRegex(AssertionError, "huge negative int"):
            _valid_timeout(-(10**5000))
        self.assertEqual(_valid_timeout(10**5000), 86_400.0)
        self.assertEqual(_valid_timeout(5), 5)
        with self.assertRaisesRegex(AssertionError, "huge int"):
            ReachedLock(threading.Lock(), threads=-(10**5000))

    def test_serve_subprocess_answers_find_and_shuts_down(self):
        import hashlib

        db_url = f"sqlite:///{self.db_name}"
        with tempfile.TemporaryDirectory() as cache_dir:
            # Replicate server_port_path() against the temp cache dir.
            digest = hashlib.sha256(db_url.encode("utf-8")).hexdigest()[:12]
            port_file = os.path.join(cache_dir, f"server_{digest}.port")
            proc = self._start_serve(cache_dir)
            try:
                port = self._wait_for_port_file(port_file, proc=proc)
                self.assertGreater(port, 0)

                # A find subprocess routes through the running server.
                result = self.run_command(
                    "--format json find --query 'MOV EAX, 1'",
                    extra_env={"RESEMBL_CACHE_DIR": cache_dir},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(result.stdout)
                self.assertGreater(payload["lsh_candidates"], 0)
                self.assertTrue(any("test_snippet" in m["names"] for m in payload["matches"]))

                # A repeat find hits the server's version-guarded result cache.
                result2 = self.run_command(
                    "--format json find --query 'MOV EAX, 1'",
                    extra_env={"RESEMBL_CACHE_DIR": cache_dir},
                )
                self.assertEqual(result2.returncode, 0, result2.stderr)
                self.assertEqual(
                    json.loads(result2.stdout)["lsh_candidates"],
                    payload["lsh_candidates"],
                )

                # find-batch also routes through the server, one round trip.
                _fd, queries_file = tempfile.mkstemp(suffix=".txt")
                os.close(_fd)
                with open(queries_file, "w", encoding="utf-8") as f:
                    f.write("MOV EAX, 1\nMOV EAX, 2\n")
                try:
                    batch = self.run_command(
                        f"--format json find-batch --file {queries_file}",
                        extra_env={"RESEMBL_CACHE_DIR": cache_dir},
                    )
                finally:
                    if os.path.exists(queries_file):
                        os.remove(queries_file)
                self.assertEqual(batch.returncode, 0, batch.stderr)
                batch_payload = json.loads(batch.stdout)
                self.assertEqual(len(batch_payload["items"]), 2)
            finally:
                # The stop signal a service manager sends must shut the process
                # down cleanly and remove the port file.
                process_stop(proc)
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        # Still running after SIGKILL: the poll()
                        # reap below retries instead of escaping
                        # with the child alive past the test.
                        pass
                    else:
                        self.fail("serve did not exit after the stop signal")
                # Unkillable-after-SIGKILL (uninterruptible sleep)
                # still gets its kill+wait here; poll() keeps the
                # normal path from signalling a reaped child.
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
            self.assertFalse(os.path.exists(port_file), "stale port file left behind")

    def test_second_serve_refuses_to_double_start(self):
        """Starting serve twice for the same DB fails cleanly instead of orphaning."""
        import hashlib

        db_url = f"sqlite:///{self.db_name}"
        with tempfile.TemporaryDirectory() as cache_dir:
            digest = hashlib.sha256(db_url.encode("utf-8")).hexdigest()[:12]
            port_file = os.path.join(cache_dir, f"server_{digest}.port")
            first = self._start_serve(cache_dir)
            try:
                self._wait_for_port_file(port_file, proc=first)
                # Second serve must refuse (already running) with a clean error.
                second = subprocess.run(
                    [sys.executable, "-m", "resembl.cli", "serve"],
                    env=self._serve_env(cache_dir),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=30,
                    check=False,
                )
                self.assertNotEqual(second.returncode, 0)
                self.assertIn("already running", second.stderr)
            finally:
                process_stop(first)
                try:
                    first.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    first.kill()
                    try:
                        first.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                    else:
                        self.fail("first serve did not exit after the stop signal")
                if first.poll() is None:
                    first.kill()
                    first.wait(timeout=5)
            self.assertFalse(os.path.exists(port_file))

    def test_serve_port_in_use_fails_cleanly(self):
        """serve --port N on an occupied port errors cleanly, not with a traceback."""
        import socket

        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        occupied = blocker.getsockname()[1]
        try:
            with tempfile.TemporaryDirectory() as cache_dir:
                result = subprocess.run(
                    [sys.executable, "-m", "resembl.cli", "serve", "--port", str(occupied)],
                    env=self._serve_env(cache_dir),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=30,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("could not bind", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        finally:
            blocker.close()


class TestServerFallback(unittest.TestCase):
    """The thin-client fallback must not orphan a slow-but-live server."""

    @staticmethod
    def _opener_with(open_side_effect: Any) -> Any:
        """Return a fake OpenerDirector whose open() has the given behavior."""
        from unittest.mock import MagicMock

        opener = MagicMock()
        opener.open.side_effect = open_side_effect
        return opener

    def setUp(self):
        import hashlib

        from sqlmodel import Session, SQLModel, create_engine

        import resembl.cli as cli

        self._cache = tempfile.TemporaryDirectory()
        self.addCleanup(self._cache.cleanup)
        _fd, self._db = tempfile.mkstemp(suffix=".db")
        os.close(_fd)
        self.addCleanup(lambda: os.path.exists(self._db) and os.remove(self._db))
        engine = create_engine(f"sqlite:///{self._db}")
        SQLModel.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        self._session = Session(engine)
        self.addCleanup(self._session.close)
        # cli.state is process-global shared state: save whatever
        # session was there (State.session is a bare annotation with
        # no default, so absence is a real prior state) and restore
        # it on cleanup, instead of leaking this test's by-then-closed
        # session into every later test that drives the CLI directly.
        self._prior_session = getattr(cli.state, "session", None)
        cli.state.session = self._session

        def _restore_session() -> None:
            if self._prior_session is None:
                cli.state.__dict__.pop("session", None)
            else:
                cli.state.session = self._prior_session

        self.addCleanup(_restore_session)

        digest = hashlib.sha256(str(engine.url).encode("utf-8")).hexdigest()[:12]
        self.port_file = os.path.join(self._cache.name, f"server_{digest}.port")
        with open(self.port_file, "w", encoding="utf-8") as f:
            f.write("12345")
        self._env = patch.dict(os.environ, {"RESEMBL_CACHE_DIR": self._cache.name})
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_timeout_keeps_port_file(self):
        """A slow-but-live server keeps its port file (no orphaning)."""
        import urllib.error
        from unittest.mock import patch

        import resembl.cli as cli

        with patch(
            "urllib.request.build_opener",
            return_value=self._opener_with(urllib.error.URLError(TimeoutError("server busy"))),
        ):
            result = cli._find_via_server("MOV EAX, 1", 5, 0.5, True, 3)
        self.assertIsNone(result)
        self.assertTrue(os.path.exists(self.port_file), "port file must survive a timeout")

    def test_reset_keeps_port_file(self):
        """A connection reset against a live server keeps it discoverable.

        Concurrent load surfaces connection churn as RST; deleting the port
        file on a reset would orphan the healthy warm server for every other
        find client until it restarts.
        """
        import urllib.error
        from unittest.mock import patch

        import resembl.cli as cli

        with patch(
            "urllib.request.build_opener",
            return_value=self._opener_with(
                urllib.error.URLError(ConnectionResetError("connection reset"))
            ),
        ):
            result = cli._find_via_server("MOV EAX, 1", 5, 0.5, True, 3)
        self.assertIsNone(result)
        self.assertTrue(os.path.exists(self.port_file), "port file must survive a reset")

    def test_deep_json_response_keeps_port_file(self):
        """An over-nested reply falls back without losing the advertisement."""
        import resembl.cli as cli

        depth = sys.getrecursionlimit() * 2
        body = b'{"matches":' + b"[" * depth + b"0" + b"]" * depth + b"}"
        decoder = json.JSONDecoder()
        make_scanner = getattr(json.scanner, "py_make_scanner")  # noqa: B009
        setattr(decoder, "scan_once", make_scanner(decoder))  # noqa: B010
        for path, request_body in (
            ("/find", {"query": "ret"}),
            ("/find-batch", {"queries": ["ret"]}),
        ):
            with self.subTest(path=path):
                with (
                    patch("json._default_decoder", decoder),
                    patch(
                        "urllib.request.build_opener",
                        return_value=self._opener_with(lambda request, timeout=5: io.BytesIO(body)),
                    ),
                ):
                    result = cli._server_request(path, request_body, 5)
                self.assertIsNone(result)
                self.assertTrue(os.path.exists(self.port_file))

    def test_malformed_response_keeps_port_file(self):
        """A malformed JSON reply does not delete a live server's advertisement."""
        import resembl.cli as cli

        class _BadResponse:
            def __init__(self, body=b"<html>not json</html>"):
                self._stream = io.BytesIO(body)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size=-1):
                return self._stream.read(size)

        with patch(
            "urllib.request.build_opener",
            return_value=self._opener_with(lambda request, timeout=None: _BadResponse()),
        ):
            result = cli._find_via_server("MOV EAX, 1", 5, 0.5, True, 3)
        self.assertIsNone(result)
        self.assertTrue(os.path.exists(self.port_file), "port file must survive a bad reply")

    def test_connection_refused_removes_stale_port_file(self):
        """A dead server's stale port file is cleaned up."""
        import urllib.error
        from unittest.mock import patch

        import resembl.cli as cli

        with patch(
            "urllib.request.build_opener",
            return_value=self._opener_with(
                urllib.error.URLError(ConnectionRefusedError("no server"))
            ),
        ):
            result = cli._find_via_server("MOV EAX, 1", 5, 0.5, True, 3)
        self.assertIsNone(result)
        self.assertFalse(os.path.exists(self.port_file), "stale file should be removed")

    def test_connection_refused_after_retarget_keeps_new_advertisement(self):
        """A refused connect must not delete a newer serve's advertisement.

        Between this client reading the port file and its refused connect,
        another ``serve`` may have bound and rewritten the file.  The old
        unconditional delete orphaned that healthy newcomer: every later
        find client missed the warm server until it restarted.  Only a file
        still naming the dead *port* may be retired.
        """
        import urllib.error
        from unittest.mock import patch

        import resembl.cli as cli

        # Signature-conformance stub for OpenerDirector.open.
        def refused_after_retarget(request, timeout=None):  # pylint: disable=unused-argument
            # Simulate the newcomer winning the advertisement race between
            # this client's read of the port file and its connect attempt.
            with open(self.port_file, "w", encoding="utf-8") as f:
                f.write("6789")
            raise urllib.error.URLError(ConnectionRefusedError("no server"))

        with patch(
            "urllib.request.build_opener", return_value=self._opener_with(refused_after_retarget)
        ):
            result = cli._find_via_server("MOV EAX, 1", 5, 0.5, True, 3)
        self.assertIsNone(result)
        with open(self.port_file, encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), "6789", "newer server's file was deleted")

    def test_find_batch_timeout_keeps_port_file(self):
        """The find-batch client has the same timeout-vs-refused behavior."""
        import urllib.error
        from unittest.mock import patch

        import resembl.cli as cli

        with patch(
            "urllib.request.build_opener",
            return_value=self._opener_with(urllib.error.URLError(TimeoutError("server busy"))),
        ):
            result = cli._find_batch_via_server(["MOV EAX, 1", "MOV EBX, 2"], 5, 0.5, True, 3)
        self.assertIsNone(result)
        self.assertTrue(os.path.exists(self.port_file), "port file must survive a timeout")

        with patch(
            "urllib.request.build_opener",
            return_value=self._opener_with(
                urllib.error.URLError(ConnectionRefusedError("no server"))
            ),
        ):
            result = cli._find_batch_via_server(["MOV EAX, 1", "MOV EBX, 2"], 5, 0.5, True, 3)
        self.assertIsNone(result)
        self.assertFalse(os.path.exists(self.port_file), "stale file should be removed")


if __name__ == "__main__":
    unittest.main()
