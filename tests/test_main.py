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


class TestParallelImportBandEdges(unittest.TestCase):
    """Banded output equals one-thread output at the pool's band edges.

    The sibling test drives one shape (12 files, ``--jobs 4``).  Two
    shapes the replay contract still owns are not covered there, and
    the fake-pool tests in ``tests/test_cli_extended.py`` cover them
    only against a stand-in executor:

    - 21 files at ``--jobs 4`` cross the in-flight window
      (``max(jobs * 4, 16)``): a refill that skipped a file, submitted
      one twice, or let a late completion overtake an earlier slot
      corrupts row order while the 12-file shape passes untouched.
    - 3 files at ``--jobs 8`` is fewer items than bands: no band may
      drop or duplicate a row when most workers get no job at all.

    Both compare every stored row (names in insertion order, code and
    MinHash bytes) against the one-thread ``--jobs 0`` import of the
    same files, and refuse a parallel run whose stderr names the
    sequential fallback -- else the comparison is the one-thread code
    against itself and proves nothing about the bands.
    """

    def _rows(self, db_path: str) -> list[tuple[tuple[str, ...], str, bytes]]:
        con = sqlite3.connect(db_path)
        try:
            rows = con.execute("SELECT names, code, minhash FROM snippet ORDER BY rowid").fetchall()
        finally:
            con.close()
        return [(tuple(json.loads(names)), code, blob) for names, code, blob in rows]

    def _import_with(
        self, tmp: str, src: Path, jobs: int, db_name: str, *, parallel: bool = False
    ) -> list[tuple[tuple[str, ...], str, bytes]]:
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
        if parallel:
            self.assertNotIn(
                "falling back to in-process preparation",
                result.stderr,
                "parallel import fell back to sequential; pool verdict is void",
            )
            self.assertNotIn("Parallel import preparation failed", result.stderr)
        file_count = len(list(src.glob("*.asm")))
        self.assertEqual(json.loads(result.stdout)["num_imported"], file_count)
        rows = self._rows(db_path)
        self.assertEqual(len(rows), file_count)
        return rows

    def test_parallel_import_matches_sequential_at_band_edges(self) -> None:
        import multiprocessing

        try:
            with multiprocessing.get_context("spawn").Lock():
                pass
        except OSError as exc:
            self.skipTest(f"spawn semaphore unavailable on this runner: {exc!r}")
        for file_count, jobs in ((21, 4), (3, 8)):
            with (
                self.subTest(file_count=file_count, jobs=jobs),
                tempfile.TemporaryDirectory() as tmp,
            ):
                src = Path(tmp) / "src"
                src.mkdir()
                for i in range(file_count):
                    (src / f"s{i:02d}.asm").write_text(
                        f"MOV EAX, {i}\nNOP\nRET\n", encoding="utf-8"
                    )
                sequential = self._import_with(tmp, src, 0, "seq.db")
                self.assertEqual(
                    [names for names, _code, _blob in sequential],
                    [(f"s{i:02d}",) for i in range(file_count)],
                )
                parallel = self._import_with(tmp, src, jobs, "par.db", parallel=True)
                self.assertEqual(parallel, sequential)


if __name__ == "__main__":
    unittest.main()
