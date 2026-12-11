"""Run the resembl CLI with serve's accept loop held inside its first request handoff.

``socketserver`` hands an accepted connection to a handler thread inside
``process_request``, and its caller closes that connection on any exception
raised there, ``KeyboardInterrupt`` included. Holding the loop in the handoff
after the handler thread has started, until the stop has been requested, makes
a stop signal land at that point every run instead of by chance. Only the
first connection claims the hold; later connections dispatch at once.

Usage: ``python tests/serve_held_handoff.py serve --stateless``.
"""

import socket
import socketserver
import sys
import threading

from resembl import cli

#: Upper bound on the hold, so a stop that never arrives cannot wedge the child.
_HOLD_LIMIT_SECONDS = 30.0

_handoff = socketserver.ThreadingMixIn.process_request
_held_lock = threading.Lock()
_held = False  # pylint: disable=invalid-name  # mutable module state, guarded by _held_lock
_stop_requested = threading.Event()

_original_shutdown = socketserver.BaseServer.shutdown


def _shutdown_held(self: socketserver.BaseServer) -> None:
    """Wake the held handoff, then run the stdlib shutdown unchanged."""
    _stop_requested.set()
    _original_shutdown(self)


socketserver.BaseServer.shutdown = _shutdown_held  # type: ignore[method-assign]


def _process_request_held(
    self: socketserver.ThreadingMixIn,
    request: socket.socket | tuple[bytes, socket.socket],
    client_address: tuple,
) -> None:
    """Start the handler thread, then stay in the handoff until shutdown is requested.

    The hold is claimed under ``_held_lock`` before dispatch, so exactly
    one connection holds the loop and the claim cannot be lost between
    starting its thread and marking it held. The winner's handler thread
    must start before the wait: the client sends its body only after the
    server's 100-continue, which that thread produces, so delaying
    dispatch until the stop would deadlock the handshake. Later
    connections lose the claim and dispatch at once.
    """
    global _held
    with _held_lock:
        if _held:
            claim = False
        else:
            _held = True
            claim = True
    try:
        _handoff(self, request, client_address)
    except BaseException:
        # No handler thread owns this connection, so the claim must not
        # stick: releasing it lets the next connection claim the hold
        # instead of every later connection dispatching unheld while
        # ``_held`` stays set forever. Re-raise unchanged: socketserver
        # closes this connection and, for KeyboardInterrupt, ends serving.
        if claim:
            with _held_lock:
                _held = False
        raise
    if not claim:
        return
    if _stop_requested.wait(timeout=_HOLD_LIMIT_SECONDS):
        return
    # The bound expired with no stop ever requested: the hold did not do
    # its job, so fail loudly instead of returning normally. A quiet
    # return here lets the caller proceed exactly as if the stop had
    # landed in the handoff, so the test passes having never exercised
    # the held path. socketserver closes the connection on an exception
    # raised in process_request, which likewise fails the client read
    # rather than faking a pass.
    print(
        "serve_held_handoff: hold expired before any stop was requested",
        file=sys.stderr,
        flush=True,
    )
    raise TimeoutError("held handoff expired before shutdown was requested")


socketserver.ThreadingMixIn.process_request = _process_request_held  # type: ignore[method-assign]

if __name__ == "__main__":
    cli.main()
