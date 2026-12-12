"""Benchmark suite for resembl core operations using pytest-benchmark."""

# pylint: disable=use-implicit-booleaness-not-comparison  # exact comparison with [] is tested

import gc
import hashlib
import io
import itertools
import math
import os
import platform
import sys
import threading
import types
from contextlib import contextmanager, redirect_stderr

import pytest
from sqlmodel import Session, SQLModel, create_engine

from resembl.core import (
    code_create_minhash,
    code_tokenize,
    snippet_add,
    snippet_find_matches,
    string_normalize,
)

_SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "test_data")
_SAMPLE_FILES = sorted(
    os.path.join(_SAMPLE_DIR, f) for f in os.listdir(_SAMPLE_DIR) if f.endswith(".asm")
)

assert _SAMPLE_FILES, "test corpus is missing: no .asm files in tests/test_data"

# Hash every corpus file at import (the fingerprint below), but retain
# only the first twenty files' bytes: they are the only slices any
# consumer reads (sample, large-code join, find queries, DB fixture),
# so retaining all 689 files (~660 KB) bought nothing. Files past the
# retained slice are streamed through the digest in chunks and dropped,
# so session memory stays at the retained slice instead of the corpus.
_RETAINED_LIMIT = 20
_RETAINED_BYTES: dict[str, bytes] = {}
_corpus_digest = hashlib.sha256()
for _index, _path in enumerate(_SAMPLE_FILES):
    _corpus_digest.update(os.path.basename(_path).encode("utf-8"))
    with open(_path, "rb") as _f:
        if _index < _RETAINED_LIMIT:
            _data = _f.read()
            _RETAINED_BYTES[_path] = _data
            _corpus_digest.update(_data)
        else:
            while _chunk := _f.read(65536):
                _corpus_digest.update(_chunk)
_CORPUS_DIGEST = _corpus_digest.hexdigest()
_CORPUS_FINGERPRINT = _CORPUS_DIGEST[:16]
_CORPUS_SIZE = len(_SAMPLE_FILES)

_SAMPLE_CODE = _RETAINED_BYTES[_SAMPLE_FILES[0]].decode("utf-8")

assert _SAMPLE_CODE.strip(), "first corpus file is empty"


def _read_text(path: str) -> str:
    """Return the retained corpus text for ``path`` (first ``_RETAINED_LIMIT`` files)."""
    return _RETAINED_BYTES[path].decode("utf-8")


_LARGE_CODE = "\n".join(_read_text(p) for p in _SAMPLE_FILES[:5])

# The corpus digest above (names plus contents of every file, in order)
# is recorded in each benchmark's ``extra_info`` so a saved figure names
# the workload it timed: without it, a corpus (or sample-selection)
# change silently moves every verdict's sample and two figures read as
# comparable when they timed different inputs.

# Queries for the find benchmark: one per populated snippet, in sorted-file
# order.  Rotating them means a round never re-times the previous round's
# query; repeating one query instead times whichever caches that query
# leaves warm (the LSH banding cache at minimum) and, on the first round,
# the one-shot cold index build.
_FIND_QUERIES = [_read_text(p) for p in _SAMPLE_FILES[:20]]
assert _FIND_QUERIES and all(q.strip() for q in _FIND_QUERIES)
_FIND_ROUNDS = 20

# Floor for a plain ``benchmark(...)`` figure: pytest-benchmark's
# default minimum is 5 rounds and its calibration targets ~1s, but a
# caller can cap either (``--benchmark-max-time`` / ``--benchmark-min-rounds``)
# down to a single round. One sample has no spread, no median, and no
# way to tell a regression from collection noise -- it is the A/A
# floor this suite otherwise lacks. A recorded figure below the floor
# refused below as a capped run, exactly as the pedantic case refuses
# fewer than its named rounds.
_MIN_ROUNDS = 5

# The fingerprint above hashes every corpus file, but the timed workloads
# read named slices of it (the first file, the first five joined, the
# first twenty as queries).  Hashing the corpus alone cannot see a
# selection change -- narrowing ``_FIND_QUERIES`` to ten files times
# different work under an identical fingerprint, so two figures read as
# comparable when they are not.  Fold the selections themselves (slice
# labels and the selected basenames, in order) into the fingerprint, so
# any change to what is timed moves it.
_workload_digest = hashlib.sha256(bytes.fromhex(_CORPUS_DIGEST))
for _label, _selected in (
    ("sample:first", _SAMPLE_FILES[:1]),
    ("large:first5", _SAMPLE_FILES[:5]),
    ("find:first20", _SAMPLE_FILES[:20]),
    ("db:first20", _SAMPLE_FILES[:20]),
):
    _workload_digest.update(_label.encode("utf-8"))
    for _path in _selected:
        _workload_digest.update(os.path.basename(_path).encode("utf-8"))
_WORKLOAD_FINGERPRINT = _workload_digest.hexdigest()[:16]

# Fixed, hand-computed fixture: exact expectations below pin the
# tokenize/normalize/minhash behaviour this suite benchmarks.  The corpus
# benchmarks only need to prove the timed call did real work, the fixed
# fixture proves the work is correct — a regression that tokenized to
# garbage non-empty strings would still pass the corpus checks alone.
_FIXED_CODE = "MOV EAX, 1\nRET"
_FIXED_TOKENS = ["MOV", "REG", "IMM", "RET"]
_FIXED_TOKENS_RAW = ["MOV", "EAX", "1", "RET"]
_FIXED_NORMALIZED = "MOV EAX , 1\nRET"


def _numpy_simd_extensions() -> str:
    """Name the numpy SIMD targets this figure ran on.

    Vector work here is numpy's; the wheel dispatches at runtime, so
    the dispatched targets name the lanes timed: the baseline plus
    every ``__cpu_dispatch__`` entry whose ``__cpu_features__`` entry
    is set. ``__cpu_features__`` alone does not settle a target the
    operator disabled by feature name: ``NPY_DISABLE_CPU_FEATURES=
    AVX512F`` (the common knob) leaves every dispatch target reading
    True while the wide loops no longer run, so a figure saved there
    would read as wide-lane timing it never took. The disabled set
    is therefore named beside the dispatched targets whenever the
    variable is present, instead of trusting the dict alone. The
    enable set is named the same way: ``NPY_ENABLE_CPU_FEATURES=
    X86_V2`` forces baseline-only dispatch (measured on numpy 2.5.5:
    every ``__cpu_features__`` entry except the enabled set reads
    False), so the dispatched-target list alone cannot say whether
    the narrowing came from the host or from the operator's knob --
    and two figures, one host-limited and one knob-limited, must not
    read as the same level. Both variables are numpy's only
    runtime dispatch knobs; setting both together is a numpy fatal.
    Import failure names itself, and a reshaped dict (``__cpu_features__``
    a ``None``, a list, ...) degrades to that same named fallback
    instead of crashing ``_benchmark_mode`` and losing the mode line
    every figure rides on. Every fallback path returns
    :func:`_unavailable_simd_level`, which prints that the figure
    decides nothing: a silent ``unavailable`` beside a figure would
    pass a wrong-level timing as a known one. Mirrors
    ``benchmarks.benchmark``.
    """
    try:
        # Private numpy runtime dicts (no public stub); the fallback
        # below is the contract when numpy is absent or reshapes them.
        from numpy._core._multiarray_umath import (  # ty: ignore[import-not-found]
            __cpu_baseline__,
            __cpu_dispatch__,
            __cpu_features__,
        )
    except Exception:  # pylint: disable=broad-exception-caught
        # Numpy may be absent or reshape these runtime dicts; name it,
        # never crash ``_benchmark_mode``.
        return _unavailable_simd_level()
    try:
        dispatched = [f for f in __cpu_dispatch__ if __cpu_features__.get(f)]
        named = [*__cpu_baseline__, *dispatched]
        text = "+".join(named) if named else "none"
    except Exception:  # pylint: disable=broad-exception-caught
        # A reshaped runtime dict must name itself like an import
        # failure, instead of crashing ``_benchmark_mode`` and losing
        # the mode line every figure rides on.
        return _unavailable_simd_level()
    # A string shape iterates characters instead of raising
    # (``"X86_V2"`` -> ``X+8+6+_+V+2``); a str ``__cpu_features__``
    # with an empty dispatch reads baseline-only with no crash. Only
    # a list/tuple of strings over a dict names a level; every other
    # shape is the same unavailable fallback, never a garbled name a
    # figure could be credited to. Mirrors ``benchmarks.benchmark``.
    if (
        not isinstance(__cpu_baseline__, (list, tuple))
        or not isinstance(__cpu_dispatch__, (list, tuple))
        or not all(isinstance(name, str) for name in __cpu_baseline__)
        or not all(isinstance(name, str) for name in __cpu_dispatch__)
        or not isinstance(__cpu_features__, dict)
    ):
        return _unavailable_simd_level()
    # numpy accepts comma- and space-separated feature lists, so
    # ``AVX512F,X86_V3`` is two features, not one token a saved
    # figure could be credited to: normalize commas to spaces
    # before splitting, and drop empties from leading/trailing or
    # doubled separators. Mirrors ``benchmarks.benchmark``.
    disabled = [
        name
        for name in os.environ.get("NPY_DISABLE_CPU_FEATURES", "").replace(",", " ").split()
        if name
    ]
    if disabled:
        text = f"{text} (disabled: {' '.join(disabled)})"
    enabled = [
        name
        for name in os.environ.get("NPY_ENABLE_CPU_FEATURES", "").replace(",", " ").split()
        if name
    ]
    if enabled:
        text = f"{text} (enabled: {' '.join(enabled)})"
    return text


def _unavailable_simd_level() -> str:
    """Name the unknown SIMD level and state that it decides nothing.

    Every fallback path above returns here so the recorded mode line
    cannot be read as a level: a silent ``unavailable`` beside a
    figure would pass a wrong-level timing as a known one. Naming
    the refusal in-band (in ``extra_info``, not just on stderr,
    which a saved log may drop) keeps a saved figure from being
    credited to a level it never named. Mirrors
    ``benchmarks.benchmark._unavailable_simd_level``.
    """
    print(
        "resembl bench: numpy SIMD level unavailable; figure decides nothing",
        file=sys.stderr,
    )
    return "unavailable (numpy import failed; decides nothing)"


def _benchmark_mode(benchmark) -> str:
    """Name the workload and the mode a timing was (or was not) taken in.

    ``--benchmark-disable`` (the ``pyproject.toml`` addopt) makes the
    fixture run the callable once with no stats: a named single-test
    run then passes with nothing timed, indistinguishable from a real
    measurement in the output. Naming the mode in the recorded stats
    and on stderr keeps a disabled run from standing in for a figure.

    The corpus fingerprint rides along so a saved figure names the input
    files it timed; a figure whose fingerprint differs timed different
    work and is not comparable.

    The interpreter flags ride along too (``optimize``/``dev_mode``/
    ``debug``/GIL), mirroring ``benchmarks.benchmark.benchmark_mode_line``:
    a figure stored under ``-O`` or a debug build is not comparable
    with a plain-interpreter figure, and the mode string must not
    read as one when it is the other. Naming only the version left a
    ``-O`` figure indistinguishable from a plain one in saved stats.

    A pinned ``RESEMBL_NOW``/``RESEMBL_SEED`` rides along the same way:
    under a pin, durations the timed code reads are 0.0 by
    construction and sampled values repeat one stream, so the figure
    timed different work under an unpinned-looking name.
    """
    mode = "benchmark-enable" if not benchmark.disabled else "benchmark-disable"
    gil = getattr(sys, "_is_gil_enabled", None)
    gil_part = f"; gil={'on' if gil() else 'off'}" if callable(gil) else ""
    # A pinned clock/seed changes what the figure timed: under
    # RESEMBL_NOW every duration the code under test reads is 0.0 by
    # construction (clock.monotonic_now), so a figure taken there
    # decides nothing about speed; under RESEMBL_SEED sampled values
    # repeat one stream instead of varying per run. Naming the pin
    # beside the figure (mirroring benchmarks.benchmark) keeps a
    # pinned run from reading as comparable with an unpinned one.
    # Read the variables directly, not clock_pinned()/sample_rng():
    # an unparseable pin must name itself here rather than raise and
    # lose the mode line every figure rides on.
    pins_part = ""
    if os.environ.get("RESEMBL_NOW", "").strip():
        pins_part += "; RESEMBL_NOW pinned (durations read 0.0; decides nothing)"
    if os.environ.get("RESEMBL_SEED", "").strip():
        pins_part += "; RESEMBL_SEED pinned (sampled stream fixed)"
    benchmark.extra_info["build_mode"] = (
        f"python {sys.version.split()[0]}; {mode} (no optimized/unoptimized split: "
        "interpreted code, no compile flag); "
        f"optimize={sys.flags.optimize}; dev_mode={sys.flags.dev_mode}; "
        f"debug={sys.flags.debug}{gil_part}{pins_part}; "
        f"arch {platform.machine()}; numpy SIMD runtime "
        f"{_numpy_simd_extensions()}; shipped ISA level undeclared "
        "(no -march/target flag in tree; numpy wheel dispatch is runtime)"
    )
    benchmark.extra_info["corpus"] = (
        f"{_CORPUS_SIZE} corpus files, sha256:{_CORPUS_FINGERPRINT} "
        f"(truncated; names+contents, sorted); "
        f"workload sha256:{_WORKLOAD_FINGERPRINT} "
        f"(truncated; corpus digest plus timed slices sample:first, "
        f"large:first5, find:first20, db:first20, in order)"
    )
    print(f"resembl bench: {benchmark.extra_info['build_mode']}", file=sys.stderr)
    return mode


def _check_enabled(benchmark, expected_rounds: int | None = None) -> None:
    """Refuse to let benchmark-disabled passes read as measurements.

    In disabled mode the fixture runs each callable once, untimed, with
    empty stats, so a default ``make test`` run passes this file green
    while timing nothing.  That is intended for the correctness pins
    below, but a run that asked for figures (``make bench`` passes
    ``--benchmark-enable``) must never silently degrade: if a later flag
    or addopt flips the mode back, fail loudly naming the mode instead
    of reporting a pass with no rounds behind it.  The plain gate keeps
    its untimed correctness run.

    ``expected_rounds`` is the pedantic case's plumb line: a pedantic
    benchmark that recorded fewer rounds than requested (an aborted
    calibration, a future flag capping rounds) must refuse the whole
    figure, not stand as a smaller sample under the same name.  The
    plain ``benchmark(...)`` cases pass none for the exact count
    (their round count is wall-time-bounded by design), but they are
    held to ``_MIN_ROUNDS``: a one-round figure has no spread and
    decides nothing, so a capped calibration that reaches this check
    with fewer rounds refuses instead of standing as a sample.
    """
    if benchmark.disabled:
        # Plain gate: untimed correctness run by design.  Name the
        # zero timed rounds in the recorded info so a saved disabled
        # run cannot be filed beside enabled figures as a sample of
        # ``expected_rounds`` rounds that were never taken; the
        # refusal below still guards every enabled run.
        benchmark.extra_info["rounds_timed"] = (
            "0 (benchmark-disable: untimed correctness run, no figure; "
            f"pedantic rounds requested: {expected_rounds})"
            if expected_rounds is not None
            else "0 (benchmark-disable: untimed correctness run, no figure)"
        )
        return
    stats = benchmark.stats
    # ``stats`` is None until a timed run records (the fixture's
    # initial shape), and a reshaped stats object must refuse by
    # name here rather than raise a bare AttributeError that reads
    # as a harness crash instead of a refused figure: a missing
    # ``.stats``/``.data`` chain has no rounds behind it either way.
    inner = getattr(stats, "stats", None) if stats is not None else None
    data = getattr(inner, "data", None)
    # Only real timed samples count rounds: a reshaped payload that is
    # truthy but not a sequence of timed samples must read as zero
    # rounds (refused by name below), never as its len() — a
    # five-character string passed the _MIN_ROUNDS floor with no round
    # timed, and a bare int raised TypeError from len() as a harness
    # crash instead of the named refusal. pytest-benchmark records
    # samples as a list of durations; str/bytes are sequences of the
    # wrong unit (characters), so they count as none. A round is one
    # finite, strictly positive numeric duration: a payload of the
    # right length but the wrong unit (five strings, five zeros, five
    # NaNs, five bools) timed nothing and passed the floor on length
    # alone before this count. Int samples are bounded without
    # converting (``math.isfinite`` on a huge int raises
    # OverflowError): no timer returns a duration past 2**63.
    rounds = (
        sum(
            1
            for sample in data
            if (isinstance(sample, int) and not isinstance(sample, bool) and 0 < sample < 2**63)
            or (isinstance(sample, float) and math.isfinite(sample) and sample > 0)
        )
        if isinstance(data, list)
        else 0
    )
    benchmark.extra_info["rounds_timed"] = str(rounds)
    assert rounds >= 1, (
        "benchmark enabled but no rounds recorded: the timed call did not run; "
        "refusing to report a figure with nothing timed (build_mode: "
        f"{benchmark.extra_info.get('build_mode', 'unnamed')})"
    )
    if expected_rounds is None:
        assert rounds >= _MIN_ROUNDS, (
            f"benchmark recorded {rounds} rounds, want at least {_MIN_ROUNDS}: "
            "a single-sample figure has no spread and cannot distinguish a "
            "regression from noise (a capped --benchmark-max-time/-min-rounds "
            "run must not stand as a measurement; build_mode: "
            f"{benchmark.extra_info.get('build_mode', 'unnamed')})"
        )
    if expected_rounds is not None:
        assert rounds == expected_rounds, (
            f"pedantic benchmark recorded {rounds} rounds, want exactly "
            f"{expected_rounds}: a capped or aborted run is not the named "
            "sample and must not be read as it (build_mode: "
            f"{benchmark.extra_info.get('build_mode', 'unnamed')})"
        )


_GC_PAUSE_LOCK = threading.Lock()
_GC_PAUSE_COUNT = 0
_GC_PAUSED_WAS_ENABLED = False


@contextmanager
def _gc_paused():
    """Freeze cyclic GC collection across a timed region.

    The plain ``benchmark(...)`` cases time a single repeated call
    whose allocations the cyclic collector reclaims in periodic
    bursts: a round that happens to trigger a collection reads
    several times the ordinary rounds, and the mean/median over a
    wall-time-bounded sample then depends on where the burst fell
    rather than on the work. pytest-benchmark can freeze GC with
    ``--benchmark-disable-gc``, but ``make bench`` does not pass it,
    so the figure collected garbage time on some runs and not
    others. Disabling here, with the caller's prior state restored
    after, keeps every timed round the same work class; the
    correctness pins after the timed call run with GC as found.

    Overlapping pauses (nested or on concurrent threads) share one
    disable: only the outermost exit re-enables, and only when GC
    was enabled before it. A per-entry save/restore let the first
    exiting pause re-enable GC inside a still-open overlapping
    pause, so that timed region collected garbage it had frozen out.
    """
    global _GC_PAUSE_COUNT, _GC_PAUSED_WAS_ENABLED
    with _GC_PAUSE_LOCK:
        if _GC_PAUSE_COUNT == 0:
            _GC_PAUSED_WAS_ENABLED = gc.isenabled()
            gc.disable()
        _GC_PAUSE_COUNT += 1
    try:
        yield
    finally:
        with _GC_PAUSE_LOCK:
            _GC_PAUSE_COUNT -= 1
            if _GC_PAUSE_COUNT == 0 and _GC_PAUSED_WAS_ENABLED:
                gc.enable()


def _gc_set_enabled(enabled: bool) -> None:
    """Set the process GC switch under the pause lock, pause-aware.

    A direct ``gc.enable()`` while a pause is open on another thread
    re-enabled GC inside its timed region (the pause lock is released
    across the yield, so holding it around the direct write alone
    does not stop the overlap): record the intent in
    ``_GC_PAUSED_WAS_ENABLED`` instead, which the outermost pause
    exit already honours, and leave GC disabled until it runs. At
    count 0 there is no open pause, so the switch applies at once.
    """
    global _GC_PAUSED_WAS_ENABLED
    with _GC_PAUSE_LOCK:
        if _GC_PAUSE_COUNT > 0:
            _GC_PAUSED_WAS_ENABLED = enabled
            return
        if enabled:
            gc.enable()
        else:
            gc.disable()
        _GC_PAUSED_WAS_ENABLED = enabled


# --- Pure function benchmarks (no DB) ---


def _timed_tokenize(code, normalize=True):
    """Time one tokenize whose result is sunk inside the timed call.

    ``benchmark(...)`` returns only the last call's result, so
    asserting on it alone proves that call did work while an
    earlier timed round could short-circuit to an empty list under
    the same figure (the find case below records every such round
    for the same reason). Raising here, inside the timed region,
    refuses the figure instead of letting it record empty-path
    rounds as tokenize work; the caller keeps the last result for
    its untimed pins as before.
    """
    tokens = code_tokenize(code, normalize)
    if not tokens or not all(isinstance(t, str) and t for t in tokens):
        raise AssertionError("tokenize timed an empty path: no tokens")
    return tokens


def _timed_normalize(code):
    """Time one normalize whose result is sunk inside the timed call.

    Same per-round sink as :func:`_timed_tokenize`: an empty return
    must refuse the figure, not hide in rounds ``benchmark(...)``
    does not return.
    """
    text = string_normalize(code)
    if not text.strip():
        raise AssertionError("normalize timed an empty path: empty text")
    return text


def _timed_minhash(code):
    """Time one MinHash creation whose lanes are sunk inside the call.

    An empty-path MinHash leaves every lane at the all-ones
    sentinel, so its self-Jaccard is still 1.0: the post-call
    ``jaccard(self)`` pin alone cannot refuse such rounds.
    Requiring some lane below the sentinel inside the timed call
    proves each round folded tokens, not just cloned a template.
    """
    result = code_create_minhash(code)
    if not bool((result.hashvalues < 0xFFFFFFFF).any()):
        raise AssertionError("minhash timed an empty path: no lane folded")
    return result


def test_bench_tokenize(benchmark):
    """Benchmark tokenizing a real assembly sample.

    One untimed call first, as the minhash cases do: the first
    tokenize in a fresh process pays lexer construction and the
    token-type classification caches the timed repetitions never
    see. ``benchmark(...)`` calibration would absorb it untimed by
    accident of its loop count; warming here makes every timed
    round the warm work the figure names, on purpose. GC is frozen
    across the timed call (``_gc_paused``) so a periodic collection
    burst cannot land inside one round and read as the work.
    """
    _benchmark_mode(benchmark)
    _check_harness_pins()
    code_tokenize(_SAMPLE_CODE)
    with _gc_paused():
        result = benchmark(_timed_tokenize, _SAMPLE_CODE)
    _check_enabled(benchmark)
    assert isinstance(result, list) and result, "tokenize returned no tokens"
    assert all(isinstance(t, str) and t for t in result)
    # Exact pin on the fixed fixture: a silent tokenizer regression
    # (e.g. dropping normalization) changes these tokens.
    assert code_tokenize(_FIXED_CODE) == _FIXED_TOKENS
    assert code_tokenize("") == []


def test_bench_tokenize_no_normalize(benchmark):
    """Benchmark tokenizing without normalization.

    Warmed and GC-frozen like ``test_bench_tokenize``: the first
    call pays lexer/classification setup the timed rounds never
    see, and a collection burst must not land inside a round.
    """
    _benchmark_mode(benchmark)
    code_tokenize(_SAMPLE_CODE, False)
    with _gc_paused():
        result = benchmark(_timed_tokenize, _SAMPLE_CODE, False)
    _check_enabled(benchmark)
    assert isinstance(result, list) and result, "unnormalized tokenize returned no tokens"
    assert all(isinstance(t, str) and t for t in result)
    assert code_tokenize(_FIXED_CODE, normalize=False) == _FIXED_TOKENS_RAW
    assert code_tokenize("", normalize=False) == []


def test_bench_normalize(benchmark):
    """Benchmark string normalization.

    Warmed and GC-frozen like ``test_bench_tokenize``: the first
    call pays lexer/classification setup the timed rounds never
    see, and a collection burst must not land inside a round.
    """
    _benchmark_mode(benchmark)
    string_normalize(_SAMPLE_CODE)
    with _gc_paused():
        result = benchmark(_timed_normalize, _SAMPLE_CODE)
    _check_enabled(benchmark)
    assert isinstance(result, str) and result.strip(), "normalize returned empty text"
    assert string_normalize(_FIXED_CODE) == _FIXED_NORMALIZED
    assert string_normalize("") == ""


def test_bench_minhash_small(benchmark):
    """Benchmark MinHash creation on a small snippet.

    One untimed call first: ``code_create_minhash`` clones a cached
    MinHash template (``minhash_new``), so the first call in a fresh
    process pays permutation generation the timed repetitions never
    see.  ``benchmark(...)`` calibration would absorb it untimed by
    accident of its loop count; warming here makes every timed round
    the warm-clone work the figure names, on purpose.
    """
    _benchmark_mode(benchmark)
    code_create_minhash(_SAMPLE_CODE)
    with _gc_paused():
        result = benchmark(_timed_minhash, _SAMPLE_CODE)
    _check_enabled(benchmark)
    assert result.jaccard(result) == 1.0, "minhash must be self-identical"
    # Self-identity alone holds for any deterministic hash, even a broken
    # one.  Pin: identical code scores 1.0, different code scores < 1.0.
    fixed = code_create_minhash(_FIXED_CODE)
    assert fixed.jaccard(code_create_minhash(_FIXED_CODE)) == 1.0
    assert 0.0 <= fixed.jaccard(code_create_minhash("MOV EAX, 2")) < 1.0


def test_bench_minhash_large(benchmark):
    """Benchmark MinHash creation on a larger combined snippet.

    Warmed like ``test_bench_minhash_small``: the shared MinHash
    template is built once, untimed, so no timed round contains the
    one-shot permutation generation.
    """
    _benchmark_mode(benchmark)
    code_create_minhash(_LARGE_CODE)
    with _gc_paused():
        result = benchmark(_timed_minhash, _LARGE_CODE)
    _check_enabled(benchmark)
    assert result.jaccard(result) == 1.0, "minhash must be self-identical"
    assert result.jaccard(code_create_minhash(_LARGE_CODE)) == 1.0
    assert 0.0 <= result.jaccard(code_create_minhash(_FIXED_CODE)) < 1.0


@pytest.fixture(scope="module")
def db_session():
    """Create an in-memory DB with sample snippets for benchmark queries."""
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    session = Session(engine)
    for path in _SAMPLE_FILES[:20]:
        name = os.path.splitext(os.path.basename(path))[0]
        snippet_add(session, name, _read_text(path))
    yield session
    session.close()


def test_bench_find_matches(benchmark, db_session):
    """Benchmark finding matches in a populated database.

    ``pedantic`` with a rotating query, not ``benchmark(...)`` on one
    repeated query:

    - The first find on a freshly populated database builds the LSH
      index (one-shot work, ~40x a warm find).  ``benchmark(...)``
      calibration absorbs that build into an untimed call only by
      accident of its loop count; an explicit untimed warm-up round
      here builds the index on purpose, so no measured round ever
      contains the build -- and a build regression is not silently
      averaged into, or hidden behind, the warm-find figure.  The cold
      build is measured where it belongs: ``benchmarks/`` cold-find
      timing and the reindex tests, not inside this warm benchmark.
    - Repeating one query times its own cache residue: the returned
      ``(candidate_count, matches)`` is identical every round while
      per-query caches (e.g. the LSH banding cache) stay warm.  Rotating
      one distinct corpus query per round, each warmed once untimed
      above, keeps every round doing the same warm query work at the
      same marked state (index built, banding cache warm) -- no round
      is a first-use cache fill and none re-times a previous round.
    - Fixed rounds, not wall-time-bounded rounds: ``benchmark(...)``
      samples until ~1s elapse, so a faster build is sampled more often
      (more rounds among the same queries does not change the mean, but
      a round count that varies run to run makes two stored runs'
      per-round lists non-comparable).  ``_FIND_ROUNDS`` is the sample.
    """
    _benchmark_mode(benchmark)
    # Warm every rotating query once, untimed, before any timed round:
    # the index build is the one-shot work the warm-up below exists to
    # absorb, and per-query caches (LSH banding) warm on first use.
    # ``pedantic`` warmup_rounds=1 alone consumed only the first query
    # untimed and then timed round 20 re-ran that same warmed query
    # while the other nineteen timed rounds were first-use rounds --
    # one warm round in twenty beside nineteen cold-cache rounds
    # under one figure. Warming all twenty here and starting the
    # timed cycle fresh makes every timed round the same warm class.
    for _warm_query in _FIND_QUERIES:
        snippet_find_matches(db_session, _warm_query, top_n=5)
    queries = itertools.cycle(_FIND_QUERIES)

    def _setup():
        return ((db_session, next(queries)), {"top_n": 5})

    # ``pedantic`` returns only the last round's result, so asserting on
    # it alone proves that round reached scoring while an earlier round
    # could time an empty path (no candidates, no self-match) under the
    # same figure.  Record each call that misses its exact self-match;
    # the good path pays one comparison beside a multi-millisecond find.
    _missed_rounds: list[tuple[int, int]] = []

    def _timed_find(session, query, top_n=5):
        outcome = snippet_find_matches(session, query, top_n=top_n)
        _count_missed, _matches = outcome
        # A perfect score is score_hybrid(1.0, 100.0, w), which for
        # some legal weights lands one ulp below 100 in binary
        # floating point (w=0.0007: 99.99999999999999; the clamp in
        # score_hybrid caps only the over-100 side). ``!= 100.0``
        # would record every round as missed under such a weight, so
        # accept within the same 4-ulp tolerance
        # ``benchmarks.benchmark._is_perfect_score`` uses: the looser
        # 1e-9 bound this once carried admitted a score ~10^4 ulps
        # below perfect (99.9999999995) there, so a round that missed
        # the exact self-match by that much timed a near-miss path
        # under a figure naming exact find work. The ``isfinite``
        # guard refuses NaN/inf by name (as there), not by accident
        # of the comparison.
        if not _matches or not (
            math.isfinite(_matches[0][1]) and abs(_matches[0][1] - 100.0) <= 4 * math.ulp(100.0)
        ):
            _missed_rounds.append((_count_missed, len(_matches)))
        return outcome

    # Freeze GC across the whole pedantic run, as the plain cases do
    # around their timed call: fixture warm-up/calibration call the
    # target untimed, but a periodic collection during any measured
    # round lands in that round's time (find allocates per round), so
    # one collection flips a round's verdict the same way it does for
    # the tokenize/minhash figures. The fixture runner only re-enables
    # GC it saw enabled at runner creation, so a pause taken before
    # ``pedantic`` is restored by the ``with`` exit, not the fixture.
    with _gc_paused():
        _count, result = benchmark.pedantic(
            _timed_find,
            setup=_setup,
            rounds=_FIND_ROUNDS,
            warmup_rounds=1,
            iterations=1,
        )
    assert not _missed_rounds, (
        f"{len(_missed_rounds)} find round(s) returned no exact self-match "
        f"(candidate/result counts: {_missed_rounds}): those rounds timed "
        "an empty path, not the rotating-query find this figure names"
    )
    _check_enabled(benchmark, expected_rounds=_FIND_ROUNDS)
    assert isinstance(result, list) and result, "find_matches returned no matches"
    assert all(score > 0 for _snippet, score in result), "match scores must be positive"
    scores = [score for _snippet, score in result]
    # Pairwise ``>=``, not ``scores == sorted(scores, reverse=True)``:
    # with a NaN score the sorted comparison passes vacuously (sort
    # comparisons against NaN are all false, and list equality's
    # identity shortcut matches the NaN to itself), so ``[100.0, nan]``
    # read as best-first.  ``nan >= x`` is false, so the pairwise form
    # refuses a non-finite score here instead of letting the range
    # assert below be the only guard that happens to catch it.
    assert all(
        scores[i] >= scores[i + 1] for i in range(len(scores) - 1)
    ), "find_matches must return best-first"
    assert all(0.0 < score <= 100.0 for score in scores), "match scores must be in (0, 100]"
    assert len(result) <= 5, "top_n must bound the result"
    # Every populated snippet is its own query's exact match, so each
    # round's work must reach scoring and return a self-match at 100.
    # The per-round check in ``_timed_find`` above proves that for every
    # round; this pins the last round's full ordering the same way.
    # Tolerance, not ``== 100.0``: see ``_timed_find`` on the one-ulp
    # shortfall a legal jaccard_weight can produce. Same 4-ulp bound
    # as ``_timed_find`` and ``benchmarks.benchmark``, so all three
    # perfect-score proofs refuse the same near-misses.
    assert math.isfinite(scores[0]) and abs(scores[0] - 100.0) <= 4 * math.ulp(
        100.0
    ), "rotated find must return the exact self-match first"


# --- Harness self-checks (no timing; run in the plain gate) ---


class _FakeStats:
    """Stand-in for ``benchmark.stats.stats`` carrying ``rounds`` samples.

    Samples are positive durations (``round + 1``): a zero sample
    counts as no round under the finite-positive count in
    :func:`_check_enabled`, so ``list(range(...))`` would carry one
    fewer timed round than named.
    """

    def __init__(self, rounds):
        self.data = [round_ + 1 for round_ in range(rounds)]


class _FakeStatsWrap:
    def __init__(self, rounds):
        self.stats = _FakeStats(rounds)


class _FakeBenchmark:
    """Minimal benchmark fixture double for the harness pins below."""

    def __init__(self, rounds):
        self.disabled = False
        self.stats = _FakeStatsWrap(rounds)
        self.extra_info = {"build_mode": "test"}


def _check_harness_pins() -> None:
    """Pin the capped-run refusal and the GC freeze/restore.

    Not a ``test_*`` function: ``tests/test_makefile.py`` pins this
    file to exactly its six benchmark cases (a dropped case must
    shrink the passed count), so the pins ride inside
    ``test_bench_tokenize``, which the plain gate already runs
    untimed. Before the ``_MIN_ROUNDS`` floor, ``_check_enabled``
    accepted any ``>= 1`` round: a ``--benchmark-max-time`` run that
    calibrated to a single round passed green with a figure that
    has no spread, no median, and no way to distinguish a regression
    from noise.
    """
    # Pin the SIMD naming a recorded figure carries: it must name the
    # dispatched targets numpy actually ran (baseline plus every
    # ``__cpu_dispatch__`` entry whose ``__cpu_features__`` entry is
    # set), never raw host features and never a hardcoded level. A
    # host-feature dump names AVX512F even under
    # ``NPY_DISABLE_CPU_FEATURES`` (where dispatched loops ran at the
    # baseline), so a figure saved there reads as wide-lane timing it
    # never took; a hardcoded string is indistinguishable from either
    # until the machine or the disable list changes. Fake the private
    # numpy dicts through ``sys.modules`` so the pin holds on any host:
    # ``AVX512_SPR`` is in dispatch but not dispatched (False),
    # ``X86_V4`` dispatched, ``AVX2`` a host feature in no dispatch
    # target. An empty dispatch names only the baseline.
    import unittest.mock as _mock

    _fake_umath = types.ModuleType("numpy._core._multiarray_umath")
    _fake_umath.__cpu_baseline__ = ["X86_V2"]  # ty: ignore[missing-attribute]
    _fake_umath.__cpu_dispatch__ = [  # ty: ignore[missing-attribute]
        "X86_V3",
        "X86_V4",
        "AVX512_SPR",
    ]
    _fake_umath.__cpu_features__ = {  # ty: ignore[missing-attribute]
        "X86_V3": True,
        "X86_V4": True,
        "AVX512_SPR": False,
        "AVX2": True,
        "AVX512F": True,
    }
    with _mock.patch.dict(
        sys.modules,
        {"numpy._core._multiarray_umath": _fake_umath},
        clear=False,
    ):
        assert (
            _numpy_simd_extensions() == "X86_V2+X86_V3+X86_V4"
        ), f"figure must name the dispatched SIMD targets, got {_numpy_simd_extensions()!r}"
    _baseline_umath = types.ModuleType("numpy._core._multiarray_umath")
    _baseline_umath.__cpu_baseline__ = ["X86_V2"]  # ty: ignore[missing-attribute]
    _baseline_umath.__cpu_dispatch__ = []  # ty: ignore[missing-attribute]
    _baseline_umath.__cpu_features__ = {}  # ty: ignore[missing-attribute]
    with _mock.patch.dict(
        sys.modules,
        {"numpy._core._multiarray_umath": _baseline_umath},
        clear=False,
    ):
        assert (
            _numpy_simd_extensions() == "X86_V2"
        ), f"baseline-only run must name only the baseline, got {_numpy_simd_extensions()!r}"
    # The dict alone overclaims under a feature-name disable:
    # ``NPY_DISABLE_CPU_FEATURES=AVX512F`` leaves every dispatch entry
    # True (measured: features stay set, wide loops stop), so the
    # disabled set must ride beside the dispatched targets whenever
    # the variable is present.
    with (
        _mock.patch.dict(
            sys.modules,
            {"numpy._core._multiarray_umath": _fake_umath},
            clear=False,
        ),
        _mock.patch.dict(os.environ, {"NPY_DISABLE_CPU_FEATURES": "AVX512F"}),
    ):
        _got = _numpy_simd_extensions()
        assert (
            _got == "X86_V2+X86_V3+X86_V4 (disabled: AVX512F)"
        ), f"disabled features must be named beside dispatched targets, got {_got!r}"
    # The enable knob narrows dispatch the other way (measured: an
    # ``NPY_ENABLE_CPU_FEATURES=X86_V2`` process reads every other
    # feature False), so a baseline-only figure under the knob must
    # name the knob, not read as a host that only dispatched baseline.
    with (
        _mock.patch.dict(
            sys.modules,
            {"numpy._core._multiarray_umath": _baseline_umath},
            clear=False,
        ),
        _mock.patch.dict(os.environ, {"NPY_ENABLE_CPU_FEATURES": "X86_V2"}),
    ):
        _got = _numpy_simd_extensions()
        assert (
            _got == "X86_V2 (enabled: X86_V2)"
        ), f"enabled features must be named beside dispatched targets, got {_got!r}"
    # numpy parses both knobs on commas and whitespace (verified on
    # numpy 2.5.5: ``X86_V3,X86_V4`` disables both targets), so a comma
    # list echoed as one token credits a figure to a feature name no
    # target carries; leading/trailing/doubled separators name nothing
    # extra. Mirrors ``benchmarks/test_benchmark_mode.py``; without
    # this, the tests copy's mode line passed a wrong-level name here
    # while the benchmarks copy refused it.
    for _var, _value, _want in (
        (
            "NPY_DISABLE_CPU_FEATURES",
            "AVX512F,X86_V3",
            "X86_V2+X86_V3+X86_V4 (disabled: AVX512F X86_V3)",
        ),
        (
            "NPY_DISABLE_CPU_FEATURES",
            " AVX512F, X86_V3 ",
            "X86_V2+X86_V3+X86_V4 (disabled: AVX512F X86_V3)",
        ),
        (
            "NPY_ENABLE_CPU_FEATURES",
            "X86_V2,X86_V3",
            "X86_V2+X86_V3+X86_V4 (enabled: X86_V2 X86_V3)",
        ),
        (
            "NPY_ENABLE_CPU_FEATURES",
            ",X86_V2,,X86_V3,",
            "X86_V2+X86_V3+X86_V4 (enabled: X86_V2 X86_V3)",
        ),
    ):
        with (
            _mock.patch.dict(
                sys.modules,
                {"numpy._core._multiarray_umath": _fake_umath},
                clear=False,
            ),
            _mock.patch.dict(os.environ, {_var: _value}),
        ):
            _got = _numpy_simd_extensions()
            assert _got == _want, f"comma-separated {_var} must name each feature, got {_got!r}"
    # String-shaped dicts iterate characters instead of raising
    # (``"X86_V2"`` -> ``X+8+6+_+V+2``): a garbled ISA name a saved
    # figure would be credited to. Only list/tuple-of-str over a dict
    # names a level; every other shape is the unavailable fallback,
    # mirroring ``benchmarks/test_benchmark_mode.py``.
    for _baseline, _dispatch, _features in (
        ("X86_V2", [], {}),
        (["X86_V2"], [], "AVX2"),
        (["X86_V2"], "X86_V3", {"X86_V3": True}),
        (b"X86_V2", [], {}),
        (["X86_V2"], [], None),
        (None, [], {}),
    ):
        _shaped = types.ModuleType("numpy._core._multiarray_umath")
        _shaped.__cpu_baseline__ = _baseline  # ty: ignore[missing-attribute]
        _shaped.__cpu_dispatch__ = _dispatch  # ty: ignore[missing-attribute]
        _shaped.__cpu_features__ = _features  # ty: ignore[missing-attribute]
        with _mock.patch.dict(
            sys.modules,
            {"numpy._core._multiarray_umath": _shaped},
            clear=False,
        ):
            _got = _numpy_simd_extensions()
            assert _got == "unavailable (numpy import failed; decides nothing)", (
                f"string/reshaped CPU dicts must name unavailable, got {_got!r} "
                f"for baseline={_baseline!r} dispatch={_dispatch!r} features={_features!r}"
            )
    # Empty and tuple shapes name their level instead of degrading:
    # an empty baseline+dispatch reads "none" (no lanes dispatched, a
    # figure beside it must not read as a wide level), a tuple names
    # like a list, and a dispatch entry with no features key is
    # baseline-only. The benchmarks mirror pins the empty case; this
    # copy's harness pins did not, so a reshaped-numpy change that
    # garbled only this copy's mode line passed here.
    for _baseline, _dispatch, _features, _want in (
        ([], [], {}, "none"),
        (("X86_V2",), ("X86_V3",), {"X86_V3": True}, "X86_V2+X86_V3"),
        (["X86_V2"], ["X86_V3"], {}, "X86_V2"),
    ):
        _shaped = types.ModuleType("numpy._core._multiarray_umath")
        _shaped.__cpu_baseline__ = _baseline  # ty: ignore[missing-attribute]
        _shaped.__cpu_dispatch__ = _dispatch  # ty: ignore[missing-attribute]
        _shaped.__cpu_features__ = _features  # ty: ignore[missing-attribute]
        with _mock.patch.dict(
            sys.modules,
            {"numpy._core._multiarray_umath": _shaped},
            clear=False,
        ):
            _got = _numpy_simd_extensions()
            assert _got == _want, (
                f"empty/tuple/missing-key CPU dicts must name {_want!r}, got {_got!r} "
                f"for baseline={_baseline!r} dispatch={_dispatch!r} features={_features!r}"
            )
    # The two copies of the SIMD naming must agree with each other
    # on every input, not only with this copy's table above: a figure
    # saved from ``benchmarks/benchmark.py`` and one from this suite
    # naming different levels for the same host/knobs would be read
    # as one level beside two wall times (the review's section 3:
    # base and candidate compared on different levels). Bodies were
    # identical when this pin landed, but nothing compared the
    # copies, so a drift in either passed its own table while the
    # other copy's figure carried a different name. Drive both
    # copies through the same fake dicts and knob envs (including a
    # comma list and a reshaped dict) and require identical strings;
    # the benchmarks copy prints a refusal line on the unavailable
    # path, captured so per-test mode counts stay exact.
    from benchmarks.benchmark import (
        _numpy_simd_extensions as _bench_simd_extensions,
    )

    for _baseline, _dispatch, _features, _env in (
        (["X86_V2"], ["X86_V3", "X86_V4"], {"X86_V3": True, "X86_V4": True}, {}),
        ([], [], {}, {}),
        (["X86_V2"], [], None, {}),
        (
            ["X86_V2"],
            ["X86_V3"],
            {"X86_V3": True},
            {"NPY_DISABLE_CPU_FEATURES": "AVX512F,X86_V3"},
        ),
        (
            ["X86_V2"],
            ["X86_V3"],
            {"X86_V3": True},
            {"NPY_ENABLE_CPU_FEATURES": "X86_V2,X86_V3"},
        ),
    ):
        _cross = types.ModuleType("numpy._core._multiarray_umath")
        _cross.__cpu_baseline__ = _baseline  # ty: ignore[missing-attribute]
        _cross.__cpu_dispatch__ = _dispatch  # ty: ignore[missing-attribute]
        _cross.__cpu_features__ = _features  # ty: ignore[missing-attribute]
        with (
            _mock.patch.dict(
                sys.modules,
                {"numpy._core._multiarray_umath": _cross},
                clear=False,
            ),
            _mock.patch.dict(os.environ, _env, clear=False),
            redirect_stderr(io.StringIO()),
        ):
            # Clear the knobs the case does not set, so a host env
            # cannot leak a suffix into one copy only.
            for _knob in (
                "NPY_DISABLE_CPU_FEATURES",
                "NPY_ENABLE_CPU_FEATURES",
            ):
                if _knob not in _env:
                    os.environ.pop(_knob, None)
            _suite_level = _numpy_simd_extensions()
            _bench_level = _bench_simd_extensions()
        assert _suite_level == _bench_level, (
            "tests and benchmarks copies must name the same SIMD level "
            f"for baseline={_baseline!r} dispatch={_dispatch!r} "
            f"features={_features!r} env={_env!r}: "
            f"suite={_suite_level!r} benchmarks={_bench_level!r}"
        )
    # A pinned clock/seed must be named beside the figure: under
    # RESEMBL_NOW durations read 0.0 by construction, so an unpinned-
    # looking mode line would let a pinned run pass as a measurement
    # (mirrors benchmarks/benchmark.py). An unparseable pin names
    # itself the same way instead of raising and losing the line.
    # The fake mode lines' stderr prints are captured: emitting them
    # would inflate the exact per-test mode counts test_makefile.py
    # asserts over a real bench run's stderr.
    for _pin_env, _pin_text in (
        ({"RESEMBL_NOW": "2024-06-01T12:00:00Z"}, "RESEMBL_NOW pinned"),
        ({"RESEMBL_NOW": "not-a-date"}, "RESEMBL_NOW pinned"),
        ({"RESEMBL_SEED": "123"}, "RESEMBL_SEED pinned"),
    ):
        _pinned_fake = _FakeBenchmark(_MIN_ROUNDS)
        with _mock.patch.dict(os.environ, _pin_env), redirect_stderr(io.StringIO()):
            _benchmark_mode(_pinned_fake)
        assert _pin_text in _pinned_fake.extra_info["build_mode"], (
            f"{_pin_env} must be named in the mode line, got "
            f"{_pinned_fake.extra_info['build_mode']!r}"
        )
    _unpinned_fake = _FakeBenchmark(_MIN_ROUNDS)
    with _mock.patch.dict(os.environ, {}, clear=False), redirect_stderr(io.StringIO()):
        os.environ.pop("RESEMBL_NOW", None)
        os.environ.pop("RESEMBL_SEED", None)
        _benchmark_mode(_unpinned_fake)
    assert (
        "RESEMBL_NOW pinned" not in _unpinned_fake.extra_info["build_mode"]
    ), f"an unpinned run must not name a pin, got {_unpinned_fake.extra_info['build_mode']!r}"
    assert (
        "RESEMBL_SEED pinned" not in _unpinned_fake.extra_info["build_mode"]
    ), f"an unpinned run must not name a pin, got {_unpinned_fake.extra_info['build_mode']!r}"
    # The mode lines of the two copies must name the same pin/ISA
    # facts beside every figure: ``benchmarks.benchmark_mode_line``
    # and this suite's ``_benchmark_mode`` are separate spellings of
    # the same level naming, and a figure saved from one copy beside
    # a wall time from the other must not read as the same level
    # (section 3: base and candidate compared on different levels).
    # The SIMD helper copies above are compared directly; their
    # callers were not, so a pin named in one caller but dropped in
    # the other (RESEMBL_SEED is the live example: named here, and
    # the benchmarks copy names it through a local diagnostics
    # import) passed both copies' own pins while the two saved
    # figures carried different facts. Drive both callers under the
    # same pins and require each pin/ISA fact to appear in both
    # lines, and neither in an unpinned line.
    from benchmarks.benchmark import benchmark_mode_line as _bench_mode_line

    def _mode_facts(line: str) -> dict[str, bool]:
        return {
            "RESEMBL_NOW pinned": "RESEMBL_NOW pinned" in line,
            "RESEMBL_SEED pinned": "RESEMBL_SEED pinned" in line,
            "numpy SIMD runtime": "numpy SIMD runtime" in line,
            "shipped ISA level undeclared": "shipped ISA level undeclared" in line,
        }

    for _pin_env, _want_now, _want_seed in (
        ({"RESEMBL_NOW": "2024-06-01T12:00:00Z"}, True, False),
        ({"RESEMBL_SEED": "123"}, False, True),
        ({"RESEMBL_NOW": "not-a-date", "RESEMBL_SEED": "x"}, True, True),
        ({}, False, False),
    ):
        _suite_fake = _FakeBenchmark(_MIN_ROUNDS)
        with _mock.patch.dict(os.environ, _pin_env, clear=False), redirect_stderr(io.StringIO()):
            for _knob in ("RESEMBL_NOW", "RESEMBL_SEED"):
                if _knob not in _pin_env:
                    os.environ.pop(_knob, None)
            _benchmark_mode(_suite_fake)
            _bench_line = _bench_mode_line()
        _suite_facts = _mode_facts(_suite_fake.extra_info["build_mode"])
        _bench_facts = _mode_facts(_bench_line)
        assert _suite_facts == _bench_facts, (
            "mode-line pin/ISA facts must agree across copies for "
            f"env={_pin_env}: suite={_suite_facts} benchmarks={_bench_facts}"
        )
        assert (
            _suite_facts["RESEMBL_NOW pinned"] is _want_now
        ), f"RESEMBL_NOW fact wrong for env={_pin_env}: {_suite_facts}"
        assert (
            _suite_facts["RESEMBL_SEED pinned"] is _want_seed
        ), f"RESEMBL_SEED fact wrong for env={_pin_env}: {_suite_facts}"
        assert (
            _suite_facts["numpy SIMD runtime"] and _suite_facts["shipped ISA level undeclared"]
        ), f"mode lines must name SIMD runtime and shipped level: {_suite_facts}"
    fake = _FakeBenchmark(1)
    with pytest.raises(AssertionError, match="want at least"):
        _check_enabled(fake)
    assert fake.extra_info["rounds_timed"] == "1"
    floor = _FakeBenchmark(_MIN_ROUNDS)
    _check_enabled(floor)
    assert floor.extra_info["rounds_timed"] == str(_MIN_ROUNDS)
    # ``--benchmark-only`` is a timed ask under xdist too: the
    # session clears skip for it, but xdist still disables every
    # benchmark, so conftest must refuse that pair by name (an
    # only-asked ``-n`` run otherwise passes untimed green).
    from tests.conftest import _benchmark_refusal as _conftest_refusal

    class _FakeConfig:
        """Minimal config double for the conftest refusal pins."""

        def __init__(self, args, opts):
            self.invocation_params = types.SimpleNamespace(args=args)
            self._opts = opts

        def getoption(self, name, default=None):
            return self._opts.get(name, default)

    _only_opts = {
        "benchmark_enable": False,
        "benchmark_disable": True,
        "benchmark_skip": False,
        "benchmark_only": True,
        "dist": "loadscope",
    }
    with _mock.patch.dict(os.environ, {}, clear=False):
        os.environ.pop("PYTEST_XDIST_WORKER", None)
        _refusal = _conftest_refusal(
            _FakeConfig(
                ["pytest", "tests/test_bench.py", "--benchmark-only"], dict(_only_opts)
            )  # ty: ignore[invalid-argument-type]: config double
        )
    assert (
        _refusal is not None and "xdist is active" in _refusal
    ), f"--benchmark-only under xdist must refuse by name, got {_refusal!r}"
    assert (
        _conftest_refusal(
            _FakeConfig(  # ty: ignore[invalid-argument-type]: config double
                ["pytest", "tests/test_bench.py", "--benchmark-only"],
                {**_only_opts, "dist": "no"},
            )
        )
        is None
    ), "--benchmark-only without xdist times and must not refuse"
    # A bench selection spelled ``-k bench_...`` (no ``test_bench``
    # substring) plus a parsed timed ask must refuse under xdist
    # and under skip too: the earlier gate required the literal
    # enable text in the invocation, so ``-k bench_tokenize
    # --benchmark-only`` under xdist and an addopts-parsed enable
    # under xdist beside ``-k bench_...`` early-returned green
    # untimed, and ``-k bench_tokenize --benchmark-skip`` skipped
    # every selected bench test with exit 0.
    _r = _conftest_refusal(
        _FakeConfig(  # ty: ignore[invalid-argument-type]: config double
            ["pytest", "tests/", "-k", "bench_tokenize", "--benchmark-only"],
            dict(_only_opts),
        )
    )
    assert (
        _r is not None and "xdist is active" in _r
    ), f"-k bench_ --benchmark-only under xdist must refuse, got {_r!r}"
    _r = _conftest_refusal(
        _FakeConfig(  # ty: ignore[invalid-argument-type]: config double
            [
                "pytest",
                "tests/",
                "-k",
                "bench_tokenize",
                "-o",
                "addopts=--benchmark-enable",
            ],
            {
                "benchmark_enable": True,
                "benchmark_disable": False,
                "benchmark_skip": False,
                "benchmark_only": False,
                "dist": "loadscope",
            },
        )
    )
    assert (
        _r is not None and "xdist is active" in _r
    ), f"addopts-parsed enable + -k bench_ under xdist must refuse, got {_r!r}"
    _r = _conftest_refusal(
        _FakeConfig(  # ty: ignore[invalid-argument-type]: config double
            ["pytest", "tests/", "-k", "bench_tokenize", "--benchmark-skip"],
            {
                "benchmark_enable": False,
                "benchmark_disable": False,
                "benchmark_skip": True,
                "benchmark_only": False,
                "dist": "no",
            },
        )
    )
    assert (
        _r is not None and "--benchmark-skip is active" in _r
    ), f"-k bench_ --benchmark-skip must refuse, got {_r!r}"
    # A bench selection spelled with neither bench substring nor a
    # timed ask still skips its bench tests green under
    # ``--benchmark-skip``: ``pytest tests/ -k tokenize
    # --benchmark-skip`` selected the bench tokenize tests (the
    # keyword carries no "bench"), skipped both, and exited 0.
    # The configure-time name scans see no bench selection there;
    # collection passes ``bench_selected`` from the selected
    # items, and that evidence alone must refuse the skip.
    _r = _conftest_refusal(
        _FakeConfig(  # ty: ignore[invalid-argument-type]: config double
            ["pytest", "tests/", "-k", "tokenize", "--benchmark-skip"],
            {
                "benchmark_enable": False,
                "benchmark_disable": False,
                "benchmark_skip": True,
                "benchmark_only": False,
                "dist": "no",
            },
        ),
        bench_selected=True,
    )
    assert (
        _r is not None and "--benchmark-skip is active" in _r
    ), f"selected bench test under --benchmark-skip must refuse, got {_r!r}"
    # The same selection without the collection evidence keeps
    # the old name-scan verdict (no refusal), and a non-bench
    # selection never carries the evidence, so neither shape
    # refuses a run that reaches no bench test.
    _r = _conftest_refusal(
        _FakeConfig(  # ty: ignore[invalid-argument-type]: config double
            ["pytest", "tests/", "-k", "tokenize", "--benchmark-skip"],
            {
                "benchmark_enable": False,
                "benchmark_disable": False,
                "benchmark_skip": True,
                "benchmark_only": False,
                "dist": "no",
            },
        )
    )
    assert _r is None, f"name-scan-only -k tokenize skip must not refuse, got {_r!r}"
    # A reshaped stats chain (no ``.stats``/``.data``) has zero
    # rounds behind it and must refuse by name, not raise a bare
    # AttributeError that reads as a harness crash beside a figure
    # claim: ``stats is None`` already refused that way; a present
    # but shapeless stats object now refuses the same way.
    _bad = _FakeBenchmark(_MIN_ROUNDS)
    _bad.stats = object()  # ty: ignore[invalid-assignment]: shapeless-stats probe
    with pytest.raises(AssertionError, match="no rounds recorded"):
        _check_enabled(_bad)
    assert _bad.extra_info["rounds_timed"] == "0"
    _bad2 = _FakeBenchmark(_MIN_ROUNDS)
    _bad2.stats.stats = None  # ty: ignore[invalid-assignment]: shapeless-stats probe
    with pytest.raises(AssertionError, match="no rounds recorded"):
        _check_enabled(_bad2)
    assert _bad2.extra_info["rounds_timed"] == "0"
    # A reshaped payload with a len() of the wrong unit counts no
    # rounds: a string of _MIN_ROUNDS characters timed nothing and
    # previously passed the floor on character count alone, and a
    # bare int crashed len() instead of refusing by name.
    _bad3 = _FakeBenchmark(_MIN_ROUNDS)
    _bad3.stats.stats.data = "12345"  # ty: ignore[invalid-assignment]: reshaped-stats probe
    with pytest.raises(AssertionError, match="no rounds recorded"):
        _check_enabled(_bad3)
    assert _bad3.extra_info["rounds_timed"] == "0"
    _bad4 = _FakeBenchmark(_MIN_ROUNDS)
    _bad4.stats.stats.data = 12345  # ty: ignore[invalid-assignment]: reshaped-stats probe
    with pytest.raises(AssertionError, match="no rounds recorded"):
        _check_enabled(_bad4)
    assert _bad4.extra_info["rounds_timed"] == "0"
    # A reshaped payload of the right length but the wrong unit times
    # nothing: five strings, five zeros, five NaNs and five bools each
    # passed the floor on len() alone before the finite-positive
    # count, and a huge int must refuse by that count rather than
    # raise OverflowError from a finiteness conversion. One real
    # sample among zeros counts one round, below the floor by name.
    for _payload in (
        ["0.1"] * _MIN_ROUNDS,
        [0.0] * _MIN_ROUNDS,
        [float("nan")] * _MIN_ROUNDS,
        [True] * _MIN_ROUNDS,
        [10**5000] * _MIN_ROUNDS,
    ):
        _bad5 = _FakeBenchmark(_MIN_ROUNDS)
        _bad5.stats.stats.data = _payload  # ty: ignore[invalid-assignment]: reshaped-stats probe
        with pytest.raises(AssertionError, match="no rounds recorded"):
            _check_enabled(_bad5)
        assert _bad5.extra_info["rounds_timed"] == "0"
    _bad6 = _FakeBenchmark(_MIN_ROUNDS)
    _bad6.stats.stats.data = [  # ty: ignore[invalid-assignment]: reshaped-stats probe
        0.1,
        0.0,
        0.0,
        0.0,
        0.0,
    ]
    with pytest.raises(AssertionError, match="want at least"):
        _check_enabled(_bad6)
    assert _bad6.extra_info["rounds_timed"] == "1"
    # Direct GC writes go through _gc_set_enabled, not gc.enable()/
    # disable() bare: the process GC switch is the same shared state
    # _gc_paused guards, and a bare write re-enabled GC inside an
    # overlapping pause on another thread (proven: holder saw
    # isenabled()==True mid-pause after a bare gc.enable()).
    _gc_set_enabled(True)
    with _gc_paused():
        assert not gc.isenabled()
    assert gc.isenabled()
    _gc_set_enabled(False)
    try:
        with _gc_paused():
            assert not gc.isenabled()
        assert not gc.isenabled(), "prior disabled state must be restored"
    finally:
        _gc_set_enabled(True)
    # Overlapping pauses on *different* threads: the inner (holder)
    # thread's exit must not re-enable GC inside the still-open outer
    # pause, and a pause-aware _gc_set_enabled(True) issued while a
    # pause is open must defer to the outermost exit rather than
    # re-enabling mid-region. A per-entry save/restore (or a bare
    # gc.enable()) passed the same-thread nesting above while letting
    # a timed region on one thread collect garbage another thread
    # had frozen out.
    _gc_set_enabled(True)
    _entered = threading.Event()
    _release = threading.Event()
    _holder_mid: list[bool] = []

    def _holder() -> None:
        with _gc_paused():
            _holder_mid.append(gc.isenabled())
            _entered.set()
            _release.wait(timeout=10)
            _holder_mid.append(gc.isenabled())

    with _gc_paused():
        _holder_thread = threading.Thread(target=_holder, daemon=True)
        try:
            _holder_thread.start()
            assert _entered.wait(timeout=10), "holder thread never entered its pause"
            assert not gc.isenabled(), "overlapping pause must keep GC disabled"
            _gc_set_enabled(True)
            assert not gc.isenabled(), "deferred enable must not re-enable mid-pause"
            _release.set()
            _holder_thread.join(timeout=10)
            assert not _holder_thread.is_alive(), "holder thread never finished"
            assert _holder_mid == [
                False,
                False,
            ], f"holder saw GC enabled inside overlapping pauses: {_holder_mid}"
            assert not gc.isenabled(), "inner exit re-enabled GC inside the outer pause"
        finally:
            # Release the holder even when an assert above failed:
            # without this it stayed parked in its pause (GC disabled
            # process-wide, pause count held) until its wait timed out,
            # and as a non-daemon thread it blocked interpreter exit.
            # A failed assertion above must not orphan the holder: it holds
            # a _gc_paused count (GC disabled process-wide) until released,
            # so release and join it on every exit path before the outer
            # pause unwinds and this test returns.
            _release.set()
            if _holder_thread.ident is not None:
                _holder_thread.join(timeout=10)
    assert gc.isenabled(), "outermost pause exit must restore the prior enabled state"
