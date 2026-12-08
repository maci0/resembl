"""Run the resembl CLI with serve's accept loop held inside its first request handoff.

``socketserver`` hands an accepted connection to a handler thread inside
``process_request``, and its caller closes that connection on any exception
raised there, ``KeyboardInterrupt`` included. Holding the loop in the handoff
after the handler thread has started, until the stop has been requested, makes
a stop signal land at that point every run instead of by chance.

Usage: ``python tests/serve_held_handoff.py serve --stateless``.
"""

import socket
import socketserver
import time

from resembl import cli

#: Upper bound on the hold, so a stop that never arrives cannot wedge the child.
_HOLD_LIMIT_SECONDS = 30.0
_HOLD_POLL_SECONDS = 0.01

_handoff = socketserver.ThreadingMixIn.process_request
_held: list[bool] = []


def _process_request_held(
    self: socketserver.ThreadingMixIn,
    request: socket.socket | tuple[bytes, socket.socket],
    client_address: tuple,
) -> None:
    """Start the handler thread, then stay in the handoff until shutdown is requested."""
    _handoff(self, request, client_address)
    if _held:
        return
    _held.append(True)
    deadline = time.monotonic() + _HOLD_LIMIT_SECONDS
    # BaseServer.shutdown sets this name-mangled flag; the stdlib exposes no event for it.
    while not getattr(self, "_BaseServer__shutdown_request", False):
        if time.monotonic() > deadline:
            return
        time.sleep(_HOLD_POLL_SECONDS)


socketserver.ThreadingMixIn.process_request = _process_request_held  # type: ignore[method-assign]

if __name__ == "__main__":
    cli.main()
