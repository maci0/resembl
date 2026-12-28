"""A long-lived server that keeps the database warm for instant ``find``.

Every CLI invocation pays ~450 ms of interpreter/library startup; a search
itself is ~1.4 ms.  ``resembl serve`` starts a small HTTP server (stdlib
only) that holds the engine and LSH index warm, and ``find`` automatically
talks to it when it is running — turning the headline warm-find latency from
~450 ms into a few milliseconds.

The server writes a port file (``server_<dbhash>.port`` in the cache dir)
that ``find`` uses to locate it.  Requests run concurrently: each gets its
own SQLAlchemy session against the shared (warm) engine, and SQLite's WAL
mode allows concurrent readers.  The fingerprint migration and the LSH
index build are done once at startup, so serving is read-only in the normal
case.
"""

from __future__ import annotations

import atexit
import functools
import hashlib
import hmac
import json
import logging
import math
import os
import re
import socket
import socketserver
import sys
import threading
import weakref
from collections import OrderedDict
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, col

from .cache import lsh_index_build
from .clock import clock_pinned, monotonic_now
from .config import ResemblConfig
from .core import (
    IndexBuildError,
    IndexMissingError,
    db_reindex,
    snippet_find_matches,
    snippet_matches_payload,
)
from .lsh import band_buckets
from .models import FINGERPRINT_VERSION
from .paths import (
    ascii_fold_lower,
    cache_dir_get,
    db_url_mask,
    port_file_cleanup,
    runtime_manifest_path_get,
    server_port_parse,
    server_port_path,
    sidecar_lock_byte_ensure,
)
from .scoring import (
    MINHASH_SEED,
    code_tokenize,
    minhash_from_tokens,
    minhash_jaccard,
    minhash_pack,
    score_hybrid,
)

logger = logging.getLogger(__name__)


def _seeded_uuid_hex() -> str:
    """Return a hex id drawn from the run's seeded stream when seeded.

    ``RESEMBL_SEED`` (see :mod:`resembl.diagnostics`) pins one generator for
    the whole run; ids drawn from it replay byte-for-byte, so a recorded
    server run can be reproduced.  Unset, fall back to OS randomness — these
    values are correlation ids and a generation marker, not secrets.
    """
    from .diagnostics import SEED_ENV_VAR, sample_randbytes

    seed = os.environ.get(SEED_ENV_VAR)
    # Blank counts as unset, exactly as in sample_rng(): an empty
    # ``RESEMBL_SEED=`` in the environment must not divert ids off the
    # OS-random path, or every request id in the process becomes a draw
    # from the sampling stream while diagnostics reports an OS seed.
    if seed is not None and seed.strip():
        return sample_randbytes(16).hex()
    import uuid

    return uuid.uuid4().hex


#: Version-guarded result cache: key -> (version, payload).  SQLite's
#: ``PRAGMA data_version`` increments on every commit, so a cached result is
#: returned only while the database is unchanged — repeated queries (triage
#: workflows re-checking the same hashes) answer in ~0.1 ms instead of
#: ~1.4 ms, never stale.  The key ends with a digest of the serving engine's
#: full URL (see :func:`_db_cache_id`): one process may run several servers
#: for different databases (tests, embedded callers), and the version counter
#: is per-database — without that final component a hit computed for database
#: A could be served to database B whenever both counters happened to carry
#: the same value.  It starts with :func:`_query_cache_key`, not the query
#: itself, so the entry-count bound is also a memory bound.
#:
#: The version is just the integer counter: the file-fingerprint pair was
#: removed because a replaced file restarts the counter at the same value —
#: the pair did not catch that either (both halves came from the probe
#: connection, so a copy-restore that lands between the two probes reads
#: the old counter with the new file).  The counter alone is the guard;
#: a replaced file is handled by the caller's own restart (see
#: :func:`_db_version`).
_RESULT_CACHE: OrderedDict[tuple, tuple[int | None, dict]] = OrderedDict()
_RESULT_CACHE_MAX = 128
#: Largest payload :func:`_result_cache_put` retains, in characters of
#: checksum and name text.  One request chooses its own ``top_n`` and the
#: name lists behind the matches, so the entry count alone bounds nothing
#: but the number of dicts; this makes the real ceiling
#: ``_RESULT_CACHE_MAX * _RESULT_CACHE_MAX_CHARS`` (32 MiB) instead of an
#: unbounded multiple of it.  A triage find (a handful of matches, short
#: names) is a few hundred characters, so ordinary requests stay cached.
_RESULT_CACHE_MAX_CHARS = 256 * 1024
#: Serializes access to the shared cache: requests run in concurrent
#: handler threads, and OrderedDict is not thread-safe.
_RESULT_CACHE_LOCK = threading.Lock()

#: Maximum concurrent request-handler threads.  ``ThreadingHTTPServer``
#: spawns one thread per accepted connection with no bound, so a client
#: that opens many connections and stalls the request body (or a burst
#: that exhausts the engine pool, whose checkout blocks) accumulated
#: threads without limit for the life of the process — each thread pins
#: its stack, socket and session.  Bounding handler threads to the
#: engine pool size (32 + 64) keeps excess connections in the listen
#: backlog, where they time out, instead of in a thread.
_MAX_HANDLER_THREADS = 96
#: Upper bound on how long the accept loop waits for a handler slot (see
#: :meth:`_FindServer.process_request`).  A slot is held for one request,
#: and one request is bounded by the handler timeout (30 s), so a wait
#: longer than that cannot recover by waiting further; the queued
#: connection is closed instead of wedging the accept loop.
_HANDLER_SLOT_TIMEOUT_SECONDS = 30.0

#: Shape of a ``RESEMBL_SERVE_TOKEN``: an RFC 6750 ``b64token`` (what a
#: client can send verbatim after ``Bearer``), 32 to 256 characters, so a
#: guessable or header-breaking value fails startup instead of serving.
_SERVE_TOKEN_RE = re.compile(r"[A-Za-z0-9._~+/-]+=*")
_SERVE_TOKEN_MIN = 32
_SERVE_TOKEN_MAX = 256


def _query_cache_key(query: str) -> str:
    """Return the result-cache key component standing in for *query*.

    A find's answer is a pure function of the query text and the find
    parameters, so the query alone identifies the cached payload.  The query
    is request-controlled and as large as the body cap (8 MiB), and retaining
    it verbatim made ``_RESULT_CACHE_MAX`` an entry count rather than a
    memory bound: 128 large requests pinned around a gigabyte of key
    strings while their payloads stayed small, and every key stayed resident
    until the LRU evicted it.  The digest is a fixed 64 characters, over the
    exact text the find keys on (not its normalized form, which is a request
    parameter in its own right), and it is the same content-addressing
    primitive :func:`resembl.scoring.string_checksum` already uses for
    snippet checksums.
    """
    return hashlib.sha256(query.encode("utf-8", errors="surrogatepass")).hexdigest()


class _InFlight:
    """The compute lock for one cache key, plus the threads using it.

    Reference-counted so the registry entry can be dropped by the last
    thread to leave; see :func:`_inflight`.
    """

    __slots__ = ("lock", "users")

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.users = 0


#: Per-key compute locks, keyed exactly like :data:`_RESULT_CACHE`.  A
#: miss is recomputed by every concurrent request for that key otherwise:
#: ``serve`` runs one handler thread per connection, so a burst of identical
#: queries (a triage loop fanning out, a client retrying after a slow
#: response) pays the full find N times over and publishes N copies, the
#: last of which wins and evicts the others.  Only the first thread to miss
#: a key computes it; the rest wait here and read the entry it stored.  The
#: registry is keyed the same way as the cache, so it tracks the keys
#: currently being computed and is emptied as they finish, so it cannot
#: outgrow the concurrency the server already allows.
_INFLIGHT: dict[tuple, _InFlight] = {}
_INFLIGHT_LOCK = threading.Lock()


@contextmanager
def _inflight(key: tuple) -> Generator[None]:
    """Hold *key*'s compute lock, joining any thread already computing it.

    The wait is also why the caller re-reads the database version once it
    holds this: the previous request's find ran while we queued, and the
    version sampled before the wait says nothing about the database as it is
    now.
    """
    with _INFLIGHT_LOCK:
        entry = _INFLIGHT.get(key)
        if entry is None:
            entry = _InFlight()
            _INFLIGHT[key] = entry
        entry.users += 1
    try:
        entry.lock.acquire()
    except BaseException:
        # Interrupted while queued (a shutdown signal raises in the waiting
        # thread): this caller never held the compute lock, so undo only
        # its registry claim instead of leaking the count -- a leaked
        # ``users`` keeps the entry registered forever, and every later
        # request for the key queues behind a lock nobody will grant in
        # the right order.  The holder is untouched: it still counts its
        # own claim and releases normally.
        with _INFLIGHT_LOCK:
            entry.users -= 1
            if entry.users == 0:
                del _INFLIGHT[key]
        raise
    try:
        yield
    finally:
        # Decrement and delete under the registry lock first, then release:
        # releasing first let a newcomer acquire the old lock while the
        # holder still counted as a user, after which the holder's exit
        # deleted the registry entry from under the newcomer -- a third
        # thread then built a second lock for the same key and computed in
        # parallel with it, defeating the singleflight.
        with _INFLIGHT_LOCK:
            entry.users -= 1
            if entry.users == 0:
                del _INFLIGHT[key]
        entry.lock.release()


#: One single-connection probe engine per served database, used only by
#: :func:`_db_version`.  Weakly keyed so a disposed engine takes its probe
#: (and the SQLite handle behind it) with it.
_VERSION_PROBES: weakref.WeakKeyDictionary[Engine, Engine] = weakref.WeakKeyDictionary()
#: The probe is one shared connection, so reading it is serialized.
_VERSION_PROBE_LOCK = threading.Lock()

#: Find parameters used *only* when ``_find_one`` is called without a
#: serving server (tests, direct API use): they mirror
#: :class:`ResemblConfig`'s defaults.  Real requests take their defaults
#: from the per-instance ``find_defaults`` of the server that owns the
#: handler thread (see :func:`serve`) — module globals would let a second
#: ``serve`` call retarget an older, still-serving server's threads, exactly
#: the bug ``_FindHandler.engine`` avoids for the engine itself.
_DEFAULT_FIND_PARAMS = ResemblConfig()


def _session_engine(session: Session) -> Engine:
    """Return the engine behind *session* (every caller binds an ``Engine``)."""
    return cast("Engine", session.get_bind())


def _db_version(session: Session) -> int | None:
    """Return a DB-change counter for cache invalidation (SQLite only).

    ``PRAGMA data_version`` is a *per-connection* counter: every connection
    starts its own count and only advances when it observes a commit made by
    a different connection, so the same number means nothing across
    connections.  Probing on the request's pooled connection therefore let a
    connection that had already seen the last commit serve a cached payload
    computed before it to a connection that had not — the guard silently
    stopped guarding as soon as the pool held more than one live connection.
    One shared probe connection per database (see :data:`_VERSION_PROBES`)
    makes the counter advance in step with the file for the whole cache.

    The old file-fingerprint pair did not catch a replaced file either:
    a copy-restore that lands between the counter probe and the file probe
    reads the old counter with the new file, so the pair was no stronger
    than the counter.  The counter is the guard; a database file replaced
    underneath a running server requires that server to restart, which
    teams already do for restores (the port file is re-published then,
    and the result cache's lifetime is the serving generation's).

    ``None`` means "no counter": callers bypass the cache.
    """
    engine = _session_engine(session)
    if engine.dialect.name != "sqlite":
        return None
    url = engine.url
    # A private in-memory database is per-connection, so a probe would read
    # an empty database of its own and report a constant version.  Those
    # engines (tests, embedded callers) go uncached rather than wrong.
    # The file must also be one the probe can actually open: a
    # ``sqlite:///:memory:``-style URL whose database component is a query
    # string or otherwise not a real path cannot be probed, and a constant
    # counter on it would pin stale payloads forever.
    if url.database in (None, "", ":memory:") or url.query:
        return None
    from sqlalchemy.pool import StaticPool
    from sqlmodel import create_engine, text

    with _VERSION_PROBE_LOCK:
        probe = _VERSION_PROBES.get(engine)
        if probe is None:
            # StaticPool keeps every checkout on the same connection; the
            # probe is threaded, so the sqlite3 handle must be shareable.
            probe = create_engine(
                url, poolclass=StaticPool, connect_args={"check_same_thread": False}
            )
            # Tie the probe to the engine it probes: disposing that engine
            # (a server generation, an embedded caller, a test fixture) has to
            # release this handle, not leave it to collection.  The weak key
            # only keeps the probe reachable while the engine is; without this
            # the handle outlived the dispose and kept the database file open,
            # which is a removal failure on Windows and a leak everywhere else.
            event.listen(engine, "engine_disposed", _on_engine_disposed)
            _VERSION_PROBES[engine] = probe
        with probe.connect() as conn:
            return int(conn.execute(text("PRAGMA data_version")).scalar() or 0)


def _version_probe_release(engine: Engine) -> None:
    """Drop and dispose the version probe cached for *engine*, if any.

    The probe is a second engine over the same database, holding its own
    SQLite connection (see :func:`_db_version`).  :class:`_FindServer`'s
    ``server_close`` disposes the engine it owns, but the probe is only
    weakly referenced from the engine, so it survived that dispose and kept
    the handle open until the process collected both.  A process that
    starts and stops servers repeatedly — an embedded caller, a test
    harness — then accumulated one open handle and pool per generation, and
    on Windows the last handle keeps the database file from being removed
    or replaced.  Releasing the probe where the engine is released makes
    the handle's lifetime the engine's lifetime.
    """
    with _VERSION_PROBE_LOCK:
        probe = _VERSION_PROBES.pop(engine, None)
    if probe is not None:
        probe.dispose()


def _on_engine_disposed(engine: Engine) -> None:
    """Release *engine*'s version probe when that engine is disposed.

    Registered when the probe is created (see :func:`_db_version`), so every
    caller that disposes an engine releases the probe it caused — not only
    :class:`_FindServer`, which does it explicitly in ``server_close``.
    """
    _version_probe_release(engine)


class BadRequestError(ValueError):
    """A caller-supplied parameter is unusable; answered as 400 by handlers.

    Raised by :func:`_parse_find_request` so one code path owns the
    validation messages: every bad request answers the same JSON envelope
    (``{"error": ...}``) with a 400 status, whichever endpoint raised it.
    """


@dataclass(frozen=True)
class _FindRequest:
    """Validated find parameters for one request (see :func:`_parse_find_request`)."""

    top_n: int
    threshold: float | None
    normalize: bool
    ngram_size: int
    num_permutations: int
    jaccard_weight: float
    #: ``threshold`` when the caller sent one, else the server's configured
    #: LSH threshold — the index the server built at startup.  Range-checked
    #: and passed to the banding feasibility test.
    effective_threshold: float


def _as_int(value: object, name: str) -> int:
    """Return *value* as an exact integer, or raise :class:`BadRequestError`.

    A count has to be a whole number, and ``int()`` alone does not check
    that: it truncates ``5.9`` to 5 and turns a client's ``2.9`` permutations
    into a valid 2, so the request is answered as though it had said
    something it did not.  Integral floats and numeric strings stay legal
    (``128.0``, ``"128"``); a fractional value, a boolean, NaN or infinity is
    a bad request.
    """
    if isinstance(value, bool):
        raise BadRequestError(f"{name} must be a whole number, got a boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        # Strict ASCII decimal, like ``_content_length_parse``: bare
        # ``int()`` also reads ``"1_28"``, ``"+128"`` and non-ASCII digits
        # (``"١٢٨"``), none of which a JSON client that documents a decimal
        # string (``"3"``) ever sends, so the request would be answered as
        # though it had spelled a number it did not.
        text = value.strip()
        digits = text[1:] if text[:1] == "-" else text
        if digits and digits.isascii() and digits.isdecimal():
            try:
                return int(text)
            except ValueError:
                # A digit run past ``sys.get_int_max_str_digits`` (4300)
                # raises ``ValueError`` from ``int()`` itself: the spelling
                # is well-formed decimal but names no usable count, and a
                # caller that only catches ``BadRequestError`` (e.g.
                # ``/band-keys``) must still answer the clean 400, not 500.
                pass
    raise BadRequestError(f"{name} must be a whole number, got {value!r}")


def _as_float(value: object, name: str) -> float:
    """Return *value* as a float, or raise :class:`BadRequestError`.

    ``float()`` alone is not a type check: it turns a boolean into 1.0/0.0
    and a numeric string into a number, so ``threshold: true`` silently
    searched as 1.0 and ``jaccard_weight: "0.5"`` as 0.5.  The integer
    fields already reject a boolean with :func:`_as_int`; the float fields
    now reject both a boolean and a string with the same clean 400,
    matching ``/score``'s ``jaccard_floor`` which never accepted either.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BadRequestError(f"{name} must be a number, got {value!r}")
    try:
        return float(value)
    except OverflowError as exc:
        # A JSON integer beyond float range (``10**400``) overflows
        # ``float()``; it is a bad request like any other, not a 500.
        raise BadRequestError(f"{name} must be a number, got {value!r}") from exc


def _bands_check(threshold: float, num_permutations: int) -> None:
    """Raise :class:`BadRequestError` unless the banding has at least 2 bands.

    An unbuildable threshold would make a find return zero matches silently.
    """
    from .lsh import banding_params

    try:
        bands, _ = banding_params(threshold, num_permutations)
    except ValueError:
        bands = 1
    if bands < 2:
        raise BadRequestError(
            f"threshold {threshold} is too high for "
            f"{num_permutations} permutations (fewer than 2 bands)"
        )


def _parse_find_request(body: dict, params: ResemblConfig) -> _FindRequest:
    """Validate *body*'s find parameters, or raise :class:`BadRequestError`.

    *params* supplies the serving server's configured defaults for values
    absent from *body*; direct callers without a server get plain
    :class:`ResemblConfig` defaults.
    """
    # An explicit JSON ``null`` means "not provided", exactly like an absent
    # key: dict.get's default only fires on missing keys, so a null would
    # crash int()/float() (and flip ``normalize`` to False) instead of using
    # the configured default.
    provided = {k: v for k, v in body.items() if v is not None}
    if "normalize" in provided and not isinstance(provided["normalize"], bool):
        # ``bool()`` is not a type check: a JSON string ``"false"`` is truthy
        # and the request silently searched the normalized corpus, so a
        # client asking for the opposite of what it sent got a 200 with the
        # wrong matches.  The other typed fields reject a wrong type with the
        # same clean 400; this one now does too.
        raise BadRequestError("normalize must be a boolean")
    try:
        top_n = _as_int(provided.get("top_n", params.top_n), "top_n")
        # Coerce inside the same guard as the numeric fields: a JSON string
        # threshold ("0.9") must answer the clean bad-request payload, not
        # raise TypeError at the range check below and surface as a 500
        # echoing internal error text.
        threshold_raw = provided.get("threshold", params.lsh_threshold)
        threshold = _as_float(threshold_raw, "threshold") if threshold_raw is not None else None
        normalize = bool(provided.get("normalize", True))
        ngram_size = _as_int(provided.get("ngram_size", params.ngram_size), "ngram_size")
        num_permutations = _as_int(
            provided.get("num_permutations", params.num_permutations), "num_permutations"
        )
        jaccard_weight = _as_float(
            provided.get("jaccard_weight", params.jaccard_weight), "jaccard_weight"
        )
    except BadRequestError:
        # A whole-number count already failed :func:`_as_int`; its message
        # names the value, so keep it instead of the generic one below.
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        # A non-numeric parameter is a bad request, answered with a clean 400
        # instead of letting int()/float() raise inside the handler, which
        # would surface as a 500 echoing the exception text.  JSON's
        # ``Infinity`` / ``1e400`` parse to float infinity and ``int()`` on
        # those raises OverflowError (not TypeError/ValueError) — without it
        # in this tuple such a request leaked a 500 with internal error text.
        raise BadRequestError(
            "top_n, ngram_size, num_permutations must be whole numbers; "
            "threshold and jaccard_weight must be numbers"
        ) from exc
    # Same rule as the other integer fields, and the same reason the config
    # layer bounds ``top_n`` at 1 (``config.VALUE_BOUNDS``): a zero or
    # negative value truncates every ranking to nothing, so the response says
    # "no matches" where the caller asked for some.  Left unchecked, a typo
    # read as a working search that found nothing.
    if top_n < 1:
        raise BadRequestError("top_n must be at least 1")
    # Range-check the threshold up front: :class:`ResemblLSH` rejects values
    # outside [0.0, 1.0] anyway, so without this every out-of-range request
    # surfaced as a 500 leaking that internal error instead of a clean one.
    # (NaN fails both comparisons and is rejected too.)
    # An omitted ``threshold`` means "search the way this server is
    # configured", which is the *served* threshold and not the module
    # default: the server built its index for ``params.lsh_threshold`` and
    # the check below refuses anything else.  Defaulting to the module
    # constant instead answered 400 to a plain ``{"query": ...}`` request
    # on every server configured with anything other than 0.5, naming the
    # client's own omission as the mismatch.
    effective_threshold = threshold if threshold is not None else params.lsh_threshold
    if not 0.0 <= effective_threshold <= 1.0:
        raise BadRequestError(f"threshold {effective_threshold} is not in [0.0, 1.0]")
    # Same range rule as the threshold: score_hybrid documents the weight as a
    # 0-1 balance, and an unvalidated NaN/Infinity weight made every hybrid
    # score NaN — corrupting the top-n ranking comparisons (NaN never
    # compares) and serializing as a bare ``NaN`` token, which no external
    # JSON parser accepts.  (NaN fails both comparisons and is rejected too.)
    if not 0.0 <= jaccard_weight <= 1.0:
        raise BadRequestError(f"jaccard_weight {jaccard_weight} is not in [0.0, 1.0]")
    # Bound the request-supplied permutation count before anything derives
    # state from it: fingerprint construction and banding allocate memory
    # proportional to *num_permutations*, and ``minhash_new`` caches one
    # MinHash template per distinct count for the life of the process.
    # Unbounded, a script cycling values grows the warm server without
    # limit (and a single absurd value tries a multi-GB allocation).
    # The cap is the same one used to validate stored blobs
    # (``scoring.MAX_NUM_PERM``, "real configurations use 64-128").
    from .scoring import MAX_NUM_PERM

    if not 2 <= num_permutations <= MAX_NUM_PERM:
        raise BadRequestError(f"num_permutations must be between 2 and {MAX_NUM_PERM}")
    # Same degenerate-fingerprint guard as the CLI's find validation: an
    # ``ngram_size`` below 1 does not crash, it silently makes every snippet
    # match every other one (all shingles collapse to the empty token tuple).
    # The upper bound matches the config layer: shingle construction
    # allocates one slice per window position, so an unbounded value turns
    # a large query into quadratic memory. The cap is enforced here as
    # well as in ``config.VALUE_BOUNDS`` so a programmatically built
    # ``ResemblConfig`` cannot reach the allocation unchecked.
    from .config import MAX_NGRAM_SIZE

    if ngram_size < 1:
        raise BadRequestError("ngram_size must be at least 1")
    if ngram_size > MAX_NGRAM_SIZE:
        raise BadRequestError(f"ngram_size must be at most {MAX_NGRAM_SIZE}")
    # The response is bounded too, not just the work: a top_n large enough to
    # name the whole corpus turns one unauthenticated request into a complete
    # export of the snippet table.
    if top_n > _MAX_TOP_N:
        raise BadRequestError(f"top_n must be at most {_MAX_TOP_N}")
    # (The thin client cannot run the banding search without losing its
    # ~50 ms startup, so the server is the right place.)
    _bands_check(effective_threshold, num_permutations)
    # The served index is built once, at startup, for a single
    # (threshold, ngram_size, num_permutations) triple; a request naming a
    # different one cannot be answered from it.  Honouring it would rebuild
    # the whole index from inside a request thread — dropping the shared
    # ``lsh_bucket`` table and repopulating it, or reindexing every
    # fingerprint — while the other handler threads query that same table.
    # Two such requests interleave into an index that ``lsh_meta`` advertises
    # as complete while most of its rows are missing, so every later find
    # silently returns a fraction of its matches and nothing ever rebuilds
    # it.  Answering 400 keeps the warm process read-only; the parameters
    # change with a restart.
    from .lsh import lsh_meta_matches

    if ngram_size != params.ngram_size or not lsh_meta_matches(
        (params.lsh_threshold, params.num_permutations), effective_threshold, num_permutations
    ):
        raise BadRequestError(
            "this server searches with threshold "
            f"{params.lsh_threshold}, ngram_size {params.ngram_size} and "
            f"num_permutations {params.num_permutations}; restart it with "
            "those settings to search differently"
        )
    return _FindRequest(
        top_n=top_n,
        threshold=threshold,
        normalize=normalize,
        ngram_size=ngram_size,
        num_permutations=num_permutations,
        jaccard_weight=jaccard_weight,
        effective_threshold=effective_threshold,
    )


#: Per-engine cache ids: an engine's URL is immutable for its lifetime, so
#: the SHA-256 of its unmasked render is computed once instead of on every
#: find (a ``/find-batch`` pays it per query).  Weak keys: a discarded
#: engine must not pin its entry (and the rendered URL hash) forever.
_DB_CACHE_IDS: weakref.WeakKeyDictionary[Engine, str] = weakref.WeakKeyDictionary()
_DB_CACHE_IDS_LOCK = threading.Lock()


def _db_cache_id(engine: Engine) -> str:
    """Return the result-cache key component identifying *engine*'s database.

    A masked URL collapses distinct databases that differ only in the
    password onto one key, so a payload computed for one
    tenant's corpus could be served to another whenever their version
    counters matched.  Hash the unmasked URL instead: credentials never
    appear verbatim in the key, yet different passwords keep distinct keys.
    """
    with _DB_CACHE_IDS_LOCK:
        cached = _DB_CACHE_IDS.get(engine)
    if cached is not None:
        return cached
    digest = hashlib.sha256(
        engine.url.render_as_string(hide_password=False).encode("utf-8", errors="surrogatepass")
    ).hexdigest()
    with _DB_CACHE_IDS_LOCK:
        _DB_CACHE_IDS[engine] = digest
    return digest


def _find_one(
    session: Session,
    body: dict,
    query: str,
    params: ResemblConfig | None = None,
    request: _FindRequest | None = None,
) -> dict:
    """Run one find, served from the version-guarded cache when possible.

    Raises :class:`BadRequestError` for unusable parameters; handlers turn
    that into the 400 error envelope.  *request*, when given, is the
    already-validated parameter set for this batch: ``/find-batch``
    validates once for the whole request instead of re-parsing identical
    parameters per query.
    """
    if request is None:
        params = params if params is not None else _DEFAULT_FIND_PARAMS
        request = _parse_find_request(body, params)
    db_id = _db_cache_id(_session_engine(session))
    key = (
        _query_cache_key(query),
        request.top_n,
        request.threshold,
        request.normalize,
        request.ngram_size,
        request.num_permutations,
        request.jaccard_weight,
        db_id,
    )
    version = _db_version(session)
    if version is None:
        # No version counter for this backend: the cache cannot tell a stale
        # entry from a current one, so the find always runs.
        return _find_uncached(session, query, request)
    cached = _result_cache_get(key, version)
    if cached is not None:
        return cached
    with _inflight(key):
        # Re-sampled, not carried over: the wait above let the thread ahead
        # run a full find, and a write committed during it.  A payload
        # computed for the older version would be filed under it and thrown
        # away on the next read, and a cached payload for that version may
        # describe rows the database has since changed.
        version = _db_version(session)
        if version is None:  # pragma: no cover - the dialect cannot change mid-call
            return _find_uncached(session, query, request)
        cached = _result_cache_get(key, version)
        if cached is not None:
            return cached
        # A long-lived session (a ``/find-batch`` handles up to 1000 queries
        # on one session) holds its read snapshot for the whole batch: a
        # writer that commits mid-batch advances the probe's counter but
        # stays invisible to this session's reads.  Filing under the
        # post-compute counter would then serve pre-write results as
        # current.  Start a fresh snapshot so the find reads the same
        # database state the filed version describes — the find already
        # commits (cold-start build), so ending its transaction first is
        # the only way the re-sampled version and the payload agree.
        session.rollback()
        payload = _find_uncached(session, query, request)
        # A commit after the query must not label its old payload with a new
        # version. Cold-start index commits skip this cache write too; the
        # next stable find can populate it.
        if _db_version(session) == version:
            _result_cache_put(key, version, payload)
        return payload


#: The ``503`` body of a find whose index another process dropped, or whose
#: fingerprints it left stale: a request never rebuilds (POST is read-only).
_INDEX_MISSING = "index missing; restart or reindex"


def _find_uncached(session: Session, query: str, request: _FindRequest) -> dict:
    """Run one find and serialize it, bypassing the result cache.

    Raises :class:`IndexMissingError` instead of rebuilding a missing index.
    """
    num_candidates, matches = snippet_find_matches(
        session,
        query,
        top_n=request.top_n,
        threshold=request.threshold,
        normalize=request.normalize,
        ngram_size=request.ngram_size,
        num_permutations=request.num_permutations,
        jaccard_weight=request.jaccard_weight,
        build_missing=False,
    )
    return snippet_matches_payload(num_candidates, matches)


def _copy_payload(payload: dict) -> dict:
    """Copy a find payload's mutable shape (one level + the names lists).

    ``copy.deepcopy`` walks the whole object graph with a memo dict per
    call; the payload is a fixed two-key dict whose matches are
    ``{checksum, names, score}`` dicts, so the copy is built field by
    field.  Measured ~10x faster than ``deepcopy`` on a 100-match
    payload, which is the hot path (every cache hit and every ``put``).
    Strings and floats are immutable and shared, not copied.
    """
    return {
        "lsh_candidates": payload["lsh_candidates"],
        "matches": [
            {
                "checksum": match["checksum"],
                "names": list(match["names"]),
                "score": match["score"],
            }
            for match in payload["matches"]
        ],
    }


def _result_cache_get(key: tuple, version: int | None) -> dict | None:
    """Return the cached payload for *key* if it was built at *version*."""
    with _RESULT_CACHE_LOCK:
        entry = _RESULT_CACHE.get(key)
        if entry is None or entry[0] != version:
            # Counted here rather than at the call sites: a request looks the
            # key up twice when it queues behind another thread, and both
            # lookups are what the cache's cost is made of.
            _METRICS.record_cache_lookup(hit=False)
            return None
        _RESULT_CACHE.move_to_end(key)
        _METRICS.record_cache_lookup(hit=True)
        # Copy on the way out: the caller holds the returned dict past the
        # lock (handlers serialize it, batch merges it), so sharing the
        # stored dict would let one request's mutation -- or a later
        # in-place update -- corrupt every subsequent hit for the key.
        return _copy_payload(entry[1])


def _payload_chars(payload: dict) -> int:
    """Return the characters a find payload retains (checksums and names)."""
    return sum(
        len(match["checksum"])
        + len(repr(match.get("score", 0.0)))
        + sum(len(name) for name in match["names"])
        for match in payload["matches"]
    )


def _result_cache_put(key: tuple, version: int | None, payload: dict) -> None:
    """Store *payload* for *key* at *version*, evicting past the cap.

    A payload larger than :data:`_RESULT_CACHE_MAX_CHARS` is not stored at
    all.  :data:`_RESULT_CACHE_MAX` bounds the number of entries, and the
    key is a fixed-size digest, so the entry count *was* the whole memory
    bound — but an entry's size is set by the request: ``top_n`` reaches
    :data:`_MAX_TOP_N` and every match carries its snippet's whole name
    list, so 128 large finds over richly named snippets pin hundreds of
    megabytes of strings until the LRU happens to walk past them.  Refusing
    the oversized entry leaves the cache correct and merely not warm for
    that request; a repeated big find is the one a client is least likely
    to make.
    """
    if _payload_chars(payload) > _RESULT_CACHE_MAX_CHARS:
        return
    # Copy on the way in: the caller keeps (and may mutate) the dict it
    # computed, so storing it by reference would let that later mutation
    # rewrite what the cache answers for the key.
    stored = _copy_payload(payload)
    with _RESULT_CACHE_LOCK:
        _RESULT_CACHE[key] = (version, stored)
        _RESULT_CACHE.move_to_end(key)
        while len(_RESULT_CACHE) > _RESULT_CACHE_MAX:
            _RESULT_CACHE.popitem(last=False)


def _result_cache_release(db_id: str) -> None:
    """Drop every cached payload built for the database *db_id*.

    The cache is process-wide and its keys end with the serving engine's
    URL, so a stopped server generation's entries outlived the engine that
    produced them until the LRU evicted them.  Releasing them where the
    engine is released (see :meth:`_FindServer.server_close`) keeps the
    cache's lifetime the serving generation's, not the process's.
    """
    with _RESULT_CACHE_LOCK:
        stale = [key for key in _RESULT_CACHE if key[-1] == db_id]
        for key in stale:
            del _RESULT_CACHE[key]


#: Maximum accepted request body (8 MiB — orders of magnitude above any real
#: find/batch payload).  A bound keeps a local process from making the server
#: allocate unbounded memory per request, and negative or non-numeric
#: Content-Length values are rejected instead of hanging the handler thread
#: reading until EOF.
_MAX_BODY_BYTES = 8 * 1024 * 1024

#: Maximum number of queries one ``/find-batch`` request may carry.  The
#: endpoint runs one find per entry on a single connection, so an unbounded
#: list turns one request into unbounded work; callers with more split the
#: input (the CLI's ``find-batch`` reads a file of any size, in chunks).
#: Public because the chunking client needs the same number, and a caller
#: outside this module cannot honor a private constant.
MAX_BATCH_QUERIES = 1000

#: Largest ``/score`` ``source`` or candidate, in UTF-8 bytes.  The text ratio
#: is quadratic in length and its handler thread goes on after the caller gives
#: up, so the bound is on each text, not only on the body.  At this size one pair
#: is :data:`MAX_SCORE_WORK`.  Public for callers that split input.
MAX_SCORE_TEXT_BYTES = 256 * 1024

#: Largest ``/score`` request work: ``source`` UTF-8 bytes times the candidates'
#: total UTF-8 bytes.  ``fuzz.ratio`` CPU is proportional to that product, about
#: 0.024 s per 2**30 on the 2026-12-09 probe (two listings that differ on every
#: line), so a request at the bound is about 1.5 s of CPU; a 1 MiB pair was 25 s.
#: Public for callers that split candidates across requests.
MAX_SCORE_WORK = 1 << 36

#: Largest ``top_n`` one request may ask for.  Every other find parameter is
#: range-checked, and without this one ``POST /find`` answers the whole corpus:
#: ``top_n`` is the only parameter that grows the response itself (one row per
#: match) rather than the work behind it, so an unauthenticated request naming
#: a huge value walks every LSH candidate, Levenshtein-scores it, and returns
#: it.  A caller that wants more splits its query.  ``--top-n`` is not capped
#: to match, since its config range has no upper bound: a larger value is
#: answered 400 and the CLI falls back to its in-process path.
_MAX_TOP_N = 1000

#: Host names a loopback bind answers to.  A request carrying any other
#: ``Host`` reached a loopback port the browser resolved by rebinding an
#: attacker-controlled name onto 127.0.0.1, so the header, not the peer
#: address, is what identifies the origin of such a request.
_LOOPBACK_NAMES = ("127.0.0.1", "localhost", "::1")


def _loopback_allowed_hosts(host: str, port: int) -> frozenset[str]:
    """Return the ``Host`` values a server bound to *host* may answer.

    Empty for any bind that is not loopback: a server on a routable interface
    is reached by whatever name resolves to it, which the server cannot know
    in advance, and a check would refuse legitimate clients instead of
    protecting them. A loopback bind admits its exact IP literal and the fixed
    local names below, closing the rebinding path without admitting siblings.
    """
    # ASCII-only fold: ``casefold`` maps the long s (U+017F) to s, so a
    # bind spelled with the long s would read as loopback here while the socket
    # layer that resolves it does not. The Go service applies the same
    # ASCII-only rule to its loopback name check.
    is_loopback = ascii_fold_lower(host) == "localhost"
    if not is_loopback:
        try:
            import ipaddress

            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        return frozenset()
    allowed: set[str] = set()
    for name in _LOOPBACK_NAMES:
        # HTTP/1.1 carries the port in the header (all but 80), and an IPv6
        # literal is bracketed there; the bare form covers a client that omits
        # the port.
        literal = f"[{name}]" if ":" in name else name
        allowed.update({f"{literal}:{port}", literal, f"{name}:{port}"})
    if ascii_fold_lower(host) != "localhost":
        literal = f"[{host}]" if ":" in host else host
        allowed.update({literal, f"{literal}:{port}"})
    return frozenset(allowed)


#: C0 and DEL, dropped from a logged request line so a crafted path cannot
#: end the record and append forged lines to the log.
_LOG_CONTROL_CHARS = dict.fromkeys([*range(0x20), *range(0x7F, 0xA0), 0x2028, 0x2029])


def _content_length_parse(value: str) -> int:
    """Read an HTTP Content-Length containing only ASCII decimal digits."""
    value = value.strip(" \t")
    if not value or not value.isascii() or not value.isdecimal():
        raise ValueError("invalid Content-Length")
    # Strip leading zeros before the conversion: ``int()`` refuses a
    # digit run past ``sys.get_int_max_str_digits`` (4300) even when the
    # zeros are padding around a small length, and a run of genuine
    # digits that long names a length no body cap admits, so both map
    # to the same refusal without materializing an unbounded integer.
    digits = value.lstrip("0") or "0"
    if len(digits) > 19:
        raise ValueError("invalid Content-Length")
    return int(digits)


def _has_lone_surrogate(text: str) -> bool:
    """Whether *text* carries a lone surrogate half (U+D800-U+DFFF).

    ``json.loads`` decodes a ``\\udcff`` escape into a lone surrogate that
    no byte on the wire ever spelled: it is not valid UTF-8 text, but
    ``normalize_unicode`` passes it through and every fingerprint hashes it
    with ``surrogatepass``, so a query the CLI refuses as "not valid UTF-8"
    would be searched here instead.  The CLI (``resembl find``, ``find-batch``'s
    predecessor paths, and the thin client) rejects the same value, so the
    server must too — otherwise the same bytes mean two different things on
    two paths to the same corpus.
    """
    # A strict UTF-8 encode fails exactly on a lone surrogate half (every
    # other code point is encodable), so the C encoder scans the whole
    # string at ~0.5 ns/char where the per-character Python loop above
    # cost ~39 ns/char; this runs on every text field of every request.
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return True
    return False


def _query_field_error(query: object) -> str | None:
    """Return why *query* is unusable as a find, or None when it is fine.

    One rule for both endpoints: ``/find`` answers it as the request's only
    ``400``, and ``/find-batch`` carries it on that query's entry.  A blank
    query is refused for the reason ``resembl find`` refuses one: it
    fingerprints to an empty token set, so the endpoint would answer ``200``
    with no matches and a client would read that as "this snippet has no
    duplicates" rather than as a request that searched for nothing.
    """
    if not isinstance(query, str):
        return "query must be a string"
    if _has_lone_surrogate(query):
        return "query input is not valid UTF-8"
    if not query.strip():
        return "query must not be empty"
    return None


def _texts_field(body: dict, name: str) -> list[str]:
    """Return ``body[name]`` as a list of strings, or raise :class:`BadRequestError`.

    Bounded by :data:`MAX_BATCH_QUERIES` for the reason ``/find-batch`` is:
    each entry is fingerprinted, so the list length is the request's work.
    """
    texts = body.get(name)
    if name not in body:
        raise BadRequestError(f"bad request: '{name}' is required")
    if not isinstance(texts, list):
        raise BadRequestError(f"{name} must be a list of strings")
    if len(texts) > MAX_BATCH_QUERIES:
        raise BadRequestError(f"{name} must hold at most {MAX_BATCH_QUERIES} entries")
    if not all(isinstance(text, str) for text in texts):
        raise BadRequestError(f"{name} must hold only strings")
    if any(_has_lone_surrogate(text) for text in texts):
        raise BadRequestError(f"{name} input is not valid UTF-8")
    return texts


def _text_fingerprint(text: str, request: _FindRequest) -> bytes:
    """The packed MinHash of *text* under the request's fingerprint settings.

    The same tokenization and shingling ``snippet_prepare`` stores for a
    snippet, so a caller's text and the served corpus compare alike.
    """
    tokens = code_tokenize(text, normalize=request.normalize)
    return minhash_pack(minhash_from_tokens(tokens, request.ngram_size, request.num_permutations))


#: The element hash :class:`resembl.minhash.MinHash` folds shingles with:
#: the first 32 bits of SHA-1, little-endian.  Named in the scheme so a
#: reader can tell which family the fingerprint belongs to.
_SCHEME_HASH = "sha1-le32"

#: A fixed listing fingerprinted into every scheme id.  It has a label,
#: registers, immediates, a memory operand and a rare instruction, so a change
#: to tokenization, normalization or shingle weighting moves its fingerprint
#: (and the id) even when no parameter and no version changed.
_SCHEME_PROBE = (
    "probe_top:\n"
    "  push ebp\n"
    "  mov ebp, esp\n"
    "  mov eax, dword ptr [ebp+0x8]\n"
    "  cpuid\n"
    "  add eax, 5\n"
    "  jnz probe_top\n"
    "  pop ebp\n"
    "  ret"
)

#: Hex digits of the SHA-256 kept as the scheme id.
_SCHEME_ID_HEX = 32

#: Memoized probe fingerprints and scheme ids, keyed by the inputs that
#: determine them.  The probe fingerprint depends only on ``normalize``,
#: ``ngram_size`` and ``num_permutations`` (plus the module-level seed and
#: weighting functions, which a test may patch), and the scheme id on the
#: canonical fields.  Both are recomputed on every request that answers a
#: ``scheme`` member (``/scheme``, ``/score``, ``/band-keys``); the probe
#: lex + fingerprint cost ~0.6 ms against a whole warm find's ~1.4 ms, so
#: re-deriving it per request was a large share of those endpoints' CPU.
#: The caches are bounded (see ``_SCHEME_CACHE_MAX`` and the template
#: cache's own cap): a client cycling parameters cannot grow process
#: memory without limit, and no entry survives a seed/weighting change
#: that empties the template cache (see ``_scheme_probe_packed``).
_SCHEME_PROBE_CACHE: dict[tuple[bool, int, int], bytes] = {}
_SCHEME_ID_CACHE: dict[str, str] = {}
_SCHEME_CACHE_MAX = 128

#: The seed the probe cache was keyed under.  A patched ``MINHASH_SEED``
#: (tests do this; production never changes it) forks every fingerprint,
#: so the caches are dropped whenever it differs.  ``None`` until the
#: first probe is computed.  A patched shingle weighting (also test-only)
#: changes the fingerprint without changing the seed, so the caches are
#: keyed on the weighting function object as well: an unpatched call
#: always resolves to the same function, a patched one to a different
#: object, and either switch misses and recomputes.
_SCHEME_PROBE_GENERATION: tuple[int, object] | None = None

#: Serializes the scheme caches above: handler threads run one per request,
#: and ``/scheme``/``/score``/``/band-keys`` all reach them concurrently.
#: The cap check-then-insert and the eviction's ``next(iter(...))`` raced on a
#: plain dict (``RuntimeError: dictionary changed size during iteration``,
#: caches growing past the cap), and a generation switch's ``clear()`` could
#: interleave with another thread's probe lookup so it computed under the old
#: seed yet published under the new one.  Held only for dict operations and
#: the generation check, never across lexing, fingerprinting or hashing, so
#: concurrent misses still overlap (duplicate computation, as before, but
#: never a torn cache).
_SCHEME_CACHE_LOCK = threading.Lock()


def _scheme_probe_packed(normalize: bool, ngram_size: int, num_perm: int) -> bytes:
    """Return the packed probe fingerprint for these fingerprint inputs.

    Memoized per ``(normalize, ngram_size, num_permutations)``: the probe
    listing never changes, so the fingerprint is a pure function of the
    three inputs, the process seed and the shingle weighting.  When the
    seed or weighting changes, both caches are dropped instead of serving
    ids computed under the old regime.
    """
    global _SCHEME_PROBE_GENERATION
    from .scoring import _shingle_weight_tokens

    generation = (MINHASH_SEED, _shingle_weight_tokens)
    key = (normalize, ngram_size, num_perm)
    with _SCHEME_CACHE_LOCK:
        if generation != _SCHEME_PROBE_GENERATION:
            _SCHEME_PROBE_CACHE.clear()
            _SCHEME_ID_CACHE.clear()
            _SCHEME_PROBE_GENERATION = generation
        packed = _SCHEME_PROBE_CACHE.get(key)
    if packed is None:
        tokens = code_tokenize(_SCHEME_PROBE, normalize=normalize)
        packed = minhash_pack(minhash_from_tokens(tokens, ngram_size, num_perm))
        with _SCHEME_CACHE_LOCK:
            # A generation switch may have cleared the caches while this
            # thread computed outside the lock; publish only into the
            # generation the value was computed under.
            if generation == _SCHEME_PROBE_GENERATION:
                if len(_SCHEME_PROBE_CACHE) >= _SCHEME_CACHE_MAX:
                    _SCHEME_PROBE_CACHE.pop(next(iter(_SCHEME_PROBE_CACHE)))
                _SCHEME_PROBE_CACHE[key] = packed
    return packed


def _scheme_id(canonical: str) -> str:
    """Return the id of the scheme whose fields are the JSON *canonical*.

    The digest covers the fields and what they produce: the probe listing's
    packed fingerprint and, for a band layout, its band keys.  Two schemes
    share an id only when they name the same parameters and compute the same
    bytes from them.

    Memoized on the canonical string (bounded, ``_SCHEME_CACHE_MAX``
    entries) with the probe fingerprint memoized separately: the common
    case is one parameter set repeated for the life of the process, and
    the cache is keyed on the exact fields hashed, so a changed
    ``version`` or ``seed`` field is a different key and never reuses an
    id.  The id cache entry is dropped whenever the probe cache is
    (see ``_scheme_probe_packed``), so a changed *weighting* under
    identical fields recomputes here too.
    """
    fields = json.loads(canonical)
    # Resolve the probe first: it owns generation invalidation (a seed or
    # weighting change drops this cache), so a hit here is only served
    # after that check has run for these fields.
    packed = _scheme_probe_packed(
        fields["normalize"], fields["ngram_size"], fields["num_permutations"]
    )
    with _SCHEME_CACHE_LOCK:
        cached = _SCHEME_ID_CACHE.get(canonical)
        if cached is not None:
            return cached
        generation = _SCHEME_PROBE_GENERATION
    num_perm = fields["num_permutations"]
    digest = hashlib.sha256(canonical.encode("utf-8"))
    digest.update(packed)
    if "bands" in fields:
        keys = band_buckets(packed, num_perm, fields["bands"], fields["rows"])
        digest.update(",".join(keys).encode("ascii"))
    scheme_id = digest.hexdigest()[:_SCHEME_ID_HEX]
    with _SCHEME_CACHE_LOCK:
        # Same generation guard as the probe publish: a seed/weighting
        # switch that cleared the caches mid-computation must not let this
        # thread republish an id computed under the old regime.
        if generation == _SCHEME_PROBE_GENERATION:
            if len(_SCHEME_ID_CACHE) >= _SCHEME_CACHE_MAX:
                _SCHEME_ID_CACHE.pop(next(iter(_SCHEME_ID_CACHE)))
            _SCHEME_ID_CACHE[canonical] = scheme_id
    return scheme_id


def _scheme_payload(
    request: _FindRequest, bands: int | None = None, rows: int | None = None
) -> dict:
    """Return the fingerprint scheme *request* computes with, plus its ``id``.

    Fingerprints, scores and band keys are comparable only within one scheme:
    the fingerprint version (algorithm, tokenization and normalization), the
    permutation seed and hash, ``num_permutations``, ``ngram_size``,
    ``normalize``, and for band keys the ``bands`` x ``rows`` layout.  A change
    to any of them changes ``id`` (see :func:`_scheme_id`).
    """
    fields: dict[str, Any] = {
        "version": FINGERPRINT_VERSION,
        "hash": _SCHEME_HASH,
        "seed": MINHASH_SEED,
        "num_permutations": request.num_permutations,
        "ngram_size": request.ngram_size,
        "normalize": request.normalize,
    }
    if bands is not None and rows is not None:
        fields |= {"bands": bands, "rows": rows}
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"))
    return {"id": _scheme_id(canonical), **fields}


def _scheme_get_payload(body: dict, params: ResemblConfig) -> dict:
    """Answer ``GET /scheme``: the scheme a ``/score`` with *params* defaults uses.

    *body* is empty (a ``GET`` carries none); the signature is the one
    ``_handle_computed`` calls.
    """
    return {"scheme": _scheme_payload(_parse_find_request(body, params))}


def _score_payload(body: dict, params: ResemblConfig) -> dict:
    """Answer ``POST /score``: ``source`` scored against each of ``candidates``.

    Each score is ``score_hybrid`` of the MinHash Jaccard and
    ``rapidfuzz.fuzz.ratio`` (0 to 100, unrounded), in request order.  A
    candidate whose Jaccard is below ``jaccard_floor`` is ``None`` without the
    ratio.  A blank candidate has no structure: it scores 0, or ``None`` under
    a positive floor.  The find parameters (*params* defaults) are validated
    as ``/find`` validates them.  Raises :class:`BadRequestError`.
    """
    source = body.get("source")
    if "source" not in body:
        raise BadRequestError("bad request: 'source' is required")
    if not isinstance(source, str) or not source.strip():
        raise BadRequestError("source must be a non-blank string")
    if _has_lone_surrogate(source):
        raise BadRequestError("source input is not valid UTF-8")
    candidates = _texts_field(body, "candidates")
    sizes = []
    for field, text in (
        ("source", source),
        *((f"candidates[{i}]", c) for i, c in enumerate(candidates)),
    ):
        size = len(text.encode("utf-8"))
        if size > MAX_SCORE_TEXT_BYTES:
            raise BadRequestError(f"{field} must be at most {MAX_SCORE_TEXT_BYTES} UTF-8 bytes")
        sizes.append(size)
    work = sizes[0] * sum(sizes[1:])
    if work > MAX_SCORE_WORK:
        raise BadRequestError(
            f"source bytes times total candidate bytes is {work}, over {MAX_SCORE_WORK}:"
            " split the candidates across requests"
        )
    floor = body.get("jaccard_floor")
    if floor is None:
        floor = 0.0
    if isinstance(floor, bool) or not isinstance(floor, int | float) or not 0.0 <= floor <= 1.0:
        raise BadRequestError("jaccard_floor must be a number in [0.0, 1.0]")
    request = _parse_find_request(body, params)
    from rapidfuzz import fuzz

    # Validate the weight once, here, with the same call the per-candidate
    # hybrids below would have made: ``_parse_find_request`` already
    # range-checks it, so this cannot fail on a parsed request, and it puts
    # the loop on the inlined arithmetic (the same hoist
    # ``snippet_find_matches`` does for its ranking loop).  ``jaccard`` is a
    # count divided by ``num_permutations`` and ``fuzz.ratio`` returns
    # [0, 100], so both inputs are in domain by construction and the
    # per-candidate re-validation in ``score_hybrid`` bought nothing.
    weight = request.jaccard_weight
    score_hybrid(0.0, 100.0, weight)
    packed = _text_fingerprint(source, request)
    scores: list[float | None] = []
    for candidate in candidates:
        if not candidate.strip():
            scores.append(None if floor > 0.0 else 0.0)
            continue
        jaccard = minhash_jaccard(packed, _text_fingerprint(candidate, request))
        if jaccard < floor:
            scores.append(None)
            continue
        levenshtein = float(fuzz.ratio(source, candidate))
        # The endpoint snap mirrors ``score_hybrid`` (perfect match
        # exactly 100, zero match exactly 0); without it a perfect
        # match at a weight like 0.00011 ships 99.99999999999999.
        if jaccard == 1 and levenshtein == 100:
            scores.append(100.0)
        elif jaccard == 0 and levenshtein == 0:
            scores.append(0.0)
        else:
            scores.append(
                min(100.0, max(0.0, (jaccard * 100 * weight) + (levenshtein * (1 - weight))))
            )
    return {"scores": scores, "scheme": _scheme_payload(request)}


def _band_keys_payload(body: dict, params: ResemblConfig) -> dict:
    """Answer ``POST /band-keys``: the LSH band keys of each of ``texts``.

    ``lsh.band_buckets`` of each text's fingerprint: ``bands`` keys of
    ``rows`` consecutive hash values, in request order.  Raises
    :class:`BadRequestError`.
    """
    texts = _texts_field(body, "texts")
    if not all(text.strip() for text in texts):
        raise BadRequestError("texts must not hold a blank entry")
    # ``bands``/``rows`` are required: a missing field names the omission
    # instead of the ``_as_int`` type error ("got None") it fell through to.
    for name in ("bands", "rows"):
        if name not in body:
            raise BadRequestError(f"bad request: '{name}' is required")
    bands = _as_int(body.get("bands"), "bands")
    rows = _as_int(body.get("rows"), "rows")
    if bands < 1 or rows < 1:
        raise BadRequestError("bands and rows must be at least 1")
    request = _parse_find_request(body, params)
    if bands * rows > request.num_permutations:
        raise BadRequestError(
            f"bands * rows must be at most num_permutations ({request.num_permutations})"
        )
    return {
        "keys": [
            band_buckets(_text_fingerprint(text, request), request.num_permutations, bands, rows)
            for text in texts
        ],
        "scheme": _scheme_payload(request, bands, rows),
    }


#: Latency histogram buckets, in seconds.  Fixed, so the exposition costs the
#: same on an idle server and under load, and a latency percentile can be read
#: off the cumulative counts.  A find is ~1.4 ms uncached, so the lower
#: buckets separate the result cache from a cold find without needing a
#: client-side average.
_LATENCY_BUCKETS: tuple[float, ...] = (
    0.001,
    0.005,
    0.01,
    0.05,
    0.1,
    0.5,
    1.0,
    5.0,
    30.0,
)

#: The exposition media type a scraper expects from ``GET /metrics``.
_PROMETHEUS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

#: A served request slower than this is recorded at WARNING even without
#: ``-v``: latency is the signal that a warm server has stopped being warm
#: (a saturated connection pool, a database gone read-write), and it is the
#: one problem whose absence from the log is indistinguishable from health.
_SLOW_REQUEST_SECONDS = 1.0

#: Paths that get a metric series of their own.  Anything else (a 404 for a
#: crafted path) counts as ``other``: the label has to stay bounded by what
#: this server serves, not by what a client asks for.
_METRIC_PATHS: tuple[str, ...] = (
    "/find",
    "/find-batch",
    "/find-pinned",
    "/score",
    "/band-keys",
    "/scheme",
    "/health",
    "/metrics",
    "/runtime-generation",
)


def _metric_path_label(path: str) -> str:
    """Return the metric label for *path*, folding unknown paths into one."""
    return path if path in _METRIC_PATHS else "other"


class _ServerMetrics:  # pylint: disable=too-many-instance-attributes  # one field per metric
    """Per-process counters for the served request path.

    In-process, and bounded by the number of paths in :data:`_METRIC_PATHS`
    rather than by traffic: there is no label a caller controls, so the series
    count is constant for the life of the process and a long-lived serve needs
    no time-series store to answer "did it succeed, how long, which
    dependency".
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: dict[tuple[str, str], int] = {}
        self._buckets: dict[tuple[str, float], int] = {}
        self._sum: dict[str, Fraction] = {}
        self._count: dict[str, int] = {}
        self._cache_hits = 0
        self._cache_misses = 0
        self._query_errors: dict[str, int] = {}
        self._handler_rejected = 0
        self._latency_unknown = 0
        self._started = monotonic_now()

    def record_handler_rejected(self) -> None:
        """Record one connection closed for an exhausted handler slot.

        That rejection never reaches :meth:`record_request` (no HTTP
        response is written), so without this counter saturation is
        invisible until clients report dropped connections.
        """
        with self._lock:
            self._handler_rejected += 1

    def uptime_seconds(self) -> float | None:
        """Seconds this process has been serving, or ``None`` deciding nothing.

        ``None`` when the clock is pinned (every duration reads 0.0 by
        construction) or the reading is non-finite/negative: shipping
        0.0 there reads as a just-started process beside a genuine
        reading.  Callers omit the field/sample for ``None`` (the
        pinned gauge names that mode), exactly as ``latency_ms`` is
        omitted.  The figure is serialized to JSON (``/health``),
        which cannot represent ``Infinity``, and to Prometheus text,
        where a negative uptime would read as a counter reset.
        """
        if clock_pinned():
            return None
        elapsed = monotonic_now() - self._started
        try:
            # ``-0.0`` passes ``>= 0`` but renders ``-0.000`` (a signed
            # fastest verdict, as in ``cli._usable_duration``): refuse it.
            usable = math.isfinite(elapsed) and elapsed >= 0 and math.copysign(1.0, elapsed) > 0
        except OverflowError, TypeError, ValueError:
            usable = False
        return elapsed if usable else None

    def record_request(self, path: str, status: int, seconds: float | None) -> None:
        """Record one answered request under *path* with *status*.

        *seconds* is ``None`` when no latency clock started for this
        answer (the request line failed to parse before
        :meth:`_FindHandler.parse_request` could stamp it), and a
        non-finite or negative value is likewise unmeasurable: both count
        the request but enter no histogram bucket, sum, or duration
        count, so an unstarted clock never reads as a 0.0 s instant
        success and a poisoned reading never renders ``nan``/``inf`` or a
        negative sum as a latency verdict.  The separate
        ``resembl_server_request_latency_unknown_total`` counter names
        how many answers carried no usable duration.
        """
        label = _metric_path_label(path)
        status_label = str(status)
        # ``isfinite`` raises OverflowError on an int too large to convert
        # to float and TypeError on a non-number; such a reading is
        # unusable, not a crash in ``send_response`` (the hook every answer
        # passes through).  A bool is finite too (``True`` reads as a 1.0 s
        # latency) but is never a duration, so it is unusable as well.
        try:
            _finite = (
                seconds is not None
                and not isinstance(seconds, bool)
                and math.isfinite(seconds)
                # ``-0.0`` is finite and ``>= 0`` but renders as a signed
                # zero verdict: refuse it like ``cli._usable_duration``.
                and math.copysign(1.0, seconds) > 0
            )
        except OverflowError, TypeError, ValueError:
            _finite = False
        usable = _finite and cast("float", seconds) >= 0
        if usable and clock_pinned():
            # A pinned clock makes every reading 0.0 by construction, not a
            # measured instant success: bucketing it would let a latency
            # percentile read 0 as the fastest verdict.  Count it unknown
            # (see the ``latency_unknown`` counter) so the figure decides
            # nothing, exactly as the /health payloads name the pin.
            usable = False
        with self._lock:
            key = (label, status_label)
            self._requests[key] = self._requests.get(key, 0) + 1
            if not usable:
                self._latency_unknown += 1
                return
            assert seconds is not None  # narrowed by ``usable``
            # Accumulate in exact rational arithmetic, not binary float:
            # two finite readings near float max (1e308 + 1e308) overflow a
            # float sum to ``inf``, which the exposition would render as a
            # ``..._sum ... inf`` line -- exactly the poisoned verdict the
            # usable check above promises never to ship.  ``Fraction``
            # keeps the running total exact for every finite float/int
            # reading, and ``render`` converts once, saturating an
            # out-of-float-range total to omission instead of an ``inf``
            # sum.  Real latencies are milliseconds, so the exact total
            # stays tiny; this costs one Fraction addition per answer.
            self._sum[label] = self._sum.get(label, Fraction(0)) + Fraction(seconds)
            self._count[label] = self._count.get(label, 0) + 1
            for bound in _LATENCY_BUCKETS:
                if seconds <= bound:
                    bkey = (label, bound)
                    self._buckets[bkey] = self._buckets.get(bkey, 0) + 1

    def record_cache_lookup(self, hit: bool) -> None:
        """Record one result-cache lookup."""
        with self._lock:
            if hit:
                self._cache_hits += 1
            else:
                self._cache_misses += 1

    def record_query_error(self, path: str) -> None:
        """Record one query that failed inside an otherwise-successful request.

        ``/find-batch`` isolates a failing query and still answers ``200``, so
        without this counter a batch that failed every entry is invisible to
        anything reading status codes.
        """
        label = _metric_path_label(path)
        with self._lock:
            self._query_errors[label] = self._query_errors.get(label, 0) + 1

    def render(self) -> str:
        """Return the Prometheus text exposition of the counters."""
        with self._lock:
            requests = sorted(self._requests.items())
            counts = dict(self._count)
            sums = dict(self._sum)
            buckets = {
                (label, bound): self._buckets.get((label, bound), 0)
                for label in counts
                for bound in _LATENCY_BUCKETS
            }
            cache_hits = self._cache_hits
            cache_misses = self._cache_misses
            query_errors = sorted(self._query_errors.items())
            handler_rejected = self._handler_rejected
            latency_unknown = self._latency_unknown
        lines = [
            "# HELP resembl_server_up 1 while this process is answering requests.",
            "# TYPE resembl_server_up gauge",
            "resembl_server_up 1",
            "# HELP resembl_server_uptime_seconds Seconds since this process started serving.",
            "# TYPE resembl_server_uptime_seconds gauge",
            # No usable reading (pinned, backwards or non-finite clock):
            # omit the sample rather than rendering 0.000, which a
            # scraper reads as a just-started process; the
            # ``resembl_clock_pinned 1`` gauge below names the mode.
            *(
                []
                if (uptime := self.uptime_seconds()) is None
                else [f"resembl_server_uptime_seconds {uptime:.3f}"]
            ),
            "# HELP resembl_server_requests_total Requests answered, by path and status.",
            "# TYPE resembl_server_requests_total counter",
        ]
        lines += [
            f'resembl_server_requests_total{{path="{label}",status="{status}"}} {count}'
            for (label, status), count in requests
        ]
        lines += [
            (
                "# HELP resembl_server_request_duration_seconds Answered-request "
                "latency, by path, measured to the response headers."
            ),
            "# TYPE resembl_server_request_duration_seconds histogram",
        ]
        for label in sorted(counts):
            for bound in _LATENCY_BUCKETS:
                lines.append(
                    f"resembl_server_request_duration_seconds_bucket"
                    f'{{path="{label}",le="{bound}"}} {buckets[(label, bound)]}'
                )
            total = counts[label]
            lines.append(
                f"resembl_server_request_duration_seconds_bucket"
                f'{{path="{label}",le="+Inf"}} {total}'
            )
            # Convert the exact total once, here: a total beyond float
            # range (only reachable from poisoned near-max readings) has
            # no finite rendering, so the sum series is omitted rather
            # than rendered as ``inf`` -- a scraper reads a missing sum
            # as unknown, never as a measurement, and the bucket/count
            # lines above still name every answered request.
            try:
                rendered_sum = f"{float(sums[label]):.6f}"
            except OverflowError:
                rendered_sum = None
            if rendered_sum is not None:
                lines.append(
                    f'resembl_server_request_duration_seconds_sum{{path="{label}"}} '
                    f"{rendered_sum}"
                )
            lines.append(f'resembl_server_request_duration_seconds_count{{path="{label}"}} {total}')
        hits = cache_hits + cache_misses
        lines += [
            "# HELP resembl_server_result_cache_total Result-cache lookups, by outcome.",
            "# TYPE resembl_server_result_cache_total counter",
            f'resembl_server_result_cache_total{{result="hit"}} {cache_hits}',
            f'resembl_server_result_cache_total{{result="miss"}} {cache_misses}',
        ]
        if hits:
            # No lookups yet: the ratio is undefined, not 0.0 -- shipping
            # 0.000000 there reads as a measured all-miss cache and fails
            # (or passes) an unchanged build.  Omit the ratio series
            # until a lookup exists; the hit/miss counters above still
            # show zero lookups.
            hit_rate = cache_hits / hits
            lines += [
                (
                    "# HELP resembl_server_result_cache_hit_ratio Share of lookups "
                    "answered from the version-guarded result cache."
                ),
                "# TYPE resembl_server_result_cache_hit_ratio gauge",
                f"resembl_server_result_cache_hit_ratio {hit_rate:.6f}",
            ]
        if query_errors:
            lines += [
                (
                    "# HELP resembl_server_query_errors_total Queries that failed "
                    "inside an otherwise-successful request, by path."
                ),
                "# TYPE resembl_server_query_errors_total counter",
            ]
            lines += [
                f'resembl_server_query_errors_total{{path="{label}"}} {count}'
                for label, count in query_errors
            ]
        lines += [
            (
                "# HELP resembl_server_handler_rejected_total Connections closed "
                "because every handler slot was held; no HTTP response was written."
            ),
            "# TYPE resembl_server_handler_rejected_total counter",
            f"resembl_server_handler_rejected_total {handler_rejected}",
            (
                "# HELP resembl_server_request_latency_unknown_total Answers with no "
                "usable latency reading (clock never started, or non-finite/negative); "
                "counted in requests_total but in no duration bucket, sum, or count."
            ),
            "# TYPE resembl_server_request_latency_unknown_total counter",
            f"resembl_server_request_latency_unknown_total {latency_unknown}",
        ]
        if clock_pinned():
            # Durations read 0.0 by construction under RESEMBL_NOW; without
            # this line a scraper reads the histogram/uptime as measurements.
            lines += [
                "# HELP resembl_clock_pinned 1 while RESEMBL_NOW pins durations to 0.0.",
                "# TYPE resembl_clock_pinned gauge",
                "resembl_clock_pinned 1",
            ]
        return "\n".join(lines) + "\n"


def _health_latency_ms(started: float) -> float:
    """Return the ``/health`` probe latency in milliseconds since *started*.

    Numeric guard only, kept for direct callers: a backwards or
    non-finite reading, or a pinned clock, reads as 0.0 here — it is
    the refusal guard, not a measurement, and decides nothing by itself.
    Callers that ship a verdict must use :func:`_health_latency`, which
    carries ``None`` (field omitted) for the same readings instead of a
    0.0 that reads as an instant probe.
    """
    value = _health_latency(started)
    return 0.0 if value is None else value


def _health_latency(started: float) -> float | None:
    """Return the usable ``/health`` latency, or ``None`` deciding nothing.

    ``None`` when no usable reading exists — a backwards or non-finite
    clock, or a pinned clock (every duration reads 0.0 by construction).
    Shipping ``0.0`` there would read as an instant probe beside a genuine
    near-zero measurement, passing a dead clock as the fastest verdict;
    omitting the field instead carries no figure.  A usable reading is
    never negative or ``inf``.
    """
    if clock_pinned():
        return None
    elapsed = monotonic_now() - started
    try:
        # ``-0.0`` renders ``-0.0`` ms beside a genuine 0.0 probe: refuse
        # it like ``cli._usable_duration``.
        usable = math.isfinite(elapsed) and elapsed >= 0 and math.copysign(1.0, elapsed) > 0
    except OverflowError, TypeError, ValueError:
        return None
    if not usable:
        return None
    # Same overflow as :func:`_health_latency_ms`: a finite elapsed above
    # ~1.8e305 s converts to ``inf`` milliseconds, which no JSON parser
    # accepts and which must never ship as the probe verdict.  A huge-int
    # elapsed (convertible, so the probe above passed) overflows
    # ``isfinite`` on the *1000 product the same way: both are ``None``.
    millis = elapsed * 1000
    try:
        if not math.isfinite(millis):
            return None
    except OverflowError, TypeError, ValueError:
        return None
    return round(millis, 3)


_METRICS = _ServerMetrics()
#: The paths this server serves, each POST-only except the four GET paths.
_POST_PATHS = ("/find", "/find-batch", "/find-pinned", "/score", "/band-keys")
_GET_PATHS = ("/runtime-generation", "/scheme", "/health", "/metrics")
_ALL_PATHS = (*_POST_PATHS, *_GET_PATHS)
#: The paths that serve a database find, and the process pin ``/find-pinned``
#: checks; a stateless server answers them 501.
_DATABASE_PATHS = ("/find", "/find-batch", "/find-pinned", "/runtime-generation")


class _FindHandler(BaseHTTPRequestHandler):
    """Serves every endpoint in ``_ALL_PATHS``; one session per request
    (concurrent reads).  Also carries this server's 403, 404, 405 and 415
    answers, which need no database."""

    # HTTP/1.1 enables keep-alive: well-behaved clients reuse the connection
    # instead of opening a fresh one per request, which cut measured
    # connection-reset errors under concurrent load from ~24 to ~3 (the
    # resets come from connection churn, not request logic — a churned
    # close under GIL contention surfaces as RST).  The idle timeout bounds
    # how long a keep-alive connection can hold its handler thread.
    protocol_version = "HTTP/1.1"
    timeout = 30

    #: Correlates every log record and every response this request produces.
    #: The server writes no log line per request by default, so without an id
    #: that survives into the 500 and the slow-request warning, an operator
    #: holding one failed client report has nothing to search for.
    request_id: str = "-"

    #: The base class leaves both unset when a request line fails to parse, and
    #: the answer to *that* request is counted and logged like any other.
    path: str = ""
    command: str = ""

    #: Longest caller-supplied correlation id adopted verbatim, in bytes.
    #: An id longer than this is dropped for a server-minted one: the id is
    #: echoed on every response and written into every log record, so an
    #: unbounded header would let one client inflate both.  Measured in
    #: UTF-8 bytes, not code points: ``len()`` on a ``str`` counts code
    #: points, so 64 ``é`` characters (128 bytes) stayed under the cap here
    #: while the Go service, whose ``len()`` counts bytes, refused the same
    #: id — one request, two answers for one correlation id.
    _MAX_REQUEST_ID_CHARS = 64

    def _correlation_id(self) -> str:
        """Return the request's correlation id, adopting the caller's.

        A caller that already named this request (the Go query service,
        a proxy, a client quoting an earlier failure) — ``X-Request-Id``
        on the request — keeps that id end to end: the Go service's
        logs, the metric, and this server's records all quote it, which
        is the one investigative path through the MELT signals.  The
        header is request-controlled, so only a bounded, printable id
        is adopted; anything else (too long, or carrying a control char
        that could forge a log line) falls back to the id minted before
        dispatch.  Read after ``parse_request`` (see
        :meth:`handle_one_request`): before it, ``self.headers`` does
        not yet hold the request line.
        """
        supplied: str | None = None
        headers = getattr(self, "headers", None)
        if headers is not None:
            try:
                raw_supplied: object = headers.get("X-Request-Id")
                supplied = raw_supplied if isinstance(raw_supplied, str) else None
            except Exception:
                # A headers-like that raises on read must not kill the
                # request: fall back to a server-minted id.
                supplied = None
        if supplied is not None:
            supplied = supplied.strip()
            if (
                supplied
                and len(supplied.encode("utf-8", errors="surrogatepass"))
                <= self._MAX_REQUEST_ID_CHARS
                and not any(ord(ch) in _LOG_CONTROL_CHARS for ch in supplied)
            ):
                return supplied
        return self.request_id

    def parse_request(self) -> bool:
        """Parse headers, refusing ambiguous or unsupported framing before dispatch.

        The request counts as in flight from here (its request line is read)
        until :meth:`handle_one_request` returns, so a drain waits for it.
        A line read after :meth:`_FindServer.drain` has returned is not
        counted and refuses with 503 here: the drain is over and
        ``server_close`` is disposing (or has disposed) the engine, so
        dispatching it would race that dispose.  Answering without touching
        the engine keeps the keep-alive tail honest instead of a torn 500.
        """
        if not self._in_flight:
            self._in_flight = True
            if not cast("_FindServer", self.server).request_started():
                self._in_flight = False
                self.close_connection = True
                self._respond(
                    503,
                    {"error": "server is shutting down"},
                    extra_headers={"Connection": "close"},
                    send_body=True,
                )
                return False
        if not super().parse_request():
            return False
        # Start the latency clock here, once the request line is read, not
        # in handle_one_request before that read: on a keep-alive connection
        # the stdlib blocks in readline waiting for the next request, so a
        # clock started there charges the idle gap between requests (up to
        # the 30s timeout) to the next request's latency, histogram and
        # slow-request warning.
        self._request_start = monotonic_now()
        # HTTP/0.9 supplies an empty mapping, with no framing fields to inspect.
        if self.headers and (
            len(self.headers.get_all("Content-Length", [])) > 1
            or self.headers.get_all("Transfer-Encoding") is not None
        ):
            self.close_connection = True
            self._respond(
                400,
                {"error": "bad request framing"},
                extra_headers={"Connection": "close"},
                send_body=self.command != "HEAD",
            )
            return False
        self._body_pending = True
        return True

    def handle_one_request(self) -> None:
        """Run one request, draining any body the handler left unread.

        One per request, not per connection: ``BaseHTTPRequestHandler.handle``
        calls this again for every request on a keep-alive connection, which
        is the only place the id can be attached before any record is made.
        """
        # The incoming X-Request-Id is only readable after parse_request
        # runs inside the stdlib's handle_one_request, so this method
        # mints before dispatch and adopts in send_response (see there),
        # which every answer passes through.
        self.request_id = _seeded_uuid_hex()[:12]
        # Parser errors can answer before replacing the previous request's metadata.
        if hasattr(self, "headers"):
            del self.headers
        self.path = ""
        # _request_start is set in parse_request, after the request line is
        # read; resetting it here would charge the keep-alive idle wait.
        self._request_start = None
        self._body_pending = False
        self._in_flight = False
        try:
            super().handle_one_request()
            # Handlers that answer before ``_read_body`` (host, route,
            # content-type and verb refusals) leave body bytes on the
            # stream; the next request would parse them as a request
            # line.  Drain them here, keeping the connection reusable, or
            # close it when the declared length cannot be trusted.  A
            # connection the client asked to close is drained too: closing
            # a socket before its body arrives resets it, and the client
            # can lose the answer.
            if self._body_pending and not self._drain_body():
                self.close_connection = True
        finally:
            if self._in_flight:
                cast("_FindServer", self.server).request_finished()

    def _drain_body(self) -> bool:
        """Read and discard an unread request body; False if none remains.

        Bounded by :data:`_MAX_BODY_BYTES` — a larger or malformed
        length cannot be trusted to bound the read, so the connection
        is closed instead of reading until EOF.
        """
        try:
            length = _content_length_parse(self.headers.get("Content-Length", "0"))
        except ValueError:
            return False
        if length > _MAX_BODY_BYTES:
            return False
        remaining = length
        while remaining:
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                return False
            remaining -= len(chunk)
        return True

    #: Set by :meth:`handle_one_request`; the class default keeps a record
    #: made outside a request (a connection that never parsed one) readable.
    _request_start: float | None = None

    def request_seconds(self) -> float | None:
        """Seconds since this request started, or ``None`` outside one.

        ``None`` (no clock started — the request line failed to parse
        before :meth:`parse_request` stamps it) is deliberately not
        0.0: a 0.0 would enter the latency histogram as an instant
        success and read identically to a genuine sub-microsecond
        request or a pinned-clock reading.  A pinned clock and a
        backwards/non-finite reading return ``None`` for the same
        reason: every pinned duration reads 0.0 by construction, so
        returning it lets the log lines in :meth:`log_request` (and
        any other caller that formats the figure) print ``0.000s``
        as a measured instant answer beside genuine measurements —
        exactly the false verdict :func:`_health_latency` refuses
        and :meth:`_ServerMetrics.record_request` counts unknown.
        Callers that only log pass it through as unknown;
        :meth:`_ServerMetrics.record_request` counts such answers
        outside every duration bucket.
        """
        if self._request_start is None or clock_pinned():
            return None
        elapsed = monotonic_now() - self._request_start
        try:
            usable = math.isfinite(elapsed) and elapsed >= 0 and math.copysign(1.0, elapsed) > 0
        except OverflowError, TypeError, ValueError:
            usable = False
        return elapsed if usable else None

    server_version = "Resembl"
    sys_version = ""

    # True from accepted framing in :meth:`parse_request` until
    # :meth:`_read_body` reads the body; :meth:`handle_one_request` drains
    # what is left.
    _body_pending: bool = False
    _body_too_large: bool = False
    # Whether this request is counted on the server's in-flight count.
    _in_flight: bool = False

    def end_headers(self) -> None:
        """Close the connection with this answer while the server drains.

        A pooled client then opens a new connection for its next call instead
        of reusing one the stopping server is about to drop.
        """
        if getattr(self.server, "draining", False) and not self.close_connection:
            self.send_header("Connection", "close")  # also sets close_connection
        super().end_headers()

    def version_string(self) -> str:
        """Return a generic server banner with no interpreter version.

        The stdlib banner names the exact Python version, which is
        fingerprinting material for any client that can reach the port.
        """
        return self.server_version

    def send_response(self, code: int, message: str | None = None) -> None:
        """Answer with *code*, counting the request and its latency first.

        Every answer this server produces passes here, including the stdlib's
        own ``send_error`` paths, so one hook covers the whole surface instead
        of leaving an operator with a request that never appears in a metric.
        """
        # Adopt the caller's correlation id before any answer is written:
        # parse_request has now run, so the header is readable, and
        # every response from _respond onward (logs, headers, metrics)
        # quotes the one id.  Safe to call repeatedly: it is idempotent
        # once the caller's id is in place.
        self.request_id = self._correlation_id()
        _METRICS.record_request(self.route or self.path, code, self.request_seconds())
        super().send_response(code, message)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """Answer a stdlib error with the JSON envelope, never HTML.

        ``BaseHTTPRequestHandler.send_error`` emits an HTML page with no
        hardening headers, which a browser pointed at the port would render
        and a JSON client could not parse.  Malformed request lines reach
        here before any handler runs, so the envelope is the only answer
        that carries the same headers as :meth:`_respond`.
        """
        del explain
        self._respond(code, {"error": message or "error"})

    def __getattr__(self, name: str) -> Any:
        """Answer every unhandled method with the JSON 405 envelope.

        ``BaseHTTPRequestHandler`` dispatches on ``do_<METHOD>`` and falls back
        to ``send_error(501)``, an *HTML* page, for any method without a
        handler.  ``HEAD`` (every ``curl -I`` and health check) and ``OPTIONS``
        (every CORS preflight) hit that fallback, so the documented contract
        ("any other method answers 405", "every response is
        ``Content-Type: application/json``") was false for exactly the methods
        a client is most likely to send first.  Resolving any ``do_*`` name to
        the shared not-allowed answer keeps the envelope uniform whatever verb
        arrives; a non-``do_`` attribute still raises as usual.
        """
        # ASCII-only: ``isupper`` is True for a non-ASCII upper letter
        # (``do_Ö``), and HTTP methods are ASCII protocol tokens.
        if name.startswith("do_") and name[3:].isascii() and name[3:].isupper():
            return self._method_not_allowed
        raise AttributeError(name)

    @property
    def route(self) -> str:
        """The request path with any query string removed.

        ``self.path`` carries the query string, so a client appending one
        (``/find?trace=1``, what a browser, proxy or logging library does)
        addressed a path the server does not serve and got a 404 for a
        request the documentation says is valid.  The parameters are read
        from the body, so the query string is dropped.
        """
        return self.path.split("?", 1)[0]

    @property
    def engine(self) -> Any:
        """The request engine, owned by the serving :class:`ThreadingHTTPServer`.

        It lives on the server *instance*, not on this handler class: two
        ``serve()`` calls in one process must never retarget an older,
        still-serving server's handler threads to the newer engine.
        """
        return cast("_FindServer", self.server).engine

    @property
    def find_defaults(self) -> ResemblConfig:
        """This server's configured find defaults (see :func:`serve`)."""
        # Lives on the server instance, like ``engine`` above.
        return cast("_FindServer", self.server).find_defaults

    def _read_body(self) -> dict | None:
        """Read and parse the JSON request body; None if malformed.

        A well-formed JSON document that is not an object (``[]``, ``5``,
        ``"x"``) is malformed for this API: the handlers index it by
        ``body["query"]`` / ``body["queries"]``, which a list or a number
        answers with a ``TypeError`` that would surface as a 500.

        Deeply nested documents are malformed too: the JSON decoder
        recurses once per nesting level, so a body of a few hundred
        kilobytes of ``[[[...]]]`` raised ``RecursionError``, which is not
        a ``ValueError`` and so escaped this guard and the handler's own
        ``except`` alike, killing the thread without a response.
        """
        try:
            length = _content_length_parse(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length > _MAX_BODY_BYTES:
            # Answered 413, as the Go service and lambdaproxy answer the
            # same oversized body: the envelope is identical, only the
            # status distinguishes "too large" from "malformed".
            self._body_too_large = True
            return None
        self._body_pending = False
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                return None
            body = json.loads((raw or b"{}").decode("utf-8"))
        except ValueError, KeyError, RecursionError, UnicodeDecodeError, OSError:
            # UnicodeDecodeError is a ValueError subclass, listed for
            # clarity; OSError from a truncated stream / client hangup is
            # a malformed body, not a 500: the handler treats None as 400.
            return None
        return body if isinstance(body, dict) else None

    def _content_type_ok(self) -> bool:
        """Whether the request declares a JSON body.

        A missing ``Content-Type`` is accepted (the body is parsed as JSON
        either way); an explicit non-JSON media type is refused rather than
        silently parsed.
        """
        # ASCII-only fold (see ascii_fold_lower): a media type spelled
        # with the long s must not pass as JSON here while the Go
        # service's ASCII-only check refuses the same token.
        declared = ascii_fold_lower((self.headers.get("Content-Type") or "").split(";")[0].strip())
        return declared in ("", "application/json")

    def _host_allowed(self) -> bool:
        """Whether the request's ``Host`` names this loopback server.

        A browser on the host is a second peer, and the loopback bind does not
        stop it: a page that rebinds its own name onto 127.0.0.1 sends a
        same-origin request (no CORS preflight, and the response is readable
        because the origin matches) to an unauthenticated endpoint.  The
        ``Host`` header still carries the rebound name, so refusing anything
        but the names the server answers to closes that path.  A non-loopback
        bind is unrestricted (see :func:`_loopback_allowed_hosts`).
        """
        allowed = cast("_FindServer", self.server).allowed_hosts
        if not allowed:
            return True
        return ascii_fold_lower((self.headers.get("Host") or "").strip()) in allowed

    def _host_refused(self, *, send_body: bool = True) -> bool:
        """Answer ``403`` when the ``Host`` header is not allowed.

        Returns whether it answered, like :meth:`_token_refused`.
        *send_body* is false for ``HEAD`` (see :meth:`_method_not_allowed`).
        """
        if self._host_allowed():
            return False
        logger.warning(
            "[%s] %s %s refused: host not allowed",
            self.request_id,
            (self.command or "").translate(_LOG_CONTROL_CHARS),
            (self.route or "").translate(_LOG_CONTROL_CHARS),
        )
        self._respond(403, {"error": "host not allowed"}, send_body=send_body)
        return True

    def _token_refused(self) -> bool:
        """Answer ``401`` when the server has a token and the request lacks it.

        Returns whether it answered.  A server started with
        ``RESEMBL_SERVE_TOKEN`` requires ``Authorization: Bearer <token>`` on
        every path but ``/health``, which probes read without one.  The scheme
        name is matched ASCII case-insensitively and the token in constant
        time.
        """
        token: str | None = getattr(self.server, "token", None)
        if token is None or self.route == "/health":
            return False
        scheme, _, given = (self.headers.get("Authorization") or "").partition(" ")
        if ascii_fold_lower(scheme) == "bearer" and hmac.compare_digest(
            given.encode("utf-8", "surrogateescape"), token.encode("utf-8")
        ):
            return False
        logger.warning(
            "[%s] %s %s refused: no valid bearer token",
            self.request_id,
            (self.command or "").translate(_LOG_CONTROL_CHARS),
            (self.route or "").translate(_LOG_CONTROL_CHARS),
        )
        self._respond(
            401,
            {"error": "a valid bearer token is required"},
            extra_headers={"WWW-Authenticate": "Bearer"},
        )
        return True

    def _non_loopback_refused(self) -> bool:
        """Whether this request hits an endpoint gated on non-loopback binds.

        A non-loopback bind is reachable by any host that can route to the
        port.  Without a token the server has no authentication, so the
        stateless computed endpoints (``/score``, ``/band-keys``, ``/scheme``)
        and ``/metrics`` are refused there; ``/health`` stays open for probes
        and ``/find*``/``/find-pinned`` keep their existing operator gate.
        Loopback binds, and a server whose token :meth:`_token_refused` has
        already checked, answer normally.
        """
        if not getattr(self.server, "is_non_loopback", False):
            return False
        if getattr(self.server, "token", None) is not None:
            return False
        if self.route in ("/score", "/band-keys", "/scheme", "/metrics"):
            logger.warning(
                "[%s] %s %s refused on non-loopback bind",
                self.request_id,
                (self.command or "").translate(_LOG_CONTROL_CHARS),
                (self.route or "").translate(_LOG_CONTROL_CHARS),
            )
            self._respond(403, {"error": "endpoint not exposed on non-loopback bind"})
            return True
        return False

    def do_POST(self) -> None:  # pylint: disable=invalid-name; http.server API
        if self._host_refused():
            return
        if self._token_refused():
            return
        if self.route in _GET_PATHS:
            self._method_not_allowed()
            return
        if self.route not in _POST_PATHS:
            # self.route is request-controlled (path split on '?'): strip
            # control chars so a crafted path cannot inject headers or a
            # second JSON line via CR/LF in the error message.
            safe_route = (self.route or "").translate(_LOG_CONTROL_CHARS)
            self._respond(404, {"error": f"unknown path: {safe_route}"})
            return
        if self._stateless_refused():
            return
        if self._non_loopback_refused():
            return
        if not self._content_type_ok():
            self._respond(415, {"error": "content type must be application/json"})
            return
        body = self._read_body()
        if body is None:
            if getattr(self, "_body_too_large", False):
                self._respond(413, {"error": "request too large"})
            else:
                self._respond(400, {"error": "bad request body"})
            return
        if self.route == "/find-pinned":
            self._handle_find_pinned(body)
            return
        if self.route == "/find":
            self._handle_find(body)
            return
        if self.route == "/score":
            self._handle_computed(_score_payload, body)
            return
        if self.route == "/band-keys":
            self._handle_computed(_band_keys_payload, body)
            return
        self._handle_find_batch(body)

    def _stateless_refused(self) -> bool:
        """Answer ``501`` to a database path on a stateless server.

        Returns whether it answered.  A stateless server (``serve(None)``,
        ``resembl serve --stateless``) holds no engine, so a find has nothing to
        search; the refusal names the mode so a caller knows to reach a server
        with a database.
        """
        if self.engine is not None or self.route not in _DATABASE_PATHS:
            return False
        self._respond(
            501,
            {
                "error": f"{self.route} needs a database; this server runs "
                "--stateless and answers /score, /band-keys, /scheme, /health "
                "and /metrics only"
            },
        )
        return True

    def _method_not_allowed(self, *, send_body: bool = True) -> None:
        """Answer a request with the wrong verb with the same JSON envelope.

        *send_body* is false for ``HEAD``, which carries the status and headers
        of the answer a ``GET`` would have produced and no body bytes.
        """
        if self._host_refused(send_body=send_body):
            return
        if self.route not in _ALL_PATHS:
            # self.route is request-controlled (path split on '?'): strip
            # control chars so a crafted path cannot inject headers or a
            # second JSON line via CR/LF in the error message.
            safe_route = (self.route or "").translate(_LOG_CONTROL_CHARS)
            self._respond(404, {"error": f"unknown path: {safe_route}"}, send_body=send_body)
            return
        allowed = "GET" if self.route in _GET_PATHS else "POST"
        self._respond(
            405,
            {"error": f"method not allowed: {self.command} (use {allowed})"},
            extra_headers={"Allow": allowed},
            send_body=send_body,
        )

    def do_GET(self) -> None:  # pylint: disable=invalid-name; http.server API
        # The endpoints a supervisor, a scraper and a client read; every other
        # path keeps the verb answer, so a stray GET cannot look like a find.
        if self._host_refused():
            return
        if self._token_refused():
            return
        if self._non_loopback_refused():
            return
        if self.route == "/runtime-generation":
            if not self._stateless_refused():
                self._respond(
                    200, {"generation": cast("_FindServer", self.server).runtime_generation}
                )
            return
        if self.route == "/scheme":
            self._handle_computed(_scheme_get_payload, {})
            return
        if self.route == "/health":
            self._handle_health()
            return
        if self.route == "/metrics":
            self._handle_metrics()
            return
        self._method_not_allowed()

    def _handle_health(self) -> None:
        """Answer whether this process can still serve a find.

        A cheap round trip to the served database, and nothing else: the
        fingerprint migration and the LSH index build already happened at
        startup, so a health check that re-ran them would report a slow
        server as an unhealthy one.  The engine is the only dependency that
        can stop a find from being answered, so it is the only one probed.
        A stateless server has no database: answering at all is its readiness.
        """
        from sqlmodel import select

        if self.engine is None:
            payload: dict[str, Any] = {
                "status": "ok",
                "mode": "stateless",
            }
            if clock_pinned():
                # Pinned clock: every duration reads 0.0 and decides
                # nothing; name it beside the (omitted) figure (see
                # benchmark.py).  Shipping ``uptime_seconds: 0.0`` would
                # read as a just-started process, indistinguishable from
                # a genuine measurement -- omit it, as ``latency_ms`` is
                # omitted below, rather than labellling a false zero.
                payload["clock"] = "pinned (durations read 0.0)"
            elif (uptime := _METRICS.uptime_seconds()) is not None:
                payload["uptime_seconds"] = round(uptime, 3)
            self._respond(200, payload)
            return
        started = monotonic_now()
        try:
            with Session(self.engine) as session:
                session.exec(select(1)).one()
        except Exception as exc:  # any driver error means "not ready", not "broken"
            # The probe failure is the answer, not an incident: a database
            # being momentarily unreachable must not raise a traceback per
            # poll.  The exception *type* goes to the client, the message
            # (SQL, file paths, credentials in a DSN) stays in the log.
            logger.warning("[%s] health check failed: %s", self.request_id, exc)
            degraded: dict[str, Any] = {
                "status": "degraded",
                "mode": "database",
                "database": "unavailable",
                "error": type(exc).__name__,
            }
            if clock_pinned():
                # Pinned: omit the duration figure (see stateless branch).
                degraded["clock"] = "pinned (durations read 0.0)"
            elif (uptime := _METRICS.uptime_seconds()) is not None:
                degraded["uptime_seconds"] = round(uptime, 3)
            self._respond(503, degraded)
            return
        health_payload: dict[str, Any] = {
            "status": "ok",
            "mode": "database",
            "database": "ok",
        }
        if not clock_pinned() and (uptime := _METRICS.uptime_seconds()) is not None:
            health_payload["uptime_seconds"] = round(uptime, 3)
        # Omit rather than 0.0 when no usable reading exists (backwards/
        # non-finite clock, or pinned): 0.0 would read as an instant
        # probe, indistinguishable from a genuine near-zero latency.
        _latency_ms = _health_latency(started)
        if _latency_ms is not None:
            health_payload["latency_ms"] = _latency_ms
        if clock_pinned():
            health_payload["clock"] = "pinned (durations read 0.0)"
        self._respond(200, health_payload)

    def _handle_metrics(self) -> None:
        """Answer the counters in the Prometheus text exposition format."""
        self._respond(200, _METRICS.render(), content_type=_PROMETHEUS_CONTENT_TYPE)

    def do_PUT(self) -> None:  # pylint: disable=invalid-name; http.server API
        self._method_not_allowed()

    def do_DELETE(self) -> None:  # pylint: disable=invalid-name; http.server API
        self._method_not_allowed()

    def do_PATCH(self) -> None:  # pylint: disable=invalid-name; http.server API
        self._method_not_allowed()

    def do_HEAD(self) -> None:  # pylint: disable=invalid-name; http.server API
        # Answered like every other unsupported verb rather than left to
        # ``BaseHTTPRequestHandler``, which has no ``do_HEAD`` and replies 501
        # with an HTML page: a client that parses responses as JSON (or a
        # liveness probe asking whether the port answers) got a body it could
        # not read and a status that claimed the server does not know the
        # method, not that the method is wrong for this resource.
        self._method_not_allowed(send_body=False)

    def do_OPTIONS(self) -> None:  # pylint: disable=invalid-name; http.server API
        # Same envelope as the other verbs. The server allows no cross-origin
        # request (no CORS headers, and a loopback bind refuses a rebound
        # ``Host``), so advertising the resource's capabilities to a browser
        # preflight would describe access it cannot get.
        self._method_not_allowed()

    def _handle_find(self, body: dict) -> None:
        try:
            query = body["query"]
        except KeyError:
            self._respond(400, {"error": "bad request: 'query' is required"})
            return
        # Same rule as /find-batch's per-query check, in one function: a
        # non-string query (dict, number, list) would crash the lexer
        # downstream and answer 500 with the internal exception text, and a
        # blank one would answer 200 with no matches.
        reason = _query_field_error(query)
        if reason is not None:
            self._respond(400, {"error": f"bad request: {reason}"})
            return
        try:
            with Session(self.engine) as session:
                payload = _find_one(session, body, query, self.find_defaults)
        except BadRequestError as exc:
            # Parameter validation: the caller's request, not the server.
            self._respond(400, {"error": str(exc)})
            return
        except IndexMissingError:
            self._respond(503, {"error": _INDEX_MISSING})
            return
        except Exception:  # pragma: no cover - defensive
            # A long-lived serve process prints nothing per request (see
            # ``log_message``): without this record, 500s are completely
            # unobserved and an on-call operator has no trace to debug.
            # self.path is attacker-controlled; strip control chars so it
            # cannot forge log lines (log injection).
            logger.exception(
                "[%s] POST %s failed",
                self.request_id,
                (self.path or "").translate(_LOG_CONTROL_CHARS),
            )
            # The full exception text stays in the log only: driver and ORM
            # messages carry SQL fragments, bind parameters, and file paths,
            # which must not reach the client.
            self._respond(500, {"error": "internal server error"})
            return
        self._respond(200, payload)

    def _handle_find_pinned(self, body: dict) -> None:
        """Hold a SQLite writer fence from index identity through the query."""
        from .pinned_snapshot import index_digest
        from .runtime_attestation import verify_runtime

        artifact = body.get("artifact_sha256")
        generation = body.get("generation")
        manifest_path = runtime_manifest_path_get()
        if (
            not isinstance(artifact, str)
            or not manifest_path
            or generation != cast("_FindServer", self.server).runtime_generation
        ):
            self._respond(503, {"error": "runtime identity unavailable"})
            return
        expected = body.get("index_sha256")
        query = body.get("query")
        if (
            not isinstance(expected, str)
            or len(expected) != 64
            or any(c not in "0123456789abcdef" for c in expected)
        ):
            self._respond(
                400, {"error": "bad request: index_sha256 must be 64 lowercase hex digits"}
            )
            return
        reason = _query_field_error(query)
        if reason is not None:
            self._respond(400, {"error": f"bad request: {reason}"})
            return
        try:
            verify_runtime(manifest_path, artifact)
            with Session(self.engine) as session:
                connection = session.connection()
                if connection.dialect.name != "sqlite":
                    self._respond(503, {"error": "pinned index unavailable"})
                    return
                connection.exec_driver_sql("BEGIN IMMEDIATE")

                def _release_fence() -> None:
                    try:
                        connection.exec_driver_sql("ROLLBACK")
                    except Exception as exc:
                        logger.warning(
                            "[%s] pinned fence ROLLBACK failed (writer lock may "
                            "be held until the connection returns to the pool): %s",
                            self.request_id,
                            exc,
                        )

                try:
                    actual = index_digest(connection)
                    if actual != expected:
                        _release_fence()
                        self._respond(409, {"error": "index identity mismatch"})
                        return
                    request = _parse_find_request(body, self.find_defaults)
                    from .cache import lsh_cache_load
                    from .core import fingerprints_need_reindex

                    if fingerprints_need_reindex(
                        session, request.ngram_size, request.num_permutations
                    ):
                        _release_fence()
                        self._respond(503, {"error": "pinned index requires rebuild"})
                        return
                    if not lsh_cache_load(
                        session, request.effective_threshold, request.num_permutations
                    ):
                        _release_fence()
                        self._respond(503, {"error": "pinned index requires rebuild"})
                        return
                    payload = _find_uncached(session, cast("str", query), request)
                    verify_runtime(manifest_path, artifact)
                except BaseException:
                    # The BEGIN IMMEDIATE fence must not outlive the request:
                    # any exception from the query would otherwise leave the
                    # connection holding the writer lock until the session
                    # returns to the pool, serializing later writers.
                    _release_fence()
                    raise
                try:
                    connection.exec_driver_sql("COMMIT")
                except Exception:
                    # A failed COMMIT leaves the fence (writer lock) held:
                    # log it so an operator can correlate it with later
                    # "database is locked" stalls, then answer 503 rather
                    # than 200 — the caller must not treat a failed
                    # commit-ack as a completed pinned query.
                    logger.exception(
                        "[%s] POST %s pinned commit failed",
                        self.request_id,
                        (self.path or "").translate(_LOG_CONTROL_CHARS),
                    )
                    _release_fence()
                    self._respond(503, {"error": "pinned index unavailable"})
                    return
                self._respond(
                    200,
                    {
                        "index_sha256": actual,
                        "artifact_sha256": artifact,
                        "generation": generation,
                        "result": payload,
                    },
                )
        except BadRequestError as exc:
            self._respond(400, {"error": str(exc)})
        except Exception:
            logger.exception(
                "[%s] POST %s pinned query failed",
                self.request_id,
                (self.path or "").translate(_LOG_CONTROL_CHARS),
            )
            self._respond(503, {"error": "pinned index unavailable"})

    def _handle_computed(self, compute: Callable[[dict, ResemblConfig], dict], body: dict) -> None:
        """Answer a request that reads no database with ``compute(body, defaults)``.

        A :class:`BadRequestError` is the caller's ``400``; anything else is a
        logged ``500`` whose text stays in the log, as on ``/find``.
        """
        try:
            payload = compute(body, self.find_defaults)
        except BadRequestError as exc:
            self._respond(400, {"error": str(exc)})
            return
        except Exception:  # pragma: no cover - defensive, as in _handle_find
            logger.exception(
                "[%s] %s %s failed",
                self.request_id,
                (self.command or "").translate(_LOG_CONTROL_CHARS),
                (self.path or "").translate(_LOG_CONTROL_CHARS),
            )
            self._respond(500, {"error": "internal server error"})
            return
        self._respond(200, payload)

    def _handle_find_batch(self, body: dict) -> None:
        """Process many queries in one request (results keyed by query)."""
        try:
            queries = body["queries"]
        except KeyError:
            self._respond(400, {"error": "bad request: 'queries' is required"})
            return
        # A bare string would iterate per character below, silently turning
        # one malformed request into one single-character find per letter.
        if not isinstance(queries, list):
            self._respond(400, {"error": "bad request: queries must be a list"})
            return
        if len(queries) > MAX_BATCH_QUERIES:
            self._respond(
                400,
                {"error": f"queries must hold at most {MAX_BATCH_QUERIES} entries"},
            )
            return
        # Validated once for the whole batch: a parameter error concerns the
        # request, not any one query, so repeating it in every entry (as the
        # per-query path did) told the caller nothing extra and cost N finds.
        try:
            batch_request = _parse_find_request(body, self.find_defaults)
        except BadRequestError as exc:
            self._respond(400, {"error": str(exc)})
            return
        results: list[dict] = []
        try:
            with Session(self.engine) as session:
                for query in queries:
                    # Same rule as /find's boundary check, answered without
                    # raising so the controlled message reaches the client
                    # while unexpected failures cannot.
                    reason = _query_field_error(query)
                    if reason is not None:
                        results.append({"query": query, "error": reason})
                        continue
                    query_started = monotonic_now()
                    try:
                        results.append(
                            {
                                "query": query,
                                **_find_one(session, body, query, request=batch_request),
                            }
                        )
                    except BadRequestError as exc:
                        # A parameter the caller controls is a bad request, not
                        # a server fault: answered per query so the rest of
                        # the batch still completes.
                        results.append({"query": query, "error": str(exc)})
                    except IndexMissingError:
                        raise  # every query would fail alike: the whole batch is 503
                    except Exception as exc:  # isolate per-query failures
                        # Exception type + truncated message only: the query
                        # text is client-controlled, keep it out of logs.
                        # No duration figure under a pinned clock (every
                        # reading is 0.0 by construction) or on a
                        # backwards/non-finite reading: ``0.000s`` there
                        # reads as a measured instant failure beside
                        # genuine timings, the same false verdict
                        # ``request_seconds`` refuses for the log line.
                        if clock_pinned():
                            _failed_after = "duration unknown (pinned clock)"
                        else:
                            _elapsed = monotonic_now() - query_started
                            try:
                                _usable = (
                                    math.isfinite(_elapsed)
                                    and _elapsed >= 0
                                    and math.copysign(1.0, _elapsed) > 0
                                )
                            except OverflowError, TypeError, ValueError:
                                _usable = False
                            _failed_after = (
                                f"after {_elapsed:.3f}s" if _usable else "duration unknown"
                            )
                        logger.warning(
                            "[%s] find-batch query failed %s: %s: %s",
                            self.request_id,
                            _failed_after,
                            type(exc).__name__,
                            str(exc)[:200],
                        )
                        # Like the 500 path below: the exception text (SQL,
                        # paths) is for the log, not the wire.
                        _METRICS.record_query_error(self.path)
                        results.append(
                            {"query": query, "error": "internal error while processing this query"}
                        )
        except IndexMissingError:
            self._respond(503, {"error": _INDEX_MISSING})
            return
        except Exception:
            # Malformed container or session/pool failure — answer 500 rather
            # than dropping the connection with a handler-thread traceback.
            logger.exception(
                "[%s] POST %s failed",
                self.request_id,
                (self.path or "").translate(_LOG_CONTROL_CHARS),
            )
            self._respond(500, {"error": "internal server error"})
            return
        self._respond(200, {"results": results})

    def _respond(
        self,
        status: int,
        payload: dict[str, Any] | str,
        extra_headers: dict[str, str] | None = None,
        *,
        send_body: bool = True,
        content_type: str = "application/json",
    ) -> None:
        # A pre-rendered string is the one exception to the JSON envelope:
        # ``/metrics`` is read by a scraper that wants the exposition itself,
        # not a JSON string carrying it.
        # ``allow_nan=False``: JSON cannot represent ``Infinity``/``NaN``,
        # so a poisoned figure raises here instead of emitting a
        # non-standard token a strict client rejects (or a lenient one
        # accepts as a latency/score verdict).
        data = (
            payload.encode("utf-8")
            if isinstance(payload, str)
            else json.dumps(payload, allow_nan=False).encode("utf-8")
        )
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        # Echo the correlation id so a client report can name the exact
        # log records for this request (MELT investigative path).
        if self.request_id != "-":
            self.send_header("X-Request-Id", self.request_id)
        # The payload is always JSON; forbid content-type sniffing so a
        # response can never be reinterpreted as HTML/script by a browser
        # pointed at the endpoint.
        self.send_header("X-Content-Type-Options", "nosniff")
        # Defense in depth for that browser: deny framing and script/style/
        # object sources outright.
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        # The service is served over plain HTTP on loopback and its only
        # public ingress is the operator's own reverse proxy, which owns
        # TLS: advertising HSTS here would pin an HTTP-only deployment to
        # a scheme it cannot serve.
        # Keep cached copies of snippet-derived responses out of browser and
        # intermediary caches.
        self.send_header("Cache-Control", "no-store")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        # A HEAD answer keeps the Content-Length the body would have had, so
        # the client reads the same headers a GET produces, but writes no
        # bytes: on a keep-alive connection the length left unfulfilled would
        # be read as the start of the next response.
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if send_body:
            self.wfile.write(data)

    def log_message(
        self,
        format: str,  # noqa: A002
        *args: Any,
    ) -> None:
        # The base class routes its own error records here (``log_error``);
        # the per-request outcome is :meth:`log_request`, which carries the
        # same correlation id so a client report quoting it reaches both.
        # Quiet at the default level: the CLI prints its own status line.  The
        # rendered record can carry a request-controlled path, so control
        # characters are stripped: a raw one lets a crafted path write a
        # second, forged log line.
        peer = self.client_address[0]
        record = (format % args).translate(_LOG_CONTROL_CHARS)
        logger.debug("[%s] %s %s", self.request_id, peer, record)

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """Record the request's outcome, replacing the stdlib's request line.

        The stdlib's version carries the request line and status but neither
        the latency nor this process's id, which is what a slow or failed
        request is actually looked up by.  Quiet at the default level, as
        before; a request slower than :data:`_SLOW_REQUEST_SECONDS` is raised
        to WARNING, because a warm find that stopped being warm leaves no
        other trace and a saturated pool only shows up as latency.  *size*
        is accepted to match the stdlib signature and intentionally unused:
        no caller logs a response length.
        """
        # Adopt the caller's id here too: log_request runs after the
        # handler returns, at a point where a response may have been
        # written without send_response ever firing (none in this tree,
        # but the stdlib also calls this for its own error paths).
        self.request_id = self._correlation_id()
        seconds = self.request_seconds()
        peer = self.client_address[0]
        record = f"{self.command} {self.path} {self.request_version}".translate(_LOG_CONTROL_CHARS)
        if seconds is None:
            # No clock started (unparseable request line): log the
            # outcome without a duration figure rather than ``0.000s``,
            # which would read as an instant answer it never was.
            logger.debug("[%s] %s %s -> %s (latency unknown)", self.request_id, peer, record, code)
            return
        logger.debug("[%s] %s %s -> %s in %.3fs", self.request_id, peer, record, code, seconds)
        if seconds >= _SLOW_REQUEST_SECONDS:
            safe_record = record.translate(_LOG_CONTROL_CHARS)
            logger.warning(
                "[%s] slow request: %s answered %s in %.3fs",
                self.request_id,
                safe_record,
                code,
                seconds,
            )


class _SlotReleaser:
    """Claim a handler slot's release exactly once, from either thread.

    The accept loop (``_FindServer.process_request``) and the handler
    thread (``process_request_thread``) can both reach the release when
    dispatch raises after the thread has started; the lock makes the
    first claim win and every later call a no-op, so the
    ``BoundedSemaphore`` never sees a second release.
    """

    def __init__(self, slots: threading.BoundedSemaphore) -> None:
        self._slots = slots
        self._lock = threading.Lock()
        self._claimed = False

    def release_once(self) -> None:
        """Release the slot if no caller has released it yet."""
        with self._lock:
            if self._claimed:
                return
            self._claimed = True
        self._slots.release()


class _FindServer(
    ThreadingHTTPServer
):  # pylint: disable=too-many-instance-attributes  # server lifecycle and connection state
    """The serving :class:`ThreadingHTTPServer`; owns and disposes the engine.

    ``server_close`` releases the engine's pooled DB connections instead of
    leaving them to interpreter exit: a stopped server generation must not
    pin up to ``pool_size + max_overflow`` SQLite handles in a process that
    starts and stops servers repeatedly (tests, embedded callers).

    Handler threads are bounded by ``_handler_slots``: the stdlib spawns
    one thread per connection, so without a bound a stalled-client flood
    accumulated threads (and their sessions) without limit.  Excess
    connections wait in the listen backlog instead.

    ``daemon_threads`` is True so a wedged keep-alive handler never keeps
    the process alive past ``shutdown``; ``block_on_close`` is False so
    ``server_close`` never joins a handler thread that is still reading a
    stalled body.  Without these, a client that opens a connection and
    holds it idle keeps one thread (plus its socket and session) for the
    full handler timeout, and ``server_close`` waits for it.
    """

    daemon_threads = True
    block_on_close = False
    engine: Any
    runtime_generation: str

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[BaseHTTPRequestHandler],  # noqa: N803
    ) -> None:
        super().__init__(server_address, RequestHandlerClass)
        self._handler_slots: threading.BoundedSemaphore = threading.BoundedSemaphore(
            _MAX_HANDLER_THREADS
        )
        #: Exactly-once slot releasers keyed weakly by request object,
        #: registered in :meth:`process_request` before dispatch (see
        #: there).  Weak keys: a dispatch failure before any handler
        #: thread started leaves no entry to leak -- it dies with the
        #: request.
        self._slot_releasers: weakref.WeakKeyDictionary[object, _SlotReleaser] = (
            weakref.WeakKeyDictionary()
        )
        #: Fallback for requests that cannot be weak-referenced (test
        #: doubles): ``id(request) -> (request, releaser)``.  Holding the
        #: request itself prevents ``id`` reuse from aliasing a stale
        #: entry onto a new request.
        self._slot_releasers_by_id: dict[int, tuple[object, _SlotReleaser]] = {}
        self._slot_releasers_lock = threading.Lock()
        self._in_flight = 0
        self._in_flight_changed = threading.Condition()
        #: Set by :meth:`drain` under ``_in_flight_changed``; every answer
        #: from then on closes its connection.  Holding the condition when
        #: flipping it makes the drain gate atomic with counting: a request
        #: whose line was read just before the drain either incremented the
        #: counter first (drain waits for it, and the count reaching zero
        #: is what closes the gate) or arrives while the drain is still
        #: waiting and is counted too (a keep-alive tail the drain must
        #: also wait out).  Only once the drain has returned — the count
        #: reached zero under the flip — does counting stop: a line read
        #: after that is refused without touching the engine that
        #: ``server_close`` is disposing.
        self.draining = False
        self._drain_done = False

    def request_started(self) -> bool:
        """Count one request whose request line has been read.

        Returns whether the request was counted.  After :meth:`drain` has
        returned (``_drain_done``), a request line read in that instant is
        refused by the handler without engine-backed dispatch; until then
        every line — including keep-alive requests arriving during the
        drain — is counted so drain waits for it.
        """
        with self._in_flight_changed:
            if self._drain_done:
                return False
            self._in_flight += 1
            return True

    def request_finished(self) -> None:
        """Uncount a request counted by :meth:`request_started`."""
        with self._in_flight_changed:
            self._in_flight -= 1
            self._in_flight_changed.notify_all()

    def drain(self, timeout: float) -> bool:
        """Stop accepting, then wait up to *timeout* s for requests in flight to answer.

        Call after ``serve_forever`` has returned and before ``server_close``,
        which disposes the engine the requests read.  An idle keep-alive
        connection is not in flight and is not waited for; a request it sends
        meanwhile is answered with ``Connection: close``.  Returns whether
        every request finished.
        """
        # Flip under the condition before the close: a refused connect means
        # draining.  Counting stays open while the drain waits, so a
        # keep-alive request landing mid-drain is waited for too; the gate
        # closes (``_drain_done``) only inside the same critical section
        # that observed the count at zero, so a request can never increment
        # after drain returned True and race ``server_close``'s dispose.
        # Splitting the check from the wait let drain observe a zero count
        # for a request that then incremented outside it.
        with self._in_flight_changed:
            self.draining = True
            self.socket.close()
            drained = self._in_flight_changed.wait_for(lambda: self._in_flight == 0, timeout)
            if drained:
                self._drain_done = True
            return drained

    #: ``Host`` values this generation answers to; empty means unrestricted
    #: (a non-loopback bind — see :func:`_loopback_allowed_hosts`).
    allowed_hosts: frozenset[str] = frozenset()
    #: Whether bound to a non-loopback interface.  Such a bind is reachable
    #: by any host that can route to it, so without :attr:`token` the
    #: computed and metrics endpoints are refused there (see
    #: :meth:`_FindHandler._non_loopback_refused`).
    is_non_loopback: bool = False
    #: The bearer token every path but ``/health`` requires, or None for an
    #: unauthenticated server.  Only a stateless server carries one.
    token: str | None = None
    #: This generation's exit-hook callback, set by :func:`serve`.
    #: ``server_close`` runs it (retiring the port file) and unregisters it,
    #: so a process cycling servers accumulates neither stale advertisements
    #: nor exit handlers.  It is a per-generation ``functools.partial``
    #: because ``atexit.unregister`` matches by callable alone — sharing one
    #: bare function would let one close drop every server's registration.
    _atexit_cleanup: functools.partial[None]
    #: Descriptor holding this generation's advertisement lock (see
    #: :func:`_advertisement_lock_acquire`), or -1 when the platform has
    #: no locking API and the lock is skipped.  Set by :func:`serve`
    #: before the port file is published; ``server_close`` closes it
    #: after retiring the advertisement, and the OS releases it if the
    #: process dies first.  The instance attribute is created in
    #: :func:`serve`, never at class level, so closing one generation
    #: cannot release another's lock through a shared default.
    _advertisement_lock_fd: int

    #: Per-server find defaults; every instance overwrites this class-level
    #: fallback in :func:`serve` (see there for why it cannot be a module
    #: global).
    find_defaults: ResemblConfig = _DEFAULT_FIND_PARAMS

    def set_atexit_cleanup(self, cleanup: functools.partial[None]) -> None:
        """Attach this generation's exit hook (called by :func:`serve`).

        Kept as a method so callers never poke the protected attribute from
        outside the class.
        """
        self._atexit_cleanup = cleanup

    def set_advertisement_lock_fd(self, fd: int) -> None:
        """Attach this generation's advertisement-lock descriptor.

        Same reasoning as :meth:`set_atexit_cleanup`: :func:`serve` owns
        the descriptor's lifetime (taken before the probe, released by
        :meth:`server_close` or on startup failure) but never pokes the
        protected attribute from outside the class.
        """
        self._advertisement_lock_fd = fd

    def server_bind(self) -> None:
        """Bind the socket without the reverse-DNS lookup ``HTTPServer`` makes.

        ``http.server.HTTPServer.server_bind`` fills ``server_name`` from
        ``socket.getfqdn(self.server_address[0])``, and that resolver call is
        not bounded: on a host whose resolver is slow or unreachable answered
        it took 35 s on the macOS CI runners, and the port file, which is what
        a ``find`` client waits for, is written only after the bind returns.
        Nothing here reads the field — ``_FindHandler`` answers JSON on the
        bound address and :func:`serve` derives the allowed ``Host`` values
        from the bind host and port itself — so the address the socket is
        bound to is what belongs in these stdlib attributes.
        """
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = port

    def process_request(self, request: Any, client_address: Any) -> None:
        """Run one request, bounded by ``_handler_slots``.

        Acquired in the accept loop, released when the handler thread
        finishes: excess connections queue in the listen backlog rather
        than spawning unbounded threads.  The acquire is bounded: an
        unbounded acquire in the accept loop means stalled handlers (a
        client that never sends its body, a request holding the pool)
        freeze ``serve_forever`` itself, so new accepts and ``shutdown``
        never run and the process wedges until the handler timeout expires.
        A timed-out slot closes the queued connection instead, and the
        client retries against a recovered loop.
        """
        # pylint: disable=consider-using-with  # slot released in process_request_thread
        if not self._handler_slots.acquire(timeout=_HANDLER_SLOT_TIMEOUT_SECONDS):
            _METRICS.record_handler_rejected()
            logger.warning(
                "handler slots exhausted: closed connection from %s without a response",
                client_address[0] if client_address else "unknown",
            )
            with suppress(OSError):
                request.close()
            return
        # Ownership of the slot passes to the handler thread once it
        # starts; until then the accept loop owns it.  A failure raised
        # after the thread started (a shutdown interrupt landing between
        # ``Thread.start()`` and the return) must not release it here as
        # well: the thread's own release would then be the second one and
        # ``BoundedSemaphore`` would reject it with a spurious thread
        # traceback for a request answered normally.  The releaser below
        # is claimed exactly once, under a lock, by whichever side
        # releases first, so both paths can call it safely.  It is
        # registered by request before dispatch so the handler thread
        # finds it however fast it starts.
        releaser = _SlotReleaser(self._handler_slots)
        lock = self._slot_registry()
        with lock:
            try:
                self._slot_releasers[request] = releaser
            except TypeError:
                self._slot_releasers_by_id[id(request)] = (request, releaser)
        try:
            super().process_request(request, client_address)
        except Exception:
            # ``ThreadingMixIn.process_request`` only constructs and
            # starts the handler thread, so an ``Exception`` here (e.g.
            # ``Thread.start`` refusing a new thread) means no handler
            # thread is running to pop the registry entry: unregister
            # it too, or the strong ``by_id`` fallback pins the request
            # (and its closed socket) for the life of the process, one
            # entry per failed dispatch.  A ``BaseException`` is not
            # unregistered: a shutdown interrupt can land after
            # ``Thread.start`` returned, with the thread already owning
            # the entry, and popping it here would make that thread fall
            # through to a second, unguarded slot release.
            with lock:
                try:
                    if self._slot_releasers.get(request) is releaser:
                        del self._slot_releasers[request]
                except TypeError:
                    entry = self._slot_releasers_by_id.get(id(request))
                    if entry is not None and entry[0] is request and entry[1] is releaser:
                        del self._slot_releasers_by_id[id(request)]
            releaser.release_once()
            raise
        except BaseException:
            releaser.release_once()
            raise

    _slot_registry_init_lock = threading.Lock()

    def _slot_registry(self) -> threading.Lock:
        """Return the slot-registry lock, creating the registry if absent.

        ``_FindServer.__new__`` test doubles never ran ``__init__``;
        creating the fields here keeps them on the real path instead of
        a divergent fallback.  Creation is serialized on a class-level
        lock: unsynchronized, two threads racing the lazy init each build
        their own registry lock (and dictionaries), and every later
        register/pop pair then guards the same weak dictionary with a
        different lock -- a pop can miss the releaser registered under
        the other lock and fall through to the unguarded direct
        ``BoundedSemaphore.release`` in :meth:`process_request_thread`,
        double-releasing a slot the accept loop also released.  The
        class lock is held only to create the fields (never to use
        them), so it cannot invert the registry lock's order.
        """
        lock = getattr(self, "_slot_releasers_lock", None)
        if lock is None:
            with _FindServer._slot_registry_init_lock:
                lock = getattr(self, "_slot_releasers_lock", None)
                if lock is None:
                    lock = self._slot_releasers_lock = threading.Lock()
                    self._slot_releasers = weakref.WeakKeyDictionary()
                    self._slot_releasers_by_id = {}
        return lock

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        """Run the handler thread body, releasing its slot on exit."""
        lock = self._slot_registry()
        with lock:
            try:
                releaser = self._slot_releasers.pop(request, None)
            except TypeError:
                entry = self._slot_releasers_by_id.pop(id(request), None)
                releaser = entry[1] if entry is not None and entry[0] is request else None
        try:
            super().process_request_thread(request, client_address)
        finally:
            if releaser is not None:
                releaser.release_once()
            else:
                self._handler_slots.release()

    def server_close(self) -> None:
        super().server_close()
        # Release this generation's entries from the process-wide result
        # cache, whose keys carry the engine URL.  Without this a stopped
        # generation's payloads (up to 32 MiB) outlived the engine that
        # produced them, and a process cycling servers accumulated them
        # until the LRU happened to evict past them.
        engine = getattr(self, "engine", None)
        if engine is not None:
            _result_cache_release(_db_cache_id(engine))
            # The result cache's per-database version probe holds a second
            # connection to this same database; releasing it with the engine
            # it was created for keeps the handle from outliving the
            # generation that opened it (see :func:`_version_probe_release`).
            _version_probe_release(engine)
            # Checked-out connections still finish their request and are
            # closed on return; idle pooled connections close now.
            engine.dispose()
        cleanup = getattr(self, "_atexit_cleanup", None)
        if cleanup is not None:
            # This generation is stopping: retire its advertisement now (only
            # while it still names our own port) and release its exit hook so
            # repeated serve/close cycles do not accumulate handlers.
            cleanup()
            atexit.unregister(cleanup)
        # Release the advertisement lock only after the port file is
        # retired: a successor takes the lock before its own probe, so
        # freeing it first would let the successor read this server's
        # still-published port, find the socket already closed above,
        # and proceed — harmless — but freeing it after cleanup keeps
        # the whole probe-to-publish window covered by exactly one
        # holder.  Closing the descriptor releases flock/msvcrt alike;
        # -1 marks the no-locking-API fallback where nothing is held.
        lock_fd = getattr(self, "_advertisement_lock_fd", None)
        if lock_fd is not None and lock_fd >= 0:
            self._advertisement_lock_fd = -1
            with suppress(OSError):
                os.close(lock_fd)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Swallow routine client-disconnection failures; delegate the rest.

        A client that hangs up mid-response (or mid-keep-alive read) surfaces
        as ``ConnectionError`` from ``_respond`` — routine under connection
        churn, and the default handler would print a full traceback per
        disconnect.  Anything unexpected still reaches the default handler
        so real bugs stay visible.
        """
        if isinstance(sys.exc_info()[1], ConnectionError | TimeoutError):
            return
        logger.error(
            "unhandled error serving %s",
            client_address[0] if client_address else "unknown",
            exc_info=sys.exc_info(),
        )
        super().handle_error(request, client_address)


def _advertisement_lock_acquire(port_file: str, existing_port: int | None) -> int:
    """Take the lifetime advertisement lock for *port_file*, or fail closed.

    The probe in :func:`serve` alone is check-then-act across processes:
    two starters can both pass it (neither has published yet), both bind
    different auto-ports, and the last publisher's port file orphans the
    first server for every ``find`` client.  Holding an flock on a
    never-replaced sidecar (``<port file>.lock``, the same pattern as the
    config-file lock) from before the probe until ``server_close``
    shrinks that window to the lock itself: whoever holds it is the only
    generation between probe and publish, and a running server keeps
    holding it, so a second starter fails here immediately instead of
    after its own startup build.

    Non-blocking on purpose: a held lock already proves a live or
    starting peer, so waiting would hang the second starter until the
    first exits — the refusal is the correct answer, with the
    advertised port when the peer has published one.  Returns the held
    descriptor (the caller keeps it open for the server's lifetime and
    ``server_close`` closes it).  The sidecar is never unlinked:
    deleting a lock file a peer holds open would let a third starter
    lock a fresh inode underneath it.  A sidecar that cannot even be
    opened fails closed with the same refusal — advertising over a lock
    nobody could take would reopen the race.
    """
    try:
        os.makedirs(os.path.dirname(port_file), mode=0o700, exist_ok=True)
        fd = os.open(port_file + ".lock", os.O_CREAT | os.O_RDWR, 0o600)
    except OSError as exc:
        raise ValueError(
            "another serve process is already running for this database"
            + (f" (port {existing_port})" if existing_port is not None else "")
            + " (advertisement lock unavailable)"
        ) from exc
    try:
        try:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            try:
                import msvcrt

                sidecar_lock_byte_ensure(fd)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except ImportError:
                # A platform with neither locking API (some non-CPython
                # builds) runs unlocked rather than refusing every serve:
                # the historical probe-only behavior, which proves a peer
                # dead before overwriting its advertisement.
                pass
    except OSError as exc:
        os.close(fd)
        raise ValueError(
            "another serve process is already running for this database"
            + (f" (port {existing_port})" if existing_port is not None else "")
        ) from exc
    return fd


def _advertisement_lock_release(fd: int) -> None:
    """Close an advertisement-lock descriptor from a failed :func:`serve`.

    Startup failures before the server instance exists cannot go through
    ``server_close``, so each of :func:`serve`'s own failure exits closes
    the descriptor through here.  -1 marks the already-released state
    ``server_close`` leaves behind, so a double release stays a no-op.
    """
    if fd >= 0:
        with suppress(OSError):
            os.close(fd)


def _find_defaults_load() -> ResemblConfig:
    """Return the find defaults this server answers with, from the CLI config.

    The server answers with the same threshold / permutation count as
    in-process find, so clients using the same config get warm cache hits
    instead of per-request rebuilds.  The values are carried on the server
    *instance* (like ``engine``): module globals would leak into any older
    server still serving another database in this process.

    A present but malformed or unreadable ``config.toml`` fails startup here
    (``ConfigError``) instead of silently serving defaults: ``load_config``
    reports the error and returns defaults for interactive use, but a server
    that binds with tuned thresholds silently replaced would answer every
    find with a different result set than the operator configured.
    """
    from .config import _read_config_dict, load_config

    # Fail fast on a malformed file; a missing file is the documented default run.
    _read_config_dict()
    cfg = load_config()
    # The config layer accepts thresholds up to 0.99; one that leaves fewer
    # than 2 bands would make the server refuse every request it serves.
    _bands_check(cfg.lsh_threshold, cfg.num_permutations)
    # The config layer leaves ``top_n`` unbounded (only the request path needs
    # a bound), so a config above ``_MAX_TOP_N`` would become a default the
    # endpoint refuses: every request that omitted ``top_n`` was answered 400
    # for a value the caller never sent.  The served default is clamped, and
    # the clamp is reported, since a client then gets fewer rows than
    # ``resembl find`` would return locally.
    served_top_n = min(cfg.top_n, _MAX_TOP_N)
    if served_top_n != cfg.top_n:
        logger.warning(
            "config top_n is %d, above the %d this server returns per "
            "request; requests that omit top_n are served with %d. "
            "Lower top_n in the config, or use the in-process find.",
            cfg.top_n,
            _MAX_TOP_N,
            served_top_n,
        )
    return ResemblConfig(
        lsh_threshold=cfg.lsh_threshold,
        top_n=served_top_n,
        num_permutations=cfg.num_permutations,
        ngram_size=cfg.ngram_size,
        jaccard_weight=cfg.jaccard_weight,
    )


def serve_token_check(token: str | None, *, stateless: bool) -> None:
    """Raise :class:`ValueError` unless *token* can gate this server.

    A token must be an RFC 6750 ``b64token`` of 32 to 256 characters, and
    only a stateless server takes one: a database server is reached by
    ``resembl find``, which sends none.  The message never carries the token.
    """
    if token is None:
        return
    if not (
        _SERVE_TOKEN_MIN <= len(token) <= _SERVE_TOKEN_MAX and _SERVE_TOKEN_RE.fullmatch(token)
    ):
        raise ValueError(
            f"RESEMBL_SERVE_TOKEN must be {_SERVE_TOKEN_MIN} to {_SERVE_TOKEN_MAX} "
            "characters of A-Z, a-z, 0-9 and -._~+/ (optionally ending in =)"
        )
    if not stateless:
        raise ValueError(
            "RESEMBL_SERVE_TOKEN applies to serve --stateless only; a database "
            "server is reached by resembl find, which sends no token"
        )


def _stateless_serve(host: str, port: int, token: str | None) -> _FindServer:
    """Bind a server that holds no database; see :func:`serve`."""
    find_defaults = _find_defaults_load()
    httpd = _FindServer((host, port), _FindHandler)
    httpd.engine = None
    httpd.find_defaults = find_defaults
    httpd.allowed_hosts = _loopback_allowed_hosts(host, int(httpd.server_address[1]))
    httpd.is_non_loopback = not _loopback_allowed_hosts(host, int(httpd.server_address[1]))
    httpd.token = token
    logger.debug(
        "serving without a database on %s:%d, find defaults %s",
        host,
        int(httpd.server_address[1]),
        ", ".join(f"{k}={v}" for k, v in find_defaults.items()),
    )
    return httpd


def serve(
    db_url: str | None, host: str = "127.0.0.1", port: int = 0, *, token: str | None = None
) -> _FindServer:
    """Start the find server for *db_url* and return the bound HTTP server.

    The fingerprint migration (if any) and the LSH index build run once at
    startup so serving is read-only; the port file is written on startup and
    removed on exit.

    A *db_url* of ``None`` serves without a database (``resembl serve
    --stateless``): nothing is opened, migrated or advertised, ``/score``,
    ``/band-keys``, ``/scheme``, ``/health`` and ``/metrics`` answer, and the
    find paths answer ``501``.  Replicas of such a server share no state.

    *token* (``RESEMBL_SERVE_TOKEN``) makes a stateless server require
    ``Authorization: Bearer <token>`` on every path but ``/health``, and
    lets it answer the computed endpoints and ``/metrics`` on a non-loopback
    bind.  :func:`serve_token_check` refuses a malformed token, or one with a
    *db_url*, before anything is opened.
    """
    serve_token_check(token, stateless=db_url is None)
    # Fail fast on a set-but-unusable runtime manifest, before any other
    # startup work: the operator configured /find-pinned, so a server that
    # binds and then answers 503 for every pinned request would read as
    # healthy while refusing the attested path.  Unset stays the
    # documented "refuses that endpoint" run.  Checked here, not only at
    # request time, so the misconfiguration surfaces at startup.
    manifest_path = runtime_manifest_path_get()
    if manifest_path is not None:
        try:
            with open(manifest_path, "rb") as f:
                f.read(1)
        except OSError as e:
            raise ValueError(
                f"RESEMBL_RUNTIME_MANIFEST={manifest_path!r} is not readable: {e}"
            ) from e
    if db_url is None:
        return _stateless_serve(host, port, token)
    from .database import create_db_engine

    # Refuse to double-serve: if a port file exists for this database and a
    # server is actually listening on it, another ``serve`` is already
    # running.  Starting a second one would silently orphan the first — both
    # bind different auto-ports, and find clients use the port file, which
    # the last starter overwrites.  (A stale port file whose port is dead is
    # ignored and replaced.)  The probe alone is check-then-act across
    # processes — two starters can both pass it before either publishes —
    # so the lifetime advertisement lock is taken first and held until
    # ``server_close``: whoever holds it is the only generation between
    # probe and publish (see :func:`_advertisement_lock_acquire`).  The
    # pre-read of the port file only names the peer in the refusal when
    # the lock is already held; the authoritative probe below still runs
    # under the lock, where no peer can publish between check and use.
    port_file = server_port_path(db_url, cache_dir_get())
    try:
        with open(port_file, encoding="utf-8") as f:
            advertised = f.read().strip()
        # Strict ASCII decimal in ``server_port_parse`` (the same rule the
        # find clients apply): the port file is unauthenticated, so a
        # planted file naming any listening local service (22, 3306, ...)
        # must read as no server here as well, not wedge every later
        # ``serve`` behind a probe of a foreign listener — and a negative
        # value must not reach ``create_connection`` as a ``gaierror``
        # fail-closed refusal.
        existing_port = server_port_parse(advertised)
    except OSError, ValueError:
        existing_port = None  # no port file, or malformed
    lock_fd = _advertisement_lock_acquire(port_file, existing_port)
    if existing_port is not None:
        try:
            # The probe socket must be closed: without a ``with`` it stays
            # open until garbage collection, so a process that cycles
            # ``serve`` calls (tests, embedded callers) accumulated one
            # descriptor per probe.
            with socket.create_connection(("127.0.0.1", existing_port), timeout=1):
                raise ValueError(
                    "another serve process is already running for this "
                    f"database (port {existing_port})"
                )
        except ConnectionRefusedError:
            pass  # stale port file — nothing listening; we'll replace it
        except ValueError:
            # Release the advertisement lock before refusing: a leaked
            # descriptor would refuse every later ``serve`` in this
            # process as a phantom peer, even after the real peer exits.
            _advertisement_lock_release(lock_fd)
            raise
        except OSError as exc:
            # A timeout (or any other transport error) does not prove the
            # advertised server is dead: a healthy server under load can
            # time out the 1s probe.  Treating it as stale would orphan
            # the live process by overwriting its port file.  Fail
            # closed instead so the caller retries once the first server
            # is confirmed gone.
            _advertisement_lock_release(lock_fd)
            raise ValueError(
                "another serve process is already running for this "
                f"database (port {existing_port})"
            ) from exc

    # Larger than the default pool: requests run one thread per connection,
    # and the default (5 + 10 overflow) was exhausted under concurrent load,
    # timing requests out after 30s.  SQLite in WAL mode handles many
    # concurrent readers fine.
    engine = create_db_engine(db_url, pool_size=32, max_overflow=64)
    try:
        with Session(engine) as session:
            find_defaults = _find_defaults_load()

            # One-time migration + index build, before any request is served.
            # The migration worker count scales with the database (spawning a
            # worker per CPU for a small database costs more than the work).
            from .core import adaptive_worker_count, available_cpu_count, fingerprints_need_reindex

            if fingerprints_need_reindex(
                session, find_defaults.ngram_size, find_defaults.num_permutations
            ):
                from sqlmodel import func, select

                from .models import Snippet

                num_snippets = session.exec(select(func.count(col(Snippet.checksum)))).one()
                reindex_result = db_reindex(
                    session,
                    jobs=adaptive_worker_count(num_snippets, available_cpu_count()),
                    ngram_size=find_defaults.ngram_size,
                    num_perm=find_defaults.num_permutations,
                )
                if "error" in reindex_result:
                    # Serving over the unmigrated fingerprints would let the
                    # index build below restamp them as current, silently
                    # masking the migration; fail the startup instead (the
                    # enclosing `except BaseException` disposes the engine).
                    raise IndexBuildError(reindex_result["error"])
            # Build the index only if it is missing or was built with different
            # parameters — rebuilding an already-current index on every restart
            # would make serve startup pay the full build (~2 min at 500k) each
            # time, which bites under process managers that restart often.
            from .lsh import lsh_meta_get, lsh_meta_matches

            meta = lsh_meta_get(session)
            if not lsh_meta_matches(
                meta, find_defaults.lsh_threshold, find_defaults.num_permutations
            ) and (
                lsh_index_build(
                    session, find_defaults.lsh_threshold, find_defaults.num_permutations
                )
                is None
            ):
                # Serving without the index would answer every find with
                # zero matches while lsh_meta still advertises a complete
                # index — the silent-data-loss shape the reindex check
                # above already refuses.  Fail startup instead (the
                # enclosing `except BaseException` disposes the engine).
                raise IndexBuildError(
                    "could not build the LSH index at startup (another "
                    "process may be writing to this database, or the "
                    "parameters are invalid); retry once it is idle"
                )
    except BaseException:
        # A warm-up failure (e.g. a database error during the migration
        # reindex or index build) must not leak the engine either: it holds
        # up to pool_size + max_overflow SQLite handles once warmed, and this
        # process keeps running (embedded callers, test harnesses) after
        # serve raises.  Same contract as the bind-failure dispose below.
        # The advertisement lock goes with it: a leaked descriptor would
        # refuse every later serve in this process as a phantom peer.
        engine.dispose()
        _advertisement_lock_release(lock_fd)
        raise

    # A failed bind (port already in use) must not leak the engine: it holds
    # up to pool_size + max_overflow SQLite handles once warmed, and this
    # process keeps running (embedded callers, test harnesses) after serve
    # raises.
    try:
        httpd = _FindServer((host, port), _FindHandler)
    except BaseException:
        engine.dispose()
        _advertisement_lock_release(lock_fd)
        raise
    # Per-instance shared state (see _FindHandler.engine): each server
    # generation carries its own engine and find defaults.  The
    # advertisement lock joins them here, before the port file is
    # published, so the publish-failure path below (which closes through
    # ``server_close``) releases it exactly once.
    httpd.engine = engine
    httpd.set_advertisement_lock_fd(lock_fd)
    httpd.runtime_generation = _seeded_uuid_hex()
    httpd.find_defaults = find_defaults
    httpd.allowed_hosts = _loopback_allowed_hosts(host, int(httpd.server_address[1]))
    httpd.is_non_loopback = not httpd.allowed_hosts
    tmp_port_path: str | None = None
    tmp_port_path_open = False
    try:
        # 0o700 at creation: the cache dir holds the advertisement, and both
        # clients trust its contents to name the port they send their query
        # to, so nothing in it should be readable or writable by another
        # account on a shared host.  An existing directory keeps whatever
        # permissions the user gave it.
        os.makedirs(os.path.dirname(port_file), mode=0o700, exist_ok=True)
        # mkstemp (O_EXCL, random suffix): a predictable pid temp name let a
        # local planter symlink it at a victim file, truncating it on write.
        # Publish via write-temp-then-rename: ``open(port_file, "w")``
        # truncates in place, so a find client racing this write could read
        # an empty or half-written port number and wrongly conclude no
        # server is running.  ``os.replace`` flips the whole advertisement
        # atomically (POSIX rename semantics; also atomic on Windows), and
        # a same-directory temp keeps the rename on one filesystem.  The
        # temp is created 0o600 rather than with the process umask, so the
        # advertised port is not world-readable even before the rename.
        import tempfile

        fd, tmp_port_path = tempfile.mkstemp(
            dir=os.path.dirname(port_file), prefix=".server-", suffix=".tmp"
        )
        tmp_port_path_open = True
        fd_open = True
        try:
            with open(fd, "w", encoding="utf-8") as f:
                fd_open = False
                f.write(str(httpd.server_address[1]))
                f.flush()
                os.fsync(f.fileno())
        finally:
            if fd_open:
                with suppress(OSError):
                    os.close(fd)
        os.replace(tmp_port_path, port_file)
        tmp_port_path_open = False
        # fsync the directory so the rename itself survives an OS crash;
        # without it the port file can vanish while the server keeps
        # listening, orphaning it for every find client.  Windows cannot
        # open a directory for fsync, so failures are ignored (same
        # pattern as resembl.core._fsync_quiet).
        try:
            dir_fd = os.open(os.path.dirname(port_file), os.O_RDONLY)
        except OSError as e:
            logger.warning(
                "Could not open directory %s for port-file sync: %s",
                os.path.dirname(port_file),
                e,
            )
            dir_fd = None
        if dir_fd is not None:
            try:
                os.fsync(dir_fd)
            except OSError as e:
                logger.warning("Could not sync port-file directory: %s", e)
            finally:
                os.close(dir_fd)
    except BaseException:
        # A failed advertisement must not leak the bound server and its
        # warm engine pool (same reasoning as the bind-failure dispose
        # above): ``server_close`` disposes the engine.  The temp is
        # removed only here — after a successful replace it no longer
        # exists, and deleting it then would unlink the live port file.
        if not tmp_port_path_open or tmp_port_path is None:
            httpd.server_close()
            raise
        with suppress(OSError):
            os.remove(tmp_port_path)
        httpd.server_close()
        raise

    # The advertisement's lifecycle is owned by the server instance: closing
    # it retires the file (while it still names our port) and releases this
    # registration, so repeated serve/close cycles do not accumulate exit
    # handlers.  The hook remains only as a backstop for callers that never
    # close the returned server.
    port = int(httpd.server_address[1])
    # The configuration this generation actually serves with, on one line at
    # DEBUG (`resembl serve -v`): the served database (password masked), where
    # the advertisement lives, and the find defaults every request that omits
    # a parameter inherits.  A long-lived process otherwise gives an operator
    # no way to tell which config file it read at startup.
    logger.debug(
        "serving %s on %s:%d (port file %s), find defaults %s",
        db_url_mask(db_url),
        host,
        port,
        port_file,
        ", ".join(f"{k}={v}" for k, v in find_defaults.items()),
    )
    cleanup = functools.partial(port_file_cleanup, port_file, port)
    httpd.set_atexit_cleanup(cleanup)
    atexit.register(cleanup)
    return httpd
