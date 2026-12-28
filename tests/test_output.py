"""Tests for what the CLI prints for a reader: tables, durations and messages."""

# pylint: disable=protected-access  # tests exercise the private print helpers

import io
import json
import logging
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

import typer
from rich.console import Console
from sqlmodel import Session

from resembl import cli, find_client
from resembl.core import snippet_add
from tests.test_cli import BaseCLITest
from tests.test_no_color import ANSI_ESCAPE_RE

_CODE = ["push ebp", "mov ebp, esp", "ret"]


def _printed(table: object, *, terminal: bool) -> list[str]:
    """Return the lines *table* prints, on a terminal or into a file."""
    sink = io.StringIO()
    Console(file=sink, force_terminal=terminal, width=80, color_system=None).print(table)
    return sink.getvalue().splitlines()


class TestDuration(unittest.TestCase):
    """One spelling per magnitude, never a long fraction."""

    def test_unit_follows_the_magnitude(self) -> None:
        cases = {
            0.0000005: "under 0.001 ms",
            0.0000634: "0.06 ms",
            0.0006339: "0.6 ms",
            0.00098: "1 ms",
            0.0070: "7 ms",
            0.9996: "1.0 s",
            2.2070905: "2.2 s",
            59.96: "1 min 0 s",
            125.0: "2 min 5 s",
            7265.0: "121 min 5 s",
        }
        for seconds, text in cases.items():
            with self.subTest(seconds=seconds):
                self.assertEqual(cli._duration(seconds), text)


class TestPlainTable(unittest.TestCase):
    """A rule under the head on a terminal, plain columns for a script."""

    def test_rule_only_on_a_terminal(self) -> None:
        def table() -> object:
            return cli._snippet_table([("a" * 64, ["_memset"])], 1)

        piped = _printed(table(), terminal=False)
        self.assertEqual(piped, ["#  Checksum      Names", "1  aaaaaaaaaaaa  _memset"])
        shown = _printed(table(), terminal=True)
        self.assertEqual(len(shown), 3)
        self.assertEqual(set(shown[1].strip()), {"─"})

    def test_batches_of_one_listing_share_the_number_column(self) -> None:
        rows = [("a" * 64, ["f"])]
        first = _printed(cli._snippet_table(rows, 1, 1000), terminal=False)
        last = _printed(cli._snippet_table(rows, 1000, 1000, show_header=False), terminal=False)
        self.assertEqual(first[1], "    1  aaaaaaaaaaaa  f")
        self.assertEqual(last, ["1,000  aaaaaaaaaaaa  f"])

    def test_no_line_ends_in_blanks(self) -> None:
        table = cli._snippet_table([("a" * 64, ["f"]), ("b" * 64, ["longer_name"])], 1)
        for line in _printed(table, terminal=True):
            self.assertEqual(line, line.rstrip())


class TestCodeLines(unittest.TestCase):
    """Code typed on one line prints like code from a file."""

    def test_blank_after_a_separator_is_dropped(self) -> None:
        self.assertEqual(cli._code_lines("push ebp\n mov ebp, esp\n ret"), _CODE)
        self.assertEqual(cli._code_lines("push ebp\nmov ebp, esp\nret"), _CODE)

    def test_indentation_of_a_file_stays(self) -> None:
        for code in ("start:\n    push ebp\n    ret", " push ebp\n ret", "a:\n nop\nb:", ""):
            with self.subTest(code=code):
                self.assertEqual("\n".join(cli._code_lines(code)), code)


class TestBackupWarning(unittest.TestCase):
    """The shared-disk warning is one sentence for a reader, a record for a log."""

    def _logged(self, formatter: logging.Formatter) -> tuple[bool, str]:
        handler = logging.StreamHandler(io.StringIO())
        handler.setFormatter(formatter)
        root = logging.getLogger()
        sink = io.StringIO()
        with (
            patch.object(root, "handlers", [handler]),
            patch.object(cli, "err_console", Console(file=sink, width=200)),
            patch.object(cli.state, "session", None, create=True),
            patch.object(cli, "db_backup_for_delete", return_value={"shared_volume": True}),
        ):
            cli._backup_before_delete("bk", no_backup=False)
            return cli._log_is_plain(), sink.getvalue()

    def test_terminal_prints_one_sentence(self) -> None:
        plain, printed = self._logged(cli._TerminalFormatter())
        self.assertTrue(plain)
        self.assertEqual(
            printed,
            "Warning: Backup is on the database volume. Set --backup-dir to another disk.\n",
        )

    def test_log_format_changes_for_a_reader_only(self) -> None:
        cases = {
            ("rm", logging.INFO, True): True,
            ("rm", logging.DEBUG, True): False,
            ("serve", logging.INFO, True): False,
            ("rm", logging.INFO, False): False,
        }
        for (command, level, terminal), plain in cases.items():
            with self.subTest(command=command, level=level, terminal=terminal):
                with patch.object(sys, "stderr", io.StringIO()) as stderr:
                    stderr.isatty = lambda terminal=terminal: terminal  # type: ignore[method-assign]
                    self.assertEqual(cli._log_has_reader(command, level), plain)

    def test_a_message_stays_one_line(self) -> None:
        """Text of a damaged backup cannot add a line that reads as a record of its own."""
        forged = (
            "row 1 missing from index a\n2026-12-28T00:00:00+0000 ERROR resembl.core gone\x1b[2J"
        )
        record = logging.LogRecord("resembl.core", 30, "core.py", 1, "%s\té", (forged,), None)
        shown = forged.replace("\n", r"\n").replace("\x1b", r"\x1b") + "\té"
        self.assertEqual(
            cli._LogFormatter("%(levelname)s %(message)s").format(record), f"WARNING {shown}"
        )
        self.assertEqual(cli._TerminalFormatter().format(record), f"Warning: {shown}")

    def test_a_traceback_follows_its_record(self) -> None:
        failure = ValueError("bad\ninput")
        record = logging.LogRecord(
            "r", 40, "c.py", 1, "failed", (), (ValueError, failure, failure.__traceback__)
        )
        lines = cli._LogFormatter("%(message)s").format(record).split("\n")
        self.assertEqual(lines, ["failed", "ValueError: bad", "input"])

    def test_log_keeps_the_record_alone(self) -> None:
        plain, printed = self._logged(logging.Formatter("%(message)s"))
        self.assertFalse(plain)
        self.assertEqual(printed, "")


class TestFindClient(unittest.TestCase):
    """``resembl-find`` prints as ``resembl`` does on a terminal and keeps its redirected lines."""

    _MATCHES: ClassVar[list[dict]] = [
        {"score": 100.0, "checksum": "a" * 64, "names": ["_memset", "memset"]},
        {"score": 72.08, "checksum": "b" * 64, "names": ["_memcpy"]},
    ]

    def _printed(self, terminal: bool, env: dict[str, str]) -> tuple[str, str]:
        out, err = io.StringIO(), io.StringIO()
        out.isatty = err.isatty = lambda: terminal  # type: ignore[method-assign]
        with (
            patch.object(sys, "stdout", out),
            patch.object(sys, "stderr", err),
            patch.dict(os.environ, {"COLUMNS": "80", "TERM": "xterm-256color", **env}),
        ):
            find_client._matches_print(self._MATCHES)
            find_client._message_print("Error:", "no server running")
        return out.getvalue(), err.getvalue()

    def test_columns_on_a_terminal(self) -> None:
        out, err = self._printed(True, {"NO_COLOR": "1"})
        self.assertEqual(
            out.splitlines(),
            [
                "#   Score  Checksum      Names",
                "─" * 40,
                "1  100.00  aaaaaaaaaaaa  _memset, memset",
                "2   72.08  bbbbbbbbbbbb  _memcpy",
            ],
        )
        self.assertEqual(err, "Error: No server running.\n")

    def test_a_narrow_terminal_wraps_between_words(self) -> None:
        out, err = self._printed(True, {"NO_COLOR": "1", "COLUMNS": "36"})
        self.assertEqual(
            out.splitlines()[:4],
            [
                "#   Score  Checksum      Names",
                "─" * 36,
                "1  100.00  aaaaaaaaaaaa  _memset,",
                "                         memset",
            ],
        )
        self.assertEqual(err, "Error: No server running.\n")
        _, err = self._printed(True, {"NO_COLOR": "1", "COLUMNS": "20"})
        self.assertEqual(err, "Error: No server\nrunning.\n")

    def test_lines_for_a_script(self) -> None:
        out, err = self._printed(False, {"NO_COLOR": "", "COLUMNS": "20"})
        self.assertEqual(
            out.splitlines(),
            ["1. aaaaaaaaaaaa…  _memset, memset  100.00", "2. bbbbbbbbbbbb…  _memcpy  72.08"],
        )
        self.assertEqual(err, "Error: No server running.\n")

    @unittest.skipIf(os.name == "nt", "the client prints no color on Windows")
    def test_label_has_the_palette_color(self) -> None:
        _, err = self._printed(True, {"NO_COLOR": "", "COLORTERM": "truecolor"})
        self.assertTrue(err.startswith("\x1b[38;2;191;84;76mError:\x1b[0m "), err)
        _, err = self._printed(True, {"NO_COLOR": "", "COLORTERM": ""})
        self.assertTrue(err.startswith("\x1b[38;5;131mError:\x1b[0m "), err)


class TestMessages(BaseCLITest):
    """A command that changed nothing says so, and names the next step."""

    def _text(self, command: str, *, code: int = 0, input_data: str | None = None) -> str:
        result = self.run_command(command, input_data=input_data)
        self.assertEqual(result.returncode, code, result.stderr)
        return " ".join((result.stdout + result.stderr).split())

    def _checksum(self) -> str:
        listing = json.loads(self.run_command("--format json list").stdout)
        return listing["items"][0]["checksum"]

    def test_nothing_was_there(self) -> None:
        cases = {
            "config unset top_n": "top_n was not set. Its default is 5.",
            "list --range 900-999": "No snippets in range 900-999.",
            "find --query 'fld1; fsin; fstp st0'": "No similar snippet found. "
            "Try a lower --threshold.",
        }
        for command, text in cases.items():
            with self.subTest(command=command):
                self.assertIn(text, self._text(command))
        self.assertNotIn("resembl add", self._text("list --range 900-999"))

    def test_an_empty_database_names_the_next_step(self) -> None:
        self._text(f"rm {self._checksum()} --force")
        for command in ("find --query 'xor eax, eax; ret'", "search abs", "verify"):
            with self.subTest(command=command):
                text = self._text(command)
                self.assertIn("No snippets. Add one with 'resembl add <name> <code>'.", text)
                for advice in ("--threshold", "pattern", "Warning"):
                    self.assertNotIn(advice, text)

    def test_missing_collection_is_an_error(self) -> None:
        text = (
            "Error: Collection 'nope' not found. 'resembl collection list' prints the collections."
        )
        self.assertEqual(self._text("collection show nope", code=1), text)
        with patch.object(cli, "_backup_before_delete") as backup:
            self.assertEqual(self._text("collection delete nope --force", code=1), text)
        backup.assert_not_called()

    def test_no_command_prints_the_help_of_the_option(self) -> None:
        self.assertEqual(self._text("", code=2), self._text("--help"))

    def test_narrow_help_cuts_no_option_name(self) -> None:
        # GitHub's runners make Typer print colors into a pipe too.
        with patch.dict(os.environ, {"COLUMNS": "40"}):
            narrow = ANSI_ESCAPE_RE.sub("", self.run_command("find --help").stdout)
        self.assertNotIn("…", narrow)
        self.assertRegex(narrow, r"│ --no-normalization +│")
        self.assertRegex(narrow, r"│ --threshold <n> +│")
        with patch.dict(os.environ, {"COLUMNS": "80"}):
            wide = ANSI_ESCAPE_RE.sub("", self.run_command("find --help").stdout)
        self.assertRegex(wide, r"--threshold +<n> +LSH")

    def test_narrow_usage_breaks_between_words(self) -> None:
        with patch.dict(os.environ, {"COLUMNS": "40"}):
            page = ANSI_ESCAPE_RE.sub("", self.run_command("collection add --help").stdout)
        lines = [line.strip() for line in page.splitlines()]
        start = lines.index("Usage: root collection add")
        # Rich uses one column less on Windows, so the last word can take another line there.
        usage = " ".join(lines[start + 1 : lines.index("", start)])
        self.assertEqual(usage, "[OPTIONS] {name} {checksum}")

    def test_a_long_question_breaks_between_words(self) -> None:
        with (
            patch.dict(os.environ, {"COLUMNS": "40"}),
            patch.object(cli.sys.stdin, "isatty", return_value=True, create=True),
            patch.object(cli.typer, "confirm") as confirm,
        ):
            cli._confirm("Recompute the fingerprint of every snippet and drop the index?", False)
        self.assertEqual(
            confirm.call_args.args[0],
            "Recompute the fingerprint of every\nsnippet and drop the index? [y/N]:",
        )

    def test_collection_remove_without_a_collection(self) -> None:
        checksum = self._checksum()
        self.assertEqual(
            self._text(f"collection remove {checksum}"),
            f"Snippet {checksum[:12]} (test_snippet) is in no collection.",
        )

    def test_stats_leaves_out_what_was_not_measured(self) -> None:
        lines = self.run_command("stats").stdout
        self.assertIn("Vocabulary size", lines)
        self.assertNotIn("similarity", lines, "one snippet has nothing to compare with")

    def test_backup_path_is_short_below_the_current_directory(self) -> None:
        inside = os.path.join(os.getcwd(), "bk", "a.db")
        self.assertEqual(cli._short_path(inside), os.path.join("bk", "a.db"))
        outside = os.path.join(os.path.dirname(os.getcwd()), "a.db")
        self.assertEqual(cli._short_path(outside), outside)

    def test_delete_prompt_names_the_snippet(self) -> None:
        checksum = self._checksum()
        with patch.object(cli, "_confirm", side_effect=typer.Abort) as confirm:
            self._text(f"rm {checksum}", code=1)
        self.assertEqual(
            confirm.call_args.args[0], f"Delete snippet {checksum[:12]} (test_snippet)?"
        )

    def _question(self, command: str) -> str:
        """Return what *command* asks before it does anything."""
        with patch.object(cli, "_confirm", side_effect=typer.Abort) as confirm:
            self._text(command, code=1)
        return str(confirm.call_args.args[0])

    def test_questions_name_what_is_replaced_or_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out, rules, bk = (os.path.join(folder, name) for name in ("out", "r.yar", "bk"))
            self.assertEqual(self._question(f"export {out}"), f"Export all snippets to '{out}'?")
            self.assertEqual(
                self._question(f"export-yara {rules}"), f"Write the YARA rules to '{rules}'?"
            )
            self.assertEqual(
                self._question(f"backup {bk} --keep 3"),
                f"Write a backup to '{bk}' and delete all but the newest 3 backups there?",
            )
            self._text(f"export {out} --force")
            self._text(f"export-yara {rules} --force")
            self.assertEqual(
                self._question(f"export {out}"),
                f"Update '{out}', replace files of the same name and remove obsolete exports?",
            )
            self.assertEqual(
                self._question(f"export-yara {rules}"),
                f"Replace '{rules}' with the YARA rules of this database?",
            )
            self._text(f"backup {bk} --force --allow-shared-volume")
            (copy,) = Path(bk).glob("*.db")
            new = os.path.join(folder, "new.db")
            self.assertEqual(
                self._question(f"restore {copy} --dest {new}"),
                f"Restore '{copy}' to the new file '{new}'?",
            )
            Path(new).touch()
            self.assertEqual(
                self._question(f"restore {copy} --dest {new}"), f"Replace '{new}' with '{copy}'?"
            )
        self._text("collection create crt")
        self.assertEqual(
            self._question("collection delete crt"),
            "Delete collection 'crt' and keep its snippets?",
        )

    def test_a_failed_backup_check_names_the_file_and_the_reason(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            damaged = os.path.join(folder, "a.db")
            Path(damaged).write_bytes(b"no database here" * 64)
            for command in ("verify-backup", "--quiet verify-backup"):
                with self.subTest(command=command):
                    result = self.run_command(f"{command} {damaged}")
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, "")
                    text = " ".join(result.stderr.split())
                    self.assertIn(f"{damaged}: cannot read backup: file is not a database", text)
                    self.assertIn("Do not restore it. Check another backup.", text)

    def test_the_advice_fits_the_failure(self) -> None:
        for issues, advice in (
            (["cannot open backup: unable to open"], "Check that you may read the file."),
            (["backup is 9.0 days old, the limit is 7"], "Write a new one with 'resembl backup'."),
            (["backup is 9.0 days old, the limit is 7", "no table"], "Do not restore it."),
        ):
            with self.subTest(issues=issues):
                self.assertTrue(cli._backup_advice(issues).startswith(advice))

    def test_the_result_line_says_what_was_ranked(self) -> None:
        for found, text in {
            (12, 24, 0.5): "Showing the top 12 of 24 candidates by hybrid score (0 to 100).",
            (3, 3, 0.5): "3 candidates ranked by hybrid score (0 to 100).",
            (0, 0, 0.5): "No similar snippet found. Try a lower --threshold.",
            (0, 0, 0.0): "No similar snippet found. Check the query.",
        }.items():
            with self.subTest(found=found):
                self.assertEqual(find_client.find_summary(*found), text)

    def test_a_change_names_the_name_or_tag(self) -> None:
        checksum = self._checksum()
        short = checksum[:12]
        for command, text in {
            f"name add {checksum} second": f"Added name 'second' to {short}.",
            f"name remove {checksum} second": f"Removed name 'second' from {short}.",
            f"tag add {checksum} crt": f"Added tag 'crt' to {short}.",
            f"tag remove {checksum} crt": f"Removed tag 'crt' from {short}.",
        }.items():
            with self.subTest(command=command):
                self.assertEqual(self._text(command), text)

    def test_add_tells_a_new_snippet_from_a_new_name(self) -> None:
        checksum = json.loads(self.run_command("--format json add one 'nop; ret'").stdout)[
            "checksum"
        ][:12]
        self._text(f"rm {checksum} --force")
        for name, text in (
            ("one", f"Added snippet {checksum} (one)."),
            ("two", f"Added name 'two' to snippet {checksum} (one)."),
            ("two", f"Snippet {checksum} already has this code and the name 'two'."),
        ):
            with self.subTest(text=text):
                self.assertEqual(self._text(f"add {name} 'nop; ret'"), text)

    def test_import_counts_files_apart_from_snippets(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)
            (source / "a.asm").write_text("nop\nnop\nret\n")
            text = self._text(f"import {folder} --force")
            self.assertIn("Files processed 1 Snippets added 1", text)
            self.assertNotIn("Average", text, "one file has no average")
            (source / "b.asm").write_text("nop\nnop\nret\n")
            text = self._text(f"import {folder} --force")
        self.assertIn("Files processed 2 Snippets added 0 Names added 1", text)
        self.assertIn("Average per file", text)

    def test_the_threshold_error_states_both_limits(self) -> None:
        self.assertIn(
            "--threshold must be at least 0 and less than 0.99.",
            self._text("find --query ret --threshold 0.99", code=2),
        )

    def test_compare_names_what_it_measures(self) -> None:
        with Session(self.engine) as session:
            snippet_add(session, "store", "push ebp\nmov edi, [ebp+8]\nret")
        first, second = (
            item["checksum"]
            for item in json.loads(self.run_command("--format json list").stdout)["items"]
        )
        text = self._text(f"compare {first} {second}")
        for part in ("Hybrid score", "of 1, weight 0.4", "of 100, weight 0.6"):
            self.assertIn(part, text)
        self.assertRegex(text, r"Estimated Jaccard .* Indel similarity .* Control flow")
        self.assertNotIn("Levenshtein", text)

    def test_a_change_without_effect_says_so(self) -> None:
        checksum = self._checksum()
        self._text(f"tag add {checksum} crt")
        for command, text in {
            f"name add {checksum} test_snippet": "already has the name 'test_snippet'.",
            f"name remove {checksum} nope": "has no name 'nope'.",
            f"tag add {checksum} crt": "already has the tag 'crt'.",
            f"tag remove {checksum} nope": "has no tag 'nope'.",
        }.items():
            with self.subTest(command=command):
                self.assertEqual(self._text(command), f"Snippet {checksum[:12]} {text}")

    def test_batch_prints_each_query_on_one_line(self) -> None:
        with Session(self.engine) as session:
            snippet_add(session, "store", "push ebp\nmov edi, [ebp+8]\nret")
        found = self._text("find-batch --file -", input_data="push ebp; mov edi, [ebp+8]; ret\n")
        self.assertIn("1. push ebp; mov edi, [ebp+8]; ret", found)

    def test_list_range_keeps_the_numbers_of_the_full_list(self) -> None:
        with Session(self.engine) as session:
            for count in range(1, 6):
                snippet_add(session, f"nop_{count}", "\n".join(["nop"] * count))
        full = self._text("list").splitlines()
        window = self._text("list --range 2-4").splitlines()
        self.assertEqual(window[2:], full[4:6])

    def test_verify_prints_sentences(self) -> None:
        self.assertIn("Warning: No LSH index; the next 'find' builds it.", self._text("verify"))


if __name__ == "__main__":
    unittest.main()
