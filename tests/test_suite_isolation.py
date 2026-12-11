"""The suite never reads or writes the developer's own database, config or cache."""

import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing

from sqlmodel import Session, SQLModel, create_engine

from resembl.core import snippet_add

#: One shipped test that adds a snippet through the CLI.
_SHIPPED_TEST = "tests/test_cli.py::TestCLICommands::test_add_command"

# Compiled once at import: raw-string ``re.search`` pays the re-cache
# lookup on every call, as in ``tests/test_benchmark.py``'s timing patterns.
_PASSED_RE = re.compile(r"(?:^|\s)([0-9]+) passed(?:\s|,|$)")
_SKIPPED_RE = re.compile(r"(?:^|\s)([0-9]+) skipped(?:\s|,|$)")
_FAILED_RE = re.compile(r"(?:^|\s)([0-9]+) failed(?:\s|,|$)")


def _held_open(path: str) -> bool:
    """Whether this process has *path* open.

    Reads ``/proc/self/fd`` where it exists. Where it does not (macOS,
    Windows), the check cannot run, so it *raises* instead of returning
    False: a vacuous False passed the leak verdict on platforms that
    cannot measure it, i.e. silently decided nothing. Failing closed
    with a named skip-worthy error makes the unmeasured platform
    visible in the verdict. The caller below converts this to a skip
    only where the platform truly has no /proc; on Linux the check
    itself runs.
    """
    fds = "/proc/self/fd"
    if not os.path.isdir(fds):
        raise RuntimeError(f"cannot check open handles: {fds} unavailable on this platform")
    target = os.path.realpath(path)
    for fd in os.listdir(fds):
        try:
            link = os.readlink(os.path.join(fds, fd))
        except OSError:  # the fd closed (or was listdir's own) between listing and reading
            continue
        # Fast path: the link target is usually already absolute and
        # canonical, so compare before paying a stat per fd.  Deleted
        # suffixes (``path (deleted)``) cannot be the live database.
        if link == target:
            return True
        if link.endswith(" (deleted)"):
            continue
        if os.path.realpath(link) == target:
            return True
    return False


class TestSuiteIsolation(unittest.TestCase):
    def test_an_exported_user_database_and_config_are_left_alone(self):
        with tempfile.TemporaryDirectory() as home:
            user_db = os.path.join(home, "user.db")
            engine = create_engine(f"sqlite:///{user_db}")
            SQLModel.metadata.create_all(engine)
            with Session(engine) as session:
                snippet_add(session, "users_own_routine", "push ebp\nret")
            engine.dispose()
            user_config = os.path.join(home, "config")
            env = {
                **os.environ,
                "RESEMBL_DATABASE_URL": f"sqlite:///{user_db}",
                "RESEMBL_CONFIG_DIR": user_config,
            }
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", _SHIPPED_TEST],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                check=False,
                timeout=300,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            # A skipped shipped test exits 0 having run no work: require
            # exactly one passed and no skipped, so a skip (e.g. a missing
            # optional dependency) cannot pass this isolation verdict
            # without exercising the CLI. Parse the summary counts
            # instead of substring-matching: "1 passed" inside a warning
            # line, or "21 passed" containing it, satisfied the old check
            # while the shipped test itself never ran. The anchored
            # patterns read the counts pytest prints ("1 passed",
            # "1 skipped") and refuse every other shape.
            passed = _PASSED_RE.search(result.stdout)
            self.assertIsNotNone(passed, result.stdout + result.stderr)
            assert passed is not None
            self.assertEqual(int(passed.group(1)), 1, result.stdout + result.stderr)
            skipped = _SKIPPED_RE.search(result.stdout)
            if skipped is not None:
                self.assertEqual(int(skipped.group(1)), 0, result.stdout + result.stderr)
            failed = _FAILED_RE.search(result.stdout)
            if failed is not None:
                self.assertEqual(int(failed.group(1)), 0, result.stdout + result.stderr)
            with closing(sqlite3.connect(user_db)) as connection:
                names = [row[0] for row in connection.execute("SELECT names FROM snippet")]
            self.assertEqual(names, ['["users_own_routine"]'])
            self.assertFalse(os.path.exists(user_config))
            # The handle check itself must run: where /proc/self/fd is
            # unavailable it raises rather than vacuously passing, and
            # this test skips only that sub-verdict (named), never the
            # isolation assertions above. On Linux it runs and fails
            # closed on a leaked handle.
            try:
                held = _held_open(user_db)
            except RuntimeError as exc:
                self.skipTest(f"open-handle check unavailable: {exc}")
            self.assertFalse(held, "user.db is still open")


if __name__ == "__main__":
    unittest.main()
