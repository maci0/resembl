"""Integration tests verifying --no-color suppresses ANSI escape codes."""

import os
import re
from typing import ClassVar
from unittest.mock import patch

from rich.color import Color

from resembl.theme import TERMINAL
from tests.test_cli import BaseCLITest

# Matches any ANSI escape sequence (CSI sequences and OSC sequences).
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[\d;]*[a-zA-Z]|\x1b\][\d;]*\x07")

#: A quoted 64-hex-digit checksum in JSON output, compiled once rather than
#: per test call (the module-level ``re.compile``s above are the pattern).
_CHECKSUM_RE = re.compile(r'"([0-9a-f]{64})"')
_COUNT_RE = re.compile(r"\b1\b")
_EXACT_RGB = ";".join(str(part) for part in Color.parse(TERMINAL["exact"]).get_truecolor())
#: The green of the palette, or one of the terminal's own two.
_GREEN_SGR_RE = re.compile(rf"\x1b\[(?:[\d;]*;)?(?:32|92|38;2;{_EXACT_RGB})m")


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
        # Count on its own row, not a bare "1" anywhere in the table.
        count_row = next(
            (line for line in result.stdout.splitlines() if line.startswith("Number of snippets")),
            None,
        )
        self.assertIsNotNone(count_row, result.stdout)
        self.assertRegex(count_row or "", _COUNT_RE)
        self._assert_no_ansi_both(result.stdout, result.stderr)

    def test_no_color_add(self) -> None:
        """add command with --no-color should produce plain text."""
        result = self._run_no_color("--no-color add test_snippet 'MOV EAX, 1'")
        self.assertEqual(result.returncode, 0)
        self.assertIn("already has this code and the name 'test_snippet'.", result.stdout)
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


class TestColorMeaning(BaseCLITest):
    """Green says that two pieces of code are byte-identical, and a search proves no such thing."""

    def test_no_result_is_green(self) -> None:
        # NO_COLOR and a dumb TERM are the CI defaults; drop them so Rich
        # emits color, and name a terminal that shows the exact hex.
        terminal = {"FORCE_COLOR": "1", "TERM": "xterm-256color", "COLORTERM": "truecolor"}
        self.run_command("add other_snippet 'MOV EBX, 2; RET'")
        listing = self.run_command("--format json list")
        checksums = _CHECKSUM_RE.findall(listing.stdout)
        self.assertEqual(len(checksums), 2)
        source = os.path.join(os.path.dirname(self.db_name), "fourth.asm")
        with open(source, "w", encoding="utf-8") as f:
            f.write("push ebp\nret\n")
        with patch.dict(os.environ, terminal):
            os.environ.pop("NO_COLOR", None)
            printed = {
                command: self.run_process(command)
                for command in (
                    "add third 'RET'",
                    "find --query 'MOV EAX, 1'",
                    f"compare {checksums[0]} {checksums[1]}",
                    f"compare {checksums[0]} {checksums[0]}",
                    f"show {checksums[0]}",
                    "stats",
                    "verify",
                    "reindex --force",
                    f"import --force {source}",
                    "config unset top_n",
                )
            }
        for command, result in printed.items():
            with self.subTest(command=command):
                self.assertEqual(result.returncode, 0, result.stderr)
                output = result.stdout + result.stderr
                self.assertIn("\x1b[", output)
                self.assertNotRegex(output, _GREEN_SGR_RE)
