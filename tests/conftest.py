"""Isolate the whole test session from the developer's own resembl settings.

``resembl.paths`` reads ``RESEMBL_DATABASE_URL`` before ``DATABASE_URL`` and
``RESEMBL_CONFIG_DIR`` / ``RESEMBL_CACHE_DIR`` before the platform defaults, so
an exported value would point every test (and every CLI child it starts) at the
developer's real database and config. Each test still sets what it needs.

That isolation covers the clock and seed pins too: ``RESEMBL_NOW`` freezes
every timestamp a test reads and ``RESEMBL_SEED`` pins every sampled value
and request id, so an exported pin from a benchmark shell would change
what every later test times and asserts without naming itself. Tests that
want a pin set it themselves (``patch.dict`` / ``monkeypatch`` / explicit
``extra_env``), as the existing pin tests already do; dropping the
inherited ones keeps a verdict from silently depending on the shell it
ran in. (A benchmark figure taken under a pinned clock likewise reads
``0.0`` for its subprocess ``time_elapsed`` — ``benchmarks/benchmark.py``
names that mode beside the figure.)
"""

import os
import tempfile
from pathlib import Path

import pytest

#: Variables that name a database; a test sets its own ``DATABASE_URL``.
_DATABASE_VARIABLES = ("RESEMBL_DATABASE_URL", "DATABASE_URL")

#: Clock/seed pins; a test sets its own when it wants pinned time or ids.
_PIN_VARIABLES = ("RESEMBL_NOW", "RESEMBL_SEED")


def pytest_configure(config: pytest.Config) -> None:
    """Drop exported databases and pins; give the session its own config/cache."""
    for name in _DATABASE_VARIABLES + _PIN_VARIABLES:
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
