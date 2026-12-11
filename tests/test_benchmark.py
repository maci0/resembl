"""Tests for the benchmark scripts."""

import os
import subprocess
import sys
import tempfile
import unittest

from benchmarks.benchmark import REPO_ROOT, benchmark_mode_line

BENCHMARK_SCRIPT = os.path.join(REPO_ROOT, "benchmarks", "benchmark.py")


class TestBenchmarkModeLine(unittest.TestCase):
    """bench mode line names the flags that change what a figure means."""

    def test_line_names_interpreter_flags(self):
        line = benchmark_mode_line()
        self.assertTrue(line.startswith("resembl bench: python "), line)
        flags = sys.flags
        self.assertIn(f"optimize={flags.optimize}", line)
        self.assertIn(f"dev_mode={flags.dev_mode}", line)
        self.assertIn(f"debug={flags.debug}", line)

    def test_pinned_clock_is_named(self):
        old = os.environ.get("RESEMBL_NOW")
        os.environ["RESEMBL_NOW"] = "2024-01-01T00:00:00+00:00"
        try:
            self.assertIn("RESEMBL_NOW pinned", benchmark_mode_line())
        finally:
            if old is None:
                os.environ.pop("RESEMBL_NOW", None)
            else:
                os.environ["RESEMBL_NOW"] = old


class TestBenchmarkScript(unittest.TestCase):
    """Tests for the benchmark.py script."""

    def test_benchmark_script_runs_and_leaves_existing_files_alone(self):
        """The run works in its own directory: the repository's data/ and the
        exported user database are untouched (the README's generate_data example
        writes data/)."""
        data_dir = os.path.join(REPO_ROOT, "data")
        created_dir = not os.path.exists(data_dir)
        os.makedirs(data_dir, exist_ok=True)
        if created_dir:  # cleanups run last-in first-out: the file goes before the directory
            self.addCleanup(os.rmdir, data_dir)
        kept_file = os.path.join(data_dir, "kept-by-test-benchmark.asm")
        with open(kept_file, "w", encoding="utf-8") as handle:
            handle.write("ret\n")
        self.addCleanup(os.remove, kept_file)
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

        self.assertEqual(result.returncode, 0, f"Benchmark script failed: {result.stderr}")
        # Figures carry their interpreter mode beside them: a timing
        # from -O, dev mode, a debug build or a free-threaded run must
        # not read as the plain interpreter's.
        self.assertIn("resembl bench: python ", result.stdout)
        self.assertIn("optimize=", result.stdout)
        self.assertIn("--- Benchmarking 'import'", result.stdout)
        self.assertIn("--- Benchmarking 'find'", result.stdout)
        self.assertIn("Cleanup complete", result.stdout)
        self.assertTrue(os.path.exists(kept_file), "The run deleted the repository's data/.")
        self.assertFalse(os.path.exists(os.path.join(REPO_ROOT, "benchmark.db")))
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
            self.assertIn("resembl bench: python ", result.stdout)
            self.assertIn("Done.", result.stdout)
            self.assertIn("ms amortized", result.stdout)
            self.assertFalse(os.path.exists(decoy), "The run wrote to RESEMBL_DATABASE_URL.")

    def test_an_existing_data_dir_is_refused_not_replaced(self):
        with tempfile.TemporaryDirectory() as work:
            data_dir = os.path.join(work, "mine")
            os.mkdir(data_dir)
            kept = os.path.join(data_dir, "routine.asm")
            with open(kept, "w", encoding="utf-8") as handle:
                handle.write("ret\n")
            result = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "benchmarks", "benchmark_scale.py"),
                    "--num-files",
                    "5",
                    "--data-dir",
                    data_dir,
                    "--db",
                    os.path.join(work, "scale.db"),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env={**os.environ, "PYTHONPATH": REPO_ROOT},
                cwd=REPO_ROOT,
                timeout=300,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--data-dir", result.stderr)
            self.assertTrue(os.path.exists(kept))

    def test_a_failed_command_stops_the_run_instead_of_being_timed(self):
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "benchmarks", "benchmark_scale.py"),
                    "--num-files",
                    "5",
                    "--data-dir",
                    os.path.join(work, "data"),
                    "--db-url",
                    "nosuchdialect://nowhere/db",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env={**os.environ, "PYTHONPATH": REPO_ROOT},
                cwd=REPO_ROOT,
                timeout=60,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Import took", result.stdout)
        self.assertIn("'resembl --quiet import --force", result.stderr)

    def test_a_dead_serve_stops_the_run_instead_of_timing_the_client(self):
        """Planted fault for the thin-client measurement: serve dies at
        startup (cache dir is a file, so its port file cannot be written),
        so every client run would fail fast. Old code averaged those
        failures into a warm-find figure and printed Done; the run must
        refuse before printing one."""
        with tempfile.TemporaryDirectory() as work:
            cache_file = os.path.join(work, "cache")
            with open(cache_file, "w", encoding="utf-8") as handle:
                handle.write("not a directory")
            env = {
                **os.environ,
                "PYTHONPATH": REPO_ROOT,
                "RESEMBL_CACHE_DIR": cache_file,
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
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("Thin-client warm find via serve", result.stdout)
        self.assertNotIn("Reindex took", result.stdout)


if __name__ == "__main__":
    unittest.main()
