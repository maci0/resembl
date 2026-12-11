"""Database engine and helpers."""

from __future__ import annotations

import re
import threading

from sqlalchemy import Engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry
from sqlmodel import SQLModel, create_engine

# Imported for its side effect: defining the SQLModel classes registers the
# tables that ``db_create`` creates (an empty metadata creates nothing).
from . import models  # noqa: F401
from .paths import db_url_get

#: Compiled once for ``_live_constraint_names_sqlite``: avoids a
#: per-call compile/cache lookup and a function-local import.
_CONSTRAINT_NAME_RE = re.compile(r"CONSTRAINT\s+(\w+)", re.IGNORECASE)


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
    # (SingletonThreadPool) rejects it at engine creation.
    kwargs: dict[str, object] = {"echo": False, "pool_pre_ping": True}
    if not db_url.startswith("sqlite:///:memory:"):
        kwargs["pool_timeout"] = 30
    if pool_size is not None:
        kwargs["pool_size"] = pool_size
    if max_overflow is not None:
        kwargs["max_overflow"] = max_overflow
    eng = create_engine(db_url, **kwargs)

    if db_url.startswith("sqlite"):

        @event.listens_for(eng, "connect")
        # Fixed SQLAlchemy connect-listener signature.
        def _set_sqlite_pragma(
            dbapi_connection: DBAPIConnection,
            connection_record: ConnectionPoolEntry,  # pylint: disable=unused-argument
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


def db_create() -> None:
    """Create database tables if they do not already exist."""
    SQLModel.metadata.create_all(get_engine())
    _ensure_indexes(get_engine())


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
        # WHERE snippet_checksum = ? ORDER BY created_at DESC.  The
        # composite index (snippet_checksum, created_at) covers the
        # single-column prefix lookups on snippet_checksum, so the old
        # single-column ix_snippetversion_snippet_checksum was redundant
        # and is dropped below.
        (
            "CREATE INDEX IF NOT EXISTS ix_snippetversion_checksum_created "
            "ON snippetversion (snippet_checksum, created_at DESC)"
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
    )
    with eng.begin() as conn:
        for stmt in statements:
            conn.execute(_text(stmt))
        for stmt in drops:
            conn.execute(_text(stmt))


#: MySQL errors meaning the index is already as wanted, the ``IF [NOT] EXISTS``
#: MySQL lacks: 1061 duplicate key name (create), 1091 can't drop (drop).
_MYSQL_INDEX_SETTLED = frozenset({1061, 1091})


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
            ("snippetversion", "ix_snippetversion_checksum_created"),
            ("snippet", "ix_snippet_collection_checksum"),
            ("lsh_bucket", "ix_lsh_bucket_checksum"),
        )
    ]
    # The retired indexes are in no model; a detached table names their table.
    retired = MetaData()
    drops = [
        DropIndex(Index(name, Table(table, retired, Column(column)).c[column]))
        for table, name, column in (
            ("snippet", "ix_snippet_collection", "collection"),
            ("snippetversion", "ix_snippetversion_snippet_checksum", "snippet_checksum"),
        )
    ]
    with eng.begin() as conn:
        for statement in (*creates, *drops):
            try:
                conn.execute(statement)
            except DBAPIError as exc:
                code = exc.orig.args[0] if exc.orig is not None and exc.orig.args else None
                if code not in _MYSQL_INDEX_SETTLED:
                    raise
        _ensure_constraints_mysql(conn)


def _mysql_check_names(conn) -> set[str]:
    """CHECK constraint names on `lsh_meta`, per information_schema.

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
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'lsh_meta' "
                "AND CONSTRAINT_TYPE = 'CHECK'"
            )
        )
    except _DBAPIError as exc:
        code = exc.orig.args[0] if exc.orig is not None and exc.orig.args else None
        if code in _MYSQL_INDEX_SETTLED:
            return set()
        raise
    rows = result.all() if result is not None else []
    return {str(row[0]) for row in rows}


def _ensure_constraints_mysql(conn) -> None:
    """Add the lsh_meta CHECKs an older MySQL database never got.

    Runs inside :func:`_ensure_indexes_mysql`'s transaction.  MySQL has
    no `ADD CONSTRAINT IF NOT EXISTS`, so existing CHECK names are read
    back first; the plain `ADD CONSTRAINT` validates existing rows, so
    a corrupt meta row refuses the migration instead of being blessed.
    Enforced CHECKs need MySQL 8.0.16+/MariaDB 10.2+; older servers
    parse and ignore them, which is the pre-constraint behavior, not a
    regression.
    """
    from sqlalchemy import text as _text
    from sqlalchemy.exc import DBAPIError as _DBAPIError

    checks = sorted(
        (
            c
            for c in SQLModel.metadata.tables["lsh_meta"].constraints
            if c.name and c.name.startswith("ck_lsh_meta_")
        ),
        key=lambda c: c.name,
    )
    if not checks:
        return
    existing = _mysql_check_names(conn)
    for constraint in checks:
        if constraint.name in existing:
            continue
        try:
            conn.execute(
                _text(
                    f"ALTER TABLE lsh_meta ADD CONSTRAINT {constraint.name} "
                    f"CHECK ({constraint.sqltext})"
                )
            )
        except _DBAPIError as exc:
            code = exc.orig.args[0] if exc.orig is not None and exc.orig.args else None
            if code not in _MYSQL_INDEX_SETTLED:
                raise


def _constraint_names(eng: Engine, table: str) -> set[str]:
    """Names of constraints *table* already carries, per the live database."""
    from sqlalchemy import inspect as _inspect

    insp = _inspect(eng)
    names: set[str] = set()
    for row in insp.get_check_constraints(table):
        if row.get("name"):
            names.add(str(row["name"]))
    for row in insp.get_foreign_keys(table):
        if row.get("name"):
            names.add(str(row["name"]))
    try:
        for row in insp.get_unique_constraints(table):
            if row.get("name"):
                names.add(str(row["name"]))
    except Exception:  # pragma: no cover - some dialects lack the call
        pass
    return names


def _ensure_constraints_postgresql(eng: Engine) -> None:
    """Add the lsh_meta CHECKs an older PostgreSQL database never got.

    `create_all` is check-first, so a database created before the
    constraints existed keeps the bare table forever.  The plain
    `ADD CONSTRAINT` validates existing rows, so this refuses to run
    over a corrupt meta row instead of silently blessing it — the same
    posture as the SQLite rebuild.
    """
    from sqlalchemy import text as _text

    checks = sorted(
        (
            c
            for c in SQLModel.metadata.tables["lsh_meta"].constraints
            if c.name and c.name.startswith("ck_lsh_meta_")
        ),
        key=lambda c: c.name,
    )
    if not checks:
        return
    existing = _constraint_names(eng, "lsh_meta")
    missing = [c for c in checks if c.name not in existing]
    if not missing:
        return
    with eng.begin() as conn:
        for constraint in missing:
            conn.execute(
                _text(
                    f"ALTER TABLE lsh_meta ADD CONSTRAINT {constraint.name} "
                    f"CHECK ({constraint.sqltext})"
                )
            )


def _live_constraint_names_sqlite(conn, table: str) -> set[str]:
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

    from .models import LSHBucket, LSHMeta, Snippet, SnippetVersion

    # Parent before child: each rebuild creates a fresh table per model,
    # and its FK references the (already rebuilt) parent by name.
    rebuild = (
        ("lsh_meta", LSHMeta),
        ("snippet", Snippet),
        ("snippetversion", SnippetVersion),
        ("lsh_bucket", LSHBucket),
    )
    expected = {
        "lsh_meta": {"ck_lsh_meta_id", "ck_lsh_meta_threshold", "ck_lsh_meta_num_perm"},
        "snippet": {"fk_snippet_collection"},
        "snippetversion": {"fk_snippetversion_snippet_checksum"},
        "lsh_bucket": {"fk_lsh_bucket_checksum"},
    }
    with eng.connect() as inspector:
        tables = {
            row[0]
            for row in inspector.execute(
                _text("SELECT name FROM sqlite_master WHERE type='table'")
            ).all()
            if not row[0].endswith("__old")
        }
        stale = [
            row[0]
            for row in inspector.execute(
                _text("SELECT name FROM sqlite_master WHERE type='table'")
            ).all()
            if row[0].endswith("__old")
        ]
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
    for table_name, model in pending:
        _rebuild_sqlite_table(eng, table_name, model)


def _rebuild_sqlite_table(eng: Engine, table_name: str, model) -> None:
    """Rebuild one legacy SQLite *table_name* to its model's current shape.

    Runs SQLite's documented rebuild procedure in a single transaction
    on a connection with FK enforcement off (see
    :func:`_ensure_constraints_sqlite`); any failure rolls the whole
    rebuild back, leaving the original table untouched.
    """
    from sqlalchemy import text as _text

    columns = [c.name for c in model.__table__.columns]
    collist = ", ".join(columns)
    with eng.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.execute(_text("BEGIN"))
            conn.execute(_text(f"ALTER TABLE {table_name} RENAME TO {table_name}__old"))
            model.__table__.create(conn, checkfirst=False)
            conn.execute(
                _text(
                    f"INSERT INTO {table_name} ({collist}) "
                    f"SELECT {collist} FROM {table_name}__old"
                )
            )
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
