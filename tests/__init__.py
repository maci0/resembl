"""Shared helpers for the test suite."""

import contextlib
import os
import signal
import subprocess
import threading
from collections.abc import Generator
from typing import Self


@contextlib.contextmanager
def isolated_cli_database() -> Generator[None]:
    """Release the test database before restoring the outer CLI state."""
    # pylint: disable=protected-access  # Restore the private session and engine together.
    from unittest.mock import patch

    from resembl import cli, database

    with (
        patch.object(database, "_engine", None),
        patch.object(cli, "state", cli.State()),
        patch.object(cli, "_active_session", None),
    ):
        try:
            yield
        finally:
            cli._close_active_session()
            if database._engine is not None:
                database._engine.dispose()


def require_value[T](value: T | None) -> T:
    """Assert a lookup found its required test fixture."""
    assert value is not None
    return value


class _SelectCounts(dict):
    """Count mapping whose reads synchronize with the listener's writes.

    The listener increments under ``counts_lock`` on whichever thread
    executes the cursor; a caller reading the yielded plain dict
    (``counts["select"]``) without that lock races the increment.  On a
    free-threaded build that read can tear against the write, and even
    under the GIL it can observe a mid-body value while worker threads
    are still in flight.  Routing every read through the same lock --
    and freezing on teardown, below -- makes the post-``with`` verdict
    a snapshot taken after the last increment, not a racer.
    """

    def __init__(self, lock: threading.Lock) -> None:
        super().__init__(select=0)
        self._lock = lock

    def __getitem__(self, key: str) -> int:
        with self._lock:
            return super().__getitem__(key)

    def get(self, key: object, default: int | None = None) -> int | None:
        with self._lock:
            return super().get(key, default)

    def __contains__(self, key: object) -> bool:
        with self._lock:
            return super().__contains__(key)  # type: ignore[arg-type]

    # Snapshot reads: keys/items/values/iteration/len must take the
    # same lock, or a reader iterating while the listener increments
    # races the dict resize (RuntimeError on a free-threaded build,
    # torn verdict under the GIL).  Return list snapshots taken under
    # the lock so callers iterate owned copies.
    def keys(self):  # type: ignore[override]
        with self._lock:
            return list(super().keys())

    def items(self):  # type: ignore[override]
        with self._lock:
            return list(super().items())

    def values(self):  # type: ignore[override]
        with self._lock:
            return list(super().values())

    def __iter__(self):  # type: ignore[override]
        with self._lock:
            return iter(list(super().__iter__()))

    def __reversed__(self):  # type: ignore[override]
        # ``dict.__reversed__`` otherwise iterates the live mapping
        # unlocked; snapshot under the lock like ``__iter__``.
        with self._lock:
            return iter(list(super().__reversed__()))

    def __len__(self) -> int:
        with self._lock:
            return super().__len__()

    # Every remaining dict entry point must take the same lock: a
    # caller reaching counts through ``in``, comparison, ``repr``,
    # ``copy`` or the mutators (``counts["select"] = ...``,
    # ``setdefault``/``pop``/``update``/``clear``) otherwise reads or
    # writes unlocked against the listener's locked increment --
    # a torn snapshot on a free-threaded build and a verdict taken
    # mid-increment under the GIL. The listener itself uses
    # ``dict.__setitem__`` directly (already under the lock), so
    # these wrappers do not deadlock it. ``__eq__``/``__ne__`` compare
    # against a snapshot taken under the lock.
    def __setitem__(self, key: str, value: int) -> None:
        with self._lock:
            super().__setitem__(key, value)

    def __delitem__(self, key: str) -> None:
        with self._lock:
            super().__delitem__(key)

    def __eq__(self, other: object) -> bool:
        if other is self:
            return True
        # Snapshot a peer before taking our own lock: converting it
        # under our lock would deadlock on ``peer == self`` from two
        # threads (inverted acquisition order) and on ``self == self``.
        # Snapshot a plain-dict peer too: ``dict.__eq__`` reads sizes
        # then entries unlocked, so a peer mutated concurrently (the
        # listener or another counter thread) tears the comparison --
        # ``RuntimeError: dictionary changed size`` on a free-threaded
        # build, or a verdict straddling an increment under the GIL.
        if isinstance(other, dict):
            other = dict(other) if not isinstance(other, _SelectCounts) else other.copy()
        with self._lock:
            return super().__eq__(other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    def __repr__(self) -> str:
        with self._lock:
            return super().__repr__()

    def __str__(self) -> str:
        return self.__repr__()

    def copy(self) -> dict:  # type: ignore[override]
        with self._lock:
            return dict(super().items())

    def setdefault(self, key: str, default: int | None = None) -> int | None:  # type: ignore[override]
        with self._lock:
            return super().setdefault(key, default)  # type: ignore[arg-type]

    def pop(self, key: object, *args: object) -> int:  # type: ignore[override]
        with self._lock:
            return super().pop(key, *args)  # type: ignore[arg-type]

    def popitem(self):  # type: ignore[override]
        with self._lock:
            return super().popitem()

    def _snapshot_other(self, other: object) -> object:
        """Return *other* as a plain dict when it is a ``_SelectCounts``.

        ``dict.update``/``dict.__ior__`` merge a dict subclass through
        its ``keys()``/``__getitem__`` (merge-by-keys), so forwarding a
        counts peer -- or ``self`` -- into the ``super()`` call below
        re-acquires that peer's (non-reentrant) lock while ``self``'s
        lock is held: ``counts.update(counts)`` deadlocks outright,
        and ``a.update(b)`` racing ``b.update(a)`` inverts acquisition
        order. Snapshotting the peer first (under its own lock, via
        ``copy()``, exactly as ``__eq__`` does) takes one lock at a
        time and leaves the merge reading an owned plain dict.
        """
        if isinstance(other, _SelectCounts):
            return other.copy()
        return other

    def update(self, *args: object, **kwargs: int) -> None:  # type: ignore[override]
        args = tuple(self._snapshot_other(arg) for arg in args)
        with self._lock:
            super().update(*args, **kwargs)  # type: ignore[arg-type]

    def __ior__(self, other: object) -> Self:
        # ``dict.__ior__`` otherwise mutates unlocked; ``c |= other``
        # reaches this slot directly, bypassing ``update``.
        other = self._snapshot_other(other)
        with self._lock:
            super().__ior__(other)  # ty: ignore[no-matching-overload]
        return self

    def __or__(self, other: object) -> dict:
        # ``dict.__or__`` merges a subclass through ``keys()`` /
        # ``__getitem__``, each taking the lock separately: the result
        # is a torn read (key ``a`` from before a listener increment,
        # key ``b`` from after it). Snapshot each side under its own
        # lock (one at a time, like ``__eq__``/``update``) and merge
        # plain dicts, so the merged value is one atomic snapshot.
        if not isinstance(other, dict):
            return NotImplemented  # type: ignore[return-value]
        result = self.copy()
        # ``other`` is a dict here (checked above); _snapshot_other
        # returns it as a plain dict snapshot or unchanged, so the
        # narrowed dict is what ``update`` consumes.
        snapshot = self._snapshot_other(other)
        assert isinstance(snapshot, dict)
        result.update(snapshot)
        return result

    def __ror__(self, other: object) -> dict:
        # Mirror of ``__or__`` for ``plain | counts``: snapshot the
        # plain side by copying, then overlay an atomic snapshot of
        # self; never read self key-by-key under separate lock holds.
        if not isinstance(other, dict):
            return NotImplemented  # type: ignore[return-value]
        result = dict(other)
        result.update(self.copy())
        return result

    def clear(self) -> None:
        with self._lock:
            super().clear()


#: WITH-scan verbs with their lengths, built once: the scan tried the
#: same four spellings (and measured ``len(verb)`` three times per
#: match) at every depth-zero character, rebuilding the tuple and the
#: lengths per character. Same spellings, same order, same lengths.
_VERBS_WITH_LENGTHS: tuple[tuple[str, int], ...] = (
    ("SELECT", 6),
    ("INSERT", 6),
    ("UPDATE", 6),
    ("DELETE", 6),
)


def _statement_is_select(statement: str) -> bool:
    """Return whether *statement* is a SELECT (incl. CTE-led selects).

    A SELECT led by a CTE (``WITH ... SELECT``) or a leading comment
    still issues the same read work; keying on the raw first six
    characters missed both, so a per-row regression written as a CTE
    (or any leading-comment statement) counted zero and passed the
    bounded-SELECT gates vacuously. Normalize: drop leading ``--``
    line and ``/* */`` block comments and whitespace, then accept
    SELECT or WITH. For WITH, the main verb is the first
    SELECT/INSERT/UPDATE/DELETE at paren depth zero after the CTE
    list (CTE bodies are parenthesized, so their SELECTs sit at
    depth >= 1): a WITH ... INSERT writes and must not count.

    Fast path first (the hot path: every statement the counted body
    executes, most of them plain ``SELECT ...``): a plain SELECT
    needs no comment stripping, no ``.upper()`` copy of the whole
    statement and no verb scan -- six case-folded characters decide
    it. The full normalization runs only when the fast path cannot
    decide (leading whitespace, comments, or a WITH verb hunt). The
    verdict is identical: statements the fast path accepts start
    with SELECT after at most ASCII case folding, which the stripped
    ``.upper()`` prefix test also accepts, and everything else falls
    through to the same logic. Measured on 20k ``SELECT 1``
    executions the old path spent ~0.32s in listener classification
    above the no-listener baseline; the fast path removes the
    full-statement copy and the per-character scan from that path.
    """
    # Word boundary required: a bare prefix match counts ``SELECTX``
    # (and, below, ``WITHX``) as a read, so a counting gate passes a
    # verdict over zero SELECTs executed -- the vacuous-green shape
    # this classifier exists to refuse. After case folding the next
    # character must not be an identifier character; end-of-string
    # counts as a boundary (empty/short statements fall through).
    if statement[:6].upper() == "SELECT" and (
        len(statement) == 6 or not (statement[6].isalnum() or statement[6] == "_")
    ):
        return True
    head = statement
    while True:
        head = head.lstrip()
        if head.startswith("--"):
            newline = head.find("\n")
            if newline < 0:
                return False
            head = head[newline + 1 :]
            continue
        if head.startswith("/*"):
            end = head.find("*/", 2)
            if end < 0:
                return False
            head = head[end + 2 :]
            continue
        break
    upper = head.upper()
    if upper.startswith("SELECT") and (
        len(upper) == 6 or not (upper[6].isalnum() or upper[6] == "_")
    ):
        return True
    if not upper.startswith("WITH") or (len(upper) > 4 and (upper[4].isalnum() or upper[4] == "_")):
        return False
    depth = 0
    idx = 0
    # ``upper`` is built once above and never resized in this scan, so
    # its length is loop-invariant: read it once instead of per char.
    end = len(upper)
    while idx < end:
        ch = upper[idx]
        # Parens inside quoted literals/identifiers or comments are
        # not grouping: ``SELECT ')'`` drove depth negative and the
        # trailing SELECT never returned to depth zero, counting a
        # read as zero (vacuous bounded-SELECT gate); ``SELECT '('``
        # hid the main verb at depth 1. Skip those spans wholesale.
        # Quoted spans double their quote to escape it (``'it''s'``);
        # ``--`` runs to end of line, ``/* */`` to its close.
        if ch in ("'", '"', "`"):
            idx += 1
            while idx < end:
                if upper[idx] == ch:
                    if idx + 1 < end and upper[idx + 1] == ch:
                        idx += 2
                        continue
                    idx += 1
                    break
                idx += 1
            continue
        if ch == "[":
            close = upper.find("]", idx + 1)
            idx = end if close < 0 else close + 1
            continue
        if ch == "-" and idx + 1 < end and upper[idx + 1] == "-":
            newline = upper.find("\n", idx + 2)
            idx = end if newline < 0 else newline + 1
            continue
        if ch == "/" and idx + 1 < end and upper[idx + 1] == "*":
            close = upper.find("*/", idx + 2)
            idx = end if close < 0 else close + 2
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                # Unmatched close: malformed SQL (never reaches
                # sqlite). Refuse rather than count it as a read
                # or let depth go negative and hide the main verb.
                return False
            depth -= 1
        elif depth == 0:
            # A verb only counts at a word start: without the
            # preceding-boundary check, ``INSERTX ... SELECT`` skipped
            # the glued INSERT and returned True on the trailing
            # SELECT, counting a write as a read.
            if idx > 0 and (upper[idx - 1].isalnum() or upper[idx - 1] == "_"):
                idx += 1
                continue
            for verb, verb_len in _VERBS_WITH_LENGTHS:
                if upper.startswith(verb, idx):
                    # First verb-like token at depth zero decides:
                    # a glued suffix (``INSERTX``) is not the verb,
                    # so the statement is not a read -- scanning on
                    # to a later SELECT would count the write's
                    # ``... SELECT`` tail as a read. ``verb_len`` is
                    # the hoisted ``len(verb)`` and ``end`` the hoisted
                    # ``len(upper)`` above: same indexes, same verdict.
                    glued = idx + verb_len < end and (
                        upper[idx + verb_len].isalnum() or upper[idx + verb_len] == "_"
                    )
                    return verb == "SELECT" and not glued
        idx += 1
    return False


@contextlib.contextmanager
def counting_selects(engine) -> Generator[dict[str, int]]:
    """Count SELECTs issued on *engine* for the ``with`` body.

    Yields a dict whose ``"select"`` entry increments per SELECT, so a
    batching test can assert the count stays bounded (and above zero,
    proving the listener fired) instead of issuing one query per row.
    The yielded mapping synchronizes reads with the listener's locked
    increments, and teardown freezes the count before unregistering:
    a dispatch already in flight when the ``with`` body exits cannot
    increment after the caller has read the verdict (the listener
    checks the frozen flag under the same lock, so the freeze either
    precedes the increment -- and the increment is dropped -- or
    follows it -- and the read sees it; never neither).
    """
    import sqlalchemy.event

    # The listener fires on whichever thread executes the cursor, so a
    # body that queries from several threads (a threaded merge/reindex)
    # increments concurrently: bare ``+= 1`` is a read-modify-write that
    # loses counts (and can tear the dict on a free-threaded build), which
    # would let a per-row SELECT regress pass the bounded-count verdict.
    counts_lock = threading.Lock()
    counts = _SelectCounts(counts_lock)
    closed = False

    @sqlalchemy.event.listens_for(engine, "after_cursor_execute")
    # Fixed SQLAlchemy listener signature; only `statement` is needed.
    def _count_selects(  # pylint: disable=unused-argument
        conn, cursor, statement, parameters, context, executemany
    ):
        if _statement_is_select(statement):
            with counts_lock:
                if not closed:
                    dict.__setitem__(counts, "select", dict.__getitem__(counts, "select") + 1)

    try:
        yield counts
    finally:
        # Freeze under the lock first: an in-flight dispatch that already
        # passed the SELECT test but has not taken the lock yet is then
        # dropped deterministically, instead of landing after
        # ``event.remove`` returns and the caller reads the verdict.
        # ``closed`` is written and read only under ``counts_lock``.
        with counts_lock:
            closed = True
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
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}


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
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            process.terminate()
    except OSError:
        # ProcessLookupError is an OSError subclass: the child exited
        # between the poll above and the signal, so the stop request is
        # moot, not a cleanup failure.
        pass
