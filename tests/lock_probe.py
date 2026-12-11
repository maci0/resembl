"""A lock wrapper that reports which threads reached its acquire.

Concurrency tests install it in place of a guard's lock so they can wait for
a thread to arrive at the guard, instead of sleeping and hoping it did.

The verdicts built on it are only as honest as its counts: ``all_reached``
must mean *threads* distinct threads arrived, not one thread re-entering
*threads* times, and a wait that never arrives must fail closed rather
than being reported as reached.
"""

import threading
import time
from types import TracebackType


class ReachedLock:
    """Wrap *lock*; ``reached`` is set by the first thread to try to enter it,
    ``all_reached`` once *threads* distinct threads have."""

    def __init__(self, lock, threads: int = 1) -> None:
        self._lock = lock
        self._threads = threads
        self._seen_ids: set[int] = set()
        self._seen_names: set[str] = set()
        self._guard = threading.Lock()
        self.reached = threading.Event()
        self.all_reached = threading.Event()

    def _record_arrival(self) -> None:
        """Count this thread's arrival once, by ident and by name.

        ``threading.get_ident()`` values are recycled after a thread
        exits, so a short-lived thread's ident can be reused by a later
        thread within one test; counting idents alone could then report
        *threads* arrivals for fewer distinct threads. Names are unique
        among live threads, so requiring ``len(seen) >= threads`` on both
        sets keeps ``all_reached`` honest about distinct threads.
        """
        ident = threading.get_ident()
        name = threading.current_thread().name
        with self._guard:
            self._seen_ids.add(ident)
            self._seen_names.add(name)
            self.reached.set()
            if len(self._seen_ids) >= self._threads and len(self._seen_names) >= self._threads:
                self.all_reached.set()

    def wait_reached(self, timeout: float) -> bool:
        """Wait up to *timeout* seconds for the first arrival; return whether it came."""
        return self.reached.wait(timeout)

    def wait_all_reached(self, timeout: float) -> bool:
        """Wait up to *timeout* seconds for every thread; return whether they all came."""
        return self.all_reached.wait(timeout)

    def require_reached(self, timeout: float = 30.0) -> None:
        """Fail unless a thread reaches the lock within *timeout* seconds.

        A timeout expiry is a failure, not a silent pass: a test that
        proceeded on an expired wait would assert about work that never
        reached the guard it claims to have synchronized on.
        """
        if not self.reached.wait(timeout):
            raise AssertionError(f"no thread reached the lock within {timeout:g}s")

    def require_all_reached(self, timeout: float = 30.0) -> None:
        """Fail unless *threads* distinct threads reach the lock within *timeout* seconds."""
        if not self.all_reached.wait(timeout):
            with self._guard:
                seen_ids = len(self._seen_ids)
                seen_names = len(self._seen_names)
            raise AssertionError(
                f"only {seen_ids} distinct thread idents ({seen_names} names) "
                f"reached the lock within {timeout:g}s; expected {self._threads}"
            )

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
    deadline = time.monotonic() + timeout
    if not event.wait(max(0.0, deadline - time.monotonic())):
        raise AssertionError(f"{label} did not happen within {timeout:g}s")
