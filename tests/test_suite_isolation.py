"""The suite never reads or writes the developer's own database, config or cache."""

import os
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


def _held_open(path: str) -> bool:
    """Whether this process has *path* open (read from ``/proc``; False elsewhere)."""
    fds = "/proc/self/fd"
    if not os.path.isdir(fds):
        return False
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
            # without exercising the CLI.  On -q output that is "1 passed".
            self.assertIn("1 passed", result.stdout, result.stdout + result.stderr)
            self.assertNotIn("skipped", result.stdout, result.stdout + result.stderr)
            with closing(sqlite3.connect(user_db)) as connection:
                names = [row[0] for row in connection.execute("SELECT names FROM snippet")]
            self.assertEqual(names, ['["users_own_routine"]'])
            self.assertFalse(os.path.exists(user_config))
            # Windows cannot delete a file a handle holds open, so the
            # directory cleanup below fails if this test leaks one.
            self.assertFalse(_held_open(user_db), "user.db is still open")


if __name__ == "__main__":
    unittest.main()
