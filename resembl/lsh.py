"""A database-backed MinHash LSH index for resembl (SQLite, PostgreSQL,
MySQL/MariaDB, DuckDB).

Why a database table instead of datasketch's in-memory
:class:`~datasketch.MinHashLSH`?

- The in-memory index must be rebuilt and pickled to a cache file on every
  change; for large databases that pickle is hundreds of megabytes and takes
  seconds to write and read back.
- Here the band buckets live in ordinary tables.  Building the index
  streams rows in batches, queries hit a handful of indexed lookups, and
  single snippet additions/deletions update only that snippet's rows.

The banding math is identical to datasketch's ``_optimal_param`` (same
error integrals, see ``resembl.minhash.optimal_param``), so recall
behavior at a given threshold is equivalent.  Bucket keys are derived
directly from the packed uint32 fingerprints (see ``scoring.minhash_pack``),
which avoids constructing MinHash objects during index builds.

The band-slicing behavior derived from datasketch is MIT-licensed
(Copyright (c) 2015 ekzhu); see NOTICE for the full grant.
"""

from __future__ import annotations

import logging
import math
import os
import struct
import threading
import weakref
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from functools import lru_cache
from typing import TYPE_CHECKING, NamedTuple, Protocol

from sqlalchemy import Connection, Engine, TextClause
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session as OrmSession
from sqlmodel import Session, col, select, text

from .models import FINGERPRINT_VERSION, LSH_BUCKET_KEY_MAX, AppMeta
from .paths import _ASCII_LOWER_TABLE
from .scoring import MAX_NUM_PERM, MINHASH_MAGIC, minhash_num_perm, minhash_pack

if TYPE_CHECKING:
    from .minhash import MinHash

logger = logging.getLogger(__name__)


@lru_cache(maxsize=64)
def banding_params(threshold: float, num_perm: int) -> tuple[int, int]:
    """Return the ``(b, r)`` banding for a ``(threshold, num_perm)`` pair.

    The banding is a pure function of its inputs, but the search evaluates
    false-positive/false-negative probability integrals for every ``(b, r)``
    split (~13 ms) — and it was being recomputed on every :class:`ResemblLSH`
    construction, i.e. every query.  Caching the result turns a ~13 ms
    per-query cost into a dict lookup.  ``resembl.minhash`` (and with it
    numpy) is imported lazily inside this function, so commands that never
    build or query the index (``list``, ``export``, …) skip the numpy
    startup cost.
    The 64-entry cache keeps varied-threshold workflows (a script cycling
    many thresholds) from thrashing and re-paying the integral on evictions.
    """
    from .minhash import optimal_param

    return optimal_param(threshold, num_perm, 0.5, 0.5)


#: SQL for reading the single LSH metadata row (see ``LSHMeta``).
_META_SELECT = "SELECT threshold, num_perm FROM lsh_meta WHERE id = 1"

_INSERT_SQLITE = (
    "INSERT OR IGNORE INTO lsh_bucket (band, bucket, checksum) "
    "VALUES (:band, :bucket, :checksum)"
)

_INSERT_PG = (
    "INSERT INTO lsh_bucket (band, bucket, checksum) "
    "VALUES (:band, :bucket, :checksum) ON CONFLICT DO NOTHING"
)

_INSERT_MYSQL = (
    "INSERT IGNORE INTO lsh_bucket (band, bucket, checksum) VALUES (:band, :bucket, :checksum)"
)

_INSERT_PLAIN = "INSERT INTO lsh_bucket (band, bucket, checksum) VALUES (:band, :bucket, :checksum)"

#: Upsert variants for the single-row ``lsh_meta`` / ``app_meta`` upserts.
_META_UPSERT_SQLITE_PG = (
    "INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, :t, :n) "
    "ON CONFLICT(id) DO UPDATE SET threshold = :t, num_perm = :n"
)
_META_UPSERT_MYSQL = (
    "INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, :t, :n) "
    "ON DUPLICATE KEY UPDATE threshold = :t, num_perm = :n"
)
_META_UPSERT_DUCKDB = (
    "INSERT INTO lsh_meta (id, threshold, num_perm) VALUES (1, :t, :n) "
    "ON CONFLICT (id) DO UPDATE SET threshold = :t, num_perm = :n"
)

_VERSION_UPSERT_SQLITE_PG = (
    "INSERT INTO app_meta ({k}, {v}) VALUES (:k, :v) ON CONFLICT({k}) DO UPDATE SET {v} = :v"
)
_VERSION_UPSERT_MYSQL = (
    "INSERT INTO app_meta ({k}, {v}) VALUES (:k, :v) ON DUPLICATE KEY UPDATE {v} = :v"
)
_VERSION_UPSERT_DUCKDB = (
    "INSERT INTO app_meta ({k}, {v}) VALUES (:k, :v) ON CONFLICT ({k}) DO UPDATE SET {v} = :v"
)


class _IdentifierPreparer(Protocol):
    def quote(self, name: str, /) -> str: ...

    def __hash__(self) -> int: ...


class _Dialect(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def identifier_preparer(self) -> _IdentifierPreparer: ...


class _Bind(Protocol):
    @property
    def dialect(self) -> _Dialect: ...


class _BoundSession(Protocol):
    def get_bind(self) -> _Bind: ...


@lru_cache(maxsize=16)
def _quoted_app_meta_cols(preparer: _IdentifierPreparer) -> tuple[str, str]:
    """Quoted ``app_meta`` ``key``/``value`` columns for a dialect preparer.

    Cached by the preparer object: quoting is a pure function of the
    preparer, and ``_stamp_get``/``_stamp_set`` re-derive it on every stamp
    read/write (every ``find`` and every add's reconcile).  SQLAlchemy
    preparers are per-engine objects, so the bounded cache stays tiny.
    """
    return preparer.quote("key"), preparer.quote("value")


def _app_meta_cols(session: _BoundSession) -> tuple[str, str]:
    """``app_meta``'s ``key`` and ``value`` columns, quoted for the session's dialect.

    ``key`` is a reserved word in MySQL, so an unquoted reference is a syntax
    error there (``near 'key = ...'``) even though SQLite, PostgreSQL and
    DuckDB accept it.  The dialect's identifier preparer knows which quoting
    character to emit.
    """
    return _quoted_app_meta_cols(session.get_bind().dialect.identifier_preparer)


def dialect_name(session: _BoundSession) -> str:
    """Return the SQLAlchemy dialect name of the session's connection."""
    return session.get_bind().dialect.name


#: Rows per multi-row ``VALUES`` statement on DuckDB.  DuckDB's Python
#: executemany path is pathologically slow (~7k rows/s measured) while
#: multi-row VALUES inserts reach ~93k rows/s — the difference dominates
#: the one-time index build on DuckDB (cold find at 15k snippets: 65s vs
#: ~5s on SQLite).  Statements of 1000 rows keep the SQL string small.
_DUCKDB_VALUES_CHUNK = 1000

#: Rows per executemany batch on the incremental-sync insert path
#: (:meth:`ResemblLSH.insert_batch`), bounding statement size like
#: ``_DUCKDB_VALUES_CHUNK`` does for DuckDB.
_INSERT_CHUNK = 10_000

#: Keep UNION terms and bind parameters within SQLite limits.
_QUERY_BAND_CHUNK = 400


def sql_text_literal(value: object) -> str:
    """Render *value* as a quoted DuckDB SQL string literal.

    Single quotes are doubled — standard SQL escaping, and complete for
    DuckDB because it treats backslash literally inside string literals
    (no ``\\`` escape sequences).  This is the single escaping invariant for
    every DuckDB multi-row ``VALUES`` fast path in the package:
    :func:`insert_rows` interpolates bucket keys (hex by construction) and
    checksums (primary keys copied verbatim from snippet rows — a hostile
    ``merge`` source database may carry arbitrary strings there, where a
    bare ``'{checksum}'`` would let ``x'), ... --`` break out of the
    statement), and ``resembl.core`` builds its snippet-column literals on
    this function.
    """
    return "'" + str(value).replace("'", "''") + "'"


def insert_rows(session: Session, sql: str, rows: Sequence[Mapping[str, object]]) -> None:
    """Insert *rows* with the dialect's fastest strategy.

    SQLite hands the DBAPI cursor the ``executemany`` directly: SQLAlchemy's
    per-row parameter construction (``construct_params``) plus statement
    initialisation measured ~35% of a large index build, and bypassing them
    is 1.73x faster (525k -> 906k rows/s on a 200k-row build).  Other
    dialects keep SQLAlchemy's C-accelerated executemany, and DuckDB uses
    multi-row ``VALUES`` statements, which measured 13x faster than its
    executemany path.  ``ON CONFLICT`` suffixes present in *sql* (the
    incremental-sync variant) are preserved.

    The row values are ``(band: int, bucket: str, checksum: str)`` — band
    is a small integer; bucket and checksum pass through
    :func:`sql_text_literal` before interpolation (checksums are hex
    digests for locally written snippets, but merge sources supply their
    own keys, so they are escaped rather than trusted).
    """
    if not rows:
        return
    dialect = dialect_name(session)
    if dialect == "sqlite" and ":band" in sql:
        # Rewrite the named placeholders to sqlite3's qmark style.  The
        # explicit ``flush`` preserves the autoflush ``session.execute``
        # would have performed before the insert (``session.connection()``
        # does not autoflush); it is a no-op when nothing is pending.
        session.flush()
        session.connection().exec_driver_sql(
            sql.replace(":band", "?").replace(":bucket", "?").replace(":checksum", "?"),
            [(row["band"], row["bucket"], row["checksum"]) for row in rows],
        )
        return
    if dialect != "duckdb":
        OrmSession.execute(session, text(sql), params=rows)
        return
    conflict = " ON CONFLICT DO NOTHING" if "ON CONFLICT" in sql else ""
    for start in range(0, len(rows), _DUCKDB_VALUES_CHUNK):
        chunk = rows[start : start + _DUCKDB_VALUES_CHUNK]
        values = ",".join(
            f"({row['band']}, {sql_text_literal(row['bucket'])}, "
            f"{sql_text_literal(row['checksum'])})"
            for row in chunk
        )
        # exec_driver_sql, not text(): the statement has no bind parameters,
        # and text()'s marker scan would misread literal ``$n`` / ``:name``
        # sequences inside values as bind placeholders.
        session.connection().exec_driver_sql(
            f"INSERT INTO lsh_bucket (band, bucket, checksum) VALUES {values}{conflict}"
        )


def _insert_sql(session: _BoundSession) -> str:
    """Return the dialect-appropriate upsert-ignore statement.

    SQLite: ``INSERT OR IGNORE``; MySQL/MariaDB: ``INSERT IGNORE``;
    PostgreSQL/DuckDB: ``ON CONFLICT DO NOTHING``.
    """
    dialect = dialect_name(session)
    if dialect == "mysql":
        return _INSERT_MYSQL
    if dialect in ("postgresql", "duckdb"):
        return _INSERT_PG
    return _INSERT_SQLITE


def build_insert_sql(session: Session) -> str:
    """Return the insert used by one-time index builds.

    Build rows are unique by construction (one row per band per snippet,
    checksums are primary keys), so a plain ``INSERT`` is correct — and
    DuckDB's ``ON CONFLICT`` handling is ~7x slower than a plain insert,
    which dominates the one-time build there.  The incremental sync path
    keeps the conflict-ignore variants (idempotency matters there).
    """
    if dialect_name(session) == "duckdb":
        return _INSERT_PLAIN
    return _insert_sql(session)


def _meta_upsert_sql(session: _BoundSession) -> str:
    """Return the dialect-appropriate single-row upsert for ``lsh_meta``."""
    dialect = dialect_name(session)
    if dialect == "mysql":
        return _META_UPSERT_MYSQL
    if dialect == "duckdb":
        return _META_UPSERT_DUCKDB
    return _META_UPSERT_SQLITE_PG


def _version_upsert_sql(session: _BoundSession) -> str:
    """Return the dialect-appropriate upsert for an ``app_meta`` key/value.

    The statements are templates because ``key`` is reserved in MySQL: the
    column names go in through :func:`_app_meta_cols`, quoted for the dialect.
    """
    dialect = dialect_name(session)
    if dialect == "mysql":
        sql = _VERSION_UPSERT_MYSQL
    elif dialect == "duckdb":
        sql = _VERSION_UPSERT_DUCKDB
    else:
        sql = _VERSION_UPSERT_SQLITE_PG
    key_col, value_col = _app_meta_cols(session)
    return sql.format(k=key_col, v=value_col)


def table_ensure(session: Session) -> None:
    """Create the LSH tables if they do not exist yet (idempotent).

    Also backfills the model's indexes on pre-existing tables:
    ``create_all`` is check-first and never adds an index declared after
    a table's creation, so a database opened only through this fallback
    (``serve``, embedded callers — never a CLI ``db_create``) kept the
    old full scans on ``collection`` / ``snippet_checksum`` / bucket
    ``checksum`` deletes indefinitely.
    """
    from sqlalchemy import Engine

    from .database import ensure_schema

    bind = session.get_bind()
    # ``get_bind`` types as Engine | Connection; ``create_all`` and
    # ``_ensure_indexes`` both need the engine (a Connection bind would
    # need the statements on that connection instead).
    engine: Engine = bind if isinstance(bind, Engine) else bind.engine
    session.commit()
    # Routed through ``ensure_schema`` (not a bare ``create_all``) so the
    # cold-start creation race is serialized in-process and retried
    # across processes here too: ``lsh_index_clear`` reaches this point
    # outside ``_ensure_tables_once``'s lock, and a second process
    # cold-building the same database races its CREATEs all the same.
    ensure_schema(engine)


#: Process-wide guard: the CLI creates all tables at startup (``db_create``),
#: so ``ResemblLSH`` only needs to run the DDL fallback once per *engine*.
#: Calling ``create_all`` per construction put a DDL transaction on *every*
#: find request, which thrashed the serve process's connection pool under
#: concurrent load.  The marker is a weak set of engines, not a plain bool:
#: one process can hold several engines (two ``serve`` calls, tests), and a
#: process-wide flag set by the first engine would silently skip the DDL
#: fallback for every later engine's still-uncreated tables.  Weak refs keep
#: disposed engines (and their pools) collectable.
_TABLES_ENSURED: weakref.WeakSet[object] = weakref.WeakSet()
_TABLES_ENSURED_LOCK = threading.Lock()


def _ensure_tables_once(session: Session) -> None:
    """Run :func:`table_ensure` at most once per session bind.

    Serve runs one handler thread per request, and the first concurrent
    finds after startup all construct a :class:`ResemblLSH` at the same
    time.  Without the lock each thread would run ``create_all``
    (checkfirst) concurrently and lose the race between its has-table probe
    and another thread's CREATE — surfacing as a spurious "table already
    exists" / "database is locked" failure on real requests.
    """
    engine = session.get_bind()
    with _TABLES_ENSURED_LOCK:
        if engine not in _TABLES_ENSURED:
            table_ensure(session)
            _TABLES_ENSURED.add(engine)


#: Process-local rebuild locks; weak values release idle database keys.
#: The guard covers registry access only, never SQL or a rebuild.
_BUILD_LOCKS: weakref.WeakValueDictionary[object, threading.RLock] = weakref.WeakValueDictionary()
_BUILD_LOCKS_GUARD = threading.Lock()

#: Per-bind SQLite lock keys, resolved once per engine.  ``index_build_lock``
#: runs on every snippet add/delete, so its ``PRAGMA database_list`` probe
#: (a round trip plus a ``realpath``) used to tax each one only to rediscover
#: the same key.  The URL-derived key is fixed for an engine's lifetime —
#: an engine never changes which file it opens — so caching it per bind is
#: exact, not a heuristic: two engines over the same file still resolve to
#: the same realpath key and share one fence.  Weak keys keep disposed
#: engines collectable, like ``_TABLES_ENSURED``.
_BUILD_LOCK_KEYS: weakref.WeakKeyDictionary[object, object] = weakref.WeakKeyDictionary()
_BUILD_LOCK_KEYS_GUARD = threading.Lock()


def _sqlite_build_lock_key(bind: Engine | Connection) -> object:
    """Return the rebuild-lock key for one SQLite bind.

    File databases key by the main database's real path (so two engines —
    or two spellings of one path — share a fence); filename-less databases
    (``:memory:``, shared-cache memory names, a bare ``sqlite://``) share
    the one ``("sqlite", None)`` fence.  Derived from the engine URL
    instead of a ``PRAGMA database_list`` round trip: the URL's database is
    the file the engine opens, and ``realpath`` collapses the relative /
    absolute / symlinked spellings the same way the pragma readout did.
    """
    engine: Engine = bind if isinstance(bind, Engine) else bind.engine
    url = engine.url
    database = url.database
    if not database or database == ":memory:":
        return ("sqlite", None)
    # ``file:<name>`` URIs with ``mode=memory`` name a shared in-memory
    # database, not a file: the pragma keyed those by their (empty)
    # filename, i.e. the shared fence.  A ``mode=ro``/``rwc`` URI names a
    # real file and keys by path below.
    query = url.query or {}
    if database.startswith("file:") and query.get("mode") == "memory":
        return ("sqlite", None)
    return os.path.realpath(database.removeprefix("file:"))


@contextmanager
def index_build_lock(session: Session) -> Generator[None]:
    """Hold a process-local index-rebuild lock for *session*'s database.

    SQLite file databases share a lock by the main database's real path, even
    across engines and path aliases. Filename-less SQLite databases share one
    lock, including private in-memory databases. Non-SQLite databases use the
    bind identity. This does not serialize separate processes.

    A rebuild is destructive by design: it drops ``lsh_bucket`` and repopulates
    it.  Two rebuilds running at once in the same process interleave their
    clears and inserts, and whichever finishes last stamps ``lsh_meta`` — so
    the metadata advertises a complete index while the other build's rows are
    missing, and every later find silently answers with a fraction of its
    matches.  ``serve`` runs one handler thread per request, so this is
    reachable there; holding the lock for the whole rebuild removes the
    interleaving.  Reentrant so a build that needs another locked step does
    not deadlock against itself.
    """
    bind = session.get_bind()
    key: object = bind
    if bind.dialect.name == "sqlite":
        # The key is fixed for an engine's lifetime, so resolve it once
        # (from the URL — no round trip) and reuse it: this lock wraps
        # every snippet add/delete, and re-probing per entry taxed each.
        with _BUILD_LOCK_KEYS_GUARD:
            key = _BUILD_LOCK_KEYS.get(bind)
            if key is None:
                key = _sqlite_build_lock_key(bind)
                _BUILD_LOCK_KEYS[bind] = key
    with _BUILD_LOCKS_GUARD:
        lock = _BUILD_LOCKS.get(key)
        if lock is None:
            lock = _BUILD_LOCKS[key] = threading.RLock()
    with lock:
        yield


def lsh_meta_get(session: Session) -> tuple[float, int] | None:
    """Return ``(threshold, num_perm)`` of the built index, or ``None``.

    A missing ``lsh_meta`` table (pre-migration database) reads as no
    index, so the caller rebuilds it.  Any other database error (a
    ``database is locked`` during a concurrent build, a dropped column)
    is a different signal: returning ``None`` there would make the
    caller rebuild an index that already exists, and the rebuild's
    ``lsh_meta_set`` overwrites the winner's metadata while its rows
    are still being written — silently serving a fraction of matches.
    Log the failure and re-raise so the caller fails instead of
    rebuilding on a transient lock.
    """
    try:
        row = OrmSession.execute(session, _meta_select_stmt()).one_or_none()
    except OperationalError as exc:
        # ASCII-only fold: DB driver messages are ASCII; folding the
        # message the way a Unicode reader would (long s -> s) could
        # match "no such table" on a message that does not say it.
        message = str(exc).translate(_ASCII_LOWER_TABLE)
        if "no such table" in message or "does not exist" in message or "doesn't exist" in message:
            return None
        logger.error(
            "Could not read the LSH index metadata: %s. "
            "Failing instead of rebuilding a possibly-current index.",
            exc,
        )
        raise
    if row is None:
        return None
    try:
        # ``int()`` alone truncates a fractional count (``128.9`` read
        # through a REAL column of a hand-edited database becomes ``128``)
        # and maps ``True`` to ``1``: both would let ``lsh_meta_matches``
        # certify an index whose stored identity is not the requested one.
        # Only an integral value is a count; anything else is the corrupt
        # row the handler below already routes to a rebuild.
        num_perm = row[1]
        if isinstance(num_perm, bool) or (
            isinstance(num_perm, float) and not num_perm.is_integer()
        ):
            raise ValueError(f"non-integral num_perm in lsh_meta row: {num_perm!r}")
        return float(row[0]), int(num_perm)
    except OverflowError, TypeError, ValueError:
        # A corrupt row (text in the REAL column of a foreign or
        # hand-edited database, a count too large for a float) must not
        # crash every find: reading it as no index routes through the
        # rebuild that overwrites it, like the missing-table case above.
        logger.error(
            "Corrupt lsh_meta row %r; treating the index as missing so it rebuilds.",
            tuple(row),
        )
        return None


def lsh_meta_set(session: Session, threshold: float, num_perm: int) -> None:
    """Record that ``lsh_bucket`` holds a complete index (id = 1)."""
    OrmSession.execute(
        session, _meta_upsert_stmt(dialect_name(session)), {"t": threshold, "n": num_perm}
    )
    session.commit()


def lsh_meta_clear(session: Session) -> None:
    """Remove the metadata row (the index must be rebuilt)."""
    OrmSession.execute(session, _meta_clear_stmt())
    session.commit()


#: Tolerance for comparing the stored index threshold with the requested
#: one.  MySQL and DuckDB render the ORM's generic ``Float`` column as a
#: 4-byte single-precision FLOAT, whose representation error near typical
#: thresholds (~6e-8 for 0.7) dwarfs the previous 1e-9 comparison — every
#: ``find`` then believed the stored index used a different threshold and
#: silently rebuilt it in full.  Banding parameters are identical for
#: thresholds far closer than 1e-6 apart, so the slack never changes query
#: behavior.  (SQLite and PostgreSQL store 8-byte doubles, unaffected.)
_THRESHOLD_MATCH_TOLERANCE = 1e-6


def lsh_meta_matches(meta: tuple[float, int] | None, threshold: float, num_perm: int) -> bool:
    """Return True when a built index matches the requested parameters.

    *meta* is an ``lsh_meta_get`` result.  The threshold compares with a
    small tolerance because the stored value may round-trip through a
    single-precision column (see ``_THRESHOLD_MATCH_TOLERANCE``); anything
    else means the index must be rebuilt.

    The tolerance alone is not sufficient: ``banding_params`` is a step
    function of the threshold, and a flip can fall inside the tolerance
    window (0.1406 bands as ``(59, 2)`` at 128 permutations, 0.1406009 as
    ``(58, 2)``).  Accepting the stored index there would query bands the
    requested threshold never builds, so a within-tolerance pair is only a
    match when both thresholds derive the same banding.
    """
    if meta is None or meta[1] != num_perm:
        return False
    # A non-finite stored or requested threshold never matches: with both
    # at ``inf``, ``abs(inf - inf)`` is NaN (not ``>=`` the tolerance) and
    # ``inf == inf`` held, so a corrupt stored row matched a matching
    # request and the unusable index was queried instead of rebuilt.
    # ``math.isfinite`` overflows on an int too large for a float, so the
    # probe is guarded the way ``optimal_param`` guards it: such a value
    # is corrupt, not a crash.  A bool never matches either (``True``
    # would take the equality arm against a stored 1.0 below).
    if isinstance(meta[0], bool) or isinstance(threshold, bool):
        return False
    try:
        finite_meta = math.isfinite(meta[0])
        finite_threshold = math.isfinite(threshold)
    except OverflowError, TypeError, ValueError:
        return False
    if not finite_meta or not finite_threshold:
        return False
    if abs(meta[0] - threshold) >= _THRESHOLD_MATCH_TOLERANCE:
        return False
    if meta[0] == threshold:
        return True
    try:
        return banding_params(meta[0], num_perm) == banding_params(threshold, num_perm)
    except ValueError:
        return False


#: The three ``app_meta`` stamps describing the stored fingerprint population.
_VERSION_STAMP_KEY = "fingerprint_version"
_NGRAM_STAMP_KEY = "fingerprint_ngram"
_PERM_STAMP_KEY = "fingerprint_num_perm"

#: All stamp keys in one tuple (the combined reader's ``IN`` clause).
_STAMP_KEYS = (_VERSION_STAMP_KEY, _NGRAM_STAMP_KEY, _PERM_STAMP_KEY)


def _stamp_get(session: Session, key: str) -> int | None:
    """Return one integer ``app_meta`` stamp, or ``None`` if unset or corrupt."""
    key_col, value_col = _app_meta_cols(session)
    # ``key`` is the primary key, so at most one row can match; the explicit
    # ``LIMIT 1`` keeps the fetch bounded (one row) on every dialect instead
    # of relying on ``one_or_none`` raising only after the driver buffered a
    # malformed duplicate-key population.
    row = OrmSession.execute(
        session,
        _stamp_select_stmt(key_col, value_col),
        {"key": key},
    ).one_or_none()
    if row is None:
        return None
    try:
        # A fractional value is corrupt, not a stamp to truncate (``2.9``
        # must not read back as version 2), and ``OverflowError`` covers a
        # dialect handing back a non-finite float, which ``int()`` rejects
        # with that type rather than ``ValueError``.
        if isinstance(row[0], float) and not row[0].is_integer():
            return None
        return int(row[0])
    except OverflowError, TypeError, ValueError:
        # A corrupt stamp must not crash every find — treating it as unset
        # routes through the self-healing reindex instead.
        return None


# Compiled ``TextClause`` objects for the fixed stamp statements, cached per
# dialect name.  The statement text depends only on the dialect (and, for
# ``app_meta``, its quoted columns, which the preparer derives from the
# dialect), so caching by dialect name is exact: a ``TextClause`` is
# immutable and shareable across sessions.  Re-parsing the bind markers on
# every stamp read/write taxed every ``find`` (via the legacy header probe's
# neighbouring stamp reads) and every add's reconcile.
@lru_cache(maxsize=16)
def _stamp_select_stmt(key_col: str, value_col: str) -> TextClause:
    """Return the cached single-stamp SELECT for *key_col*/*value_col*."""
    return text(f"SELECT {value_col} FROM app_meta WHERE {key_col} = :key LIMIT 1")


@lru_cache(maxsize=16)
def _stamp_delete_stmt(key_col: str) -> TextClause:
    """Return the cached single-stamp DELETE for *key_col*."""
    return text(f"DELETE FROM app_meta WHERE {key_col} = :key")


@lru_cache(maxsize=16)
def _stamps_clear_stmt(key_col: str) -> TextClause:
    """Return the cached all-stamps DELETE for *key_col*."""
    return text(f"DELETE FROM app_meta WHERE {key_col} IN (:k0, :k1, :k2)")


@lru_cache(maxsize=16)
def _stamp_upsert_stmt(dialect: str, key_col: str, value_col: str) -> TextClause:
    """Return the cached stamp upsert for *dialect* and its quoted columns."""
    if dialect == "mysql":
        sql = _VERSION_UPSERT_MYSQL
    elif dialect == "duckdb":
        sql = _VERSION_UPSERT_DUCKDB
    else:
        sql = _VERSION_UPSERT_SQLITE_PG
    return text(sql.format(k=key_col, v=value_col))


@lru_cache(maxsize=16)
def _meta_select_stmt() -> TextClause:
    """Return the cached ``lsh_meta`` reader (dialect-independent text)."""
    return text(_META_SELECT)


@lru_cache(maxsize=16)
def _meta_upsert_stmt(dialect: str) -> TextClause:
    """Return the cached ``lsh_meta`` upsert for *dialect*."""
    if dialect == "mysql":
        return text(_META_UPSERT_MYSQL)
    if dialect == "duckdb":
        return text(_META_UPSERT_DUCKDB)
    return text(_META_UPSERT_SQLITE_PG)


@lru_cache(maxsize=16)
def _meta_clear_stmt() -> TextClause:
    """Return the cached ``lsh_meta`` deleter (dialect-independent text)."""
    return text("DELETE FROM lsh_meta WHERE id = 1")


@lru_cache(maxsize=16)
def _bucket_remove_stmt() -> TextClause:
    """Return the cached ``lsh_bucket`` deleter (dialect-independent text)."""
    return text("DELETE FROM lsh_bucket WHERE checksum = :c")


@lru_cache(maxsize=16)
def _insert_stmt(dialect: str) -> TextClause:
    """Return the cached conflict-ignore bucket insert for *dialect*."""
    if dialect == "mysql":
        return text(_INSERT_MYSQL)
    if dialect in ("postgresql", "duckdb"):
        return text(_INSERT_PG)
    return text(_INSERT_SQLITE)


def _stamp_set(session: Session, key: str, value: int, *, commit: bool = True) -> None:
    """Upsert one integer ``app_meta`` stamp.

    A non-integer reaching here (a fractional count, ``bool``) would be
    persisted verbatim by ``str(value)`` as a stamp the readers parse as
    unset, forcing a reindex on every find instead of failing at the
    write that caused it.  Reject it at the boundary, as the config
    coercion and ``ResemblLSH`` already do for their inputs.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"stamp value must be an int, got {type(value).__name__}")
    key_col, value_col = _app_meta_cols(session)
    OrmSession.execute(
        session,
        _stamp_upsert_stmt(dialect_name(session), key_col, value_col),
        {"k": key, "v": str(value)},
    )
    if commit:
        session.commit()


def _stamp_clear(session: Session, key: str, *, commit: bool = True) -> None:
    """Delete one ``app_meta`` stamp row."""
    key_col, _value_col = _app_meta_cols(session)
    OrmSession.execute(
        session,
        _stamp_delete_stmt(key_col),
        {"key": key},
    )
    if commit:
        session.commit()


def fingerprint_version_get(session: Session) -> int | None:
    """Return the stored fingerprint-format version, or ``None`` if unset."""
    return _stamp_get(session, _VERSION_STAMP_KEY)


def fingerprint_version_set(session: Session, version: int) -> None:
    """Stamp the fingerprint-format version (current algorithm)."""
    _stamp_set(session, _VERSION_STAMP_KEY, version)


def fingerprint_version_clear(session: Session) -> None:
    """Remove the version stamp (blobs may be stale; force a reindex)."""
    _stamp_clear(session, _VERSION_STAMP_KEY)


def fingerprint_ngram_get(session: Session) -> int | None:
    """Return the n-gram size the stored fingerprints were built with."""
    return _stamp_get(session, _NGRAM_STAMP_KEY)


def fingerprint_ngram_set(session: Session, ngram_size: int) -> None:
    """Stamp the n-gram size used to derive the stored fingerprints.

    Changing ``ngram_size`` silently breaks queries — stored fingerprints
    encode their n-gram, so a query at a different size never shares buckets
    with the index (measured: 40 candidates at ngram 3, 0 at ngram 5 with no
    rebuild).  The stamp lets ``find`` detect the change and reindex once.
    """
    _stamp_set(session, _NGRAM_STAMP_KEY, ngram_size)


def fingerprint_ngram_clear(session: Session) -> None:
    """Remove the n-gram stamp (blobs may be from an unknown n-gram)."""
    _stamp_clear(session, _NGRAM_STAMP_KEY)


def fingerprint_perm_get(session: Session) -> int | None:
    """Return the permutation count the stored fingerprints were written with."""
    return _stamp_get(session, _PERM_STAMP_KEY)


def fingerprint_perm_set(session: Session, num_perm: int) -> None:
    """Stamp the permutation count used to derive the stored fingerprints.

    Whole-population writers (``db_reindex``) record their count directly;
    partial writers (``add`` / ``import``) go through
    :func:`fingerprint_stamps_reconcile`, which only publishes a value that
    holds for every stored row.  The legacy one-blob probe in
    ``fingerprints_need_reindex`` samples a single arbitrary row, so a
    database with a few mismatched blobs among many matching ones usually
    escaped detection — and the mixed database then crashed ``find`` with
    an uncaught ValueError (banding rejects foreign perm counts).  The
    stamp makes the mismatch decision exact instead of probabilistic.
    """
    _stamp_set(session, _PERM_STAMP_KEY, num_perm)


def fingerprint_perm_clear(session: Session) -> None:
    """Remove the perm-count stamp (blobs may be from unknown counts)."""
    _stamp_clear(session, _PERM_STAMP_KEY)


def fingerprint_stamps_clear(session: Session) -> None:
    """Delete all three fingerprint stamps in one statement and one commit.

    The three deletes describe one population change (see
    ``fingerprint_stamps_get``'s batched read); splitting them cost three
    round trips and three commits where one indexed ``IN`` delete suffices.
    """
    key_col, _value_col = _app_meta_cols(session)
    OrmSession.execute(
        session,
        _stamps_clear_stmt(key_col),
        {
            "k0": _VERSION_STAMP_KEY,
            "k1": _NGRAM_STAMP_KEY,
            "k2": _PERM_STAMP_KEY,
        },
    )
    session.commit()


class FingerprintStamps(NamedTuple):
    """The three ``app_meta`` stamps describing stored fingerprints.

    ``None`` means the stamp is absent or corrupt, exactly as the
    single-key reads (:func:`fingerprint_version_get`, ...) report it.
    """

    version: int | None
    ngram: int | None
    perm: int | None


def fingerprint_stamps_get(session: Session) -> FingerprintStamps:
    """Read all three fingerprint stamps in one round trip.

    ``fingerprints_need_reindex`` runs on *every* find; three separate
    keyed selects cost three round trips per query where one indexed
    ``IN`` lookup over the ``app_meta`` primary key suffices.  Missing or
    corrupt values map to ``None`` exactly like :func:`_stamp_get`.
    """
    rows = session.exec(
        select(AppMeta.key, AppMeta.value).where(col(AppMeta.key).in_(_STAMP_KEYS))
    ).all()
    values: dict[str, int | None] = dict.fromkeys(_STAMP_KEYS)
    for key, value in rows:
        try:
            # Same corrupt-stamp rule as ``_stamp_get``: a fractional or
            # non-finite value is unset, never truncated to a stamp.
            values[key] = (
                int(value) if not (isinstance(value, float) and not value.is_integer()) else None
            )
        except OverflowError, TypeError, ValueError:
            values[key] = None
    return FingerprintStamps(
        version=values[_VERSION_STAMP_KEY],
        ngram=values[_NGRAM_STAMP_KEY],
        perm=values[_PERM_STAMP_KEY],
    )


def fingerprint_stamps_reconcile(
    session: Session,
    *,
    ngram_size: int,
    num_perm: int,
    fresh_database: bool,
    commit: bool = True,
) -> None:
    """Reconcile the fingerprint stamps after a *partial* fingerprint write.

    ``snippet_add`` / ``snippet_add_batch`` write fingerprints for some rows
    at ``(ngram_size, num_perm)`` without rewriting the rest of the
    database.  The stamps describe the WHOLE stored population:
    ``fingerprints_need_reindex`` compares them against the requested
    parameters to decide whether one healing reindex is required.  A partial
    writer may therefore only publish a stamp value it has verified for
    every row (see the rule inside).  Blindly restamping here used to strand
    every foreign-format row: after an n-gram or permutation-count config
    flip, a single ``add`` re-declared the old population current, so its
    snippets stopped sharing LSH buckets with any query and became
    permanently invisible until a manual ``reindex --force``.

    With ``commit=False`` the stamp writes join the caller's transaction
    (the snippet rows they describe commit or roll back atomically with
    them): committing the rows first leaves a crash window in which a
    mixed population still carries the old stamp and ``find`` never
    heals it.
    """

    # One batched read for the three stamps (see ``fingerprint_stamps_get``):
    # this runs on every ``snippet_add`` / ``snippet_add_batch``, so three
    # keyed selects there cost three round trips per write where one indexed
    # ``IN`` lookup suffices.  The writes below stay per-key (a clear and a
    # set hit different rows) but share one commit: they describe one
    # population change, so three commits (three fsyncs on SQLite) bought
    # only latency, never atomicity the caller could observe mid-reconcile.
    stamps = fingerprint_stamps_get(session)
    currents = {
        _VERSION_STAMP_KEY: stamps.version,
        _NGRAM_STAMP_KEY: stamps.ngram,
        _PERM_STAMP_KEY: stamps.perm,
    }
    changed = False
    for key, expected in (
        (_VERSION_STAMP_KEY, FINGERPRINT_VERSION),
        (_NGRAM_STAMP_KEY, ngram_size),
        (_PERM_STAMP_KEY, num_perm),
    ):
        current = currents[key]
        if current == expected:
            continue
        if current is not None:
            # The write introduced rows at other parameters than stamped:
            # the population is now mixed, so the stamp must go — keeping
            # it would tell ``find`` everything matches and silently hide
            # the old rows.
            _stamp_clear(session, key, commit=False)
            changed = True
        elif fresh_database:
            # No pre-existing rows: the rows just written ARE the population.
            _stamp_set(session, key, expected, commit=False)
            changed = True
        # else: stamp absent with pre-existing rows (legacy database, or a
        # merge cleared it) — leave it absent; publishing a value here would
        # vouch for rows this write never saw.
    if changed and commit:
        session.commit()


def band_buckets(packed: bytes, num_perm: int, b: int, r: int) -> list[str]:
    """Compute the bucket key for each band of a packed fingerprint.

    ``packed`` is a ``minhash_pack`` blob (magic + num_perm + uint32 values).
    Exactly ``b`` bands of ``r`` consecutive hash values are used (matching
    datasketch's ``hashranges`` — when ``b * r < num_perm`` the tail values
    are ignored, exactly as datasketch does).  Each band is a big-endian
    uint32 run straight out of the packed blob, so band keys are produced by
    plain bytes slicing (C-level) rather than per-band ``struct`` packing —
    ~3.6x faster, which matters because the index build calls this once per
    band per snippet (12.5M+ times at 500k snippets).

    Keys are returned as lowercase hex strings (``8 * r`` chars — e.g.
    40 chars at the default 128 permutations / threshold 0.5, growing with
    ``r`` for higher thresholds or permutation counts).  Every supported
    database can index a string column, whereas a raw ``BLOB`` column
    cannot be part of a primary key on MySQL/MariaDB; the ``lsh_bucket``
    column is sized for the widest realistic key (see ``LSHBucket``).

    Malformed blobs (bad header, wrong permutation count) and a banding that
    does not fit the fingerprint (``b * r > num_perm``) raise ``ValueError``
    rather than low-level ``struct`` errors.
    """
    # Fast path: a well-formed blob at the expected count skips the full
    # header parse in ``minhash_num_perm`` (a function call plus its range
    # and length checks) — the index build bands every snippet this way.
    # ``len == 8 + 4 * num_perm`` with the count in the accepted range and
    # the header carrying that count is exactly what the parse below
    # accepts, so the verdict is identical; anything else falls through
    # to the parse for its precise error.  A bool/float count never takes
    # the fast path (``type(...) is int`` excludes ``True``, unlike
    # ``isinstance``).  The ``b``/``r`` bool check below still runs here.
    if not (
        type(num_perm) is int  # pylint: disable=unidiomatic-typecheck
        and 2 <= num_perm <= MAX_NUM_PERM
        and len(packed) == 8 + 4 * num_perm
        and packed.startswith(MINHASH_MAGIC)
        and struct.unpack_from(">I", packed, 4)[0] == num_perm
    ):
        if len(packed) < 8 or not packed.startswith(MINHASH_MAGIC):
            raise ValueError("Corrupt MinHash payload: missing RMLH magic.")
        if minhash_num_perm(packed) != num_perm:
            raise ValueError(
                "Corrupt MinHash payload: permutation count does not match "
                f"the expected {num_perm}."
            )
    # ``True`` is ``1`` to every comparison and slice below, so a boolean
    # banding would silently band as one band/row instead of failing like
    # the ``2.5`` float the slice arithmetic already refuses.
    if (
        isinstance(b, bool)
        or isinstance(r, bool)
        or isinstance(num_perm, bool)
        or not isinstance(b, int)
        or not isinstance(r, int)
    ):
        raise ValueError("Corrupt banding: banding parameters must be integers.")
    # The last band must fit inside the fingerprint.  Slicing past the end of
    # the blob yields a short — or empty — slice, whose hex key no longer
    # identifies the band: every over-long band would share the key "", so
    # every snippet in the index would answer every query.  ``banding_params``
    # never produces such a split (``b * r`` is a divisor search bounded by
    # ``num_perm``), but ``b``/``r`` are arguments a caller supplies.
    if b < 1 or r < 1 or b * r > num_perm:
        raise ValueError(
            f"Corrupt banding: {b} bands of {r} values need {b * r} of "
            f"{num_perm} permutation values."
        )
    # One hex pass over the used range, then chunk: every band key is the
    # same bytes the per-band slice+hex produced (hex is per-byte, so
    # chunking the joined encoding at 8*r chars rejoins exactly), and the
    # index build pays one .hex() call per snippet instead of b.
    width = 8 * r
    encoded = packed[8 : 8 + b * width].hex()
    return [encoded[i * width : (i + 1) * width] for i in range(b)]


class ResemblLSH:
    """A banded MinHash LSH index persisted in the ``lsh_bucket`` table.

    The bucket rows live in the caller's database; this object is just a thin
    facade providing ``insert`` / ``insert_batch`` / ``query`` / ``remove``
    over them.  It is cheap to construct (no data loaded) — it only needs the
    banding parameters derived from ``(threshold, num_perm)``.

    Mutation and query methods accept either a
    :class:`~resembl.minhash.MinHash` object or a ``minhash_pack`` byte blob.
    """

    def __init__(self, session: Session, threshold: float, num_perm: int) -> None:
        # A bool/non-number/huge-int threshold must fail with the same
        # ValueError as an out-of-range float: ``lsh_index_build`` catches
        # ValueError to report an unbuildable index, so a TypeError from
        # the comparison (or ``True`` silently read as 1.0) would crash
        # the build instead.  ``math.isfinite`` alone overflows on a huge
        # int, so the conversion is guarded the way ``optimal_param`` is.
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            raise ValueError("threshold must be in [0.0, 1.0]")
        try:
            finite = math.isfinite(threshold)
        except OverflowError, TypeError, ValueError:
            finite = False
        if not finite or not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold must be in [0.0, 1.0]")
        num_perm_value: object = num_perm
        if (
            isinstance(num_perm_value, bool)
            or not isinstance(num_perm_value, int)
            or num_perm_value < 2
        ):
            raise ValueError("Too few permutation functions")
        self.session = session
        self.num_perm = num_perm
        # Same banding optimization as datasketch's MinHashLSH (cached — see
        # ``banding_params``; the raw computation is a ~13 ms numerical
        # integration).
        self.b, self.r = banding_params(threshold, num_perm)
        if self.b < 2:
            raise ValueError("The number of bands are too small (b < 2)")
        # The bucket key is the hex encoding of one band (8 * r chars).  It
        # must fit the indexed column: wider keys would be silently accepted
        # by SQLite while PostgreSQL/MySQL fail mid-build with a dialect
        # error.  High-threshold/high-permutation configurations can reach
        # that width (e.g. threshold 0.95 at 4096 permutations -> 696 chars),
        # so reject them here, where every backend fails identically and
        # before any rows are written.
        if 8 * self.r > LSH_BUCKET_KEY_MAX:
            raise ValueError(
                f"threshold {threshold} with {num_perm} permutations needs "
                f"{self.r}-value bands ({8 * self.r}-character bucket keys), "
                f"exceeding the lsh_bucket.bucket column limit of "
                f"{LSH_BUCKET_KEY_MAX}; lower the threshold or the permutation count"
            )
        _ensure_tables_once(session)

    @staticmethod
    def _as_packed(value: bytes | MinHash) -> bytes:
        """Normalize a MinHash object or packed blob to packed bytes."""
        if not isinstance(value, bytes):
            return minhash_pack(value)
        return value

    def _buckets(self, packed: bytes) -> list[str]:
        return band_buckets(packed, self.num_perm, self.b, self.r)

    def insert(self, key: str, value: bytes | MinHash, *, commit: bool = True) -> None:
        """Insert one fingerprint under *key* (MinHash or packed bytes).

        A blob that cannot be banded against this index (corrupt, or written
        at a different permutation count) is skipped with a warning instead
        of raising — the same tolerance as a full index build.  A reindex
        recomputes skipped fingerprints from their code.

        Pass ``commit=False`` to join the caller's transaction: a caller that
        writes a snippet row and its bucket rows together then has both
        become visible in the same commit, and a process that dies between the
        two cannot leave a committed snippet that no find can reach.
        Re-inserting the rows is free either way, the ``(band, bucket,
        checksum)`` primary key making the write naturally idempotent.
        """
        try:
            packed = self._as_packed(value)
            buckets = self._buckets(packed)
        except ValueError as e:
            logger.warning("Skipping index insert for %s: %s", key, e)
            return
        params = [
            {"band": band, "bucket": bucket, "checksum": key} for band, bucket in enumerate(buckets)
        ]
        OrmSession.execute(self.session, _insert_stmt(dialect_name(self.session)), params=params)
        if commit:
            self.session.commit()

    def insert_batch(
        self, items: Sequence[tuple[str, bytes | MinHash]], *, commit: bool = True
    ) -> int:
        """Insert many ``(key, fingerprint)`` pairs; returns the row count.

        Items whose fingerprint cannot be banded against this index (corrupt,
        or written at a different permutation count) are skipped with a
        warning — same tolerance as :meth:`insert` and the index build — and
        do not contribute to the returned row count.

        With ``commit=False`` the chunks join the caller's transaction
        instead of committing each one, which keeps the write atomic with
        whatever the caller is persisting; the transaction then spans the
        whole batch, not one chunk of it.
        """
        rows: list[dict[str, object]] = []
        for key, value in items:
            try:
                packed = self._as_packed(value)
                buckets = self._buckets(packed)
            except ValueError as e:
                logger.warning("Skipping index insert for %s: %s", key, e)
                continue
            rows.extend(
                {"band": band, "bucket": bucket, "checksum": key}
                for band, bucket in enumerate(buckets)
            )
        # The dialect (and thus the insert statement) is fixed for this
        # session: resolve it once instead of re-deriving it from the bind
        # on every chunk of a large batch.
        insert_sql = _insert_sql(self.session) if rows else ""
        for i in range(0, len(rows), _INSERT_CHUNK):
            chunk = rows[i : i + _INSERT_CHUNK]
            # Insert band-major sorted by bucket (see ``lsh_index_build``):
            # the (band, bucket, checksum) primary key then grows by
            # sequential append instead of random probe, which keeps large
            # incremental syncs (importing into an indexed database) fast.
            chunk.sort(key=lambda row: (row["band"], row["bucket"]))
            insert_rows(self.session, insert_sql, chunk)
            if commit:
                self.session.commit()
        return len(rows)

    def remove(self, checksum: str) -> None:
        """Remove all index rows for *checksum*, leaving the commit to the caller.

        The delete deliberately stays in the caller's transaction so it can
        commit together with the snippet row it belongs to; see
        :func:`resembl.cache.lsh_index_purge`.
        """
        OrmSession.execute(self.session, _bucket_remove_stmt(), {"c": checksum})

    def query(self, value: bytes | MinHash) -> list[str]:
        """Return the keys whose fingerprints share a band bucket with *value*.

        Band lookups run in bounded ``UNION ALL`` batches instead of
        one query per band (~4x faster measured); each branch still uses the
        ``(band, bucket)`` primary-key prefix, and candidates are the union
        of keys across all bands, deduplicated.

        The result is sorted: a ``set`` of checksums iterates in string-hash
        order, which varies with ``PYTHONHASHSEED``, and every tie in the
        ranking downstream (``code_find`` orders by score alone) would then be
        broken differently from one run to the next.  Sorting makes the
        candidate order a function of the index contents alone, so the same
        database returns the same matches in the same order on every run.
        """
        packed = self._as_packed(value)
        buckets = self._buckets(packed)
        keys: set[str] = set()
        if dialect_name(self.session) == "sqlite":
            # Raw driver cursor + fetchall (skips SQLAlchemy's per-row
            # fetchone proxy on a crowded band, ~40% of find) and UNION
            # (not UNION ALL) so a checksum hitting several queried bands
            # is returned once by SQLite instead of re-materializing and
            # re-hashing the duplicate per band.  Autoflush parity: a
            # pending snippet insert must be visible to the lookup.
            self.session.flush()
            connection = self.session.connection()
            for start in range(0, len(buckets), _QUERY_BAND_CHUNK):
                chunk = buckets[start : start + _QUERY_BAND_CHUNK]
                sql = " UNION ".join(
                    "SELECT checksum FROM lsh_bucket WHERE band = ? AND bucket = ?" for _ in chunk
                )
                params_tuple = tuple(
                    value
                    for band, bucket in enumerate(chunk, start=start)
                    for value in (band, bucket)
                )
                cursor = connection.exec_driver_sql(sql, params_tuple)
                try:
                    keys.update(row[0] for row in cursor.fetchall())
                finally:
                    cursor.close()
            return sorted(keys)
        for start in range(0, len(buckets), _QUERY_BAND_CHUNK):
            chunk = buckets[start : start + _QUERY_BAND_CHUNK]
            sql = " UNION ALL ".join(
                f"SELECT checksum FROM lsh_bucket WHERE band = :b{i} AND bucket = :k{i}"
                for i in range(len(chunk))
            )
            params: dict[str, object] = {}
            for i, bucket in enumerate(chunk):
                params[f"b{i}"] = start + i
                params[f"k{i}"] = bucket
            keys.update(row[0] for row in OrmSession.execute(self.session, text(sql), params))
        return sorted(keys)


def lsh_index_clear(session: Session) -> None:
    """Wipe the index (buckets + metadata).  The next find rebuilds it.

    The bucket table is dropped rather than drained row-by-row: deleting
    millions of rows would churn the WAL and index pages, while a DROP is
    O(1).  An empty table is recreated immediately so subsequent inserts
    (e.g. during a build) keep working.
    """
    # CREATE/DROP TABLE need an exclusive lock, and SQLite fails *immediately*
    # (busy_timeout cannot help) when the session still holds a shared read
    # snapshot from an earlier statement — the usual cause of "database is
    # locked" when two processes cold-build the same database concurrently.
    # Ending the transaction first lets the exclusive lock wait via the busy
    # timeout, so the loser blocks on the winner instead of crashing.
    session.commit()
    # Clear the metadata before dropping the buckets: between the drop
    # and the recreate, a crash (or a concurrent reader) would otherwise
    # see ``lsh_meta`` still advertising a complete index over an empty
    # or missing ``lsh_bucket`` — ``find`` then trusts it and silently
    # returns no matches instead of rebuilding.  Meta-first makes every
    # crash point in the window read as "no index", which rebuilds.
    lsh_meta_clear(session)
    OrmSession.execute(session, text("DROP TABLE IF EXISTS lsh_bucket"))
    session.commit()
    table_ensure(session)  # recreate the (now empty) table
