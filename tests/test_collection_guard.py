"""Every declared test is collected by the shipped pytest run.

A file named ``test_*.py`` under ``tests/`` (including nested corpus
suites such as ``tests/test_data/``) or ``benchmarks/`` that pytest
never collects runs nowhere: it can rot green while asserting
nothing. This guard runs the real collection
(``pytest --collect-only``) and requires each such file with a
declared test to contribute at least one nodeid, and the file's nodeid
count to be at least its declared ``def test_`` count. The count check
refuses a run that reaches only some of a file's cases (a test class
renamed out of collection, a ``python_classes`` drift) instead of
passing on the survivors. Files pytest cannot see because of a rename
or a ``python_files``/ignore drift fail here naming the file, instead
of the next person's edit loop discovering it.
"""

import re
import subprocess
import sys
import unittest
from pathlib import Path

#: Declared-test definition, compiled once instead of per scanned file.
# Bytes pattern matched over read_bytes(): the scan needs only ASCII
# ``def test_`` lines, so decoding every file first is wasted work on
# a ~40-file sweep. Semantics are unchanged from the str pattern.
_TEST_DEF_RE = re.compile(rb"^\s*(?:async\s+)?def\s+test_", re.MULTILINE)


class CollectionGuardTests(unittest.TestCase):
    """The collected-test list covers every declared test file."""

    def test_every_test_file_is_collected(self) -> None:
        """Each test_*.py with a declared test appears in --collect-only.

        Declared counts ``def test_`` definitions by AST-free line scan;
        collected counts nodeids naming the file. Parametrized cases
        expand counts above definitions, never below, so fewer nodeids
        than definitions means declared cases never reached collection.
        The scan recurses under ``tests/`` (a nested suite such as
        ``tests/test_data/test_vector_lane_parity.py`` is collected by
        the shipped run and must not rot unseen) and covers
        ``benchmarks/test_*.py``, which the shipped run collects too.
        """
        root = Path(__file__).resolve().parent.parent
        declared: dict[str, int] = {}
        empty: list[str] = []
        for base in (root / "tests", root / "benchmarks"):
            for p in sorted(base.rglob("test_*.py")):
                if "__pycache__" in p.parts:
                    continue
                name = p.relative_to(root).as_posix()
                count = len(_TEST_DEF_RE.findall(p.read_bytes()))
                if count:
                    declared[name] = count
                else:
                    # A file that lost every test (methods renamed out
                    # of ``test_``) vanished from ``declared`` and from
                    # collection alike, so the guard passed over it
                    # without ever naming it. Refuse it instead.
                    empty.append(name)
        self.assertEqual(empty, [], "test_*.py files declaring no tests (rotted or renamed away)")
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
        collected_files: dict[str, int] = {}
        for line in result.stdout.splitlines():
            stripped = line.strip()
            if "::" in stripped and stripped.startswith(("tests/", "benchmarks/")):
                node_file = stripped.split("::")[0].strip()
                collected_files[node_file] = collected_files.get(node_file, 0) + 1
        missing = sorted(set(declared) - set(collected_files))
        self.assertEqual(missing, [], f"declared test files collected nowhere: {missing}")
        short = {
            name: (count, collected_files[name])
            for name, count in declared.items()
            if collected_files[name] < count
        }
        self.assertEqual(
            short,
            {},
            f"declared tests exceeding collected nodeids (declared, collected): {short}",
        )


if __name__ == "__main__":
    unittest.main()
