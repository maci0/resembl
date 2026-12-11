"""A lock wrapper that reports which threads reached its acquire.

Concurrency tests install it in place of a guard's lock so they can wait for
a thread to arrive at the guard, instead of sleeping and hoping it did.

The verdicts built on it are only as honest as its counts: ``all_reached``
must mean *threads* distinct threads arrived, not one thread re-entering
*threads* times, and a wait that never arrives must fail closed rather
than being reported as reached. Distinctness is counted on the ``Thread``
objects themselves, held alive in a set for the probe's lifetime: thread
idents are recycled when a thread exits and worker threads routinely
share a name, so counting idents or names either undercounts distinct
arrivals (``all_reached`` never fires and the test hangs to its timeout)
or, for name-changing threads, overcounts them.
"""

import math
import threading
from types import TracebackType


def _valid_timeout(timeout: float) -> float:
    """Return *timeout* clamped to a duration ``Event.wait`` accepts, or raise.

    ``Event.wait`` raises ``ValueError`` for NaN and ``OverflowError``
    for infinity (and for finite values whose deadline overflows the
    platform clock, ~1e308) instead of the ``AssertionError`` the
    ``require_*`` verdicts promise, and a negative timeout silently
    means "poll once". A non-finite or negative timeout is a broken
    test, so name it with the same ``AssertionError`` verdict shape
    rather than leaking the stdlib's arithmetic error or waiting
    unboundedly. Huge finite timeouts are capped at one day: no test
    legitimately waits that long, and the cap keeps the deadline
    representable on every platform clock.
    """
    # bool is an int subclass (True==1): Event.wait(True) silently
    # waited one second for a caller bug, so refuse it by name.
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise AssertionError(f"timeout must be a number, got {timeout!r}")
    # Compare before converting: math.isnan/isinf and the :g format
    # convert to float, so a huge int (10**400) raised OverflowError
    # instead of the promised AssertionError, and a huge negative
    # never reached the negative check. Integer comparisons are exact
    # at any magnitude; only floats need the NaN/Inf probes.
    if timeout < 0:
        raise AssertionError(f"timeout must be non-negative, got {timeout!r}")
    if isinstance(timeout, float):
        if math.isnan(timeout):
            raise AssertionError("timeout must not be NaN")
        if math.isinf(timeout):
            raise AssertionError("timeout must be finite, not infinite")
    return min(timeout, 86_400.0)


class ReachedLock:
    """Wrap *lock*; ``reached`` is set by the first thread to try to enter it,
    ``all_reached`` once *threads* distinct threads have."""

    def __init__(self, lock, threads: int = 1) -> None:
        # ``len(_seen) >= threads`` is the verdict: threads=0/-1 fires on
        # the first arrival (one thread proves a wait naming none/all),
        # threads=1.5/NaN never fires (hangs to budget), and True==1
        # silently means one. Refuse every non-positive-int by name,
        # like ``_valid_timeout`` refuses non-numbers.
        if isinstance(threads, bool) or not isinstance(threads, int) or threads < 1:
            raise AssertionError(f"threads must be a positive int, got {threads!r}")
        self._lock = lock
        self._threads = threads
        # The Thread objects themselves, kept alive for the probe's
        # lifetime. Holding them pins each arrival to one distinct
        # thread: an ident can be recycled by a later thread once its
        # owner exits, and pooled workers commonly share one name, so
        # neither ident nor name counts distinct threads reliably.
        # ``Thread`` hashes by identity, so re-entry by the same thread
        # counts once, as required.
        self._seen: set[threading.Thread] = set()
        self._guard = threading.Lock()
        self.reached = threading.Event()
        self.all_reached = threading.Event()

    def _record_arrival(self) -> None:
        """Count this thread's arrival once, by ``Thread`` identity."""
        # Fast path: once the threshold is met _seen stays >= threads
        # forever (entries are never removed), so repeat arrivals need
        # neither the guard lock nor set inserts. Contention matters
        # when many threads pile onto a hot guard lock.
        if self.all_reached.is_set():
            self.reached.set()
            return
        with self._guard:
            self._seen.add(threading.current_thread())
            self.reached.set()
            if len(self._seen) >= self._threads:
                self.all_reached.set()

    def wait_reached(self, timeout: float) -> bool:
        """Wait up to *timeout* seconds for the first arrival; return whether it came."""
        return self.reached.wait(_valid_timeout(timeout))

    def wait_all_reached(self, timeout: float) -> bool:
        """Wait up to *timeout* seconds for every thread; return whether they all came."""
        return self.all_reached.wait(_valid_timeout(timeout))

    def require_reached(self, timeout: float = 30.0) -> None:
        """Fail unless a thread reaches the lock within *timeout* seconds.

        A timeout expiry is a failure, not a silent pass: a test that
        proceeded on an expired wait would assert about work that never
        reached the guard it claims to have synchronized on.
        """
        budget = _valid_timeout(timeout)
        if not self.reached.wait(budget):
            raise AssertionError(f"no thread reached the lock within {budget:g}s")

    def require_all_reached(self, timeout: float = 30.0) -> None:
        """Fail unless *threads* distinct threads reach the lock within *timeout* seconds."""
        budget = _valid_timeout(timeout)
        if not self.all_reached.wait(budget):
            with self._guard:
                seen = len(self._seen)
            raise AssertionError(
                f"only {seen} distinct threads reached the lock "
                f"within {budget:g}s; expected {self._threads}"
            )

    def acquire(self, blocking: bool = True, timeout: float = -1) -> bool:
        """Record arrival, then delegate to the wrapped lock's ``acquire``.

        ``timeout=-1`` is ``threading.Lock``'s own block-forever
        sentinel (the ``__enter__`` default), so it passes through
        unchecked; every other value goes through
        :func:`_valid_timeout`. Without that, a production
        ``acquire(timeout=NaN)`` reached the real lock as a bare
        ``ValueError`` (infinity/huge ints as ``OverflowError``)
        instead of the probe's ``AssertionError`` verdict, and a
        negative other than -1 silently polled once.
        """
        if timeout != -1:
            timeout = _valid_timeout(timeout)
        self._record_arrival()
        return self._lock.acquire(blocking, timeout)

    def release(self) -> None:
        """Delegate to the wrapped lock's ``release``."""
        self._lock.release()

    def __enter__(self):
        self._record_arrival()
        return self._lock.__enter__()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        return self._lock.__exit__(exc_type, exc, traceback)


def wait_with_budget(event: threading.Event, timeout: float, label: str) -> None:
    """Wait for *event* up to *timeout* seconds, failing if it never fires.

    The poll-free replacement for a bare ``wait(timeout=...)`` whose
    boolean result a caller could ignore: an expired budget raises
    instead of flowing on as though the waited-for work had happened.
    """
    # Pass the validated timeout directly: Event.wait uses its own
    # monotonic deadline, so recomputing one here only burned a clock
    # read and risked a sub-microsecond-shorter budget.
    budget = _valid_timeout(timeout)
    if not event.wait(budget):
        raise AssertionError(f"{label} did not happen within {budget:g}s")
