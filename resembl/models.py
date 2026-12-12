"""Database models used by resembl."""

from __future__ import annotations

import json
import time  # noqa: F401  (compatibility: `resembl.models.time.sleep` patch target)
import unicodedata
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    Column,
    Float,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Text,
    event,
)
from sqlalchemy.sql.compiler import DDLCompiler
from sqlmodel import Field, Session, SQLModel, col, select

# Re-exported for external backward compatibility only
# (`from resembl.models import minhash_pack` keeps working); modules inside
# this package import these from ``resembl.scoring`` directly.
from .scoring import (  # noqa: F401
    minhash_ensure_packed,
    minhash_jaccard,
    minhash_jaccard_batch,
    minhash_new,
    minhash_num_perm,
    minhash_pack,
    minhash_unpack,
)

if TYPE_CHECKING:
    from .minhash import MinHash

# Re-exported for external backward compatibility only; in-tree code
# imports these from ``resembl.clock`` directly, so ``models`` is not the
# clock owner and ``config``/``cache``/``core`` no longer pull the ORM
# tables in to read a monotonic clock or a retry wait. The names stay
# here because ``from resembl.models import timestamp_now`` (and the
# ``created_at`` default factories below) keep working unchanged.
from .clock import (  # noqa: F401
    CLOCK_ENV_VAR,
    avg_time_per_item,
    monotonic_now,
    parse_instant,
    timestamp_normalize,
    timestamp_now,
)

#: Largest integer every supported backend binds as a LIMIT/OFFSET without
#: the driver refusing it (SQLite INTEGER is signed 64-bit; the other
#: dialects accept at least as much).  A larger Python int would reach
#: SQL only to error there, so :func:`_usable_limit` clamps to this.
_SQL_INT64_MAX = 2**63 - 1


def _usable_limit(limit: int | None) -> int | None:
    """Return *limit* clamped for SQL, or raise for a non-integer bound.

    A float limit reaches SQL ``LIMIT`` only to error there (or truncate
    on a backend that casts), a bool silently reads as a 0/1 cap, and a
    ``NaN``/infinite bound makes the ``<= 0`` guard meaningless rather
    than empty — so, like ``snippet_list``'s window bounds, anything that
    is not an ``int`` is refused here with the bound named.  A genuine
    integer past the widest backend int is clamped, not refused: it
    names "everything", which is what an over-large LIMIT asked for.
    """
    if limit is None:
        return None
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError(f"limit must be an integer, got {limit!r}")
    return min(limit, _SQL_INT64_MAX)


def _usable_batch_size(batch_size: int) -> int:
    """Return *batch_size* clamped for SQL, or raise for an unusable size.

    Same refusal as :func:`_usable_limit`, plus the existing ``>= 1``
    rule: a fractional or non-numeric size would otherwise reach
    ``LIMIT``/``yield_per`` to error or truncate there.
    """
    if isinstance(batch_size, bool) or not isinstance(batch_size, int):
        raise ValueError(f"batch_size must be an integer, got {batch_size!r}")
    if batch_size < 1:
        raise ValueError(f"batch_size must be >= 1, got {batch_size}")
    return min(batch_size, _SQL_INT64_MAX)


def name_normalize(name: str) -> str:
    """Return *name* in NFC, the one form names are stored and compared in.

    A name is identity: it is the primary key of a collection, the alias a
    user types back into ``resembl name``/``collection``, and the stem of an
    exported file.  macOS hands out decomposed (NFD) spellings of the names
    it is given while Linux and Windows compose them (NFC), so the same
    ``café.asm`` reaches a database as two different strings and every
    byte-wise lookup against it misses.  Normalizing at ingestion and again
    at lookup keeps the two platforms talking about one name.  A row written
    before this existed under the decomposed spelling still resolves through
    ``Snippet.get_by_name`` (which also probes that spelling); lookups
    through ``Collection.get_by_name`` and ``Snippet.get_by_collection``
    compare the normalized spelling only, so such a row does not resolve
    there.
    """
    # A leading BOM (a UTF-8 file read as ``utf-8``) is not part of the
    # name, for the same reason as in ``normalize_unicode``.  Surrounding
    # whitespace (including Unicode spaces such as U+00A0, which
    # ``str.strip`` removes) is not part of the name either: every other
    # ingestion path (``snippet_name_add``, ``collection_create``) strips
    # it, so a name that kept it would be stored under a spelling no
    # lookup strips its way to.  Both are stripped in a loop: a BOM can
    # sit on either side of the padding (``"\ufeff café"``), so a single
    # ``strip().lstrip(BOM)`` leaves the padding that followed the BOM.
    stripped = name
    while True:
        next_stripped = stripped.strip().lstrip("\ufeff")
        if next_stripped == stripped:
            break
        stripped = next_stripped
    # ASCII is already NFC; names are ASCII in the common case and this
    # runs per name in bulk paths (merge, name lists), so skip the
    # unicodedata call there.
    if stripped.isascii():
        return stripped
    return unicodedata.normalize("NFC", stripped)


def name_json_escape(text: str) -> str:
    """Return *text* as it appears inside a stored ``names`` / ``tags`` column.

    Both columns hold a JSON list written by :func:`json.dumps`, which escapes
    every non-ASCII character: the name ``café`` is stored with ``é`` written
    as the escape sequence ``\\u00e9``, not as the character itself.  A SQL
    ``LIKE`` probe carrying the character therefore matches no row, which is
    why every name lookup and name search escapes its input this way first.
    """
    return json.dumps(text)[1:-1]


def _name_list_decode(value: str) -> list[str]:
    """Validate a stored JSON string-list column before a mutation rewrites it."""
    try:
        names = json.loads(value)
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValueError("stored aliases are not a JSON string list") from exc
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError("stored aliases are not a JSON string list")
    return names


def name_list_parse(value: str) -> list[str]:
    """Read-only scans skip corrupt aliases without rewriting their stored bytes."""
    try:
        return _name_list_decode(value)
    except ValueError:
        return []


#: Element-probe width of the SQLite JSON-list CHECK (see
#: ``_json_string_list_checks``).  SQLite CHECKs ban subqueries, so the
#: all-elements-are-strings test probes fixed indexes; a list longer
#: than this fails the CHECKs length bound instead.  No writer
#: approaches it: aliases/tags per snippet are hand-typed handfuls
#: (``snippet_name_add`` appends one at a time), and every stored list
#: in the test suite is far shorter.
_JSON_LIST_CHECK_WIDTH = 64


def _is_mysql(compiler: DDLCompiler) -> bool:
    """CHECK creation rule: the DDL compiler targets MySQL or MariaDB."""
    return compiler.dialect.name in ("mysql", "mariadb")


def _not_mysql(compiler: DDLCompiler) -> bool:
    """CHECK creation rule: the DDL compiler targets neither MySQL nor MariaDB."""
    return not _is_mysql(compiler)


def _json_string_list_checks(column: str, base_name: str) -> tuple[CheckConstraint, ...]:
    """Dialect CHECKs requiring *column* to hold a JSON array of strings.

    ``names``/``tags`` are contractually JSON string lists: every
    reader decodes them as such (``_name_list_decode`` raises on
    anything else) and every writer in ``resembl.core`` stores
    ``json.dumps([...])``.  The previous checks required only non-empty
    text, so a hand-edited or buggy row stored ``'not-json'`` and
    crashed every later read/update of that row while the empty-string
    rule next to it was enforced.  Each dialect spells "valid JSON
    array whose elements are all strings" differently, and each
    spelling is guarded so malformed JSON fails the CHECK (row
    rejected) instead of erroring mid-statement:

    - SQLite: ``CASE WHEN json_valid(...)`` guards per-index
      ``json_type`` probes.  SQLite bans subqueries in CHECKs (so no
      ``json_each`` scan), and a bare ``json_type`` on malformed JSON
      errors instead of failing the CHECK — the ``CASE`` makes
      malformed input take the ELSE branch (rejected) without ever
      evaluating the probes.  The probes run to a fixed width
      (``_JSON_LIST_CHECK_WIDTH``): a list longer than the width
      fails the ``json_array_length`` bound rather than being
      element-checked, which no writer approaches (aliases/tags per
      snippet are hand-typed handfuls) and which bounds the CHECK's
      per-write cost.
    - PostgreSQL: ``jsonb_typeof`` needs a parseable ``jsonb``; the
      negated ``@?`` jsonpath existence test answers "no element is a
      non-string" (``$[*] ? (@.type() != "string")``) without raising
      on a non-array once the type test has established one.
      Malformed JSON errors the cast — still a rejected row, just
      noisier.
    - MySQL/MariaDB: ``JSON_VALID`` gate, then ``JSON_SCHEMA_VALID``
      against an array-of-strings schema.  MySQL bans subqueries in
      CHECKs, so no ``JSON_TABLE`` element scan.
    - DuckDB: ``json_valid`` + ``json_type`` array test only.  DuckDB
      CHECKs cannot carry the per-index probes either (its
      ``json_type`` on an element errors on scalars rather than
      returning a type), and array-shape is the half corrupt rows
      actually violated; the element-type half stays
      application-enforced there, consistent with DuckDB having no
      FKs at all (see ``_register_fk_on_delete``).

    One constraint name per column per dialect (``ck_snippet_names``
    stays the established name): only one variant is created per
    table (``_create_rule`` gates emission), so names never collide
    in a live schema, and the SQLite migration probe
    (``database._ensure_constraints_sqlite``) finds the name in the
    rebuilt table's DDL either way.  The migration helpers in
    ``resembl.database`` select the variant for their own dialect via
    :func:`_check_applies`.
    """
    width = _JSON_LIST_CHECK_WIDTH
    probes = " AND ".join(
        f"(json_type({column},'$[{i}]') IS NULL OR json_type({column},'$[{i}]') = 'text')"
        for i in range(width)
    )
    sqlite_expr = (
        f"CASE WHEN json_valid({column}) AND json_type({column}) = 'array' "
        f"AND json_array_length({column}) <= {width} THEN ({probes}) ELSE 0 END"
    )
    return (
        CheckConstraint(
            sqlite_expr,
            name=base_name,
            _create_rule=lambda b: b.dialect.name == "sqlite",
        ),
        CheckConstraint(
            f"jsonb_typeof({column}::jsonb) = 'array' "
            f"AND NOT (({column}::jsonb) @? '$[*] ? (@.type() != \"string\")')",
            name=base_name,
            _create_rule=lambda b: b.dialect.name == "postgresql",
        ),
        CheckConstraint(
            f"JSON_VALID({column}) AND JSON_SCHEMA_VALID("
            f'\'{{"type":"array","items":{{"type":"string"}}}}\', {column})',
            name=base_name,
            _create_rule=_is_mysql,
        ),
        CheckConstraint(
            f"json_valid({column}) AND json_type({column}) = 'ARRAY'",
            name=base_name,
            _create_rule=lambda b: b.dialect.name == "duckdb",
        ),
    )


def _check_applies(constraint: CheckConstraint, dialect_name: str) -> bool:
    """Return whether *constraint*'s creation rule admits *dialect_name*.

    The rule is a ``bind.dialect.name`` probe (see
    ``_json_string_list_checks``); evaluating it against a stand-in
    bind keeps the question in one place for the migration helpers
    that must pick their dialect's variant by name.  Constraints with
    no rule apply everywhere.
    """
    rule = getattr(constraint, "_create_rule", None)
    if rule is None:
        return True

    class _Dialect:
        """Dialect-name carrier for ``_check_applies``."""

        def __init__(self, name: str) -> None:
            self.name = name

    class _Bind:
        """Stand-in bind carrying only the dialect name the rule reads."""

        def __init__(self, name: str) -> None:
            self.dialect = _Dialect(name)

    return bool(rule(_Bind(dialect_name)))


def _fk_constraints_stripped(table: Table) -> list[ForeignKeyConstraint]:
    """Detach *table*'s FK constraints (and their column links) for DuckDB.

    Two DuckDB limits force this, not one.  Its parser rejects
    ``CASCADE``/``SET NULL`` (``FOREIGN KEY constraints cannot use
    CASCADE...``), so a table carrying them fails ``create_all`` there
    outright.  And with the actions merely omitted, the bare FK still
    breaks the application's own explicit cleanup:
    ``snippet_delete`` deletes the ``lsh_bucket``/``snippetversion``
    rows and the snippet in one transaction (one commit, so a crash
    cannot leave orphans), but DuckDB checks parent deletes against
    the last *committed* snapshot — the same-transaction child delete
    is invisible to it and the parent delete fails with "still
    referenced by a foreign key in a different table" even though the
    children are gone.  ``collection_delete`` (bulk ``SET NULL``
    update, then delete) fails the same way.  There is no
    ``DEFERRABLE`` escape (the parser rejects it too).

    So on DuckDB the FK constraints are not created at all; the
    application already deletes/unassigns children explicitly in the
    same transaction (see ``snippet_delete``/``collection_delete``),
    which is the only enforcement DuckDB's checker permits anyway.
    :func:`_fk_constraints_restore` reattaches the constraints after
    the CREATE, so the in-process metadata still carries the portable
    intent and a later SQLite/PostgreSQL/MySQL ``create_all`` in the
    same process emits the cascades.

    Returns the detached constraints, for the restore half.
    """
    detached: list[ForeignKeyConstraint] = []
    for constraint in list(table.constraints):
        if isinstance(constraint, ForeignKeyConstraint):
            table.constraints.remove(constraint)
            for element in constraint.elements:
                element.parent.foreign_keys.discard(element)
            detached.append(constraint)
    return detached


def _fk_constraints_restore(table: Table, detached: list[ForeignKeyConstraint]) -> None:
    """Reattach FK constraints detached by :func:`_fk_constraints_stripped`.

    ``append_constraint`` does not re-link the constraints' elements
    into their columns' ``foreign_keys`` sets (that link is made by the
    ``ForeignKey`` constructor), so restore it by hand — without it a
    later ``create_all`` on another dialect emits a constraint whose
    columns carry no FK, and SQLAlchemy's dependency sorting drops it.
    """
    for constraint in detached:
        table.append_constraint(constraint)
        for element in constraint.elements:
            element.parent.foreign_keys.add(element)


def _register_fk_on_delete(table: Table) -> None:
    """Keep DuckDB `create_all` green with portable FK constraints.

    Registers ``before_create``/``after_create`` listeners on *table* that
    detach the FK constraints only when the target dialect is DuckDB and
    restore them immediately after (see :func:`_fk_constraints_stripped`),
    so a later SQLite/PG/MySQL `create_all` in the same process still
    emits the cascades.
    """
    detached: list[ForeignKeyConstraint] = []

    @event.listens_for(table, "before_create")
    def _strip(target: Table, connection: Any, **_kwargs: Any) -> None:
        if connection.dialect.name == "duckdb":
            detached.extend(_fk_constraints_stripped(target))

    @event.listens_for(table, "after_create")
    def _restore(target: Table, _connection: Any, **_kwargs: Any) -> None:
        _fk_constraints_restore(target, detached)
        detached.clear()


class Collection(SQLModel, table=True):
    """A named group of snippets (e.g., 'libc patterns', 'crypto routines')."""

    __table_args__ = (
        # An empty name can only be a corrupt or hand-edited row:
        # `collection_create` rejects it and `get_by_name` normalizes
        # before lookup, so no writer produces it and no lookup reaches
        # it.  Rejecting it at the write keeps the primary key a name.
        CheckConstraint("length(name) > 0", name="ck_collection_name"),
        # SQLite ignores VARCHAR(128), so the declared length needs its
        # own CHECK to hold on every backend (PG/MySQL enforce it from
        # the type alone).  `length()` counts characters on all four
        # backends, matching VARCHAR(n) character semantics.
        CheckConstraint("length(name) <= 128", name="ck_collection_name_len"),
        # Empty timestamp is unreachable: the factory always stamps one.
        CheckConstraint("created_at <> ''", name="ck_collection_created_at"),
    )

    name: str = Field(primary_key=True, max_length=128)
    # Explicit Text: SQLModel infers a plain `str` field as VARCHAR, and
    # MySQL renders VARCHAR without a length as VARCHAR(255). A collection
    # description longer than 255 chars would then be silently truncated
    # (or rejected in strict mode) on MySQL while staying whole on SQLite
    # and PostgreSQL. TEXT is storage-equivalent everywhere and has no
    # length cap, so the column cannot lose data on any backend.
    description: str = Field(sa_column=Column(Text, nullable=False))
    created_at: str = Field(sa_column=Column(Text, nullable=False), default_factory=timestamp_now)

    @classmethod
    def get_all(cls, session: Session, limit: int | None = None) -> Sequence[Collection]:
        """Return all collections, in name order.

        Name order rather than the backend's row order: `collection list`
        renders these rows directly, and a merge snapshots them in the same
        order, so an unspecified order is a run-to-run difference in output.

        *limit* caps the fetch symmetrically with :meth:`Snippet.get_all`.
        """
        limit = _usable_limit(limit)
        if limit is not None and limit <= 0:
            return []
        stmt = select(cls).order_by(cls.name)
        if limit is not None:
            stmt = stmt.limit(limit)
        return session.exec(stmt).all()

    @classmethod
    def get_by_name(cls, session: Session, name: str) -> Collection | None:
        """Retrieve a collection by name."""
        return session.get(cls, name_normalize(name))


class SnippetVersion(SQLModel, table=True):
    """A historical version of a snippet's code.

    The primary key is a plain integer set by the caller.  DuckDB does not
    implement any auto-increment form (SERIAL / IDENTITY raise a constraint
    error), so a portable schema cannot rely on database-generated ids.
    This model has no production writer
    yet; the versioning feature should assign ids explicitly when it lands.
    """

    __table_args__ = (
        # Empty version timestamp is unreachable: every writer stores
        # `timestamp_now()`. An empty string would sort as newest/oldest
        # unpredictably in the created_at DESC history ordering.
        CheckConstraint("created_at <> ''", name="ck_snippetversion_created_at"),
        # SQLite ignores VARCHAR(64); see `ck_collection_name_len`.
        # The empty half matters where the FK cannot mask it (DuckDB
        # creates no FK, raw connections default to FK off): an empty
        # key is unreachable by `get_by_checksum('')`'s callers, which
        # all look up a real digest, so a row carrying it is orphaned
        # history no query names — the same rule as `ck_snippet_checksum`.
        CheckConstraint("length(snippet_checksum) > 0", name="ck_snippetversion_checksum"),
        CheckConstraint("length(snippet_checksum) <= 64", name="ck_snippetversion_checksum_len"),
        # MySQL requires a prefix length when indexing a TEXT column.
        # The trailing `id` matches the `ORDER BY created_at DESC, id DESC`
        # both history readers run (`get_by_checksum`,
        # `snippet_version_list`): without it the tiebreak on equal
        # timestamps (the pinned-clock case) forces a sort of the group.
        Index(
            "ix_snippetversion_checksum_created_id",
            "snippet_checksum",
            "created_at",
            "id",
            mysql_length={"created_at": 32},
        ),
        # Version history dies with its snippet at the database level:
        # without the cascade a raw `DELETE FROM snippet` (any path that
        # skips the ORM cleanup in `snippet_delete`) orphans the rows,
        # and the next history read serves a snippet that no longer
        # exists.  DuckDB creates no FK at all (see `_register_fk_on_delete`
        # below); there the application cleanup stays load-bearing.
        ForeignKeyConstraint(
            ["snippet_checksum"],
            ["snippet.checksum"],
            ondelete="CASCADE",
            name="fk_snippetversion_snippet_checksum",
        ),
        # Same invariant as `ck_snippet_code`: version history copies
        # stored code, and a blank copy could never be restored or
        # fingerprinted.
        CheckConstraint(
            "length(replace(replace(replace(replace(code, ' ', ''), '\t', ''), "
            "'\n', ''), '\r', '')) > 0",
            name="ck_snippetversion_code",
        ),
        # Empty fingerprint is unreachable by writers (merge recomputes
        # corrupt fingerprints; history copies stored rows). octet_length
        # works on SQLite/PostgreSQL/MySQL/DuckDB for BLOB/BYTEA where
        # length() rejects DuckDB BLOBs.
        CheckConstraint("octet_length(minhash) > 0", name="ck_snippetversion_minhash"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=False),
    )
    # No single-column index here: the composite
    # (snippet_checksum, created_at, id) index declared via Index below
    # covers every lookup on this column (its leftmost prefix is
    # snippet_checksum).  The database-level helper `_ensure_indexes`
    # creates that composite on existing databases; the plain
    # single-column index would only duplicate it.
    snippet_checksum: str = Field(
        sa_column=Column(
            String(64),
            nullable=False,
        )
    )
    code: str = Field(sa_column=Column(Text, nullable=False))
    minhash: bytes
    # Explicit Text for the same MySQL VARCHAR(255) reason as
    # Collection.created_at: an ISO-8601 timestamp is short, but a plain
    # `str` field would still render as VARCHAR(255) on MySQL and the
    # column should match its TEXT siblings (code) rather than depend on
    # the value staying under the cap.
    created_at: str = Field(sa_column=Column(Text, nullable=False), default_factory=timestamp_now)

    @classmethod
    def get_by_checksum(
        cls, session: Session, checksum: str, limit: int | None = None
    ) -> Sequence[SnippetVersion]:
        """Return all versions for a given snippet, newest first.

        *limit* caps the fetch so a caller asking for history does not pull
        an unbounded version list into memory; ``None`` (the default) keeps
        the historical unbounded behavior for callers that need every row.
        """
        limit = _usable_limit(limit)
        if limit is not None and limit <= 0:
            return []
        stmt = (
            select(cls)
            .where(cls.snippet_checksum == checksum)
            .order_by(col(cls.created_at).desc(), col(cls.id).desc())
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return session.exec(stmt).all()


class Snippet(SQLModel, table=True):
    """Model representing a stored assembly snippet."""

    __table_args__ = (
        Index("ix_snippet_collection_checksum", "collection", "checksum"),
        # A deleted collection ungroups its snippets instead of blocking
        # the delete or orphaning them on a dangling reference: the
        # application (`collection_delete`) nulls the column explicitly;
        # this makes any raw delete agree.  DuckDB creates no FK at all
        # (see `_register_fk_on_delete` below).
        ForeignKeyConstraint(
            ["collection"],
            ["collection.name"],
            ondelete="SET NULL",
            name="fk_snippet_collection",
        ),
        # An empty checksum can only be a corrupt or hand-edited row:
        # every writer stores a SHA-256 hex digest and merge sources
        # copy primary keys verbatim, so an empty key is unreachable by
        # `get_by_checksum` and would only poison prefix resolution.
        CheckConstraint("length(checksum) > 0", name="ck_snippet_checksum"),
        # SQLite ignores VARCHAR(64/128); see `ck_collection_name_len`.
        CheckConstraint("length(checksum) <= 64", name="ck_snippet_checksum_len"),
        # Whitespace-only code is unreachable by every writer
        # (`_snippet_lex_tokens` returns None for it, `snippet_prepare`
        # then yields no row, and merge skips such source rows): a row
        # stored anyway could never be fingerprinted, lexed, or found.
        # `replace` is portable across SQLite/PostgreSQL/MySQL/DuckDB
        # in a way `trim(code, chars)` (SQLite/DuckDB only) and
        # PG/MySQL space-only `trim` are not: strip every whitespace
        # character and require a non-whitespace character to remain.
        # Transient (code="", minhash=b"") Snippet objects built by
        # `snippet_list` are never flushed, so they never meet it.
        CheckConstraint(
            "length(replace(replace(replace(replace(code, ' ', ''), '\t', ''), "
            "'\n', ''), '\r', '')) > 0",
            name="ck_snippet_code",
        ),
        # Stored list text must decode as a JSON string list — every
        # reader raises on anything else, so a shape violation here
        # would crash later reads instead of failing this write.  The
        # checks subsume the old non-empty rule ('' is not valid JSON).
        # Transient (never-flushed) listing objects set names from
        # stored rows and tags to '[]', so they never meet these.
        *_json_string_list_checks("names", "ck_snippet_names"),
        *_json_string_list_checks("tags", "ck_snippet_tags"),
        # Empty fingerprint is unreachable by writers (snippet_prepare
        # packs a real MinHash; merge recomputes corrupt ones). A stored
        # empty blob only fails later as a corrupt-fingerprint skip.
        # Transient listing objects (minhash=b"") are never flushed.
        # octet_length is portable across SQLite/PG/MySQL/DuckDB, where
        # length() rejects DuckDB BLOBs.
        CheckConstraint("octet_length(minhash) > 0", name="ck_snippet_minhash"),
        # `collection` has exactly two legal states: NULL (ungrouped) or
        # a collection name (the FK below, and `ck_collection_name`'s
        # non-empty rule). An empty string is a third state no writer
        # produces (`collection_create` rejects empty names, delete and
        # remove write NULL) and no lookup reaches (`collection = ''`
        # never matches a real collection), so a row carrying it would
        # read as ungrouped in the `IS NOT NULL` counts while answering
        # no collection query. Reject it at the write; NULL passes
        # because the comparison is UNKNOWN, not false. MySQL refuses a
        # CHECK on a column its ON DELETE SET NULL FK uses (error 3823);
        # there the FK alone holds both rules, since a non-NULL value must
        # be a `collection.name`, which `ck_collection_name*` bound.
        CheckConstraint(
            "collection IS NULL OR length(collection) <= 128",
            name="ck_snippet_collection_len",
            _create_rule=_not_mysql,
        ),
        CheckConstraint(
            "collection IS NULL OR length(collection) > 0",
            name="ck_snippet_collection",
            _create_rule=_not_mysql,
        ),
    )

    checksum: str = Field(primary_key=True, max_length=64)
    names: str = Field(sa_column=Column(Text, nullable=False))  # JSON-encoded list
    code: str = Field(sa_column=Column(Text, nullable=False))
    minhash: bytes
    tags: str = Field(default="[]", sa_column=Column(Text, nullable=False))
    # No single-column index here: the composite (collection, checksum)
    # index declared via Index below covers every lookup on this column
    # (its leftmost prefix is collection).  The database-level helper
    # `_ensure_indexes` creates that composite on existing databases;
    # the plain single-column index would only duplicate it.
    collection: str | None = Field(
        default=None,
        sa_column=Column(
            String(128),
            nullable=True,
        ),
    )

    @property
    def name_list(self) -> list[str]:
        """Return the list of alias names for the snippet."""
        return _name_list_decode(self.names)

    @property
    def tag_list(self) -> list[str]:
        """Return the list of tags for the snippet."""
        return _name_list_decode(self.tags)

    @classmethod
    def get_by_checksum(cls, session: Session, checksum: str) -> Snippet | None:
        """Retrieve a snippet by its checksum."""
        return session.get(cls, checksum)

    @classmethod
    def get_by_name(cls, session: Session, name: str) -> Snippet | None:
        """Return the snippet containing the given name, if any."""
        # Use SQL LIKE to narrow candidates, then verify in Python.  Only the
        # two decision columns are fetched: the LIKE can match many rows
        # before one verifies, and full rows would pull each match's ``code``
        # (the column that dominates the table) through the ORM for nothing.
        # The winner's full row is fetched via the identity map afterwards.
        #
        # The probe must reproduce the stored (JSON-encoded) spelling of
        # *name*, or a name containing ``"``, ``\`` or any non-ASCII
        # character can never match its own row: encode it the way
        # :func:`name_json_escape` describes, then LIKE-escape the result
        # ('\\' is the escape character, so every stored backslash —
        # including the ones JSON just introduced — must be doubled) and
        # protect ``%`` / ``_`` so they match themselves instead of widening
        # the probe.
        #
        # A name is probed in both canonical forms, because a row written
        # before names were normalized (or imported from a macOS filesystem,
        # which hands out NFD) stores the other one.  Both probes compare
        # against one normalized query, computed once per lookup.
        needle = name_normalize(name)
        for spelling in dict.fromkeys((needle, unicodedata.normalize("NFD", name))):
            literal = (
                name_json_escape(spelling)
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            # Stream candidates: a short/common alias can LIKE-match many
            # rows, and ``.all()`` would materialize every (checksum, names)
            # pair before the first verification.  ``yield_per`` keeps the
            # probe O(batch) in memory; verification order is unchanged
            # (the first verified candidate still wins).
            candidates = session.exec(
                select(cls.checksum, cls.names).where(
                    col(cls.names).like(f'%"{literal}"%', escape="\\")
                )
            ).yield_per(1000)
            # The query is already NFC.  ASCII is NFC as well, so composing
            # an ASCII alias again cannot change equality.  A non-ASCII alias
            # may still be the decomposed spelling (a row from before names
            # were composed, or from macOS), and either probe above can reach
            # a row stored in the form the other one used.
            for checksum, names in candidates:
                if any(
                    needle == (stored if stored.isascii() else name_normalize(stored))
                    for stored in name_list_parse(names)
                ):
                    return session.get(cls, checksum)
        return None

    @classmethod
    def get_all(cls, session: Session, limit: int | None = None) -> Sequence[Snippet]:
        """Return snippets in the database, in checksum order.

        Ordered by the primary key so the row order is a property of the
        data rather than of the plan the backend happens to pick: every
        caller renders, paginates or float-sums these rows, and none of
        that may differ between two runs over the same database.

        *limit* caps the fetch so a caller paging or sampling does not pull
        the whole corpus (``code`` column included) into memory; ``None``
        (the default) keeps the historical unbounded behavior.  Prefer
        :meth:`stream_all` / :meth:`iter_batches` for full scans.
        """
        limit = _usable_limit(limit)
        if limit is not None and limit <= 0:
            return []
        stmt = select(cls).order_by(cls.checksum)
        if limit is not None:
            stmt = stmt.limit(limit)
        return session.exec(stmt).all()

    @classmethod
    def stream_all(cls, session: Session, batch_size: int = 1000) -> Iterator[Snippet]:
        """Yield all snippets in batches, bounding memory for large databases.

        Checksum-ordered, like :meth:`get_all`; the sort rides the primary
        key index, so a streamed scan stays a merge over the b-tree rather
        than a sort of the whole table.
        """
        batch_size = _usable_batch_size(batch_size)
        yield from session.exec(select(cls).order_by(cls.checksum)).yield_per(batch_size)

    @staticmethod
    def _keyset_batches(session: Session, batch_size: int, columns: tuple) -> Iterator[list]:
        batch_size = _usable_batch_size(batch_size)
        # When the full entity is projected, ``exec`` returns ORM objects
        # (no subscript); a column projection returns ``Row`` tuples.
        # The keyset cursor is always the first column, so index 0 holds
        # the checksum in both shapes, but reaching it must not assume
        # ``row[0]`` works on a ``Snippet``.
        entity_projected = any(isinstance(c, type) and issubclass(c, SQLModel) for c in columns)
        last: str | None = None
        while True:
            stmt = select(*columns).order_by(Snippet.checksum).limit(batch_size)
            if last is not None:
                stmt = stmt.where(Snippet.checksum > last)
            batch = list(session.exec(stmt).all())
            if not batch:
                return
            yield batch
            last = (
                batch[-1].checksum
                if entity_projected or hasattr(batch[-1], "checksum")
                else batch[-1][0]
            )

    @classmethod
    def iter_batches(cls, session: Session, batch_size: int = 1000) -> Iterator[list[Snippet]]:
        """Yield ``Snippet`` lists via keyset pagination on the checksum PK.

        Unlike a streaming cursor (``yield_per``), each batch fully consumes
        its query before being yielded, so callers can safely write to the
        same session/connection between batches — required by SQLite, which
        otherwise raises ``database is locked`` when a write happens while a
        read cursor is still open on the connection.
        """
        yield from cls._keyset_batches(session, batch_size, (cls,))

    @classmethod
    def iter_minhash_batches(
        cls, session: Session, batch_size: int = 1000
    ) -> Iterator[list[tuple[str, bytes]]]:
        """Yield ``(checksum, minhash)`` pairs via keyset pagination.

        Reads only the two columns the LSH build needs instead of full rows:
        the ``code`` column dominates the table, so loading it during an
        index build would pull the whole database through the ORM for
        nothing.  Same pagination semantics as :meth:`iter_batches` (each
        batch is fully consumed before yielding, so callers may write to the
        same connection between batches).
        """
        yield from (
            ([(row[0], row[1]) for row in batch])
            for batch in cls._keyset_batches(session, batch_size, (cls.checksum, cls.minhash))
        )

    @classmethod
    def get_by_collection(
        cls, session: Session, collection_name: str, limit: int | None = None
    ) -> Sequence[Snippet]:
        """Return snippets in a given collection, in checksum order.

        *limit* caps the fetch so a large collection is not pulled into
        memory whole; ``None`` (the default) keeps the historical unbounded
        behavior.  Prefer the streamed ``snippet_collection_names_stream``
        for rendering names without loading the ``code`` column.
        """
        limit = _usable_limit(limit)
        if limit is not None and limit <= 0:
            return []
        stmt = (
            select(cls)
            .where(cls.collection == name_normalize(collection_name))
            .order_by(cls.checksum)
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return session.exec(stmt).all()

    def get_minhash_obj(self) -> MinHash:
        """Return the stored MinHash object for this snippet."""
        return minhash_unpack(self.minhash)


#: Maximum width of the ``lsh_bucket.bucket`` hex key column.  The bound is
#: chosen with headroom: the composite primary key (utf8mb4) is
#: 640*4 + checksum 64*4 + int, about 2.8 kB against MySQL InnoDB's
#: 3072-byte index-key limit.  Banding configurations that would need wider
#: keys are
#: rejected when the index object is constructed (see
#: :class:`resembl.lsh.ResemblLSH`), so every backend fails identically and
#: early instead of silently writing out-of-spec keys (SQLite) or failing
#: mid-build with a dialect-specific error (PostgreSQL/MySQL).
LSH_BUCKET_KEY_MAX = 640


class LSHBucket(SQLModel, table=True):
    """LSH index entry row (one row per band bucket hit).

    The index is a banded Locality-Sensitive Hash: every snippet contributes
    one row per band whose bucket hash matches.  ``find`` queries only touch
    the buckets the query lands in, so lookups stay fast regardless of how
    many snippets are indexed, and no full in-memory index needs to be
    pickled to disk.

    ``bucket`` is a lowercase hex encoding of the band (``8 * r`` chars,
    where ``r`` is the band row size derived from ``threshold`` /
    ``num_perm``), which every supported database can index — a raw
    ``BLOB`` column cannot be part of a primary key on MySQL/MariaDB.
    The width is bounded by the column rather than fixed: higher
    thresholds / permutation counts grow ``r``, and configurations whose
    keys would exceed the bound are rejected at index construction (see
    :data:`LSH_BUCKET_KEY_MAX`).
    """

    __tablename__ = "lsh_bucket"

    __table_args__ = (
        # Bucket rows die with their snippet at the database level: a raw
        # `DELETE FROM snippet` that skips `lsh_index_purge` must not leave
        # bucket rows pointing at a missing snippet for `find` to chase.
        # DuckDB creates no FK at all (see `_register_fk_on_delete` below).
        ForeignKeyConstraint(
            ["checksum"],
            ["snippet.checksum"],
            ondelete="CASCADE",
            name="fk_lsh_bucket_checksum",
        ),
        # Band indices and bucket keys are derived, never user input: a
        # negative band or an empty bucket key can only be a corrupt or
        # hand-edited row, and `find` probes `band = ?` / `bucket = ?`
        # directly, so such a row is unreachable dead weight that would
        # silently skew the band-0 bucket count `db_verify` trusts.
        # Rejecting it at the write keeps the index table's shape a
        # database invariant, like `lsh_meta`'s ranges.
        CheckConstraint("band >= 0", name="ck_lsh_bucket_band"),
        CheckConstraint("length(bucket) > 0", name="ck_lsh_bucket_bucket"),
        # SQLite ignores VARCHAR(640/64); see `ck_collection_name_len`.
        CheckConstraint("length(bucket) <= 640", name="ck_lsh_bucket_bucket_len"),
        # Empty half: see `ck_snippetversion_checksum` — on DuckDB (no FK)
        # or a raw FK-off connection an empty checksum would otherwise
        # land as bucket rows `find` never probes and `remove('')`
        # deletes wholesale, skewing the band counts `db_verify` trusts.
        CheckConstraint("length(checksum) > 0", name="ck_lsh_bucket_checksum"),
        CheckConstraint("length(checksum) <= 64", name="ck_lsh_bucket_checksum_len"),
    )

    band: int = Field(primary_key=True)
    bucket: str = Field(primary_key=True, max_length=LSH_BUCKET_KEY_MAX)
    checksum: str = Field(
        sa_column=Column(
            String(64),
            nullable=False,
            primary_key=True,
            index=True,
        )
    )


class LSHMeta(SQLModel, table=True):
    """Single-row table recording the parameters of the built LSH index.

    ``id`` is always 1.  A present row means the ``lsh_bucket`` table holds a
    complete index built with ``threshold`` / ``num_perm``; if a caller asks
    for different parameters, the index is rebuilt.

    The CHECK constraints make the singleton and parameter ranges database
    invariants rather than writer conventions: exactly one row (``id = 1``,
    the key ``lsh_meta_get``/``lsh_meta_set`` read and delete by), a real
    similarity threshold in ``[0, 1]``, and a permutation count the banding
    can run with (at least 2, matching ``ResemblLSH``'s refusal).  Without
    the constraints a stray writer (or a hand edit) could persist a count
    of 1 — positive, yet unusable — and ``find`` would take the
    corrupt-row rebuild path instead of failing at the write.
    """

    __tablename__ = "lsh_meta"

    __table_args__ = (
        CheckConstraint("id = 1", name="ck_lsh_meta_id"),
        CheckConstraint("threshold >= 0 AND threshold <= 1", name="ck_lsh_meta_threshold"),
        # Upper bound matches `scoring.MAX_NUM_PERM` (4096), the range every
        # writer validates (`ResemblLSH`, config, CLI, server): a stored count
        # above it can never be banded (`band_buckets` refuses it), so the row
        # would only route every find through the corrupt-row rebuild.
        CheckConstraint("num_perm >= 2 AND num_perm <= 4096", name="ck_lsh_meta_num_perm_range"),
    )

    id: int = Field(default=1, primary_key=True)
    threshold: float = Field(sa_column=Column(Float, nullable=False))
    num_perm: int = Field(sa_column=Column(Integer, nullable=False))


#: Version of the fingerprint algorithm.  Bumped whenever stored MinHash
#: blobs or bucket keys would differ from a re-computation (e.g. the
#: weighted-shingling fix, or the switch to hex-encoded bucket keys).  The
#: value is stamped into ``app_meta`` by index builds/reindexes; a mismatch
#: makes ``find`` reindex the database once instead of silently matching old
#: fingerprints against new query fingerprints.
FINGERPRINT_VERSION = 3


class AppMeta(SQLModel, table=True):
    """Small key-value store for application metadata (e.g. fingerprint version)."""

    __tablename__ = "app_meta"

    __table_args__ = (
        # Stamp keys are the module's own constants; an empty key can
        # only be a corrupt or hand-edited row, unreachable by the
        # `IN` lookup that reads the stamps back. KEY is reserved in
        # MySQL/MariaDB, so their variant quotes it (`_check_applies`).
        CheckConstraint("length(key) > 0", name="ck_app_meta_key", _create_rule=_not_mysql),
        CheckConstraint("length(`key`) > 0", name="ck_app_meta_key", _create_rule=_is_mysql),
        # SQLite ignores VARCHAR(64); see `ck_collection_name_len`.
        CheckConstraint("length(key) <= 64", name="ck_app_meta_key_len", _create_rule=_not_mysql),
        CheckConstraint("length(`key`) <= 64", name="ck_app_meta_key_len", _create_rule=_is_mysql),
        # `_stamp_set` always writes `str(int)`; an empty value can only be
        # a corrupt row, and `_stamp_get`/`fingerprint_stamps_get` read it
        # back as unset (int('') fails) — so a stamp that looks present but
        # can never match. Reject it at the write, like the empty key.
        CheckConstraint("length(value) > 0", name="ck_app_meta_value"),
    )

    key: str = Field(primary_key=True, max_length=64)
    value: str = Field(sa_column=Column(Text, nullable=False))


# DuckDB cannot parse `ON DELETE CASCADE`/`SET NULL` and checks spare
# FKs against the committed snapshot (see `_fk_constraints_stripped`);
# register the detach/restore pair on every table carrying a portable
# FK so `create_all` stays green there (with no FKs, the application's
# explicit same-transaction cleanup is the enforcement) while the
# other dialects emit the cascades.  Each listener closes over its own
# detached list.
for _model in (SnippetVersion, Snippet, LSHBucket):
    _register_fk_on_delete(SQLModel.metadata.tables[_model.__tablename__])
del _model
