"""The suite never reads or writes the developer's own database, config or cache."""

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from sqlmodel import Session, SQLModel, create_engine

from resembl.core import snippet_add

#: One shipped test that adds a snippet through the CLI.
_SHIPPED_TEST = "tests/test_cli.py::TestCLICommands::test_add_command"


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
            with sqlite3.connect(user_db) as connection:
                names = [row[0] for row in connection.execute("SELECT names FROM snippet")]
            self.assertEqual(names, ['["users_own_routine"]'])
            self.assertFalse(os.path.exists(user_config))


if __name__ == "__main__":
    unittest.main()
