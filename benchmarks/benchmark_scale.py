"""
A scaling benchmark for resembl.

Unlike ``benchmark.py`` (a quick smoke benchmark), this script is designed
for larger datasets and reports the metrics that matter at scale:

- Bulk ``import`` wall time (CLI, process-pool path).
- First ``find`` (cold index -> rebuild from the database).
- Subsequent ``find`` (warm index).
- ``reindex`` wall time.
- Database file size and stored-MinHash footprint.

Usage::

    uv run python benchmarks/benchmark_scale.py --num-files 5000

Optional flags:

    --data-dir DIR   New directory for generated files (default: ``scale_data``);
                     an existing one is refused, never replaced
    --db PATH        New SQLite database file (default: ``scale_benchmark.db``);
                     an existing one is refused
    --db-url URL     Full DATABASE_URL override (DuckDB, PostgreSQL, ...);
                     SQLite-only metrics are skipped for non-SQLite backends
    --jobs N         Worker processes for import (default: the import
                     command's adaptive count: one worker per ~100
                     files, capped at the CPUs this process may use)
    --keep           Do not clean up generated files / database afterwards
"""

import argparse
import errno
import json
import math as _math
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl
    fcntl = None  # type: ignore[assignment]

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX has no msvcrt
    msvcrt = None  # type: ignore[assignment]

# pylint: disable=consider-using-with  # a benchmark keeps a temp directory, a
# database file or a served child process open for the whole measurement

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from benchmarks.benchmark import (
    _CLI_ARGV_PREFIX,
    _named_number,
    benchmark_mode_line,
    corpus_digest,
    interpreter_mode_args,
    require_corpus_unchanged,
    require_find_work,
    require_imported_count,
    require_no_built_index,
    require_reindexed_count,
    run_command,
    run_json_command,
    run_timed_json_command,
)
from benchmarks.generate_data import generate_files
from resembl.paths import DB_URL_ENV_VARS

# Anchored to the repository root, not the working directory, as in
# benchmark.py: a cwd-relative PYTHONPATH makes the timed subprocess import
# whatever package the caller's directory happens to hold.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_NUM_FILES = 5000
DEFAULT_DATA_DIR = "scale_data"
DEFAULT_DB = "scale_benchmark.db"


def _lex_kth_generated_index(rank: int, num_files: int) -> int:
    """Return the index at position *rank* in lexicographic corpus-name order.

    Corpus names are ``generated_func_{i:04d}`` for ``i`` in
    ``range(num_files)``. Below 10000 the zero-padding makes that order
    numeric; at 10000+ padding overflows (``10000`` sorts by first
    digit, not by value), so the pick used to materialize and sort
    every name -- O(n) strings held only to read one element. This
    walks the implicit decimal trie of the formatted names, counting
    completions below *num_files* per prefix, and returns the
    *rank*-th index without building the list. Draw-for-draw it is
    the old pick: ``random.choice`` spends one ``_randbelow`` draw,
    the rank here, and mapping that rank through lexicographic order
    reproduces the ``sorted(...)`` pick exactly at every size.

    Both arguments are strict ints -- *num_files* >= 1 and
    ``0 <= rank < num_files`` -- refused by name otherwise, like
    ``_import_rate_files_per_second`` refuses its counts: without the
    check, ``rank=-1`` walked the trie with a negative budget and
    died in ``str()`` on a 4301-digit ``max_index`` (``num_files=0``),
    ``rank=2.0``/``True`` returned an index for a draw no
    ``randrange`` spends, and ``num_files=5.5`` truncated the corpus
    the rank ranges over.
    """
    # Name a huge int by bit length, never by its decimal spelling
    # (``_named_number``): past CPython's 4300-digit conversion limit
    # ``repr`` raises a bare ``ValueError`` about
    # ``sys.set_int_max_str_digits`` instead of this refusal.
    if isinstance(num_files, bool) or not isinstance(num_files, int) or num_files < 1:
        raise ValueError(f"num_files must be a positive int, got {_named_number(num_files)}")
    if isinstance(rank, bool) or not isinstance(rank, int) or not 0 <= rank < num_files:
        raise ValueError(
            f"rank must be an int in [0, {_named_number(num_files)}), got {_named_number(rank)}"
        )
    # A corpus past 4300 digits has no reachable spelling for the walk
    # below (``str``/``int`` conversions cap there, and the trie walk is
    # quadratic in the digit count): refuse it by name instead of dying
    # on CPython's conversion limit or grinding. No filesystem holds
    # 10**4300 files; ``argparse``'s ``int()`` refuses the CLI spelling
    # long before this direct-call guard matters.
    if num_files > 10**4300:
        raise ValueError(f"num_files must be at most 10**4300, got {_named_number(num_files)}")
    max_index = num_files - 1
    # Digit count and powers of ten by repeated multiplication, never
    # ``len(str(max_index))``: that conversion is exactly what the cap
    # above keeps the walk away from needing a spelling change for.
    # The prefix's numeric value is threaded through the walk instead
    # of re-parsing its spelling per level.
    powers_of_ten = [1]
    while powers_of_ten[-1] <= max_index:
        powers_of_ten.append(powers_of_ten[-1] * 10)
    max_len = max(4, len(powers_of_ten) - 1)
    while len(powers_of_ten) <= max_len:
        powers_of_ten.append(powers_of_ten[-1] * 10)

    def count_prefix(prefix: str, base: int) -> int:
        total = 0
        prefix_len = len(prefix)
        has_leading_zero = prefix.startswith("0")
        for length in range(max(prefix_len, 4), max_len + 1):
            span = powers_of_ten[length - prefix_len]
            lo = base * span
            hi = min(lo + span - 1, 9999 if length == 4 else max_index)
            if length > 4:
                if has_leading_zero:
                    continue
                lo = max(lo, powers_of_ten[length - 1])
            if hi >= lo:
                total += hi - lo + 1
        return total

    prefix = ""
    prefix_value = 0
    while True:
        # A terminal at this prefix (length >= 4, value < num_files)
        # sorts before every extension of it, as in string order.
        prefix_len = len(prefix)
        if prefix_len >= 4:
            value = prefix_value
            is_terminal = value < num_files and (
                value < 10000 if prefix_len == 4 else prefix[0] != "0"
            )
            if is_terminal:
                if rank == 0:
                    return value
                rank -= 1
        for digit in "0123456789":
            child = prefix + digit
            child_value = prefix_value * 10 + (ord(digit) - ord("0"))
            count = count_prefix(child, child_value)
            if rank < count:
                prefix = child
                prefix_value = child_value
                break
            rank -= count
        else:  # pragma: no cover - rank is drawn in range by the caller
            raise IndexError(rank)


# One no-proxy opener for every health poll: ``build_opener`` installs the
# default handler chain (~0.5 ms of handler construction) and the poll loop
# below re-probes on a doubling interval (up to 120 polls) until serve
# answers, so rebuilding it per poll re-paid that setup on every wait.  An
# ``OpenerDirector`` carries no per-request state between ``open`` calls (the
# handlers here are stateless), so reusing one sends byte-identical requests;
# the per-poll ``Request`` stays fresh (urllib mutates it as the request runs).
# Built eagerly at import, not lazily on first probe: a check-then-build
# ``if _health_opener is None`` raced concurrent first callers (each built
# and published its own opener, last store winning mid-poll), while import
# is single-threaded by construction in every caller here.
_health_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

#: Whether the undecided-probe note below has printed yet. The poll
#: loop re-probes on a doubling interval (up to 120 polls), so naming
#: the health-decides fallback on every poll would bury the figures
#: under one warning per retry; naming it once keeps the saved log
#: honest -- a reader sees the fallback decided nothing here --
#: without the spam. Guarded by ``_advertisement_probe_lock``: the
#: check-then-set in :func:`_note_advertisement_probe_undecided`
#: raced concurrent first callers (two threads both read ``False``
#: and both printed), so the flag and its print are one critical
#: section.
_advertisement_probe_noted = False  # pylint: disable=invalid-name
_advertisement_probe_lock = threading.Lock()


def _note_advertisement_probe_undecided(lock_path: str) -> None:
    """Name, once, that the advertisement-lock probe decided nothing.

    Only the no-locking-API fallbacks in :func:`_advertisement_held`
    call this (an fcntl platform always answers): there health alone
    decides whether the answering server is this run's child, so a
    figure timed on that fallback must not read as timed behind the
    lock proof. Printed to stderr once per process, not per poll.
    """
    global _advertisement_probe_noted
    with _advertisement_probe_lock:
        if _advertisement_probe_noted:
            return
        _advertisement_probe_noted = True
        print(
            f"resembl bench: advertisement lock probe undecided for {lock_path!r} "
            "(no locking API on this platform); health alone decides, "
            "thin-client figure decides nothing on that proof",
            file=sys.stderr,
        )


def _serve_health_ok(
    port: int, *, child_pid=None, port_file=None, pre_spawn_port_file=None
) -> bool:
    """Return whether *port* answers as this run's own ``serve`` health endpoint.

    A bare TCP connect proves only that *something* listens -- a recycled
    port left by a dead serve, or a foreign service -- so the scale
    benchmark's startup probe asks ``GET /health``, the unauthenticated
    readiness endpoint our serve answers with ``{"status": "ok", ...}``,
    and only that answer counts as ours. Any failure (refused, timed out,
    non-JSON, non-ok) is ``False``: the caller keeps waiting. Loopback
    must not go through a proxy, as in ``resembl.find_client``.

    ``status: ok`` alone does not prove the answer came from the child
    this benchmark just spawned: a *previous* run's ``serve`` for the
    same database -- still bound to the recycled port named by a stale
    port file, or a foreign ``resembl serve`` -- also answers ``ok``,
    while this run's child may already have exited (its own
    double-serve refusal). Accepting that answer times the foreign
    server's warm finds as this child's. When *child_pid* and
    *port_file* are given (the poll loop's call), additionally require
    the child alive, its ``<port file>.lock`` advertisement sidecar
    held by the one live publisher generation for this database (see
    ``resembl.server._advertisement_lock_acquire``), and -- when
    *pre_spawn_port_file* names the port file's identity before the
    spawn -- the port file replaced since (``serve`` publishes by
    rename, a new inode): a still-importing child beside a live
    foreign publisher passes the first two checks, so only the
    replacement separates our publisher from the survivor. A sidecar
    that cannot be probed (missing, unopenable, a platform with no
    locking API) proves nothing either way, so health alone decides
    there, as before -- that fallback is named, never a silent pass
    on POSIX, where the probe always answers.
    """
    # ``json``/``urllib.request`` are module imports: this probe runs per
    # poll (doubling interval, up to 120 polls), so per-call imports would
    # re-pay the ``sys.modules`` lookup on every retry.
    try:
        health = urllib.request.Request(
            f"http://127.0.0.1:{port}/health",
            headers={"Host": f"127.0.0.1:{port}"},
        )
        with _health_opener.open(health, timeout=1) as response:
            payload = json.loads(response.read(4096).decode("utf-8"))
    except Exception:  # any probe failure means not ours (yet)
        return False
    if not (isinstance(payload, dict) and payload.get("status") == "ok"):
        return False
    if child_pid is None or port_file is None:
        return True
    # The answering server must be the child just spawned, not a
    # survivor of an earlier run on the same recycled port: a dead
    # child (double-serve refusal, startup crash after a stale
    # directory was cleaned) left its health-ok foreign predecessor
    # answering, and timing that server's finds as this run's would
    # pass a run whose own serve never started. ``os.kill(pid, 0)``
    # on a zombie still succeeds, so liveness here is only a cheap
    # pre-filter; the advertisement-lock probe below is the proof --
    # it is held for the publisher's lifetime and released on exit,
    # zombie or reaped alike (the descriptor closes with the process).
    try:
        os.kill(child_pid, 0)
    except OSError:
        return False
    if not _advertisement_held(port_file + ".lock"):
        # The advertisement lock is free: our child has not published
        # (still importing/building), and the health answer came from
        # a survivor on the recycled port. Keep polling: accepting
        # now would time the foreign server. Either our child takes
        # the lock and publishes (its own port file then answers), or
        # it exits on its double-serve refusal and the poll loop's
        # dead-child check refuses the run by name.
        return False
    if pre_spawn_port_file is not None:
        # A live foreign publisher for *this* database holds the lock
        # our still-importing child has not taken yet, and its health
        # answer is indistinguishable from ours. ``serve`` publishes
        # by write-temp-then-rename, a new inode every time, so require
        # the port file to have been replaced since before the spawn:
        # a survivor's advertisement predates our child and keeps its
        # inode until our child (which will die on the double-serve
        # probe) replaces it. A missing file reads as changed -- the
        # poll loop only reaches here after reading a port from it.
        try:
            current = os.stat(port_file)
            identity = (current.st_dev, current.st_ino)
        except OSError:
            identity = None
        if identity is not None and identity == pre_spawn_port_file:
            return False
    return True


def _advertisement_held(lock_path: str) -> bool:
    """Return whether *lock_path*'s flock is held by a live publisher.

    Probes without taking the lock: a non-blocking exclusive flock is
    refused (``EWOULDBLOCK``) exactly when another process holds it,
    and acquired when nobody does. The probe descriptor is closed
    immediately, releasing a lock it managed to take, so it never
    blocks or refuses a later ``serve``. A missing sidecar on an
    fcntl platform proves nobody holds it -- ``serve`` creates the
    sidecar (``O_CREAT``) before flocking and publishing, so no file
    means no publisher has reached the lock -- and reads ``False``
    there, never the health-decides fallback: returning ``True``
    let a foreign survivor's health answer pass as this child's
    before its own serve created the sidecar. Other unopenable
    sidecars and ``msvcrt`` refusal spellings (``PermissionError``)
    cannot be distinguished from "nobody holds it" by the probe
    alone, so those fall back to ``True`` (health decides, as
    before this proof): a platform with neither locking API runs
    ``serve`` unlocked by design, and refusing every accept there
    would fail every benchmark run on it. On POSIX/fcntl platforms
    the probe otherwise always answers, so that fallback never
    fires where a proof exists.
    """
    try:
        fd = os.open(lock_path, os.O_RDWR)
    except FileNotFoundError:
        # Missing sidecar: no publisher yet creates it, so nobody
        # holds it where fcntl can prove that (serve opens it with
        # ``O_CREAT`` before flocking). Without fcntl there is no
        # such proof on this platform, so health decides as before.
        # ``fcntl``/``errno`` were imported per probe (up to ~120 polls):
        # resolved once at module import instead (see module header).
        if fcntl is None:
            _note_advertisement_probe_undecided(lock_path)
            return True
        return False
    except OSError:
        # Unopenable for another reason (EACCES, EISDIR on a planted
        # directory at the sidecar path): on an fcntl platform the
        # probe can decide, so fail closed -- ``False`` keeps the
        # poll loop waiting and refuses the run rather than letting
        # a foreign survivor's health answer pass as this child's,
        # which the old unconditional ``True`` allowed silently.
        # Without fcntl there is no proof either way, so health
        # decides -- named, never silent.
        if fcntl is None:
            _note_advertisement_probe_undecided(lock_path)
            return True
        return False
    try:
        if fcntl is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                # EWOULDBLOCK (== EAGAIN): a live publisher holds it.
                # Any other refusal is unprobeable, so health decides.
                return exc.errno in (errno.EWOULDBLOCK, errno.EACCES)
            return False  # we took it: nobody held it
        if msvcrt is not None:
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError:
                # msvcrt refusals conflate held/unprobeable: health
                # decides, named so a saved log does not read the
                # fallback as a proof this child's serve answered.
                _note_advertisement_probe_undecided(lock_path)
                return True
            return False
        # No locking API: serve runs unlocked, health decides.
        _note_advertisement_probe_undecided(lock_path)
        return True
    finally:
        os.close(fd)


def db_size_mib(db_path: str) -> float:
    """Return the database file size in MiB (1024 * 1024 bytes, not MB).

    The ``%.2f`` print in ``main`` rounds a file under 0.005 MiB
    (5 KiB) to ``0.00 MiB`` over a database that exists and was
    imported into, so refuse that dead figure by name here (the
    helper has no measured size to report) instead of letting it
    read as a measured zero-size database.  A missing file keeps
    the ``0.0`` fallback other callers/tests pin; ``main`` refuses
    the absent-database case separately before printing.
    """
    if not os.path.exists(db_path):
        return 0.0
    mib = os.path.getsize(db_path) / (1024 * 1024)
    if mib < 0.005:
        raise RuntimeError(f"DB size is not measurable: {db_path!r} is {mib!r} MiB")
    return mib


def _import_rate_files_per_second(num_files: int, elapsed: float) -> float:
    """Return ``num_files / elapsed``, refusing an unmeasurable rate.

    A positive finite *elapsed* can still overflow the quotient to
    ``inf`` (``5 / 5e-324``): a subnormal elapsed is a clock that
    cannot measure the run, so the rate refuses like the elapsed
    guard in ``main`` -- and like the thin-client ``avg_ms`` quotient
    below -- instead of printing ``inf files/s``. The inputs refuse
    too, not only the quotient: ``elapsed=inf`` gave a finite ``0.0``
    rate and a negative elapsed a negative files/s, both printable
    figures over a clock that cannot measure the run; ``bool`` counts
    (``True == 1``) and non-positive file counts likewise.
    """
    count_measurable = (
        not isinstance(num_files, bool) and isinstance(num_files, int) and num_files >= 1
    )
    # ``isfinite`` only on floats, before the ``<= 0`` compare:
    # ``math.isfinite`` on a huge int (``10**400``) raises OverflowError
    # from the float conversion -- the verdict shape is RuntimeError.
    elapsed_measurable = (
        not isinstance(elapsed, bool)
        and isinstance(elapsed, (int, float))
        and not (isinstance(elapsed, float) and not _math.isfinite(elapsed))
        and elapsed > 0
    )
    # Both huge ints divide exactly (``10**400 / 10**400 == 1.0``) where
    # either huge int alone overflows float: a quotient over inputs
    # float cannot represent is not a measurable rate, so refuse huge
    # ints by magnitude (never converting them) alongside the checks
    # above.  ``:.0f`` below also prints a rate at or below 0.5 files/s
    # as ``0 files/s`` over a timed import (0.5 itself is the
    # round-half-even tie to the even neighbour 0), the dead-figure
    # shape the elapsed guards refuse at ``%.3f`` -- refused after the
    # division.
    if isinstance(num_files, int) and abs(num_files) > 2**53:
        count_measurable = False
    if isinstance(elapsed, int) and abs(elapsed) > 2**53:
        elapsed_measurable = False
    if not (count_measurable and elapsed_measurable):
        raise RuntimeError(f"import timing is not measurable: elapsed {_named_number(elapsed)}s")
    # ``num_files / elapsed`` on huge ints raises OverflowError from
    # the float conversion (``10**400 / 1.0``) where the quotient
    # overflows float, and underflows to ``0.0`` where a huge-int
    # elapsed (``5 / 10**400``) is below the smallest subnormal --
    # both are clocks/rates float cannot represent, so refuse with
    # the same RuntimeError instead of leaking OverflowError or
    # printing ``0 files/s`` over a timed import.
    try:
        rate = num_files / elapsed
    except OverflowError:
        raise RuntimeError(
            f"import timing is not measurable: elapsed {_named_number(elapsed)}s"
        ) from None
    if not _math.isfinite(rate) or rate <= 0 or rate <= 0.5:
        raise RuntimeError(f"import timing is not measurable: elapsed {_named_number(elapsed)}s")
    return rate


def minhash_bytes_per_snippet(db_path: str) -> float:
    """Average stored MinHash byte size (compact format should be ~520 B).

    The denominator is ``COUNT(minhash)``, not ``COUNT(*)``: a row whose
    ``minhash`` is NULL stores no blob, so counting it understates the
    average (one 520 B blob beside one NULL read as 260.0) and an
    all-NULL table made ``SUM`` NULL and crashed the division. With no
    stored blob there is no average, so it refuses by name: a ``0.0``
    printed at ``%.1f`` read as a measured zero-byte footprint. An
    absent database file refuses by name instead: a plain
    ``sqlite3.connect`` would create a stray empty file at *db_path*
    and then fail on the missing table, so the ``0.0`` above could
    read as a measured empty-table average over a database that was
    never there (and the stray file would poison a later claim of
    the same path in ``main``).
    """
    if not os.path.exists(db_path):
        raise RuntimeError(f"MinHash footprint is not measurable: no database at {db_path!r}")
    conn = sqlite3.connect(db_path)
    try:
        total, count = conn.execute(
            "SELECT SUM(LENGTH(minhash)), COUNT(minhash) FROM snippet"
        ).fetchone()
    finally:
        conn.close()
    if not count:
        # No stored blob: there is no average to report. Printing
        # ``0.0`` (the fallthrough this replaces) read as a measured
        # zero-byte footprint over an import that stored no
        # fingerprints -- beside the ``%.1f`` print it is
        # indistinguishable from a real sub-0.05 B average, so
        # refuse by name like the absent-database case above.
        raise RuntimeError(
            f"MinHash footprint is not measurable: no stored MinHash blobs in {db_path!r}"
        )
    # Stored empty blobs count in ``COUNT(minhash)`` while adding no
    # bytes, so the average can still be a dead figure at the
    # ``%.1f`` print: 0.0 over all-empty blobs, or 0.04 (1 B over 25
    # rows) beside one real byte. Refuse a sub-0.05 B average like
    # the no-blob case above instead of printing ``0.0`` over blobs
    # that were stored. The comparison is exact integer arithmetic
    # (``total / count < 0.05`` as ``total * 20 < count``) where both
    # operands are small-int SQLite aggregates, so no computed-float
    # tie can slip it.
    if total * 20 < count:
        raise RuntimeError(
            f"MinHash footprint is not measurable: average {total / count!r} B "
            f"over {count} stored blob(s) in {db_path!r} prints as 0.0"
        )
    return total / count


def _thin_client_avg_ms(run_elapsed: list[float]) -> float:
    """Return the mean thin-client run time in milliseconds, refusing dead figures.

    Each entry must be a positive finite number, as the per-run guard
    in ``main`` already requires before appending. The mean is
    computed per-entry (``sum(e / n)``) rather than sum-first
    (``sum(e) / n``): five finite 1e308 s runs sum to ``inf`` before
    the division, so the old sum-first form refused a measurable
    mean as not measurable (and the per-run ``%.1f`` list printed
    ``inf``), while the per-entry form yields the finite mean
    ``1e308 * 1000`` overflow aside -- refused below when the
    millisecond conversion itself overflows. A mean below 0.05 ms
    prints as ``0.0`` at the ``%.1f`` format beside the figure, the
    same dead-figure shape the elapsed guards refuse at ``%.3f``/
    ``%.4f``, so it refuses here instead of printing ``0.0 ms`` over
    runs the clock measured as positive. An empty list refuses like
    a zero count in :func:`_import_rate_files_per_second`, never a
    bare ``ZeroDivisionError``.
    """
    if not run_elapsed:
        raise RuntimeError("thin-client timing is not measurable: no runs")
    # ``isfinite`` only on floats, before the ``<= 0`` compare, for the
    # same huge-int reason as in ``_import_rate_files_per_second``.
    for elapsed in run_elapsed:
        if (
            isinstance(elapsed, bool)
            or not isinstance(elapsed, (int, float))
            or (isinstance(elapsed, float) and not _math.isfinite(elapsed))
            or elapsed <= 0
        ):
            raise RuntimeError(f"thin-client timing is not measurable: {_named_number(elapsed)}s")
    n_runs = len(run_elapsed)
    # The per-run ``%.1f`` list printed beside this mean in ``main``
    # rounds any single run under 0.05 ms to ``0.0`` even when the
    # mean passes (``[1e-5, ..., 3.1e-4]`` averaged 0.07 ms but
    # listed ``0.0,0.0,...``): a listed dead run is the dead-figure
    # shape, so refuse it here per entry, not only at the mean.
    # Huge-int entries refuse on the same conversion below: dividing
    # one by ``n_runs`` raises OverflowError, caught as overflow.
    for elapsed in run_elapsed:
        # Compare before converting, as in ``_import_rate...``:
        # ``elapsed * 1000`` on a huge int stays exact, but
        # ``math.isfinite`` on it raises OverflowError.
        if isinstance(elapsed, int) and abs(elapsed) > 2**53:
            raise RuntimeError("thin-client timing is not measurable: elapsed overflow")
        per_run_ms = elapsed * 1000
        if not _math.isfinite(per_run_ms) or per_run_ms < 0.05:
            raise RuntimeError(f"thin-client timing is not measurable: {per_run_ms!r} ms")
    try:
        avg_ms = sum(elapsed / n_runs for elapsed in run_elapsed) * 1000
    except OverflowError:
        raise RuntimeError("thin-client timing is not measurable: elapsed overflow") from None
    if not _math.isfinite(avg_ms) or avg_ms <= 0 or avg_ms < 0.05:
        raise RuntimeError(f"thin-client timing is not measurable: {avg_ms!r} ms")
    return avg_ms


def main() -> None:
    """Run the scaling benchmark."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--num-files", type=int, default=DEFAULT_NUM_FILES)
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    parser.add_argument("--db", default=DEFAULT_DB)
    parser.add_argument(
        "--db-url",
        default=None,
        help="Full DATABASE_URL (e.g. duckdb:///file.db or "
        "postgresql+pg8000://user:pass@host/db).  Overrides --db; "
        "SQLite-only metrics (DB size, MinHash footprint) are skipped.",
    )
    parser.add_argument("--jobs", type=int, default=None)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="RNG seed for reproducible data + query selection "
        "(default: 0, so corpus and timed query are one named workload; "
        "pass another seed for a different named workload).",
    )
    args = parser.parse_args()

    # Refuse before generating anything: 0 (or negative) files leaves the
    # timed query to ``random.choice`` over an empty listing and any
    # files/s rate over nothing, and --jobs 0 would be dropped by the
    # truthy test below (silently using the import default) while a
    # negative value would be forwarded verbatim to it. generate_files
    # enforces the same floor; these checks pin the CLI's own contract.
    if args.num_files < 1:
        parser.error(f"--num-files must be at least 1, got {args.num_files}")
    if args.jobs is not None and args.jobs < 1:
        parser.error(f"--jobs must be at least 1, got {args.jobs}")

    num_files = args.num_files
    is_sqlite = args.db_url is None
    db_url = args.db_url or f"sqlite:///{args.db}"
    # Every variable resembl reads: an exported RESEMBL_DATABASE_URL outranks DATABASE_URL.
    # RESEMBL_CACHE_DIR names a fresh directory for this run: ``find``
    # silently delegates to any reachable ``serve`` advertising this
    # db_url in the inherited cache dir, so a developer's serve for the
    # same (often default-named) database would time its warm path
    # under the cold/warm in-process headings. A fresh dir holds no
    # port file until this run's own thin-client serve publishes one
    # there (proven by the port-file identity check below), so the
    # timed CLI finds always run the labelled path. Cleaned up with
    # the corpus/db at the end (and on the claim-failure path below).
    cache_dir = tempfile.mkdtemp(prefix="resembl-benchmark-cache-")
    env = {
        **dict.fromkeys(DB_URL_ENV_VARS, db_url),
        "RESEMBL_CACHE_DIR": cache_dir,
    }

    # The run deletes what it creates when it ends, so it must not adopt
    # something that was already there. Claim both paths atomically
    # (``O_EXCL`` create for the db file, ``mkdir`` for the data dir): a
    # check-then-create pair races a second concurrent run naming the same
    # paths -- both pass the exists check, then one run's cleanup deletes
    # the other's corpus/db mid-measurement (or import times a corpus the
    # other run is rewriting). ``generate_files`` re-checks under its
    # directory lock, so the mkdir here only has to win the race; the
    # empty dir it leaves is what generation fills. On a lost race the
    # claimed path is removed so a refused run leaves nothing behind.
    claimed: list[str] = []
    try:
        claim_targets = (
            (args.data_dir, "--data-dir"),
            (args.db if is_sqlite else None, "--db"),
        )
        for path, option in claim_targets:
            if path is None:
                continue
            parent = os.path.dirname(os.path.abspath(path))
            os.makedirs(parent, exist_ok=True)
            try:
                if option == "--data-dir":
                    os.mkdir(path)
                else:
                    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    os.close(fd)
            except FileExistsError:
                parser.error(f"{option} {path} already exists; name a new path or remove it first")
            claimed.append(path)
    except SystemExit:
        for path in reversed(claimed):
            try:
                if os.path.isdir(path):
                    os.rmdir(path)
                else:
                    os.remove(path)
            except OSError:
                pass
        shutil.rmtree(cache_dir, ignore_errors=True)
        raise

    print(benchmark_mode_line())
    # Name the workload beside the figures: the database names the
    # backend timed (sqlite by default, the --db-url driver otherwise)
    # and the seed + jobs name the corpus and import parallelism, so a
    # saved figure from another seed, worker count or backend cannot
    # be read as this run's. Read from the parsed args, never derived:
    # ``jobs`` stays None when the import default applies.
    backend = "sqlite" if is_sqlite else args.db_url.split("://", 1)[0]
    print(
        f"Workload: {num_files} files; backend {backend}; seed {args.seed}; "
        f"import jobs {args.jobs if args.jobs is not None else 'adaptive default'}"
    )
    print(f"Generating {num_files} assembly files...")
    generate_files(data_dir=args.data_dir, num_files=num_files, seed=args.seed)
    corpus_sha = corpus_digest(args.data_dir, num_files)
    print(f"Corpus SHA-256 (first 16): {corpus_sha}")

    import_args = ["--quiet", "import", "--force"]
    if args.jobs:
        import_args += ["--jobs", str(args.jobs)]
    import_args.append(args.data_dir)

    print(f"\n--- Import: {num_files} files ---")
    t = run_command(import_args, env)
    # A zero elapsed time would divide by zero into a files/s figure; a
    # subprocess that ran cannot take no time, so this is a clock that
    # cannot measure the run -- refuse the rate rather than crash on it
    # after the import already happened (or worse, print inf files/s).
    if t <= 0 or not _math.isfinite(t):
        raise RuntimeError(f"import timing is not measurable: elapsed {t!r}s")
    # Untimed work-count check: stored rows must equal files timed,
    # or files/s names a corpus the import never stored.
    require_imported_count(env, num_files)
    require_corpus_unchanged(args.data_dir, num_files, corpus_sha)
    print(
        f"Import took: {t:.3f}s  ({_import_rate_files_per_second(num_files, t):,.0f} files/s) "
        "(single sample; decides nothing alone)"
    )
    if is_sqlite:
        # An absent database timed no import: printing ``0.00 MiB``
        # (the helper's missing-file fallback) would read as a
        # measured zero-size figure over work that never landed, so
        # refuse the footprint figures here rather than print them.
        if not os.path.exists(args.db):
            raise RuntimeError(f"DB size is not measurable: no database at {args.db!r}")
        print(f"DB size: {db_size_mib(args.db):.2f} MiB")
        print(f"Avg MinHash bytes/snippet: {minhash_bytes_per_snippet(args.db):.1f}")
    else:
        print("DB size / MinHash footprint: n/a (non-SQLite backend)")

    # Seeded, as in benchmark.py: an unseeded pick times a different
    # query — different LSH-candidate count — on every run, so two runs
    # are never the same workload. For num_files < 10000 the known
    # corpus names (``generated_func_{i:04d}.asm``) are already in
    # lexicographic order, so indexing that range with the same seeded
    # ``_randbelow`` draw ``random.choice`` spent picks the identical
    # file a sorted listing would, without listing and sorting the
    # whole directory. At 10000+ files the zero-padding overflows and
    # lexicographic order is not numeric order, so the sorted list is
    # built from the known names -- still no directory scan, and the
    # pick is unchanged at every size. The corpus is seeded too
    # (default 0): seeding only the pick over an unseeded corpus still
    # times a different query's bytes on every run under the same file
    # name, so two default runs compared different workloads as
    # figure-vs-figure. --seed picks another named workload, still
    # reproducibly.
    # A private stream, not ``random.seed`` on the module RNG:
    # ``seed`` then ``randrange`` is a check-then-act pair on shared
    # state -- a concurrent default-rng caller drawing between them
    # changes the pick, so the timed query depends on scheduling
    # instead of on the seed. Same first draw, same pick.
    pick_rng = random.Random(args.seed)
    # One ``_randbelow`` draw (``random.choice``/``randrange`` spend
    # the same) mapped through lexicographic order at every size:
    # below 10000 that order is numeric, above it the trie walk
    # replaces the old materialize-and-sort of every corpus name.
    pick = _lex_kth_generated_index(pick_rng.randrange(num_files), num_files)
    query_name = f"generated_func_{pick:04d}.asm"
    # The corpus stem is fixed once the pick is drawn; five call sites
    # below (cold/warm/thin-client/post-reindex proofs) each re-ran
    # ``splitext`` on the same name. Same string, computed once.
    query_stem = os.path.splitext(query_name)[0]
    query_file = os.path.join(args.data_dir, query_name)

    # Untimed cold proof: over a pre-indexed database (a --db-url
    # rerun keeps the built index through import --force) the timed
    # find below would load the index and print a warm time under the
    # cold heading. Checked before the timed run, so a refused run
    # prints no cold figure.
    require_no_built_index(env)
    print("\n--- Find (cold cache: LSH rebuild + save) ---")
    # The timed run's own JSON is its work proof: an untimed second
    # run is warm by construction (it rebuilds whatever the timed
    # run left empty) and would pass a timed run that reached no
    # scoring. --quiet is dropped: with -o json it suppresses the
    # payload document entirely (see cli._echo_format).
    t_cold, cold_payload = run_timed_json_command(["-o", "json", "find", "--file", query_file], env)
    require_find_work(cold_payload, "cold find", expected_name=query_stem)
    # The printed digest must span every figure it names: rechecked
    # after import above, a corpus swapped during the find phases
    # would otherwise time different bytes under the printed name
    # (the stored-count and self-match checks pass over the already
    # imported rows and a token-preserving mutation). Untimed,
    # before the figure prints, as for import.
    require_corpus_unchanged(args.data_dir, num_files, corpus_sha)
    # Single samples, named as such: one wall-time sample has no spread
    # and cannot separate a change from load noise on a shared machine
    # (the gated microbenchmarks refuse fewer than their minimum
    # rounds for exactly this reason). Repeat the run and compare
    # distributions; two single samples decide nothing alone. The
    # thin-client figure below is the only multi-sample one here (its
    # per-run list rides beside its mean).
    print(f"Cold find took: {t_cold:.3f}s (single sample; decides nothing alone)")

    print("\n--- Find (warm cache) ---")
    t_warm, warm_payload = run_timed_json_command(["-o", "json", "find", "--file", query_file], env)
    require_find_work(warm_payload, "warm find", expected_name=query_stem)
    require_corpus_unchanged(args.data_dir, num_files, corpus_sha)
    print(f"Warm find took: {t_warm:.3f}s (single sample; decides nothing alone)")

    # Warm find through a `serve` process, measured with the stdlib-only thin
    # client — the headline "instant warm finds" number end to end.
    with open(query_file, encoding="utf-8", errors="replace") as f:
        query_text = f.read()
    serve_env = {
        **os.environ,
        **env,
        "PYTHONPATH": REPO_ROOT,
    }
    # stderr to a temp file, not DEVNULL: a serve that dies at startup
    # (bad cache dir, port taken) must leave its reason where the
    # RuntimeError below can quote it.  DEVNULL discarded it and the
    # benchmark reported only 'serve exited with N before its port
    # file' -- an orphan diagnosis with the actual error thrown away.
    # The file is unlinked on every exit path below; the child holds
    # its own fd, so unlinking before join is safe on POSIX.
    serve_err = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
    serve_proc = subprocess.Popen(
        [*_CLI_ARGV_PREFIX, "--quiet", "serve"],
        env=serve_env,
        stdout=subprocess.DEVNULL,
        stderr=serve_err,
    )
    try:
        # Imported once, before the poll loop: ``socket`` was imported
        # inside the loop's probe, so every poll that reached an allowed
        # port re-ran the import statement (a ``sys.modules`` lookup)
        # to reach the same module object.  ``create_connection`` is
        # used unchanged below.
        import socket

        from resembl.paths import server_port_allowed, server_port_path

        # The fresh per-run cache dir, not the parent's inherited one:
        # the child serve publishes there (``serve_env`` carries it),
        # and the parent's ``cache_dir_get()`` would name a port file
        # in a different directory the child never writes.
        port_file = server_port_path(db_url, cache_dir)
        # Identity (dev, ino) of any stale advertisement before our
        # child publishes: ``serve`` replaces it by rename (new inode),
        # so a survivor still answering on the recycled port keeps the
        # pre-spawn identity and is refused in ``_serve_health_ok``
        # even while our child is alive but still importing. Capture
        # here, before the poll loop, never per poll.
        try:
            _stale = os.stat(port_file)
            pre_spawn_port_file = (_stale.st_dev, _stale.st_ino)
        except OSError:
            pre_spawn_port_file = None
        deadline = time.monotonic() + 120
        poll_interval = 0.1
        while time.monotonic() < deadline:
            try:
                with open(port_file, encoding="utf-8") as f:
                    # Bounded read: a valid port file is at most 5 digits
                    # plus whitespace/newline; an unbounded read pays a
                    # planted multi-MB file's full read+strip on every
                    # poll for up to 120s. 64 bytes keeps every valid
                    # spelling (leading zeros included) intact while an
                    # oversized file still fails the digit/length checks
                    # below and polls to the verdict, as before.
                    port_text = f.read(64).strip()
                # ASCII digits only, as the test helper does: int()
                # also accepts "+1024", "1_024" and non-ASCII digits,
                # spellings serve never writes -- a planted file in
                # those forms must poll, not dial.
                if not (port_text.isascii() and port_text.isdigit()):
                    raise ValueError(port_text)
                # Length first, as in the test helper: a port is at
                # most 5 digits, and ``int()`` on a >4300-digit run
                # raises (caught below, but only after paying for a
                # huge-int parse every poll for up to 120s).
                digits = port_text.lstrip("0") or "0"
                if len(digits) > 5:
                    raise ValueError(port_text)
                advertised = int(digits)
                if server_port_allowed(advertised) and _serve_health_ok(
                    advertised,
                    child_pid=serve_proc.pid,
                    port_file=port_file,
                    pre_spawn_port_file=pre_spawn_port_file,
                ):
                    # Accept only once our own serve answers on the
                    # advertised port (see _serve_health_ok): a previous
                    # run's serve may have died leaving its (allowed)
                    # port behind, and this child has not written yet --
                    # breaking here would dial a dead or, worse,
                    # recycled port and time that refusal as a warm
                    # find. The TCP probe mirrors serve's own
                    # double-serve check and stays as the last word: a
                    # refused probe means keep waiting, a timeout/other
                    # error is also not proof of ours, so either way
                    # only a live answer breaks the loop.
                    try:
                        with socket.create_connection(("127.0.0.1", advertised), timeout=1):
                            break
                    except OSError:
                        pass
                # A stale or planted port file names a port no serve binds;
                # accepting it would time the thin client's refusal (or a
                # dial to a foreign service) as a warm find.
            except OSError, ValueError, UnicodeDecodeError:
                # ``UnicodeDecodeError`` (a ``ValueError`` subclass, named
                # here so the bounded ``read(64)`` cannot turn a planted
                # non-UTF-8 port file into a crash before the deadline
                # verdict): a port file serve writes is ASCII digits, so
                # undecodable bytes are never ours -- keep polling, as
                # with every other invalid spelling above.
                pass
            if serve_proc.poll() is not None:
                serve_err.flush()
                serve_err.seek(0)
                detail = serve_err.read().strip()
                raise RuntimeError(
                    f"serve exited with {serve_proc.returncode} before its port file"
                    + (f": {detail}" if detail else "")
                )
            # Poll the port file on a doubling interval (0.1s up to 1s):
            # the file appears within the first second in practice, so
            # this adds at most ~50 ms latency over a fixed 0.1s poll
            # while spending ~10x fewer syscalls if startup stalls.
            # The deadline above is unchanged.
            time.sleep(poll_interval)
            poll_interval = min(poll_interval * 2, 1.0)
        else:
            raise RuntimeError("serve did not write its port file in time")
        # One untimed warm-up, then timed runs each costing full work. The
        # server memoizes an identical query (version-guarded result cache:
        # SHA-256 of the exact text), so repeating one query timed cache
        # hits, not finds; a trailing comment changes that key. It must not
        # change the token work, or the comparison is against a different
        # query: the lexer strips ';' comments, and a test pins that the
        # timed texts differ, tokenize alike, fingerprint alike and score
        # alike (see tests/test_scaling.py::TestBenchmarkWorkload). A
        # failed client is refused, as run_command refuses one: timing an
        # error path as a warm find understates it. Each timed run's
        # JSON must also prove scoring work happened (candidates and
        # a self-match for this corpus query). The figure amortizes
        # client startup over the loop: label it that, not a per-run cost.
        # -o json: each timed run must prove its work from its own
        # result document (see the per-run check below), which the
        # text rendering cannot carry.
        run_client = [
            sys.executable,
            *interpreter_mode_args(),
            "-m",
            "resembl.find_client",
            "-o",
            "json",
        ]
        warmup = subprocess.run(
            [*run_client, "--query", query_text],
            capture_output=True,
            text=True,
            env=serve_env,
            check=False,
        )
        if warmup.returncode != 0:
            raise RuntimeError(
                "thin client warm-up exited with "
                f"{warmup.returncode}\nstdout:\n{warmup.stdout}\nstderr:\n{warmup.stderr}"
            )
        try:
            warmup_payload = json.loads(warmup.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"thin client warm-up printed no JSON: {warmup.stdout!r}") from exc
        if not isinstance(warmup_payload, dict):
            raise RuntimeError(f"thin client warm-up JSON is not an object: {warmup_payload!r}")
        require_find_work(
            warmup_payload,
            "thin-client warm-up",
            self_match=False,
            expected_name=query_stem,
        )
        n_runs = 5
        # Per-run elapsed beside the mean: one aggregate over the
        # batch hides a cache-hit run (or a single outlier) inside
        # an "amortized" figure no reader can recompute or split.
        run_elapsed: list[float] = []
        for run in range(n_runs):
            run_start = time.monotonic()
            result = subprocess.run(
                [*run_client, "--query", f"{query_text}\n; bench run {run}\n"],
                capture_output=True,
                text=True,
                env=serve_env,
                check=False,
            )
            # Capture elapsed at the subprocess boundary, before any
            # proof-checking: stopping the clock after the JSON parse
            # and ``require_find_work`` had charged harness work to the
            # client figure (microseconds here, unbounded on a loaded
            # machine), and a run refused after capture is never
            # appended, so a refused run cannot inflate the mean.
            elapsed = time.monotonic() - run_start
            if elapsed <= 0 or not _math.isfinite(elapsed):
                raise RuntimeError(
                    f"thin client run {run} timing is not measurable: {_named_number(elapsed)}s"
                )
            if result.returncode != 0:
                raise RuntimeError(
                    "thin client exited with "
                    f"{result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
                )
            # Exit 0 is not work: the client prints its JSON result
            # document; a run that reached no scoring (zero
            # candidates, no self-match for this corpus query) times
            # an empty path. Checked inside the timed loop so a
            # refused run prints no amortized figure; the parse is
            # microseconds against a subprocess round trip.
            try:
                client_payload = json.loads(result.stdout)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    f"thin client printed no JSON on run {run}: {result.stdout!r}"
                ) from exc
            if not isinstance(client_payload, dict):
                raise RuntimeError(
                    f"thin client run {run} JSON is not an object: {client_payload!r}"
                )
            require_find_work(
                client_payload,
                f"thin-client run {run}",
                self_match=False,
                expected_name=query_stem,
            )
            run_elapsed.append(elapsed)
        if len(run_elapsed) != n_runs:
            raise RuntimeError(
                f"thin client timed {len(run_elapsed)} of {n_runs} runs: "
                "the figure would average fewer units than it names"
            )
        # Per-entry mean (see ``_thin_client_avg_ms``): sum-first
        # overflowed to ``inf`` on five finite 1e308 s runs, and a
        # sub-0.05 ms mean printed ``0.0`` at ``%.1f`` -- both refuse
        # or measure in the helper now.
        avg_ms = _thin_client_avg_ms(run_elapsed)
        # Digest spans the thin-client figure too (see the cold
        # recheck): the query text was read from the corpus before
        # the timed loop, so a swap since then times different bytes
        # under the printed name.
        require_corpus_unchanged(args.data_dir, num_files, corpus_sha)
        per_run_ms = ",".join(f"{elapsed * 1000:.1f}" for elapsed in run_elapsed)
        print(
            f"Thin-client warm find via serve: {avg_ms:.1f} ms amortized "
            f"({n_runs} runs, client startup included; per-run ms: {per_run_ms})"
        )
    finally:
        # Join before the temp file closes: terminate() alone leaves a
        # zombie until wait collects it, and on the timeout path the
        # child must be reaped (kill + wait) or it outlives the
        # benchmark holding the port file and the DB.  A second
        # TimeoutExpired from the kill-wait is not swallowed: the
        # child is unkillable then, and masking it would report a
        # clean finish over a still-running serve.
        # ``serve_err`` closes in its own finally: a kill-wait timeout
        # below raises out of this block, and closing only on the clean
        # path leaked the temp file (and its fd) on exactly the
        # unkillable-serve failure the kill exists to surface.  The
        # child is reaped first -- it holds its own fd -- so the parent
        # file closes after the join on every path that reaches it.
        try:
            serve_proc.terminate()
            try:
                serve_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                serve_proc.kill()
                serve_proc.wait(timeout=5)
        finally:
            serve_err.close()

    print("\n--- Reindex ---")
    # Timed JSON run: its own ``num_reindexed`` is the count proof for
    # this run (``--quiet`` would suppress the payload). An untimed
    # rerun recomputes every row again and would mask a timed run
    # that rewrote none.
    t_reindex, reindex_payload = run_timed_json_command(["-o", "json", "reindex", "--force"], env)
    # Work-count check, as for import/find above: exit 0 alone also
    # covers reindexing zero rows, and a figure over rewritten
    # garbage fingerprints is fast for the wrong reason. The find
    # afterwards must self-match the corpus query on the rewritten
    # fingerprints, or the timed figure covered fingerprints no find
    # can use. Both run before the figure prints, so a refused run
    # prints none.
    require_reindexed_count(reindex_payload, num_files)
    require_find_work(
        run_json_command(["-o", "json", "find", "--file", query_file], env),
        "post-reindex find",
        expected_name=query_stem,
    )
    require_corpus_unchanged(args.data_dir, num_files, corpus_sha)
    print(f"Reindex took: {t_reindex:.3f}s (single sample; decides nothing alone)")

    if not args.keep:
        print("\nCleaning up...")
        if is_sqlite and os.path.exists(args.db):
            os.remove(args.db)
        if os.path.exists(args.data_dir):
            shutil.rmtree(args.data_dir)
    # The fresh cache dir is never the user's: remove it even with
    # --keep, which keeps only the named corpus/db for inspection.
    shutil.rmtree(cache_dir, ignore_errors=True)
    print("Done.")


if __name__ == "__main__":
    main()
