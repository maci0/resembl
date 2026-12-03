"""Tests for the benchmark.py script."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from benchmarks.benchmark import REPO_ROOT

# This must match the DATA_DIR used in the benchmark script.
DATA_DIR = os.path.join(REPO_ROOT, "data")
DB_NAME = os.path.join(REPO_ROOT, "benchmark.db")
BENCHMARK_SCRIPT = os.path.join(REPO_ROOT, "benchmarks", "benchmark.py")


class TestBenchmarkScript(unittest.TestCase):
    """Tests for the benchmark.py script."""

    def setUp(self):
        """Ensure the benchmark artifacts don't exist before a test."""
        self.db_name = DB_NAME
        if os.path.exists(self.db_name):
            os.remove(self.db_name)
        if os.path.exists(DATA_DIR):
            shutil.rmtree(DATA_DIR)

    def tearDown(self):
        """Clean up any leftover artifacts if a test fails."""
        if os.path.exists(self.db_name):
            os.remove(self.db_name)
        if os.path.exists(DATA_DIR):
            shutil.rmtree(DATA_DIR)

    def test_benchmark_script_runs_and_cleans_up(self):
        """
        Test that the benchmark script runs to completion and
        cleans up its generated files and database.
        """
        # Assert that artifacts don't exist initially
        self.assertFalse(os.path.exists(self.db_name))
        self.assertFalse(os.path.exists(DATA_DIR))

        # Run the benchmark script, with the user's own database exported the
        # way docs/http_api.md tells users to: the run must not touch it.
        with tempfile.TemporaryDirectory() as decoy_dir:
            decoy = os.path.join(decoy_dir, "user.db")
            env = os.environ.copy()
            env["PYTHONPATH"] = REPO_ROOT
            env["RESEMBL_DATABASE_URL"] = f"sqlite:///{decoy}"
            result = subprocess.run(
                [sys.executable, BENCHMARK_SCRIPT],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env=env,
                cwd=REPO_ROOT,
            )
            decoy_written = os.path.exists(decoy)

        # Check that the script executed successfully
        self.assertEqual(
            result.returncode, 0, f"Benchmark script failed with error: {result.stderr}"
        )
        self.assertIn("--- Benchmarking 'import'", result.stdout)
        self.assertIn("--- Benchmarking 'find'", result.stdout)
        self.assertIn("Cleanup complete", result.stdout)

        # Assert that the script cleaned up after itself
        self.assertFalse(os.path.exists(self.db_name), "Benchmark database was not cleaned up.")
        self.assertFalse(os.path.exists(DATA_DIR), "Generated data directory was not cleaned up.")
        self.assertFalse(decoy_written, "The run wrote to RESEMBL_DATABASE_URL.")


class TestBenchmarkScaleScript(unittest.TestCase):
    """``benchmarks/benchmark_scale.py`` at a few files."""

    def test_scale_run_leaves_the_exported_database_alone(self):
        with tempfile.TemporaryDirectory() as work:
            decoy = os.path.join(work, "user.db")
            env = {
                **os.environ,
                "PYTHONPATH": REPO_ROOT,
                "RESEMBL_DATABASE_URL": f"sqlite:///{decoy}",
                "RESEMBL_CACHE_DIR": os.path.join(work, "cache"),
            }
            result = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "benchmarks", "benchmark_scale.py"),
                    "--num-files",
                    "5",
                    "--data-dir",
                    os.path.join(work, "data"),
                    "--db",
                    os.path.join(work, "scale.db"),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env=env,
                cwd=REPO_ROOT,
                timeout=300,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Done.", result.stdout)
            self.assertFalse(os.path.exists(decoy), "The run wrote to RESEMBL_DATABASE_URL.")


if __name__ == "__main__":
    unittest.main()
