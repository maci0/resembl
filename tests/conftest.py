"""Isolate the whole test session from the developer's own resembl settings.

``resembl.paths`` reads ``RESEMBL_DATABASE_URL`` before ``DATABASE_URL`` and
``RESEMBL_CONFIG_DIR`` / ``RESEMBL_CACHE_DIR`` before the platform defaults, so
an exported value would point every test (and every CLI child it starts) at the
developer's real database and config. Each test still sets what it needs.
"""

import os
import tempfile
from pathlib import Path

import pytest

#: Variables that name a database; a test sets its own ``DATABASE_URL``.
_DATABASE_VARIABLES = ("RESEMBL_DATABASE_URL", "DATABASE_URL")


def pytest_configure(config: pytest.Config) -> None:
    """Drop exported databases and give the session its own config and cache."""
    for name in _DATABASE_VARIABLES:
        os.environ.pop(name, None)
    scratch = Path(tempfile.mkdtemp(prefix="resembl-tests-"))
    config.add_cleanup(lambda: _remove_tree(scratch))
    os.environ["RESEMBL_CONFIG_DIR"] = str(scratch / "config")
    os.environ["RESEMBL_CACHE_DIR"] = str(scratch / "cache")


def _remove_tree(path: Path) -> None:
    import shutil

    # A serve child a test stopped may still be closing a file here at session end;
    # the directory is scratch either way.
    shutil.rmtree(path, ignore_errors=True)
