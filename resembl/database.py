"""Database engine and helpers."""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from contextlib import suppress

from sqlalchemy import CheckConstraint, Connection, Engine, ForeignKeyConstraint, Table, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry
from sqlalchemy.sql.expression import TextClause
from sqlmodel import SQLModel, create_engine

# Imported for its side effect: defining the SQLModel classes registers the
# tables that ``db_create`` creates (an empty metadata creates nothing).
from . import models  # noqa: F401
from .clock import _retry_sleep
from .paths import _ASCII_LOWER_TABLE, db_url_get

#: Compiled once for ``_live_constraint_names_sqlite``: avoids a
#: per-call compile/cache lookup and a function-local import.
_CONSTRAINT_NAME_RE = re.compile(r"CONSTRAINT\s+(\w+)", re.IGNORECASE)


def _sqlite_memory_url(db_url: str) -> bool:
    """Return whether *db_url* opens an in-memory SQLite database.

    Covers the bare ``sqlite://``, ``sqlite:///:memory:`` (with any query
    string), and ``file:`` URIs with ``mode=memory`` -- every spelling
    SQLAlchemy's pysqlite dialect routes to SingletonThreadPool, which
    rejects the pool knobs :func:`create_db_engine` otherwise passes.
    """
    if not db_url.startswith("sqlite"):
        return False
    from sqlalchemy.engine.url import make_url

    try:
        url = make_url(db_url)
    except Exception:  # pylint: disable=broad-exception-caught
        return db_url.startswith(("sqlite:///:memory:", "sqlite://"))
    database = url.database or ""
    if not database or database == ":memory:":
        return True
    query = url.query or {}
    # SQLAlchemy's pysqlite memory detection also treats a bare
    # `?mode=memory` query (no `file:` prefix in the database part) as
    # in-memory: its pool choice keys off the query alone.
    return str(query.get("mode", "")).lower() == "memory"


def create_db_engine(
    url: str | None = None,
    *,
    pool_size: int | None = None,
    max_overflow: int | None = None,
) -> Engine:
    """Create a SQLAlchemy engine for the given URL.

    If *url* is ``None``, the URL comes from :func:`db_url_get`
    (``RESEMBL_DATABASE_URL``, then ``DATABASE_URL``, then
    ``sqlite:///assembly.db``).

    SQLite-specific pragmas (WAL mode, synchronous=NORMAL) are applied
    automatically when the URL starts with ``sqlite``.

    ``pool_size`` / ``max_overflow`` override the SQLAlchemy defaults —
    the ``serve`` process passes a larger pool because it serves one
    request thread per connection and the default (5 + 10 overflow) was
    exhausted under concurrent load.
    """
    db_url = url or db_url_get()
    # pool_pre_ping discards a stale pooled connection (a PostgreSQL/MySQL
    # backend closed by the server or a NAT gateway) on checkout instead of
    # failing the first statement on it; the default pool has no ping, so a
    # dead connection surfaced as a spurious query error.  pool_timeout is
    # passed only where the pool accepts it: SQLite's in-memory pool
    # (SingletonThreadPool) rejects it at engine creation.  pool_recycle
    # closes pooled connections idle past 30 minutes proactively, so a
    # long-lived `serve` pool does not hold connections a server-side idle
    # timeout has already reaped — pre_ping would discard them on checkout
    # anyway, but recycle keeps the pool from accumulating dead sockets
    # between requests (NullPool / SingletonThreadPool reject it too, so
    # it rides the same non-memory branch).
    kwargs: dict[str, object] = {"echo": False, "pool_pre_ping": True}
    # The in-memory SQLite pool (SingletonThreadPool) rejects every pool
    # knob below. Its URL spellings are not only `sqlite:///:memory:`: a
    # bare `sqlite://` and a `sqlite:///file:...?mode=memory` URI (and the
    # `sqlite:///:memory:` query variants `db_url_get` may build) also use
    # it, so probe the parsed URL rather than one literal prefix — a prefix
    # miss passed pool_timeout/pool_size to SingletonThreadPool and engine
    # creation failed outright. File SQLite keeps QueuePool with the knobs.
    _is_sqlite_memory = _sqlite_memory_url(db_url)
    if not _is_sqlite_memory:
        kwargs["pool_timeout"] = 30
        kwargs["pool_recycle"] = 1800
    if not _is_sqlite_memory:
        if pool_size is not None:
            kwargs["pool_size"] = pool_size
        if max_overflow is not None:
            kwargs["max_overflow"] = max_overflow
    # A caller passing explicit pool sizes for a memory database gets
    # the singleton pool's fixed shape; silently dropping the request
    # would hide a serve misconfiguration, so fail at creation.
    elif pool_size is not None or max_overflow is not None:
        raise ValueError(
            "pool_size/max_overflow are not supported for in-memory SQLite "
            "(SingletonThreadPool); use a file or server database URL, or omit them"
        )
    eng = create_engine(db_url, **kwargs)

    if db_url.startswith("sqlite"):

        @event.listens_for(eng, "connect")
        # Fixed SQLAlchemy connect-listener signature.
        def _set_sqlite_pragma(
            dbapi_connection: DBAPIConnection,
            connection_record: ConnectionPoolEntry,  # noqa: ARG001  # pylint: disable=unused-argument
        ) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
                # 30s busy wait: concurrent writers (two CLI processes, or an
                # import while a find builds the index) serialize instead of
                # failing immediately with "database is locked".
                cursor.execute("PRAGMA busy_timeout=30000")
                # Enforce the foreign keys declared in models.py (SQLite
                # leaves them off per-connection by default).  Without this
                # the constraints are decorative and orphan rows — a snippet
                # pointing at a missing collection, a version or bucket row
                # for a deleted snippet — persist silently.
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()

    return eng


# Mutable lazy singleton, not a constant: pylint's const-rgx would have it
# UPPER_CASE because the initializer is a literal.
_engine: Engine | None = None  # pylint: disable=invalid-name
#: Serializes first-time construction: the ``serve`` process runs one handler
#: thread per request, and an unsynchronized check-then-act let two threads
#: each build an engine.  The loser's pool (up to ``pool_size +
#: max_overflow`` SQLite handles) had no owner left to dispose it, so the
#: process leaked one pool per race.  The steady state (the engine exists)
#: stays lock-free.
_engine_lock = threading.Lock()


def get_engine() -> Engine:
    """Return the module-level engine, creating it on first use.

    Engine creation is deferred until a command actually touches the
    database, so ``--help``, ``version`` and similar never pay for it; the
    first connection taken from the engine applies the WAL pragmas
    (~30-50 ms).
    """
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:  # double-checked: loser re-probes before building
                _engine = create_db_engine()
    return _engine


def dispose_engine() -> None:
    """Close the pooled connections of the module-level engine, if one was built.

    The last SQLite connection to close writes the write-ahead log into the
    database file and removes the log.  A process that ends without closing it
    leaves the rows in ``<db>-wal``, so a copy of the database file alone
    lacks them.
    """
    if _engine is not None:
        _engine.dispose()


#: Serializes schema creation within this process.  ``db_create`` and
#: ``table_ensure`` both funnel through :func:`ensure_schema`; without it,
#: threads racing a cold database each probe "no such table" and then
#: CREATE, so every loser but one fails with "table already exists"
#: (measured: 7 of 8 threads starting together on a fresh file).  One
#: process-wide lock is enough: schema creation is a startup-only cost,
#: and separate engines in one process (tests, two ``serve`` generations)
#: serialize their one-time DDL.  The retry in
#: :func:`ensure_schema` covers the cross-process half a lock cannot.
_SCHEMA_LOCK = threading.Lock()

#: Bounded retries for a schema-creation race lost to another process.
_SCHEMA_RETRIES = 5

#: Backoff (seconds) multiplied by the attempt number between retries,
#: mirroring the index-build loop in :mod:`resembl.cache`.
_SCHEMA_RETRY_BACKOFF = 0.2

#: PostgreSQL SQLSTATEs for "the thing you are creating exists":
#: ``42P07`` duplicate_table, ``42710`` duplicate_object.  ``23505``
#: (unique_violation) is deliberately absent: on a schema path it would
#: mean a data conflict, which a retry must not paper over.
_PG_ALREADY_EXISTS_SQLSTATES = frozenset({"42P07", "42710"})

#: MySQL/MariaDB errnos for the same condition: 1050 table exists,
#: 1061 duplicate key name, 1826 duplicate foreign key constraint name.
_MYSQL_ALREADY_EXISTS_ERRNOS = frozenset({1050, 1061, 1826})


def _schema_race_lost(exc: BaseException) -> bool:
    """Return whether *exc* only says a concurrent creator won the race.

    Walks the wrapped DBAPI error: a PostgreSQL SQLSTATE or a MySQL
    errno names the condition portably, while SQLite (and any driver
    without either) is matched on its message, folded ASCII-only like
    the other dialect probes here.  "database is locked" is included:
    after ``busy_timeout`` a cold-start DDL loser surfaces exactly that,
    and the winner's commit is what the retry's re-probe then observes.
    """
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        sqlstate = getattr(current, "sqlstate", None) or getattr(current, "pgcode", None)
        if isinstance(sqlstate, str) and sqlstate in _PG_ALREADY_EXISTS_SQLSTATES:
            return True
        orig = getattr(current, "orig", None)
        args = getattr(orig, "args", None) if orig is not None else None
        if args and isinstance(args[0], int) and args[0] in _MYSQL_ALREADY_EXISTS_ERRNOS:
            return True
        message = str(current).translate(_ASCII_LOWER_TABLE)
        if "already exists" in message or "database is locked" in message:
            return True
        current = getattr(current, "__cause__", None) or orig
    return False


def ensure_schema(eng: Engine) -> None:
    """Create every table and index on *eng*, safe under concurrent cold starts.

    ``create_all`` is check-first per table, so two creators racing a
    fresh database both probe missing tables and both CREATE: the loser
    fails with "table already exists" (SQLite), ``42P07`` (PostgreSQL)
    or errno 1050 (MySQL) — and the same shape repeats inside
    :func:`_ensure_indexes` (index creation, the SQLite constraint
    rebuild's renames).  In-process threads are serialized on
    :data:`_SCHEMA_LOCK` instead of racing at all; across processes the
    whole create-then-ensure sequence is retried a bounded number of
    times, because the retry's check-first probes observe the winner's
    committed schema and no-op.  A failure that is not a lost creation
    race re-raises immediately — retrying a real schema error would
    only delay it.
    """
    from sqlalchemy.exc import SQLAlchemyError

    with _SCHEMA_LOCK:
        for attempt in range(_SCHEMA_RETRIES):
            try:
                SQLModel.metadata.create_all(eng)
                _ensure_indexes(eng)
                return
            except SQLAlchemyError as exc:
                if attempt + 1 >= _SCHEMA_RETRIES or not _schema_race_lost(exc):
                    raise
                _retry_sleep(_SCHEMA_RETRY_BACKOFF * (attempt + 1))


def db_create() -> None:
    """Create database tables if they do not already exist."""
    ensure_schema(get_engine())


def _ensure_indexes(eng: Engine) -> None:
    """Create indexes that create_all alone never adds to existing databases.

    create_all is check-first: on a database created by an older version it
    creates missing tables but never alters existing ones, so an index added
    to a model after the fact would silently never reach the databases that
    need it.  These CREATE INDEX IF NOT EXISTS statements are the
    reversible, deploy-safe migration for indexes: they are no-ops on a
    fresh database (the model already declares them) and fill in the gap on
    an existing one.  Each one is chosen from a query this codebase
    demonstrably runs — see the comments inline.

    ix_lsh_bucket_checksum is also dropped for the duration of an index
    build and recreated afterwards; if that build is interrupted the index
    would otherwise stay missing until the next successful build, slowing
    every DELETE FROM lsh_bucket WHERE checksum = ? (snippet delete) to a
    full scan.
    """
    if eng.dialect.name in ("mysql", "mariadb"):
        _ensure_indexes_mysql(eng)
        return
    if eng.dialect.name == "sqlite":
        _ensure_constraints_sqlite(eng)
    elif eng.dialect.name == "postgresql":
        _ensure_constraints_postgresql(eng)
    # DuckDB: CREATE TABLE cannot carry ON DELETE actions and ALTER TABLE
    # cannot add CHECKs, so there is no in-place migration for it; the
    # application-level cleanup (explicit child deletes in the same
    # transaction) stays load-bearing.  Indexes below still apply.
    from sqlalchemy import text as _text

    statements = (
        # SnippetVersion.get_by_checksum / snippet_version_list:
        # WHERE snippet_checksum = ? ORDER BY created_at DESC, id DESC.
        # The composite (snippet_checksum, created_at, id) covers the
        # single-column prefix lookups on snippet_checksum and the id
        # tiebreak on equal timestamps (the pinned-clock case), so the
        # old two-column index and the single-column
        # ix_snippetversion_snippet_checksum were redundant and are
        # dropped below.
        (
            "CREATE INDEX IF NOT EXISTS ix_snippetversion_checksum_created_id "
            "ON snippetversion (snippet_checksum, created_at DESC, id DESC)"
        ),
        # Snippet.get_by_collection: WHERE collection = ? ORDER BY checksum.
        # The composite (collection, checksum) index covers the ordering
        # and the single-column prefix lookups on collection (GROUP BY
        # collection, the bulk UPDATE on collection delete), so the old
        # single-column ix_snippet_collection was redundant and is
        # dropped below.
        (
            "CREATE INDEX IF NOT EXISTS ix_snippet_collection_checksum "
            "ON snippet (collection, checksum)"
        ),
        # ResemblLSH.remove / lsh_index_purge: DELETE FROM lsh_bucket
        # WHERE checksum = ?.  Declared on the model, but dropped during
        # index builds — re-ensure it for databases whose build was
        # interrupted.
        ("CREATE INDEX IF NOT EXISTS ix_lsh_bucket_checksum ON lsh_bucket (checksum)"),
    )
    # Redundant single-column indexes: covered by the composites above
    # (leftmost prefix).  Dropping them saves write amplification on
    # every snippet insert and leaves existing databases with the same
    # query plans.  IF EXISTS makes this a no-op on fresh databases.
    drops = (
        "DROP INDEX IF EXISTS ix_snippet_collection",
        "DROP INDEX IF EXISTS ix_snippetversion_snippet_checksum",
        # Superseded by ix_snippetversion_checksum_created_id, which
        # adds the id tiebreak the history ORDER BY uses.
        "DROP INDEX IF EXISTS ix_snippetversion_checksum_created",
    )
    with eng.begin() as conn:
        for stmt in statements:
            conn.execute(_text(stmt))
        for stmt in drops:
            conn.execute(_text(stmt))


#: MySQL errors meaning the index is already as wanted, the ``IF [NOT] EXISTS``
#: MySQL lacks: 1061 duplicate key name (create), 1091 can't drop (drop).
_MYSQL_INDEX_SETTLED = frozenset({1061, 1091})


def _mysql_error_code(exc: Exception) -> object:
    """Return the driver error code carried by *exc*, or ``None``."""
    orig = getattr(exc, "orig", None)
    return orig.args[0] if orig is not None and orig.args else None


def _ensure_indexes_mysql(eng: Engine) -> None:
    """:func:`_ensure_indexes` for MySQL and MariaDB.

    The same indexes, built from the models' own definitions (which carry the
    ``mysql_length`` a TEXT column needs), and ``DROP INDEX name ON table``.
    """
    from sqlalchemy import Column, Index, MetaData, Table
    from sqlalchemy.exc import DBAPIError
    from sqlalchemy.schema import CreateIndex, DropIndex

    tables = SQLModel.metadata.tables
    creates = [
        CreateIndex(next(ix for ix in tables[table].indexes if ix.name == name))
        for table, name in (
            ("snippetversion", "ix_snippetversion_checksum_created_id"),
            ("snippet", "ix_snippet_collection_checksum"),
            ("lsh_bucket", "ix_lsh_bucket_checksum"),
        )
    ]
    # The retired indexes are in no model; a detached table names their
    # table.  extend_existing lets two retired indexes on one table
    # (both snippetversion drops) share the detached definition.
    retired = MetaData()
    drops = [
        DropIndex(
            Index(name, Table(table, retired, Column(column), extend_existing=True).c[column])
        )
        for table, name, column in (
            ("snippet", "ix_snippet_collection", "collection"),
            ("snippetversion", "ix_snippetversion_snippet_checksum", "snippet_checksum"),
            ("snippetversion", "ix_snippetversion_checksum_created", "snippet_checksum"),
        )
    ]
    with eng.begin() as conn:
        for statement in (*creates, *drops):
            try:
                conn.execute(statement)
            except DBAPIError as exc:
                code = _mysql_error_code(exc)
                if code not in _MYSQL_INDEX_SETTLED:
                    raise
        _ensure_constraints_mysql(conn)


def _mysql_check_names(conn: Connection, table_name: str = "lsh_meta") -> set[str]:
    """CHECK constraint names on *table_name*, per information_schema.

    A settled-code failure (1061/1091, the recorder's stand-in for
    "already as wanted") reads as "none yet", so the ALTERs below run
    and meet the same settled codes there.
    """
    from sqlalchemy import text as _text
    from sqlalchemy.exc import DBAPIError as _DBAPIError

    try:
        result = conn.execute(
            _text(
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t "
                "AND CONSTRAINT_TYPE = 'CHECK'"
            ),
            {"t": table_name},
        )
    except _DBAPIError as exc:
        code = _mysql_error_code(exc)
        if code in _MYSQL_INDEX_SETTLED:
            return set()
        raise
    rows = result.all() if result is not None else []
    return {str(row[0]) for row in rows}


def _mysql_fk_names(conn: Connection, table_name: str) -> set[tuple]:
    """Existing FK signatures on *table_name*: (name, columns, ref_table, ref_columns, ondelete).

    ``REFERENTIAL_CONSTRAINTS`` carries name/table/referred table and
    the delete rule; ``KEY_COLUMN_USAGE`` carries the column pairing.
    A settled-code failure (1061/1091, the recorder's stand-in for
    "already as wanted") reads as "none yet", so the ALTERs below run
    and meet the same settled codes there.
    """
    from sqlalchemy import text as _text
    from sqlalchemy.exc import DBAPIError as _DBAPIError

    try:
        rules_result = conn.execute(
            _text(
                "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME, DELETE_RULE "
                "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = :t"
            ),
            {"t": table_name},
        )
        rules = rules_result.all() if rules_result is not None else []
        cols_result = conn.execute(
            _text(
                "SELECT CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_COLUMN_NAME "
                "FROM information_schema.KEY_COLUMN_USAGE "
                "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = :t "
                "AND REFERENCED_TABLE_NAME IS NOT NULL ORDER BY ORDINAL_POSITION"
            ),
            {"t": table_name},
        )
        cols = cols_result.all() if cols_result is not None else []
    except _DBAPIError as exc:
        code = _mysql_error_code(exc)
        if code in _MYSQL_INDEX_SETTLED:
            return set()
        raise
    columns: dict[str, list[tuple[str, str]]] = {}
    for name, column, ref_column in cols:
        columns.setdefault(str(name), []).append((str(column), str(ref_column)))
    return {
        (
            str(name),
            tuple(pair[0] for pair in columns.get(str(name), [])),
            str(ref_table),
            tuple(pair[1] for pair in columns.get(str(name), [])),
            str(delete_rule).upper(),
        )
        for name, ref_table, delete_rule in rules
    }


def _ensure_constraints_mysql(conn: Connection) -> None:
    """Add the CHECKs and FKs an older MySQL database never got.

    Runs inside :func:`_ensure_indexes_mysql`'s transaction.  MySQL has
    no `ADD CONSTRAINT IF NOT EXISTS`, so existing CHECK/FK names (and
    FK signatures, for the generated names pre-constraint schemas
    carry) are read back first; the plain `ADD CONSTRAINT` validates
    existing rows and references, so a corrupt row refuses the
    migration instead of being blessed.  Enforced CHECKs need MySQL
    8.0.16+/MariaDB 10.2+; older servers parse and ignore them, which
    is the pre-constraint behavior, not a regression.
    """
    from sqlalchemy import ForeignKeyConstraint
    from sqlalchemy import text as _text
    from sqlalchemy.exc import DBAPIError as _DBAPIError

    for table_name in _CONSTRAINT_TABLES:
        mysql_constraints = _named_constraints(table_name, conn.dialect.name)
        existing_checks = (
            _mysql_check_names(conn, table_name)
            if any(c.name and str(c.name).startswith("ck_") for c in mysql_constraints)
            else set()
        )
        existing_fks = (
            _mysql_fk_names(conn, table_name)
            if any(isinstance(c, ForeignKeyConstraint) for c in mysql_constraints)
            else set()
        )
        for constraint in mysql_constraints:
            if str(constraint.name) in existing_checks:
                continue
            if isinstance(constraint, ForeignKeyConstraint):
                signature = _fk_signature(constraint)
                if any(
                    name == str(constraint.name) or (cols, ref_t, ref_c, ondel) == signature
                    for name, cols, ref_t, ref_c, ondel in existing_fks
                ):
                    continue
            try:
                conn.execute(_add_constraint_sql(table_name, constraint, text=_text))
            except _DBAPIError as exc:
                code = _mysql_error_code(exc)
                if code not in _MYSQL_INDEX_SETTLED:
                    raise


#: Tables whose named CHECK/FK constraints a pre-constraint database
#: never received, in parent-before-child order (an FK add validates
#: against the parent, so the parent's own rebuild/adds land first).
_CONSTRAINT_TABLES = (
    "lsh_meta",
    "collection",
    "app_meta",
    "snippet",
    "snippetversion",
    "lsh_bucket",
)


def _named_constraints(
    table_name: str, dialect_name: str | None = None
) -> list[CheckConstraint | ForeignKeyConstraint]:
    """The model's named CHECK/FK constraints for *table_name*, sorted by name.

    With *dialect_name* given, CHECK variants gated to other dialects
    (the per-dialect JSON-list spellings on ``snippet``) drop out, so
    a PG/MySQL migration adds its own spelling instead of the first
    variant sharing the name.  Without it every variant is returned
    (the sqlite rebuild derives its DDL from the model table, whose
    creation rules pick the variant at CREATE time).
    """
    from sqlalchemy import CheckConstraint, ForeignKeyConstraint

    from .models import _check_applies

    return sorted(
        (
            c
            for c in SQLModel.metadata.tables[table_name].constraints
            if c.name
            and isinstance(c, (CheckConstraint, ForeignKeyConstraint))
            and (
                dialect_name is None
                or not isinstance(c, CheckConstraint)
                or _check_applies(c, dialect_name)
            )
        ),
        key=lambda c: str(c.name),
    )


def _fk_signature(constraint: ForeignKeyConstraint) -> tuple:
    """(columns, ref_table, ref_columns, ondelete) identifying an FK's semantics."""
    return (
        tuple(c.name for c in constraint.columns),
        constraint.elements[0].column.table.name if constraint.elements else "",
        tuple(el.column.name for el in constraint.elements),
        (constraint.ondelete or "").upper(),
    )


def _add_constraint_sql(
    table_name: str,
    constraint: CheckConstraint | ForeignKeyConstraint,
    *,
    text: Callable[..., TextClause],
) -> TextClause:
    """Return the ``ADD CONSTRAINT`` text for *constraint* on *table_name*.

    Text ALTER over the model's own identifiers, not the live constraint
    object: compiling/executing ``AddConstraint`` over it marks the
    constraint used, and later ``create_all`` calls then emit tables
    without it.  *text* is ``sqlalchemy.text``, passed in so callers keep
    their local imports.
    """
    from sqlalchemy import CheckConstraint, ForeignKeyConstraint

    if isinstance(constraint, ForeignKeyConstraint):
        cols, ref_table, ref_cols, ondelete = _fk_signature(constraint)
        action = f" ON DELETE {ondelete}" if ondelete else ""
        return text(
            f"ALTER TABLE {table_name} ADD CONSTRAINT {constraint.name} "
            f"FOREIGN KEY ({', '.join(cols)}) REFERENCES {ref_table} "
            f"({', '.join(ref_cols)}){action}"
        )
    assert isinstance(constraint, CheckConstraint)
    return text(
        f"ALTER TABLE {table_name} ADD CONSTRAINT {constraint.name} "
        f"CHECK ({constraint.sqltext})"
    )


def _ensure_constraints_postgresql(eng: Engine) -> None:
    """Add the CHECKs and FKs an older PostgreSQL database never got.

    `create_all` is check-first, so a database created before the
    constraints existed keeps the bare table forever — SQLite rebuilds
    the table (:func:`_ensure_constraints_sqlite`), but PostgreSQL
    needs the plain `ADD CONSTRAINT` the CHECKs already used, extended
    here to the foreign keys (without them a legacy PG database keeps
    orphaned `lsh_bucket`/`snippetversion` rows and dangling
    `snippet.collection` values forever, while a fresh one cascades).
    The plain `ADD CONSTRAINT` validates existing rows and references,
    so this refuses to run over corrupt data instead of silently
    blessing it — the same posture as the SQLite rebuild.

    A constraint is skipped when a live constraint already carries its
    name, or (for FKs) an equivalent signature: pre-constraint schemas
    were created by SQLAlchemy with generated FK names, and adding a
    second FK over the same columns would double-cascade.
    """
    from sqlalchemy import ForeignKeyConstraint
    from sqlalchemy import inspect as _inspect
    from sqlalchemy import text as _text

    insp = _inspect(eng)
    missing = []
    for table_name in _CONSTRAINT_TABLES:
        names: set[str] = set()
        fk_signatures: set[tuple] = set()
        for row in (*insp.get_check_constraints(table_name), *insp.get_foreign_keys(table_name)):
            if row.get("name"):
                names.add(str(row["name"]))
        for row in insp.get_foreign_keys(table_name):
            if row.get("name"):
                names.add(str(row["name"]))
            options = row.get("options") or {}
            with suppress(KeyError, TypeError):
                fk_signatures.add(
                    (
                        tuple(row["constrained_columns"]),
                        row["referred_table"],
                        tuple(row["referred_columns"]),
                        str(options.get("ondelete") or "").upper(),
                    )
                )
        for constraint in _named_constraints(table_name, eng.dialect.name):
            if str(constraint.name) in names:
                continue
            if (
                isinstance(constraint, ForeignKeyConstraint)
                and _fk_signature(constraint) in fk_signatures
            ):
                continue
            missing.append((table_name, constraint))
    if not missing:
        return
    with eng.begin() as conn:
        for table_name, constraint in missing:
            # The column/action names are the model's own identifiers,
            # never user input.
            conn.execute(_add_constraint_sql(table_name, constraint, text=_text))


def _live_constraint_names_sqlite(conn: Connection, table: str) -> set[str]:
    """Constraint names declared in *table*'s stored CREATE statement.

    SQLite's catalog SQL is the only record of CHECK/FK names
    (`PRAGMA foreign_key_list` carries none), and the names this
    migration checks for are unique identifiers, so scanning the stored
    DDL for them is exact for the question asked — has the rebuild
    already run? — without parsing SQL.
    """
    from sqlalchemy import text as _text

    row = conn.execute(
        _text("SELECT sql FROM sqlite_master WHERE type='table' AND name = :t"),
        {"t": table},
    ).scalar()
    if not row:
        return set()
    return set(_CONSTRAINT_NAME_RE.findall(row))


def _ensure_constraints_sqlite(eng: Engine) -> None:
    """Rebuild legacy SQLite tables so they carry the FK actions and CHECKs.

    SQLite cannot add a constraint or alter a foreign key, so the only
    deploy-safe migration is the documented table rebuild: rename,
    create the model-shaped table, copy rows, drop the old one.  Tables
    already carrying the named constraints are left untouched, so the
    rebuild runs at most once per database.

    Each table rebuilds in its own transaction on a connection with
    `foreign_keys` OFF (SQLite's documented rebuild procedure):
    renaming a parent that children reference, and dropping the old
    parent, both trip FK enforcement otherwise even though the rows
    are copied intact.  CHECK violations in existing rows still abort
    the copy, and a `foreign_key_check` after the copy catches dangling
    references — bad data refuses the migration instead of being
    blessed silently.  A failed table's transaction rolls back whole:
    the pre-migration schema and rows stand, and no `__old` table is
    left behind.
    """
    from sqlalchemy import text as _text

    from .models import AppMeta, Collection, LSHBucket, LSHMeta, Snippet, SnippetVersion

    # Parent before child: each rebuild creates a fresh table per model,
    # and its FK references the (already rebuilt) parent by name.
    rebuild = (
        ("lsh_meta", LSHMeta),
        ("collection", Collection),
        ("app_meta", AppMeta),
        ("snippet", Snippet),
        ("snippetversion", SnippetVersion),
        ("lsh_bucket", LSHBucket),
    )
    expected = {
        "lsh_meta": {"ck_lsh_meta_id", "ck_lsh_meta_threshold", "ck_lsh_meta_num_perm_range"},
        "collection": {
            "ck_collection_name",
            "ck_collection_name_len",
            "ck_collection_created_at",
        },
        "app_meta": {"ck_app_meta_key", "ck_app_meta_key_len", "ck_app_meta_value"},
        "snippet": {
            "fk_snippet_collection",
            "ck_snippet_checksum",
            "ck_snippet_checksum_len",
            "ck_snippet_code",
            "ck_snippet_collection",
            "ck_snippet_names",
            "ck_snippet_tags",
            "ck_snippet_minhash",
            "ck_snippet_collection_len",
        },
        "snippetversion": {
            "fk_snippetversion_snippet_checksum",
            "ck_snippetversion_code",
            "ck_snippetversion_created_at",
            "ck_snippetversion_minhash",
            "ck_snippetversion_checksum",
            "ck_snippetversion_checksum_len",
        },
        "lsh_bucket": {
            "fk_lsh_bucket_checksum",
            "ck_lsh_bucket_band",
            "ck_lsh_bucket_bucket",
            "ck_lsh_bucket_bucket_len",
            "ck_lsh_bucket_checksum",
            "ck_lsh_bucket_checksum_len",
        },
    }
    with eng.connect() as inspector:
        # One table listing serves both sets: the live tables and the
        # stale ``__old`` copies partitioned from the same fetch.
        all_tables = [
            row[0]
            for row in inspector.execute(
                _text("SELECT name FROM sqlite_master WHERE type='table'")
            ).all()
        ]
        tables = {name for name in all_tables if not name.endswith("__old")}
        stale = [name for name in all_tables if name.endswith("__old")]
        pending = [
            (name, model)
            for name, model in rebuild
            if name in tables
            and not expected[name] <= _live_constraint_names_sqlite(inspector, name)
        ]
        # A leftover `__old` from a crash before this migration existed
        # (or a pre-rename crash outside the transaction) is the table's
        # only copy of its rows when the new table is absent; when the
        # new table exists the stale copy is unreachable.  Either way the
        # rebuild below recreates the table from `__old` if needed and
        # drops it, so clear stale copies whose base table exists.
        for name in stale:
            base = name[: -len("__old")]
            if base in tables:
                inspector.execute(_text(f"DROP TABLE {name}"))
        inspector.commit()
    for table_name, _model in pending:
        _rebuild_sqlite_table(eng, table_name, SQLModel.metadata.tables[table_name])


def _sqlite_rebuild_copy_sql(table_name: str, model_table: Table, present: set[str]) -> str:
    """The ``INSERT ... SELECT`` that heals derived legacy shapes during a rebuild.

    Only derived data is healed: ``snippetversion`` rows written before
    its fingerprint column existed take the fingerprint from their
    snippet (the row the version was copied from), orphaned version
    and bucket rows whose snippet is gone are dropped (the FK this
    rebuild installs would otherwise bless them silently), and
    duplicate ``lsh_bucket`` rows collapse to one (a crash before the
    unique constraint duplicates them; a verbatim copy then fails the
    whole rebuild and the database never opens).  Everything else
    copies verbatim, so primary content violating a CHECK still
    refuses the migration instead of being silently dropped or
    rewritten.  *present* is the old table's column set.
    """
    columns = [c.name for c in model_table.columns]
    if table_name == "snippetversion":
        if "minhash" in present:
            fingerprint = "v.minhash"
        else:
            fingerprint = "(SELECT s.minhash FROM snippet s WHERE s.checksum = v.snippet_checksum)"
        return (
            "INSERT INTO snippetversion (id, snippet_checksum, code, minhash, created_at) "
            f"SELECT v.id, v.snippet_checksum, v.code, {fingerprint}, v.created_at "
            "FROM snippetversion__old v "
            "JOIN snippet s ON s.checksum = v.snippet_checksum "
            "ORDER BY v.id"
        )
    if table_name == "lsh_bucket":
        # The model has no surrogate id: (band, bucket, checksum) is the
        # whole primary key, so GROUP BY collapses duplicates on either
        # the surrogate-id legacy shape or the PK shape alike.
        return (
            "INSERT INTO lsh_bucket (band, bucket, checksum) "
            "SELECT band, bucket, checksum FROM lsh_bucket__old b "
            "WHERE EXISTS (SELECT 1 FROM snippet s WHERE s.checksum = b.checksum) "
            "GROUP BY band, bucket, checksum ORDER BY band, bucket, checksum"
        )
    collist = ", ".join(columns)
    return f"INSERT INTO {table_name} ({collist}) SELECT {collist} FROM {table_name}__old"


def _rebuild_sqlite_table(eng: Engine, table_name: str, model_table: Table) -> None:
    """Rebuild one legacy SQLite *table_name* to its model's current shape.

    Runs SQLite's documented rebuild procedure in a single transaction
    on a connection with FK enforcement off (see
    :func:`_ensure_constraints_sqlite`); any failure rolls the whole
    rebuild back, leaving the original table untouched.
    """
    from sqlalchemy import text as _text

    with eng.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.execute(_text("BEGIN"))
            conn.execute(_text(f"ALTER TABLE {table_name} RENAME TO {table_name}__old"))
            # Renaming the table renames its indexes with it (SQLite
            # updates sqlite_master), so the old table's indexes still
            # own the model's index names -- `ix_snippet_collection_checksum`
            # on a database created when that index landed but before
            # the CHECKs did.  Creating the replacement table (whose
            # DDL includes those indexes) then fails with "index ...
            # already exists" and the whole migration aborts, leaving
            # the legacy database unable to open.  Drop the renamed
            # table's indexes first; the replacement recreates the
            # model's.  A pre-constraint database's indexes are
            # superseded by definition (the rebuild exists because
            # they are not the model's shape), and `_ensure_indexes`
            # re-creates any it still needs after the rebuild.
            for (index_name,) in conn.execute(
                _text(
                    "SELECT name FROM sqlite_master WHERE type='index' "
                    "AND tbl_name = :t AND sql IS NOT NULL"
                ),
                {"t": f"{table_name}__old"},
            ).all():
                conn.execute(_text(f'DROP INDEX "{index_name}"'))
            model_table.create(conn, checkfirst=False)
            present = {
                str(row[1])
                for row in conn.execute(_text(f"PRAGMA table_info({table_name}__old)")).all()
            }
            conn.execute(_text(_sqlite_rebuild_copy_sql(table_name, model_table, present)))
            # `foreign_key_check` names the renamed `__old` parent while
            # children still point at it, so per-table it would report
            # the rebuild itself; check only this table's own rows,
            # which point at the already-rebuilt parent by name.
            violations = [
                row
                for row in conn.execute(_text("PRAGMA foreign_key_check")).all()
                if row[0] == table_name
            ]
            if violations:
                raise RuntimeError(f"rebuilding {table_name} would orphan rows: {violations[:3]!r}")
            conn.execute(_text(f"DROP TABLE {table_name}__old"))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
