"""Tests for the benchmark scripts.

A benchmark run that prints its headings but times nothing (a failing
command reported as a result, a figure of 0.000, an import that stored
fewer snippets than it was given) must not pass as a measurement: every
figure below is parsed and checked to be a positive number over real
work, and a missing figure fails instead of passing silently.
"""

# pylint: disable=protected-access  # tests exercise the benchmark health probe
# pylint: disable=consider-using-with  # a foreign serve is kept open for the test body
# pylint: disable=invalid-name  # BaseHTTPRequestHandler dispatches do_GET/do_POST by name

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock

from benchmarks.benchmark import REPO_ROOT, benchmark_mode_line
from tests import process_stop, serve_stop_flags

BENCHMARK_SCRIPT = os.path.join(REPO_ROOT, "benchmarks", "benchmark.py")

# Compiled once at import: _timing_seconds runs per pattern per test, and
# re.search on a raw string goes through the re cache on every call.
_IMPORT_TIMING_RE = re.compile(r"Import took: ([0-9]+(?:\.[0-9]+)?) seconds")
# benchmark.py's only find is its first (cold) find over the fresh
# database: no LSH index exists yet, so the figure is the cold
# rebuild+save unit, labelled "Cold find took" to match
# benchmark_scale's identical unit. The old bare "Find took" label
# read beside that script's warm figure as the same work.
_FIND_TIMING_RE = re.compile(r"Cold find took: ([0-9]+(?:\.[0-9]+)?) seconds")
_SCALE_TIMING_RES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"Import took: ([0-9]+(?:\.[0-9]+)?)s"), "import"),
    (re.compile(r"Cold find took: ([0-9]+(?:\.[0-9]+)?)s"), "cold find"),
    (re.compile(r"Warm find took: ([0-9]+(?:\.[0-9]+)?)s"), "warm find"),
    (re.compile(r"Reindex took: ([0-9]+(?:\.[0-9]+)?)s"), "reindex"),
)
_THIN_CLIENT_RE = re.compile(r"Thin-client warm find via serve: ([0-9]+(?:\.[0-9]+)?) ms amortized")
# Compiled once at import like the patterns above: a raw-string
# ``re.search`` in the test body re-walked the re cache to recompile
# the same pattern on every run.
_PER_RUN_RE = re.compile(
    r"Thin-client warm find via serve: ([0-9]+(?:\.[0-9]+)?) ms amortized "
    r"\(5 runs, client startup included; per-run ms: "
    r"([0-9]+(?:\.[0-9]+)?(?:,[0-9]+(?:\.[0-9]+)?){4})\)"
)


def _timing_seconds(pattern: re.Pattern[str] | str, output: str, label: str) -> float:
    """Return the one timing ``pattern`` names in ``output``, failing if absent or zero.

    A printed ``0.000`` (or a figure missing entirely) is a run that did
    no timed work; passing it as a measurement would let a dead path
    stand in for a fast one. Exactly one figure must be present: a
    second match means the output is not one run (a repeated/imported
    heading, a concatenated log), and taking the first silently times
    whichever run happened to print first.
    """
    matches = (
        pattern.findall(output) if isinstance(pattern, re.Pattern) else re.findall(pattern, output)
    )
    if not matches:
        raise AssertionError(f"benchmark printed no {label} timing:\n{output}")
    if len(matches) != 1:
        raise AssertionError(
            f"benchmark printed {len(matches)} {label} timings, want exactly 1:\n{output}"
        )
    # A pattern with more than one capturing group yields tuples;
    # ``float(tuple)`` raised ``TypeError`` instead of the verdict
    # shape below, so name a non-string capture as a broken pattern.
    captured = matches[0]
    if not isinstance(captured, str):
        raise AssertionError(
            f"benchmark {label} timing pattern captures {captured!r}, want one number"
        )
    try:
        seconds = float(captured)
    except (ValueError, OverflowError) as exc:
        # A caller-supplied pattern may capture a malformed number
        # ("1.2.3", ".") that the built-in patterns now refuse at the
        # regex; name it with the same AssertionError verdict shape
        # instead of leaking a bare ValueError from the helper.
        raise AssertionError(f"benchmark {label} timing is not a number: {captured!r}") from exc
    # The pattern only matches decimal digits, so a printed ``0.000``
    # (a sub-0.5ms run rounded away by the ``%.3f``/``%.4f`` format, or
    # no work at all) parses to exactly 0.0; NaN cannot reach here from
    # the pattern, but the ``<=`` form would let it through, so refuse
    # non-finite explicitly rather than relying on the regex.
    if seconds <= 0 or not math.isfinite(seconds):
        raise AssertionError(f"benchmark {label} timing is not positive: {seconds}")
    return seconds


class TestTimingSecondsRefusesAmbiguousOutput(unittest.TestCase):
    """The verdict helper itself: no figure, a dead figure, and two
    figures from two runs are all refusals, never a measurement."""

    def test_missing_zero_and_duplicate_are_refused(self):
        for output, why in (
            ("no timing here", "absent"),
            ("Import took: 0.0000 seconds", "dead (0.0000 rounds a no-work run)"),
            ("Import took: 1.0000 seconds\nImport took: 2.0000 seconds", "two runs"),
            ("Import took: . seconds", "bare dot is not a number"),
            ("Import took: 1.2.3 seconds", "two dots is not a number"),
        ):
            with self.subTest(why=why):
                with self.assertRaises(AssertionError):
                    _timing_seconds(_IMPORT_TIMING_RE, output, "import")

    def test_single_positive_figure_passes(self):
        self.assertEqual(
            _timing_seconds(_IMPORT_TIMING_RE, "Import took: 1.2500 seconds", "import"),
            1.25,
        )
        # A str pattern with two capturing groups must name its
        # verdict, not leak TypeError from float(tuple).
        with self.assertRaises(AssertionError):
            _timing_seconds(
                r"Import took: ([0-9]+) ([0-9]+) seconds",
                "Import took: 1 2 seconds",
                "import",
            )


class TestBenchmarkModeLine(unittest.TestCase):
    """bench mode line names the flags that change what a figure means."""

    def test_line_names_interpreter_flags(self):
        line = benchmark_mode_line()
        self.assertTrue(line.startswith("resembl bench: python "), line)
        flags = sys.flags
        self.assertIn(f"optimize={flags.optimize}", line)
        self.assertIn(f"dev_mode={flags.dev_mode}", line)
        self.assertIn(f"debug={flags.debug}", line)
        # The shipped ISA level rides the same line: numpy batch lanes
        # dispatch at runtime, so a figure on AVX-512 must not read as
        # the shipped level (undeclared: no -march/target flag in tree).
        import platform as _platform

        self.assertIn(f"arch {_platform.machine()}", line)
        self.assertIn("numpy SIMD runtime ", line)
        self.assertIn("shipped ISA level undeclared", line)
        self.assertIn("numpy wheel dispatch is runtime", line)

    def test_pinned_clock_is_named(self):
        # patch.dict restores the prior value (or absence) atomically
        # with respect to this thread's set/read pair; a hand-rolled
        # set/restore across a bare environ left the pinned value
        # visible to any concurrent reader if the assertion raised.
        with unittest.mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-01-01T00:00:00+00:00"}):
            self.assertIn("RESEMBL_NOW pinned", benchmark_mode_line())


class TestBenchmarkScript(unittest.TestCase):
    """Tests for the benchmark.py script."""

    def test_benchmark_script_runs_and_leaves_existing_files_alone(self):
        """The run works in its own directory: the repository's data/ and the
        exported user database are untouched (the README's generate_data example
        writes data/).

        The data directory is this test's own temporary directory, not
        the repository's ``data/``: a fixed shared path raced any
        concurrent run (the second run's ``makedirs``/file write/remove
        and ``rmdir`` cleanup interleaved with the first's, so one run
        could delete the other's fixture or fail on a vanished
        directory) and could delete a real user ``data/`` if a run was
        interrupted between creating the keeper file and registering
        its cleanup. The benchmark script itself works in its own
        temporary directory (see ``benchmarks/benchmark.py``), so the
        property under test — a pre-existing file survives the run —
        is proved against a keeper file no other run touches.
        """
        data_dir = tempfile.mkdtemp(prefix="resembl-benchmark-data-")
        self.addCleanup(shutil.rmtree, data_dir, ignore_errors=True)
        kept_file = os.path.join(data_dir, "kept-by-test-benchmark.asm")
        with open(kept_file, "w", encoding="utf-8") as handle:
            handle.write("ret\n")
        with tempfile.TemporaryDirectory() as decoy_dir:
            decoy = os.path.join(decoy_dir, "user.db")
            env = os.environ.copy()
            env["PYTHONPATH"] = REPO_ROOT
            env["RESEMBL_DATABASE_URL"] = f"sqlite:///{decoy}"
            result = subprocess.run(
                [sys.executable, BENCHMARK_SCRIPT],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env=env,
                cwd=REPO_ROOT,
                timeout=300,
            )
            decoy_written = os.path.exists(decoy)

        self.assertEqual(result.returncode, 0, f"Benchmark script failed: {result.stderr}")
        # Figures carry their interpreter mode beside them: a timing
        # from -O, dev mode, a debug build or a free-threaded run must
        # not read as the plain interpreter's.
        self.assertIn("resembl bench: python ", result.stdout)
        self.assertIn("optimize=", result.stdout)
        # The printed mode line names the ISA level beside the figures:
        # arch, runtime-dispatched numpy SIMD extensions, and the
        # undeclared shipped level -- a bare prefix check let a line
        # with no level naming pass beside timed figures.
        mode_lines = [
            text for text in result.stdout.splitlines() if text.startswith("resembl bench: ")
        ]
        self.assertEqual(len(mode_lines), 1, result.stdout)
        self.assertIn("arch ", mode_lines[0])
        self.assertIn("numpy SIMD runtime ", mode_lines[0])
        self.assertIn("shipped ISA level undeclared", mode_lines[0])
        self.assertIn("numpy wheel dispatch is runtime", mode_lines[0])
        self.assertIn("Workload: 1000 files; backend sqlite; seed 0", result.stdout)
        self.assertIn("--- Benchmarking 'import'", result.stdout)
        self.assertIn("--- Benchmarking 'find' (cold:", result.stdout)
        # Single samples are named as deciding nothing alone: a bare
        # figure read beside another run's would pass load noise for a
        # regression (or its absence) with no spread to tell them apart.
        self.assertIn("single sample; no spread, decides nothing alone", result.stdout)
        self.assertIn("Cleanup complete", result.stdout)
        # Both figures must be present and positive, and the 1000-file
        # workload must actually have been generated: a script that
        # prints headings over an empty workload is not a measurement.
        _timing_seconds(_IMPORT_TIMING_RE, result.stdout, "import")
        _timing_seconds(_FIND_TIMING_RE, result.stdout, "find")
        self.assertIn("Successfully generated 1000", result.stdout)
        self.assertTrue(os.path.exists(kept_file), "The run deleted the pre-existing file.")
        self.assertFalse(os.path.exists(os.path.join(REPO_ROOT, "benchmark.db")))
        self.assertFalse(decoy_written, "The run wrote to RESEMBL_DATABASE_URL.")


class TestBenchmarkScaleScript(unittest.TestCase):
    """``benchmarks/benchmark_scale.py`` at a few files."""

    def test_a_foreign_serve_is_not_timed_as_the_cli_find(self):
        """A serve already running for the same database must not be timed.

        ``resembl find`` delegates to any reachable ``serve`` advertising
        the same db_url in the cache dir it inherits, so a developer's
        serve for the (default-named) scale database would otherwise
        answer the benchmark's cold/warm CLI finds from its warm
        in-memory index: fast figures under the in-process headings,
        over work the timed process never did. The scale script must
        time its finds in a fresh cache dir holding no port file, so
        the planted sentinel below (a perfect self-match for any
        query, counting every hit) sees zero requests while the run
        still prints real in-process figures.
        """
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        from resembl.paths import server_port_path

        hits: list[str] = []

        class Sentinel(BaseHTTPRequestHandler):
            """Perfect self-match for any query; records every request."""

            def log_message(
                self,
                format,  # noqa: A002  # stdlib signature; keep test output clean
                *args,
            ):
                pass

            def do_GET(self):
                hits.append(self.path)
                body = json.dumps({"generation": 1}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                hits.append(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                request = json.loads(self.rfile.read(length) or b"{}")
                match = re.search(r"generated_func_\d+", str(request.get("query", "")))
                stem = match.group(0) if match else "generated_func_0000"
                payload = {
                    "lsh_candidates": 1,
                    "matches": [{"checksum": "sentinel", "names": [stem], "score": 100.0}],
                }
                body = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Sentinel)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        with tempfile.TemporaryDirectory() as work:
            scale_db = os.path.join(work, "scale.db")
            db_url = f"sqlite:///{scale_db}"
            inherited_cache = os.path.join(work, "inherited-cache")
            os.makedirs(inherited_cache)
            # Plant the advertisement a developer's serve for this
            # exact database would have published in the inherited dir.
            with open(server_port_path(db_url, inherited_cache), "w", encoding="utf-8") as handle:
                handle.write(f"{server.server_address[1]}\n")
            env = {
                **os.environ,
                "PYTHONPATH": REPO_ROOT,
                "RESEMBL_CACHE_DIR": inherited_cache,
            }
            result = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "benchmarks", "benchmark_scale.py"),
                    "--num-files",
                    "5",
                    "--data-dir",
                    os.path.join(work, "data"),
                    "--db",
                    scale_db,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env=env,
                cwd=REPO_ROOT,
                timeout=300,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            for pattern, label in _SCALE_TIMING_RES:
                _timing_seconds(pattern, result.stdout, label)
            self.assertEqual(
                hits,
                [],
                "the timed CLI finds delegated to the foreign serve instead "
                "of running the labelled in-process path",
            )

    def test_scale_run_leaves_the_exported_database_alone(self):
        with tempfile.TemporaryDirectory() as work:
            decoy = os.path.join(work, "user.db")
            env = {
                **os.environ,
                "PYTHONPATH": REPO_ROOT,
                "RESEMBL_DATABASE_URL": f"sqlite:///{decoy}",
                "RESEMBL_CACHE_DIR": os.path.join(work, "cache"),
            }
            result = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "benchmarks", "benchmark_scale.py"),
                    "--num-files",
                    "5",
                    "--data-dir",
                    os.path.join(work, "data"),
                    "--db",
                    os.path.join(work, "scale.db"),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env=env,
                cwd=REPO_ROOT,
                timeout=300,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("resembl bench: python ", result.stdout)
            self.assertIn(
                "Workload: 5 files; backend sqlite; seed 0; import jobs adaptive default",
                result.stdout,
            )
            self.assertIn("Done.", result.stdout)
            self.assertIn("ms amortized", result.stdout)
            # Every timed stage must print a positive figure over the
            # 5-file workload: a run over fewer cases than requested,
            # or a zero timing, is refused here instead of passing as
            # a scale result.
            for pattern, label in _SCALE_TIMING_RES:
                _timing_seconds(pattern, result.stdout, label)
            # Exactly one thin-client figure: zero means the timed loop
            # never ran, two means the output is not one run -- both
            # refused (see _timing_seconds).
            # ``avg_ms`` prints with ``%.1f``: a genuine sub-0.05ms amortized
            # figure rounds to ``0.0`` and is refused here exactly like a
            # dead path, which is the intent (no measurable work). Route
            # through ``_timing_seconds`` so the verdict also refuses
            # non-finite values: ``assertGreater(float(...), 0.0)`` passed
            # for ``inf`` (a 400-digit figure parses to ``inf``), and a
            # NaN were the pattern widened would fail only by accident
            # of comparison semantics.
            _timing_seconds(_THIN_CLIENT_RE, result.stdout, "thin-client warm find")
            # Per-unit list beside the mean: a reader must be able
            # to recompute the amortized figure and see any single
            # outlier / cache-hit run, not trust a stored aggregate.
            # Strict per-unit shape (``_PER_RUN_RE``), mirroring the
            # scale script's own ``%.1f`` list: the old
            # ``[0-9.]+``/``[0-9.,]+`` classes parsed ``1.2.3``-style
            # garbage as a real figure (``float`` raised here, not a
            # verdict), and ``nan``/``inf`` spellings were only refused
            # by the finite check below, not by the pattern.
            per_run = _PER_RUN_RE.search(result.stdout)
            self.assertIsNotNone(per_run, result.stdout)
            assert per_run is not None
            units = [float(part) for part in per_run.group(2).split(",")]
            self.assertEqual(len(units), 5, result.stdout)
            self.assertTrue(all(math.isfinite(u) and u > 0 for u in units), result.stdout)
            amortized = _timing_seconds(_THIN_CLIENT_RE, result.stdout, "thin-client")
            # Both figures print at %.1f: the printed mean rounds
            # within 0.05 and each printed unit within 0.05, so their
            # recomputed mean differs by at most 0.10 -- 0.06 failed
            # a genuine run at exactly 0.060000000000002274.
            self.assertAlmostEqual(sum(units) / len(units), amortized, delta=0.11)
            self.assertIn("Successfully generated 5", result.stdout)
            self.assertFalse(os.path.exists(decoy), "The run wrote to RESEMBL_DATABASE_URL.")

    def test_an_existing_data_dir_is_refused_not_replaced(self):
        with tempfile.TemporaryDirectory() as work:
            data_dir = os.path.join(work, "mine")
            os.mkdir(data_dir)
            kept = os.path.join(data_dir, "routine.asm")
            with open(kept, "w", encoding="utf-8") as handle:
                handle.write("ret\n")
            result = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "benchmarks", "benchmark_scale.py"),
                    "--num-files",
                    "5",
                    "--data-dir",
                    data_dir,
                    "--db",
                    os.path.join(work, "scale.db"),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env={**os.environ, "PYTHONPATH": REPO_ROOT},
                cwd=REPO_ROOT,
                timeout=300,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--data-dir", result.stderr)
            self.assertTrue(os.path.exists(kept))

    def test_a_failed_command_stops_the_run_instead_of_being_timed(self):
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "benchmarks", "benchmark_scale.py"),
                    "--num-files",
                    "5",
                    "--data-dir",
                    os.path.join(work, "data"),
                    "--db-url",
                    "nosuchdialect://nowhere/db",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env={**os.environ, "PYTHONPATH": REPO_ROOT},
                cwd=REPO_ROOT,
                timeout=60,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Import took", result.stdout)
        self.assertIn("'resembl --quiet import --force", result.stderr)

    def test_a_dead_serve_stops_the_run_instead_of_timing_the_client(self):
        """Planted fault for the thin-client measurement: serve dies at
        startup (a malformed ``RESEMBL_SERVE_TOKEN`` is refused before
        it publishes its port file), so every client run would fail
        fast. Old code averaged those failures into a warm-find figure
        and printed Done; the run must refuse before printing one.
        The fault is planted through the token, not the cache dir:
        the scale script times its CLI finds in a fresh cache dir of
        its own (see ``test_a_foreign_serve_is_not_timed_as_the_cli_find``),
        so an inherited bad cache dir no longer reaches its serve."""
        with tempfile.TemporaryDirectory() as work:
            env = {
                **os.environ,
                "PYTHONPATH": REPO_ROOT,
                "RESEMBL_SERVE_TOKEN": "weak",
            }
            result = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "benchmarks", "benchmark_scale.py"),
                    "--num-files",
                    "5",
                    "--data-dir",
                    os.path.join(work, "data"),
                    "--db",
                    os.path.join(work, "scale.db"),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                env=env,
                cwd=REPO_ROOT,
                timeout=300,
            )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("Thin-client warm find via serve", result.stdout)
        self.assertNotIn("Reindex took", result.stdout)

    def test_missing_advertisement_sidecar_is_not_held_on_fcntl(self):
        """A missing ``<port>.lock`` sidecar proves no publisher on fcntl.

        ``serve`` creates the sidecar with ``O_CREAT`` before flocking
        and publishing, so its absence means nobody holds it. The probe
        used to fall back to ``True`` (held/health decides) for every
        unopenable path, letting a foreign survivor's health answer
        pass as this child's before its own serve created the sidecar.
        On a platform without ``fcntl`` there is no such proof, so the
        probe keeps the health-decides fallback there.
        """
        import benchmarks.benchmark_scale as scale_mod

        with tempfile.TemporaryDirectory() as work:
            missing = os.path.join(work, "absent.lock")
            try:
                import fcntl  # noqa: F401  # pylint: disable=unused-import
            except ImportError:
                self.assertTrue(scale_mod._advertisement_held(missing))
            else:
                self.assertFalse(
                    scale_mod._advertisement_held(missing),
                    "missing sidecar must read as not held where fcntl proves it",
                )

    def test_a_foreign_healthy_serve_is_not_timed_as_ours(self):
        """Planted fault: a survivor ``serve`` for this database answers
        ``status: ok`` on the recycled port in a stale port file while
        the benchmark's own child dies on its double-serve refusal.
        Old code accepted any health-ok answer and timed the foreign
        server's finds as this run's thin-client figure. The probe must
        refuse a foreign publisher (pre-spawn port-file identity, no
        advertisement lock held by our child) and accept only our own
        freshly published serve."""
        import benchmarks.benchmark_scale as scale_mod

        # A foreign serve for this database: a real ``resembl serve``
        # process over a scratch database, healthy on its recycled port.
        with tempfile.TemporaryDirectory() as work:
            cache_dir = os.path.join(work, "cache")
            os.mkdir(cache_dir)
            db_url = f"sqlite:///{os.path.join(work, 'foreign.db')}"
            env = {
                **os.environ,
                "PYTHONPATH": REPO_ROOT,
                "RESEMBL_CACHE_DIR": cache_dir,
                "RESEMBL_DATABASE_URL": db_url,
                "DATABASE_URL": db_url,
            }
            foreign = subprocess.Popen(
                [sys.executable, "-m", "resembl.cli", "--quiet", "serve"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **serve_stop_flags(),
            )
            try:
                import time as _time

                from resembl.paths import server_port_path

                port_file = server_port_path(db_url, cache_dir)
                deadline = _time.monotonic() + 60
                advertised = None
                while _time.monotonic() < deadline:
                    try:
                        with open(port_file, encoding="utf-8") as handle:
                            advertised = int(handle.read().strip())
                    except OSError, ValueError:
                        advertised = None
                    if advertised and scale_mod._serve_health_ok(advertised):
                        break
                    _time.sleep(0.2)
                self.assertIsNotNone(advertised, "foreign serve never became healthy")
                assert advertised is not None
                stale = os.stat(port_file)
                stale_identity = (stale.st_dev, stale.st_ino)
                # A just-spawned-but-dead child (double-serve refusal):
                # health-ok is a foreign answer, never ours.
                self.assertFalse(
                    scale_mod._serve_health_ok(
                        advertised,
                        child_pid=os.getpid(),
                        port_file=port_file,
                        pre_spawn_port_file=stale_identity,
                    ),
                    "a foreign publisher's port file (pre-spawn identity) "
                    "must not pass as this run's serve",
                )
                # Our own publisher replaces the port file by rename:
                # a new inode with the lock held accepts.
                _tmp = port_file + ".tmp"
                with open(_tmp, "w", encoding="utf-8") as handle:
                    handle.write(str(advertised))
                os.replace(_tmp, port_file)
                self.assertTrue(
                    scale_mod._serve_health_ok(
                        advertised,
                        child_pid=os.getpid(),
                        port_file=port_file,
                        pre_spawn_port_file=stale_identity,
                    ),
                    "our own freshly published serve must pass",
                )
            finally:
                process_stop(foreign)
                try:
                    foreign.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    foreign.kill()
                    foreign.wait(timeout=5)


class TestLockProbeTimeoutNaming(unittest.TestCase):
    """A huge-int timeout refusal names the value without spelling it.

    ``{timeout!r}`` on an int past CPython's 4300-digit conversion
    limit raised a bare ``ValueError`` about
    ``set_int_max_str_digits`` instead of the ``AssertionError``
    verdict every other invalid budget gets: the message formatting
    itself crashed before the refusal could name the caller bug.
    """

    def test_huge_negative_timeout_is_named(self):
        from tests.lock_probe import _valid_timeout

        with self.assertRaisesRegex(AssertionError, "timeout must be non-negative"):
            _valid_timeout(-(10**5000))
        # Ordinary values keep their exact spelling, and a huge
        # positive budget still caps instead of refusing.
        with self.assertRaisesRegex(AssertionError, "got -1$"):
            _valid_timeout(-1)
        self.assertEqual(_valid_timeout(10**5000), 86_400.0)

    def test_huge_positive_threads_verdict_is_named(self):
        """A huge positive ``threads`` count names itself in the verdict.

        ``ReachedLock(..., threads=10**5000)`` is a valid positive int,
        so the constructor accepts it; ``require_all_reached`` then
        spelled it into its failure message with ``{self._threads}``,
        past CPython's 4300-digit conversion limit, raising a bare
        ``ValueError`` instead of the ``AssertionError`` verdict --
        the spelling crash the negative-huge refusal already names.
        """
        from tests.lock_probe import ReachedLock

        probe = ReachedLock(threading.Lock(), threads=10**5000)
        with self.assertRaisesRegex(AssertionError, "expected <16610-bit int>"):
            probe.require_all_reached(timeout=0.01)


class TestAdvertisementProbeFailClosed(unittest.TestCase):
    """An unopenable sidecar must not read as held on an fcntl platform.

    Planted fault: a directory at the ``<port>.lock`` path makes
    ``os.open(..., O_RDWR)`` fail with ``IsADirectoryError``. The probe
    used to return ``True`` (held, health decides) for every non-ENOENT
    open failure, so a foreign survivor's health answer passed as this
    child's behind it. On fcntl the probe decides, so it fails closed
    (``False``: keep polling, refuse the run); without fcntl there is
    no proof, health decides, and the fallback is named once.
    """

    def test_unopenable_sidecar_is_not_held_on_fcntl(self):
        import benchmarks.benchmark_scale as scale_mod

        try:
            import fcntl  # noqa: F401  # pylint: disable=unused-import
        except ImportError:
            self.skipTest("no fcntl on this platform; probe cannot decide")
        with tempfile.TemporaryDirectory() as work:
            # A directory where the sidecar file belongs.
            self.assertFalse(
                scale_mod._advertisement_held(work),
                "unopenable sidecar must read as not held where fcntl proves it",
            )

    def test_unopenable_sidecar_fallback_is_named_without_fcntl(self):
        """Without fcntl the fallback prints that it decides nothing, once.

        Simulated by clearing the module's ``fcntl`` binding (``None`` is
        the no-fcntl marker resolved at import): the missing-sidecar
        probe then falls back to health-decides, and the stderr note
        must name that undecided state exactly once however often the
        poll loop re-probes.
        """
        import io as _io

        import benchmarks.benchmark_scale as scale_mod

        saved = scale_mod._advertisement_probe_noted
        saved_fcntl = scale_mod.fcntl
        scale_mod._advertisement_probe_noted = False
        scale_mod.fcntl = None

        try:
            with unittest.mock.patch("sys.stderr", new=_io.StringIO()) as err:
                with tempfile.TemporaryDirectory() as work:
                    missing = os.path.join(work, "absent.lock")
                    self.assertTrue(scale_mod._advertisement_held(missing))
                    self.assertTrue(scale_mod._advertisement_held(missing))
                noted = err.getvalue()
            self.assertEqual(noted.count("decides nothing on that proof"), 1, noted)
        finally:
            scale_mod._advertisement_probe_noted = saved
            scale_mod.fcntl = saved_fcntl


if __name__ == "__main__":
    unittest.main()
