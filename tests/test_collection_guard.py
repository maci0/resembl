"""Every declared test file is collected by the shipped pytest run.

A file named ``tests/test_*.py`` that pytest never collects runs nowhere:
it can rot green while asserting nothing. This guard runs the real
collection (``pytest --collect-only``) and requires each such file with a
declared test to contribute at least one nodeid. Files pytest cannot see
because of a rename or a ``python_files``/ignore drift fail here naming
the file, instead of the next person's edit loop discovering it.
"""

import subprocess
import sys
import unittest
from pathlib import Path


class CollectionGuardTests(unittest.TestCase):
    """The collected-test list covers every declared test file."""

    def test_every_test_file_is_collected(self) -> None:
        """Each tests/test_*.py with a declared test appears in --collect-only."""
        root = Path(__file__).resolve().parent.parent
        declared = {
            f"tests/{p.name}"
            for p in (root / "tests").glob("test_*.py")
            if "def test_" in p.read_text(encoding="utf-8")
        }
        self.assertTrue(declared, "no declared tests under tests/; guard would pass vacuously")
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=300,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"pytest --collect-only failed:\n{result.stdout}\n{result.stderr}",
        )
        collected_files = {
            line.split("::")[0].strip()
            for line in result.stdout.splitlines()
            if "::" in line and line.strip().startswith("tests/")
        }
        missing = sorted(declared - collected_files)
        self.assertEqual(missing, [], f"declared test files collected nowhere: {missing}")


if __name__ == "__main__":
    unittest.main()
