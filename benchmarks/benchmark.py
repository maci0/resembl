"""
A simple benchmarking script for resembl.

This script measures the performance of two key operations:
1. `import`: How long it takes to bulk-import a large number of files.
2. `find`: How long it takes to search for a snippet in a large database.
"""

import os
import random
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from benchmarks.generate_data import generate_files
from resembl.paths import DB_URL_ENV_VARS

# --- Benchmark Configuration ---
NUM_FILES = 1000

# Anchored to the repository root, not the working directory: the script is
# documented as `uv run python benchmarks/benchmark.py` and the suite runs it as a
# subprocess, and a relative path makes the run depend on where the caller
# happened to be, failing with an import error rather than saying so.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(REPO_ROOT, "data")
DB_NAME = os.path.join(REPO_ROOT, "benchmark.db")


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
    db_url = f"sqlite:///{DB_NAME}"
    # Every variable resembl reads: an exported RESEMBL_DATABASE_URL outranks DATABASE_URL.
    extra_env = dict.fromkeys(DB_URL_ENV_VARS, db_url)

    # --- 1. Generate test data ---
    print(f"Generating {NUM_FILES} assembly files for the benchmark...")
    generate_files(data_dir=DATA_DIR, num_files=NUM_FILES)
    print("Generation complete.")

    # --- 2. Benchmark `import` command ---
    print(f"\n--- Benchmarking 'import' on {NUM_FILES} files ---")
    import_time = run_command(["import", "--force", DATA_DIR], extra_env=extra_env)
    print(f"Import took: {import_time:.4f} seconds")

    # --- 3. Benchmark `find` command ---
    print("\n--- Benchmarking 'find' on a single query ---")
    random_file = random.choice(os.listdir(DATA_DIR))
    query_file_path = os.path.join(DATA_DIR, random_file)

    find_time = run_command(["find", "--file", query_file_path], extra_env=extra_env)
    print(f"Find took: {find_time:.4f} seconds")

    # --- 4. Clean up ---
    print("\nCleaning up generated files and database...")
    if os.path.exists(DB_NAME):
        os.remove(DB_NAME)
    if os.path.exists(DATA_DIR):
        shutil.rmtree(DATA_DIR)
    print("Cleanup complete.")


if __name__ == "__main__":
    main()
