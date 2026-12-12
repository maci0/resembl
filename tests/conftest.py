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


def _benchmark_refusal(config: pytest.Config, bench_selected: bool = False) -> str | None:
    """Name why a ``test_bench.py`` invocation times nothing, else ``None``.

    The parsed options, never the flag text: ``-o addopts=`` (and
    ``PYTEST_ADDOPTS``) spellings carry no ``--benchmark-...`` text
    for the Makefile scan, yet parse to the same verdict. Two modes
    time nothing while exiting 0:

    - ``--benchmark-skip`` skips every benchmark test;
      ``--benchmark-enable`` does not override it in either order
      (``--benchmark-only`` does: the session clears skip when
      only is set, so skip beside only times and must not refuse).
    - ``--benchmark-disable`` runs each callable once untimed.
      ``pyproject.toml`` addopts carries it for the plain gate, so
      addopts alone is the legal untimed correctness run -- but an
      invocation that also asked to time (``--benchmark-enable``,
      the spelling ``make bench``/``test-one`` pass, in its own
      args or in an ``-o addopts=`` value) with disable also parsed
      on reports green with no rounds: pytest-benchmark computes
      ``disabled = benchmark_disable and not benchmark_enable``
      only when enable wins outright, and an enable parsed beside
      a disable from another source (addopts ``--benchmark-disable``
      after the command-line ``--benchmark-enable``) leaves
      ``benchmark_disable`` set, which its session reads as
      disabled. The refusal is therefore: enable asked, disable
      parsed on. An invocation with no enable asked is the untimed
      gate and passes; enable parsed on with disable off times and
      passes.
    - an xdist worker (``PYTEST_XDIST_WORKER`` set, or a ``dist``
      mode): the session sets ``disabled`` for any active dist
      when neither skip nor disable already holds, so an enabled
      run under ``-n``/``--dist`` (or an inherited worker env)
      times nothing while exiting 0; ``test_bench.py`` then reads
      ``benchmark-disable`` and its plain gate passes untimed.

    ``build_mode`` in ``test_bench.py`` names the mode beside figures
    already taken; this refusal covers the run that never reaches it
    (skip) or reaches it untimed under a timed name (disable).
    """
    invoked_args = list(config.invocation_params.args)
    invoked = " ".join(invoked_args)
    # ``-k``/``--deselect``/``--ignore`` selections name no file yet
    # run bench tests: ``pytest tests/ -k test_bench_tokenize
    # --benchmark-skip`` exits 0 with every bench test skipped, and
    # the enable-then-disable spellings time nothing the same way.
    # A bench-fixture test name in the invocation is the selection's
    # own evidence -- a non-bench ``test_bench_`` name under another
    # file (``tests/test_scaling.py``) also matches that substring,
    # so the refusal still requires a timed mode to have been asked
    # (skip active, or enable asked) before it can fire: an untimed
    # ``-k test_bench_run_...`` run carries neither and passes.
    bench_named = "test_bench.py" in invoked or "test_bench_" in invoked
    # Contradictory timed asks refuse even when no bench name rides
    # along: ``-k`` spellings such as ``bench_tokenize`` or ``bench``
    # select the bench tests without either substring above, so
    # ``pytest tests/ -k bench_tokenize --benchmark-enable
    # --benchmark-skip`` exited 0 with every selected bench test
    # skipped and nothing timed -- a timed name on an untimed run.
    # Enable beside skip can never time (skip wins in either order),
    # so refusing it names no run that could have produced a figure;
    # enable asked with disable parsed on and enable unparsed is the
    # same shape (the enable text rode a non-option argument).
    enable_asked_early = "--benchmark-enable" in invoked
    # ``--benchmark-only`` clears skip in the session
    # (``if self.skip and self.only: self.skip = False``), so skip
    # beside only times; refusing it would fail a run that does
    # time. Only skips, beside enable, and only beside disabled
    # (the session refuses that pair itself) still time nothing.
    benchmark_only = bool(config.getoption("benchmark_only", False))
    skip_active = bool(config.getoption("benchmark_skip", False)) and not benchmark_only
    # A timed ask need not spell ``--benchmark-enable``: parsed
    # alone it reaches the session through ``-o addopts=`` or
    # ``PYTEST_ADDOPTS`` with no such text in the invocation, and
    # ``--benchmark-only`` is its own timed ask. Either parsed ask
    # must enter the gate below even when no bench name rides
    # along, or ``-k bench_tokenize --benchmark-only`` under xdist
    # (and an addopts-parsed enable under xdist beside a ``-k
    # bench_...`` selection) early-returned green untimed: the
    # session disables every benchmark under xdist regardless of
    # the enable/disable pair.
    enable_parsed_early = bool(config.getoption("benchmark_enable", False))
    timed_ask = enable_asked_early or enable_parsed_early or benchmark_only
    # ``-k``/``-m`` expressions select bench tests without either
    # bench substring above (``-k bench_tokenize``): token scan of
    # the invocation plus the parsed expressions, so addopts/env
    # spellings count too. Beside an active skip such a selection
    # skips every selected bench test and exits 0.
    bench_flagged = False
    for _idx, _tok in enumerate(invoked_args):
        _val = ""
        if _tok in {"-k", "--keyword", "-m", "--marker"} and _idx + 1 < len(invoked_args):
            _val = str(invoked_args[_idx + 1])
        elif _tok.startswith(("-k", "-m")) and len(_tok) > 2:
            _val = _tok[2:].lstrip("=")
        elif "=" in _tok and _tok.split("=", 1)[0] in {
            "--keyword",
            "--marker",
        }:
            _val = _tok.split("=", 1)[1]
        if "bench" in _val:
            bench_flagged = True
            break
    if not bench_flagged:
        for _opt in ("keyword", "markexpr"):
            try:
                _expr = str(config.getoption(_opt, "") or "")
            except Exception:  # pylint: disable=broad-exception-caught
                _expr = ""
            if "bench" in _expr:
                bench_flagged = True
                break
    # ``bench_selected`` is the collection's own evidence (see
    # ``pytest_collection_modifyitems``): a ``-k tokenize`` or a
    # plain ``tests/`` run selects bench tests with neither bench
    # substring nor a timed ask in the invocation, so the name
    # scans above see no bench selection at all -- yet an active
    # skip still skips every selected bench test and exits 0, and
    # a timed ask under xdist still disables them untimed. The
    # collection passes True only when a selected item really is
    # a ``test_bench.py`` test, so a non-bench run carrying
    # ``--benchmark-skip`` (or xdist) still passes here.
    if not bench_named and not bench_flagged and not timed_ask and not bench_selected:
        return None
    if skip_active:
        return (
            "--benchmark-skip is active, so every benchmark test skips "
            "and nothing is timed (--benchmark-enable does not override "
            "--benchmark-skip in either order); drop --benchmark-skip "
            "(including -o addopts= spelling) to time"
        )
    # Parsed dests are separate store_true flags. A timed invocation
    # asks with ``--benchmark-enable`` (own args, or inside an
    # ``-o addopts=`` value); if ``--benchmark-disable`` also parsed
    # on -- from addopts in pyproject, ``-o addopts=``, or
    # PYTEST_ADDOPTS -- the session runs untimed. Read both dests
    # through getoption so missing-plugin shapes degrade to no
    # refusal rather than AttributeError.
    enable_asked = "--benchmark-enable" in invoked
    disable_parsed = bool(config.getoption("benchmark_disable", False))
    enable_parsed = bool(config.getoption("benchmark_enable", False))
    if enable_asked and disable_parsed and not enable_parsed:
        return (
            "--benchmark-disable is active beside --benchmark-enable, so "
            "this timed run times nothing (each callable runs once "
            "untimed and exits green); drop --benchmark-disable "
            "(including -o addopts= and PYTEST_ADDOPTS spellings) to time"
        )
    if enable_asked and disable_parsed and enable_parsed:
        # Both parsed on: pytest-benchmark's session disables only
        # when disable wins outright (``disable and not enable``),
        # so this shape times -- unless an addopts disable arrived
        # after the command-line enable, which the parsed pair
        # cannot order. The command-line order is in the invocation
        # args: an ``-o addopts=...--benchmark-disable`` token after
        # ``--benchmark-enable`` (or a PYTEST_ADDOPTS disable, which
        # pytest applies after addopts) flips the fixture to
        # disabled even with both dests set. Refuse that order by
        # token position in the joined invocation.
        enable_at = invoked.find("--benchmark-enable")
        disable_at = invoked.rfind("--benchmark-disable")
        addopts_at = invoked.find("addopts=")
        env_disable = "--benchmark-disable" in os.environ.get("PYTEST_ADDOPTS", "")
        if env_disable or 0 <= enable_at < addopts_at < disable_at:
            return (
                "--benchmark-disable after --benchmark-enable (addopts= "
                "or PYTEST_ADDOPTS) disables this timed run, so it "
                "times nothing (each callable runs once untimed and "
                "exits green); drop --benchmark-disable to time"
            )
    # xdist disables every benchmark in the session regardless of
    # the enable/disable pair when dist is active and neither skip
    # nor disable already held: a timed name under
    # ``-n``/``--dist``/worker env passes green untimed, which
    # ``_check_enabled`` in test_bench.py deliberately lets through
    # as the plain correctness gate. Refuse it here, where the
    # timed ask is known. ``dist`` is registered only when xdist
    # is installed, so a failed read means no dist option ran.
    try:
        dist_mode = str(config.getoption("dist", "no"))
    except Exception:  # pylint: disable=broad-exception-caught
        dist_mode = "no"
    xdist_active = dist_mode != "no" or bool(os.environ.get("PYTEST_XDIST_WORKER"))
    # ``--benchmark-only`` is its own timed ask (the session clears
    # skip and times only benchmarks), so it must refuse under xdist
    # exactly like ``--benchmark-enable``: an only-asked run under
    # ``-n`` read as ``benchmark-disable`` in test_bench.py and passed
    # untimed under a timed name.
    only_asked = bool(config.getoption("benchmark_only", False))
    if (enable_asked or enable_parsed or only_asked) and xdist_active:
        return (
            "xdist is active (-n/--dist or PYTEST_XDIST_WORKER), so "
            "pytest-benchmark disables every benchmark and this timed "
            "run times nothing (each callable runs once untimed and "
            "exits green); drop xdist to time"
        )
    return None


def _is_bench_item(item) -> bool:
    """Report whether a collected item is a ``test_bench.py`` test."""
    path = getattr(item, "path", None)
    if path is not None:
        return str(path).replace("\\", "/").endswith("/tests/test_bench.py") or str(path).replace(
            "\\", "/"
        ).endswith("tests/test_bench.py")
    nodeid = str(getattr(item, "nodeid", "")).split("::", 1)[0].replace("\\", "/")
    return nodeid.endswith("tests/test_bench.py")


def pytest_collection_modifyitems(config: pytest.Config, items: list) -> None:
    """Refuse a selected bench test that would run timed-nothing.

    The configure-time refusal reads the invocation text, which
    cannot see a bench selection spelled without either bench
    substring and without a timed ask (``-k tokenize``, a plain
    ``tests/`` directory, a glob): ``pytest tests/ -k tokenize
    --benchmark-skip`` skipped the selected bench tests and
    exited 0 -- fewer results than cases under a green verdict.
    Collection knows the selected items exactly, so re-ask
    :func:`_benchmark_refusal` with ``bench_selected`` set from
    the items themselves. The plain gate (``--benchmark-disable``
    from addopts, no timed ask, no skip) asks for no figure and
    still passes, as does any run selecting no bench test.
    """
    if not any(_is_bench_item(item) for item in items):
        return
    refusal = _benchmark_refusal(config, bench_selected=True)
    if refusal is not None:
        raise pytest.UsageError(f"benchmark run refused: {refusal}")


def pytest_configure(config: pytest.Config) -> None:
    """Drop exported databases and pins; give the session its own config/cache.

    Refuse a ``test_bench.py`` run that asked for a figure but times
    nothing (``--benchmark-skip``, or enable-then-disable), reading
    the parsed option so ``-o addopts=`` spellings refuse too; see
    :func:`_benchmark_refusal`. ``make bench``/``test-one`` name
    ``test_bench.py`` on the pytest command line (``make bench``
    passes the file; ``test-one`` the file or one ``test_bench_...``
    nodeid under it), and GNU make does not export MAKECMDGOALS to
    recipes, so the invocation -- not the shell text -- is checked.
    The plain gate (``--benchmark-disable`` from ``addopts``, every
    non-benchmark test) asked for no figure and stays untouched.
    """
    for name in _DATABASE_VARIABLES + _PIN_VARIABLES:
        os.environ.pop(name, None)
    refusal = _benchmark_refusal(config)
    if refusal is not None:
        raise pytest.UsageError(f"benchmark run refused: {refusal}")
    scratch = Path(tempfile.mkdtemp(prefix="resembl-tests-"))
    config.add_cleanup(lambda: _remove_tree(scratch))
    os.environ["RESEMBL_CONFIG_DIR"] = str(scratch / "config")
    os.environ["RESEMBL_CACHE_DIR"] = str(scratch / "cache")


def _remove_tree(path: Path) -> None:
    import shutil

    # A serve child a test stopped may still be closing a file here at session end;
    # the directory is scratch either way.
    shutil.rmtree(path, ignore_errors=True)
