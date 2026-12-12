"""Seeded pooled generation must match the one-worker bytes exactly.

``benchmarks/generate_data.py`` splits generation across a process pool
(one file per job) and threads run the same worker.  The output contract
is byte-exact: a fixed seed makes each file a pure function of
``f"{seed}:{i}"`` (``_generate_one``; the older ``seed + i`` collided
(-1, 1) with (0, 0)), so pooled, threaded and serial
runs must land identical bytes in every file, in input order, with
every job run exactly once.  A scheduling-dependent draw (the module
RNG, a shared buffer, a dropped or duplicated job) would make a
benchmark time a different corpus than the one it names.

The pool here is exercised through an in-process counting executor
that runs the real ``_generate_one`` worker for every submission:
that proves the banded path submitted every job exactly once (a silent
serial fallback compares serial with serial) without depending on a
machine that can spawn processes / POSIX semaphores.  Odd sizes (fewer
files than workers, a short final batch) are covered, and destinations
are pre-filled with noise so an unwritten row shows.  The threaded
form is exercised too: a ``ThreadPoolExecutor`` runs the same worker
concurrently (no counting stand-in), forcing real interleaving of the
module-RNG path the per-file stream exists to avoid.
"""

import math
import os
import re
import tempfile
import threading
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from unittest.mock import patch

from benchmarks.benchmark import (
    _require_measurable_elapsed,
    corpus_digest,
    require_find_work,
    require_imported_count,
    require_no_built_index,
    require_reindexed_count,
    run_timed_json_command,
)
from benchmarks.benchmark_scale import (
    _import_rate_files_per_second,
    _lex_kth_generated_index,
    _thin_client_avg_ms,
    minhash_bytes_per_snippet,
)
from benchmarks.generate_data import (
    REGISTERS_8,
    REGISTERS_32,
    _data_dir_lock,
    _generate_files_body,
    _generate_one,
    _held_dirs,
    _held_lock,
    _unseeded_rng,
    generate_arithmetic_block,
    generate_bitwise_block,
    generate_data_block,
    generate_files,
    generate_stack_block,
    get_random_operand,
)
from resembl.models import FINGERPRINT_VERSION

_LABEL_SUFFIX_RE = re.compile(r"\.(label|end)_\d+_")


def _require_registered(thread: threading.Thread, canonical: str) -> None:
    """Wait until *thread* has registered *canonical* in ``_held_dirs``.

    ``_data_dir_lock`` registers the caller's thread before it blocks on
    ``flock``, so registration proves the contender reached the blocking
    wait (not merely that ``Thread.start`` returned).  Polling the
    registration under ``_held_lock`` replaces ``time.sleep(0.3)`` +
    ``is_alive``: a sleep does not prove the contender was ever
    scheduled, so the blocked assertion beneath it could pass vacuously
    before the contender ran at all, and a slow machine could also wake
    the holder early while the contender is still between ``start()``
    and its first bytecode.
    """
    import time

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with _held_lock:
            registered = canonical in _held_dirs.get(thread, {})
        if registered:
            return
        if not thread.is_alive():
            break
        time.sleep(0.01)
    raise AssertionError(f"{thread.name} never registered {canonical!r} in _held_dirs")


class TestImportRateOverflow(unittest.TestCase):
    """Huge-int inputs refuse as RuntimeError, never OverflowError/0.0.

    ``10**400 / 1.0`` raises OverflowError from the float conversion
    and ``5 / 10**400`` underflows to ``0.0`` -- printing ``0 files/s``
    over a timed import, or leaking the bare arithmetic error where
    every other unmeasurable timing names RuntimeError.
    """

    def test_huge_int_inputs_are_refused_by_name(self):
        cases = (
            (10**400, 1.0),
            (5, 10**400),
            # Both huge ints divide exactly (``10**400 / 10**400 == 1.0``)
            # where either alone overflows float -- a quotient over
            # inputs float cannot represent is not a measurable rate.
            (10**400, 10**400),
            (10**400, 10**399),
        )
        for num_files, elapsed in cases:
            with self.subTest(num_files=num_files, elapsed=elapsed):
                with self.assertRaisesRegex(RuntimeError, "import timing is not measurable"):
                    _import_rate_files_per_second(num_files, elapsed)
        # Past the 4300-digit conversion limit the refusal message
        # itself must not spell the elapsed: ``{elapsed!r}`` raised a
        # bare ``ValueError`` about ``set_int_max_str_digits`` where
        # every other unmeasurable timing names RuntimeError.
        with self.assertRaisesRegex(RuntimeError, "import timing is not measurable"):
            _import_rate_files_per_second(5, 10**5000)

    def test_rate_below_the_print_boundary_is_refused(self):
        """``:,.0f`` prints a rate under 0.5 files/s as ``0 files/s``.

        ``1`` file in ``3.0`` s is a 0.333... files/s rate that
        formatted as the dead figure ``0`` over a timed import; the
        refusal is the dead-figure shape the elapsed guards already
        refuse at ``%.3f``.  A measurable rate still returns.
        """
        self.assertEqual(_import_rate_files_per_second(1000, 2.0), 500.0)
        # Exactly 0.5 files/s is the ``:,.0f`` tie: round-half-even
        # sends the dyadic tie 0.5 to the even neighbour 0, printing
        # ``0 files/s`` over a timed import -- the same dead figure
        # the ``< 0.5`` wording meant to refuse, missed at the tie.
        for num_files, elapsed in ((1, 3.0), (5, 20.0), (1, 10**30), (1, 2.0)):
            with self.subTest(num_files=num_files, elapsed=elapsed):
                with self.assertRaisesRegex(RuntimeError, "import timing is not measurable"):
                    _import_rate_files_per_second(num_files, elapsed)


class TestLexKthGeneratedIndex(unittest.TestCase):
    """The lex-order pick refuses draws no ``randrange`` spends.

    ``_lex_kth_generated_index(rank, num_files)`` maps one
    ``randrange(num_files)`` draw through lexicographic corpus-name
    order. Without a domain check, ``rank=-1`` walked the trie with a
    negative budget and died converting a 4301-digit ``max_index``
    (``num_files=0``), ``rank=2.0``/``True`` returned an index for a
    draw that never happens, ``rank >= num_files`` raised a bare
    ``IndexError`` from the walk's exhaustion, and ``num_files=5.5``
    truncated the corpus the rank ranges over.
    """

    def test_pick_matches_sorted_names_at_every_size(self):
        # Oracle: the materialized sorted listing the trie walk
        # replaced, at sizes below and above the 04d padding width.
        for num_files in (1, 5, 9999, 10000, 10005):
            oracle = sorted(range(num_files), key=lambda i: f"generated_func_{i:04d}")
            for rank in (0, num_files // 2, num_files - 1):
                with self.subTest(num_files=num_files, rank=rank):
                    self.assertEqual(_lex_kth_generated_index(rank, num_files), oracle[rank])

    def test_out_of_domain_arguments_are_refused_by_name(self):
        for rank, num_files in (
            (-1, 5),
            (5, 5),
            (2.0, 5),
            (True, 5),
            (float("nan"), 5),
            (0, 0),
            (0, -3),
            (0, 5.5),
            (0, True),
            (10**400, 5),
        ):
            with self.subTest(rank=rank, num_files=num_files):
                with self.assertRaises(ValueError):
                    _lex_kth_generated_index(
                        rank,  # ty: ignore[invalid-argument-type]
                        num_files,  # ty: ignore[invalid-argument-type]
                    )
        # The refusal names the argument, not a bare walk exhaustion.
        with self.assertRaisesRegex(ValueError, "rank must be"):
            _lex_kth_generated_index(-1, 5)
        with self.assertRaisesRegex(ValueError, "num_files must be"):
            _lex_kth_generated_index(0, 0)

    def test_huge_ints_are_named_not_digit_limit_errors(self):
        # Past CPython's 4300-digit int<->str conversion limit the
        # refusal message itself must not spell the value: ``repr``
        # raised a bare ``ValueError`` about ``set_int_max_str_digits``
        # for ``rank=10**5000`` and ``len(str(max_index))`` died the
        # same way on a valid ``num_files=10**4301`` before any refusal
        # could name it. The largest in-cap corpus still walks.
        self.assertEqual(_lex_kth_generated_index(0, 10**4300), 0)
        for rank, num_files, pattern in (
            (10**5000, 5, "rank must be"),
            (0, 10**4301, "num_files must be at most"),
            (0, 10**5000, "num_files must be at most"),
        ):
            with self.subTest(pattern=pattern):
                with self.assertRaisesRegex(ValueError, pattern):
                    _lex_kth_generated_index(rank, num_files)


class TestThinClientAvgMs(unittest.TestCase):
    """The amortized thin-client mean refuses dead and overflowing figures.

    Sum-first (``sum(run_elapsed) / n * 1000``) overflowed to ``inf``
    on five finite 1e308 s runs -- each passing the per-run guard --
    and a mean below 0.05 ms printed ``0.0`` at ``%.1f`` beside the
    figure, the dead-figure shape the elapsed guards refuse at
    ``%.3f``/``%.4f``. The per-entry mean in ``_thin_client_avg_ms``
    measures the finite cases and refuses the rest by name, never a
    bare ``ZeroDivisionError``/``OverflowError``.
    """

    def test_mean_of_measurable_runs(self):
        self.assertEqual(_thin_client_avg_ms([0.01, 0.02, 0.03, 0.04, 0.05]), 30.0)
        # At the %.1f print boundary the smallest accepted mean (just
        # above 0.05 ms) still prints a positive figure.
        self.assertEqual(f"{_thin_client_avg_ms([0.00006]):.1f}", "0.1")

    def test_dead_and_overflowing_means_are_refused_by_name(self):
        for run_elapsed in (
            [],
            [0.0],
            [-1.0],
            [float("nan")],
            [float("inf")],
            [True],
            [4e-5],  # 0.04 ms mean prints 0.0 at %.1f
            # Mean passes (0.07 ms) but a single 1e-5 s run prints
            # ``0.0`` in the per-run ``%.1f`` list beside it -- the
            # dead-figure shape at the per-run boundary.
            [1e-5, 1e-5, 1e-5, 1e-5, 0.00031],
            [1e308] * 5,  # ms conversion overflows to inf
            [10**400],
            ["0.01"],
        ):
            with self.subTest(run_elapsed=run_elapsed):
                with self.assertRaisesRegex(RuntimeError, "thin-client timing is not measurable"):
                    _thin_client_avg_ms(
                        run_elapsed,  # ty: ignore[invalid-argument-type]
                    )
        # Past the 4300-digit conversion limit the refusal message
        # itself must not spell the entry: ``{elapsed!r}`` on a huge
        # negative int raised a bare ``ValueError`` about
        # ``set_int_max_str_digits`` where every other unmeasurable
        # timing names RuntimeError (the positive huge-int case above
        # refuses on magnitude before any spelling).
        with self.assertRaisesRegex(RuntimeError, "thin-client timing is not measurable"):
            _thin_client_avg_ms([-(10**5000)])


class TestBenchmarkVerdictGuards(unittest.TestCase):
    """A figure over less work than it names must be refused.

    ``import`` exits 0 when files are skipped/deduped and ``find``
    exits 0 with zero candidates, so exit code alone let a dead path
    print a fast figure. These pins fail on each planted shape:
    stored-count mismatch, zero candidates, empty matches, and a
    bare corpus query that does not self-match.
    """

    def test_stored_count_mismatch_is_refused(self):
        with patch(
            "benchmarks.benchmark.run_json_command",
            return_value={"num_snippets": 3},
        ):
            with self.assertRaisesRegex(RuntimeError, "stored 3"):
                require_imported_count({}, 5)
        # ``True == 1`` and ``1.0 == 1``: a bool or float count must not
        # satisfy an exact count of 1.
        for payload in ({"num_snippets": True}, {"num_snippets": 1.0}):
            with self.subTest(payload=payload):
                with patch("benchmarks.benchmark.run_json_command", return_value=payload):
                    with self.assertRaises(RuntimeError):
                        require_imported_count({}, 1)
        for payload in ({"num_reindexed": True}, {"num_reindexed": 1.0}):
            with self.subTest(payload=payload):
                with self.assertRaises(RuntimeError):
                    require_reindexed_count(payload, 1)

    def test_find_work_refuses_dead_paths(self):
        dead = (
            {"lsh_candidates": 0, "matches": []},
            {"lsh_candidates": 2, "matches": []},
            {"lsh_candidates": 2, "matches": [{"score": 42.0}]},
            {"matches": [{"score": 100.0}]},
            {"lsh_candidates": 1, "matches": [{"score": 99.99999999999999 - 1e-6}]},
            # 1e-9 from 100 is a real shortfall (~70,000 ulps), not float
            # rounding: the old ``abs_tol=1e-9`` admitted it at the edge.
            {"lsh_candidates": 1, "matches": [{"score": 100.0 - 1e-9}]},
            {"lsh_candidates": 1, "matches": [{"score": 100.0 + 1e-9}]},
            # One step above 100 inside the old symmetric tolerance
            # (100 + 4 ulps = 100.00000000000006) is not rounding:
            # score_hybrid clamps to [0, 100] and snaps perfect
            # matches to exactly 100.0, so the tolerance is one-sided.
            {"lsh_candidates": 1, "matches": [{"score": 100.0 + 4 * math.ulp(100.0)}]},
            # A huge-int score (JSON 10**400) overflows float
            # conversion; refused by name, not an escaping OverflowError.
            {"lsh_candidates": 1, "matches": [{"score": 10**400}]},
            {"lsh_candidates": 1, "matches": [{"score": "100.0"}]},
            {"lsh_candidates": 1, "matches": [{"score": float("nan")}]},
            {"lsh_candidates": 1, "matches": [{"score": float("inf")}]},
            {"lsh_candidates": 1, "matches": [{"score": True}]},
            # Non-object rows are not scoring work: beside a real
            # perfect row they must refuse the document, not be
            # filtered out of the self-match scan.
            {"lsh_candidates": 1, "matches": [{"score": 100.0}, None]},
            {"lsh_candidates": 1, "matches": [None, {"score": 100.0}]},
            {"lsh_candidates": 1, "matches": ["100.0"]},
        )
        for payload in dead:
            with self.subTest(payload=payload):
                with self.assertRaises(RuntimeError):
                    require_find_work(payload, "find")
        # Suffixed bench queries score just under 100 (raw-text
        # component reads the comment): candidates+matches suffice.
        require_find_work(
            {"lsh_candidates": 1, "matches": [{"score": 99.4}]}, "run", self_match=False
        )
        require_find_work({"lsh_candidates": 1, "matches": [{"score": 100.0}]}, "find")
        # A perfect match at a weight whose weighted sum rounds one ulp
        # below 100 (score_hybrid(1.0, 100.0, 0.0007) == 99.99999999999999)
        # is still a self-match: ``== 100.0`` refused it.
        require_find_work({"lsh_candidates": 1, "matches": [{"score": 99.99999999999999}]}, "find")

    def test_reindexed_count_mismatch_is_refused(self):
        # Reindex exits 0 over an empty database, so its count is the
        # only evidence the timed figure covered the named corpus:
        # a short count (including the empty-database 0) is refused.
        # The payload under check is the timed run's own document:
        # an untimed rerun recomputes every row and reports the full
        # count even when the timed run rewrote none, so checking a
        # rerun masked a dead timed reindex exactly as an untimed
        # warm find masked a dead cold one. A non-object payload
        # (no timed document to check) refuses the same way.
        for payload in ({"num_reindexed": 0}, {"num_reindexed": 3}, {}, None, [5], "5"):
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(RuntimeError, r"benchmark reindex"):
                    require_reindexed_count(payload, 5)
        require_reindexed_count({"num_reindexed": 5}, 5)

    def test_cold_guard_refuses_a_preindexed_database(self):
        # A --db-url rerun keeps the built index through import --force,
        # so the labelled cold find would load it and print a warm time.
        # verify reports expected_buckets=None only with no usable index
        # metadata (the rebuild branch); every other shape refuses.
        built = {"expected_buckets": 500, "num_buckets": 500, "num_snippets": 20}
        for payload in (
            built,
            {"expected_buckets": 500, "num_buckets": 0},
            {"num_buckets": 500},
            {"expected_buckets": None, "num_buckets": 1},
            {},
        ):
            with self.subTest(payload=payload):
                with patch("benchmarks.benchmark.run_json_command", return_value=payload):
                    with self.assertRaisesRegex(RuntimeError, "cold.*refused"):
                        require_no_built_index({})
        # Bool/float counts must not pass as the exact 0 either.
        for payload in ({"expected_buckets": None, "num_buckets": True},):
            with self.subTest(payload=payload):
                with patch("benchmarks.benchmark.run_json_command", return_value=payload):
                    with self.assertRaises(RuntimeError):
                        require_no_built_index({})
        with patch(
            "benchmarks.benchmark.run_json_command",
            return_value={"expected_buckets": None, "num_buckets": 0},
        ):
            with self.assertRaisesRegex(RuntimeError, "cold.*refused"):
                require_no_built_index({})
        with patch(
            "benchmarks.benchmark.run_json_command",
            return_value={
                "expected_buckets": None,
                "num_buckets": 0,
                "fingerprint_version": FINGERPRINT_VERSION,
                "warnings": ["no LSH index — the next `find` builds it"],
                "issues": [],
            },
        ):
            require_no_built_index({})

    def test_cold_guard_refuses_nonstring_warnings_and_issues(self):
        # Filtering warnings to strings let ``[123]`` pass as no
        # unexpected warning, and ``issues`` was never read: a stale
        # or unusable-banding document (expected_buckets=None,
        # num_buckets=0, issues non-empty) passed as genuine cold, so
        # the timed find would rebuild/load under the cold heading.
        # Real ``verify`` always emits both keys (``db_verify``), so
        # a missing/non-list ``issues`` refuses too.
        base = {
            "expected_buckets": None,
            "num_buckets": 0,
            "fingerprint_version": FINGERPRINT_VERSION,
            "warnings": ["no LSH index — the next `find` builds it"],
            "issues": [],
        }
        for payload in (
            {**base, "warnings": [123]},
            {**base, "warnings": [None]},
            {**base, "issues": ["index may be stale"]},
            {**base, "issues": None},
            {key: value for key, value in base.items() if key != "issues"},
            {**base, "warnings": [], "issues": ["stored LSH parameters have no usable banding"]},
        ):
            with self.subTest(payload=payload):
                with patch("benchmarks.benchmark.run_json_command", return_value=payload):
                    with self.assertRaisesRegex(RuntimeError, "cold.*refused"):
                        require_no_built_index({})
        # Genuine cold shapes still pass: the one expected warning
        # with no issues, and no warnings at all with no issues.
        with patch("benchmarks.benchmark.run_json_command", return_value=base):
            require_no_built_index({})
        with patch(
            "benchmarks.benchmark.run_json_command",
            return_value={**base, "warnings": []},
        ):
            require_no_built_index({})

    def test_cold_guard_refuses_a_pending_fingerprint_migration(self):
        # No index yet, but stored fingerprints predate the current
        # format: the timed cold find would reindex every row before
        # rebuilding, printing a migration under the rebuild heading.
        # verify reports the stored version and warns; either refuses.
        base = {
            "expected_buckets": None,
            "num_buckets": 0,
            "fingerprint_version": FINGERPRINT_VERSION,
            "warnings": ["no LSH index — the next `find` builds it"],
            "issues": [],
        }
        for payload in (
            {**base, "fingerprint_version": FINGERPRINT_VERSION - 1},
            {**base, "fingerprint_version": None},
            {**base, "fingerprint_version": True},
            {
                **base,
                "warnings": [
                    "fingerprints are from an older format — the next `find` reindexes once",
                    "no LSH index — the next `find` builds it",
                ],
            },
            {**base, "warnings": None},
        ):
            with self.subTest(payload=payload):
                with patch("benchmarks.benchmark.run_json_command", return_value=payload):
                    with self.assertRaisesRegex(RuntimeError, "cold.*refused"):
                        require_no_built_index({})

    def test_named_self_match_must_be_the_query_snippet(self):
        # A perfect score on another row does not prove the timed
        # query reached scoring for its own snippet; the named row
        # must carry the perfect score (bare) or be present (suffixed).
        wrong = {
            "lsh_candidates": 2,
            "matches": [
                {"names": ["generated_func_0007"], "score": 100.0},
                {"names": ["generated_func_0042"], "score": 88.0},
            ],
        }
        with self.assertRaisesRegex(RuntimeError, "generated_func_0042"):
            require_find_work(wrong, "find", expected_name="generated_func_0042")
        with self.assertRaises(RuntimeError):
            require_find_work(wrong, "run", self_match=False, expected_name="generated_func_9999")
        right = {
            "lsh_candidates": 2,
            "matches": [
                {"names": ["generated_func_0007"], "score": 100.0},
                {"names": ["other", "generated_func_0042"], "score": 99.4},
            ],
        }
        require_find_work(right, "run", self_match=False, expected_name="generated_func_0042")
        right["matches"][1]["score"] = 100.0
        require_find_work(right, "find", expected_name="generated_func_0042")

    def test_corpus_digest_names_the_timed_bytes(self):
        # Same seed, same digest; one flipped byte changes it, so a
        # saved figure over changed generator bytes cannot pass for
        # the workload its line names.
        with tempfile.TemporaryDirectory() as data_dir:
            for i in range(3):
                with open(
                    os.path.join(data_dir, f"generated_func_{i:04d}.asm"), "w", encoding="utf-8"
                ) as corpus_file:
                    corpus_file.write(f"proc {i}\n")
            first = corpus_digest(data_dir, 3)
            self.assertEqual(first, corpus_digest(data_dir, 3))
            self.assertEqual(len(first), 16)
            path = os.path.join(data_dir, "generated_func_0001.asm")
            with open(path, "a", encoding="utf-8") as corpus_file:
                corpus_file.write("changed\n")
            self.assertNotEqual(first, corpus_digest(data_dir, 3))

    def test_corpus_digest_refuses_non_positive_counts(self):
        # range() alone hashed nothing for 0/negative (the empty-SHA
        # prefix e3b0c44298fc1c14 named a zero-file corpus as timed
        # work) and hashed one file for True. Refused by name.
        with tempfile.TemporaryDirectory() as data_dir:
            for bad in (0, -5, True, 2.0, "3", None):
                with self.subTest(num_files=bad):
                    with self.assertRaises(ValueError):
                        # ty: ignore[invalid-argument-type]: non-int probe
                        corpus_digest(data_dir, bad)
            # Past the 4300-digit conversion limit the refusal message
            # itself must not spell the count: ``{num_files!r}`` raised
            # a bare ``ValueError`` about ``set_int_max_str_digits``
            # instead of the named refusal.
            with self.assertRaisesRegex(ValueError, "num_files must be a positive int"):
                corpus_digest(data_dir, -(10**5000))

    def test_timed_json_command_returns_its_own_payload(self):
        """The timed run's payload is its proof, not a later warm repeat's.

        A first (cold) find that reached no scoring exits 0 with zero
        candidates; an untimed second run then rebuilds the index and
        self-matches, so checking the second run passed the dead
        first. Planted fault: the timed payload is dead while a
        hypothetical later payload would pass -- the caller checks
        the timed payload and must refuse.
        """
        import json as _json

        dead = {"lsh_candidates": 0, "matches": []}
        good = {"lsh_candidates": 2, "matches": [{"score": 100.0}]}
        # require_find_work on the timed payload itself refuses...
        with self.assertRaises(RuntimeError):
            require_find_work(dead, "cold find")
        # ...while the same check on a later warm payload passes,
        # which is exactly the masking the old order allowed.
        require_find_work(good, "cold find")
        # The helper really returns (elapsed, payload) from one run.
        import benchmarks.benchmark as bench_mod

        class _Result:
            returncode = 0
            stdout = _json.dumps(good)
            stderr = ""

        # A stubbed ``subprocess.run`` returns in microseconds -- below
        # the print floor the timed helper refuses -- so stub the clock
        # too: a measurable delta (0.01 s) keeps this test about the
        # payload passthrough, not the dead-figure floor pinned below.
        with (
            patch.object(bench_mod.subprocess, "run", return_value=_Result()),
            patch.object(bench_mod.time, "monotonic", side_effect=[100.0, 100.01]),
        ):
            elapsed, payload = run_timed_json_command(["-o", "json", "find"], {})
        self.assertGreater(elapsed, 0)
        self.assertEqual(payload, good)

        class _Bad:
            returncode = 0
            stdout = "not json"
            stderr = ""

        with patch.object(bench_mod.subprocess, "run", return_value=_Bad()):
            with self.assertRaises(RuntimeError):
                run_timed_json_command(["-o", "json", "find"], {})

    def test_timed_helpers_refuse_sub_print_floor_elapsed(self):
        """A positive elapsed under the print floor is a dead figure.

        ``benchmark.py`` guards only ``elapsed <= 0`` while printing
        ``%.4f`` and ``benchmark_scale.py`` prints ``%.3f``: a 0.2 ms
        (or 40 us) elapsed returned by the timed helpers printed
        ``0.0000``/``0.000s`` -- the dead figure ``_timing_seconds``
        refuses -- over a run the script claimed to measure. Planted
        fault: a stubbed clock advancing 0.0002 s. Both helpers (and
        the scale script's own ``run_command``) must refuse by name;
        a real subprocess elapsed clears the floor.
        """
        import benchmarks.benchmark as bench_mod
        import benchmarks.benchmark_scale as scale_mod

        class _Ok:
            returncode = 0
            stdout = "{}"
            stderr = ""

        for module, helper in (
            (bench_mod, bench_mod.run_command),
            (bench_mod, bench_mod.run_timed_json_command),
            (scale_mod, scale_mod.run_command),
        ):
            for delta in (0.0002, 0.00004):
                with self.subTest(helper=helper.__qualname__, delta=delta):
                    with (
                        patch.object(module.subprocess, "run", return_value=_Ok()),
                        patch.object(module.time, "monotonic", side_effect=[100.0, 100.0 + delta]),
                    ):
                        with self.assertRaisesRegex(RuntimeError, "not measurable"):
                            helper(["stats"], {})

    def test_corpus_unchanged_refuses_a_swapped_workload(self):
        """Planted fault: a corpus file replaced after the printed digest.

        Same row count, different bytes: the stored-count check still
        passes, so only the re-digest spanning the timed import refuses
        a figure timing changed work under the printed workload name.
        """
        from benchmarks.benchmark import corpus_digest, require_corpus_unchanged

        with tempfile.TemporaryDirectory() as data_dir:
            for i in range(3):
                with open(
                    os.path.join(data_dir, f"generated_func_{i:04d}.asm"), "w", encoding="utf-8"
                ) as handle:
                    handle.write(f"ret {i}\n")
            digest = corpus_digest(data_dir, 3)
            require_corpus_unchanged(data_dir, 3, digest)
            with open(
                os.path.join(data_dir, "generated_func_0001.asm"), "w", encoding="utf-8"
            ) as handle:
                handle.write("nop\n")
            with self.assertRaisesRegex(RuntimeError, "corpus changed"):
                require_corpus_unchanged(data_dir, 3, digest)

    def test_measurable_elapsed_refuses_bool_huge_and_nonnumeric(self):
        """Bool/huge-int/non-numeric elapsed refuse by name.

        ``True`` compared as ``1.0`` s and passed, ``math.isfinite``
        on ``10**400`` raised ``OverflowError`` (and the percent
        format print on that int raises the same), and a string
        elapsed raised ``TypeError`` -- none of them the RuntimeError
        verdict every other dead clock names. A measurable float
        still passes.
        """
        for elapsed in (True, False, 10**400, 10**5000, "1", None):
            with self.subTest(elapsed=elapsed):
                with self.assertRaisesRegex(RuntimeError, "not measurable"):
                    _require_measurable_elapsed(["find"], elapsed)
        _require_measurable_elapsed(["find"], 0.01)

    def test_minhash_footprint_refuses_no_stored_blob(self):
        """No stored blob means no average, never a printed ``0.0``.

        An empty table and an all-NULL table both made
        ``COUNT(minhash)`` zero, and the helper returned ``0.0`` --
        printed at ``%.1f`` as a measured zero-byte footprint over
        an import that stored no fingerprints. A table with blobs
        still averages over blob rows only (a NULL beside one 520 B
        blob reads 520.0, not 260.0).
        """
        import sqlite3

        with tempfile.TemporaryDirectory() as work:
            empty = os.path.join(work, "empty.db")
            conn = sqlite3.connect(empty)
            conn.execute("CREATE TABLE snippet (minhash BLOB)")
            conn.commit()
            conn.close()
            with self.assertRaisesRegex(RuntimeError, "no stored MinHash"):
                minhash_bytes_per_snippet(empty)
            nulls = os.path.join(work, "nulls.db")
            conn = sqlite3.connect(nulls)
            conn.execute("CREATE TABLE snippet (minhash BLOB)")
            conn.executemany("INSERT INTO snippet VALUES (NULL)", [()] * 3)
            conn.commit()
            conn.close()
            with self.assertRaisesRegex(RuntimeError, "no stored MinHash"):
                minhash_bytes_per_snippet(nulls)
            mixed = os.path.join(work, "mixed.db")
            conn = sqlite3.connect(mixed)
            conn.execute("CREATE TABLE snippet (minhash BLOB)")
            conn.executemany("INSERT INTO snippet VALUES (?)", [(b"x" * 520,), (None,)])
            conn.commit()
            conn.close()
            self.assertEqual(minhash_bytes_per_snippet(mixed), 520.0)
            # Stored empty blobs count in COUNT(minhash) but add no bytes:
            # their average (0.0, or 1 B over 25 rows = 0.04 B) prints 0.0
            # at %.1f -- the dead figure the no-blob refusal exists to keep
            # off the page -- so a sub-0.05 B average refuses by name.
            for rows, label in (
                ([(b"",), (b"",)], "empty blobs only"),
                ([(b"x",)] + [(b"",)] * 24, "1 B over 25 rows"),
            ):
                with self.subTest(label=label):
                    tiny = os.path.join(work, f"tiny-{label}.db")
                    conn = sqlite3.connect(tiny)
                    conn.execute("CREATE TABLE snippet (minhash BLOB)")
                    conn.executemany("INSERT INTO snippet VALUES (?)", rows)
                    conn.commit()
                    conn.close()
                    with self.assertRaisesRegex(RuntimeError, "not measurable"):
                        minhash_bytes_per_snippet(tiny)


def _counted_generate_one(one_arg, submitted, errors, lock) -> None:
    """Run one ``_generate_one`` job, recording it and any failure.

    Module-level (with explicit shared state) so threaded submissions
    carry no loop-closure drift; failures are collected under *lock*
    and asserted empty by the caller, never swallowed.
    """
    with lock:
        submitted.append(one_arg)
    try:
        _generate_one(one_arg)
    except BaseException as exc:  # record every failure for the caller
        with lock:
            errors.append(exc)


class _CountingExecutor:
    """In-process stand-in for ``ProcessPoolExecutor``.

    Runs each submitted callable inline (the real ``_generate_one``)
    and records the exact argument tuple of every job, so a test can
    require every job exactly once.  No processes are spawned.
    """

    def __init__(self) -> None:
        self.submitted: list[object] = []

    def submit(self, fn, args):
        """Record one job and run it inline, returning a done Future."""
        self.submitted.append(args)
        future: Future = Future()
        try:
            future.set_result(fn(args))
        except BaseException as exc:  # record every failure for the caller
            future.set_exception(exc)
        return future

    def map(  # pylint: disable=unused-argument
        self, fn, iterable, *iterables, timeout=None, chunksize=1
    ):
        """Map *fn* over *iterable* inline, recording every job once, in order.

        ``generate_files`` fans out with ``executor.map``, not ``submit``:
        this is the entry point the pooled path actually uses, so it must
        be the one the counting executor serves (and records), or the
        test would compare a silent serial fallback with itself.
        """
        if iterables:
            items = list(zip(iterable, *iterables, strict=False))
            args = list(items)
        else:
            args = list(iterable)
        results = []
        for arg in args:
            self.submitted.append(arg)
            results.append(fn(arg))
        return iter(results)

    def shutdown(self, wait: bool = True, **_kwargs) -> None:
        """No workers to stop; keep the ``ProcessPoolExecutor`` shape."""
        _ = wait

    def __enter__(self):
        """Return self, as the pool context manager does."""
        return self

    def __exit__(self, *_exc) -> None:
        """Accept the context-manager protocol closings use."""
        _ = _exc


def _read_all(directory: str) -> dict[str, bytes]:
    """Return ``{filename: bytes}`` for every file in *directory*."""
    # ``with`` per file: the bare ``open(...).read()`` left fd closure to
    # CPython refcounting, holding every file open until the dict-comp
    # frame released it one by one under load.
    result: dict[str, bytes] = {}
    for name in sorted(os.listdir(directory)):
        with open(os.path.join(directory, name), "rb") as handle:
            result[name] = handle.read()
    return result


class TestGenerateFilesCountValidation(unittest.TestCase):
    """Non-int counts are refused by name, never silently coerced.

    ``num_files=True`` passed the old ``< 1`` floor (``True == 1``) and
    generated one file named ``True``; ``1.5``/NaN passed the floor then
    died in ``range`` with a bare ``TypeError`` naming no count; a float
    or NaN ``jobs`` was clamped by ``min`` into a silent serial run.
    """

    def test_non_int_num_files_and_jobs_are_refused(self):
        for bad in (True, False, 1.5, 2.0, float("nan"), float("inf"), "5"):
            with self.subTest(num_files=bad):
                with tempfile.TemporaryDirectory() as work:
                    with self.assertRaisesRegex(ValueError, "num_files must be at least 1"):
                        generate_files(
                            data_dir=os.path.join(work, "data"),
                            num_files=bad,  # ty: ignore[invalid-argument-type]
                            jobs=1,
                            seed=0,
                        )
        for bad_jobs in (True, 1.5, 2.0, float("nan")):
            with self.subTest(jobs=bad_jobs):
                with tempfile.TemporaryDirectory() as work:
                    with self.assertRaisesRegex(ValueError, "jobs must be at least 1"):
                        generate_files(
                            data_dir=os.path.join(work, "data"),
                            num_files=2,
                            jobs=bad_jobs,  # ty: ignore[invalid-argument-type]
                            seed=0,
                        )
        # Sanity: the exact-int path still refuses by the same message
        # for a genuine under-count.
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaisesRegex(ValueError, "got 0"):
                generate_files(data_dir=os.path.join(work, "data"), num_files=0, jobs=1, seed=0)
        # Non-int seeds are refused by name: the per-file stream is
        # ``Random(f"{seed}:{i}")``, so ``seed="0"`` landed byte-identical
        # to ``seed=0`` (two differently-named workloads, one corpus) and
        # ``1.5``/``True``/NaN seeded off their spellings. Negative int
        # seeds stay valid, distinct named workloads.
        for bad_seed in (True, 1.5, 2.0, float("nan"), float("inf"), "0"):
            with self.subTest(seed=bad_seed):
                with tempfile.TemporaryDirectory() as work:
                    with self.assertRaisesRegex(ValueError, "seed must be an int or None"):
                        generate_files(
                            data_dir=os.path.join(work, "data"),
                            num_files=2,
                            jobs=1,
                            seed=bad_seed,  # ty: ignore[invalid-argument-type]
                        )
        with tempfile.TemporaryDirectory() as work:
            generate_files(data_dir=os.path.join(work, "data"), num_files=2, jobs=1, seed=-1)
        # Past the 4300-digit conversion limit the refusal messages
        # must not spell the count either, and a huge seed (a valid
        # distinct workload: no floor) must generate deterministically
        # instead of dying on the ``f"{seed}:{i}"`` decimal spelling.
        huge_neg = -(10**5000)
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaisesRegex(ValueError, "num_files must be at least 1"):
                generate_files(
                    data_dir=os.path.join(work, "data"), num_files=huge_neg, jobs=1, seed=0
                )
            with self.assertRaisesRegex(ValueError, "jobs must be at least 1"):
                generate_files(
                    data_dir=os.path.join(work, "data"), num_files=2, jobs=huge_neg, seed=0
                )
            first = os.path.join(work, "first")
            second = os.path.join(work, "second")
            third = os.path.join(work, "third")
            generate_files(data_dir=first, num_files=2, jobs=1, seed=huge_neg)
            generate_files(data_dir=second, num_files=2, jobs=1, seed=huge_neg)
            generate_files(data_dir=third, num_files=2, jobs=1, seed=huge_neg + 1)
            self.assertEqual(corpus_digest(first, 2), corpus_digest(second, 2))
            self.assertNotEqual(corpus_digest(first, 2), corpus_digest(third, 2))

    def test_data_dir_creation_tolerates_a_concurrent_creator(self) -> None:
        """A directory created under us is not a generation failure.

        ``_generate_files_body`` used to check ``os.path.exists`` then
        ``os.makedirs``: on the unlocked fallback (neither ``fcntl``
        nor ``msvcrt`` -- the path ``generate_files`` warns about and
        then runs the body in) two generations into one fresh
        directory both pass the check and the loser's ``makedirs``
        dies with ``FileExistsError`` for a directory being created
        anyway. ``exist_ok=True`` removes that check-then-act: a path
        that exists as a regular file must still refuse, never
        proceed into ``listdir`` as if it were a directory.
        """
        import threading

        with tempfile.TemporaryDirectory() as work:
            fresh = os.path.join(work, "fresh")
            errors: list[BaseException] = []
            created_errors: list[BaseException] = []

            def generate() -> None:
                try:
                    _generate_files_body(data_dir=fresh, num_files=2, jobs=1, seed=1)
                except BaseException as exc:  # collected for the assertions below
                    errors.append(exc)

            def create_only() -> None:
                try:
                    os.makedirs(fresh, exist_ok=True)
                except BaseException as exc:  # collected for the assertions below
                    created_errors.append(exc)

            # Force the old check-then-act window open: every generator
            # must pass its ``exists`` check before any of them may
            # proceed to create, so the pre-fix body deterministically
            # handed the losers ``FileExistsError`` instead of passing
            # when scheduling happened to serialize the threads. The
            # fixed body never calls ``exists`` on the data dir, so the
            # gate simply never trips there.
            gate = threading.Barrier(4)
            real_exists = os.path.exists

            def gated_exists(path):
                if path == fresh:
                    try:
                        gate.wait(timeout=10)
                    except threading.BrokenBarrierError:
                        pass
                return real_exists(path)

            threads = [threading.Thread(target=generate) for _ in range(4)] + [
                threading.Thread(target=create_only) for _ in range(4)
            ]
            with patch.object(os.path, "exists", gated_exists):
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=30)
            self.assertFalse(any(thread.is_alive() for thread in threads))
            self.assertEqual(created_errors, [])
            # The body-vs-body sweep/count interleaving on the unlocked
            # fallback may still refuse a short count; the creation race
            # must not surface as its old ``FileExistsError``.
            self.assertFalse(
                any(isinstance(exc, FileExistsError) for exc in errors),
                f"concurrent creation refused generation: {errors!r}",
            )
            self.assertTrue(os.path.isdir(fresh))

        with tempfile.TemporaryDirectory() as work:
            blocker = os.path.join(work, "data")
            with open(blocker, "w", encoding="utf-8") as handle:
                handle.write("x")
            with self.assertRaises(OSError):
                _generate_files_body(data_dir=blocker, num_files=1, jobs=1, seed=1)

    def test_block_instruction_counts_must_be_non_negative_ints(self):
        """Negative/bool/float counts are refused by name, not emptied.

        ``range(num_instructions)`` silently emptied for ``-3`` (a
        header-only block timed as ``-3`` instructions) and took
        ``True``/``False`` as 1/0, while ``1.5``/NaN died in ``range``
        with a bare ``TypeError`` naming no count. ``0`` stays a valid
        header-only block, as the count validation above holds for
        ``generate_files``.
        """
        import random as _random

        for generate_block in (
            generate_arithmetic_block,
            generate_bitwise_block,
            generate_stack_block,
            generate_data_block,
        ):
            for bad in (-3, True, False, 1.5, float("nan"), float("inf")):
                with self.subTest(block=generate_block.__name__, count=bad):
                    with self.assertRaisesRegex(
                        ValueError, "num_instructions must be a non-negative int"
                    ):
                        generate_block(
                            bad,  # ty: ignore[invalid-argument-type]
                            rng=_random.Random(0),
                        )
            with self.subTest(block=generate_block.__name__, count=0):
                self.assertEqual(len(generate_block(0, rng=_random.Random(0))), 1)
            with self.subTest(block=generate_block.__name__, count=2):
                self.assertEqual(len(generate_block(2, rng=_random.Random(0))), 3)

    def test_operand_size_must_be_a_register_width(self):
        """Only 8/32 are register widths; anything else is refused by name.

        ``get_random_operand(size=16)`` (or 64, 0, ``True``, ``"32"``)
        silently took the 8-bit branch -- an 8-bit register and ``byte``
        prefix for a width the caller asked for that this generator
        cannot build -- so a corpus built at the wrong width timed as
        the named one. The two widths the helper actually has
        (``REGISTERS_8``/``REGISTERS_32``) still draw from their own
        register sets and prefixes.
        """
        import random as _random

        for bad in (16, 64, 0, -8, True, 32.0, "32"):
            with self.subTest(size=bad):
                with self.assertRaisesRegex(ValueError, "size must be 8 or 32"):
                    get_random_operand(
                        size=bad,  # ty: ignore[invalid-argument-type]
                        rng=_random.Random(1),
                    )
        # The valid widths keep their register/prefix shapes: seeded
        # draws that land on a register resp. a memory operand.
        for size, registers, prefix in ((8, REGISTERS_8, "byte"), (32, REGISTERS_32, "dword")):
            seen_register = seen_memory = False
            for seed in range(200):
                operand = get_random_operand(size=size, rng=_random.Random(seed))
                if operand in registers:
                    seen_register = True
                elif operand.startswith(prefix + " ["):
                    seen_memory = True
                if seen_register and seen_memory:
                    break
            self.assertTrue(seen_register, f"size={size} never drew its registers")
            self.assertTrue(seen_memory, f"size={size} never drew a {prefix} memory operand")

    def test_default_rng_blocks_are_atomic_across_threads(self):
        """Concurrent default-rng blocks split no seeded draw sequence.

        The ``rng=None`` block generators drew the module RNG with no
        lock, so two threads building blocks at once interleaved their
        draws: seeded once, the concurrent pair matched neither serial
        block -- content depended on scheduling instead of on the seed.
        A large block plus a tiny switch interval forces the
        interleaving deterministically; each concurrent block must be
        one whole serial block, in some order, on every trial.
        """
        import random as _random
        import sys

        for generate_block, label in (
            (generate_arithmetic_block, "arithmetic"),
            (generate_bitwise_block, "bitwise"),
        ):
            with self.subTest(block=label):
                _random.seed(1234)
                serial = sorted([generate_block(20000), generate_block(20000)])
                previous_interval = sys.getswitchinterval()
                sys.setswitchinterval(1e-7)
                try:
                    for _trial in range(3):
                        _random.seed(1234)
                        results: list[list[str] | None] = [None, None]
                        barrier = threading.Barrier(2)

                        def run(
                            index: int,
                            block,
                            slots: list[list[str] | None],
                            sync_barrier: threading.Barrier,
                        ) -> None:
                            sync_barrier.wait()
                            slots[index] = block(20000)

                        threads = [
                            threading.Thread(
                                target=run,
                                args=(
                                    index,
                                    generate_block,
                                    results,
                                    barrier,
                                ),
                            )
                            for index in range(2)
                        ]
                        for thread in threads:
                            thread.start()
                        for thread in threads:
                            thread.join(timeout=30)
                        self.assertFalse(
                            any(thread.is_alive() for thread in threads),
                            f"{label} block thread did not finish",
                        )
                        self.assertEqual(
                            sorted(results),  # ty: ignore[invalid-argument-type]
                            serial,
                            f"concurrent {label} blocks interleaved module-RNG draws",
                        )
                finally:
                    sys.setswitchinterval(previous_interval)


class TestGenerateFilesPooledParity(unittest.TestCase):
    """Pooled seeded generation equals serial, byte for byte."""

    def test_pooled_seeded_output_matches_serial_for_every_job(self) -> None:
        """Every job runs exactly once; pooled bytes equal serial bytes.

        Shapes cover fewer files than workers (3 files, 8 workers), an
        odd count with a short final batch (7 files at any job count),
        and a count with no remainder (12 files, 3 workers).  Each pooled
        destination is pre-created empty by ``generate_files`` itself; the
        serial reference is built first so a pooled run that fell back to
        serial would compare serial with serial -- the counting executor
        is what proves the banded path ran (exactly one submission per
        file, in index order).
        """
        for num_files, jobs in ((3, 8), (7, 2), (12, 3)):
            with self.subTest(num_files=num_files, jobs=jobs):
                with tempfile.TemporaryDirectory() as work:
                    serial_dir = os.path.join(work, "serial")
                    pooled_dir = os.path.join(work, "pooled")
                    generate_files(data_dir=serial_dir, num_files=num_files, jobs=1, seed=7)
                    expected_bytes = _read_all(serial_dir)
                    self.assertEqual(len(expected_bytes), num_files)

                    counting = _CountingExecutor()
                    with patch(
                        "concurrent.futures.ProcessPoolExecutor",
                        lambda *a, _c=counting, **k: _c,
                    ):
                        generate_files(data_dir=pooled_dir, num_files=num_files, jobs=jobs, seed=7)

                    # Every job exactly once, in index order: the banded
                    # path submitted all files, none dropped or repeated.
                    expected_jobs = [
                        (f"generated_func_{i:04d}", i, num_files, pooled_dir, 7)
                        for i in range(num_files)
                    ]
                    self.assertEqual(counting.submitted, expected_jobs)
                    # Byte-for-byte equality with the one-worker output.
                    self.assertEqual(_read_all(pooled_dir), expected_bytes)

    def test_broken_pool_fallback_bytes_match_serial_for_every_job(self) -> None:
        """A dead pool's serial redo lands the one-worker bytes exactly.

        ``generate_files`` catches a pool failure, warns, and re-runs
        every job in-process: the redo is a second execution of the
        banded work, so its output contract is the same byte-exact
        one as the pool's (a stale/double-written or dropped redo job
        would time a corpus no seed names).  The existing pool-down
        pin in ``tests/test_scaling.py`` asserts only the warning and
        the file count -- a fallback that wrote shifted or partial
        content under the right names passes both.  Pre-fill the
        destination with noise so an unwritten job shows, and compare
        every file byte-for-byte with the serial corpus at an odd
        count (7 files, 3 workers: a short final batch).
        """
        import io

        class _BoomExecutor:
            def __init__(self, *args, **kwargs) -> None:
                _ = (args, kwargs)
                raise OSError("planted: pool unavailable")

        for num_files, jobs in ((7, 3), (3, 8)):
            with self.subTest(num_files=num_files, jobs=jobs):
                with tempfile.TemporaryDirectory() as work:
                    serial_dir = os.path.join(work, "serial")
                    pooled_dir = os.path.join(work, "pooled")
                    generate_files(data_dir=serial_dir, num_files=num_files, jobs=1, seed=13)
                    expected_bytes = _read_all(serial_dir)
                    self.assertEqual(len(expected_bytes), num_files)

                    os.makedirs(pooled_dir)
                    for name in expected_bytes:
                        with open(os.path.join(pooled_dir, name), "wb") as handle:
                            handle.write(b"; noise\n")

                    err = io.StringIO()
                    with (
                        patch(
                            "concurrent.futures.ProcessPoolExecutor",
                            _BoomExecutor,
                        ),
                        patch("sys.stderr", err),
                    ):
                        generate_files(data_dir=pooled_dir, num_files=num_files, jobs=jobs, seed=13)
                    self.assertIn("process pool unavailable", err.getvalue())
                    self.assertEqual(_read_all(pooled_dir), expected_bytes)

    def test_mid_map_worker_death_fallback_bytes_match_serial(self) -> None:
        """A worker dying mid-map still redoes every job serially.

        The construction-failure pin above never writes a file, so a
        fallback that resumed after the last landed job (or stopped
        at the first) would pass it.  A real ``executor.map`` yields
        lazily: earlier jobs are already written when a worker dies,
        and the exception surfaces on iteration inside the ``try``.
        The serial redo must still land every job's bytes -- the
        already-written first file is overwritten with identical
        deterministic content, the rest are written for the first
        time over the noise pre-fill.
        """
        import io

        num_files, jobs = 7, 3
        with tempfile.TemporaryDirectory() as work:
            serial_dir = os.path.join(work, "serial")
            pooled_dir = os.path.join(work, "pooled")
            generate_files(data_dir=serial_dir, num_files=num_files, jobs=1, seed=13)
            expected_bytes = _read_all(serial_dir)
            self.assertEqual(len(expected_bytes), num_files)

            os.makedirs(pooled_dir)
            for name in expected_bytes:
                with open(os.path.join(pooled_dir, name), "wb") as handle:
                    handle.write(b"; noise\n")

            class _MidMapDeathExecutor:
                """Lands one real job, then dies on the next iteration."""

                def __enter__(self):
                    return self

                def __exit__(self, *_exc) -> None:
                    _ = _exc

                def map(self, fn, iterable, *iterables, timeout=None, chunksize=1):
                    _ = (iterables, timeout, chunksize)
                    # A generator, as the real lazy map is: the death
                    # surfaces on iteration, after the first job landed.
                    for arg in iterable:
                        fn(arg)
                        yield None
                        raise RuntimeError("planted: worker died mid-map")

            err = io.StringIO()
            with (
                patch(
                    "concurrent.futures.ProcessPoolExecutor",
                    lambda *a, **k: _MidMapDeathExecutor(),
                ),
                patch("sys.stderr", err),
            ):
                generate_files(data_dir=pooled_dir, num_files=num_files, jobs=jobs, seed=13)
            self.assertIn("process pool unavailable", err.getvalue())
            self.assertEqual(_read_all(pooled_dir), expected_bytes)

    def test_pooled_worker_count_is_clamped_to_file_count(self) -> None:
        """``jobs`` above the file count spawns no idle workers.

        ``jobs = min(jobs, max(1, num_files))`` caps the pool at the
        work available: 3 files at ``jobs=8`` must open a 3-worker
        pool, not 8. The counting executor records the worker count
        the production code passes, so a dropped clamp (oversized
        pool, spawn cost paid for no work) or an over-clamp to 1
        (pool never fans out, yet bytes still match serial and the
        every-job-once check alone would pass) fails here.
        """
        worker_counts: list[object] = []

        class _WorkerCountingExecutor(_CountingExecutor):
            def __init__(self, max_workers=None, **kwargs):
                _ = kwargs  # pool keyword args (e.g. mp_context) are not counted here
                super().__init__()
                worker_counts.append(max_workers)

        # Affinity is pinned wide so the file-count clamp is the only
        # cap that can bind here; the affinity cap has its own pin below.
        for num_files, jobs, want_workers in ((3, 8, 3), (5, 2, 2), (4, 4, 4)):
            with self.subTest(num_files=num_files, jobs=jobs):
                worker_counts.clear()
                with tempfile.TemporaryDirectory() as work:
                    with (
                        patch(
                            "concurrent.futures.ProcessPoolExecutor",
                            _WorkerCountingExecutor,
                        ),
                        patch("resembl.core.available_cpu_count", return_value=64),
                    ):
                        generate_files(
                            data_dir=os.path.join(work, "pooled"),
                            num_files=num_files,
                            jobs=jobs,
                            seed=5,
                        )
                self.assertEqual(worker_counts, [want_workers])

    def test_explicit_jobs_cap_at_affinity_cpus(self) -> None:
        """``jobs=64`` under a 2-CPU affinity mask opens 2 bands, not 64.

        The default (``jobs=None``) branch sized from
        ``available_cpu_count`` already; an *explicit* ``jobs`` bypassed
        it, so a pinned process (``taskset -c 0-1``) spawned one band
        per requested worker over its cores -- the same oversubscription
        the CLI import/reindex pools cap (``elif jobs > 0:
        min(jobs, available_cpu_count())``). Every other pooled pin
        here injects a small ``jobs`` (2-8) on an unpinned host, so a
        machine-wide or uncapped explicit request passed them all.
        Pinned to 2 affinity CPUs against a 64-CPU machine count, a
        dropped cap opens ``min(64, num_files)`` bands and fails; a
        genuine request at or below the cap stays exact, ``jobs=1``
        stays serial, and pooled bytes still equal serial bytes with
        every job exactly once.
        """
        worker_counts: list[object] = []

        class _WorkerCountingExecutor(_CountingExecutor):
            def __init__(self, max_workers=None, **kwargs):
                _ = kwargs
                super().__init__()
                worker_counts.append(max_workers)

        for num_files, jobs, want_workers in ((10, 64, 2), (10, 2, 2), (10, 3, 2), (3, 8, 2)):
            with self.subTest(num_files=num_files, jobs=jobs):
                worker_counts.clear()
                with tempfile.TemporaryDirectory() as work:
                    serial_dir = os.path.join(work, "serial")
                    pooled_dir = os.path.join(work, "pooled")
                    generate_files(data_dir=serial_dir, num_files=num_files, jobs=1, seed=9)
                    expected = _read_all(serial_dir)
                    with (
                        patch(
                            "concurrent.futures.ProcessPoolExecutor",
                            _WorkerCountingExecutor,
                        ),
                        patch("resembl.core.available_cpu_count", return_value=2),
                        patch("resembl.core.os.cpu_count", return_value=64),
                    ):
                        generate_files(data_dir=pooled_dir, num_files=num_files, jobs=jobs, seed=9)
                    self.assertEqual(worker_counts, [want_workers])
                    self.assertEqual(_read_all(pooled_dir), expected)
        # jobs=1 under the same mask opens no pool at all.
        worker_counts.clear()
        with tempfile.TemporaryDirectory() as work:
            with (
                patch(
                    "concurrent.futures.ProcessPoolExecutor",
                    _WorkerCountingExecutor,
                ),
                patch("resembl.core.available_cpu_count", return_value=2),
            ):
                generate_files(data_dir=os.path.join(work, "pooled"), num_files=4, jobs=1, seed=9)
            self.assertEqual(worker_counts, [])

    def test_pooled_worker_is_the_serial_worker(self) -> None:
        """The pooled job is ``_generate_one`` itself, not a reimplementation.

        A drifted copy (its own RNG stream or seed arithmetic) could pass a
        pooled-vs-pooled comparison while diverging from serial; pinning
        the submitted callable to the serial worker keeps one source.
        """
        submitted_fns: list[object] = []

        class _FnRecordingExecutor(_CountingExecutor):
            def map(self, fn, iterable, *iterables, timeout=None, chunksize=1):
                submitted_fns.append(fn)
                return super().map(fn, iterable, *iterables, timeout=timeout, chunksize=chunksize)

        with tempfile.TemporaryDirectory() as work:
            counting = _FnRecordingExecutor()
            with patch(
                "concurrent.futures.ProcessPoolExecutor",
                lambda *a, _c=counting, **k: _c,
            ):
                generate_files(data_dir=os.path.join(work, "pooled"), num_files=4, jobs=2, seed=3)
        self.assertEqual(submitted_fns, [_generate_one])

    def test_pooled_dispatch_is_chunked_only_for_large_runs(self) -> None:
        """Large pooled runs batch dispatch; small ones keep chunksize=1.

        ``Executor.map`` defaults to one IPC task per file. On the
        pooled path (>50k files by default, or an explicit ``jobs>1``)
        that is one round trip per file for uniform independent jobs;
        chunking (~20 tasks per worker) cuts dispatch without changing
        which jobs run or their order -- verified here against the
        counting executor's recorded submissions at a size large enough
        to chunk, and bytes still equal the serial corpus. Small runs
        stay unchunked so a short final batch is never stranded behind
        an oversized chunk.
        """
        seen_chunksizes: list[int] = []

        class _ChunkRecordingExecutor(_CountingExecutor):
            def map(self, fn, iterable, *iterables, timeout=None, chunksize=1):
                seen_chunksizes.append(chunksize)
                return super().map(fn, iterable, *iterables, timeout=timeout, chunksize=chunksize)

        # 200 files / 2 workers: 200 > 40, so dispatch chunks (>1) and
        # every job still runs exactly once, in order.
        with tempfile.TemporaryDirectory() as work:
            counting = _ChunkRecordingExecutor()
            with patch(
                "concurrent.futures.ProcessPoolExecutor",
                lambda *a, _c=counting, **k: _c,
            ):
                generate_files(data_dir=os.path.join(work, "pooled"), num_files=200, jobs=2, seed=5)
            self.assertEqual(len(counting.submitted), 200)
            self.assertGreater(seen_chunksizes[0], 1, seen_chunksizes)
        # Small run: no chunking benefit to buy, chunksize stays 1.
        seen_chunksizes.clear()
        with tempfile.TemporaryDirectory() as work:
            counting = _ChunkRecordingExecutor()
            with patch(
                "concurrent.futures.ProcessPoolExecutor",
                lambda *a, _c=counting, **k: _c,
            ):
                generate_files(data_dir=os.path.join(work, "pooled"), num_files=4, jobs=2, seed=5)
            self.assertEqual(seen_chunksizes, [1])

    def test_seed_streams_do_not_overlap(self) -> None:
        """(seed, index) pairs never share a stream: seed+index collided.

        ``seed + index`` mapped (seed=-1, i=1) and (seed=0, i=0) to the
        same ``Random``, so those two corpora were identical modulo the
        embedded function name and labels.  Require the streams apart.
        """

        def normalized(name: str, index: int, seed: int) -> str:
            with tempfile.TemporaryDirectory() as work:
                _generate_one((name, index, 10, work, seed))
                with open(os.path.join(work, f"{name}.asm"), encoding="utf-8") as fh:
                    text = fh.read()
            text = text.replace(name, "X")
            return _LABEL_SUFFIX_RE.sub(r".\1_X_", text)

        self.assertNotEqual(
            normalized("generated_func_0001", 1, -1),
            normalized("generated_func_0000", 0, 0),
        )

    def test_unseeded_rng_is_one_stream_per_thread(self) -> None:
        """Unseeded files reuse this thread's stream, never a shared one.

        The thread-local reuse exists so an unseeded generation does
        not pay a fresh OS-entropy ``Random()`` construction per file.
        The property it must keep is the per-file stream's: draws in
        one thread come from one generator (successive calls return
        the identical object, so its state advances rather than
        restarting), and another thread draws from its own -- a
        single shared generator would reintroduce the interleaving
        the per-file stream exists to avoid, and a fresh generator
        per call would silently restore the per-file construction
        cost this removes.
        """
        first = _unseeded_rng()
        self.assertIs(first, _unseeded_rng())
        other: list[object] = []
        thread = threading.Thread(target=lambda: other.append(_unseeded_rng()))
        thread.start()
        thread.join(timeout=10)
        self.assertEqual(len(other), 1)
        self.assertIsNot(first, other[0])

    def test_threaded_worker_matches_serial_bytes_for_every_job(self) -> None:
        """Concurrent threads running ``_generate_one`` land serial bytes.

        The worker's per-file RNG stream is what keeps thread
        interleaving off the module RNG (``random.Random`` draws are
        not atomic).  A real ``ThreadPoolExecutor`` forces that
        interleaving across many small jobs on a narrow pool.  Count
        submissions via a wrapper and require every job exactly once,
        with every file byte-identical to the serial corpus.
        Destinations are pre-filled with noise bytes, so an unwritten
        file (a dropped job) shows as mismatch instead of a
        missing-file error that a short count could mask.
        """
        # (3, 8): fewer rows than bands -- idle workers must run no job
        # and write nothing (the pooled pin covers this shape for
        # processes; the threaded form needs it too, or a band that
        # writes a neighbour's row when it has none stays green).
        for num_files, workers in ((7, 4), (13, 8), (3, 8)):
            with self.subTest(num_files=num_files, workers=workers):
                with tempfile.TemporaryDirectory() as work:
                    serial_dir = os.path.join(work, "serial")
                    threaded_dir = os.path.join(work, "threaded")
                    generate_files(data_dir=serial_dir, num_files=num_files, jobs=1, seed=11)
                    expected = _read_all(serial_dir)
                    self.assertEqual(len(expected), num_files)

                    os.makedirs(threaded_dir)
                    for name in expected:
                        with open(os.path.join(threaded_dir, name), "wb") as handle:
                            handle.write(b"; noise\n")

                    args = [
                        (f"generated_func_{i:04d}", i, num_files, threaded_dir, 11)
                        for i in range(num_files)
                    ]
                    # No barrier: jobs exceed workers, so a workers-sized
                    # barrier would strand the second wave. Many small
                    # jobs through a narrow pool interleave draws anyway.
                    submitted: list[tuple] = []
                    lock = threading.Lock()
                    errors: list[BaseException] = []

                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        futures = [
                            pool.submit(_counted_generate_one, a, submitted, errors, lock)
                            for a in args
                        ]
                        for future in futures:
                            future.result(timeout=60)
                    self.assertEqual(errors, [])
                    # Every job exactly once (sorted: submission order
                    # under threads is schedule-dependent, multiplicity
                    # is not).
                    self.assertEqual(sorted(submitted), sorted(args))
                    self.assertEqual(len(submitted), num_files)
                    self.assertEqual(_read_all(threaded_dir), expected)

    def test_data_dir_lock_is_reentrant_in_one_thread(self) -> None:
        """Nested acquisition in the holding thread must not self-block.

        ``flock`` excludes separate open file descriptions, including the
        holder's own second fd, so re-entry waited the full 30s bound
        against itself and raised ``TimeoutError``. The outer flock
        already excludes every other thread and process, so re-entry is
        a no-op that returns at once.
        """
        with tempfile.TemporaryDirectory() as work:
            data_dir = os.path.join(work, "data")
            os.makedirs(data_dir)
            with _data_dir_lock(data_dir) as outer:
                self.assertTrue(outer)
                with _data_dir_lock(data_dir) as inner:
                    self.assertTrue(inner)

    def test_data_dir_lock_identifies_directory_not_basename(self) -> None:
        """Distinct directories sharing a basename must not serialize.

        Keying the sidecar on the basename alone made ``a/data`` and
        ``b/data`` contend for one lockfile, so a generation into one
        blocked the other past the 30s bound despite guarding disjoint
        directories. A symlinked alias of one directory, however, is
        the same directory: it must contend with the real path.
        """
        import threading

        with tempfile.TemporaryDirectory() as work:
            first = os.path.join(work, "a", "data")
            second = os.path.join(work, "b", "data")
            os.makedirs(first)
            os.makedirs(second)
            acquired: list[bool] = []

            def acquire_other() -> None:
                with _data_dir_lock(second) as locked:
                    acquired.append(locked)

            with _data_dir_lock(first):
                # Daemon, as the flock contenders below: the wedge this
                # names (distinct dirs serializing) leaves the contender
                # in its 30s flock poll when the assert fires.
                contender = threading.Thread(target=acquire_other, daemon=True)
                contender.start()
                contender.join(timeout=10)
                self.assertFalse(contender.is_alive(), "distinct data dir blocked on the holder")
                self.assertEqual(acquired, [True])

            alias = os.path.join(work, "alias")
            os.symlink(first, alias)
            blocked: list[bool] = []
            # Set inside the lock, immediately before the append the old
            # 0.3s sleep guessed at: blocked == [] after the holder exits
            # is the verdict, and this event proves the contender reached
            # the flock attempt (it cannot append until the holder
            # releases), so the alive check below no longer depends on
            # the contender being scheduled within a fixed sleep.
            attempting = threading.Event()

            def acquire_alias() -> None:
                attempting.set()
                with _data_dir_lock(alias) as locked:
                    blocked.append(locked)

            contender = threading.Thread(target=acquire_alias, daemon=True)
            try:
                with _data_dir_lock(first):
                    contender.start()
                    self.assertTrue(
                        attempting.wait(timeout=10), "contender never attempted the alias lock"
                    )
                    _require_registered(contender, os.path.realpath(first))
                    self.assertTrue(contender.is_alive(), "symlink alias did not contend")
                    self.assertEqual(blocked, [])
            finally:
                # Reap on every path: a failure inside the holder block
                # (a wait/registration assertion) otherwise strands the
                # non-daemon contender in its flock poll past test
                # teardown, writing ``blocked`` after the temp dir is
                # gone and delaying interpreter exit to the 30s bound.
                contender.join(timeout=10)
            self.assertFalse(contender.is_alive())
            self.assertEqual(blocked, [True])

    def test_failed_lock_setup_leaves_no_reentrant_registration(self) -> None:
        """A failure before ``flock`` must not leave the thread registered.

        Registration happens before any blocking so concurrent same-thread
        re-entry cannot race past the check, but if setup then fails --
        here ``os.makedirs`` on the lock sidecar's parent, because a
        regular file sits where the parent directory belongs -- the thread
        must be unregistered. Left behind, the stale entry makes every
        later entry by this thread a reentrant no-op that never flocks:
        this thread and a contender thread then run unserialized into one
        directory, the exact interleaving the lock exists to prevent.
        """
        with tempfile.TemporaryDirectory() as work:
            blocker = os.path.join(work, "blocker")
            with open(blocker, "w", encoding="utf-8") as handle:
                handle.write("x")
            poisoned = os.path.join(blocker, "data")
            with self.assertRaises(OSError):
                with _data_dir_lock(poisoned):
                    pass

            # Recreate the identical canonical path as a real directory.
            os.remove(blocker)
            os.makedirs(blocker)
            os.makedirs(poisoned)

            entered: list[bool] = []
            # As in the alias test above: set at attempt entry rather
            # than sleeping to guess the contender was scheduled.
            attempting = threading.Event()

            def acquire_other() -> None:
                attempting.set()
                with _data_dir_lock(poisoned) as locked:
                    entered.append(locked)

            contender = threading.Thread(target=acquire_other, daemon=True)
            try:
                with _data_dir_lock(poisoned) as locked:
                    self.assertTrue(locked)
                    contender.start()
                    self.assertTrue(
                        attempting.wait(timeout=10), "contender never attempted the recovered lock"
                    )
                    _require_registered(contender, os.path.realpath(poisoned))
                    self.assertTrue(
                        contender.is_alive(),
                        "contender entered while the recovered lock was held: "
                        "the failed attempt left a reentrant registration behind",
                    )
                    self.assertEqual(entered, [])
            finally:
                # Reap on every path, as in the alias test above: a
                # failure inside the holder block strands this contender
                # in its flock poll past teardown otherwise.
                contender.join(timeout=10)
            self.assertFalse(contender.is_alive())
            self.assertEqual(entered, [True])

    def test_default_band_sizes_to_affinity_capped_cpus_above_threshold(self) -> None:
        """``jobs=None`` above the gate pools at ``available_cpu_count``.

        Every explicit-``jobs`` pin above injects its own band count, so
        the ``jobs is None`` sizing branch never runs: a machine-wide
        ``cpu_count()`` sizing, an uncapped pool, or one that never
        pools leaves every job/byte pin green, yet a pinned process
        (``taskset -c 0-1``) would spawn one band per machine CPU, or a
        corpus would be timed serially while named pooled.  The gate
        is the literal ``50_000`` in the body's bytecode; lower that
        constant in a copy of the body (asserting it is still there, so
        a drifted gate fails here rather than silently unpinning the
        branch), pin the affinity-aware count to 4 against a machine
        count of 64, and require pooled bytes equal serial bytes with
        every job exactly once.  ``jobs=None`` below the real gate
        opens no pool at all.
        """
        import benchmarks.generate_data as _gen_module

        num_files = 7
        with tempfile.TemporaryDirectory() as work:
            serial_dir = os.path.join(work, "serial")
            pooled_dir = os.path.join(work, "pooled")
            generate_files(data_dir=serial_dir, num_files=num_files, jobs=1, seed=17)
            expected = _read_all(serial_dir)
            self.assertEqual(len(expected), num_files)

            worker_counts: list[object] = []
            instances: list[_CountingExecutor] = []

            class _WorkerCountingExecutor(_CountingExecutor):
                def __init__(self, max_workers=None, **kwargs):
                    _ = kwargs
                    super().__init__()
                    worker_counts.append(max_workers)

            def _factory(*args, **kwargs):
                pool = _WorkerCountingExecutor(*args, **kwargs)
                instances.append(pool)
                return pool

            os.makedirs(pooled_dir)
            for name in expected:
                with open(os.path.join(pooled_dir, name), "wb") as handle:
                    handle.write(b"; noise\n")

            # pylint: disable=protected-access  # the gate lives only there
            original_body = _gen_module._generate_files_body
            # pylint: enable=protected-access
            consts = original_body.__code__.co_consts
            self.assertIn(50_000, consts, "default-pool gate drifted; pin is stale")
            patched_body = type(original_body)(
                original_body.__code__.replace(
                    co_consts=tuple(3 if c == 50_000 else c for c in consts)
                ),
                original_body.__globals__,
                closure=original_body.__closure__,
            )
            with (
                patch.object(_gen_module, "_generate_files_body", patched_body),
                patch("concurrent.futures.ProcessPoolExecutor", _factory),
                patch("resembl.core.available_cpu_count", return_value=4),
                patch("resembl.core.os.cpu_count", return_value=64),
            ):
                generate_files(data_dir=pooled_dir, num_files=num_files, jobs=None, seed=17)
            self.assertEqual(worker_counts, [4])
            self.assertEqual(len(instances), 1)
            self.assertEqual(
                instances[0].submitted,
                [
                    (f"generated_func_{i:04d}", i, num_files, pooled_dir, 17)
                    for i in range(num_files)
                ],
            )
            self.assertEqual(_read_all(pooled_dir), expected)

            worker_counts.clear()
            instances.clear()
            small_dir = os.path.join(work, "small")
            with (
                patch("concurrent.futures.ProcessPoolExecutor", _factory),
                patch("resembl.core.available_cpu_count", return_value=4),
            ):
                generate_files(data_dir=small_dir, num_files=5, jobs=None, seed=17)
            self.assertEqual(worker_counts, [])
            self.assertEqual(instances, [])


if __name__ == "__main__":
    unittest.main()
