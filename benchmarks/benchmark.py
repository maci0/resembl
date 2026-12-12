"""
A simple benchmarking script for resembl.

This script measures the performance of two key operations:
1. `import`: How long it takes to bulk-import a large number of files.
2. `find`: How long it takes to search for a snippet in a large database.
"""

import hashlib
import json
import math
import os
import platform
import random
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from benchmarks.generate_data import generate_files
from resembl.clock import CLOCK_ENV_VAR
from resembl.paths import DB_URL_ENV_VARS

NUM_FILES = 1000

# Anchored to the repository root, not the working directory: the script is
# documented as `uv run python benchmarks/benchmark.py` and the suite runs it as a
# subprocess, and a relative path makes the run depend on where the caller
# happened to be, failing with an import error rather than saying so.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Token separator for ``_split_cpu_features``, compiled once: that helper
#: runs twice per ``benchmark_mode_line`` call, and a raw-string
#: ``re.split`` re-walks the re cache to the same pattern every call.
_CPU_FEATURE_SPLIT_RE = re.compile(r"[^A-Za-z0-9_]+")

#: Spelling of ``resembl.diagnostics.SEED_ENV_VAR``, named literally here
#: instead of importing that module per ``benchmark_mode_line`` call:
#: ``resembl.diagnostics`` pulls the SQLAlchemy/sqlmodel stack (~0.35 s,
#: measured), so importing it for one string constant made printing the
#: mode line pay a full ORM import in this import-light script. The
#: literal is pinned against the source constant by
#: ``benchmarks/test_benchmark_mode.py`` so a rename there fails loudly
#: instead of silently desyncing this copy.
_SEED_ENV_VAR = "RESEMBL_SEED"


def interpreter_mode_args() -> list[str]:
    """Return argv flags that put a child interpreter in this process's mode.

    ``sys.flags.optimize``/``dev_mode`` describe how *this* interpreter
    was launched; a plain ``[sys.executable, "-m", ...]`` child does not
    inherit argv-based modes (``-O``, ``-OO``, ``-X dev``), so without
    forwarding the timed subprocess runs in the default mode while
    :func:`benchmark_mode_line` names the parent's -- a run under
    ``-O`` timed an unoptimized child and read as the optimized one's
    figure. Forward the two modes that change what a timing means so
    the named mode is the timed mode. Env-based modes
    (``PYTHONOPTIMIZE`` etc.) already inherit through ``os.environ``.
    """
    flags = sys.flags
    args: list[str] = []
    if flags.optimize:
        args.append("-" + "O" * flags.optimize)
    if flags.dev_mode:
        args += ["-X", "dev"]
    return args


#: Child argv prefix for every timed ``resembl.cli`` spawn, computed once:
#: ``sys.executable`` and this interpreter's mode flags never change during
#: a benchmark run, so rebuilding the list (and re-reading ``sys.flags``
#: via :func:`interpreter_mode_args`) per command only re-paid that setup.
#: Callers copy it with ``[*prefix, *command]``; nothing mutates it.
_CLI_ARGV_PREFIX = [sys.executable, *interpreter_mode_args(), "-m", "resembl.cli"]


def _numpy_simd_extensions() -> str:
    """Name the numpy SIMD targets this figure ran on.

    Vector work here is numpy's (the batch Jaccard lanes); the wheel
    dispatches at runtime, so the dispatched targets name the lanes
    timed: the baseline plus every ``__cpu_dispatch__`` entry whose
    ``__cpu_features__`` entry is set. ``__cpu_features__`` alone does
    not settle a target the operator disabled by feature name:
    ``NPY_DISABLE_CPU_FEATURES=AVX512F`` leaves every dispatch target
    reading True while the wide loops no longer run, so a figure saved
    there would read as wide-lane timing it never took. The disabled
    set is therefore named beside the dispatched targets whenever
    the variable is present. The enable set is named the same way:
    ``NPY_ENABLE_CPU_FEATURES=X86_V2`` forces baseline-only dispatch,
    so the dispatched list alone cannot say whether narrowing came
    from the host or from the operator's knob -- and two figures,
    one host-limited and one knob-limited, must not read as the same
    level. Import failure (and every reshaped dict) names itself
    rather than reading as "no vectorization", and prints that it
    decides nothing: a figure saved beside ``unavailable`` with no
    level named must not be read as timing a known level. Mirrors
    ``tests/test_bench.py``.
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
        return _unavailable_simd_level()
    try:
        dispatched = [f for f in __cpu_dispatch__ if __cpu_features__.get(f)]
        named = [*__cpu_baseline__, *dispatched]
        text = "+".join(named) if named else "none"
    except Exception:  # pylint: disable=broad-exception-caught
        # A reshaped runtime dict (None, a non-mapping) must name itself
        # like an import failure, not crash ``benchmark_mode_line``
        # before any figure prints: the mode line is the shipped-level
        # naming every figure rides on, so losing it loses the level.
        return _unavailable_simd_level()
    # A string shape iterates characters instead of raising
    # (``"X86_V2"`` -> ``X+8+6+_+V+2``); a str ``__cpu_features__``
    # with an empty dispatch reads baseline-only with no crash. Only
    # a list/tuple of strings over a dict names a level; every other
    # shape is the same unavailable fallback, never a garbled name a
    # figure could be credited to.
    if (
        not isinstance(__cpu_baseline__, (list, tuple))
        or not isinstance(__cpu_dispatch__, (list, tuple))
        or not all(isinstance(name, str) for name in __cpu_baseline__)
        or not all(isinstance(name, str) for name in __cpu_dispatch__)
        or not isinstance(__cpu_features__, dict)
    ):
        return _unavailable_simd_level()
    # numpy accepts comma- and whitespace-separated feature lists, so
    # ``AVX512F,X86_V3`` is two features, not one token a saved
    # figure could be credited to: normalize commas to spaces
    # before splitting, and drop empties from leading/trailing or
    # doubled separators. Any character that is neither an ASCII
    # letter, digit nor ``_`` separates features the same way (numpy
    # tokenizes on non-alphanumeric/underscore bytes): ``;``/``:``
    # joined to a name, or a trailing separator, must not ride as one
    # garbled feature name no target carries.
    disabled = _split_cpu_features(os.environ.get("NPY_DISABLE_CPU_FEATURES", ""))
    if disabled:
        text = f"{text} (disabled: {' '.join(disabled)})"
    enabled = _split_cpu_features(os.environ.get("NPY_ENABLE_CPU_FEATURES", ""))
    if enabled:
        text = f"{text} (enabled: {' '.join(enabled)})"
    return text


def _unavailable_simd_level() -> str:
    """Name the unknown SIMD level and state that it decides nothing.

    Every fallback path above returns here so the printed mode line
    cannot be read as a level: a silent ``unavailable`` beside a
    figure would pass a wrong-level timing as a known one. Naming
    the refusal in-band (not just on stderr, which a saved log may
    drop) keeps a saved figure from being credited to a level it
    never named.
    """
    print(
        "resembl bench: numpy SIMD level unavailable; figure decides nothing",
        file=sys.stderr,
    )
    return "unavailable (numpy import failed; decides nothing)"


def _split_cpu_features(value: str) -> list[str]:
    """Split a numpy CPU-feature knob value the way numpy tokenizes it.

    numpy accepts comma- and whitespace-separated lists and tokenizes
    on any byte that is not an ASCII letter, digit or ``_`` (verified
    on numpy 2.5.5: a tab separates, while ``;``/``:`` joined to a
    name disables nothing -- the joined token matches no feature, so
    the wide loops it names still run and a saved figure must say so
    by naming the tokens numpy actually read, not one garbled name).
    Feature names are ``[A-Z0-9_]+`` (``AVX512F``, ``X86_V3``), so
    splitting on every other character and dropping empties names
    each token separately; a value with nothing tokenizable names
    nothing, exactly as an unset knob does.
    """
    return [name for name in _CPU_FEATURE_SPLIT_RE.split(value) if name]


def benchmark_mode_line() -> str:
    """Name the interpreter mode the timed subprocesses run in.

    Python has no optimized/unoptimized compile split, but the flags
    that change what a timing means are still visible: ``-O`` strips
    asserts, dev mode and a debug build slow the interpreter, and a
    free-threaded build drops the GIL. Naming them beside the figures
    keeps a figure from one interpreter from passing as another's.
    The timed children run with :func:`interpreter_mode_args`, so the
    named mode is the mode actually timed.
    A pinned ``RESEMBL_NOW`` is named too: the subprocess's own
    ``time_elapsed`` figures then read 0.0 (only the outer wall time
    here stays real), so they must not be compared with an unpinned
    run's. A pinned ``RESEMBL_SEED`` rides along the same way: the
    timed subprocesses inherit this process's environment, and under
    a seed pin their sampled values repeat one fixed stream instead
    of varying per process, so the figure timed sampled work an
    unpinned run does not repeat. Read both variables directly, not
    through their parsers: an unparseable pin must name itself here
    rather than raise and lose the mode line every figure rides on
    (mirrors ``tests/test_bench.py``). The arch and numpy's
    runtime-dispatched SIMD extensions
    ride along for the same reason (section 3 of the vector review):
    numpy batch lanes timed on AVX-512 must not read as a figure for
    the shipped level, and no ``-march`` flag in this tree pins one
    (the numpy wheel dispatches at runtime; the shipped level is the
    wheel's floor, not the host's ceiling).
    """
    flags = sys.flags
    parts = [
        f"python {sys.version.split()[0]}",
        f"optimize={flags.optimize}",
        f"dev_mode={flags.dev_mode}",
        f"debug={flags.debug}",
        f"arch {platform.machine()}",
        f"numpy SIMD runtime {_numpy_simd_extensions()}",
        (
            "shipped ISA level undeclared (no -march/target flag in tree; "
            "numpy wheel dispatch is runtime)"
        ),
    ]
    gil_enabled = getattr(sys, "_is_gil_enabled", None)
    if callable(gil_enabled):
        parts.append(f"gil={'on' if gil_enabled() else 'off'}")
    if os.environ.get(CLOCK_ENV_VAR, "").strip():
        parts.append(f"{CLOCK_ENV_VAR} pinned (subprocess time_elapsed reads 0.0)")
    # ``_SEED_ENV_VAR`` names ``resembl.diagnostics.SEED_ENV_VAR``
    # literally (see its note): importing diagnostics here pulled the
    # ORM stack into every mode-line print for one constant.
    if os.environ.get(_SEED_ENV_VAR, "").strip():
        parts.append(f"{_SEED_ENV_VAR} pinned (sampled stream fixed)")
    return "resembl bench: " + "; ".join(parts)


def _run_command(command, extra_env=None, *, timed=False):
    """Run one ``resembl`` command; return ``(elapsed, result)``.

    ``elapsed`` is ``None`` unless *timed*, so an untimed work check
    never reads the clock it must not charge. A non-zero exit raises:
    a benchmark of a failing command is a timing for an error path,
    and printing it as a result hides the failure from whoever reads
    the output and from the test that runs this script.
    """
    env = {**os.environ, "PYTHONPATH": REPO_ROOT}
    if extra_env:
        env.update(extra_env)
    start_time = time.monotonic() if timed else 0.0
    result = subprocess.run(
        [*_CLI_ARGV_PREFIX, *command],
        shell=False,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    elapsed = (time.monotonic() - start_time) if timed else None
    if result.returncode != 0:
        raise RuntimeError(
            f"'resembl {' '.join(command)}' exited with {result.returncode}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    if timed:
        # A subprocess that ran cannot take no time, and an elapsed below
        # the print floor (``%.4f`` there, ``%.3f`` in benchmark_scale)
        # prints as a dead 0.0000/0.000 figure: refuse both by name.
        _require_measurable_elapsed(command, elapsed)
    return elapsed, result


def _json_payload(command, result):
    """Return *result*'s stdout as a JSON object, refusing non-JSON shapes."""
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"'resembl {' '.join(command)}' printed no JSON:\n{result.stdout}"
        ) from exc
    if not isinstance(payload, dict):
        raise RuntimeError(f"'resembl {' '.join(command)}' JSON is not an object: {payload!r}")
    return payload


def run_command(command, extra_env=None):
    """Run one `resembl` command and return the elapsed time."""
    elapsed, _result = _run_command(command, extra_env, timed=True)
    return elapsed


def run_json_command(command, extra_env=None):
    """Run one ``resembl`` command untimed; return its JSON stdout.

    Work-count checks run through here, never through the timed
    :func:`run_command`: verifying the corpus landed (``stats`` after
    ``import``, ``find`` reaching scoring) must not be charged to the
    figure it verifies. A non-zero exit or non-JSON stdout raises, as
    a timed failure does.
    """
    _elapsed, result = _run_command(command, extra_env)
    return _json_payload(command, result)


def run_timed_json_command(command, extra_env=None):
    """Run one ``resembl`` command timed; return ``(elapsed, payload)``.

    The timed run's own JSON document is the work proof for that run:
    a later untimed repeat proves only that a *second* run reached
    scoring, which for a first (cold) find is the warm run -- it
    rebuilds the index the timed run left empty and self-matches,
    passing a timed run that did no work at all. Timing this run and
    checking its own payload (via :func:`require_find_work` at the
    call site) refuses that masked dead path. Non-zero exit / non-JSON
    raises as in :func:`run_command`/:func:`run_json_command`, and a
    non-positive or non-finite elapsed refuses as a dead clock.
    """
    elapsed, result = _run_command(command, extra_env, timed=True)
    return elapsed, _json_payload(command, result)


def _is_exact_count(value, expected: int) -> bool:
    """Return whether *value* is exactly the integer *expected*.

    ``True == 1`` and ``1.0 == 1`` in Python, so a bare ``!=`` accepts a
    JSON ``true`` or ``1.0`` where a count of 1 is meant -- the same
    bool/int conflation ``require_find_work`` already refuses for
    ``lsh_candidates``. A count is an ``int`` (never ``bool``, never a
    float that happens to compare equal) equal to *expected*.
    """
    return isinstance(value, int) and not isinstance(value, bool) and value == expected


#: ``4 * math.ulp(100.0)``, computed once: ``math.ulp`` of a constant
#: is a frame-constant invariant, so recomputing it per match row in
#: :func:`require_find_work` only re-paid the call.
_PERFECT_SCORE_TOLERANCE = 4 * math.ulp(100.0)

#: Smallest subprocess elapsed either script prints without rounding
#: to a dead zero: ``benchmark.py`` prints ``%.4f`` seconds (floor
#: 0.00005 s) and ``benchmark_scale.py`` prints ``%.3f`` seconds
#: (floor 0.0005 s). A timed helper returning less than the coarser
#: floor would print ``0.000``/``0.000s`` over a run it claims to
#: have measured -- the dead-figure shape ``tests/test_benchmark.py``
#: already parses for -- so every timed helper refuses below it,
#: not only at ``<= 0``. No real ``resembl`` subprocess (interpreter
#: start alone) comes near it.
_MIN_MEASURABLE_ELAPSED_S = 0.0005


def _named_number(value) -> str:
    """Return *value* named for a refusal message, spelling-safe.

    ``repr`` on an int past CPython's 4300-digit conversion limit
    raises a bare ``ValueError`` about ``sys.set_int_max_str_digits``
    instead of the refusal the caller is raising (``elapsed=10**5000``),
    so a huge int is named by bit length and every other value keeps
    its ``repr``.
    """
    if isinstance(value, int) and not isinstance(value, bool) and value.bit_length() > 64:
        return f"<{value.bit_length()}-bit int>"
    return repr(value)


def _require_measurable_elapsed(command, elapsed) -> None:
    """Refuse an elapsed a printed figure would round to zero.

    Zero, negative and non-finite values are a dead clock; a positive
    value below ``_MIN_MEASURABLE_ELAPSED_S`` is the same clock at
    the print boundary: ``%.4f``/``%.3f`` render it ``0.0000``/
    ``0.000s``, a figure a reader (and ``_timing_seconds``) must
    refuse as no measured work. Refusing at the helper, before any
    caller prints, keeps the dead figure from ever reaching output.
    ``bool`` refuses by name (``True`` is ``1.0`` s, a caller bug
    reading as a measured second), and the finiteness probe runs
    only on floats: ``math.isfinite`` on a huge int raises
    ``OverflowError`` where the verdict shape is this refusal.
    """
    measurable = (
        not isinstance(elapsed, bool)
        and isinstance(elapsed, (int, float))
        and not (isinstance(elapsed, float) and not math.isfinite(elapsed))
        # A huge int clears the floor exactly but no ``%.3f``/``%.4f``
        # print can render it (OverflowError on conversion), so it is
        # not a measurable figure either -- refuse by magnitude,
        # never converting, as ``_import_rate_files_per_second`` does.
        and not (isinstance(elapsed, int) and elapsed > 2**53)
        and elapsed >= _MIN_MEASURABLE_ELAPSED_S
    )
    if not measurable:
        raise RuntimeError(
            f"'resembl {' '.join(command)}' timing is not measurable: {_named_number(elapsed)}s"
        )


def _is_perfect_score(value) -> bool:
    """Return whether *value* is a perfect 100 score, up to float rounding.

    A perfect match scores ``score_hybrid(1.0, 100.0, w)``, which for
    many weights lands one ulp below 100 in binary floating point
    (w=0.0007: 99.99999999999999) even though the clamp in
    ``score_hybrid`` caps the over-100 side. ``== 100.0`` therefore
    refused a genuine self-match. Accept within a few ulp of 100
    (``4 * math.ulp(100.0)`` -- above the ~1e-14 weighted-sum rounding,
    far below any real score gap), and refuse non-numeric, bool and
    non-finite values: NaN compares false against everything and must
    not pass, and ``True``/``"100.0"`` are not scores.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        if not math.isfinite(value):
            return False
    except OverflowError:
        return False
    # Compare in integer units of the value's own ulp at 100, not an
    # arbitrary absolute ``1e-9``: a computed score one ulp below 100 is
    # 99.99999999999999 (gap ~1.4e-14) and must pass, while 99.999999999
    # (gap 1e-9, ~70,000 ulps below) is a real shortfall that a bare
    # ``abs_tol=1e-9`` boundary admitted at exactly the edge. A few ulps
    # of headroom covers the weighted-sum rounding ``score_hybrid``
    # accumulates without admitting a measurably imperfect score. The
    # comparison is one-sided below 100: ``score_hybrid`` clamps to
    # ``[0, 100]`` (and snaps perfect matches to exactly ``100.0``), so
    # a score above 100 is not a rounding artifact -- it is outside
    # the documented score range and must not pass as perfect.
    return value <= 100.0 and abs(value - 100.0) <= _PERFECT_SCORE_TOLERANCE


def corpus_digest(data_dir: str, num_files: int) -> str:
    """Return a fingerprint of the generated corpus bytes and names.

    The workload lines name only a file count, a backend and a seed:
    two runs over different generated bytes (a changed generator under
    the same seed) print the same workload line while timing
    different work, so a saved figure cannot be told apart from the
    other run's. Hashing each known corpus file (name + bytes, in the
    generator's own naming order -- no directory scan, so the count
    is exact) beside the figures makes the workload they timed
    checkable. Untimed harness work, computed after generation.

    *num_files* is a strict count of the files the workload names:
    ``range`` alone silently hashes nothing for 0/negative (both
    return the empty-SHA-256 prefix ``e3b0c44298fc1c14``, naming a
    zero-file corpus as a timed workload), iterates once for
    ``True``, and dies with a bare ``TypeError`` for floats. Refuse
    every non-positive-int by name, like ``require_imported_count``'s
    exact-count verdicts.
    """
    if isinstance(num_files, bool) or not isinstance(num_files, int) or num_files < 1:
        raise ValueError(f"num_files must be a positive int, got {_named_number(num_files)}")
    digest = hashlib.sha256()
    # Stream each file in bounded chunks instead of ``read()`` + ``join``:
    # a whole-corpus run at 50k files held each file's full bytes plus a
    # second joined copy alive per iteration, so one oversized corpus
    # file (planted or generated) allocated unboundedly before a single
    # hash update ran.  Chunked ``update`` of the same byte sequence
    # (name, NUL, file bytes, NUL) yields an identical digest; framing
    # stays bound once outside the loop.
    separator = b"\0"
    join = os.path.join
    update = digest.update
    # The chunk bound is the verbatim ``1024 * 1024`` the inner read
    # already used; naming it once keeps the multiplication out of the
    # per-chunk read. Same bound, same chunks, same digest.
    chunk_size = 1024 * 1024
    # The directory is encoded once, outside the loop: bytes
    # %-formatting then names each file without building the str name
    # only to encode it into a second allocation per file.  Same bytes
    # (``%04d`` is ``:04d`` for every int here), so the digest is
    # unchanged; a missing file still raises ``FileNotFoundError`` from
    # the same open, now over the bytes path.
    dir_bytes = os.fsencode(data_dir)
    for i in range(num_files):
        name_bytes = b"generated_func_%04d.asm" % i
        update(name_bytes)
        update(separator)
        with open(join(dir_bytes, name_bytes), "rb") as corpus_file:
            while chunk := corpus_file.read(chunk_size):
                update(chunk)
        update(separator)
    return digest.hexdigest()[:16]


def require_imported_count(extra_env, expected: int) -> None:
    """Refuse a run that stored fewer snippets than files presented.

    The timed ``import`` exits 0 even when every file is skipped
    (empty/unreadable) or dedupes to fewer rows, so its figure alone
    cannot distinguish timing 1,000 files from timing 0. ``stats``
    counts stored rows over any backend; a mismatch refuses the whole
    run before any figure is printed.
    """
    stored = run_json_command(["-o", "json", "stats"], extra_env=extra_env).get("num_snippets")
    if not _is_exact_count(stored, expected):
        raise RuntimeError(
            f"benchmark import stored {stored!r} snippets, expected {expected}: "
            "the timed figure covered a smaller corpus than it names"
        )


def require_corpus_unchanged(data_dir: str, num_files: int, expected_digest: str) -> None:
    """Refuse a timed figure over a corpus changed since its digest.

    The printed ``Corpus SHA-256`` names the workload the figures time,
    but it is taken right after generation: a corpus file replaced
    between that digest and the timed import (a concurrent writer, a
    restored snapshot) times different bytes under the printed name,
    and the stored-row count still passes -- the same number of files,
    different work. Re-digesting after the timed run and comparing
    makes the fingerprint span the run it names; a mismatch refuses
    before any figure over the changed corpus prints.
    """
    current = corpus_digest(data_dir, num_files)
    if current != expected_digest:
        raise RuntimeError(
            "benchmark corpus changed since its digest was taken "
            f"(digest {expected_digest!r}, now {current!r}): "
            "the timed figure would time different bytes under that name"
        )


def require_reindexed_count(payload, expected: int) -> None:
    """Refuse a reindex figure whose count skips rows it names.

    *payload* is the timed reindex run's own JSON document (from
    :func:`run_timed_json_command`), never an untimed rerun's: the
    timed ``reindex`` exits 0 over an empty database (its
    ``num_reindexed`` is 0), and a regression could report success
    while rewriting fewer fingerprints than rows presented, so its
    figure alone cannot distinguish reindexing N rows from N=0. An
    untimed second run recomputes every row again and would report
    the full count even when the timed run rewrote none -- checking
    the rerun masked exactly that dead timed run, the same masking
    :func:`run_timed_json_command` already refuses for ``find``. A
    mismatch (or a payload that is not a JSON object from the timed
    run) refuses the whole run before any figure is printed. A run
    that rewrites garbage blobs still passes the count -- the
    caller's post-reindex find check is what proves the rewritten
    fingerprints usable.
    """
    if not isinstance(payload, dict):
        raise RuntimeError(
            f"benchmark reindex timed payload is not an object: {payload!r}; "
            "the timed figure carries no reindex count to check"
        )
    reindexed = payload.get("num_reindexed")
    if not _is_exact_count(reindexed, expected):
        raise RuntimeError(
            f"benchmark reindex reindexed {reindexed!r} snippets, expected {expected}: "
            "the timed figure covered a smaller corpus than it names"
        )


def require_no_built_index(extra_env) -> None:
    """Refuse a 'cold' find over a database whose LSH index already exists.

    ``find`` loads the DB-backed index whenever its metadata matches the
    requested parameters and rebuilds only when it does not, so over a
    pre-indexed database (a ``--db-url`` rerun against the same corpus:
    ``import --force`` keeps the built index, and the stored-count check
    still passes because the same files dedupe to the same rows) the
    labelled cold figure times a warm load. The untimed ``verify``
    document is the evidence: it reports ``expected_buckets is None``
    exactly when no usable index metadata exists (the rebuild branch),
    so any other shape refuses before the cold timing starts. A stale
    index makes ``verify`` exit non-zero, which refuses here as well.

    The same document must also prove no fingerprint migration is
    pending: a stale stored version makes the timed find reindex every
    row before it rebuilds the index, so the labelled cold figure
    would time a migration plus a rebuild under the rebuild heading
    (a ``--db-url`` rerun over an older-format database with no index
    yet, where the deduping import never restamps the rows). ``verify``
    warns on that state and reports the stored version; either signal
    refuses. The one warning a genuine cold state carries -- no LSH
    index yet -- is the expected shape and passes.
    """
    payload = run_json_command(["-o", "json", "verify"], extra_env=extra_env)
    expected = payload.get("expected_buckets")
    buckets = payload.get("num_buckets")
    if expected is not None or not _is_exact_count(buckets, 0):
        raise RuntimeError(
            "benchmark 'cold' find refused: an LSH index is already built "
            f"(verify expected_buckets={expected!r}, num_buckets={buckets!r}); "
            "the timed find would load it instead of rebuilding -- "
            "name a fresh database for the cold figure"
        )
    # Lazy import: ``resembl.models`` is heavy and this module stays
    # import-light for its own test suite; the verify subprocess has
    # already paid for it, and this process pays it once, untimed.
    from resembl.models import FINGERPRINT_VERSION

    stored_version = payload.get("fingerprint_version")
    warnings = payload.get("warnings")
    # A non-string warning is not the one expected ``no LSH index``
    # string: filtering to strings only let ``[123]`` pass as no
    # unexpected warning. ``issues`` decides the same way: verify
    # exits 1 on a non-empty list, but ``run_json_command`` already
    # raised there, so a document reaching here with issues names a
    # stale/unusable index the cold figure must refuse, never pass.
    unexpected = (
        [w for w in warnings if not (isinstance(w, str) and w.startswith("no LSH index"))]
        if isinstance(warnings, list)
        else ["<warnings missing or not a list>"]
    )
    issues = payload.get("issues")
    if not isinstance(issues, list) or issues:
        unexpected = [*unexpected, f"<issues: {issues!r}>"]
    if not _is_exact_count(stored_version, FINGERPRINT_VERSION) or unexpected:
        raise RuntimeError(
            "benchmark 'cold' find refused: fingerprints need migration before "
            "the timed find "
            f"(verify fingerprint_version={stored_version!r}, "
            f"expected {FINGERPRINT_VERSION}; warnings={warnings!r}, issues={issues!r}); "
            "the timed find would reindex every row before rebuilding the "
            "index, so the cold figure would time a migration under the "
            "rebuild heading -- reindex or name a fresh database"
        )


def require_find_work(
    payload: dict, label: str, *, self_match: bool = True, expected_name: str | None = None
) -> None:
    """Refuse a find figure whose query reached no scoring work.

    ``find`` exits 0 with zero candidates (a stale/empty index, a
    query the lexer emptied), and that zero-work path is far cheaper
    than a real find -- printing it as the find figure passes a dead
    path as a fast one. The timed query is a file from the imported
    corpus, so it must return candidates and matches. With
    ``self_match`` (the bare corpus query) its own row must score
    100. The scale benchmark's per-run queries append a ``; bench
    run N`` comment: tokens and fingerprint are unchanged but the
    raw-text score component reads the comment, so the self-match
    scores just under 100 there -- pass ``self_match=False`` and
    only candidates+matches prove the work.

    When the caller names the query's corpus file (``expected_name``,
    its stem), the proving row must be that snippet: a perfect score
    on any other row does not show the timed query reached scoring
    for its own snippet, only that something scored 100 (a reserved
    or stale row, a cache serving another query's document). With
    ``self_match=False`` the named row need only be present -- the
    suffixed thin-client queries score just under 100 by
    construction, so presence, not perfection, is their proof.
    """
    candidates = payload.get("lsh_candidates")
    matches = payload.get("matches")
    if not isinstance(candidates, int) or isinstance(candidates, bool) or candidates <= 0:
        raise RuntimeError(f"{label} reached zero LSH candidates: {payload!r}")
    if not isinstance(matches, list) or not matches:
        raise RuntimeError(f"{label} returned no matches: {payload!r}")
    # A match row is a JSON object; a non-dict row (``null``, a string)
    # is not scoring work. Filtering it out silently would let
    # ``[null, {score: 100}]`` pass on the one real row while hiding
    # that the document the timed run produced is not the shape
    # ``find`` ships -- refuse the whole document instead.
    if not all(isinstance(m, dict) for m in matches):
        raise RuntimeError(f"{label} returned non-object match rows: {payload!r}")
    if expected_name is not None:

        def _names(row: dict) -> list:
            names = row.get("names")
            return names if isinstance(names, list) else []

        named = [m for m in matches if expected_name in _names(m)]
        if not named:
            raise RuntimeError(
                f"{label} returned no match for its corpus snippet {expected_name!r}: {payload!r}"
            )
        if self_match and not any(_is_perfect_score(m.get("score")) for m in named):
            raise RuntimeError(
                f"{label} corpus snippet {expected_name!r} did not self-match at 100: {payload!r}"
            )
    elif self_match and not any(_is_perfect_score(m.get("score")) for m in matches):
        raise RuntimeError(f"{label} did not self-match its corpus query at 100: {payload!r}")


def main():
    print(benchmark_mode_line())
    # A fresh directory holds the generated files and the database, so a run
    # never replaces or deletes anything that was there before it.
    with tempfile.TemporaryDirectory(prefix="resembl-benchmark-") as work:
        data_dir = os.path.join(work, "data")
        db_url = f"sqlite:///{os.path.join(work, 'benchmark.db')}"
        # Every variable resembl reads: an exported RESEMBL_DATABASE_URL outranks DATABASE_URL.
        # RESEMBL_CACHE_DIR names a fresh directory: ``find`` silently
        # delegates to any reachable ``serve`` advertising this db_url
        # in the inherited cache dir, so an inherited (developer) cache
        # would time that server's warm path under the cold in-process
        # heading. A fresh dir holds no port file, so the timed find
        # always runs the labelled path.
        extra_env = {
            **dict.fromkeys(DB_URL_ENV_VARS, db_url),
            "RESEMBL_CACHE_DIR": os.path.join(work, "cache"),
        }

        # Name the workload beside the figures: backend and seed are
        # fixed here (sqlite, seed 0), so a saved figure cannot be
        # read as another backend's or seed's timing. The db path is a
        # fresh temporary, not part of the workload identity.
        print(f"Workload: {NUM_FILES} files; backend sqlite; seed 0")
        print(f"Generating {NUM_FILES} assembly files for the benchmark in {work}...")
        # Seeded corpus, matching the seeded query pick below: an
        # unseeded corpus makes the same named query file hold
        # different bytes (and a different LSH-candidate count) on
        # every run, so two runs never time the same workload.
        generate_files(data_dir=data_dir, num_files=NUM_FILES, seed=0)
        corpus_sha = corpus_digest(data_dir, NUM_FILES)
        print(f"Corpus SHA-256 (first 16): {corpus_sha}")
        print("Generation complete.")

        print(f"\n--- Benchmarking 'import' on {NUM_FILES} files ---")
        import_time = run_command(["import", "--force", data_dir], extra_env=extra_env)
        # Untimed work-count check after the timed import: fewer
        # stored rows than files means the figure timed less work
        # than it names. Checked before printing so a refused run
        # prints no import figure at all.
        require_imported_count(extra_env, NUM_FILES)
        require_corpus_unchanged(data_dir, NUM_FILES, corpus_sha)
        # Single sample, named as such: one wall-time sample has no
        # spread and cannot separate a regression from load noise on a
        # shared machine (the gated microbenchmarks in
        # ``tests/test_bench.py`` refuse fewer than their minimum
        # rounds for exactly this reason). This run-no-gate-reads
        # figure must not be read as a verdict on its own: repeat it
        # (or run the scale script) and compare distributions, not
        # two single samples.
        print(
            f"Import took: {import_time:.4f} seconds "
            "(single sample; no spread, decides nothing alone)"
        )

        # First find over this fresh database: no LSH index exists yet,
        # so this is the cold rebuild+save unit (as ``benchmark_scale``
        # labels its identical first find), not a warm find. The
        # heading names that, so the figure cannot be read beside a
        # warm figure as the same work.
        print("\n--- Benchmarking 'find' (cold: first find, LSH rebuild + save) ---")
        # Seeded choice: an unseeded pick times a different query (and a
        # different LSH-candidate count) on every run, so two runs are
        # never the same workload. The corpus names are known
        # (``generated_func_{i:04d}.asm`` for i in range(NUM_FILES), and
        # NUM_FILES < 10000 keeps that zero-padding lexicographically
        # sorted), so ``random.choice`` over the name range spends the
        # identical seeded draw ``random.choice`` over the sorted
        # listing spent -- ``choice`` indexes ``_randbelow(len)`` either
        # way -- without listing and sorting the whole directory.
        # A private stream, not ``random.seed(0)`` on the module RNG:
        # ``seed`` then ``randrange`` is a check-then-act pair on shared
        # state -- a concurrent default-rng caller (a threaded block
        # builder) drawing between them changes the pick, so the timed
        # query depends on scheduling instead of on the seed. Same
        # first draw, same pick, no shared state.
        query_file_path = os.path.join(
            data_dir, f"generated_func_{random.Random(0).randrange(NUM_FILES):04d}.asm"
        )
        # Timed run carries its own JSON proof: an untimed repeat
        # would be a second (warm) run and could pass a timed run
        # that reached no scoring. Checked before printing.
        find_time, find_payload = run_timed_json_command(
            ["-o", "json", "find", "--file", query_file_path], extra_env
        )
        require_find_work(
            find_payload,
            "find",
            expected_name=os.path.splitext(os.path.basename(query_file_path))[0],
        )
        # Digest spans the find figure too, as for import above: a
        # corpus swapped after the import recheck (token-preserving,
        # so the self-match still passes over imported rows) would
        # otherwise print a cold figure under the original digest.
        require_corpus_unchanged(data_dir, NUM_FILES, corpus_sha)
        print(
            f"Cold find took: {find_time:.4f} seconds "
            "(single cold sample; no spread, decides nothing alone)"
        )

        print("\nCleaning up generated files and database...")
    print("Cleanup complete.")


if __name__ == "__main__":
    main()
