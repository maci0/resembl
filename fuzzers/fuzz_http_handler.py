#!/usr/bin/env python3
"""A fuzzer for the HTTP request surface of the find server.

The Python find server (:class:`resembl.server._FindHandler`) is the
widest untrusted-input surface in the project: every byte of a request
line, the headers, and the body reaches the handler before any
validation, and the handler's one job is to answer *every* shape of
request with the JSON envelope — a shape that escapes as a second
exception type, an HTML error page, or a thread that dies without
answering is exactly what a crash looks like from a client's side.
The existing fuzz targets drive the *payload* parsers in isolation
(:func:`resembl.server._read_body` with a stub handler in
``fuzz_find_request.py``; ``/score`` and ``/band-keys`` payload
functions in ``fuzz_computed_request.py``), so they never exercise
the dispatch around them: routing on an attacker-controlled path,
verb handling, the correlation-id adoption, host and content-type
gates, body draining on a keep-alive connection, and the metric /
log records that quote those fields.  A control character smuggled
into a path or a correlation id forges a log line; a lying
``Content-Length`` left undrained poisons the next request on the
same connection; a verb the handler does not name falls through to
the stdlib's HTML 501.  Those are all reachable from one request.

The harness drives the real handler over a live socket with a
fuzzer-chosen raw request (method, path, version, headers, body
length and body bytes), against a stateless server: no database is
opened, the database-backed paths answer 501, and the stateless
endpoints (``/score``, ``/band-keys``, ``/scheme``, ``/health``,
``/metrics``) run the shipped code.  It asserts the invariants the
handler documents, not just the absence of a crash:

* every complete request is answered with a status the handler
  documents (200, 400, 403, 404, 405, 413, 415, 501, 503) and the
  answer is one JSON object carrying ``error`` on a non-2xx, or the
  documented payload shape on a 2xx — never an HTML error page;
  a request the stdlib itself cannot parse (a request line too
  long, an HTTP version it rejects, a host header it refuses, a
  host or content-type gate it answers before reading a body)
  answers with the stdlib's own error or a closed connection
  before any handler runs, and the harness skips those instead of
  asserting on them;
* the connection stays reusable after any answer: a second,
  well-formed request on the same connection is answered correctly,
  so a body left undrained (or over-read) cannot poison the next
  request — the keep-alive invariant ``handle_one_request``
  documents;
* a caller-supplied ``X-Request-Id`` is echoed only when bounded
  and printable; an over-long or control-carrying id is dropped
  for a server-minted one, and no id is echoed verbatim into a
  response header or a log record with a control character in it;
* 404/405 error text never carries a control character from the
  request path (log/header injection through the error body);
* a request the handler refuses for host or content type is
  answered before the body is parsed, so a malformed body cannot
  turn a 403/415 into a 400 or a 500.

Inputs are generated structure-aware: well-formed requests built
from the documented paths and verbs (every served path, a query
string, each of the named verbs plus an unknown one), near-misses
the handler must refuse (a find path with the wrong verb, a
non-JSON content type, a rebound ``Host``, a lying or negative
``Content-Length``, a deep-nested body), a fuzzer-chosen
correlation id (bounded, over-long, control-carrying), and raw junk
bytes.  Seeds come from the documented API shape, not from captured
traffic.
"""

import atexit
import io
import json
import os
import socket
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.server import _MAX_BODY_BYTES, _FindHandler, _FindServer

#: The documented verbs and paths, plus near-misses the handler must
#: refuse through the same JSON envelope.  ``FOO`` and a lowercase
#: verb are not here: the stdlib answers them with its own 501
#: before dispatch, which is the transport, not the envelope.
_METHODS = (
    "GET",
    "POST",
    "PUT",
    "DELETE",
    "PATCH",
    "HEAD",
    "OPTIONS",
    "",
)
_PATHS = (
    "/find",
    "/find-batch",
    "/find-pinned",
    "/score",
    "/band-keys",
    "/scheme",
    "/health",
    "/metrics",
    "/runtime-generation",
    "/find?trace=1",
    "/unknown",
    "/find/",
    "/FIND",
    "/",
    "",
    "/find\x00junk",
    "/find\r\nInjected: yes",
)
_CONTENT_TYPES = (
    "application/json",
    "application/json; charset=utf-8",
    "text/plain",
    "APPLICATION/JSON",
    "",
)
_HOSTS = (
    "127.0.0.1:PORT",
    "localhost:PORT",
    "evil.example:PORT",
    "127.0.0.1",
    "",
)
_REQUEST_IDS = (
    "abc-123",
    "",
    "x" * 64,
    "x" * 65,
    "bad\x00id",
    "bad\r\nid",
    "id with spaces",
)
#: Forbidden control code points, as characters: one C set intersection
#: in place of a per-character ``ord`` scan, same verdict per character.
_CONTROL_CHARS = frozenset(chr(code) for code in (*range(0x20), 0x7F))

#: Canonical well-formed request the keep-alive probe re-sends.
_PROBE_BODY = json.dumps({"source": "mov eax, 1", "candidates": ["mov eax, 1"]}).encode()
#: ``_PROBE_BODY`` at its declared length, built once: the render below
#: joins the request line and headers on every input to reach the same
#: bytes, and only the per-input render must stay per input.
_PROBE_REQUEST = (
    b"POST /score HTTP/1.1\r\n"
    b"Host: 127.0.0.1:1\r\n"
    b"Content-Type: application/json\r\n"
    b"Content-Length: "
    + str(len(_PROBE_BODY)).encode()
    + b"\r\nConnection: keep-alive\r\n\r\n"
    + _PROBE_BODY
)


def _request_bytes(
    method: str,
    path: str,
    *,
    content_type: str,
    host: str,
    request_id: str,
    body: bytes,
    length_override: str | None,
    version: str = "HTTP/1.1",
) -> bytes:
    """Render one raw HTTP/1.1 request from the fuzzer's fields."""
    lines = [f"{method} {path} {version}", f"Host: {host}"]
    if content_type:
        lines.append(f"Content-Type: {content_type}")
    if request_id:
        lines.append(f"X-Request-Id: {request_id}")
    length = str(len(body)) if length_override is None else length_override
    lines.append(f"Content-Length: {length}")
    lines.append("Connection: keep-alive")
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body


def _declared_content_length(text: str) -> int | None:
    """Return the declared length *text* names, or None when refused.

    Mirrors ``server._content_length_parse``: ASCII decimal digits
    only (``int()`` alone accepts ``"+2"``, ``"1_0"`` and non-ASCII
    digits), leading zeros stripped before conversion so a zero-padded
    run past ``int()``'s digit limit still names its small length, and
    a significant run over 19 digits refused outright.  A bare
    ``int(text)`` diverges on both: ``"0" * 5000`` raises ``ValueError``
    here for a length the server reads as 0, misjudging an exactly
    framed request incomplete.
    """
    candidate = text.strip(" \t")
    if not candidate or not candidate.isascii() or not candidate.isdecimal():
        return None
    digits = candidate.lstrip("0") or "0"
    if len(digits) > 19:
        return None
    return int(digits)


def _request_is_complete(
    method: str,
    path: str,
    content_type: str,
    host: str,
    request_id: str,
    body: bytes,
    length_override: str | None,
) -> bool:
    """Return whether the rendered request is well-formed enough to demand an answer.

    Mirrors the harness's own render: a parseable request line, no
    control characters in the head fields that would end the head
    early, and a declared ``Content-Length`` that is a non-negative
    integer covering exactly the bytes sent.  Anything else is a
    request the stdlib may drop before dispatch (transport), which
    the harness still skips; a complete request that gets no answer
    is a handler hang and must fail, not skip.
    """
    if not _is_parseable_request(method, path):
        return False
    # HEAD is judged like any other method: ``_read_response`` reads
    # no body for it (its ``Content-Length`` names a body that never
    # arrives on the wire), so an exactly-framed HEAD is complete.
    # Fields rendered latin-1 in ``_request_bytes`` must be latin-1
    # encodable, or rendering raises before any request is sent; a
    # character above U+00FF in the path, host or length is such an
    # input, not a handler hang.
    for field in (method, path, content_type, host, request_id):
        if any(ch in field for ch in "\r\n\x00"):
            return False
        try:
            field.encode("latin-1")
        except UnicodeEncodeError:
            return False
    if length_override is None:
        return True
    # Mirror ``server._content_length_parse`` via
    # ``_declared_content_length``: counting a refused spelling
    # complete would demand an answer the refusal (or the latin-1
    # render) cannot give in the demanded shape.
    declared = _declared_content_length(length_override)
    if declared is None:
        return False
    return declared == len(body)


def _answer_demandable(
    method: str,
    path: str,
    content_type: str,
    host: str,
    request_id: str,
    body: bytes,
    length_override: str | None,
) -> bool:
    """Return whether a parseable request must be answered at all.

    ``_request_is_complete`` demands an answer only for exactly
    framed requests; every other parseable shape was skipped on a
    dropped connection, so a handler that closed on a bad
    ``Content-Length`` without answering (instead of the documented
    400/413 envelope) passed undetected.  A parseable request whose
    declared length needs no body bytes beyond those sent is
    answered without waiting: an unparseable length is refused
    before any read, a length at or under the bytes sent is read
    from what is already on the wire, and an oversized length is
    refused (413) before any read.  Only a parseable length greater
    than the bytes sent (and not oversized) blocks the handler in
    a read the harness cannot satisfy, so no answer can be
    demanded there.
    """
    if not _is_parseable_request(method, path):
        return False
    for field in (method, path, content_type, host, request_id):
        if any(ch in field for ch in "\r\n\x00"):
            return False
        try:
            field.encode("latin-1")
        except UnicodeEncodeError:
            return False
    if length_override is None:
        return True
    declared = _declared_content_length(length_override)
    if declared is None:
        return True
    return declared <= len(body) or declared > _MAX_BODY_BYTES


def _read_response(stream: io.BufferedReader, method: str = "") -> tuple[int, dict, str] | None:
    """Read one HTTP response; None when the connection drops or stalls.

    *stream* is the connection's one buffered reader (see
    ``test_one_input``): a buffered reader reads ahead of the line it
    returns, so minting a fresh ``makefile`` per response and letting
    it die discards whatever it buffered past the first body's end —
    on a keep-alive connection that is the next response's head, read
    back as a stall (`None`) here.  One reader per connection, closed
    with the connection, keeps every byte in one buffer.
    """
    try:
        status_line = stream.readline()
        if not status_line:
            return None
        parts = status_line.decode("latin-1").split()
        # ``isdigit`` alone admits characters ``int()`` rejects
        # (e.g. "²", U+00B2 in latin-1) and very long digit strings
        # ``int()`` rejects past its digit limit; ASCII digits only.
        if len(parts) < 2 or not parts[1].isascii() or not parts[1].isdigit():
            return None
        try:
            status = int(parts[1])
        except ValueError:
            return None
        headers: dict[str, str] = {}
        while True:
            line = stream.readline()
            if not line or line == b"\r\n":
                break
            if b":" in line:
                name, _, value = line.decode("latin-1").partition(":")
                headers[name.strip().casefold()] = value.strip()
        # ASCII digits only, as in ``server._content_length_parse``
        # (see ``_declared_content_length``): ``int()`` would also
        # accept "+5", "1_0" and non-ASCII digits, mis-sizing the
        # body read off the wire.
        declared_size = _declared_content_length(headers.get("content-length", "0"))
        size = declared_size if declared_size is not None else 0
        # A HEAD answer carries ``Content-Length`` for the body the
        # method would have returned, but no bytes on the wire:
        # reading ``size`` bytes would consume the next response's
        # head (the keep-alive probe) and desync the connection.
        if method == "HEAD":
            size = 0
        raw = stream.read(size) if 0 < size <= _MAX_BODY_BYTES else b""
        return status, headers, raw.decode("utf-8", errors="replace")
    except OSError, ValueError:
        return None


def _is_parseable_request(method: str, path: str, version: str = "HTTP/1.1") -> bool:
    """Mirror the stdlib's request-line gates the harness must not assert on.

    ``BaseHTTPRequestHandler.parse_request`` answers a request line it
    cannot parse with the stdlib's own error (or closes the
    connection) before any handler runs — that is the transport, not
    the handler's envelope, so the harness skips those inputs
    instead of asserting on them.  The verb gate is the same one the
    stdlib applies: an uppercase verb the handler's ``__getattr__``
    answers with 405, any other verb is the stdlib's 501 before the
    handler ever runs.
    """
    if not method or not method.isupper() or not path:
        return False
    if len(f"{method} {path} {version}") > 65536:
        return False
    if version not in ("HTTP/1.1", "HTTP/1.0"):
        return False
    # The verb must name a handler: an uppercase verb the handler
    # does not name is the stdlib's 501 before dispatch, which is
    # the transport, not the envelope.
    if method not in ("GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"):
        return False
    # A NUL in the path ends the request line at parse time: the
    # stdlib truncates there and the handler never sees the rest.
    if "\x00" in path:
        return False
    # A lone CR or LF in the path ends the request line early: the
    # stdlib answers (or drops) a truncated line before dispatch.
    if any(ch in path for ch in "\r\n"):
        return False
    # The stdlib splits the request line on any whitespace
    # (``str.split``), so whitespace inside the path makes a fourth
    # word and it answers 400 "Bad request syntax" and closes the
    # connection before dispatch.  A control such as VT/FF splits the same way
    # yet ``_request_is_complete`` only screened CR/LF/NUL, so it
    # classified those lines complete, demanded a keep-alive probe
    # answer on the closed connection, and failed a correct server.
    return not any(ch.isspace() for ch in path)


def _pick(fdp: atheris.FuzzedDataProvider, pool: tuple[str, ...]) -> str:
    """Return one entry from *pool*, or fuzzer-chosen text in a fifth of runs."""
    if fdp.ConsumeIntInRange(0, 4) == 0:
        return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 32))
    return pool[fdp.ConsumeIntInRange(0, len(pool) - 1)]


def _build_body(fdp: atheris.FuzzedDataProvider) -> bytes:
    """Return a request body: a documented payload, a hostile one, or junk."""
    mode = fdp.ConsumeIntInRange(0, 5)
    if mode == 0:
        return _PROBE_BODY
    if mode == 1:
        return json.dumps({"query": fdp.ConsumeUnicodeNoSurrogates(16), "top_n": 2}).encode()
    if mode == 2:
        depth = fdp.ConsumeIntInRange(2, 2000)
        return f"{'{' * depth}{'\'a\':1' * depth}{'}' * depth}".encode()
    if mode == 3:
        return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 256))
    if mode == 4:
        return json.dumps(
            {
                "source": fdp.ConsumeUnicodeNoSurrogates(16),
                "candidates": [
                    fdp.ConsumeUnicodeNoSurrogates(8) for _ in range(fdp.ConsumeIntInRange(0, 4))
                ],
                "jaccard_floor": fdp.ConsumeIntInRange(0, 2) / 2,
            }
        ).encode()
    return b""


_SERVER: _FindServer | None = None
_SERVER_THREAD: threading.Thread | None = None
_PORT = 0
_PID = -1
_LOCK = threading.Lock()


def _reset_lock_after_fork() -> None:
    """Replace ``_LOCK``/``_CONTROL_LOCK`` with fresh locks in a forked child.

    A child inherits ``_LOCK`` in the state the parent held it at
    the fork: if the fork lands while another thread holds it
    (bind/rebind or ``atexit`` shutdown), only the dead holder can
    release it and every later ``_ensure_server`` in the child
    deadlocks.  The child keeps only the calling thread, so a fresh
    lock loses nothing; the pid check in ``_ensure_server`` remains
    the sole rebind trigger for the inherited server state.
    """
    global _LOCK, _CONTROL_LOCK  # pylint: disable=global-statement
    _LOCK = threading.Lock()
    _CONTROL_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_lock_after_fork)


def _ensure_server() -> tuple[_FindServer, int]:
    """Bind the stateless server once per process; the port is discovered.

    The pid is re-checked on every call: libFuzzer's ``-fork`` pool
    forks workers after the first inputs, and a forked child inherits
    the parent's server object and listening socket but not its
    ``serve_forever`` thread (only the calling thread survives a
    fork).  Reusing the inherited server would send this worker's
    requests to the parent's thread, and an inherited listener with
    no acceptor takes the port with it when the parent exits.  A
    changed pid forgets the inherited server (closing the child's
    copy of its fd; the parent's stays open) and binds a fresh one.

    The listen socket is bound by the constructor, so the port is
    valid before ``serve_forever`` runs; the thread is started and
    only then are the globals published, so a concurrent caller under
    ``_LOCK`` can never observe a half-initialized server.  The
    thread is a daemon only in the sense that ``atexit`` must not
    wait for it: ``_shutdown_server`` drains and joins it at
    interpreter exit, so no handler thread outlives the harness
    silently.
    """
    global _SERVER, _SERVER_THREAD, _PORT, _PID
    with _LOCK:
        pid = os.getpid()
        if _SERVER is not None and pid == _PID:
            return _SERVER, _PORT
        if _SERVER is not None:
            try:
                _SERVER.server_close()
            except OSError:
                pass
            _SERVER = None
        server = _FindServer(("127.0.0.1", 0), _FindHandler)
        server.engine = None
        server.daemon_threads = True
        # Unrestricted Host: the fuzzed hosts above must reach the
        # gates, not be refused by a bind-specific allowlist.
        server.allowed_hosts = frozenset()
        serve_thread = threading.Thread(target=server.serve_forever, daemon=True)
        try:
            serve_thread.start()
        except BaseException:
            # A thread that never started published nothing, so the
            # bound listener is this call's alone to close: leaving
            # it open leaks the socket (and its port) for the rest
            # of the run.  ``server_close`` on a server whose serve
            # thread never ran only closes the listening socket.
            try:
                server.server_close()
            except OSError:
                pass
            raise
        _SERVER = server
        _SERVER_THREAD = serve_thread
        _PORT = int(server.server_address[1])
        _PID = pid
        return server, _PORT


def _shutdown_server() -> None:
    """Stop accepting, drain in-flight requests, then join the serve thread.

    Runs at interpreter exit so a finished fuzz run leaks no bound
    listener and no thread outlives its server.  ``shutdown`` must be
    called from a thread other than the serve thread; ``drain`` waits
    (bounded) for handler threads already answering, and ``join``
    reaps the serve thread itself.  A forked child that inherited
    this server but never rebound drops its copy here without
    calling ``shutdown`` (no serve thread survives the fork to
    answer it) and exits without touching the parent's server.
    """
    global _SERVER, _SERVER_THREAD
    with _LOCK:
        server, thread = _SERVER, _SERVER_THREAD
        _SERVER, _SERVER_THREAD = None, None
        # A forked child inherits ``_SERVER`` (and its atexit handler)
        # but not the serve thread that sets the shutdown-complete
        # event ``shutdown`` waits on, so calling it here blocks
        # forever; the child's inherited copy is dropped, never shut
        # down.  ``_PID`` still names the binding process.
        inherited = server is not None and os.getpid() != _PID
    if server is None or inherited:
        return
    try:
        server.shutdown()
    except Exception:  # pylint: disable=broad-exception-caught  # atexit must not raise
        pass
    try:
        server.drain(timeout=5.0)
    except Exception:  # pylint: disable=broad-exception-caught  # atexit must not raise
        pass
    try:
        server.server_close()
    except Exception:  # pylint: disable=broad-exception-caught  # atexit must not raise
        pass
    if thread is not None:
        thread.join(timeout=5.0)


#: Registered once: registering per rebind would stack one handler per
#: generation, each re-taking ``_LOCK`` at exit for no work.
atexit.register(_shutdown_server)


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


def _check_control() -> None:
    """Assert fixed parseable-complete requests classify, every run.

    Without this control probes that classified every request
    incomplete or unparseable would pass: ``test_one_input``
    returns before any envelope assert on those inputs alone,
    so no live request would ever be judged.  The fixed pair
    covers both answers of each probe.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        body = json.dumps({"source": "mov eax, 1", "candidates": ["mov eax, 1"]}).encode()
        assert _is_parseable_request("POST", "/score"), "control parseable request refused"
        assert _is_parseable_request(
            "POST", "/score", "HTTP/1.0"
        ), "control HTTP/1.0 request refused"
        assert not _is_parseable_request("BAD METHOD", "/score"), "control unparseable accepted"
        # Each refusal branch below needs its own fixed shape: a
        # probe that refused only on that branch (unknown verb,
        # empty field, NUL/CR/LF in the path, an over-long line, a
        # bad version) would otherwise classify every live request
        # parseable while the shapes above still pass, demanding
        # envelopes from transport the stdlib answers itself.
        assert not _is_parseable_request("FOO", "/score"), "control unknown verb accepted"
        assert not _is_parseable_request("", "/score"), "control empty method accepted"
        assert not _is_parseable_request("POST", ""), "control empty path accepted"
        assert not _is_parseable_request(
            "POST", "/score", "HTTP/1.2"
        ), "control bad version accepted"
        assert not _is_parseable_request(
            "POST", "/" + "x" * 65536
        ), "control over-long request line accepted"
        assert not _is_parseable_request(
            "POST", "/score\x00junk"
        ), "control NUL path accepted as parseable"
        assert not _is_parseable_request(
            "POST", "/score\r\njunk"
        ), "control CRLF path accepted as parseable"
        assert _request_is_complete(
            "POST", "/score", "application/json", "127.0.0.1:1", "abc-123", body, None
        ), "control complete request refused"
        # The declared-length lane is the one ``test_one_input``
        # draws most (mode 0 and an exact hit in mode 1): the
        # ``None`` shortcut above returns before the declared
        # comparison, so without this pin a broken exact-length
        # verdict classifies every exactly-framed request
        # incomplete and the keep-alive probe never runs on them.
        assert _request_is_complete(
            "POST",
            "/score",
            "application/json",
            "127.0.0.1:1",
            "abc-123",
            body,
            str(len(body)),
        ), "control declared-length complete request refused"
        assert _answer_demandable(
            "POST",
            "/score",
            "application/json",
            "127.0.0.1:1",
            "abc-123",
            body,
            str(len(body)),
        ), "control declared-length request not demandable"
        assert _answer_demandable(
            "POST", "/score", "application/json", "127.0.0.1:1", "abc-123", body, "0"
        ), "control short-length request not demandable"
        assert not _request_is_complete(
            "POST", "/score", "application/json", "127.0.0.1:1", "abc-123", body, "0"
        ), "control truncated request accepted"
        assert not _request_is_complete(
            "POST",
            "/score",
            "application/json",
            "127.0.0.1:1",
            "abc-123",
            body,
            str(len(body) + 10),
        ), "control over-long request accepted as complete"
        # HEAD is complete when exactly framed: ``_read_response`` reads
        # no body for it (its Content-Length names a body never sent on
        # the wire), so an exactly-framed HEAD must demand an answer; a
        # truncated-length HEAD must not.
        assert _request_is_complete(
            "HEAD", "/score", "application/json", "127.0.0.1:1", "abc-123", body, None
        ), "control HEAD request classified incomplete"
        assert not _request_is_complete(
            "HEAD", "/score", "application/json", "127.0.0.1:1", "abc-123", body, "0"
        ), "control truncated HEAD request classified complete"
        # A whitespace-split request line is the stdlib's 400-close
        # before dispatch, never a complete request: classifying it
        # complete would fail a correct server on the probe below.
        assert not _is_parseable_request(
            "POST", "/K j"
        ), "control whitespace path accepted as parseable"
        assert not _request_is_complete(
            "POST", "/K\x0bj", "application/json", "127.0.0.1:1", "abc-123", body, None
        ), "control whitespace-path request classified complete"
        # A bad length on a parseable line is answered (400/413)
        # without waiting for body bytes, so it must demand an
        # answer; a parseable length past the bytes sent (not
        # oversized) blocks in a read and must not.
        assert _answer_demandable(
            "POST", "/score", "application/json", "127.0.0.1:1", "abc-123", body, "abc"
        ), "control bad-length request not demandable"
        assert _answer_demandable(
            "POST", "/score", "application/json", "127.0.0.1:1", "abc-123", body, "-5"
        ), "control negative-length request not demandable"
        assert not _answer_demandable(
            "POST",
            "/score",
            "application/json",
            "127.0.0.1:1",
            "abc-123",
            body,
            str(len(body) + 10),
        ), "control over-long length request classified demandable"
        assert _answer_demandable(
            "POST",
            "/score",
            "application/json",
            "127.0.0.1:1",
            "abc-123",
            body,
            str(_MAX_BODY_BYTES + 1),
        ), "control oversized-length request not demandable"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    method = _pick(fdp, _METHODS)
    path = _pick(fdp, _PATHS)
    content_type = _pick(fdp, _CONTENT_TYPES)
    host = _pick(fdp, _HOSTS).replace("PORT", "1")
    request_id = _pick(fdp, _REQUEST_IDS)
    body = _build_body(fdp)
    length_mode = fdp.ConsumeIntInRange(0, 4)
    if length_mode == 0:
        length_override = None
    elif length_mode == 1:
        length_override = str(max(0, len(body) + fdp.ConsumeIntInRange(-4, 4)))
    elif length_mode == 2:
        length_override = f"-{fdp.ConsumeIntInRange(1, 1 << 40)}"
    elif length_mode == 3:
        length_override = fdp.ConsumeUnicodeNoSurrogates(8)
    else:
        length_override = str(fdp.ConsumeIntInRange(0, 1 << 30))

    _server, port = _ensure_server()
    if not _is_parseable_request(method, path):
        # The stdlib answers (or drops) an unparsable request line
        # before the handler runs; that is transport, not the
        # envelope, so skip instead of asserting on it.
        return
    complete = _request_is_complete(
        method, path, content_type, host, request_id, body, length_override
    )
    demandable = _answer_demandable(
        method, path, content_type, host, request_id, body, length_override
    )
    if not complete:
        # ``_request_bytes`` renders latin-1; a field (above all a
        # fuzzed Content-Length such as a snowman or an Arabic-Indic
        # digit) carrying a character above U+00FF cannot be rendered
        # at all, and raising here would report the harness, not the
        # handler.  The incomplete request is still sent when it
        # renders, so only the unrenderable shape is skipped.
        try:
            for field in (
                method,
                path,
                content_type,
                host,
                request_id,
                "" if length_override is None else length_override,
            ):
                field.encode("latin-1")
        except UnicodeEncodeError:
            return
    probe = _PROBE_REQUEST
    raw = _request_bytes(
        method,
        path,
        content_type=content_type,
        host=host,
        request_id=request_id,
        body=body,
        length_override=length_override,
    )

    # One connection carries the fuzzed request and the probe: the
    # probe's answer proves the first request drained (or closed)
    # exactly the bytes it declared.
    with (
        socket.create_connection(("127.0.0.1", port), timeout=5) as sock,
        sock.makefile("rb") as stream,
    ):
        sock.sendall(raw)
        first = _read_response(stream, method)
        if first is None:
            if complete or demandable:
                # A complete request — or a parseable request whose
                # length needs no bytes beyond those sent — got no
                # answer: a handler hang/drop, not transport.  Fail
                # loudly instead of skipping (the bad-length lanes
                # are answered 400/413 without waiting for body bytes).
                raise AssertionError(f"no answer to a complete request: {method} {path!r}")
            # The stdlib drops a connection it cannot parse (an
            # empty request line, a host header it refuses, a body
            # the declared length does not cover) before the handler
            # ever runs; that is transport, not the envelope, so
            # skip instead of asserting on it.
            return
        status, headers, text = first
        assert status in (
            200,
            400,
            403,
            404,
            405,
            413,
            415,
            501,
            503,
        ), f"undocumented status {status} for {method} {path!r}"
        # A HEAD answer carries the headers (and the would-be
        # ``Content-Length``) but no body by definition, so neither
        # the JSON-envelope nor the non-empty-payload asserts apply:
        # the status allowlist above is the only body-free check.
        payload: dict = {}
        if method == "HEAD":
            payload = {}
        # /metrics is a pre-rendered Prometheus string, not JSON;
        # every other answer is the JSON envelope, and an HTML page
        # means a stdlib fallback escaped the handler.
        elif status == 200 and path.split("?", 1)[0] == "/metrics":
            assert text.startswith(
                "# HELP resembl_server_up"
            ), f"/metrics answer lost its exposition: {text[:80]!r}"
        else:
            assert text.lstrip().startswith("{"), f"non-JSON answer: {text[:80]!r}"
            try:
                payload = json.loads(text)
            except ValueError as exc:
                raise AssertionError(f"answer is not valid JSON: {text[:80]!r}") from exc
            assert isinstance(payload, dict), f"answer is not a JSON object: {payload!r}"
        if status >= 400 and method != "HEAD":
            assert "error" in payload, f"error answer without the envelope: {payload!r}"
            error_text = str(payload["error"])
            assert not (
                _CONTROL_CHARS & set(error_text)
            ), f"control character in error text: {error_text!r}"
        # A 2xx on the stateless endpoints carries a JSON payload;
        # /metrics is a pre-rendered string exception, asserted below.
        if status == 200 and path.split("?", 1)[0] != "/metrics":
            assert payload, f"empty 2xx answer: {payload!r}"
        # The echoed correlation id is the caller's only when bounded
        # and printable; anything else is server-minted.
        echoed = headers.get("x-request-id", "")
        if echoed:
            assert len(echoed) <= 64, f"echoed an over-long id: {len(echoed)}"
            assert not (_CONTROL_CHARS & set(echoed)), f"echoed a control-carrying id: {echoed!r}"
        if not complete:
            # An incompletely framed request desyncs its own
            # keep-alive tail: the declared length swallowed (or
            # short-read) the probe bytes, so the probe's answer
            # cannot be judged on this connection.  The first
            # answer above was still judged against the envelope.
            return
        sock.sendall(probe)
        second = _read_response(stream)
        if second is None:
            # A closed connection after a refusal is documented
            # (an untrustworthy length closes it); the fuzzed
            # request itself must still have been answered.  A complete
            # request the handler answered on a keep-alive connection
            # must keep that connection reusable: a dropped probe there
            # is a drain/desync fault, not transport, so it fails.
            # HEAD takes no exemption: an exactly framed HEAD drains
            # like any complete request (its answer carries no body
            # bytes, which ``_read_response`` already frames), so a
            # close after one is the same drain fault, not transport.
            if complete:
                raise AssertionError(
                    f"keep-alive probe dropped after complete request: {method} {path!r}"
                )
            return
        probe_status, _probe_headers, probe_text = second
        assert probe_status == 200, (
            f"keep-alive probe answered {probe_status} after {method} {path!r}: "
            f"{probe_text[:80]!r}"
        )
        probe_payload = json.loads(probe_text)
        assert "scores" in probe_payload, f"probe answer lost its shape: {probe_payload!r}"


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
