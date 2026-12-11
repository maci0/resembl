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
    """Drop exported databases and pins; give the session its own config/cache.

    Refuse a ``--benchmark-skip`` figure on a ``test_bench.py`` run:
    pytest-benchmark's ``--benchmark-skip`` skips every benchmark
    test and exits 0, and ``--benchmark-enable`` does not override
    it in either flag order, so ``make bench
    PYTEST_ARGS=--benchmark-skip`` timed nothing while reporting
    green. The Makefile's text scan cannot see the
    ``-o addopts=--benchmark-skip`` spelling, but the parsed option
    is the same either way, so the refusal reads
    ``config.option`` here rather than the flag text. The plain
    gate keeps ``--benchmark-disable`` from ``addopts`` (untimed
    correctness runs), and ``--benchmark-skip`` on any other file
    stays legal.
    """
    for name in _DATABASE_VARIABLES + _PIN_VARIABLES:
        os.environ.pop(name, None)
    # ``make bench``/``test-one`` name ``test_bench.py`` on the pytest
    # command line (``make bench`` passes the file; ``test-one`` the
    # file or one ``test_bench_...`` nodeid under it), and GNU make
    # does not export MAKECMDGOALS to recipes, so the invocation --
    # not the shell text -- is checked. A direct
    # ``pytest --benchmark-skip`` run on the same file is likewise
    # refused: it asked for a figure and timed nothing. A plain-gate
    # run (``--benchmark-disable`` from ``addopts``, every non-benchmark
    # test) never carries ``benchmark_skip``, so it is untouched.
    invoked = " ".join(config.invocation_params.args)
    if "test_bench.py" in invoked:
        option = config.option
        if getattr(option, "benchmark_skip", False):
            raise pytest.UsageError(
                "benchmark run refused: --benchmark-skip is active, so every "
                "benchmark test skips and nothing is timed (--benchmark-enable "
                "does not override --benchmark-skip in either order); "
                "drop --benchmark-skip (including -o addopts= spelling) to time"
            )
    scratch = Path(tempfile.mkdtemp(prefix="resembl-tests-"))
    config.add_cleanup(lambda: _remove_tree(scratch))
    os.environ["RESEMBL_CONFIG_DIR"] = str(scratch / "config")
    os.environ["RESEMBL_CACHE_DIR"] = str(scratch / "cache")


def _remove_tree(path: Path) -> None:
    import shutil

    # A serve child a test stopped may still be closing a file here at session end;
    # the directory is scratch either way.
    shutil.rmtree(path, ignore_errors=True)
