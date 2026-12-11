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
from dataclasses import dataclass, field
from types import TracebackType


@dataclass
class _LockProbeState:
    """Outstanding attempts and holder for one :class:`ReachedLock`.

    ``arriving`` counts each counted thread's not-yet-settled attempts;
    ``holder``/``holds`` name the wrapped lock's holder (thread +
    reentry count), set only on a successful acquire.
    """

    arriving: dict[threading.Thread, int] = field(default_factory=dict)
    holder: threading.Thread | None = None
    holds: int = 0


def _named_timeout(value) -> str:
    """Return *value* named for a timeout refusal, spelling-safe.

    ``repr`` on an int past CPython's 4300-digit conversion limit
    raises a bare ``ValueError`` about ``sys.set_int_max_str_digits``
    instead of the ``AssertionError`` verdict the caller is raising
    (``timeout=-(10**5000)``), so a huge int is named by bit length
    and every other value keeps its ``repr`` -- the same rule as
    ``benchmarks.benchmark._named_number``.
    """
    if isinstance(value, int) and not isinstance(value, bool) and value.bit_length() > 64:
        return f"<{value.bit_length()}-bit int>"
    return repr(value)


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
    representable on every platform clock. The cap is named, never
    silent: ``require_*`` failures print the capped budget they
    actually waited, and ``wait_*`` return ``False`` after at most
    one day however large the request was.
    """
    # bool is an int subclass (True==1): Event.wait(True) silently
    # waited one second for a caller bug, so refuse it by name.
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise AssertionError(f"timeout must be a number, got {_named_timeout(timeout)}")
    # Compare before converting: math.isnan/isinf and the :g format
    # convert to float, so a huge int (10**400) raised OverflowError
    # instead of the promised AssertionError, and a huge negative
    # never reached the negative check. Integer comparisons are exact
    # at any magnitude; only floats need the NaN/Inf probes.
    if timeout < 0:
        # Formatting a huge int past sys.get_int_max_str_digits()
        # (4300) via ``{timeout!r}`` raises ValueError, masking this
        # AssertionError (timeout=-(10**5000)); name it by magnitude
        # via ``_named_timeout`` (``<N-bit int>``).
        if isinstance(timeout, int) and timeout.bit_length() > 64:
            raise AssertionError(
                "timeout must be non-negative, got a huge negative int "
                f"({_named_timeout(timeout)})"
            )
        raise AssertionError(f"timeout must be non-negative, got {_named_timeout(timeout)}")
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
            # ``{threads!r}`` on a negative int past the 4300-digit
            # string limit raises ValueError, masking this verdict.
            if isinstance(threads, int) and threads.bit_length() > 64:
                raise AssertionError("threads must be a positive int, got a huge int")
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
        # Outstanding attempt counts for threads counted in ``_seen`` whose
        # acquire has not yet succeeded. ``reached``/``all_reached`` mean
        # "queued to acquire or holding", so an arrival counts while its
        # attempt is outstanding and is un-counted if that attempt fails
        # (timeout/non-blocking miss): a holder released by a failed
        # attempt it never queued behind would corrupt the verdict the
        # tests synchronize on (see the module docstring). Holder
        # identity/count for the wrapped lock live here too: a plain
        # ``Lock`` has no owner, so without it a foreign ``release``
        # silently unlocks another thread's section; an ``RLock``
        # raises itself, but tracking it uniformly gives one verdict.
        self._state = _LockProbeState()
        self._guard = threading.Lock()
        self.reached = threading.Event()
        self.all_reached = threading.Event()

    def _record_arrival(self) -> None:
        """Count this thread's arrival once, by ``Thread`` identity."""
        # Every arrival is counted in ``_seen`` and ``arriving`` under
        # the guard, including repeats after the threshold fired. The
        # earlier fast path (``if all_reached.is_set()`` outside the
        # guard, then only ``arriving`` under it) raced a concurrent
        # failed acquire clearing the events: this thread passed the
        # check, the failure discarded the last ``_seen`` member and
        # cleared ``reached``/``all_reached``, and this thread then
        # queued (or even acquired and became holder) while invisible
        # to ``_seen`` -- ``wait_all_reached`` timed out though the
        # required distinct threads were queued behind the lock, and
        # the failed-acquire path in ``_record_outcome`` treated the
        # thread as never counted. Counting under the guard makes
        # check-and-count atomic against that clear.
        current = threading.current_thread()
        arriving = self._state.arriving
        with self._guard:
            self._seen.add(current)
            arriving[current] = arriving.get(current, 0) + 1
            self.reached.set()
            if len(self._seen) >= self._threads:
                self.all_reached.set()

    def _record_outcome(self, acquired: bool) -> None:
        """Settle one outstanding attempt after its ``acquire`` returned.

        A successful acquire keeps the arrival counted. A failed one
        drops this thread's arrival (and any re-set of the events it
        alone fired) unless another of its attempts is still
        outstanding -- so ``reached``/``all_reached`` only ever report
        threads queued behind or holding the wrapped lock.
        """
        current = threading.current_thread()
        arriving = self._state.arriving
        with self._guard:
            outstanding = arriving.get(current, 0)
            if outstanding <= 1:
                arriving.pop(current, None)
            else:
                arriving[current] = outstanding - 1
            if acquired:
                self._state.holder = current
                self._state.holds += 1
                return
            # A holder re-trying a plain ``Lock`` (non-blocking, or a
            # timed try from code nested inside its own section) fails
            # above: it is still queued-or-holding, so discarding it
            # from ``_seen`` cleared ``reached``/``all_reached`` under
            # every waiter while the lock stayed held.
            if self._state.holder is current:
                return
            if outstanding > 1 or current not in self._seen:
                return
            self._seen.discard(current)
            if not self._seen:
                self.reached.clear()
            if len(self._seen) < self._threads:
                self.all_reached.clear()

    def _check_releasable(self) -> None:
        """Refuse a release from a thread that does not hold the lock."""
        # Check and decrement together under ``_guard`` (see ``release``):
        # splitting them let a successor -- blocked in ``acquire`` --
        # record itself as holder in the gap, after which this thread's
        # bookkeeping cleared the successor's holder identity and the
        # successor's own release was refused as foreign.
        current = threading.current_thread()
        with self._guard:
            if self._state.holder is not current:
                raise AssertionError(
                    "ReachedLock.release called from a thread that does not "
                    "hold the wrapped lock: a plain Lock has no owner, and a "
                    "foreign release would unlock another thread's section"
                )
            self._state.holds -= 1
            if self._state.holds <= 0:
                self._state.holds = 0
                self._state.holder = None
                # Final release departs this thread, like a failed
                # attempt does in ``_record_outcome``: keeping it in
                # ``_seen`` forever left ``reached``/``all_reached``
                # reporting a thread neither queued nor holding, so a
                # finished thread inflated the distinct count and a
                # second wait phase passed vacuously. A thread with
                # another attempt still outstanding stays counted.
                arriving = self._state.arriving
                if arriving.get(current, 0) <= 0:
                    self._seen.discard(current)
                    if not self._seen:
                        self.reached.clear()
                    if len(self._seen) < self._threads:
                        self.all_reached.clear()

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
                f"within {budget:g}s; expected {_named_timeout(self._threads)}"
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
        # Exact int ``-1`` only: ``-1.0 == -1``, so the bare ``!= -1``
        # test let the float spelling of the sentinel through unchecked
        # (blocking forever for a caller bug ``_valid_timeout`` refuses
        # by name for every other negative). Any other spelling goes
        # through ``_valid_timeout`` and is refused there.
        if not (isinstance(timeout, int) and not isinstance(timeout, bool) and timeout == -1):
            timeout = _valid_timeout(timeout)
        self._record_arrival()
        try:
            acquired = self._lock.acquire(blocking, timeout)
        except BaseException:
            self._record_outcome(False)
            raise
        self._record_outcome(bool(acquired))
        return acquired

    def release(self) -> None:
        """Release the wrapped lock, refusing a foreign release.

        A plain ``threading.Lock`` has no owner, so releasing it from
        any thread other than its holder silently unlocks someone
        else's critical section -- the exact corruption this probe
        exists to synchronize tests against. ``_check_releasable``
        names that by ``AssertionError``; an ``RLock`` released by
        its owner delegates normally.
        """
        # Bookkeeping first, still under ``_guard`` in
        # ``_check_releasable``: the wrapped lock is released only after
        # the books say nobody holds it. Releasing the lock first let a
        # queued successor acquire and record itself as holder before
        # this thread's decrement ran, so the decrement then cleared the
        # successor's holder (``holds`` went 2 -> 1 -> 0/``None``) and
        # the successor's legitimate ``release`` was refused as foreign.
        # The reverse order is safe against it: while this thread still
        # records as holder, a successor's ``_record_outcome`` cannot
        # run -- it is blocked inside the wrapped ``acquire``.
        self._check_releasable()
        self._lock.release()

    def __enter__(self):
        self._record_arrival()
        try:
            self._lock.__enter__()
        except BaseException:
            self._record_outcome(False)
            raise
        self._record_outcome(True)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        # Route through ``release`` so the holder check and bookkeeping
        # apply however the wrapped lock was entered; a plain Lock's
        # ``__exit__`` is ``release`` anyway, and an RLock's ``__exit__``
        # is likewise ``release``.
        self.release()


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
