"""Shared helpers for the test suite."""

import contextlib
import os
import signal
import subprocess
import threading
from collections.abc import Generator


def require_value[T](value: T | None) -> T:
    """Assert a lookup found its required test fixture."""
    assert value is not None
    return value


@contextlib.contextmanager
def counting_selects(engine) -> Generator[dict[str, int]]:
    """Count SELECTs issued on *engine* for the ``with`` body.

    Yields a dict whose ``"select"`` entry increments per SELECT, so a
    batching test can assert the count stays bounded (and above zero,
    proving the listener fired) instead of issuing one query per row.
    """
    import sqlalchemy.event

    counts = {"select": 0}
    # The listener fires on whichever thread executes the cursor, so a
    # body that queries from several threads (a threaded merge/reindex)
    # increments concurrently: bare ``+= 1`` is a read-modify-write that
    # loses counts (and can tear the dict on a free-threaded build), which
    # would let a per-row SELECT regress pass the bounded-count verdict.
    counts_lock = threading.Lock()

    @sqlalchemy.event.listens_for(engine, "after_cursor_execute")
    # Fixed SQLAlchemy listener signature; only `statement` is needed.
    def _count_selects(  # pylint: disable=unused-argument
        conn, cursor, statement, parameters, context, executemany
    ):
        if statement.lstrip().upper().startswith("SELECT"):
            with counts_lock:
                counts["select"] += 1

    try:
        yield counts
    finally:
        sqlalchemy.event.remove(engine, "after_cursor_execute", _count_selects)


def serve_stop_flags() -> dict:
    """Return ``Popen`` kwargs that let the platform stop ``serve`` cleanly.

    POSIX sends SIGTERM, which the serve command turns into a shutdown (server
    close plus port-file removal).  Windows has no SIGTERM: ``Popen.terminate``
    calls TerminateProcess, which runs no cleanup at all, so what a service
    manager sends there is CTRL_BREAK_EVENT, which arrives as SIGBREAK and
    takes the same clean path.  A child needs its own process
    group to be addressed that way without the event reaching the test runner
    that started it.
    """
    if os.name != "nt":
        return {}
    # Windows-only names; typeshed gates both on the platform.
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}  # type: ignore[attr-defined]


def process_stop(process: subprocess.Popen) -> None:
    """Ask *process*, started with :func:`serve_stop_flags`, to shut down.

    The signal is the one the platform's service managers send, so the child
    runs its own shutdown path instead of being killed under it.  A process
    that already exited is left alone: callers stop the same child from both
    a ``finally`` block and an ``addCleanup``, and signalling the dead pid
    (or its dead process group, via CTRL_BREAK) can only raise.
    """
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            process.send_signal(signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
        else:
            process.terminate()
    except OSError:
        # ProcessLookupError is an OSError subclass: the child exited
        # between the poll above and the signal, so the stop request is
        # moot, not a cleanup failure.
        pass
