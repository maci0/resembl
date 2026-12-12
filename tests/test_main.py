"""Tests for the __main__ module."""

# pylint: disable=protected-access  # the flush-straddle test drives the
# CLI in-process through ``resembl.cli``'s session helpers, like
# ``tests/test_cli.py``'s ``BaseCLITest.run_command``.

import inspect
import json
import os
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable, Collection
from concurrent.futures import FIRST_COMPLETED, Future
from contextvars import Context
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from resembl import cli, database

REPO_ROOT = Path(__file__).resolve().parent.parent

#: The Typer app for the in-process CLI drives below; typer's CliRunner
#: builds the Click command per drive and carries no per-run state.
_CLI_COMMAND = cli.app

#: Source of ``cli.import_cmd`` read once for the whole session: two
#: tests pin substrings of it (pool wiring, flush-chunk boundary), and
#: ``inspect.getsource`` re-reads/re-parses the module file per call.
_IMPORT_CMD_SOURCE = inspect.getsource(cli.import_cmd)


class _ReversedCompletionPool:
    """Holds work pending; ``wait_latest`` finishes the newest first.

    ``submit`` only records; the patched ``wait`` runs the real worker
    for the latest pending future on every call, exactly as the
    window-refill fake in ``tests/test_cli_extended.py`` does.
    """

    def __init__(self) -> None:
        self.pending: list[
            tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]]
        ] = []
        # Future -> pending slot, maintained at submit: ``wait`` judges
        # only the in-flight window, so it indexes its entries here in
        # O(window) instead of rescanning the ever-growing ``pending``
        # list (and re-deriving a set of it) on every call.
        self.by_future: dict[
            Future, tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]]
        ] = {}
        # Future -> its index in ``pending`` (submission order), so the
        # newest waited future is a max over the window, not a rescan.
        self.slot_of: dict[Future, int] = {}
        self.submitted: list[tuple[str, int, int]] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def submit(self, fn, arg):
        future: Future = Future()
        entry = (future, fn, arg)
        self.slot_of[future] = len(self.pending)
        self.pending.append(entry)
        self.by_future[future] = entry
        self.submitted.append(arg)
        return future


def _reversed_completion_wait(
    test: unittest.TestCase,
    pools: list[_ReversedCompletionPool],
    finished: list[str],
    futures: Collection[Future],
    return_when: str,
):
    """Finish the newest in-flight future first; record its file stem.

    ``pending`` never shrinks, but ``by_future`` indexes every entry at
    submit, so this judges only the in-flight ``futures`` window --
    O(window) dict lookups with a single ``done()`` per future, instead
    of rescanning the submissions so far (O(n^2) over a 10k-file
    corpus) and re-asking ``done()`` three times per entry.  The
    newest future is the last-submitted one still unfinished: the
    greatest ``pending`` slot among ``futures``, read off the pool's
    submission order rather than a second scan.  Production submits
    before it waits, so every waited future has a slot here.
    """
    test.assertEqual(return_when, FIRST_COMPLETED)
    test.assertEqual(len(pools), 1)
    pool = pools[0]
    by_future = pool.by_future
    slot_of = pool.slot_of
    done: set[Future] = set()
    not_done: set[Future] = set()
    latest: tuple[Future, Callable[[tuple[str, int, int]], object], tuple[str, int, int]] | None = (
        None
    )
    latest_slot = -1
    for future in futures:
        entry = by_future[future]
        if future.done():
            done.add(future)
        else:
            not_done.add(future)
            slot = slot_of[future]
            if slot > latest_slot:
                latest_slot = slot
                latest = entry
    assert latest is not None
    future, fn, arg = latest
    future.set_result(fn(arg))
    finished.append(os.path.basename(arg[0]))
    done.add(future)
    not_done.discard(future)
    return done, not_done


class TestMain(unittest.TestCase):
    """Tests for the main entry point."""

    @patch("resembl.cli.main")
    def test_main_entry_point(self, mock_main):
        """Running the module calls ``cli.main`` exactly once, regardless of argv.

        The regression this pins: ``__main__`` must not swallow ``SystemExit``
        from typer or re-dispatch — it is a one-line ``main()`` call, so the
        mock must see exactly one invocation and the module must propagate
        whatever ``main`` raises (e.g. ``SystemExit`` from ``--help``).
        """
        with patch("sys.argv", ["resembl", "stats"]):
            runpy.run_module("resembl", run_name="__main__")
        mock_main.assert_called_once_with()

    @patch("resembl.cli.main")
    def test_main_propagates_system_exit(self, mock_main):
        """``SystemExit`` from ``main()`` is not swallowed by ``__main__``."""
        mock_main.side_effect = SystemExit(2)
        with patch("sys.argv", ["resembl", "--help"]):
            with self.assertRaises(SystemExit) as ctx:
                runpy.run_module("resembl", run_name="__main__")
        self.assertEqual(ctx.exception.code, 2)
        mock_main.assert_called_once_with()


class TestParallelImportMatchesSequential(unittest.TestCase):
    """A real process pool writes rows in submission order, like ``--jobs 0``.

    The documented replay contract is that parallel import consumes pool
    results in submission order, never completion order, so replaying the
    same file list reproduces the same database (row order drives later
    score ties).  The fake-pool test in ``tests/test_cli_extended.py`` pins
    the consumer logic with reversed completions; this test drives the
    real ``spawn`` pool end to end and compares every stored row (names in
    insertion order plus checksum) byte-for-byte against a sequential
    import of the same files.  Files grow in size down the list so workers
    can finish out of order; the import runs twice to shake scheduling.
    """

    def _rows(self, db_path: str) -> list[tuple[tuple[str, ...], str]]:
        con = sqlite3.connect(db_path)
        try:
            rows = con.execute("SELECT names, checksum FROM snippet ORDER BY rowid").fetchall()
        finally:
            con.close()
        return [(tuple(json.loads(names)), checksum) for names, checksum in rows]

    def test_parallel_import_matches_sequential_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            for i in range(12):
                body = f"MOV EAX, {i}\n" + ("NOP\n" * (i * 37)) + "RET\n"
                (src / f"s{i:02d}.asm").write_text(body, encoding="utf-8")

            witness_log = Path(tmp) / "witness.log"

            def import_with(
                jobs: int, db_name: str, *, parallel: bool = False
            ) -> list[tuple[tuple[str, ...], str]]:
                db_path = os.path.join(tmp, db_name)
                env = {
                    **os.environ,
                    "PYTHONPATH": str(REPO_ROOT),
                    "DATABASE_URL": f"sqlite:///{db_path}",
                    "RESEMBL_CONFIG_DIR": os.path.join(tmp, "cfg"),
                    "RESEMBL_CACHE_DIR": os.path.join(tmp, "cache"),
                }
                if parallel:
                    # Fresh witness per run: this helper runs twice
                    # against one log (attempt 0 and 1 below), and a
                    # worker line left by attempt 0 would satisfy the
                    # pool proof for a fallback attempt 1 that started
                    # no worker -- the check-then-act verdict must judge
                    # only lines this run appended.
                    witness_log.unlink(missing_ok=True)
                    # Positive pool proof, same sitecustomize witness as
                    # the band-edge sibling: the stderr refusal below is
                    # only negative evidence (a fallback under a
                    # suppressed log level leaves stderr clean and
                    # compares sequential code with itself). The witness
                    # appends ``pid ppid`` per interpreter start; the
                    # verdict below asserts a worker line (parented by
                    # the CLI child, not by this test).
                    site_dir = Path(tmp) / "witness_site"
                    site_dir.mkdir(exist_ok=True)
                    (site_dir / "sitecustomize.py").write_text(
                        "import os\n"
                        "_witness_path = os.environ.get('RESEMBL_BAND_WITNESS')\n"
                        "if _witness_path:\n"
                        "    try:\n"
                        "        _fh = open(_witness_path, 'a')\n"
                        "        _fh.write(str(os.getpid()) + ' ' + str(os.getppid()) + chr(10))\n"
                        "        _fh.close()\n"
                        "    except OSError:\n"
                        "        pass\n",
                        encoding="utf-8",
                    )
                    env["PYTHONPATH"] = f"{site_dir}{os.pathsep}{REPO_ROOT}"
                    env["RESEMBL_BAND_WITNESS"] = str(witness_log)
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "resembl.cli",
                        "--format",
                        "json",
                        "import",
                        "--force",
                        "--jobs",
                        str(jobs),
                        str(src),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    env=env,
                    cwd=tmp,
                    check=False,
                    timeout=180,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                # A pool failure falls back to in-process preparation
                # (``Parallel import preparation failed ... falling back``,
                # exit 0, identical rows), so row equality alone cannot
                # prove the pool ran -- it would compare sequential code
                # with itself. Refuse a parallel run whose stderr names
                # the fallback.
                if parallel:
                    self.assertNotIn(
                        "falling back to in-process preparation",
                        result.stderr,
                        "parallel import fell back to sequential; pool verdict is void",
                    )
                    self.assertNotIn("Parallel import preparation failed", result.stderr)
                    # Positive proof alongside the negative stderr
                    # refusal: a worker interpreter must have started
                    # under the CLI child (see the env witness above).
                    self.assertTrue(
                        witness_log.exists(),
                        "pool witness missing: no interpreter recorded a start, so no worker ran",
                    )
                    worker_pid = str(os.getpid())
                    worker_pids = {
                        pid
                        for line in witness_log.read_text(encoding="utf-8").splitlines()
                        for fields in [line.split()]
                        if len(fields) == 2
                        for pid, ppid in [fields]
                        if ppid != worker_pid
                    }
                    self.assertTrue(
                        worker_pids,
                        "pool witness names no worker interpreter (every start is "
                        "parented by this test): the pool never ran a band",
                    )
                payload = json.loads(result.stdout)
                self.assertEqual(payload["num_imported"], 12)
                # Fewer result lines than cases is a refused run, not a
                # pass: every file must have produced exactly one row.
                rows = self._rows(db_path)
                self.assertEqual(len(rows), 12, f"expected 12 rows, got {len(rows)}")
                return rows

            sequential = import_with(0, "seq.db")
            expected_names = [(f"s{i:02d}",) for i in range(12)]
            self.assertEqual([names for names, _ in sequential], expected_names)
            self.assertEqual(len(sequential), 12)
            # A runner that denies POSIX semaphores cannot spawn the
            # pool at all (the CLI then falls back and rows still match,
            # which is exactly the silent pass this test must refuse).
            # Probe the capability the child needs: where it is shown
            # missing, skip loudly; where it is present, a fallback is a
            # failure, asserted in ``import_with``.
            import multiprocessing

            try:
                with multiprocessing.get_context("spawn").Lock():
                    pass
            except OSError as exc:
                self.skipTest(f"spawn semaphore unavailable on this runner: {exc!r}")
            for attempt in range(2):
                with self.subTest(attempt=attempt):
                    self.assertEqual(import_with(4, f"par{attempt}.db", parallel=True), sequential)


class TestParallelImportBandEdges(unittest.TestCase):
    """Banded output equals one-thread output at the pool's band edges.

    The sibling test drives one shape (12 files, ``--jobs 4``).  Two
    shapes the replay contract still owns are not covered there, and
    the fake-pool tests in ``tests/test_cli_extended.py`` cover them
    only against a stand-in executor:

    - 21 files at ``--jobs 4`` cross the in-flight window
      (``max(jobs * 4, 16)``): a refill that skipped a file, submitted
      one twice, or let a late completion overtake an earlier slot
      corrupts row order while the 12-file shape passes untouched.
    - 3 files at ``--jobs 8`` is fewer items than bands: no band may
      drop or duplicate a row when most workers get no job at all.

    Both compare every stored row (names in insertion order, code and
    MinHash bytes) against the one-thread ``--jobs 0`` import of the
    same files, and refuse a parallel run whose stderr names the
    sequential fallback -- else the comparison is the one-thread code
    against itself and proves nothing about the bands.
    """

    def _rows(self, db_path: str) -> list[tuple[tuple[str, ...], str, bytes]]:
        con = sqlite3.connect(db_path)
        try:
            rows = con.execute("SELECT names, code, minhash FROM snippet ORDER BY rowid").fetchall()
        finally:
            con.close()
        return [(tuple(json.loads(names)), code, blob) for names, code, blob in rows]

    def _import_with(
        self,
        tmp: str,
        src: Path,
        jobs: int,
        db_name: str,
        *,
        parallel: bool = False,
        witness_log: Path | None = None,
    ) -> list[tuple[tuple[str, ...], str, bytes]]:
        db_path = os.path.join(tmp, db_name)
        env = {
            **os.environ,
            "PYTHONPATH": str(REPO_ROOT),
            "DATABASE_URL": f"sqlite:///{db_path}",
            "RESEMBL_CONFIG_DIR": os.path.join(tmp, "cfg"),
            "RESEMBL_CACHE_DIR": os.path.join(tmp, "cache"),
        }
        if witness_log is not None:
            # Positive pool proof for parallel runs (the stderr refusal
            # below is only negative evidence: a pool that started, did
            # one file, and died without logging the fallback line
            # would pass it). A ``sitecustomize`` module on the child's
            # PYTHONPATH appends ``pid ppid`` for every interpreter the
            # child starts -- the CLI process (parented by this test)
            # and, on the parallel path, each spawn worker (parented
            # by the CLI process). The caller asserts a worker line.
            site_dir = Path(tmp) / "band_witness_site"
            site_dir.mkdir()
            (site_dir / "sitecustomize.py").write_text(
                "import os\n"
                "_witness_path = os.environ.get('RESEMBL_BAND_WITNESS')\n"
                "if _witness_path:\n"
                "    try:\n"
                "        _fh = open(_witness_path, 'a')\n"
                "        _fh.write(str(os.getpid()) + ' ' + str(os.getppid()) + chr(10))\n"
                "        _fh.close()\n"
                "    except OSError:\n"
                "        pass\n",
                encoding="utf-8",
            )
            env["PYTHONPATH"] = f"{site_dir}{os.pathsep}{REPO_ROOT}"
            env["RESEMBL_BAND_WITNESS"] = str(witness_log)
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "resembl.cli",
                "--format",
                "json",
                "import",
                "--force",
                "--jobs",
                str(jobs),
                str(src),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=tmp,
            check=False,
            timeout=180,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        if parallel:
            self.assertNotIn(
                "falling back to in-process preparation",
                result.stderr,
                "parallel import fell back to sequential; pool verdict is void",
            )
            self.assertNotIn("Parallel import preparation failed", result.stderr)
            self._assert_pool_ran(witness_log)
        file_count = sum(1 for _ in src.glob("*.asm"))
        self.assertEqual(json.loads(result.stdout)["num_imported"], file_count)
        rows = self._rows(db_path)
        self.assertEqual(len(rows), file_count)
        return rows

    def _assert_pool_ran(self, witness_log: Path | None) -> None:
        """Refuse a parallel verdict whose pool never ran a worker.

        The witness lines are ``pid ppid`` per interpreter start: the
        CLI subprocess is parented by this test process, a spawn
        worker is parented by the CLI subprocess. At least one line
        whose parent is not this test process proves a worker
        interpreter actually started -- without it the band-edge
        compare could be the one-thread code measured against
        itself through a fallback that logged nothing.
        """
        self.assertIsNotNone(witness_log, "parallel band-edge run carries no pool witness")
        assert witness_log is not None
        self.assertTrue(
            witness_log.exists(),
            f"pool witness missing at {witness_log}: no interpreter "
            "recorded a start, so no worker ran",
        )
        worker_pid = str(os.getpid())
        worker_pids = {
            pid
            for line in witness_log.read_text(encoding="utf-8").splitlines()
            for fields in [line.split()]
            if len(fields) == 2
            for pid, ppid in [fields]
            if ppid != worker_pid
        }
        self.assertTrue(
            worker_pids,
            "pool witness names no worker interpreter (every start is "
            "parented by this test): the pool never ran a band",
        )

    def test_parallel_import_matches_sequential_at_band_edges(self) -> None:
        import multiprocessing

        try:
            with multiprocessing.get_context("spawn").Lock():
                pass
        except OSError as exc:
            self.skipTest(f"spawn semaphore unavailable on this runner: {exc!r}")
        judged = 0
        for file_count, jobs in ((21, 4), (3, 8)):
            judged += 1
            with (
                self.subTest(file_count=file_count, jobs=jobs),
                tempfile.TemporaryDirectory() as tmp,
            ):
                src = Path(tmp) / "src"
                src.mkdir()
                for i in range(file_count):
                    (src / f"s{i:02d}.asm").write_text(
                        f"MOV EAX, {i}\nNOP\nRET\n", encoding="utf-8"
                    )
                witness_log = Path(tmp) / "band_witness.log"
                sequential = self._import_with(tmp, src, 0, "seq.db")
                self.assertEqual(
                    [names for names, _code, _blob in sequential],
                    [(f"s{i:02d}",) for i in range(file_count)],
                )
                parallel = self._import_with(
                    tmp, src, jobs, "par.db", parallel=True, witness_log=witness_log
                )
                self.assertEqual(parallel, sequential)
        self.assertEqual(judged, 2, f"judged {judged} band-edge shapes, want 2")


class TestParallelImportRejectedFilesKeepOrder(unittest.TestCase):
    """Banded import applies ``None`` prepares in submission order too.

    Every pooled-import shape above stores only successful prepares,
    so a consumer that counted a rejected (empty ``None``) result as a
    window slot still awaiting its row -- or dropped the counter
    increment when the ready prefix advanced past it -- would pass
    them all while misreporting ``skipped`` (and, on a refill fault,
    starving the window behind the rejected slot).  Files are
    interleaved good / empty / non-UTF-8 so a rejected slot sits at
    the head, middle and tail of the submission order and at the
    head of a refill window; completions arrive newest-first on
    every ``wait`` (the deterministic fake of the sibling tests), so
    a reject that completes early must still be consumed only in
    submission order.  The pooled database must equal the
    one-thread ``--jobs 0`` bytes (names, code, MinHash) and both runs
    must report the same ``skipped`` count, and the fake records
    every submission exactly once -- a sequential fallback leaves
    the recording empty and compares the one-thread code with
    itself.  Runs on every runner via the fake pool: no ``spawn``
    semaphore is needed, and no real pool is refused first, because
    the rejected-slot consumption is production loop logic either
    way (the real-pool shapes above cover the spawn itself).
    """

    def test_parallel_import_rejected_files_match_sequential(self) -> None:
        from sqlalchemy.orm import Session as _OrmSession
        from sqlmodel import Session as _Session
        from sqlmodel import create_engine as _create_engine
        from sqlmodel import text as _text

        # Sorted file order is the submission order: s00 good, s01
        # empty (prepare -> None), s02 good, s03 non-UTF-8 bytes
        # (read -> None), s04 good, s05 empty.  ``num_imported`` counts
        # added rows (3), ``skipped`` counts the three rejects.
        shapes: list[tuple[str, bytes]] = [
            ("s00.asm", b"MOV EAX, 0\nNOP\nRET\n"),
            ("s01.asm", b""),
            ("s02.asm", b"MOV EAX, 2\nNOP\nRET\n"),
            ("s03.asm", b"MOV EAX, \xff\xfe\nRET\n"),
            ("s04.asm", b"MOV EAX, 4\nNOP\nRET\n"),
            ("s05.asm", b""),
        ]

        pools: list[_ReversedCompletionPool] = []
        finished: list[str] = []

        def make_pool(*_args: object, **_kwargs: object) -> _ReversedCompletionPool:
            pool = _ReversedCompletionPool()
            pools.append(pool)
            return pool

        def wait_latest(
            futures: Collection[Future], return_when: str
        ) -> tuple[set[Future], set[Future]]:
            return _reversed_completion_wait(self, pools, finished, futures, return_when)

        def snapshot(db_path: str) -> list[tuple[tuple[str, ...], str, bytes]]:
            engine = _create_engine(f"sqlite:///{db_path}")
            try:
                with _Session(engine) as session:
                    rows = _OrmSession.execute(
                        session,
                        _text("SELECT names, code, minhash FROM snippet ORDER BY rowid"),
                    ).all()
            finally:
                engine.dispose()
            return [(tuple(json.loads(r[0])), r[1], bytes(r[2])) for r in rows]

        def run_import(db_path: str, jobs: int, *, parallel: bool, src_dir: Path) -> dict:
            env = {"DATABASE_URL": f"sqlite:///{db_path}"}
            args = [
                "--format",
                "json",
                "import",
                "--force",
                "--jobs",
                str(jobs),
                str(src_dir),
            ]
            patches: list = [
                patch.object(database, "_engine", None),
                patch.object(cli, "state", cli.State()),
                patch.object(cli, "_active_session", None),
            ]
            if parallel:
                patches.extend(
                    [
                        patch.object(cli, "ProcessPoolExecutor", make_pool),
                        patch.object(cli, "wait", wait_latest),
                    ]
                )
            for patcher in patches:
                patcher.start()
            try:
                result = Context().run(
                    CliRunner().invoke,
                    _CLI_COMMAND,
                    args,
                    env=env,
                    catch_exceptions=False,
                )
            finally:
                cli._close_active_session()
                if database._engine is not None:
                    database._engine.dispose()
                for patcher in reversed(patches):
                    patcher.stop()
            self.assertEqual(result.exit_code, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["num_imported"], 3)
            # The ``None`` prepares are counted, not dropped: a pooled
            # consumer that skipped the reject increment on an
            # early-finishing slot reports fewer than three here.
            self.assertEqual(payload["skipped"], 3)
            return payload

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            for name, body in shapes:
                (src / name).write_bytes(body)

            # Pin that the pooled run really exchanges through the
            # production pool loop (submit / wait / consume), not
            # the in-process sequential prepare.
            self.assertIn("ProcessPoolExecutor", _IMPORT_CMD_SOURCE)

            seq_db = os.path.join(tmp, "seq.db")
            run_import(seq_db, 0, parallel=False, src_dir=src)
            expected = snapshot(seq_db)
            self.assertEqual(
                [names for names, _code, _blob in expected],
                [("s00",), ("s02",), ("s04",)],
            )

            par_db = os.path.join(tmp, "par.db")
            run_import(par_db, 4, parallel=True, src_dir=src)
            self.assertEqual(len(pools), 1)
            # Every job exactly once, in submission order, and the
            # completions really did arrive newest-first (else the
            # byte comparison never exercised out-of-order delivery
            # of the rejected slots).
            submitted_names = [os.path.basename(arg[0]) for arg in pools[0].submitted]
            self.assertEqual(submitted_names, [name for name, _body in shapes])
            self.assertEqual(len(finished), len(shapes))
            self.assertEqual(finished[0], "s05.asm")
            self.assertNotEqual(finished, sorted(finished))
            self.assertEqual(snapshot(par_db), expected)


class TestParallelImportAliasOrderAcrossFlush(unittest.TestCase):
    """Banded import keeps alias-merge order across the flush boundary.

    The band-edge shapes above give every file distinct content, so
    each prepare lands in its own row and only row order is at stake.
    Identical content under two names is the order-sensitive case the
    replay contract also owns: ``snippet_add_batch`` merges the second
    name onto the first row, so the merged ``names`` order is the
    submission order only if the parallel consumer applies results in
    submission order (never completion order) across a flush boundary.
    ``flush_prepared`` commits ``import_chunk_size`` rows mid-import, so
    the duplicate must sit astride that boundary: its first copy is in
    the first flushed chunk and its second copy is flushed later,
    forcing an alias merge against a committed row.  A consumer that
    applied the later copy first would record ``("second", "first")``
    and replaying the same file list would not reproduce the same
    database.

    The pool is the in-process fake the band-edge tests in
    ``tests/test_cli_extended.py`` use, extended to finish the latest
    pending future first on every ``wait``: completions arrive in
    reverse window order on every run (deterministic, unlike a real
    ``spawn`` pool whose scheduling only sometimes finishes out of
    order), while the production submit / bounded-window / refill /
    in-order-consume loop and the real ``_import_prepare_file`` worker
    run for every submission.  It records every submission, so the
    test cannot pass by falling back to sequential -- that would leave
    the recording empty and compare the one-thread code with itself.
    Runs on every runner via the fake pool: no ``spawn`` semaphore is
    needed, and no real pool is refused first, because the
    alias-merge consumption is production loop logic either way (the
    real-pool shapes cover the spawn itself).  Skipping where
    ``spawn`` exists inverted that: the gating runners, which have
    semaphores, never ran this verdict at all.
    """

    def test_parallel_import_alias_merge_matches_sequential(self) -> None:
        from sqlmodel import Session as _Session
        from sqlmodel import create_engine as _create_engine
        from sqlmodel import text as _text

        # ``import_chunk_size`` is a local of ``import_cmd`` (10_000),
        # so crossing one flush boundary needs that many prepared rows.
        # The duplicate pair straddles it: index 0 lands in the first
        # flushed chunk, its twin at index ``chunk_size`` in the second.
        chunk_size = 10_000
        # Not a small immediate: ``MOV EAX, 7`` normalizes identically to
        # the ``MOV EAX, i`` body at i=7, which would add a second
        # duplicate in the middle of the corpus and break the row-count
        # and name-order assertions below.
        duplicate_body = "MOV EAX, 700001\nNOP\nRET\n"
        # The twin's stored code differs (comment padding) while its
        # normalized tokens -- and therefore its checksum -- match the
        # first copy: ``snippet_add_batch`` aliases on checksum, so
        # both names land on the first row in submission order.
        padded_twin = duplicate_body + "; pad\n" * 64

        pools: list[_ReversedCompletionPool] = []
        finished: list[str] = []

        def make_pool(*_args: object, **_kwargs: object) -> _ReversedCompletionPool:
            pool = _ReversedCompletionPool()
            pools.append(pool)
            return pool

        def wait_latest(
            futures: Collection[Future], return_when: str
        ) -> tuple[set[Future], set[Future]]:
            return _reversed_completion_wait(self, pools, finished, futures, return_when)

        def snapshot(db_path: str) -> list[tuple[str, tuple[str, ...], str, bytes]]:
            from sqlalchemy.orm import Session as _OrmSession

            engine = _create_engine(f"sqlite:///{db_path}")
            try:
                with _Session(engine) as session:
                    rows = _OrmSession.execute(
                        session,
                        _text("SELECT checksum, names, code, minhash FROM snippet ORDER BY rowid"),
                    ).all()
            finally:
                engine.dispose()
            return [(r[0], tuple(json.loads(r[1])), r[2], bytes(r[3])) for r in rows]

        def run_import(db_path: str, jobs: int, *, parallel: bool) -> dict:
            env = {"DATABASE_URL": f"sqlite:///{db_path}"}
            args = [
                "--format",
                "json",
                "import",
                "--force",
                "--jobs",
                str(jobs),
                str(src),
            ]
            patches: list = [
                patch.object(database, "_engine", None),
                patch.object(cli, "state", cli.State()),
                patch.object(cli, "_active_session", None),
            ]
            if parallel:
                patches.extend(
                    [
                        patch.object(cli, "ProcessPoolExecutor", make_pool),
                        patch.object(cli, "wait", wait_latest),
                    ]
                )
            for patcher in patches:
                patcher.start()
            try:
                result = Context().run(
                    CliRunner().invoke,
                    _CLI_COMMAND,
                    args,
                    env=env,
                    catch_exceptions=False,
                )
            finally:
                cli._close_active_session()
                if database._engine is not None:
                    database._engine.dispose()
                for patcher in reversed(patches):
                    patcher.stop()
            self.assertEqual(result.exit_code, 0, result.stderr)
            result = subprocess.CompletedProcess(
                args, result.exit_code, result.stdout, result.stderr
            )
            payload = json.loads(result.stdout)
            # chunk_size + 1 files, one duplicated checksum: chunk_size
            # added rows and one aliased name.  A dropped or duplicated
            # submission moves at least one of the two counters.
            self.assertEqual(payload["num_imported"], chunk_size)
            self.assertEqual(payload["aliased"], 1)
            return payload

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            for i in range(chunk_size + 1):
                if i == 0:
                    body = duplicate_body
                elif i == chunk_size:
                    body = padded_twin
                else:
                    body = f"MOV EAX, {i}\nNOP\nRET\n"
                (src / f"s{i:05d}.asm").write_text(body, encoding="utf-8")

            # Pin the boundary the shape is built around: if the flush
            # chunk in ``import_cmd`` moves, this import stops
            # straddling it and neither run exercises a cross-flush
            # alias merge.
            self.assertIn(f"import_chunk_size = {chunk_size:_}", _IMPORT_CMD_SOURCE)

            seq_db = os.path.join(tmp, "seq.db")
            run_import(seq_db, 0, parallel=False)
            expected = snapshot(seq_db)
            self.assertEqual(len(expected), chunk_size)
            # The duplicate is the first row and carries both names in
            # file order; every other row is a singleton in file order.
            self.assertEqual(expected[0][1], ("s00000", f"s{chunk_size:05d}"))
            self.assertEqual(expected[0][2], duplicate_body)
            self.assertEqual(
                [names for _cs, names, _code, _blob in expected[1:]],
                [(f"s{i:05d}",) for i in range(1, chunk_size)],
            )

            par_db = os.path.join(tmp, "par.db")
            run_import(par_db, 4, parallel=True)
            self.assertEqual(len(pools), 1)
            # Every job exactly once, in submission order, and the
            # completions really did arrive newest-first (else the
            # comparison above never exercised out-of-order delivery).
            submitted_names = [os.path.basename(arg[0]) for arg in pools[0].submitted]
            self.assertEqual(submitted_names, [f"s{i:05d}.asm" for i in range(chunk_size + 1)])
            self.assertEqual(len(finished), chunk_size + 1)
            # The window holds ``max(jobs * 4, 16)`` futures and
            # ``wait_latest`` finishes the newest pending one first, so
            # the first completion is the newest of the initial fill
            # (s00015 at jobs=4) -- never s00000.  That is the delivery
            # disorder the in-order consumer must absorb; the alias
            # order asserted just below is what it protects.
            self.assertEqual(finished[0], "s00015.asm")
            self.assertNotEqual(finished, sorted(finished))
            self.assertEqual(snapshot(par_db), expected)


if __name__ == "__main__":
    unittest.main()
