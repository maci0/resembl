"""
A simple benchmarking script for resembl.

This script measures the performance of two key operations:
1. `import`: How long it takes to bulk-import a large number of files.
2. `find`: How long it takes to search for a snippet in a large database.
"""

import os
import random
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from benchmarks.generate_data import generate_files
from resembl.clock import CLOCK_ENV_VAR
from resembl.paths import DB_URL_ENV_VARS

# --- Benchmark Configuration ---
NUM_FILES = 1000

# Anchored to the repository root, not the working directory: the script is
# documented as `uv run python benchmarks/benchmark.py` and the suite runs it as a
# subprocess, and a relative path makes the run depend on where the caller
# happened to be, failing with an import error rather than saying so.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def benchmark_mode_line() -> str:
    """Name the interpreter mode the timed subprocesses run in.

    Python has no optimized/unoptimized compile split, but the flags
    that change what a timing means are still visible: ``-O`` strips
    asserts, dev mode and a debug build slow the interpreter, and a
    free-threaded build drops the GIL. Naming them beside the figures
    keeps a figure from one interpreter from passing as another's.
    A pinned ``RESEMBL_NOW`` is named too: the subprocess's own
    ``time_elapsed`` figures then read 0.0 (only the outer wall time
    here stays real), so they must not be compared with an unpinned
    run's.
    """
    flags = sys.flags
    parts = [
        f"python {sys.version.split()[0]}",
        f"optimize={flags.optimize}",
        f"dev_mode={flags.dev_mode}",
        f"debug={flags.debug}",
    ]
    gil_enabled = getattr(sys, "_is_gil_enabled", None)
    if callable(gil_enabled):
        parts.append(f"gil={'on' if gil_enabled() else 'off'}")
    if os.environ.get(CLOCK_ENV_VAR, "").strip():
        parts.append(f"{CLOCK_ENV_VAR} pinned (subprocess time_elapsed reads 0.0)")
    return "resembl bench: " + "; ".join(parts)


def run_command(command, extra_env=None):
    """Run one `resembl` command and return the elapsed time.

    A non-zero exit raises: a benchmark of a failing command is a timing for
    an error path, and printing it as a result hides the failure from whoever
    reads the output and from the test that runs this script.
    """
    env = {
        **os.environ,
        "PYTHONPATH": REPO_ROOT,
    }
    if extra_env:
        env.update(extra_env)

    start_time = time.monotonic()
    result = subprocess.run(
        [sys.executable, "-m", "resembl.cli", *command],
        shell=False,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    end_time = time.monotonic()
    if result.returncode != 0:
        raise RuntimeError(
            f"'resembl {' '.join(command)}' exited with {result.returncode}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return end_time - start_time


def main():
    """Main function to run the benchmarks."""
    print(benchmark_mode_line())
    # A fresh directory holds the generated files and the database, so a run
    # never replaces or deletes anything that was there before it.
    with tempfile.TemporaryDirectory(prefix="resembl-benchmark-") as work:
        data_dir = os.path.join(work, "data")
        db_url = f"sqlite:///{os.path.join(work, 'benchmark.db')}"
        # Every variable resembl reads: an exported RESEMBL_DATABASE_URL outranks DATABASE_URL.
        extra_env = dict.fromkeys(DB_URL_ENV_VARS, db_url)

        # --- 1. Generate test data ---
        print(f"Generating {NUM_FILES} assembly files for the benchmark in {work}...")
        generate_files(data_dir=data_dir, num_files=NUM_FILES)
        print("Generation complete.")

        # --- 2. Benchmark `import` command ---
        print(f"\n--- Benchmarking 'import' on {NUM_FILES} files ---")
        import_time = run_command(["import", "--force", data_dir], extra_env=extra_env)
        print(f"Import took: {import_time:.4f} seconds")

        # --- 3. Benchmark `find` command ---
        print("\n--- Benchmarking 'find' on a single query ---")
        # Seeded choice: an unseeded pick times a different query (and a
        # different LSH-candidate count) on every run, so two runs are
        # never the same workload. Sorted listing for the same reason.
        random.seed(0)
        query_file_path = os.path.join(data_dir, random.choice(sorted(os.listdir(data_dir))))
        find_time = run_command(["find", "--file", query_file_path], extra_env=extra_env)
        print(f"Find took: {find_time:.4f} seconds")

        print("\nCleaning up generated files and database...")
    print("Cleanup complete.")


if __name__ == "__main__":
    main()
