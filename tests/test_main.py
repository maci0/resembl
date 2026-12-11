"""Tests for the __main__ module."""

import json
import os
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestMain(unittest.TestCase):
    """Tests for the main entry point."""

    @patch("resembl.cli.main")
    def test_main_entry_point(self, mock_main):
        """Running the module calls ``cli.main`` exactly once, regardless of argv.

        The regression this pins: ``__main__`` must not swallow ``SystemExit``
        from typer or re-dispatch — it is a one-line ``main()`` call, so the
        mock must see exactly one invocation and the module must propagate
        whatever ``main`` raises (e.g. ``SystemExit`` from ``--help``).
        """
        with patch("sys.argv", ["resembl", "stats"]):
            runpy.run_module("resembl", run_name="__main__")
        mock_main.assert_called_once_with()

    @patch("resembl.cli.main")
    def test_main_propagates_system_exit(self, mock_main):
        """``SystemExit`` from ``main()`` is not swallowed by ``__main__``."""
        mock_main.side_effect = SystemExit(2)
        with patch("sys.argv", ["resembl", "--help"]):
            with self.assertRaises(SystemExit) as ctx:
                runpy.run_module("resembl", run_name="__main__")
        self.assertEqual(ctx.exception.code, 2)
        mock_main.assert_called_once_with()


class TestParallelImportMatchesSequential(unittest.TestCase):
    """A real process pool writes rows in submission order, like ``--jobs 0``.

    The documented replay contract is that parallel import consumes pool
    results in submission order, never completion order, so replaying the
    same file list reproduces the same database (row order drives later
    score ties).  The fake-pool test in ``tests/test_cli_extended.py`` pins
    the consumer logic with reversed completions; this test drives the
    real ``spawn`` pool end to end and compares every stored row (names in
    insertion order plus checksum) byte-for-byte against a sequential
    import of the same files.  Files grow in size down the list so workers
    can finish out of order; the import runs twice to shake scheduling.
    """

    def _rows(self, db_path: str) -> list[tuple[tuple[str, ...], str]]:
        con = sqlite3.connect(db_path)
        try:
            rows = con.execute("SELECT names, checksum FROM snippet ORDER BY rowid").fetchall()
        finally:
            con.close()
        return [(tuple(json.loads(names)), checksum) for names, checksum in rows]

    def test_parallel_import_matches_sequential_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            for i in range(12):
                body = f"MOV EAX, {i}\n" + ("NOP\n" * (i * 37)) + "RET\n"
                (src / f"s{i:02d}.asm").write_text(body, encoding="utf-8")

            def import_with(
                jobs: int, db_name: str, *, parallel: bool = False
            ) -> list[tuple[tuple[str, ...], str]]:
                db_path = os.path.join(tmp, db_name)
                env = {
                    **os.environ,
                    "PYTHONPATH": str(REPO_ROOT),
                    "DATABASE_URL": f"sqlite:///{db_path}",
                    "RESEMBL_CONFIG_DIR": os.path.join(tmp, "cfg"),
                    "RESEMBL_CACHE_DIR": os.path.join(tmp, "cache"),
                }
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "resembl.cli",
                        "--format",
                        "json",
                        "import",
                        "--force",
                        "--jobs",
                        str(jobs),
                        str(src),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    env=env,
                    cwd=tmp,
                    check=False,
                    timeout=180,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                # A pool failure falls back to in-process preparation
                # (``Parallel import preparation failed ... falling back``,
                # exit 0, identical rows), so row equality alone cannot
                # prove the pool ran -- it would compare sequential code
                # with itself. Refuse a parallel run whose stderr names
                # the fallback.
                if parallel:
                    self.assertNotIn(
                        "falling back to in-process preparation",
                        result.stderr,
                        "parallel import fell back to sequential; pool verdict is void",
                    )
                    self.assertNotIn("Parallel import preparation failed", result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(payload["num_imported"], 12)
                # Fewer result lines than cases is a refused run, not a
                # pass: every file must have produced exactly one row.
                rows = self._rows(db_path)
                self.assertEqual(len(rows), 12, f"expected 12 rows, got {len(rows)}")
                return rows

            sequential = import_with(0, "seq.db")
            expected_names = [(f"s{i:02d}",) for i in range(12)]
            self.assertEqual([names for names, _ in sequential], expected_names)
            self.assertEqual(len(sequential), 12)
            # A runner that denies POSIX semaphores cannot spawn the
            # pool at all (the CLI then falls back and rows still match,
            # which is exactly the silent pass this test must refuse).
            # Probe the capability the child needs: where it is shown
            # missing, skip loudly; where it is present, a fallback is a
            # failure, asserted in ``import_with``.
            import multiprocessing

            try:
                with multiprocessing.get_context("spawn").Lock():
                    pass
            except OSError as exc:
                self.skipTest(f"spawn semaphore unavailable on this runner: {exc!r}")
            for attempt in range(2):
                with self.subTest(attempt=attempt):
                    self.assertEqual(import_with(4, f"par{attempt}.db", parallel=True), sequential)


if __name__ == "__main__":
    unittest.main()
