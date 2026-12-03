"""A lock wrapper that reports which threads reached its acquire.

Concurrency tests install it in place of a guard's lock so they can wait for
a thread to arrive at the guard, instead of sleeping and hoping it did.
"""

import threading
from types import TracebackType


class ReachedLock:
    """Wrap *lock*; ``reached`` is set by the first thread to try to enter it,
    ``all_reached`` once *threads* distinct threads have."""

    def __init__(self, lock, threads: int = 1) -> None:
        self._lock = lock
        self._threads = threads
        self._seen: set[int] = set()
        self._guard = threading.Lock()
        self.reached = threading.Event()
        self.all_reached = threading.Event()

    def __enter__(self):
        with self._guard:
            self._seen.add(threading.get_ident())
            self.reached.set()
            if len(self._seen) >= self._threads:
                self.all_reached.set()
        return self._lock.__enter__()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        return self._lock.__exit__(exc_type, exc, traceback)
