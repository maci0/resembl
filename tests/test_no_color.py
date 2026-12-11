"""Integration tests verifying --no-color suppresses ANSI escape codes."""

import os
import re
from typing import ClassVar
from unittest.mock import patch

from tests.test_cli import BaseCLITest

# Matches any ANSI escape sequence (CSI sequences and OSC sequences).
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[\d;]*[a-zA-Z]|\x1b\][\d;]*\x07")

#: A quoted 64-hex-digit checksum in JSON output, compiled once rather than
#: per test call (the module-level ``re.compile``s above are the pattern).
_CHECKSUM_RE = re.compile(r'"([0-9a-f]{64})"')
_COUNT_RE = re.compile(r"\b1\b")
_COLOR_SGR_RE = re.compile(r"\x1b\[[\d;]*3[0-9]")


class TestNoColorOutput(BaseCLITest):
    """Verify that --no-color prevents ANSI/Rich markup in output."""

    #: Env that makes a command emit ANSI without --no-color: FORCE_COLOR
    #: defeats Rich's pipe detection, so a bare-pipe run (CI defaults:
    #: no FORCE_COLOR, NO_COLOR/dumb TERM) cannot pass vacuously --
    #: there the plain output already emits no escapes with or without
    #: the flag. Every no-color gate below drives its command through
    #: :meth:`_run_no_color`, whose paired plain run must emit ANSI
    #: first: a gate whose control run is plain fails loudly instead of
    #: passing over an empty path, in CI and locally alike.
    _FORCING_ENV: ClassVar[dict[str, str]] = {"FORCE_COLOR": "1", "TERM": "xterm-256color"}

    def _run_no_color(self, command: str):
        """Run *command* with --no-color under forcing env, proven live.

        The paired plain run must emit ANSI somewhere, else the no-color
        assertion times an empty path. ``run_process`` merges the
        inherited env, so NO_COLOR is cleared around both runs.
        """
        plain = command.removeprefix("--no-color ")
        with patch.dict(os.environ, self._FORCING_ENV):
            os.environ.pop("NO_COLOR", None)
            colored = self.run_process(plain)
            self.assertEqual(colored.returncode, 0)
            self.assertTrue(
                ANSI_ESCAPE_RE.search(colored.stdout) or ANSI_ESCAPE_RE.search(colored.stderr),
                "control run emitted no ANSI; the --no-color gate would be vacuous",
            )
            return self.run_process(command)

    def _assert_no_ansi(self, text: str, label: str) -> None:
        """Assert that a string contains no ANSI escape sequences."""
        matches = ANSI_ESCAPE_RE.findall(text)
        self.assertEqual(matches, [], f"ANSI escapes found in {label}: {matches!r}")

    def _assert_no_ansi_both(self, stdout: str, stderr: str) -> None:
        """Assert both streams escape-free (no weight-only leak either)."""
        self._assert_no_ansi(stdout, "stdout")
        self._assert_no_ansi(stderr, "stderr")

    def test_no_color_help(self) -> None:
        """--help output with --no-color should be escape-free."""
        result = self._run_no_color("--no-color --help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Usage", result.stdout)
        self._assert_no_ansi(result.stdout, "stdout")
        self._assert_no_ansi(result.stderr, "stderr")

    def test_no_color_stats(self) -> None:
        """stats command with --no-color should produce plain text."""
        result = self._run_no_color("--no-color stats")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Database Statistics", result.stdout)
        # Count on its own row, not a bare "1" anywhere in the table.
        count_row = next(
            (line for line in result.stdout.splitlines() if "Number of snippets" in line),
            None,
        )
        self.assertIsNotNone(count_row, result.stdout)
        self.assertRegex(count_row or "", _COUNT_RE)
        self._assert_no_ansi_both(result.stdout, result.stderr)

    def test_no_color_add(self) -> None:
        """add command with --no-color should produce plain text."""
        result = self._run_no_color("--no-color add test_snippet 'MOV EAX, 1'")
        self.assertEqual(result.returncode, 0)
        self.assertIn("now has names: test_snippet", result.stdout)
        self._assert_no_ansi_both(result.stdout, result.stderr)

    def test_no_color_list(self) -> None:
        """list command with --no-color should produce plain text."""
        # Setup only (the assertion is on `list` below): seed through the
        # in-process runner so this test pays one interpreter startup, for
        # the command under test, not one per setup step.
        add = self.run_command("add mysnippet 'RET'")
        self.assertEqual(add.returncode, 0)
        result = self._run_no_color("--no-color list")
        self.assertEqual(result.returncode, 0)
        self.assertIn("test_snippet", result.stdout)
        self.assertIn("mysnippet", result.stdout)
        self._assert_no_ansi_both(result.stdout, result.stderr)

    def test_no_color_config_list(self) -> None:
        """config list command with --no-color should produce plain text."""
        result = self._run_no_color("--no-color config list")
        self.assertEqual(result.returncode, 0)
        self.assertIn("lsh_threshold", result.stdout)
        self._assert_no_ansi_both(result.stdout, result.stderr)


class TestCompareAccent(BaseCLITest):
    """The compare story: only the hybrid score wears the accent.

    A value that carried a color sequence is one Rich styled; the other
    four metric rows render their numbers bare, so the accented number is
    the one that stands out in the table.
    """

    #: A foreground SGR: any ``ESC [ <params> m`` that sets a color,
    #: compiled once at module level above.
    COLOR_SGR_RE = _COLOR_SGR_RE

    def test_only_hybrid_score_is_accented(self) -> None:
        self.run_command("add other_snippet 'MOV EBX, 2; RET'")
        listing = self.run_command("--format json list")
        checksums = _CHECKSUM_RE.findall(listing.stdout)
        self.assertEqual(len(checksums), 2)

        # NO_COLOR and a dumb TERM are the CI defaults; drop them so Rich
        # emits the color the accent is, and name the terminal that has it.
        with patch.dict(os.environ, {"FORCE_COLOR": "1", "TERM": "xterm-256color"}):
            os.environ.pop("NO_COLOR", None)
            result = self.run_process(f"compare {checksums[0]} {checksums[1]}")
        self.assertEqual(result.returncode, 0, result.stderr)

        # One splitlines() for all five rows: _metric_row re-split the
        # whole table per metric (five allocations + five linear scans of
        # the same lines). Pass the shared lines in; same row selection.
        lines = result.stdout.splitlines()
        rows = {name: self._metric_row(lines, label) for name, label in _METRIC_NAMES.items()}
        for name in ("jaccard", "levenshtein", "cfg", "shared tokens"):
            self.assertEqual(
                self.COLOR_SGR_RE.findall(rows[name]),
                [],
                f"{name} must be uncolored",
            )
        self.assertTrue(
            self.COLOR_SGR_RE.search(rows["hybrid"]),
            "the hybrid score must carry the accent",
        )

    def _metric_row(self, lines: list[str], metric: str) -> str:
        """Return the rendered line of the *metric* row, failing if absent."""
        row = next((line for line in lines if metric in line), None)
        self.assertIsNotNone(row, f"the compare table has no {metric} row")
        return row or ""


#: The five metric rows of the compare table, in render order.
_METRIC_NAMES = {
    "jaccard": "Jaccard Similarity",
    "levenshtein": "Levenshtein Score",
    "hybrid": "Hybrid Score",
    "cfg": "CFG Similarity",
    "shared tokens": "Shared Normalized Tokens",
}
