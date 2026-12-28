"""Integration tests for the resembl CLI."""

# pylint: disable=protected-access  # tests exercise private internals
# pylint: disable=consider-using-with  # a test keeps a temp file, a temp
# directory or a child process open for the whole test body on purpose

import contextlib
import itertools
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zoneinfo
from contextvars import Context
from datetime import datetime
from pathlib import Path
from typing import cast
from unittest.mock import patch
from zoneinfo import ZoneInfo

import typer
from click import Command
from click.testing import CliRunner
from sqlmodel import Session, SQLModel, create_engine, select
from typer.main import get_command

from resembl import cli
from resembl.cli import _format_created_at, _zone_get
from resembl.core import snippet_add
from resembl.models import Snippet
from resembl.paths import terminal_text_clean
from tests import isolated_cli_database, require_value

#: The checkout, for the child interpreter's import path: tests run in scratch directories.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: The Click command built once for the whole module. ``get_command`` walks
#: the Typer app and rebuilds every subcommand (~20ms); ``BaseCLITest.setUp``
#: ran it per test. The built command carries no per-run state: ``run_command``
#: patches ``cli.state``/the engine per invocation, so one instance serves
#: every test (and ``test_tags`` via ``BaseCLITest``).
_CLI_COMMAND = get_command(cli.app)

#: Compiled once: assertRegex compiles per call; hoist every pattern this file asserts.
_ONE_RE = re.compile(r"\b1\b")
_RESEMBL_VERSION_RE = re.compile(r"^resembl \S+")
_LSH_THRESHOLD_RE = re.compile(r"^lsh_threshold +0\.6$", re.MULTILINE)
_TOP_N_5_RE = re.compile(r"^top_n +5$", re.MULTILINE)
_TOP_N_20_RE = re.compile(r"^top_n +20$", re.MULTILINE)


def _template_db_bytes() -> bytes:
    """Bytes of a fresh database holding only the setUp snippet, built once.

    ``Snippet`` has no timestamp column and its checksum/minhash are
    deterministic functions of the code, so every ``setUp`` database is
    byte-identical: build the template once at module import and copy it
    per test instead of re-running ``create_all`` + ``snippet_add`` (the
    MinHash fold) for each of the ~90 CLI tests. Measured ~25x on the
    setUp path; rows verified byte-identical to a fresh build.
    """
    tmp = tempfile.TemporaryDirectory()
    try:
        engine = create_engine(f"sqlite:///{tmp.name}/test.db")
        try:
            SQLModel.metadata.create_all(engine)
            with Session(engine) as session:
                snippet_add(session, "test_snippet", "MOV EAX, 1")
        finally:
            engine.dispose()
        source = os.path.join(tmp.name, "test.db")
        with open(source, "rb") as handle:
            return handle.read()
    finally:
        tmp.cleanup()


_TEMPLATE_DB = _template_db_bytes()

# The template shortcut's own proof, run once at import: a second fresh
# build must be byte-identical to the template every setUp copies. The
# claim above (deterministic checksum/minhash, no timestamp column) is
# what lets ~90 tests skip the fold; if a future column, default or
# hash input breaks it, this fails at collection naming the shortcut
# instead of letting byte-comparing tests pass on a stale template.
assert _template_db_bytes() == _TEMPLATE_DB, (
    "fresh CLI template builds are not byte-identical; "
    "the _TEMPLATE_DB copy shortcut in BaseCLITest.setUp is invalid — "
    "rebuild per test instead"
)


class BaseCLITest(unittest.TestCase):
    """Base class for CLI tests with common setup and helper methods."""

    def setUp(self):
        """Set up a clean database for each test."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Default paths a command writes (the pre-delete backup directory)
        # are relative to the working directory: keep them out of the checkout.
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.db_name = os.path.join(tmp.name, "test.db")
        # Per-test copy of the module template: identical bytes to a fresh
        # create_all + snippet_add, without repeating that invariant work.
        with open(self.db_name, "wb") as handle:
            handle.write(_TEMPLATE_DB)
        self.cli_command = _CLI_COMMAND
        self.engine = create_engine(f"sqlite:///{self.db_name}")

    def tearDown(self):
        """Clean up the database after each test."""
        self.engine.dispose()

    def run_command(self, command, input_data=None, extra_env=None):
        """Exercise the real CLI without paying interpreter startup per assertion."""
        args = shlex.split(command.replace("\\", "\\\\"))
        if "--no-color" in args:
            return self.run_process(command, input_data, extra_env)
        env = {"DATABASE_URL": f"sqlite:///{self.db_name}", **(extra_env or {})}
        with isolated_cli_database():
            result = Context().run(
                CliRunner().invoke,
                cast("Command", self.cli_command),
                args,
                input=input_data,
                env=env,
                catch_exceptions=False,
            )
            return subprocess.CompletedProcess(args, result.exit_code, result.stdout, result.stderr)

    def run_process(self, command, input_data=None, extra_env=None):
        """Run a fresh interpreter for startup, colour and process lifecycle checks."""
        env = {
            **os.environ,
            "PYTHONPATH": REPO_ROOT,
            "DATABASE_URL": f"sqlite:///{self.db_name}",
        }
        if extra_env:
            env.update(extra_env)

        # ``encoding="utf-8"``: the CLI puts its own stdout and stderr into
        # UTF-8 on every platform (resembl.paths.console_utf8_reconfigure), so
        # its bytes are UTF-8 whatever the host locale says.  Letting
        # subprocess decode them with the locale (cp1252 on the Windows
        # runners) raised in its reader thread, which leaves ``stdout`` as
        # None instead of failing in the test that asked for it.
        #
        # The backslashes are doubled before the split for the same reason a
        # Windows path reaches this helper at all: POSIX shlex reads ``\`` as
        # an escape, so ``export --force C:\out`` arrived at the CLI as
        # ``C:out`` and the export landed somewhere else.  No command here
        # carries a backslash the CLI is meant to receive as an escape, and
        # on Linux and macOS there are none to double.
        return subprocess.run(
            [sys.executable, "-m", "resembl.cli", *shlex.split(command.replace("\\", "\\\\"))],
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            input=input_data,
            env=env,
            check=False,
        )


class TestCLICommands(BaseCLITest):
    """Tests for core CLI commands like stats, find, add, etc."""

    def test_help_message(self):
        """Test that the --help message is displayed correctly."""
        result = self.run_command("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Usage", result.stdout)

    def test_stats_command(self):
        """Test the stats command.

        Pin the snippet count on its own row: a bare ``"1"`` substring
        also matches ``10`` chars, ``1.00`` similarity or any other ``1``
        in the table, so a ``num_snippets`` rendering 0/10/100 passed.
        """
        result = self.run_command("stats")
        self.assertEqual(result.returncode, 0)
        count_row = next(
            (line for line in result.stdout.splitlines() if line.startswith("Number of snippets")),
            None,
        )
        self.assertIsNotNone(count_row, result.stdout)
        self.assertRegex(count_row or "", _ONE_RE)

    def test_find_command(self):
        """Test the find command."""
        result = self.run_command("find --query 'MOV EAX, 1'")
        self.assertEqual(result.returncode, 0)
        self.assertIn("1 candidate ranked by hybrid score (0 to 100).", result.stdout)
        self.assertIn("test_snippet", result.stdout)

    def test_find_rejects_unbuildable_threshold(self):
        """A threshold leaving <2 bands fails cleanly, not with 0 results.

        Thresholds in [0.981, 0.99) pass the range check but give b=1, which
        used to make the index build fail and find return zero matches
        silently.
        """
        result = self.run_command("find --query 'MOV EAX, 1' --threshold 0.985")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("too high", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        # find-batch gets the same guard.
        _fd, queries_file = tempfile.mkstemp(suffix=".txt")
        os.close(_fd)
        with open(queries_file, "w", encoding="utf-8") as f:
            f.write("MOV EAX, 1\n")
        try:
            batch = self.run_command(f"find-batch --file {queries_file} --threshold 0.985")
        finally:
            os.remove(queries_file)
        self.assertNotEqual(batch.returncode, 0)
        self.assertIn("too high", batch.stderr)

    def test_find_command_with_stdin(self):
        """Test the find command with stdin."""
        result = self.run_command("find --file -", input_data="MOV EAX, 1")
        self.assertEqual(result.returncode, 0)
        self.assertIn("1 candidate ranked by hybrid score (0 to 100).", result.stdout)
        self.assertIn("test_snippet", result.stdout)

    def test_find_invalid_threshold(self):
        """Invalid threshold values should return an error."""
        result = self.run_command("find --threshold 2.0 --query 'x'")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("threshold", result.stderr)

    def test_find_rejects_non_finite_threshold(self):
        """``nan``/``inf`` thresholds exit 2, never reach the banding search.

        ``float("nan")`` parses cleanly at the CLI, and every comparison
        against NaN is false, so a check written as ``threshold < 0`` /
        ``threshold > 0.99`` would wave it through to ``optimal_param``;
        ``1e400`` likewise parses to ``inf``.  The chained range check
        rejects all of them: pin each spelling so an inverted rewrite
        fails here instead of returning an arbitrary (1, 1) banding.
        """
        for bad in ("nan", "inf", "-inf", "1e400", "-0.5", "0.99"):
            with self.subTest(threshold=bad):
                result = self.run_command(f"find --threshold {bad} --query 'MOV EAX, 1'")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("threshold", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_reindex_uses_the_configured_num_permutations(self):
        """``reindex`` fingerprints at the config's count, so the next find keeps it."""
        from resembl.lsh import fingerprint_perm_get
        from resembl.models import Snippet
        from resembl.scoring import minhash_num_perm

        with tempfile.TemporaryDirectory() as cfgdir:
            with open(os.path.join(cfgdir, "config.toml"), "w", encoding="utf-8") as f:
                f.write("num_permutations = 64\n")
            result = self.run_command("reindex --force", extra_env={"RESEMBL_CONFIG_DIR": cfgdir})
        self.assertEqual(result.returncode, 0, result.stderr)
        with Session(self.engine) as session:
            self.assertEqual(fingerprint_perm_get(session), 64)
            blob = require_value(Snippet.get_by_name(session, "test_snippet")).minhash
            self.assertEqual(minhash_num_perm(blob), 64)

    def test_find_rejects_invalid_config_num_permutations(self):
        """An out-of-range num_permutations from config never reaches the find.

        The value used to travel all the way into snippet_find_matches,
        which runs the full auto-reindex side effect first and only then
        crashed with a raw datasketch ValueError traceback.  It is now
        refused where it is read (config.validate_value): the command runs
        on the default permutation count and says which value it ignored.
        """
        with tempfile.TemporaryDirectory() as cfgdir:
            config_path = os.path.join(cfgdir, "config.toml")
            with open(config_path, "w", encoding="utf-8") as f:
                f.write("num_permutations = 1\n")
            env = {"RESEMBL_CONFIG_DIR": cfgdir}
            result = self.run_process("find --query 'MOV EAX, 1'", extra_env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("num_permutations", result.stderr)
            self.assertIn("test_snippet", result.stdout)
            self.assertNotIn("Traceback", result.stderr)

            queries_file = os.path.join(cfgdir, "queries.txt")
            with open(queries_file, "w", encoding="utf-8") as f:
                f.write("MOV EAX, 1\n")
            batch = self.run_process(f"find-batch --file {queries_file}", extra_env=env)
            self.assertEqual(batch.returncode, 0, batch.stderr)
            self.assertIn("num_permutations", batch.stderr)
            self.assertNotIn("Traceback", batch.stderr)

    def test_compare_missing_snippet(self):
        """Comparing unknown checksums should fail."""
        result = self.run_command("compare deadbeef cafebabe")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No snippet found matching", result.stderr)

    def test_compare_hybrid_score_uses_the_configured_jaccard_weight(self):
        """``compare`` and ``find`` give one pair the same hybrid score."""
        query = "MOV EAX, 1\nADD EAX, 2\nRET"
        with Session(self.engine) as session:
            snippet_add(session, "first", "MOV EAX, 1\nADD EAX, 2\nRET")
            snippet_add(session, "second", "MOV EAX, 1\nADD EAX, 2\nPUSH EBX\nRET")
            first = require_value(Snippet.get_by_name(session, "first")).checksum
            second = require_value(Snippet.get_by_name(session, "second")).checksum
        with tempfile.TemporaryDirectory() as cfgdir:
            with open(os.path.join(cfgdir, "config.toml"), "w", encoding="utf-8") as f:
                f.write("jaccard_weight = 0.8\n")
            env = {"RESEMBL_CONFIG_DIR": cfgdir}
            found = self.run_command(f"--format json find --query '{query}'", extra_env=env)
            compared = self.run_command(f"--format json compare {first} {second}", extra_env=env)
        self.assertEqual(found.returncode, 0, found.stderr)
        self.assertEqual(compared.returncode, 0, compared.stderr)
        scores = {m["checksum"]: m["score"] for m in json.loads(found.stdout)["matches"]}
        hybrid = json.loads(compared.stdout)["comparison"]["hybrid_score"]
        # Exact equality, not AlmostEqual: both paths compute the integer
        # equality count, divide it by num_perm (correctly rounded in
        # either path), and emit JSON via repr, which round-trips a float
        # exactly.  A places=6 tolerance would pass a formatter or a
        # float32 path drifting the score by up to 5e-7 -- a wrong score
        # shipped as equal.
        self.assertEqual(hybrid, scores[second])

    def test_add_command(self):
        """Test the add command."""
        result = self.run_command("add new_snippet 'MOV EBX, 2'")
        self.assertEqual(result.returncode, 0)
        self.assertIn("(new_snippet).\n", result.stdout)

        with Session(self.engine) as session:
            snippet = Snippet.get_by_name(session, "new_snippet")
            self.assertIsNotNone(snippet)

    def test_reindex_command(self):
        """`reindex` rewrites every fingerprint at the configured permutation count."""
        from resembl.core import snippet_prepare
        from resembl.lsh import fingerprint_perm_get
        from resembl.scoring import minhash_num_perm

        with Session(self.engine) as session:
            snippet = require_value(Snippet.get_by_name(session, "test_snippet"))
            prepared = snippet_prepare("test_snippet", snippet.code, 3, 64)
            assert prepared is not None
            snippet.minhash = prepared[3]
            session.add(snippet)
            session.commit()
        result = self.run_command("reindex --force")
        self.assertEqual(result.returncode, 0)
        self.assertRegex(result.stdout, r"Snippets reindexed +1\b")
        with Session(self.engine) as session:
            self.assertEqual(fingerprint_perm_get(session), 128)
            blob = require_value(Snippet.get_by_name(session, "test_snippet")).minhash
            self.assertEqual(minhash_num_perm(blob), 128)

    def test_delete_by_checksum_with_confirmation(self):
        """Removing a snippet by checksum after confirmation should update the database."""
        with Session(self.engine) as session:
            snippet = Snippet.get_by_name(session, "test_snippet")
            assert snippet is not None
            checksum = snippet.checksum

        rm_result = self.run_command(f"rm --force {checksum}")
        self.assertEqual(rm_result.returncode, 0)

        with Session(self.engine) as session:
            snippet = Snippet.get_by_checksum(session, checksum)
            self.assertIsNone(snippet)

    def test_rm_takes_verified_pre_delete_backup(self):
        """``rm`` backs up before deleting; the backup still holds the snippet.

        Spec: CHANGELOG/THREAT_MODEL pin ``rm``/``clean``/``collection
        delete`` taking a verified ``db_backup_for_delete`` backup first
        (merge's equivalent is covered in test_cli_extended).  ``rm``
        without ``--no-backup`` must leave a verifiable backup containing
        the snippet being deleted, and ``--no-backup`` must write none.
        Removing the ``_backup_before_delete`` call from ``rm`` passed
        every test before this one.
        """
        from resembl.core import db_verify_backup

        with Session(self.engine) as session:
            checksum = require_value(Snippet.get_by_name(session, "test_snippet")).checksum
        backup_dir = os.path.join(os.path.dirname(self.db_name), "pre-delete")
        try:
            result = self.run_command(f"rm --force --backup-dir {backup_dir} {checksum}")
            self.assertEqual(result.returncode, 0, result.stderr)
            backups = [
                n for n in os.listdir(backup_dir) if n.startswith("assembly-") and n.endswith(".db")
            ]
            self.assertEqual(len(backups), 1, os.listdir(backup_dir))
            backup_path = os.path.join(backup_dir, backups[0])
            # The backup was taken before the delete: it verifies and
            # still contains the snippet.
            verify_engine = create_engine(f"sqlite:///{backup_path}")
            try:
                with Session(verify_engine) as verify_session:
                    check = db_verify_backup(verify_session, backup_path)
                    self.assertTrue(check["ok"], check)
                    self.assertIsNotNone(Snippet.get_by_checksum(verify_session, checksum))
            finally:
                verify_engine.dispose()
            with Session(self.engine) as session:
                self.assertIsNone(Snippet.get_by_checksum(session, checksum))
        finally:
            if os.path.isdir(backup_dir):
                for name in os.listdir(backup_dir):
                    os.unlink(os.path.join(backup_dir, name))
                os.rmdir(backup_dir)

    def test_verify_backup_leaves_the_configured_database_unopened(self):
        """``verify-backup`` reads only the backup file.

        It opened the configured database first, so with no database
        configured ``make backup-drill`` created ``assembly.db`` in the
        working directory.
        """
        from resembl.core import db_backup

        backup_dir = os.path.join(os.path.dirname(self.db_name), "backups")
        with Session(self.engine) as session:
            backup = db_backup(session, backup_dir)["backup"]
        absent = os.path.join(os.path.dirname(self.db_name), "absent.db")
        result = self.run_process(
            f"verify-backup {backup}", extra_env={"DATABASE_URL": f"sqlite:///{absent}"}
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(os.path.exists(absent))

    def test_rm_no_backup_writes_no_backup(self):
        """``rm --no-backup`` skips the pre-delete backup entirely."""
        with Session(self.engine) as session:
            checksum = require_value(Snippet.get_by_name(session, "test_snippet")).checksum
        backup_dir = os.path.join(os.path.dirname(self.db_name), "pre-delete-none")
        result = self.run_command(f"rm --force --no-backup --backup-dir {backup_dir} {checksum}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(backup_dir) and os.listdir(backup_dir))
        with Session(self.engine) as session:
            self.assertIsNone(Snippet.get_by_checksum(session, checksum))

    def test_export_command(self):
        """Test the export command."""
        with tempfile.TemporaryDirectory() as export_dir:
            result = self.run_command(f"export --force {export_dir}")
            self.assertEqual(result.returncode, 0)
            self.assertRegex(result.stdout, r"Snippets exported +1\b")

            exported_file = os.path.join(export_dir, "test_snippet.asm")
            self.assertTrue(os.path.exists(exported_file))

            with open(exported_file, encoding="utf-8") as f:
                content = f.read()
                self.assertEqual(content, "MOV EAX, 1")

    def test_export_sanitizes_portability_unsafe_names(self):
        """Names illegal on Windows filesystems must still export everywhere.

        Reserved device stems (con, aux), reserved characters (':'), and
        trailing dots would crash or misbehave on Windows; the sanitizer
        must produce a writable file for each snippet.
        """
        with Session(self.engine) as session:
            for name, code in (
                ("con", "MOV AL, 1"),
                ("aux", "MOV BL, 2"),
                ("my:name", "MOV CL, 3"),
                ("trailing.", "MOV DL, 4"),
            ):
                self.assertIsNotNone(snippet_add(session, name, code))

        with tempfile.TemporaryDirectory() as export_dir:
            result = self.run_command(f"export --force {export_dir}")
            self.assertEqual(result.returncode, 0)

            exported = sorted(f for f in os.listdir(export_dir) if f.endswith(".asm"))
            self.assertEqual(len(exported), 5)  # 4 here + setUp's test_snippet
            for fname in exported:
                stem = fname[: -len(".asm")]
                self.assertNotIn(stem.lower(), ("con", "aux"))
                self.assertFalse(fname.endswith("."), fname)
            # Each unsafe input lands under its sanitized name, read
            # back rather than inferred from the loop above: a
            # sanitizer that dropped ``my:name`` or left ``trailing.``
            # unstripped while still avoiding ``con``/``aux`` passed
            # the two checks above having produced the wrong files.
            contents = {
                fname: open(os.path.join(export_dir, fname), encoding="utf-8").read()
                for fname in exported
            }
            self.assertEqual(contents.get("_con.asm"), "MOV AL, 1")
            self.assertEqual(contents.get("_aux.asm"), "MOV BL, 2")
            self.assertEqual(contents.get("my_name.asm"), "MOV CL, 3")
            self.assertEqual(contents.get("trailing.asm"), "MOV DL, 4")

    def test_export_case_insensitive_name_collision(self):
        """Names differing only by case must not silently overwrite.

        macOS and Windows filesystems are case-insensitive: exporting two
        snippets named 'Memcpy' and 'memcpy' used to write one file.
        """
        with Session(self.engine) as session:
            self.assertIsNotNone(snippet_add(session, "Memcpy", "MOV AX, 1"))
            self.assertIsNotNone(snippet_add(session, "memcpy", "MOV BX, 2"))

        with tempfile.TemporaryDirectory() as export_dir:
            result = self.run_command(f"export --force {export_dir}")
            self.assertEqual(result.returncode, 0)

            contents = {
                fname: open(os.path.join(export_dir, fname), encoding="utf-8").read()
                for fname in os.listdir(export_dir)
                if fname.endswith(".asm")  # the export manifest is not a snippet
            }
            self.assertEqual(len(contents), 3)  # 2 here + setUp's test_snippet
            # No two exported names may fold together: 'Memcpy.asm' and
            # 'memcpy.asm' are one file on macOS and Windows, so the export
            # has to disambiguate on a case-sensitive volume too, and this is
            # the assertion a Linux-only run can see that with.
            self.assertEqual(len({fname.casefold() for fname in contents}), 3)
            self.assertIn("MOV AX, 1", contents.values())
            self.assertIn("MOV BX, 2", contents.values())

    def test_name_add_and_remove(self):
        """Test the name add and remove commands."""
        with Session(self.engine) as session:
            snippet = Snippet.get_by_name(session, "test_snippet")
            assert snippet is not None
            checksum = snippet.checksum

        result = self.run_command(f"name add {checksum} new_name")
        self.assertEqual(result.returncode, 0)

        with Session(self.engine) as session:
            snippet = require_value(Snippet.get_by_checksum(session, checksum))
            self.assertIn("new_name", snippet.name_list)

        result = self.run_command(f"name remove {checksum} new_name")
        self.assertEqual(result.returncode, 0)

        with Session(self.engine) as session:
            snippet = require_value(Snippet.get_by_checksum(session, checksum))
            self.assertNotIn("new_name", snippet.name_list)

    def test_failed_mutations_exit_nonzero_in_every_mode(self):
        """A failed name/tag mutation exits 1 regardless of --quiet/--format.

        The exit code used to be swallowed in quiet mode and JSON/CSV mode,
        so scripts running `--quiet tag add ...` saw success after a no-op.
        Output may be suppressed; the failure signal may not.
        """
        cases = (
            "name add deadbeef x",
            "name remove deadbeef x",
            "tag add deadbeef x",
            "tag remove deadbeef x",
        )
        for command in cases:
            for flag in ("--quiet", "--format json", "--format csv"):
                result = self.run_command(f"{flag} {command}")
                # Exact 1, not merely nonzero: a crash (traceback, exit 2
                # from bad usage) also exits nonzero and passed the old
                # check, hiding a broken mutation handler behind an
                # unrelated failure. JSON mode must carry the one error
                # envelope naming the unresolved checksum; text modes
                # carry the same message on stderr.
                self.assertEqual(
                    result.returncode, 1, f"'{flag} {command}' reported success: {result.stderr!r}"
                )
                self.assertNotIn("Traceback", result.stderr)
                if flag == "--format json":
                    self.assertEqual(
                        json.loads(result.stderr),
                        {
                            "error": {
                                "kind": "failure",
                                "message": (
                                    "No snippet found matching 'deadbeef'. "
                                    "Run 'resembl list' for the checksums."
                                ),
                                "hint": "",
                            }
                        },
                    )
                else:
                    self.assertEqual(
                        " ".join(result.stderr.split()),
                        "Error: No snippet found matching 'deadbeef'. "
                        "Run 'resembl list' for the checksums.",
                    )


class TestCLIConfig(BaseCLITest):
    """Tests for the `config` subcommand and environment variable overrides."""

    @staticmethod
    def _default_home_env(home: str) -> dict[str, str]:
        """Env pinning the documented ``~/.config`` default under *home*.

        Empty ``XDG_CONFIG_HOME`` pins that branch even on hosts exporting
        an XDG base dir.  ``HOME`` and ``USERPROFILE`` both point at the
        temp home because expanduser reads the first on POSIX and the
        second on Windows: with only ``HOME`` the child wrote into the
        runner's real home, so this test read a file that did not exist
        and left a config behind for later tests.
        """
        return {
            "HOME": home,
            "USERPROFILE": home,
            "XDG_CONFIG_HOME": "",
            "RESEMBL_CONFIG_DIR": "",
        }

    def test_config_set_preserves_existing_settings(self):
        """`config set` should update a single key without losing others."""
        with tempfile.TemporaryDirectory() as home:
            env = self._default_home_env(home)
            self.run_command("config set lsh_threshold 0.7", extra_env=env)
            self.run_command("config set top_n 10", extra_env=env)

            config_path = os.path.join(home, ".config", "resembl", "config.toml")
            with open(config_path, "rb") as f:
                data = tomllib.load(f)

            self.assertEqual(data.get("lsh_threshold"), 0.7)
            self.assertEqual(data.get("top_n"), 10)

    def test_config_dir_env_override(self):
        """RESEMBL_CONFIG_DIR should override the default config path."""
        with tempfile.TemporaryDirectory() as root:
            cfgdir = os.path.join(root, "long-config-" + "x" * 128)
            os.mkdir(cfgdir)
            self.run_command("config set top_n 7", extra_env={"RESEMBL_CONFIG_DIR": cfgdir})
            config_path = os.path.join(cfgdir, "config.toml")
            with open(config_path, "rb") as f:
                data = tomllib.load(f)
            self.assertEqual(data.get("top_n"), 7)

            result = self.run_command("config path", extra_env={"RESEMBL_CONFIG_DIR": cfgdir})
            self.assertEqual(result.stdout, config_path + "\n")

    def test_cache_dir_env_override(self):
        """RESEMBL_CACHE_DIR should control where legacy cache files are stored.

        The LSH index itself lives in the database; the env var applies to the
        legacy pickle cache files.
        """
        with tempfile.TemporaryDirectory() as cache_dir:
            self.run_command(
                "find --query 'MOV EAX, 1'",
                extra_env={"RESEMBL_CACHE_DIR": cache_dir},
            )
            # The index is database-backed: no pickle file should be created.
            cache_file = os.path.join(cache_dir, "lsh_0.50.pkl")
            self.assertFalse(os.path.exists(cache_file))

    def test_config_set_and_list(self):
        """`config list` should show values set via `config set`."""
        with tempfile.TemporaryDirectory() as home:
            env = self._default_home_env(home)
            self.run_command("config set lsh_threshold 0.6", extra_env=env)
            list_result = self.run_command("config list", extra_env=env)
            self.assertEqual(list_result.returncode, 0, list_result.stderr)
            # Pair key with its value on one table row: bare substrings
            # passed when lsh_threshold showed any other value that
            # contains "0.6" (e.g. a neighbouring 0.60 cell) or when
            # "top_n" appeared only inside another key's name.
            self.assertRegex(list_result.stdout, _LSH_THRESHOLD_RE)
            self.assertRegex(list_result.stdout, _TOP_N_5_RE)

    def test_config_set_invalid_key(self):
        """`config set` should reject invalid keys."""
        result = self.run_command("config set invalid_key 123")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid configuration key", result.stderr)

    def test_config_get_invalid_key(self):
        """`config get` on an unknown key fails instead of printing `None`.

        Printing the string "None" with exit 0 made a typo'd key look like a
        stored value to any script reading the output.
        """
        result = self.run_command("config get not_a_key")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Invalid configuration key", result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_config_set_invalid_value(self):
        """`config set` should reject values that don't fit the key's type."""
        for key, kind in (("top_n", "a whole number"), ("lsh_threshold", "a number")):
            with self.subTest(key=key):
                result = self.run_command(f"config set {key} abc")
                self.assertEqual(result.returncode, 2)
                self.assertIn(f"Invalid value for '{key}': expected {kind}", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_config_set_rejects_non_finite_float(self):
        """`config set` must reject nan/inf instead of persisting them.

        "nan" coerces to a float cleanly; persisted, it made every find
        score NaN (and emit invalid JSON) until the value was removed by
        hand.
        """
        with tempfile.TemporaryDirectory() as cfgdir:
            env = {"RESEMBL_CONFIG_DIR": cfgdir}
            for bad in ("nan", "inf"):
                result = self.run_command(f"config set jaccard_weight {bad}", extra_env=env)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("finite", result.stderr)
            config_path = os.path.join(cfgdir, "config.toml")
            self.assertFalse(os.path.exists(config_path))

    def test_config_set_rejects_out_of_range_value(self):
        """`config set` must reject a value outside the range the code works in.

        Type coercion alone let ``ngram_size 0`` through: the reindex it
        drives builds degenerate fingerprints (every snippet matches every
        other) and nothing reports an error at any later point.
        """
        with tempfile.TemporaryDirectory() as cfgdir:
            env = {"RESEMBL_CONFIG_DIR": cfgdir}
            for key, bad in (
                ("ngram_size", "0"),
                ("top_n", "0"),
                ("lsh_threshold", "5.0"),
                ("jaccard_weight", "2"),
            ):
                result = self.run_command(f"config set {key} {bad}", extra_env=env)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(f"Invalid value for '{key}'", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(os.path.exists(os.path.join(cfgdir, "config.toml")))

    def test_config_set_invalid_format(self):
        """`config set format` should reject values outside the render enum."""
        result = self.run_command("config set format yaml")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid value for 'format'", result.stderr)
        self.assertIn("table, json, csv", result.stderr)

    def test_config_get(self):
        """`config get` should retrieve a specific value."""
        with tempfile.TemporaryDirectory() as home:
            env = self._default_home_env(home)
            self.run_command("config set top_n 15", extra_env=env)
            result = self.run_command("config get top_n", extra_env=env)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), "15")

    def test_config_get_nonexistent_key(self):
        """`config get` on a nonexistent key should show the default."""
        with tempfile.TemporaryDirectory() as home:
            env = self._default_home_env(home)
            result = self.run_command("config get top_n", extra_env=env)
            self.assertEqual(result.returncode, 0)
            # Exact default, not substring: "5" also matches 15/50/5.x,
            # so a default drifting to 15 passed as "5".
            self.assertEqual(result.stdout.strip(), "5")

    def test_config_unset(self):
        """`config unset` should remove a key from the config file."""
        with tempfile.TemporaryDirectory() as home:
            env = self._default_home_env(home)
            self.run_command("config set top_n 20", extra_env=env)
            result = self.run_command("config unset top_n", extra_env=env)
            self.assertEqual(result.returncode, 0)

            list_result = self.run_command("config list", extra_env=env)
            self.assertEqual(list_result.returncode, 0, list_result.stderr)
            # The unset key falls back to its default row (5): the old
            # ``assertNotIn("20")`` also passed when "20" was absent
            # because the whole top_n row vanished, not because the
            # unset fell back to the default.
            self.assertRegex(list_result.stdout, _TOP_N_5_RE)
            self.assertNotRegex(list_result.stdout, _TOP_N_20_RE)


class TestCLIOptions(BaseCLITest):
    """Tests for global command-line options like --quiet and --no-color."""

    def test_invocations_have_independent_state(self):
        """Quiet and output choices from one invocation cannot leak to the next."""
        with patch.object(
            subprocess, "run", side_effect=AssertionError("unexpected CLI subprocess")
        ):
            quiet = self.run_command("--quiet --format json stats")
            self.assertEqual(quiet.returncode, 0, quiet.stderr)
            self.assertEqual(quiet.stdout, "")
            normal = self.run_command("stats")
            self.assertEqual(normal.returncode, 0, normal.stderr)
            self.assertIn("Number of snippets", normal.stdout)

    def test_quiet_option(self):
        """Test that --quiet suppresses informational output."""
        result = self.run_command("--quiet stats")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")

    def test_no_color_flag(self):
        """Test that the --no-color flag disables colored output."""
        with Session(self.engine) as session:
            snippet_add(session, "snippet2", "MOV EBX, 2")
            s1 = Snippet.get_by_name(session, "test_snippet")
            s2 = Snippet.get_by_name(session, "snippet2")

        result = self.run_command(
            f"--no-color compare {require_value(s1).checksum} {require_value(s2).checksum}"
        )
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("\033[1m", result.stdout)

    def test_version_flag_needs_no_subcommand(self):
        """`--version` answers on its own, before the database is opened."""
        result = self.run_command("--version", extra_env={"DATABASE_URL": "not-a-url"})
        self.assertEqual(result.returncode, 0)
        self.assertRegex(result.stdout.strip(), _RESEMBL_VERSION_RE)

    def test_unknown_format_is_a_usage_error(self):
        """An unrenderable --format must not fall through to a table render."""
        result = self.run_command("--format yaml stats")
        self.assertEqual(result.returncode, 2)
        self.assertIn("table, json, csv", result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_invalid_range_is_a_usage_error(self):
        """A malformed --range reports the flag and exits 2, not 1."""
        result = self.run_command("list --range 5")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--range", result.stderr)

    def test_find_reads_a_piped_query(self):
        """A redirected stdin is the query when --query/--file are absent."""
        result = self.run_command("find", input_data="MOV EAX, 1")
        self.assertEqual(result.returncode, 0)
        self.assertIn("1 candidate ranked by hybrid score (0 to 100).", result.stdout)
        self.assertIn("test_snippet", result.stdout)

    def test_find_without_a_query_is_a_usage_error(self):
        """No query anywhere exits 2 (the command line is wrong, not the run)."""
        result = self.run_command("find", input_data="")
        self.assertEqual(result.returncode, 2)
        self.assertIn("No query provided", result.stderr)

    def test_logs_stay_off_stdout(self):
        """A warning raised mid-run must not corrupt a machine-readable stream.

        The config loader warns about values it ignores; with the log on
        stdout that warning landed inside the JSON a script parses.
        """
        with tempfile.TemporaryDirectory() as cfgdir:
            with open(os.path.join(cfgdir, "config.toml"), "w", encoding="utf-8") as f:
                f.write('lsh_threshold = "nonsense"\n')
            env = {"RESEMBL_CONFIG_DIR": cfgdir}
            result = self.run_process("--format json stats", extra_env=env)
        self.assertEqual(result.returncode, 0)
        self.assertIn("lsh_threshold", result.stderr)
        self.assertIn("num_snippets", json.loads(result.stdout))


class TestCLIImport(BaseCLITest):
    """Tests for the import command."""

    def test_import_nonexistent_directory_fails_loudly(self):
        """Importing from a missing directory errors instead of a silent no-op success."""
        result = self.run_command("import /nonexistent/resembl_dir --force")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Directory not found", result.stderr)

    def test_import_counts_only_new_snippets(self):
        """Re-importing the same files should report 0 new snippets."""
        with tempfile.TemporaryDirectory() as import_dir:
            file_path = os.path.join(import_dir, "existing.asm")
            with open(file_path, "w", encoding="utf-8") as f:
                f.write("PUSH EBP; MOV EBP, ESP; POP EBP; RET")

            result = self.run_command(f"--format json import --force {import_dir}")
            self.assertEqual(result.returncode, 0)
            import json

            data = json.loads(result.stdout)
            self.assertEqual(data["num_imported"], 1)

            # Second import of the same file - should report 0 new snippets
            result = self.run_command(f"--format json import --force {import_dir}")
            self.assertEqual(result.returncode, 0)
            data = json.loads(result.stdout)
            self.assertEqual(data["num_imported"], 0)

    def test_import_jobs_zero_imports_sequentially(self):
        """`--jobs 0` means sequential in-process import, not "skip everything".

        A jobs count below 1 used to fall into the empty-directory branch and
        mark every readable file as skipped, importing nothing.
        """
        import json

        with tempfile.TemporaryDirectory() as import_dir:
            for i in range(3):
                file_path = os.path.join(import_dir, f"s{i}.asm")
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(f"MOV R{i}, {i}\nRET")

            result = self.run_command(f"--format json import --force --jobs 0 {import_dir}")
            self.assertEqual(result.returncode, 0)
            data = json.loads(result.stdout)
            self.assertEqual(data["num_imported"], 3)
            self.assertNotIn("skipped", data)

    def test_import_matches_extension_case_insensitively(self):
        """UPPERCASE extensions must import on every platform.

        The old glob patterns were folded by os.path.normcase on Windows
        but matched verbatim on Linux/macOS, so a directory of FOO.ASM
        files imported everything there and zero files here.
        """
        import json

        with tempfile.TemporaryDirectory() as import_dir:
            for fname, code in (
                ("UPPER.ASM", "MOV AX, 1; RET"),
                ("mixed.Txt", "MOV BX, 2; RET"),
            ):
                with open(os.path.join(import_dir, fname), "w", encoding="utf-8") as f:
                    f.write(code)

            result = self.run_command(f"--format json import --force --jobs 0 {import_dir}")
            self.assertEqual(result.returncode, 0)
            data = json.loads(result.stdout)
            self.assertEqual(data["num_imported"], 2)
            self.assertNotIn("skipped", data)

    def test_import_long_s_extension_is_not_asm(self):
        """ASCII-only fold: A + long s + M must not pass as .asm."""
        import json

        with tempfile.TemporaryDirectory() as import_dir:
            with open(os.path.join(import_dir, "real.asm"), "w", encoding="utf-8") as f:
                f.write("MOV AX, 1; RET")
            with open(os.path.join(import_dir, "fake.A\u017fM"), "w", encoding="utf-8") as f:
                f.write("MOV BX, 2; RET")
            result = self.run_command(f"--format json import --force --jobs 0 {import_dir}")
            self.assertEqual(result.returncode, 0)
            data = json.loads(result.stdout)
            self.assertEqual(data["num_imported"], 1)

    def test_parallel_import_matches_sequential_bytes_and_order(self):
        """Pooled ``--jobs 2`` import equals ``--jobs 0`` byte-for-byte, in order.

        Worker bands must produce exactly the one-thread result: same
        rows, same stored fingerprint bytes per checksum, and rows
        written in sorted-file order (the replay contract in
        ``resembl.cli`` - pooled results are consumed in submission
        order, never completion order). A counting thread pool stands
        in for the process pool: the submit/wait/in-order-consumption
        path is executor-agnostic, real completion races still occur,
        and the assertions run where spawn pool construction is
        unavailable (there the CLI silently falls back to sequential,
        comparing the code with itself). The counter proves every job
        was submitted to the pool exactly once (7 files, 7 submissions —
        at least as many passed on a duplicate) and the pooled path
        ran (>1 distinct pool thread — fallback compares itself).
        Both destinations are pre-seeded with the same ``test_snippet``
        row (included in the snapshot), so an unwritten or overwritten
        row shows; a sequential import of the same files into a second
        scratch database supplies the reference bytes.
        """
        import json
        from concurrent.futures import ThreadPoolExecutor as _ThreadPoolExecutor

        def _snapshot(db_path):
            # One engine, one connection: the rowid-ordered names the
            # order pin needs come from the same fetch as the sorted
            # snapshot rows, so each database is opened once instead of
            # twice (and its names JSON parsed once instead of twice).
            engine = create_engine(f"sqlite:///{db_path}")
            try:
                with Session(engine) as session:
                    session.expire_all()
                    # ty: sqlmodel's exec overloads reject a text() statement
                    # (pre-existing at HEAD); connection execute keeps the
                    # rowid ordering this helper exists to pin.
                    rows = (
                        session.connection()
                        .exec_driver_sql(
                            "SELECT checksum, names, minhash FROM snippet ORDER BY rowid"
                        )
                        .all()
                    )
                snapshot = sorted((cs, names, bytes(blob)) for cs, names, blob in rows)
                ordered = [
                    name
                    for name in (json.loads(names)[0] for _cs, names, _blob in rows)
                    if name != "test_snippet"
                ]
                return snapshot, ordered
            finally:
                engine.dispose()

        def _import_into(db_path, jobs):
            engine = create_engine(f"sqlite:///{db_path}")
            SQLModel.metadata.create_all(engine)
            with Session(engine) as seed:
                snippet_add(seed, "test_snippet", "MOV EAX, 1")
            engine.dispose()
            import threading

            submitted_args: list[tuple] = []
            pool_thread_idents: set[int] = set()
            submitted_lock = threading.Lock()
            # The first two jobs meet here, so one thread cannot run both.
            both_threads = threading.Barrier(2, timeout=30)
            started = itertools.count()

            class _CountingExecutor(_ThreadPoolExecutor):
                # pylint: disable=arguments-differ
                def submit(self, fn, *args, **kwargs):
                    # Recording lives in the factory wrapper below: it
                    # forwards no job arg to this method (the wrapped
                    # callable already carries it), so appending here
                    # recorded empty tuples -- count only, no identity.
                    return super().submit(fn, *args, **kwargs)

                # pylint: enable=arguments-differ

            def _record_thread(fn_with_arg):
                fn, arg = fn_with_arg

                def _run(arg=arg, fn=fn):
                    with submitted_lock:
                        pool_thread_idents.add(threading.get_ident())
                        first_two = next(started) < 2
                    if first_two:
                        both_threads.wait()
                    return fn(arg)

                return _run

            def _pool_factory(*_args, **kwargs):
                kwargs.pop("mp_context", None)
                executor = _CountingExecutor(**kwargs)
                real_submit = executor.submit

                def submit(fn, *args, **kwargs):  # pylint: disable=unused-argument
                    # Record the job arg itself (the (path, ngram, perm)
                    # tuple), not the forwarded remainder, so the
                    # every-job-once identity pin below can see which
                    # file each submission carried.
                    with submitted_lock:
                        submitted_args.append(args)
                    return real_submit(_record_thread((fn, args[0] if args else None)), *args[1:])

                executor.submit = submit
                return executor

            pool_patch = (
                patch("resembl.cli.ProcessPoolExecutor", _pool_factory) if jobs > 0 else None
            )
            if pool_patch is not None:
                pool_patch.start()
            try:
                with isolated_cli_database():
                    env = {"DATABASE_URL": f"sqlite:///{db_path}"}
                    args = [
                        "--format",
                        "json",
                        "import",
                        "--force",
                        "--jobs",
                        str(jobs),
                        import_dir,
                    ]
                    result = Context().run(
                        CliRunner().invoke,
                        cast("Command", self.cli_command),
                        args,
                        env=env,
                        catch_exceptions=False,
                    )
            finally:
                if pool_patch is not None:
                    pool_patch.stop()
            return result, submitted_args, pool_thread_idents

        with tempfile.TemporaryDirectory() as work_dir:
            import_dir = os.path.join(work_dir, "src")
            os.makedirs(import_dir)
            file_count = 7
            for i in range(file_count):
                with open(os.path.join(import_dir, f"s{i}.asm"), "w", encoding="utf-8") as f:
                    f.write(f"MOV EAX, {i}\nMOV EBX, {i * 7}\nRET")
            seq_db = os.path.join(work_dir, "seq.db")
            par_db = os.path.join(work_dir, "par.db")
            seq_result, _, _ = _import_into(seq_db, jobs=0)
            self.assertEqual(seq_result.exit_code, 0, seq_result.output)
            par_result, submitted_args, pool_thread_idents = _import_into(par_db, jobs=2)
            self.assertEqual(par_result.exit_code, 0, par_result.output)
            self.assertEqual(len(submitted_args), file_count, "every job must run exactly once")
            # Count alone passes a replayed band beside a dropped job
            # (same total, wrong identities): pin the submitted paths
            # themselves, as the PG reindex twin does for its bands.
            submitted_paths = [args[0][0] for args in submitted_args]
            self.assertEqual(len(set(submitted_paths)), file_count, "a job ran in two bands")
            self.assertEqual(
                [os.path.basename(p) for p in submitted_paths],
                [f"s{i}.asm" for i in range(file_count)],
                "parallel path submitted jobs do not cover every file once, in order",
            )
            self.assertGreater(len(pool_thread_idents), 1, "banded path fell back to one thread")
            seq_data = json.loads(seq_result.output)
            par_data = json.loads(par_result.output)
            self.assertEqual(par_data["num_imported"], file_count)
            self.assertEqual(par_data["num_imported"], seq_data["num_imported"])
            seq_rows, seq_names = _snapshot(seq_db)
            par_rows, par_names = _snapshot(par_db)
            self.assertEqual(par_rows, seq_rows)
            self.assertEqual(len(par_rows), file_count + 1)
            self.assertEqual(par_names, [f"s{i}" for i in range(file_count)])
            self.assertEqual(par_names, seq_names)

            # One allowed CPU: the banded output must still equal the
            # one-thread bytes when the process may run on a single
            # core (``taskset``/cgroup affinity), where ``--jobs 2``
            # bands oversubscribe the one core.  ``available_cpu_count``
            # caps the default, but an explicit ``--jobs 2`` still runs
            # the pooled path there; the proof above only ran unpinned,
            # so a banding fault that appears only when the workers are
            # time-sliced onto one core (or an affinity fallback to
            # ``os.cpu_count()``) would pass it.  Re-run pinned to one
            # CPU when the platform allows narrowing the mask; where
            # it does not, the unpinned proof above is the contract.
            sched = getattr(os, "sched_getaffinity", None)
            sched_set = getattr(os, "sched_setaffinity", None)
            if callable(sched) and callable(sched_set):
                try:
                    allowed = sched(0)
                except OSError:
                    allowed = set()
                if len(allowed) > 1:
                    pinned_db = os.path.join(work_dir, "pinned.db")
                    saved = set(allowed)
                    try:
                        sched_set(0, {min(allowed)})
                        pinned_result, pinned_submitted, _pinned_threads = _import_into(
                            pinned_db, jobs=2
                        )
                    finally:
                        sched_set(0, saved)
                    self.assertEqual(pinned_result.exit_code, 0, pinned_result.output)
                    self.assertEqual(
                        len(pinned_submitted), file_count, "every job must run exactly once"
                    )
                    # Count alone passes a replayed band beside a dropped
                    # tail on the time-sliced core: pin the submitted
                    # path identities themselves, in order, as the
                    # unpinned leg above does. (Thread idents cannot be
                    # pinned here: two pool threads on one core are
                    # scheduled, not guaranteed to both take a job.)
                    pinned_paths = [args[0][0] for args in pinned_submitted]
                    self.assertEqual(
                        len(set(pinned_paths)),
                        file_count,
                        "pinned: a job ran in two bands",
                    )
                    self.assertEqual(
                        [os.path.basename(p) for p in pinned_paths],
                        [f"s{i}.asm" for i in range(file_count)],
                        "pinned: banded jobs do not cover every file once, in order",
                    )
                    pinned_rows, pinned_names = _snapshot(pinned_db)
                    self.assertEqual(pinned_rows, seq_rows, "pinned one-CPU banded bytes differ")
                    self.assertEqual(pinned_names, par_names)

    def test_parallel_import_rejected_in_refilled_window_matches_sequential(self):
        """A rejected file inside a refilled pool window must not shift later rows.

        The pooled import in
        ``test_parallel_import_matches_sequential_bytes_and_order``
        uses 7 files at ``--jobs 2``: the window refills only a few
        times and every file is accepted, so a refill fault that
        applies a rejected (empty) result -- or drops the next
        accepted row when the window slides past a skip -- has no
        rejected slot to hide behind.  Here 13 files at ``--jobs 2``
        force several window refills, with one empty (hence skipped)
        file mid-sequence: pooled bytes, row order, and counts must
        equal the sequential import exactly, every job must be
        submitted exactly once, and more than one pool thread must
        run (else the banded path fell back and compared the
        one-thread code with itself).  Both destinations are seeded
        with the same ``test_snippet`` row, so a missing or extra
        row shows in the rowid-ordered snapshot.
        """
        import json
        from concurrent.futures import ThreadPoolExecutor as _ThreadPoolExecutor

        def _snapshot(db_path):
            engine = create_engine(f"sqlite:///{db_path}")
            try:
                with Session(engine) as session:
                    session.expire_all()
                    rows = (
                        session.connection()
                        .exec_driver_sql(
                            "SELECT checksum, names, minhash FROM snippet ORDER BY rowid"
                        )
                        .all()
                    )
                snapshot = sorted((cs, names, bytes(blob)) for cs, names, blob in rows)
                ordered = [
                    name
                    for name in (json.loads(names)[0] for _cs, names, _blob in rows)
                    if name != "test_snippet"
                ]
                return snapshot, ordered
            finally:
                engine.dispose()

        def _import_into(db_path, jobs):
            engine = create_engine(f"sqlite:///{db_path}")
            SQLModel.metadata.create_all(engine)
            with Session(engine) as seed:
                snippet_add(seed, "test_snippet", "MOV EAX, 1")
            engine.dispose()
            import threading

            submitted_args: list[tuple] = []
            pool_thread_idents: set[int] = set()
            submitted_lock = threading.Lock()
            # The first two jobs meet here, so one thread cannot run both.
            both_threads = threading.Barrier(2, timeout=30)
            started = itertools.count()

            class _CountingExecutor(_ThreadPoolExecutor):
                # pylint: disable=arguments-differ
                def submit(self, fn, *args, **kwargs):
                    # Recording lives in the factory wrapper below: it
                    # forwards no job arg to this method (the wrapped
                    # callable already carries it), so appending here
                    # recorded empty tuples -- count only, no identity.
                    return super().submit(fn, *args, **kwargs)

                # pylint: enable=arguments-differ

            def _record_thread(fn_with_arg):
                fn, arg = fn_with_arg

                def _run(arg=arg, fn=fn):
                    with submitted_lock:
                        pool_thread_idents.add(threading.get_ident())
                        first_two = next(started) < 2
                    if first_two:
                        both_threads.wait()
                    return fn(arg)

                return _run

            def _pool_factory(*_args, **kwargs):
                kwargs.pop("mp_context", None)
                executor = _CountingExecutor(**kwargs)
                real_submit = executor.submit

                def submit(fn, *args, **kwargs):  # pylint: disable=unused-argument
                    # Record the job arg itself (the (path, ngram, perm)
                    # tuple), not the forwarded remainder, so the
                    # every-job-once identity pin below can see which
                    # file each submission carried.
                    with submitted_lock:
                        submitted_args.append(args)
                    return real_submit(_record_thread((fn, args[0] if args else None)), *args[1:])

                executor.submit = submit
                return executor

            pool_patch = (
                patch("resembl.cli.ProcessPoolExecutor", _pool_factory) if jobs > 0 else None
            )
            if pool_patch is not None:
                pool_patch.start()
            try:
                with isolated_cli_database():
                    env = {"DATABASE_URL": f"sqlite:///{db_path}"}
                    args = [
                        "--format",
                        "json",
                        "import",
                        "--force",
                        "--jobs",
                        str(jobs),
                        import_dir,
                    ]
                    result = Context().run(
                        CliRunner().invoke,
                        cast("Command", self.cli_command),
                        args,
                        env=env,
                        catch_exceptions=False,
                    )
            finally:
                if pool_patch is not None:
                    pool_patch.stop()
            return result, submitted_args, pool_thread_idents

        with tempfile.TemporaryDirectory() as work_dir:
            import_dir = os.path.join(work_dir, "src")
            os.makedirs(import_dir)
            file_count = 13
            rejected_index = 5
            for i in range(file_count):
                body = "" if i == rejected_index else f"MOV EAX, {i}\nMOV EBX, {i * 7}\nRET"
                with open(os.path.join(import_dir, f"s{i:02d}.asm"), "w", encoding="utf-8") as f:
                    f.write(body)
            seq_db = os.path.join(work_dir, "seq.db")
            par_db = os.path.join(work_dir, "par.db")
            seq_result, _, _ = _import_into(seq_db, jobs=0)
            self.assertEqual(seq_result.exit_code, 0, seq_result.output)
            par_result, submitted_args, pool_thread_idents = _import_into(par_db, jobs=2)
            self.assertEqual(par_result.exit_code, 0, par_result.output)
            self.assertEqual(len(submitted_args), file_count, "every job must run exactly once")
            # Same identity pin as the happy-path twin: a refilled
            # window that replays one job beside a dropped one keeps
            # the count above while shifting every later row.
            submitted_paths = [args[0][0] for args in submitted_args]
            self.assertEqual(len(set(submitted_paths)), file_count, "a job ran in two bands")
            self.assertEqual(
                [os.path.basename(p) for p in submitted_paths],
                [f"s{i:02d}.asm" for i in range(file_count)],
                "parallel path submitted jobs do not cover every file once, in order",
            )
            self.assertGreater(len(pool_thread_idents), 1, "banded path fell back to one thread")
            seq_data = json.loads(seq_result.output)
            par_data = json.loads(par_result.output)
            accepted = file_count - 1
            self.assertEqual(seq_data["num_imported"], accepted)
            self.assertEqual(seq_data.get("skipped"), 1)
            self.assertEqual(par_data["num_imported"], seq_data["num_imported"])
            self.assertEqual(par_data.get("skipped"), seq_data.get("skipped"))
            seq_rows, seq_names = _snapshot(seq_db)
            par_rows, par_names = _snapshot(par_db)
            self.assertEqual(par_rows, seq_rows)
            self.assertEqual(len(par_rows), accepted + 1)
            expected_names = [f"s{i:02d}" for i in range(file_count) if i != rejected_index]
            self.assertEqual(par_names, expected_names)
            self.assertEqual(par_names, seq_names)

    def test_import_directory_without_snippets_fails_loudly(self):
        """A directory holding no .asm/.txt files is a wrong path, not a 0-snippet import."""
        with tempfile.TemporaryDirectory() as import_dir:
            with open(os.path.join(import_dir, "readme.md"), "w", encoding="utf-8") as f:
                f.write("not assembly")

            result = self.run_command(f"--format json import --force {import_dir}")
            self.assertEqual(result.returncode, 1)
            self.assertIn("No .asm or .txt files found", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_import_single_file(self):
        """A single .asm file is importable directly, not answered with 'Directory not found'."""
        import json

        with tempfile.TemporaryDirectory() as import_dir:
            file_path = os.path.join(import_dir, "one.asm")
            with open(file_path, "w", encoding="utf-8") as f:
                f.write("PUSH EBP; MOV EBP, ESP; POP EBP; RET")

            result = self.run_command(f"--format json import --force {file_path}")
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["num_imported"], 1)

            listed = self.run_command("--format json list")
            names = [name for row in json.loads(listed.stdout)["items"] for name in row["names"]]
            self.assertIn("one", names)

    def test_list_reversed_range_fails_cleanly(self):
        """`--range start-end` with start > end errors instead of a
        backend-dependent negative LIMIT."""
        result = self.run_command("list --range 4-2")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Invalid --range", result.stderr)

    def test_unresolved_checksum_exits_nonzero(self):
        """Commands taking a checksum must fail loudly when it doesn't resolve.

        `version`, `collection add`, and `collection remove` printed the
        error but exited 0 (unlike show/rm/name/tag), so scripts saw success.
        """
        for command in (
            "version deadbeef00",
            "collection add mycoll deadbeef00",
            "collection remove deadbeef00",
        ):
            result = self.run_command(command)
            self.assertNotEqual(result.returncode, 0, command)
            self.assertIn("No snippet found", result.stderr)


class TestCLIAddSnippet(BaseCLITest):
    """Tests focused on edge cases for the `add` command."""

    def test_add_snippet_with_no_name(self):
        """Test that a snippet can be added with no name."""
        self.run_command("add '' 'MOV ECX, 3'")
        with Session(self.engine) as session:
            snippets = session.exec(select(Snippet).where(Snippet.code == "MOV ECX, 3")).all()
            self.assertEqual(len(snippets), 1)
            self.assertEqual(snippets[0].name_list, [])

    def test_add_multiple_snippets_with_no_name(self):
        """Test that multiple snippets can be added with no name."""
        self.run_command("add '' 'MOV EDX, 4'")
        self.run_command("add '' 'MOV ESI, 5'")
        with Session(self.engine) as session:
            snippets = session.exec(select(Snippet).where(Snippet.names == "[]")).all()
            self.assertEqual(len(snippets), 2)

    def test_add_multiple_snippets_with_same_name(self):
        """Test that multiple snippets can be added with the same name."""
        self.run_command("add same_name 'MOV EDI, 6'")
        self.run_command("add same_name 'MOV EBP, 7'")
        with Session(self.engine) as session:
            snippets = session.exec(select(Snippet).where(Snippet.names == '["same_name"]')).all()
            self.assertEqual(len(snippets), 2)


class TestFormatCreatedAt(unittest.TestCase):
    """Tests for local-zone rendering of stored UTC timestamps."""

    TOKYO = ZoneInfo("Asia/Tokyo")
    WARSAW = ZoneInfo("Europe/Warsaw")
    UTC = ZoneInfo("UTC")

    def test_utc_value_rendered_in_target_zone(self):
        """A stored UTC instant is shown at the viewer's wall-clock time."""
        self.assertEqual(
            _format_created_at("2024-06-01T15:00:00+00:00", "%Y-%m-%d %H:%M", self.TOKYO),
            "2024-06-02 00:00",
        )

    def test_date_shifts_across_zones(self):
        """The calendar date must come from the display zone, not the stored one.

        Slicing the raw string (the old behavior) shows 2024-06-01 even for a
        viewer in Tokyo, whose wall clock already reads June 2nd.
        """
        self.assertEqual(
            _format_created_at("2024-06-01T15:00:00+00:00", "%Y-%m-%d", self.UTC),
            "2024-06-01",
        )
        self.assertEqual(
            _format_created_at("2024-06-01T15:00:00+00:00", "%Y-%m-%d", self.TOKYO),
            "2024-06-02",
        )

    def test_naive_interpreted_as_utc(self):
        """Legacy naive values are treated as UTC, never as local time."""
        self.assertEqual(
            _format_created_at("2024-06-01T23:30:00", "%Y-%m-%dT%H:%M%z", self.TOKYO),
            "2024-06-02T08:30+0900",
        )

    def test_unparseable_shown_verbatim(self):
        """Garbage from a foreign database is displayed without crashing."""
        self.assertEqual(_format_created_at("not-a-date", "%Y-%m-%d", self.TOKYO), "not-a-date")

    def test_null_renders_empty(self):
        """A NULL created_at column has no instant to show, and must not crash."""
        self.assertEqual(_format_created_at(None, "%Y-%m-%d", self.TOKYO), "")

    def test_date_only_shown_verbatim_not_shifted(self):
        """A bare date is not an instant: it must not shift a day by zone.

        Converting ``2024-06-01`` as midnight UTC shows ``2024-05-31`` in
        Los Angeles; the stored value names no time of day, so it is shown
        as written.
        """
        self.assertEqual(
            _format_created_at("2024-06-01", "%Y-%m-%d", ZoneInfo("America/Los_Angeles")),
            "2024-06-01",
        )

    def test_spring_forward_gap_is_skipped(self):
        """A UTC instant inside a zone's DST gap renders at the shifted wall time.

        2024-03-31 01:30Z is 03:30 in Warsaw: local 02:00-03:00 does not exist
        that day, so no correct conversion can place the instant there.
        """
        self.assertEqual(
            _format_created_at("2024-03-31T01:30:00+00:00", "%Y-%m-%d %H:%M %z", self.WARSAW),
            "2024-03-31 03:30 +0200",
        )

    def test_fall_back_repeated_hour_keeps_offset(self):
        """A UTC instant inside a zone's repeated hour carries that hour's offset.

        2024-10-27 00:30Z is 02:30 in Warsaw, the first of the two 02:30s
        (CEST, +0200), not the second (CET, +0100) an offset-free guess would
        produce.
        """
        self.assertEqual(
            _format_created_at("2024-10-27T00:30:00+00:00", "%Y-%m-%d %H:%M %z", self.WARSAW),
            "2024-10-27 02:30 +0200",
        )

    def test_default_zone_is_system_local(self):
        """Without an explicit zone the system local zone is used."""
        value = "2024-06-01T00:00:00+00:00"
        expected = datetime.fromisoformat(value).astimezone().strftime("%Y-%m-%d %H:%M %z")
        self.assertEqual(_format_created_at(value, "%Y-%m-%d %H:%M %z"), expected)


class TestZoneGet(unittest.TestCase):
    """Tests for the ``--tz`` zone resolver."""

    def test_named_zone_resolves(self):
        self.assertEqual(_zone_get("Europe/Warsaw"), ZoneInfo("Europe/Warsaw"))

    def test_none_keeps_the_local_zone(self):
        self.assertIsNone(_zone_get(None))

    def test_fixed_offset_refused(self):
        """A fixed offset names one instant of the year, so it is not a zone."""
        for name in ("+02:00", "-05:00", "UTC+2"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                _zone_get(name)

    def test_unknown_zone_refused(self):
        with self.assertRaises(ValueError):
            _zone_get("Mars/Olympus_Mons")

    def test_named_zone_resolves_without_a_system_tzdb(self):
        """Zones resolve on a host with no system IANA database.

        Linux and macOS read zones from /usr/share/zoneinfo; Windows ships
        no such database, and ``zoneinfo`` falls back to the ``tzdata``
        package there.  A runtime dependency the package once declared
        dev-only meant ``--tz Europe/Warsaw`` answered "not a known IANA
        time zone" for every installed Windows user, so the fallback is
        pinned here: with the system search path emptied (exactly what
        Windows reports) the documented zones must still resolve, through
        ``tzdata``.
        """
        original = zoneinfo.TZPATH
        try:
            zoneinfo.reset_tzpath([])
            self.assertEqual(zoneinfo.TZPATH, ())
            self.assertEqual(_zone_get("Europe/Warsaw"), ZoneInfo("Europe/Warsaw"))
            self.assertEqual(_zone_get("Asia/Tokyo"), ZoneInfo("Asia/Tokyo"))
            # An unknown name is still refused rather than silently falling
            # back to whatever the host database happens to hold.
            with self.assertRaises(ValueError):
                _zone_get("Mars/Olympus_Mons")
        finally:
            zoneinfo.reset_tzpath(original)


class TestTimezoneOption(BaseCLITest):
    """``--tz`` decides the zone printed timestamps are rendered in."""

    def test_tz_shifts_the_printed_date(self):
        """The same stored instant prints a different date per zone."""
        env = {"RESEMBL_NOW": "2024-06-01T23:30:00+00:00"}
        result = self.run_command("collection create zoned", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        warsaw = self.run_command("--tz Europe/Warsaw collection list", extra_env=env)
        tokyo = self.run_command("--tz Asia/Tokyo collection list", extra_env=env)
        self.assertEqual(warsaw.returncode, 0, warsaw.stderr)
        self.assertEqual(tokyo.returncode, 0, tokyo.stderr)
        self.assertIn("2024-06-02", warsaw.stdout)
        self.assertIn("2024-06-02", tokyo.stdout)

    def test_tz_before_the_stored_date(self):
        """A zone behind UTC can print the previous calendar day."""
        self.run_command(
            "collection create zoned", extra_env={"RESEMBL_NOW": "2024-06-02T00:30:00+00:00"}
        )
        result = self.run_command("--tz America/Los_Angeles collection list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2024-06-01", result.stdout)

    def test_unknown_zone_exits_2(self):
        """An unknown zone is a usage error, not a silent local-zone fallback."""
        result = self.run_command("--tz Mars/Olympus_Mons collection list")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not a known IANA time zone", result.stderr)

    def test_fixed_offset_exits_2(self):
        """A fixed offset is refused: it cannot follow a DST transition."""
        result = self.run_command("--tz +02:00 collection list")
        self.assertEqual(result.returncode, 2)
        self.assertIn("fixed offset", result.stderr)


class TestResolveChecksum(unittest.TestCase):
    """Unit tests for the checksum-prefix resolver's LIKE handling."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = create_engine(f"sqlite:///{tmp.name}/test.db")
        # After tmp.cleanup, so it runs first: Windows refuses to remove a
        # directory holding a database file whose handle is still open.
        self.addCleanup(self.engine.dispose)
        SQLModel.metadata.create_all(self.engine)

    def test_wildcard_prefix_matches_nothing(self):
        """LIKE metacharacters in a prefix are matched literally.

        Checksums are hex, so "%"/"_" can never be a real prefix: unescaped,
        "%" matched every row and resolved (e.g. for ``rm``) to an arbitrary
        snippet instead of reporting that no snippet matches.
        """
        from resembl import cli

        with Session(self.engine) as session:
            snippet = snippet_add(session, "t1", "MOV EAX, 1")
            old_session = getattr(cli.state, "session", None)
            cli.state.session = session
            try:
                for garbage in ("%", "_", "%%", "_%", "%_"):
                    self.assertIsNone(cli._resolve_checksum(garbage), garbage)
                # A literal underscore inside a longer garbage prefix too.
                self.assertIsNone(cli._resolve_checksum(f"{require_value(snippet).checksum[:4]}_%"))
                # Real prefixes keep resolving.
                self.assertEqual(
                    cli._resolve_checksum(require_value(snippet).checksum[:8]),
                    require_value(snippet).checksum,
                )
            finally:
                if old_session is None:
                    del cli.state.session
                else:
                    cli.state.session = old_session


class _StubContext:
    """The slice of ``typer.Context`` the main callback reads."""

    invoked_subcommand: str | None = "list"


class _RecordingSession:
    """A stand-in for the session the callback opens, tracking its close."""

    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class TestSessionLifecycle(unittest.TestCase):
    """The session the main callback opens is released, not just pooled.

    Registering ``state.session.close`` as the exit hook ran once per
    callback, and each registration held a strong reference to its own
    session: a process driving the CLI repeatedly (a test harness, an
    embedding script) kept every earlier session alive, each holding a
    checked-out connection, and grew the exit-hook registry without bound.
    """

    def setUp(self):
        self.addCleanup(cli._close_active_session)
        self.addCleanup(setattr, cli, "_active_session", None)

    def _run_callback(self):
        """Run the main callback against a recording session; return it."""
        session = _RecordingSession()
        with (
            patch.object(cli, "Session", return_value=session),
            patch.object(cli, "db_create"),
            patch("resembl.database.get_engine"),
        ):
            cli.app_callback(
                cast("typer.Context", _StubContext()), False, False, False, None, False, None
            )
        return session

    def test_a_new_callback_closes_the_previous_session(self):
        first = self._run_callback()
        self.assertFalse(first.closed)
        second = self._run_callback()
        self.assertTrue(first.closed, "the previous session was never released")
        self.assertIs(cli.state.session, second)

    def test_the_exit_hook_registers_once_per_process(self):
        """Callbacks never register; the one import-time hook closes the session.

        ``register.assert_not_called()`` alone passed if the import-time
        ``atexit.register(_release_database)`` line were deleted:
        nothing would close the active session at exit, which is the
        whole point of the single stable callable.  Drive that callable
        itself and pin both halves.
        """
        with patch("atexit.register") as register:
            self._run_callback()
            self._run_callback()
        register.assert_not_called()
        session = self._run_callback()
        self.assertIs(cli.state.session, session)
        cli._close_active_session()
        self.assertTrue(session.closed, "the exit hook did not close the active session")
        # The closer clears its own tracker (``_active_session``), so a
        # second call cannot close the same session twice; ``state.session``
        # is rebound by the next callback, not cleared here.
        self.assertIsNone(cli._active_session)
        cli._close_active_session()  # second call is a no-op, never raises

    def test_a_finished_command_leaves_its_rows_in_the_database_file(self):
        """No ``-wal`` file stays behind: a copy of the database file alone has the rows."""
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "one.asm"
            source.write_text("push ebp\nmov eax, 1\npop ebp\nret\n", encoding="utf-8")
            database = Path(folder) / "code.db"
            subprocess.run(
                [sys.executable, "-m", "resembl", "--quiet", "import", "--force", str(source)],
                env={
                    **os.environ,
                    "DATABASE_URL": f"sqlite:///{database}",
                    "RESEMBL_DATABASE_URL": f"sqlite:///{database}",
                    "RESEMBL_CONFIG_DIR": folder,
                    "RESEMBL_CACHE_DIR": folder,
                    "PYTHONPATH": REPO_ROOT,
                },
                check=True,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual([p.name for p in Path(folder).glob("code.db-*")], [])
            copy = Path(folder) / "copy.db"
            copy.write_bytes(database.read_bytes())
            with contextlib.closing(sqlite3.connect(copy)) as connection:
                rows = connection.execute("SELECT count(*) FROM snippet").fetchone()
            self.assertEqual(rows, (1,))


class TestDisplaySanitization(unittest.TestCase):
    """Untrusted names reach the terminal as text, never as control codes."""

    def test_markup_is_escaped_not_interpreted(self):
        evil = "x " + chr(91) + "bold red" + chr(93) + "INJECTED" + chr(91) + "/" + chr(93) + " y"
        escaped = cli._display(evil)
        self.assertNotEqual(escaped, evil)
        self.assertIn(chr(92) + chr(91), escaped)
        self.assertIn("INJECTED", escaped)

    def test_ansi_and_carriage_return_are_dropped(self):
        hostile = "a" + chr(27) + "[31mRED" + chr(27) + "[0m" + chr(13) + "b" + chr(7)
        cleaned = terminal_text_clean(hostile)
        self.assertEqual(cleaned, "a[31mRED[0mb")
        self.assertNotIn(chr(27), cleaned)
        self.assertNotIn(chr(13), cleaned)
        self.assertNotIn(chr(7), cleaned)

    def test_plain_text_and_newlines_survive(self):
        self.assertEqual(terminal_text_clean("plain name"), "plain name")
        self.assertEqual(
            terminal_text_clean("a" + chr(9) + "b" + chr(10) + "c"),
            "a" + chr(9) + "b" + chr(10) + "c",
        )
        self.assertEqual(cli._display("plain"), "plain")

    def test_snippet_table_renders_hostile_name_literally(self):
        from io import StringIO

        from rich.console import Console

        evil = "x " + chr(91) + "bold red" + chr(93) + "INJECTED" + chr(91) + "/" + chr(93)
        table = cli._snippet_table([("a" * 64, [evil])], 1)
        sink = StringIO()
        Console(file=sink, force_terminal=True, width=80, highlight=False).print(table)
        out = sink.getvalue()
        self.assertIn("INJECTED", out)
        self.assertIn(chr(91) + "bold red" + chr(93), out, "brackets must survive as literal text")


if __name__ == "__main__":
    unittest.main()
