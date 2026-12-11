"""Benchmark suite for resembl core operations using pytest-benchmark."""

# pylint: disable=use-implicit-booleaness-not-comparison  # exact comparison with [] is tested

import hashlib
import itertools
import os
import platform
import sys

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

# Read every corpus file exactly once as bytes; the fingerprint, sample
# code, large-code join and find queries all derive from this cache
# instead of re-reading the 689-file corpus per consumer at import.
_CORPUS_BYTES: dict[str, bytes] = {}
for _path in _SAMPLE_FILES:
    with open(_path, "rb") as _f:
        _CORPUS_BYTES[_path] = _f.read()

_SAMPLE_CODE = _CORPUS_BYTES[_SAMPLE_FILES[0]].decode("utf-8")

assert _SAMPLE_CODE.strip(), "first corpus file is empty"


def _read_text(path: str) -> str:
    """Return the cached corpus text for ``path`` (single disk read)."""
    return _CORPUS_BYTES[path].decode("utf-8")


_LARGE_CODE = "\n".join(_read_text(p) for p in _SAMPLE_FILES[:5])

# Names plus contents of every corpus file this suite reads its workload
# from, hashed once at import.  Recorded in each benchmark's ``extra_info``
# so a saved figure names the workload it timed: without it, a corpus (or
# sample-selection) change silently moves every verdict's sample and two
# figures read as comparable when they timed different inputs.
_corpus_digest = hashlib.sha256()
for _path in _SAMPLE_FILES:
    _corpus_digest.update(os.path.basename(_path).encode("utf-8"))
    _corpus_digest.update(_CORPUS_BYTES[_path])
_CORPUS_FINGERPRINT = _corpus_digest.hexdigest()[:16]
_CORPUS_SIZE = len(_SAMPLE_FILES)

# Queries for the find benchmark: one per populated snippet, in sorted-file
# order.  Rotating them means a round never re-times the previous round's
# query; repeating one query instead times whichever caches that query
# leaves warm (the LSH banding cache at minimum) and, on the first round,
# the one-shot cold index build.
_FIND_QUERIES = [_read_text(p) for p in _SAMPLE_FILES[:20]]
assert _FIND_QUERIES and all(q.strip() for q in _FIND_QUERIES)
_FIND_ROUNDS = 20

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
    """Name numpy runtime SIMD extensions this figure ran on.

    Vector work here is numpy's; the wheel dispatches at runtime, so
    the extension list names the lanes timed. Import failure names itself.
    """
    try:
        from numpy._core._multiarray_umath import __cpu_features__
    except Exception:  # pylint: disable=broad-except
        return "unavailable (numpy import failed)"
    enabled = sorted(k for k, v in __cpu_features__.items() if v)
    return ",".join(enabled) if enabled else "none"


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
    """
    mode = "benchmark-enable" if not benchmark.disabled else "benchmark-disable"
    benchmark.extra_info["build_mode"] = (
        f"python {sys.version.split()[0]}; {mode} (no optimized/unoptimized split: "
        "interpreted code, no compile flag); "
        f"arch {platform.machine()}; numpy SIMD runtime "
        f"{_numpy_simd_extensions()}; shipped ISA level undeclared "
        "(no -march/target flag in tree; numpy wheel dispatch is runtime)"
    )
    benchmark.extra_info["corpus"] = (
        f"{_CORPUS_SIZE} corpus files, sha256:{_CORPUS_FINGERPRINT} "
        f"(truncated; names+contents, sorted)"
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
    plain ``benchmark(...)`` cases pass none: their round count is
    wall-time-bounded by design, so only ``>= 1`` decides there.
    """
    if benchmark.disabled:
        return
    stats = benchmark.stats
    data = stats.stats.data if stats is not None else []
    rounds = len(data)
    assert rounds >= 1, (
        "benchmark enabled but no rounds recorded: the timed call did not run; "
        "refusing to report a figure with nothing timed (build_mode: "
        f"{benchmark.extra_info.get('build_mode', 'unnamed')})"
    )
    if expected_rounds is not None:
        assert rounds == expected_rounds, (
            f"pedantic benchmark recorded {rounds} rounds, want exactly "
            f"{expected_rounds}: a capped or aborted run is not the named "
            "sample and must not be read as it (build_mode: "
            f"{benchmark.extra_info.get('build_mode', 'unnamed')})"
        )


# --- Pure function benchmarks (no DB) ---


def test_bench_tokenize(benchmark):
    """Benchmark tokenizing a real assembly sample."""
    _benchmark_mode(benchmark)
    result = benchmark(code_tokenize, _SAMPLE_CODE)
    _check_enabled(benchmark)
    assert isinstance(result, list) and result, "tokenize returned no tokens"
    assert all(isinstance(t, str) and t for t in result)
    # Exact pin on the fixed fixture: a silent tokenizer regression
    # (e.g. dropping normalization) changes these tokens.
    assert code_tokenize(_FIXED_CODE) == _FIXED_TOKENS
    assert code_tokenize("") == []


def test_bench_tokenize_no_normalize(benchmark):
    """Benchmark tokenizing without normalization."""
    _benchmark_mode(benchmark)
    result = benchmark(code_tokenize, _SAMPLE_CODE, False)
    _check_enabled(benchmark)
    assert isinstance(result, list) and result, "unnormalized tokenize returned no tokens"
    assert all(isinstance(t, str) and t for t in result)
    assert code_tokenize(_FIXED_CODE, normalize=False) == _FIXED_TOKENS_RAW
    assert code_tokenize("", normalize=False) == []


def test_bench_normalize(benchmark):
    """Benchmark string normalization."""
    _benchmark_mode(benchmark)
    result = benchmark(string_normalize, _SAMPLE_CODE)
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
    result = benchmark(code_create_minhash, _SAMPLE_CODE)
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
    result = benchmark(code_create_minhash, _LARGE_CODE)
    _check_enabled(benchmark)
    assert result.jaccard(result) == 1.0, "minhash must be self-identical"
    assert result.jaccard(code_create_minhash(_LARGE_CODE)) == 1.0
    assert 0.0 <= result.jaccard(code_create_minhash(_FIXED_CODE)) < 1.0


# --- DB-backed benchmarks ---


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
      one distinct corpus query per round keeps every round doing the
      uncached query work at the same marked state (index built).
    - Fixed rounds, not wall-time-bounded rounds: ``benchmark(...)``
      samples until ~1s elapse, so a faster build is sampled more often
      (more rounds among the same queries does not change the mean, but
      a round count that varies run to run makes two stored runs'
      per-round lists non-comparable).  ``_FIND_ROUNDS`` is the sample.
    """
    _benchmark_mode(benchmark)
    queries = itertools.cycle(_FIND_QUERIES)

    def _setup():
        return ((db_session, next(queries)), {"top_n": 5})

    _count, result = benchmark.pedantic(
        snippet_find_matches,
        setup=_setup,
        rounds=_FIND_ROUNDS,
        warmup_rounds=1,
        iterations=1,
    )
    _check_enabled(benchmark, expected_rounds=_FIND_ROUNDS)
    assert isinstance(result, list) and result, "find_matches returned no matches"
    assert all(score > 0 for _snippet, score in result), "match scores must be positive"
    scores = [score for _snippet, score in result]
    assert scores == sorted(scores, reverse=True), "find_matches must return best-first"
    assert all(0.0 < score <= 100.0 for score in scores), "match scores must be in (0, 100]"
    assert len(result) <= 5, "top_n must bound the result"
    # Every populated snippet is its own query's exact match, so each
    # round's work must reach scoring and return a self-match at 100.
    # The returned result is whichever query ran last; asserting the
    # self-match properties above on it proves the timed path reached
    # real scoring for the rotating set, not an empty/cached path.
    assert scores[0] == 100.0, "rotated find must return the exact self-match first"
