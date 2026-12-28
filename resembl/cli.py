"""Command-line interface for the resembl assembly similarity tool.

This module wires together the ``core``, ``config``, ``database``, and
``models`` modules into a user-facing CLI built with Typer.  The
``--quiet``, ``--no-color``, and ``--format`` global options are read
from ``state``; a command that never reads ``state.format`` ignores
``--format``.

Key design choices
------------------
* **Checksum prefix resolution** - Any command that accepts a checksum
  also accepts a unique prefix, resolved via ``_resolve_checksum``.
* **Structured output** - The commands that report data render
  ``--format json`` and ``--format csv`` in addition to the default
  Rich table output.  The commands that only acknowledge a mutation
  print a human line in every format.
* **Quiet mode** - ``_echo`` is used instead of ``console.print`` so
  that ``--quiet`` suppresses informational output.
"""

from __future__ import annotations

import atexit
import contextlib
import contextvars
import csv
import difflib
import json
import logging
import math
import multiprocessing
import operator
import os
import signal
import sys
import textwrap
import threading
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from datetime import UTC, tzinfo
from typing import TYPE_CHECKING, Any, ClassVar, NoReturn, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import typer
from rich import box
from rich.console import Console, ConsoleOptions, RenderResult
from rich.markup import escape as _markup_escape
from rich.padding import Padding
from rich.progress import track
from rich.segment import Segment
from rich.table import Table
from rich.text import Text
from rich.theme import Theme
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session
from typer.core import TyperGroup

from .clock import (
    CLOCK_ENV_VAR,
    avg_time_per_item,
    clock_pinned,
    monotonic_now,
    parse_instant,
    usable_elapsed,
)
from .config import (
    DEFAULTS,
    FORMATS,
    MAX_NGRAM_SIZE,
    ConfigError,
    ResemblConfig,
    _read_config_dict,
    config_path_get,
    expected_type,
    load_config,
    remove_config_key,
    update_config,
    validate_value,
)
from .core import (
    IndexBuildError,
    _db_restore_destination,
    adaptive_worker_count,
    available_cpu_count,
    collection_add_snippet,
    collection_create,
    collection_delete,
    collection_list,
    collection_remove_snippet,
    db_backup,
    db_backup_for_delete,
    db_clean,
    db_merge,
    db_reindex,
    db_restore,
    db_verify,
    db_verify_backup,
    snippet_add,
    snippet_add_batch,
    snippet_collection_names_stream,
    snippet_compare,
    snippet_delete,
    snippet_export,
    snippet_export_yara,
    snippet_find_matches,
    snippet_get,
    snippet_list,
    snippet_matches_payload,
    snippet_name_add,
    snippet_name_remove,
    snippet_names_stream,
    snippet_prepare,
    snippet_search_by_name,
    snippet_tag_add,
    snippet_tag_remove,
    snippet_version_list,
)
from .database import db_create, dispose_engine, get_engine
from .diagnostics import SEED_ENV_VAR, db_stats, sample_seed_get
from .find_client import (
    _find_payload_validate,
    _loopback_opener_get,
    _read_bounded_response,
    find_summary,
)
from .lsh import banding_params, lsh_meta_get, lsh_meta_matches
from .paths import (
    _ASCII_LOWER_TABLE,
    LOG_LEVEL_ENV_VAR,
    SERVER_PORT_MAX,
    SERVER_PORT_MIN,
    ascii_fold_lower,
    cache_dir_get,
    console_utf8_reconfigure,
    db_url_get,
    db_url_mask,
    log_level_get,
    port_file_cleanup,
    serve_allow_unauthenticated_get,
    serve_token_get,
    server_port_allowed,
    server_port_parse,
    server_port_path,
    terminal_text_clean,
)
from .scoring import MAX_NUM_PERM, string_checksum
from .theme import RICH_STYLES

if TYPE_CHECKING:
    from .models import Snippet

logger = logging.getLogger(__name__)


def _legacy_windows_for(stream: object) -> bool | None:
    """Return the ``legacy_windows`` setting for a Console over *stream*.

    rich renders a legacy Windows console through the Win32 API, and only
    when the Console's file is a standard stream (fd 1 or 2).  A *redirected*
    stdout is one, so rich wrote the styles to the console's screen buffer and
    the pipe received none of them: ``FORCE_COLOR=1`` could not put color into
    a CI log, a file, or a test's captured output.  The Win32 path is for the
    console, so auto detection (``None``) is kept only when the stream is one.
    """
    isatty = getattr(stream, "isatty", None)
    if isatty is None or isatty():
        return None
    return False


# highlighting=False keeps rich's stock highlighter from tinting quoted text
# inside messages: a color in resembl's output is always one this module put
# there (see ``theme``), never one the library guessed.
console = Console(
    theme=Theme(RICH_STYLES), highlight=False, legacy_windows=_legacy_windows_for(sys.stdout)
)
err_console = Console(
    theme=Theme(RICH_STYLES),
    stderr=True,
    highlight=False,
    legacy_windows=_legacy_windows_for(sys.stderr),
)

_OUTPUT_CHOICES = frozenset({"auto", "text", "json"})
_output_choice: contextvars.ContextVar[str] = contextvars.ContextVar(
    "resembl_output", default="auto"
)
_pending_error: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "resembl_pending_error", default=None
)


def _write_error(kind: str, message: str, hint: str) -> None:
    """Write one clispec error envelope as the next stderr line."""
    payload = {"error": {"kind": kind, "message": message, "hint": hint}}
    sys.stderr.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stderr.flush()


def _bind_err_console(target: Console) -> Console:
    """Keep a rich error line in text mode, and defer it in JSON mode.

    JSON mode stashes the message. ``typer.Exit`` then writes the envelope
    with the kind that matches the exit code, so the line is not emitted
    before the code is known.
    """
    original = target.print

    def _print(*args: object, **kwargs: Any) -> None:
        if (
            args
            and isinstance(args[0], str)
            and args[0].startswith("[red]Error:[/red] ")
            and _output_choice.get() == "json"
        ):
            _pending_error.set(args[0].removeprefix("[red]Error:[/red] "))
            return
        original(*args, **kwargs)

    target.print = _print
    return target


# Mutable, not a constant: pylint's const-rgx would demand UPPER_CASE for the literal.
_hooks_installed = False  # pylint: disable=invalid-name
#: Serializes :func:`_install_hooks`: its check-then-act ran unsynchronized,
#: so two threads importing/embedding at once could both pass the flag
#: check and wrap the exit/click hooks twice -- the second wrap captures
#: the first wrapper as its ``original``, so one JSON-mode error writes the
#: envelope twice.  The flag is only read and written under this lock.
_hooks_lock = threading.Lock()


def _install_exit_hook() -> None:
    """When JSON mode stashed an error, write it as ``typer.Exit`` is built."""
    original = typer.Exit.__init__

    def _init(self: typer.Exit, code: int = 0) -> None:
        original(self, code)
        message = _pending_error.get()
        if message and code and _output_choice.get() == "json":
            kind = "usage" if code == 2 else "failure"
            _pending_error.set(None)
            _write_error(kind, message, "")

    typer.Exit.__init__ = _init


def _install_click_error_hook() -> None:
    """Print a usage error as an ``Error:`` line, or as the stderr envelope in JSON mode."""
    from typer._click.exceptions import ClickException
    from typer._click.exceptions import UsageError as ClickUsageError

    original_show = ClickException.show

    def _show(self: ClickException, file: Any = None) -> None:
        if _output_choice.get() == "json":
            kind = "usage" if isinstance(self, ClickUsageError) else "failure"
            _write_error(kind, self.format_message(), "")
            return
        original_show(self, file=file)

    def _rich_format_error(self: ClickException) -> None:
        if _output_choice.get() == "json":
            kind = "usage" if isinstance(self, ClickUsageError) else "failure"
            _write_error(kind, self.format_message(), "")
            return
        if type(self).__name__ == "NoArgsIsHelpError":
            return  # the help it carries is on stderr already
        message = self.format_message()
        _error_print(message if message.endswith((".", "?")) else f"{message}.")
        context = getattr(self, "ctx", None)
        if context is not None:
            err_console.print(f"Run '{_display(context.command_path)} --help' for the usage.")

    ClickException.show = _show
    # Typer's main() calls rich_utils.rich_format_error directly when rich
    # markup is enabled (the default here), bypassing ClickException.show.
    # Patch the function in its module so that path also emits the envelope.
    import typer.rich_utils

    setattr(typer.rich_utils, "rich_format_error", _rich_format_error)  # noqa: B010


def _install_hooks() -> None:
    """Install the JSON error hooks once per process."""
    global _hooks_installed
    with _hooks_lock:
        if _hooks_installed:
            return
        _install_exit_hook()
        _install_click_error_hook()
        _hooks_installed = True


err_console = _bind_err_console(err_console)
_install_hooks()


def _accept_output(value: str) -> str:
    """Record ``-o`` before the subcommand runs."""
    if value not in _OUTPUT_CHOICES:
        raise typer.BadParameter("must be one of auto, text, json")
    _output_choice.set(value)
    return value


class _HelpTable(Table):
    """The tables of a help page, which cut no option name in a narrow terminal."""

    def add_row(self, *renderables: Any, **kwargs: Any) -> None:
        """Below 72 columns, put the text of an option under its names."""
        *names, text = renderables
        if len(names) < 5 or console.width >= 72:
            super().add_row(*renderables, **kwargs)
            return
        super().add_row(Text(" ").join(Text.assemble(name) for name in names if str(name)))
        super().add_row(Padding(text, (0, 0, 0, 2)))


def _help_style_set() -> None:
    """Give Typer's help pages the weights of resembl's own output.

    Typer paints options cyan and green, metavars yellow and required marks
    red. A color in resembl is a state, so help uses bold, plain and gray.
    """
    from typer import rich_utils

    for name in (
        "STYLE_OPTION",
        "STYLE_SWITCH",
        "STYLE_NEGATIVE_OPTION",
        "STYLE_NEGATIVE_SWITCH",
        "STYLE_COMMANDS_TABLE_FIRST_COLUMN",
        "STYLE_REQUIRED_SHORT",
    ):
        setattr(rich_utils, name, "bold")
    for name in ("STYLE_TYPES", "STYLE_OPTION_ENVVAR", "STYLE_REQUIRED_LONG"):
        setattr(rich_utils, name, "dim")
    # The answer "no" is no failure.
    setattr(rich_utils, "STYLE_ABORTED", "none")  # noqa: B010
    setattr(rich_utils, "STYLE_USAGE", "none")  # noqa: B010
    setattr(rich_utils, "STYLE_HELPTEXT", "none")  # noqa: B010

    kinds = {"<bool>": "", "<str>": "", "<list[str]>": "", "<int>": "<n>", "<float>": "<n>"}
    paint = rich_utils.types_highlighter

    def _kind(value: Text) -> Text:
        """Name what an option takes: nothing for a flag, ``<n>`` for a number."""
        value.plain = kinds.get(value.plain, value.plain)
        return paint(value)

    setattr(rich_utils, "types_highlighter", _kind)  # noqa: B010
    setattr(rich_utils, "Table", _HelpTable)  # noqa: B010


_help_style_set()

#: The groups of the command list, in the order the help prints them.
_COMMAND_GROUPS: dict[str, tuple[str, ...]] = {
    "Search": ("find", "find-batch", "search", "compare", "serve"),
    "Snippets": ("add", "list", "show", "rm", "version", "name", "tag", "collection"),
    "Import and export": ("import", "merge", "export", "export-yara"),
    "Database": ("stats", "verify", "reindex", "clean", "backup", "verify-backup", "restore"),
    "Settings": ("config", "schema"),
}


class _CommandGroups(TyperGroup):
    """The root command, listing its commands under :data:`_COMMAND_GROUPS`."""

    def make_context(self, *args: Any, **extra: Any) -> Any:
        """Break the usage line of a terminal that is narrower than Click's 50 columns."""
        if console.width < 52:
            extra.setdefault("terminal_width", console.width - 2)
        return super().make_context(*args, **extra)

    def list_commands(self, ctx: Any) -> list[str]:
        """Return the grouped commands in their order, then any other."""
        known = super().list_commands(ctx)
        grouped = [name for names in _COMMAND_GROUPS.values() for name in names if name in known]
        return grouped + [name for name in known if name not in grouped]

    def get_command(self, ctx: Any, cmd_name: str) -> Any:
        """Return the command with the title of its group."""
        command = super().get_command(ctx, cmd_name)
        for title, names in _COMMAND_GROUPS.items():
            if command is not None and cmd_name in names:
                setattr(command, "rich_help_panel", title)  # noqa: B010
        return command


_HELP_OPTIONS = {"help_option_names": ["-h", "--help"]}

app = typer.Typer(
    cls=_CommandGroups,
    help="Store assembly code snippets and find similar ones.",
    add_completion=False,
    rich_markup_mode="rich",
    context_settings=_HELP_OPTIONS,
)
config_app = typer.Typer(
    help="Read and change the settings.", rich_markup_mode="rich", context_settings=_HELP_OPTIONS
)
name_app = typer.Typer(
    help="Add and remove snippet names.", rich_markup_mode="rich", context_settings=_HELP_OPTIONS
)
tag_app = typer.Typer(
    help="Add and remove snippet tags.", rich_markup_mode="rich", context_settings=_HELP_OPTIONS
)
collection_app = typer.Typer(
    help="Group snippets in collections.", rich_markup_mode="rich", context_settings=_HELP_OPTIONS
)
app.add_typer(config_app, name="config")
app.add_typer(name_app, name="name")
app.add_typer(tag_app, name="tag")
app.add_typer(collection_app, name="collection")


class State:
    """Shared state for all commands."""

    session: Session
    quiet: bool = False
    format: str = "table"
    tz: tzinfo | None = None

    def __init__(self) -> None:
        # Config defaults until the CLI callback loads the user's file;
        # helpers that read ``config`` (e.g. ``_find_via_server``) then
        # also work when called directly without the callback having run.
        self.config = ResemblConfig()


state = State()

#: The session the main callback opened, tracked so it can be released.
#: Registering ``state.session.close`` itself as the exit hook left one
#: atexit entry per CLI invocation, and every entry holds a strong reference
#: to its own session: a process that embeds the CLI (a test harness driving
#: ``CliRunner``, a long-lived wrapper script) grew an unbounded registry and
#: kept every one of those sessions alive, each holding a checked-out
#: connection, so repeated invocations drained the engine's pool.  A
#: module-level function is a single stable callable, so it registers once
#: for the process and covers every session it is asked to close.
#: Mutable lazy singleton, not a constant: pylint's const-rgx would have it
#: UPPER_CASE because the initializer is a literal.
_active_session: Session | None = None  # pylint: disable=invalid-name
#: Serializes claim-and-close on :data:`_active_session`: the callback, a
#: ``restore`` rebind, and the atexit hook can race in an embedding process
#: (a test harness driving ``CliRunner`` from threads), and the old
#: check-then-close let two closers both pass the ``is not None`` check and
#: close one session twice -- while a closer that ran between a rebind's
#: ``_close_active_session()`` and its assignment could null the *new*
#: session without closing it, leaking its pooled connection.  Claim under
#: the lock, close outside it: only the claimant sees the session, so the
#: close runs exactly once and never blocks a concurrent rebind.
_active_session_lock = threading.Lock()


def _close_active_session() -> None:
    """Close the session the main callback opened, if one is open."""
    global _active_session
    with _active_session_lock:
        session = _active_session
        _active_session = None
    if session is not None:
        session.close()


def _bind_active_session(session: Session) -> None:
    """Publish *session* as the tracked active session, atomically.

    The rebind sites assigned :data:`_active_session` outside
    :data:`_active_session_lock`, leaving two windows the lock was added
    to close still open: a closer running between a rebind's
    ``_close_active_session()`` and its assignment saw ``None`` and
    returned, then the assignment published a session no closer had
    claimed -- and a closer running just after the assignment claimed
    and closed the just-published session while ``state.session`` still
    referenced it for the command about to run.  Publishing under the
    same lock makes claim-and-publish one critical section: a closer
    either runs strictly before (sees the old session or ``None``) or
    strictly after (the rebind is complete; closing then is an exit-time
    close, never a mid-command one, because the rebind caller holds no
    lock across the command).
    """
    global _active_session
    with _active_session_lock:
        _active_session = session


def _release_database() -> None:
    """Close the active session and the database's connections when the process ends."""
    _close_active_session()
    dispose_engine()


atexit.register(_release_database)

#: Next step shown whenever a listing comes back empty.  An empty result
#: printed nothing at all, or a bare "No snippets found.", which reads as a
#: finished answer: the user has no way to tell an empty database from a
#: wrong query, and no command to try next.  Kept to one terminal line.
_NO_SNIPPETS_HINT = "Add one with 'resembl add <name> <code>'."


def _package_version() -> str:
    """Return the installed distribution version, or ``unknown``."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("resembl")
    except PackageNotFoundError:  # running from a source tree without metadata
        return "unknown"


def _echo(message: object, **kwargs: Any) -> None:
    """Print a message unless ``--quiet`` is set."""
    if not state.quiet:
        console.print(message, **kwargs)


#: What would end a log line or act on a terminal, as its escape: control characters but the
#: tab, and the Unicode line and paragraph separators.
_LOG_ESCAPES = {
    code: repr(chr(code))[1:-1]
    for code in (*range(9), *range(10, 32), *range(127, 160), 0x2028, 0x2029)
}


class _LogFormatter(logging.Formatter):
    """A log record as one line; a message cannot start a second one that reads as its own record.

    Messages carry text of others: names, paths, what SQLite says about a damaged backup.
    A traceback still follows on its own lines.
    """

    def formatMessage(self, record: logging.LogRecord) -> str:  # noqa: N802
        """Return the line with every control character of the message written as an escape."""
        record.message = record.message.translate(_LOG_ESCAPES)
        return super().formatMessage(record)


class _TerminalFormatter(logging.Formatter):
    """A log record as the CLI's own messages look; the time and logger go to files."""

    _LABELS: ClassVar[dict[int, tuple[str, str]]] = {
        logging.WARNING: ("Warning:", "yellow"),
        logging.ERROR: ("Error:", "red"),
    }

    def format(self, record: logging.LogRecord) -> str:
        """Return ``Warning: message``, the label in its color on a color terminal."""
        message = record.getMessage().translate(_LOG_ESCAPES)
        label, style = self._LABELS.get(record.levelno, ("", ""))
        if not label:
            return message
        with err_console.capture() as painted:
            err_console.print(Text(label, style=style), end="")
        return f"{painted.get()} {message}"


def _log_has_reader(command: str | None, level: int) -> bool:
    """Return whether log records go to a person: a terminal without -v that runs no server."""
    return sys.stderr.isatty() and level > logging.DEBUG and command != "serve"


def _log_is_plain() -> bool:
    """Return whether log records print as the CLI's own messages (a terminal without -v)."""
    return any(
        isinstance(handler.formatter, _TerminalFormatter)
        for handler in logging.getLogger().handlers
    )


def _error_print(message: str) -> None:
    """Print one ``Error:`` line to stderr (display-safe).

    The plain-text counterpart of ``_fail``/``_emit_kept_error``: callers
    that already raised ``typer.Exit`` themselves print here directly,
    bypassing the JSON envelope ``_fail`` writes.
    """
    err_console.print(f"[red]Error:[/red] {_display(message)}")


def _display(text: str) -> str:
    """Return *text* safe to embed in a rich-markup string.

    Drops terminal controls (see :func:`terminal_text_clean`) and escapes rich's
    bracket markup, so a stored name like ``[bold]`` reaches the terminal as
    literal text instead of restyling the output it ships in.
    """
    return _markup_escape(terminal_text_clean(text))


def _zone_get(name: str | None) -> tzinfo | None:
    """Return the IANA zone *name* resolves to, or ``None`` for the local zone.

    ``None`` keeps :func:`_format_created_at` on the host's zone.  A fixed
    offset (``+02:00``) is refused rather than accepted: it names one instant
    of the year, so every date after a DST transition would render at the
    wrong wall clock.  Raises :class:`ValueError` naming the input.
    """
    if name is None:
        return None
    # ASCII-only: ``isalpha`` is True for a Greek or CJK first letter, but
    # an IANA name starts with an ASCII letter (zone files are ASCII); a
    # non-ASCII initial is a fixed-offset-shaped or unknown name either way.
    if name.startswith(("+", "-", "UTC+", "UTC-")) or not (
        name[:1].isascii() and name[:1].isalpha()
    ):
        raise ValueError(
            f"{name!r} is a fixed offset, not a zone name; pass an IANA zone such as "
            "'Europe/Warsaw', whose offset follows daylight saving"
        )
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"{name!r} is not a known IANA time zone") from exc


def _format_created_at(value: object, fmt: str, tz: tzinfo | None = None) -> str:
    """Render a stored ``created_at`` string in the viewer's local zone.

    Stored values are aware-UTC ISO 8601 strings (see ``Collection.created_at``);
    they are converted to *tz* (the ``--tz`` zone, else the system's local
    zone) before formatting so table output matches the viewer's wall clock.
    Naive legacy values are interpreted as UTC; unparseable values are shown
    verbatim, and a NULL column (a database written without one) has no instant
    to show and renders as an empty cell.  Structured (JSON/CSV) output keeps
    the raw stored string.
    """
    if not isinstance(value, str):
        return ""
    # Only a full instant renders converted; a date-only or week-date
    # string is not an instant, so converting it would fabricate a
    # midnight-UTC moment and show the wrong calendar day in most zones.
    # Show such values verbatim, exactly like unparseable ones.
    moment = parse_instant(value)
    if moment is None:
        return value
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(tz).strftime(fmt)


#: Leading characters spreadsheet applications interpret as formulas when a
#: CSV cell is opened (= starts a formula, +/-/@ insert one, tab/CR continue
#: one).  Snippet names and tags are arbitrary text from merge sources, so
#: exported cells must be neutralized before they reach such an application.
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

#: Record terminator every CSV writer uses.  ``csv`` defaults to ``"\r\n"``,
#: but the writers here target ``sys.stdout``, which is a text stream with
#: ``newline=None`` and therefore rewrites every ``"\n"`` to ``os.linesep``.
#: On Windows that turns the default terminator into ``"\r\r\n"``, and a
#: spreadsheet or ``csv.reader`` reads the stray ``\r`` as a field.  ``"\n"``
#: is what every other renderer here emits and is byte-identical on all
#: platforms.
_CSV_LINETERMINATOR = "\n"


def _csv_safe(value: object) -> object:
    """Return *value* made safe for one CSV cell.

    A string whose first character would make a spreadsheet application
    evaluate the cell as a formula gets a text-forcing apostrophe prefix
    (the standard mitigation; the apostrophe is not part of the value's
    meaning).  Non-strings and safe strings pass through unchanged.
    Whitespace and invisible characters before the trigger are stripped
    for the check, because spreadsheets ignore them when parsing a
    formula, so ``" =1+1"`` is as live as ``"=1+1"``.  The two classes
    are stripped in a loop, as ``name_normalize`` does: they can sit on
    either side of each other (``"\ufeff =1+1"``), so a single
    ``lstrip().lstrip(BOM)`` leaves the space that followed the BOM and
    the formula evades the check.
    """
    if not isinstance(value, str):
        return value
    if value.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + value
    stripped = value
    while True:
        # Stripped invisible set: the BOM and the zero-width space/joiner
        # pair is not the whole class.  U+2060 (WORD JOINER), U+00AD (SOFT
        # HYPHEN, rendered invisible at a non-break), U+180E (MONGOLIAN VOWEL
        # SEPARATOR, formerly a space) and the other format characters a
        # spreadsheet skips when it lands on a formula trigger all sit in
        # front of "=1+1" exactly like U+200B does, so leaving one of them
        # out of the lstrip set leaves the same evasion open through a
        # different code point.
        next_stripped = stripped.strip().lstrip(
            "\ufeff\u200b\u200c\u200d\u2060\u00ad\u180e\u061c\u202a"
            "\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
        )
        if next_stripped == stripped:
            break
        stripped = next_stripped
    if stripped.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + value
    return value


def _csv_safe_tree(value: object) -> object:
    """Return *value* with every string inside it made safe for a CSV cell.

    :func:`_csv_safe` only sees a cell that is already a string, so the
    guard is reapplied down through the nested lists and dicts a per-query
    payload carries (find-batch's ``matches``), where an untrusted name
    would otherwise reach a spreadsheet as a formula.
    """
    if isinstance(value, dict):
        return {k: _csv_safe_tree(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_csv_safe_tree(v) for v in value]
    return _csv_safe(value)


def _duration_fields_pinned(data: object) -> bool:
    """Whether *data* carries a duration figure read under a pinned clock.

    ``RESEMBL_NOW`` pins every duration to 0.0; the text rows name the
    pin beside the figure (:func:`_time_elapsed_row`), but a JSON/CSV
    reader sees only the field, where ``0.0`` reads as an instant pass
    against any budget.  Naming the pin in the document itself keeps a
    field-only reader from mistaking a pinned figure for a measurement.
    """
    if not clock_pinned():
        return False
    if isinstance(data, dict):
        return any(
            k in data
            for k in ("time_elapsed", "avg_time_per_snippet", "latency_ms", "uptime_seconds")
        )
    if isinstance(data, list):
        return any(isinstance(row, dict) and _duration_fields_pinned(row) for row in data)
    return False


#: Work-count fields naming how many items a figure covered.  An average
#: over zero items (``avg_time_per_item``'s ``None`` refusal) decides
#: nothing; a reader comparing only the average cannot tell it from a
#: measured instant pass, so the count rides beside it wherever shipped.
#: ``num_files`` (import) is the denominator the average was computed over
#: (files presented, not rows added), so a pure re-import (``num_imported``
#: 0) keeps its measured per-file average instead of being nulled as
#: no-work; ``num_exported``/``num_reindexed`` are their own denominators.
_WORK_COUNT_FIELDS = (
    ("avg_time_per_snippet", ("num_exported", "num_reindexed", "num_files")),
    ("avg_jaccard_similarity", ("similarity_sampled",)),
)


def _usable_duration(value: object) -> bool:
    """Return whether *value* is a finite, non-negative duration reading.

    A pinned clock makes every duration 0.0 by construction, and a
    poisoned clock can ship a negative/NaN/``inf`` elapsed: both read as
    an instant (or absurd) verdict beside a genuine measurement.  ``bool``
    is never a duration.  ``-0.0`` is unusable too: it passes ``>= 0``
    but renders as ``-0.0``/``-0.0000s``, a signed fastest verdict.
    Callers null the figure instead of shipping it.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value) and value >= 0 and math.copysign(1.0, value) > 0
    except OverflowError, TypeError, ValueError:
        return False


#: Sentinel distinguishing a missing work-count field from a present
#: invalid one (``None``/``bool``/``str``/negative): a missing count kept
#: the historical keep-the-average behaviour, a present invalid count
#: must null it -- ``covered == 0`` alone let ``-5``/``True``/``"5"`` pass
#: as a covered run and ship the average over an impossible unit count.
_COUNT_MISSING = object()


def _usable_count(value: object) -> bool:
    """Return whether *value* is a genuine item count (int >= 0, never bool)."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _usable_similarity(value: object) -> bool:
    """Return whether *value* is a genuine similarity figure in [0, 1].

    ``avg_jaccard_similarity`` is a mean of per-pair ratios in [0, 1];
    a NaN/``inf``/out-of-range/``bool``/non-numeric reading is a poisoned
    figure, not a verdict.  ``None`` (no pairs) is handled by callers,
    which keep it as ``None`` rather than re-deriving it here.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value) and 0.0 <= value <= 1.0
    except OverflowError, TypeError, ValueError:
        return False


def _verdictless_averages(data: object) -> object:
    """Return *data* with no-verdict figures replaced by ``None``.

    A per-item average over zero items, and a similarity average over
    fewer than two sampled rows, carry no figure: shipping 0.0 / 1.0
    there passes an unchanged or empty build as the fastest (or most
    similar) verdict.  An *unusable* ``time_elapsed`` (a negative/NaN/
    ``inf`` reading from a poisoned clock) likewise decides nothing —
    null it (and the averages derived from it) rather than shipping an
    absurd verdict beside a genuine one.  A pinned clock's 0.0 stays
    numeric (benchmark readers and the ``clock`` field already name
    that mode), but an average that is itself unusable is still nulled.
    The same refusal covers ``latency_ms``/``uptime_seconds``, a present
    work count that is not a genuine count, and a similarity figure
    outside [0, 1] (or non-finite): each ships ``None``, never a figure
    a budget could pass or fail on.  A pinned clock extends the refusal
    to the durations themselves: ``time_elapsed``/``latency_ms``/
    ``uptime_seconds``/``avg_time_per_snippet`` read 0.0 by construction
    under ``RESEMBL_NOW``, and the ``clock`` field :func:`_echo_format`
    adds names only a dict/list row it recurses into -- a field-only
    reader (or one reading through another serializer) would still pass
    0.0 against any budget, so the figures themselves ship ``None``.
    A present genuine reading under an *unpinned* clock is untouched.
    The guard reapplies through nested lists and dicts (a per-query
    payload inside a batch document, ``{"results": [{...}]}``): a
    poisoned figure nested one level down shipped beside the nulled
    top-level ones, so a reader of the nested row passed it.
    Copy-on-write: the caller's dict is never mutated.
    """
    if isinstance(data, dict):
        out = {k: _verdictless_averages(v) for k, v in data.items()}
        # Pinned clock: every duration is 0.0 by construction (see the
        # docstring).  Null the figures themselves, not only averages
        # derived from them, so no serializer of this tree can pass a
        # pinned 0.0 as an instant verdict; ``_echo_format`` still names
        # the pin beside the nulled fields.  ``clock_pinned()`` raises on
        # an unparseable pin exactly as every other read path does.
        if clock_pinned():
            for _field in ("time_elapsed", "latency_ms", "uptime_seconds", "avg_time_per_snippet"):
                if _field in out:
                    out[_field] = None
        elapsed_unusable = "time_elapsed" in out and not _usable_duration(out.get("time_elapsed"))
        if elapsed_unusable:
            out["time_elapsed"] = None
        # ``latency_ms`` (health payloads echoed through this path) is a
        # duration verdict like ``time_elapsed``: an unusable reading
        # decides nothing and must not ship as a figure -- ``-1.0`` read
        # as the fastest probe, ``inf``/``nan`` only "refused" later by
        # raising in the JSON writer instead of carrying no figure.
        if "latency_ms" in out and not _usable_duration(out.get("latency_ms")):
            out["latency_ms"] = None
        if "uptime_seconds" in out and not _usable_duration(out.get("uptime_seconds")):
            out["uptime_seconds"] = None
        # A whole-run elapsed beside its covered count decides nothing
        # on a zero/invalid count even when no average field rides
        # along (an error-shaped partial row), exactly as the
        # covered average below: the producers ship ``None`` for both.
        if "time_elapsed" in out:
            _elapsed_covered = next(
                (out[c] for c in ("num_exported", "num_reindexed", "num_files") if c in out),
                _COUNT_MISSING,
            )
            if _elapsed_covered is not _COUNT_MISSING and (
                not _usable_count(_elapsed_covered) or _elapsed_covered == 0
            ):
                out["time_elapsed"] = None
        for field, counts in _WORK_COUNT_FIELDS:
            if field not in out:
                continue
            if field == "avg_time_per_snippet":
                # Count field names differ per command; any known count
                # present decides.  ``num_snippets`` on stats is a corpus
                # size, not an exported count, so it is not consulted.
                # A present-but-invalid count (negative, bool, str, None,
                # float) is not a covered run: ``covered == 0`` alone let
                # those ship the average over an impossible unit count.
                covered = next((out[c] for c in counts if c in out), _COUNT_MISSING)
                covered_invalid = covered is not _COUNT_MISSING and not _usable_count(covered)
                if covered_invalid or (covered is not _COUNT_MISSING and covered == 0):
                    # The average covers no work, and a whole-run
                    # ``time_elapsed`` beside its covered count does
                    # not either: the producers ship ``None`` for both
                    # on a zero count, so the serializer must too, or a
                    # measured elapsed over zero units reads as a fast
                    # whole-run verdict beside the nulled average.
                    out[field] = None
                    if "time_elapsed" in out:
                        out["time_elapsed"] = None
                elif elapsed_unusable or not _usable_duration(out.get(field)):
                    out[field] = None
            elif field == "avg_jaccard_similarity":
                # No pairs to average (fewer than 2 sampled rows, or a
                # count that cannot name a row count at all) and a
                # poisoned figure both decide nothing: ``"x" < 2`` raised
                # ``TypeError`` instead of nulling, and NaN/``inf`` shipped
                # until the JSON writer raised on them.  A missing count
                # field keeps the historical default of 2 (covered).
                sampled = out.get("similarity_sampled", 2)
                if not _usable_count(sampled) or (
                    isinstance(sampled, int)
                    and (
                        sampled < 2
                        or (out.get(field) is not None and not _usable_similarity(out.get(field)))
                    )
                ):
                    out[field] = None
        return out
    if isinstance(data, list):
        return [_verdictless_averages(row) for row in data]
    return data


def _echo_format(data: object) -> None:
    """Print data in the requested format (JSON/CSV) unless ``--quiet``."""
    if state.quiet:
        return
    # A zero-item average (or a <2-row similarity average) decides
    # nothing: withhold the figure as ``None`` rather than shipping the
    # division guard's 0.0 / the empty-pair guard's 1.0 as a verdict.
    data = _verdictless_averages(data)
    # A pinned clock makes every duration 0.0 by construction, not a
    # measurement: name it in the document so a field-only reader does
    # not pass 0.0 as the fastest verdict (the text rows already do).
    # Dicts gain one ``clock`` field; lists gain it per duration row.
    if _duration_fields_pinned(data):
        if isinstance(data, dict) and "clock" not in data:
            data = {**data, "clock": "pinned (durations read 0.0)"}
        elif isinstance(data, list):
            data = [
                (
                    {**row, "clock": "pinned (durations read 0.0)"}
                    if isinstance(row, dict) and "clock" not in row and _duration_fields_pinned(row)
                    else row
                )
                for row in data
            ]
    if state.format == "csv":
        if isinstance(data, dict) and "matches" in data:
            data = data["matches"]
        if isinstance(data, list) and not data:
            # An empty result set has no columns to name: CSV's "no rows" is
            # no output, not a JSON array smuggled into a CSV stream.
            return
        # One writer for both shapes: a list of row dicts keeps its keys, a
        # single dict becomes one row.  ``fieldnames`` is collected from the
        # rows rather than read off the first one, because rows may carry
        # heterogeneous keys (e.g. one failed query in a server-side
        # find-batch gains an "error" column) and DictWriter raises on a row
        # the first-row-only header does not name.
        rows: list[dict]
        fieldnames: list[str]
        if isinstance(data, list) and isinstance(data[0], dict):
            for row in data:
                if isinstance(row.get("names"), list):
                    row["names"] = ", ".join(row["names"])
                # A per-query payload (find-batch) keeps its nested match
                # list in one cell.  ``csv`` would stringify that with
                # ``str()``, writing Python's single-quoted repr into the
                # cell; JSON is the same value the json format emits and
                # both are read back.  The strings inside it still go
                # through the formula guard, so a name smuggled into a
                # nested payload is neutralized like a top-level one.
                for key, value in row.items():
                    if key != "names" and isinstance(value, (list, dict)):
                        row[key] = json.dumps(_csv_safe_tree(value))
            rows = data
            fieldnames = list(dict.fromkeys(k for row in rows for k in row))
        elif isinstance(data, dict):
            rows = [{k: ", ".join(v) if isinstance(v, list) else v for k, v in data.items()}]
            fieldnames = list(rows[0])
        else:
            console.print(json.dumps(data, indent=2), markup=False)
            return
        writer = csv.DictWriter(
            sys.stdout, fieldnames=fieldnames, lineterminator=_CSV_LINETERMINATOR
        )
        writer.writeheader()
        writer.writerows({k: _csv_safe(v) for k, v in row.items()} for row in rows)
    else:
        # Reached only for "json": every caller guards on
        # `format in ("json", "csv")`. A list is a collection document.
        sys.stdout.write(_json_text(data) + "\n")


def _time_elapsed_row(result: dict) -> tuple[str, str]:
    """Return the ``Time elapsed`` row, naming a pinned clock beside it.

    ``RESEMBL_NOW`` pins every duration to 0.0 (see ``resembl.clock``);
    printing that beside ``Avg per snippet`` with no label reads as an
    instant pass against any budget, so the pin is named wherever the
    figure is printed.  JSON/CSV output (``_echo_format``) carries the
    raw figure unchanged: parsers read fields, not prose.  An unusable
    reading (negative/NaN/``inf`` from a poisoned clock) carries no
    figure here either: ``f"{float('inf'):.4f}s"`` is ``"infs"``, a
    verdict-shaped token beside a genuine measurement, where the JSON
    path nulls the same reading (:func:`_verdictless_averages`).
    A ``None`` reading (a no-work run -- see ``core.db_reindex`` on an
    empty store) is unusable here too: ``0.0000s`` for a run that did
    nothing reads as an instant pass, and ``None`` must not crash the
    ``:.4f`` format on its way there.  A covered count naming zero
    work (``num_exported``/``num_reindexed``/``num_files``) certifies
    the run did nothing beside the figure, so the elapsed carries no
    figure either -- the producers ship ``None`` for both there, and
    ``0.0030s`` beside ``Snippets exported: 0`` read as a fast run of
    nothing.  A missing count keeps any genuine reading exact.
    """
    if not _usable_duration(result["time_elapsed"]):
        return ("Time elapsed", "")
    for _count_field in ("num_exported", "num_reindexed", "num_files"):
        if _count_field in result:
            _covered = result[_count_field]
            if not _usable_count(_covered) or _covered == 0:
                return ("Time elapsed", "")
            break
    if clock_pinned():
        return ("Time elapsed", f"not measured ({CLOCK_ENV_VAR} is set)")
    return ("Time elapsed", _duration(result["time_elapsed"]))


def _avg_per_item_row(result: dict, label: str = "Average per snippet") -> tuple[str, str]:
    """Return the per-item average row, naming a pinned clock beside it.

    The average derives from the elapsed time, so under a pin it reads
    0.0000ms by construction — the same instant-pass verdict the elapsed
    row labels.  Naming the pin here too keeps the pair from disagreeing:
    one row labelled decides nothing, the row under it reading as a
    measurement.  Under a pin both rows carry no figure at all, so a
    text-table reader cannot pass 0.0 as the fastest verdict.
    JSON/CSV output carries the raw figure unchanged, except
    a ``None`` average (no items processed, or an unusable reading)
    carries no figure at all rather than 0.0.
    The same no-verdict refusal as :func:`_verdictless_averages`
    applies here, where the text rows are built from the raw result:
    an average derived from an unusable ``time_elapsed``, or over a
    present work count of zero (the division guard's 0.0), carries no
    figure -- shipping ``0.0000ms`` there passed a poisoned or
    no-work run as the fastest verdict beside the JSON path's ``None``.
    A missing count keeps the historical covered default, as there.
    """
    average = result["avg_time_per_snippet"]
    if average is None:
        return (label, "")
    if not _usable_duration(average):
        return (label, "")
    if "time_elapsed" in result and not _usable_duration(result["time_elapsed"]):
        return (label, "")
    for _count_field in ("num_exported", "num_reindexed", "num_files"):
        if _count_field in result:
            _covered = result[_count_field]
            if not _usable_count(_covered) or _covered == 0:
                return (label, "")
            break
    # A finite average above ~1.8e305 s overflows the seconds-to-
    # milliseconds conversion to ``inf`` (``"infms"``), and a NaN/negative
    # average formats as a verdict-shaped token: both are unusable
    # readings, like the average guard in :func:`_verdictless_averages`,
    # and carry no figure here.  A huge-int average raises OverflowError
    # on the float conversion inside ``_usable_duration``'s check too, so
    # it lands here instead of crashing the table.
    try:
        millis = average * 1000
    except OverflowError, TypeError, ValueError:
        return (label, "")
    if not _usable_duration(millis):
        return (label, "")
    if clock_pinned():
        return (label, f"not measured ({CLOCK_ENV_VAR} is set)")
    return (label, _duration(average))


class _PlainTable(Table):
    """A table of plain columns, on a terminal with one rule under its head."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(
            box=None,
            show_edge=False,
            pad_edge=False,
            padding=(0, 2, 0, 0),
            header_style="dim",
            border_style="dim",
            **kwargs,
        )

    def __rich_console__(self, console: Console, options: ConsoleOptions) -> RenderResult:
        """Yield the rendered lines without their trailing spaces."""
        if self.show_header and console.is_terminal:
            # The box has one blank between two columns, so the padding gives one.
            self.box = box.SIMPLE_HEAD
            self.padding = (0, 1, 0, 0)
        rendered = cast("Iterable[Segment]", super().__rich_console__(console, options))
        for line in Segment.split_lines(rendered):
            while line and not line[-1].text.strip():
                line.pop()
            if line:
                line[-1] = Segment(line[-1].text.rstrip(), line[-1].style)
            yield from line
            yield Segment.line()


def _duration(seconds: float) -> str:
    """Return *seconds* in one spelling: ``0.6 ms``, ``7 ms``, ``2.2 s``, ``2 min 5 s``."""
    millis = seconds * 1000
    if millis < 0.001:
        return "under 0.001 ms"
    if millis < 0.95:
        return f"{millis:.1g} ms"
    if millis < 999.5:
        return f"{millis:.0f} ms"
    if seconds < 59.95:
        return f"{seconds:.1f} s"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes:,} min {rest} s"


def _counted(count: int, noun: str) -> str:
    """Return *count* with its noun: ``1 snippet``, ``1,391 snippets``, ``2 matches``."""
    if count == 1:
        return f"1 {noun}"
    return f"{count:,} {noun}{'es' if noun.endswith('ch') else 's'}"


def _code_lines(code: str) -> list[str]:
    """Return the lines of *code* to print.

    Code given on one line (``push ebp; mov ebp, esp``) is stored with the
    blank after each ``;``, which would set every line but the first apart.
    """
    first, *rest = code.splitlines() or [""]
    if first[:1].strip() and all(line[:1] == " " and line[1:2].strip() for line in rest):
        rest = [line[1:] for line in rest]
    return [first, *rest]


def _snippet_label(checksum: str, names: Sequence[str]) -> str:
    """Return a snippet as a message names it: ``snippet 8337da238231 (_memset)``."""
    name = f" ({_display(names[0])})" if names else ""
    return f"snippet [bold]{checksum[:12]}[/bold]{name}"


def _short_path(path: str) -> str:
    """Return *path* below the current directory when it is there, else unchanged."""
    try:
        relative = os.path.relpath(path)
    except ValueError:
        return path  # another drive
    return path if relative.startswith("..") else relative


def _echo_kv_table(rows: Iterable[tuple[str, str]]) -> None:
    """Render ``(key, value)`` rows as the shared two-column result table.

    The summary tables of the report commands (add/import/export/stats/...)
    differ only in their rows; routing them through here keeps the geometry
    identical by construction.  A row without a value is left out.
    """
    table = _PlainTable(show_header=False)
    table.add_column("Key", style="dim", no_wrap=True)
    table.add_column("Value", overflow="fold")
    for key, value in rows:
        if value:
            table.add_row(key, value)
    _echo(table)


def _snippet_table(
    rows: Iterable[tuple[str, Sequence[str]]],
    start: int = 1,
    total: int = 0,
    show_header: bool = True,
) -> Table:
    """Render ``(checksum, names)`` rows as the shared three-column listing.

    The ``list`` and ``search`` tables (and each streamed ``list`` batch)
    differ only in their row source; routing them through here keeps the
    geometry identical by construction.  *start* numbers the first row, and
    *total*, the last number of all batches, sets the width of that column.
    """
    table = _PlainTable(show_header=show_header)
    table.add_column("#", style="dim", justify="right", min_width=len(f"{total:,}"), no_wrap=True)
    table.add_column("Checksum", no_wrap=True)
    table.add_column("Names", overflow="fold")
    for i, (checksum, names) in enumerate(rows, start):
        table.add_row(f"{i:,}", checksum[:12], ", ".join(_display(n) for n in names))
    return table


def _json_text(data: object) -> str:
    """Serialize one JSON document. A list becomes ``items`` and ``total``.

    ``allow_nan=False``: JSON cannot represent ``Infinity``/``NaN``, so a
    non-finite figure (a poisoned ``time_elapsed``/score) raises instead
    of emitting a non-standard token a strict parser rejects — or, worse,
    one a lenient reader accepts as a verdict.  Callers guard their
    figures to finite values; this refuses whatever slips through.
    """
    if isinstance(data, list):
        data = {"items": data, "total": len(data)}
    if sys.stdout.isatty():
        return json.dumps(data, indent=2, allow_nan=False)
    return json.dumps(data, separators=(",", ":"), allow_nan=False)


def _write_json_stream(items: Iterator[dict]) -> None:
    """Write *items* as one ``{"items", "total"}`` document.

    Shared by ``list`` and ``collection show``. Rows are written as they
    arrive so the whole set is not built in memory first. ``total`` is the
    count of rows actually written.
    """
    sys.stdout.write('{"items":[')
    total = 0
    for item in items:
        if total:
            sys.stdout.write(",")
        total += 1
        sys.stdout.write(json.dumps(item, separators=(",", ":"), allow_nan=False))
    sys.stdout.write(f'],"total":{total}}}\n')


def _build_progress_printer() -> Callable[[int, int], None]:
    """Return a progress callback for long index builds (table mode).

    Prints one line per 100k snippets processed so a multi-minute build on a
    large database reports progress instead of appearing hung.  Returns a
    no-op when the dataset is too small for that granularity to matter.
    """

    last_marker = 0

    def _report(done: int, total: int) -> None:
        nonlocal last_marker
        if total >= 100_000 and done - last_marker >= 100_000:
            last_marker = done
            _echo(f"[dim]  indexed {done:,} of {total:,} snippets[/dim]")

    return _report


def _session_db_url(session: Session) -> str:
    """Return the session bind's URL exactly as clients address it.

    ``str(URL)`` masks the password (``user:***@host``), so hashing that
    string for the port-file name diverges from the raw ``DATABASE_URL``
    the standalone ``resembl-find`` client hashes: with credentials in the
    URL, the server would advertise under one digest while every thin
    client looked under another, and warm finds would silently fall back to
    cold process startups. SQLAlchemy can also URL-encode Windows paths when
    rendering them. Preserve the configured spelling when it names this bind;
    render an externally supplied session's URL unmasked otherwise.
    """
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import ArgumentError

    url = cast("Engine", session.get_bind()).url
    configured = db_url_get()
    try:
        if make_url(configured) == url:
            return configured
    except ArgumentError:
        # An externally supplied session need not use the environment's URL.
        pass
    return url.render_as_string(hide_password=False)


def _server_request(
    path: str,
    body: dict,
    timeout: float,
    opener: Any | None = None,
) -> dict | None:
    """Send one JSON request to the running ``serve`` process.

    Returns the decoded payload, or ``None`` when no server is reachable
    (the caller falls back to the in-process path).  A timeout means the
    server is alive but slow (e.g. busy serving a large find-batch) — its
    port file is kept; only a dead server's stale file is removed, since
    deleting it would orphan a healthy server.
    """
    import urllib.error
    import urllib.request

    db_url = _session_db_url(state.session)
    port_file = server_port_path(db_url, cache_dir_get())
    try:
        with open(port_file, encoding="utf-8") as f:
            port = server_port_parse(f.read())
    except OSError:
        return None
    if port is None:
        return None

    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        # A batch passes its own opener so the chunk loop builds the handler
        # chain once, not once per chunk; the default is the shared loopback
        # opener (see ``find_client._loopback_opener_get``).
        active_opener = opener if opener is not None else _loopback_opener_get()
        with active_opener.open(request, timeout=timeout) as response:
            payload = json.loads(_read_bounded_response(response).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # A 4xx/5xx answer is a decision, not an outage: the server is
        # healthy and deliberately refused this request.  Fall back to the
        # in-process path, which validates the same parameters and reports
        # the same errors on the caller's terms.  Log the refusal: falling
        # back silently hides a server-side 500 from the operator.
        logger.warning(
            "Server request to %s failed with HTTP %s; falling back to the in-process path.",
            path,
            getattr(exc, "code", "?"),
        )
        return None
    except (urllib.error.URLError, OSError, ValueError, RecursionError) as exc:
        # Only a verifiably dead server (connection refused: nothing is
        # listening on the advertised port) loses its port file.  Resets,
        # read timeouts, and malformed responses all occur against a
        # *healthy* server under load (connection churn surfaces as RST);
        # removing the advertisement there would orphan the warm process
        # for every other find client until it restarts.
        logger.debug(
            "Server request to %s failed (%s); falling back to the in-process path.",
            path,
            exc,
        )
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        if isinstance(reason, ConnectionRefusedError):
            # Retire the stale advertisement only while it still names the
            # dead *port* this request failed on; between reading the file
            # and the refused connect, another ``serve`` may have bound and
            # rewritten it.  Same rule as the server's own exit path.
            port_file_cleanup(port_file, port)
        return None
    if not isinstance(payload, dict):
        logger.warning(
            "Server returned a non-object response; falling back to the in-process path."
        )
        return None
    if "error" in payload:
        # A 200 carrying an error envelope is a deliberate server refusal
        # (e.g. the index needs a rebuild), not a result.  Falling back to
        # the in-process path keeps the caller moving, but the refusal
        # itself is the only trace of the server-side fault: log it like
        # the HTTPError branch above, or a server that only ever answers
        # with envelopes fails silently from the operator's log.
        logger.warning(
            "Server request to %s was refused (%s); falling back to the in-process path.",
            path,
            payload.get("error"),
        )
        return None
    valid = True
    if path == "/find":
        valid = _find_payload_validate(payload)
    elif path == "/find-batch":
        rows = payload.get("results")
        queries = body["queries"]
        valid = (
            isinstance(rows, list)
            and len(rows) == len(queries)
            and all(
                isinstance(row, dict)
                and row.get("query") == query
                and (
                    isinstance(row["error"], str) if "error" in row else _find_payload_validate(row)
                )
                for row, query in zip(rows, queries, strict=True)
            )
        )
    if not valid:
        logger.warning(
            "Server returned a malformed find response; falling back to the in-process path."
        )
        return None
    return payload


def _find_body_params(
    top_n: int,
    threshold: float | None,
    normalize: bool,
    ngram_size: int,
) -> dict:
    """Return the find parameters shared by the ``/find`` and ``/find-batch`` bodies.

    ``num_permutations`` and ``jaccard_weight`` are sent explicitly (like the
    thin client does) so a server started under a different config still
    answers exactly what the in-process path would have.
    """
    return {
        "top_n": top_n,
        "threshold": threshold,
        "normalize": normalize,
        "ngram_size": ngram_size,
        "num_permutations": state.config.num_permutations,
        "jaccard_weight": state.config.jaccard_weight,
    }


def _find_via_server(
    query: str,
    top_n: int,
    threshold: float | None,
    normalize: bool,
    ngram_size: int,
) -> dict | None:
    """Query a running ``serve`` process for the current database."""
    return _server_request(
        "/find",
        {
            "query": query,
            **_find_body_params(top_n, threshold, normalize, ngram_size),
        },
        timeout=5,
    )


def _find_batch_via_server(
    queries: list[str],
    top_n: int,
    threshold: float | None,
    normalize: bool,
    ngram_size: int,
) -> list[dict] | None:
    """Query a running ``serve`` process with a batch (one round trip per chunk).

    The endpoint caps ``queries`` per request (see
    ``resembl.server.MAX_BATCH_QUERIES``), so a longer file is sent in
    chunks; results keep the input order.
    """
    from .server import MAX_BATCH_QUERIES

    params = _find_body_params(top_n, threshold, normalize, ngram_size)
    # One opener for every chunk: rebuilding the handler chain per chunk
    # paid ~0.24 ms each time for no reason.
    opener = _loopback_opener_get()
    results: list[dict] = []
    for start in range(0, len(queries), MAX_BATCH_QUERIES):
        chunk = queries[start : start + MAX_BATCH_QUERIES]
        payload = _server_request(
            "/find-batch", {"queries": chunk, **params}, timeout=60, opener=opener
        )
        if payload is None:
            return None
        results.extend(payload["results"])
    return results


def _query_inline_statements(query_string: str) -> str:
    """Treat ``;`` as a statement separator in single-line query strings.

    Inline ``--query`` strings use ';' as a statement separator (the
    documented convenience format): splitting on ';' stops the lexer from
    silently treating the rest of the query as a comment.  Multi-line
    input keeps normal NASM semantics, where ';' starts a comment.
    """
    if ";" in query_string and "\n" not in query_string:
        return query_string.replace(";", "\n")
    return query_string


def _database_has_snippets() -> bool:
    """Whether another query or pattern can find anything at all."""
    from sqlmodel import select

    from .models import Snippet as SnippetModel

    return state.session.exec(select(SnippetModel.checksum).limit(1)).first() is not None


def _render_find_payload(payload: dict, threshold: float) -> None:
    """Render a ``{lsh_candidates, matches}`` payload in the current format."""
    if state.format in ("json", "csv"):
        _echo_format(payload)
        return
    matches = payload["matches"]
    if matches:
        table = _PlainTable()
        table.add_column("#", style="dim", justify="right", no_wrap=True)
        table.add_column("Score", justify="right", no_wrap=True)
        table.add_column("Checksum", no_wrap=True)
        table.add_column("Names", overflow="fold")
        for i, match in enumerate(matches, 1):
            # ``+ 0.0`` folds a signed zero: ``-0.0`` would print as
            # ``-0.00`` beside genuine rows (the in-process producers
            # already fold it in ``score_hybrid``; a server payload that
            # passed validation with a spelled ``-0.0`` score has not).
            score = match["score"] + 0.0
            table.add_row(
                str(i),
                f"{score:.2f}",
                match["checksum"][:12],
                ", ".join(_display(n) for n in match["names"]),
            )
        _echo(table)
    if matches or _database_has_snippets():
        summary = find_summary(len(matches), payload["lsh_candidates"], threshold)
        _echo(f"[dim]{summary}[/dim]" if matches else summary)
    else:
        _echo(f"No snippets. {_NO_SNIPPETS_HINT}")


#: Seconds ``serve`` waits on SIGTERM or Ctrl-C for requests in flight to answer,
#: the Go service's shutdown bound (``service/cmd/resembl-service/main.go``).
SERVE_DRAIN_SECONDS = 30


@app.command()
def serve(
    host: str = typer.Option(
        "127.0.0.1", "--host", metavar="<address>", help="Address to listen on."
    ),
    port: int = typer.Option(
        0, "--port", help="Port to listen on, from 1024 to 65535. 0 takes a free one."
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Print a line for every request."),
    stateless: bool = typer.Option(
        False,
        "--stateless",
        help=(
            "Open no database and answer only /score, /band-keys, /scheme, /health and "
            "/metrics. The find paths answer 501. With RESEMBL_SERVE_TOKEN set, every "
            "path but /health needs the token, and --host takes any address."
        ),
    ),
    allow_unauthenticated: bool = typer.Option(
        False,
        "--allow-unauthenticated",
        help=(
            "Accept a --host that other machines can reach. The server has no "
            "authentication, so put a gateway that has it in front of the port."
        ),
    ),
) -> None:
    """Keep the search process running between queries.

    A query then skips the startup time. Start it once per database;
    'resembl find' sends its queries to it. The port is in the cache
    directory until the process ends.

    With --stateless no database is opened and no port file is written, and
    RESEMBL_SERVE_TOKEN (environment only) makes it require a bearer token.
    """
    port_refusal = (
        f"--port must be 0 or between {SERVER_PORT_MIN} and {SERVER_PORT_MAX} (got {port})."
    )
    # The find clients dial only server_port_allowed ports; a server bound
    # elsewhere would never be used.
    if port != 0 and not server_port_allowed(port):
        _error_print(port_refusal)
        raise typer.Exit(code=USAGE_ERROR)
    from .server import serve as serve_start
    from .server import serve_token_check

    # ``-v`` is also a global (callback-level) option, which click only
    # accepts before the subcommand name.  serve has no other work to do in
    # the foreground, and the per-request DEBUG log is the only trail a
    # served query leaves, so the flag is repeated here and it is the one
    # that reaches it. ``RESEMBL_LOG_LEVEL`` is the env equivalent: the
    # callback's ``basicConfig(force=True)`` already applied it, but the
    # serve-local ``-v`` must override just like the global one does.
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    elif log_level_get() is not None and not state.quiet:
        # The env level was applied by the callback; re-apply it here so a
        # serve-invoked-in-process (tests, embedded) that skipped the
        # callback still honors it. ``state.quiet`` (-q) wins, like the
        # callback.
        _env_level = log_level_get()
        if _env_level is not None:
            logging.getLogger().setLevel(getattr(logging, _env_level))

    # Refused before the database is opened: a token with a database serve
    # or a malformed one must not leave a created database behind.
    token = serve_token_get()
    try:
        serve_token_check(token, stateless=stateless)
    except ValueError as e:
        _error_print(str(e))
        raise typer.Exit(code=1) from e

    db_url: str | None = None
    if not stateless:
        _db_open()
        db_url = _session_db_url(state.session)

    def _is_loopback_bind(h: str) -> bool:
        """Whether *h* names a loopback interface (same test as server.py).

        ``host not in ("127.0.0.1", "localhost", "::1")`` alone let the
        whole 127.0.0.0/8 block (127.0.0.2, 127.1.2.3, ...) through as
        "non-loopback" and demanded --allow-unauthenticated for a bind
        that only local users can reach — but, more importantly, any
        future edit that inverted that list would open 127/8 without
        the warning.  ``ipaddress`` is the authority, matching
        ``resembl.server._loopback_allowed_hosts``.
        """
        # ASCII-only fold, matching server.py: a non-ASCII spelling that
        # folds into ASCII is not the loopback name.
        if ascii_fold_lower(h) == "localhost":
            return True
        try:
            import ipaddress

            return ipaddress.ip_address(h).is_loopback
        except ValueError:
            return False

    if token is None and not _is_loopback_bind(host):
        if not allow_unauthenticated and not serve_allow_unauthenticated_get():
            _error_print(
                "refusing to bind non-loopback "
                f"{host} without --allow-unauthenticated: the "
                "server has no authentication and anyone who can reach the "
                "port can read the corpus. Bind loopback, set "
                "RESEMBL_SERVE_TOKEN for --stateless, or put an "
                "authenticating gate in front of the port."
            )
            raise typer.Exit(code=1)
        _echo(
            "[yellow]Warning:[/yellow] the server has no authentication, "
            "and other machines can reach it."
        )
    if not stateless:
        _echo("[dim]Loading the index[/dim]")
    try:
        httpd = serve_start(db_url, host=host, port=port, token=token)
    except (ValueError, IndexBuildError) as e:
        # ValueError: another serve process already owns this database;
        # IndexBuildError: the warm-up migration/index build failed.
        _error_print(str(e))
        raise typer.Exit(code=1) from e
    except OverflowError:
        # A port outside 0-65535 reaches the socket layer as OverflowError
        # ("bind(): port must be 0-65535"), not OSError.  The range check
        # above rejects it first; keep this as a safety net so a future
        # caller that bypasses it still gets a clean usage error.
        _error_print(port_refusal)
        raise typer.Exit(code=USAGE_ERROR) from None
    except OSError as e:
        # e.g. --port already in use by another process.
        _error_print(f"could not bind {host}:{port}: {e.strerror or e}")
        raise typer.Exit(code=1) from e
    # The one place that names the port of --port 0: scripts read it after the last colon.
    _echo(f"resembl server listening on {_display(host)}:{httpd.server_address[1]}")
    if console.is_terminal:
        _echo("[dim]Press Ctrl+C to stop.[/dim]")

    # Service managers (systemd, Docker stop, kill) send SIGTERM, whose
    # default disposition kills the process without running the atexit
    # cleanup — leaving a stale port file behind.  The first stop asks
    # serve_forever to return between requests; it must not raise in the
    # accept loop: socketserver closes the connection when anything is raised
    # inside process_request, including one a handler thread already owns, so
    # that request would get no answer.  A second stop raises to end the drain.
    stop_requested = threading.Event()

    def _handle_stop(_signum: int, _frame: object) -> None:
        if stop_requested.is_set():
            raise KeyboardInterrupt
        stop_requested.set()
        # shutdown() waits for serve_forever to return, which runs on this thread.
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)
    # Windows has no SIGTERM.  What a service manager sends there is
    # CTRL_BREAK_EVENT, which arrives as SIGBREAK, and its default disposition
    # ends the process without running the shutdown above — the same stale port
    # file this handler exists to prevent.  SIGBREAK is the Windows spelling of
    # the same request, so it takes the same handler.
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _handle_stop)

    try:
        httpd.serve_forever()
        if not httpd.drain(SERVE_DRAIN_SECONDS):
            err_console.print(
                f"[yellow]Warning:[/yellow] requests still running after "
                f"{SERVE_DRAIN_SECONDS} s were cut off at shutdown."
            )
    except KeyboardInterrupt:
        pass  # a second stop signal ends serving or the drain at once
    finally:
        httpd.server_close()


#: Exit code for a rejected command line: a bad flag value, a malformed
#: argument, an unusable setting.  Matches what click/typer already return for
#: their own parse errors, so a script can tell "you typed it wrong" (2) from
#: "the command failed" (1).
USAGE_ERROR = 2


def _fail(
    message: str,
    code: int = 1,
    *,
    kind: str | None = None,
    hint: str = "",
) -> NoReturn:
    """Print one error and exit. ``-o json`` writes the stderr envelope."""
    resolved = kind or ("usage" if code == USAGE_ERROR else "failure")
    _pending_error.set(None)
    if _output_choice.get() == "json":
        _write_error(resolved, message, hint)
    else:
        _error_print(message)
    raise typer.Exit(code=code)


def _emit_kept_error(message: str) -> None:
    """Report one error and keep going. JSON mode writes the envelope now."""
    if _output_choice.get() == "json":
        _write_error("failure", message, "")
        return
    _error_print(message)


def _require_query_utf8(text: str) -> None:
    """Exit with a usage error when *text* carries a lone surrogate half."""
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in text):
        _fail("query input is not valid UTF-8.", code=USAGE_ERROR)


def _confirm(prompt: str, force: bool) -> None:
    """Confirm on a terminal. Off a terminal, require ``--force``."""
    if force:
        return
    if not sys.stdin.isatty():
        _fail(
            "This command needs a terminal to confirm, or --force to proceed.",
            kind="confirmation_required",
            hint="Pass --force to proceed without a prompt.",
        )
    question = textwrap.fill(
        f"{terminal_text_clean(prompt)} [y/N]:",
        console.width - 2,
        break_long_words=False,
        break_on_hyphens=False,
    )
    typer.confirm(question, abort=True, show_default=False, prompt_suffix=" ")


def _backup_before_delete(backup_dir: str, no_backup: bool, *, label: str = "Pre-delete") -> None:
    """Take the verified pre-delete backup unless it was skipped.

    Reports the failure and exits, so callers must not proceed when
    the backup cannot be written or verified.
    """
    if no_backup:
        return
    try:
        result = db_backup_for_delete(state.session, backup_dir)
    except (ValueError, OSError) as e:
        _error_print(f"{label} backup failed: {e!s}")
        raise typer.Exit(code=1) from e
    if result.get("shared_volume") and not state.quiet and _log_is_plain():
        err_console.print(
            "[yellow]Warning:[/yellow] Backup is on the database volume. "
            "Set --backup-dir to another disk."
        )


def _backup_dir_option(kind: str) -> str:
    """Return the ``--backup-dir`` option for a *kind* pre-delete backup."""
    return typer.Option(
        ".resembl-pre-delete-backups",
        "--backup-dir",
        metavar="<dir>",
        help=f"Directory of the backup that is written before the {kind}.",
    )


def _no_backup_option() -> bool:
    """Return the ``--no-backup`` option that skips the verified backup."""
    return typer.Option(
        False,
        "--no-backup",
        help="Do not write a backup first.",
    )


def _force_option() -> bool:
    """Return the ``--force`` option that skips confirmation prompts."""
    return typer.Option(False, "--force", help="Do not ask for confirmation.")


def _validate_find_params(
    threshold: float, num_perm: int, ngram_size: int, top_n: int | None = None
) -> None:
    """Exit with a clean error if *threshold* / *num_perm* / *ngram* are unusable.

    The banding needs b >= 2 bands; at 128 permutations that caps the
    buildable threshold near 0.98 (0.981 gives b=1).  Without this check,
    an unbuildable threshold made the index build fail and ``find`` return
    zero results silently.

    The permutation count must be MinHash-buildable (>= 2) and bounded
    like the server's request validation: unvalidated, a bad config value
    reached :func:`snippet_find_matches`, which runs the full auto-reindex
    side effect first and only then crashes inside fingerprint construction
    with a raw ValueError.  An ``ngram_size`` below 1 does not crash but
    silently produces degenerate fingerprints (every shingle is empty), so
    every snippet would match every other one.
    """
    # A non-numeric threshold (a programmatic caller handing over a
    # string or ``None``) must take the same clean usage exit as an
    # out-of-range one, not a ``TypeError`` traceback from the chained
    # comparison: the integer fields below already refuse their
    # non-integers this way.  A bool is an int subclass (``True`` reads
    # as 1.0, past the exclusive cap) and is refused here too.
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not 0.0 <= threshold < 0.99
    ):
        _fail("--threshold must be at least 0 and less than 0.99.", code=USAGE_ERROR)
    # Integer fields must be integers, not merely in-range numbers: a
    # fractional count passes every range comparison (``2 <= 128.9``)
    # and only fails later inside the banding search, which misreports
    # it as a threshold that is too high.  A bool is an int subclass
    # (``True`` reads as 1) and an integral float (``128.0``) is a count
    # a caller spelled as a float; both are refused like the server's
    # ``_as_int`` refuses a fractional value.
    if isinstance(num_perm, bool) or not isinstance(num_perm, int):
        _fail(
            f"num_permutations must be between 2 and {MAX_NUM_PERM} (got {num_perm}).",
            code=USAGE_ERROR,
        )
    if not 2 <= num_perm <= MAX_NUM_PERM:
        _fail(
            f"num_permutations must be between 2 and {MAX_NUM_PERM} (got {num_perm}).",
            code=USAGE_ERROR,
        )
    if isinstance(ngram_size, bool) or not isinstance(ngram_size, int) or ngram_size < 1:
        _fail(f"ngram_size must be at least 1 (got {ngram_size}).", code=USAGE_ERROR)
    if ngram_size > MAX_NGRAM_SIZE:
        _fail(
            f"ngram_size must be at most {MAX_NGRAM_SIZE} (got {ngram_size}).",
            code=USAGE_ERROR,
        )
    # A --top-n override bypasses ``config validate_value``, which is where
    # top_n is otherwise kept at 1 or above.  A zero or negative top_n
    # truncates the ranking to nothing and reads as a clean "no matches"
    # with a full candidate count next to it, which is indistinguishable
    # from a real miss.
    if top_n is not None and (isinstance(top_n, bool) or not isinstance(top_n, int) or top_n < 1):
        _fail(f"--top-n must be at least 1 (got {top_n}).", code=USAGE_ERROR)
    try:
        bands, _ = banding_params(threshold, num_perm)
    except ValueError:
        bands = 1
    if bands < 2:
        _fail(
            "--threshold is too high for "
            f"{num_perm} permutations (it would leave fewer than 2 bands). "
            "Lower the threshold or raise num_permutations.",
            code=USAGE_ERROR,
        )


def _resolve_checksum(prefix: str) -> str | None:
    """Resolve a checksum prefix to a full checksum.

    If *prefix* matches exactly one snippet, return its full checksum.
    If it matches zero or more than one, print an error and return ``None``.
    """
    from sqlmodel import select  # Local import — only needed for prefix LIKE query

    from .models import Snippet as SnippetModel

    exact = SnippetModel.get_by_checksum(state.session, prefix)
    if exact:
        return exact.checksum

    # Prefix search.  Only the checksum column is fetched, and the fetch is
    # capped at two rows: a short prefix can match thousands of checksums,
    # and the resolver only distinguishes zero, one, and "many".  The
    # ambiguous path runs one indexed COUNT so the error message reports the
    # real number without pulling every match through the ORM (a 1-char
    # prefix used to materialize the whole matching set in memory just to
    # print its size).
    from sqlmodel import col, func

    # Checksums are hex, so a legitimate prefix never contains SQL LIKE
    # metacharacters — escape them so garbage input ("%", "_") is matched
    # literally and reports "no snippet found" instead of silently resolving
    # to (and e.g. deleting) an arbitrary wildcard-matched snippet.
    escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like_expr = col(SnippetModel.checksum).like(f"{escaped}%", escape="\\")
    candidate_checksums: Sequence[str] = state.session.exec(
        select(SnippetModel.checksum).where(like_expr).limit(2)
    ).all()

    if len(candidate_checksums) == 0:
        _error_print(f"No snippet found matching '{prefix}'. Run 'resembl list' for the checksums.")
        return None
    if len(candidate_checksums) > 1:
        total = state.session.exec(
            select(func.count(col(SnippetModel.checksum))).where(like_expr)
        ).one()
        _error_print(f"Prefix '{prefix}' matches {total:,} snippets. Type more of the checksum.")
        return None
    return candidate_checksums[0]


def _apply_snippet_field_mutation(
    mutate: Callable[[], Snippet | None],
    *,
    checksum: str,
    get_values: Callable[[Snippet], list[str]],
    plural: str,
    failure_message: str,
    unchanged: str,
) -> None:
    """Apply one name/tag mutation and render its outcome.

    The four ``name add/remove`` / ``tag add/remove`` sub-commands differ
    only in the core mutator and the rendered field; routing them through
    here keeps their JSON/CSV payload, quiet suppression, and exit codes
    identical by construction.  A failure exits 1 regardless of ``--quiet``
    or ``--format``: quiet suppresses output, never the failure signal.
    *unchanged* follows the checksum in the text for a mutation without effect.
    """
    stored = snippet_get(state.session, checksum)
    before = get_values(stored) if stored else None
    snippet = mutate()
    if snippet is None:
        if state.format in ("json", "csv"):
            _fail(failure_message)
        elif not state.quiet:
            _error_print(failure_message)
        raise typer.Exit(code=1)
    values = get_values(snippet)
    if state.format in ("json", "csv"):
        _echo_format({"checksum": snippet.checksum, plural: values})
    elif values == before:
        _echo(f"Snippet [bold]{snippet.checksum[:12]}[/bold] {unchanged}")
    else:
        before = before or []
        gained = [value for value in values if value not in before]
        lost = [value for value in before if value not in values]
        noun = plural.removesuffix("s")
        for verb, changed, relation in (("Added", gained, "to"), ("Removed", lost, "from")):
            for value in changed:
                _echo(
                    f"{verb} {noun} '{_display(value)}' {relation} "
                    f"[bold]{snippet.checksum[:12]}[/bold]."
                )


@app.callback(invoke_without_command=True)
def app_callback(
    ctx: typer.Context,
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Print errors only."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Print debug messages."),
    no_color: bool = typer.Option(False, "--no-color", help="Print without color."),
    format_opt: str | None = typer.Option(
        None,
        "--format",
        metavar="{" + "|".join(FORMATS) + "}",
        help="Result format. Overrides --output and the 'format' setting.",
    ),
    version: bool = typer.Option(
        False,
        "--version",
        is_eager=True,
        help="Print the version and exit.",
    ),
    tz_name: str | None = typer.Option(
        None,
        "--tz",
        metavar="<zone>",
        help="Time zone of the printed dates, e.g. Europe/Warsaw. Default: the local zone.",
    ),
    output_format: str = typer.Option(
        "auto",
        "--output",
        "-o",
        callback=_accept_output,
        is_eager=True,
        metavar="{auto|text|json}",
        help="auto uses the 'format' setting. text prints a table and plain errors. "
        "json prints results and errors as JSON.",
    ),
) -> None:
    """Set up logging and shared state.

    ``resembl schema`` prints the clispec 0.3 document and does not open a database.
    """
    global console, err_console

    if version:
        # Eager: answer before the database is opened, so `resembl --version`
        # works against an unreachable or missing DATABASE_URL.
        console.print(f"resembl {_package_version()}")
        raise typer.Exit(code=0)

    # schema is a document about this CLI. It must not read config or open a database.
    if ctx.invoked_subcommand == "schema":
        return

    if ctx.invoked_subcommand is None:
        # Bare `resembl` is a request for the command list, not a command;
        # print it the way `--help` does and keep the nonzero exit a missing
        # subcommand has always had. It is a usage error, so the help goes
        # to stderr like every other usage error (and like the bare group
        # commands), keeping stdout clean for scripts.
        if _output_choice.get() == "json":
            _fail(
                "No command given.",
                code=2,
                kind="usage",
                hint="Run 'resembl --help' for the command list.",
            )
        # Typer prints the help to stdout itself and returns no text.
        with contextlib.redirect_stdout(sys.stderr):
            ctx.get_help()
        raise typer.Exit(code=2)

    state.quiet = quiet

    if no_color:
        # ``no_color=True`` alone still emits weight escapes (bold/dim):
        # rich keeps attributes with no foreground.  ``color_system=None``
        # is what makes --no-color mean no escapes at all.
        console = Console(
            no_color=True,
            color_system=None,
            highlight=False,
            legacy_windows=_legacy_windows_for(sys.stdout),
        )
        err_console = _bind_err_console(
            Console(
                stderr=True,
                no_color=True,
                color_system=None,
                highlight=False,
                legacy_windows=_legacy_windows_for(sys.stderr),
            )
        )

    log_level = logging.INFO
    env_level = log_level_get()
    if env_level is not None:
        if env_level not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            _error_print(
                f"{LOG_LEVEL_ENV_VAR} must be one of DEBUG, INFO, "
                f"WARNING, ERROR, CRITICAL, got '{env_level}'."
            )
            raise typer.Exit(code=2)
        log_level = getattr(logging, env_level)
    # Fail fast on an invalid pinned clock / seed, the same validation
    # RESEMBL_LOG_LEVEL gets above: today an invalid RESEMBL_NOW (or
    # RESEMBL_SEED) only raises when a write/stats path happens to stamp
    # or sample, so `resembl list` / `resembl --version`-adjacent
    # commands exit 0 with the typo silently ignored while `resembl
    # stats` on a non-empty store and `serve` crash mid-run with a
    # ValueError.  Validate once here so every command refuses a bad
    # pin/seed at startup with a clear message, instead of depending on
    # which code path happens to read it.
    clock_override = os.environ.get(CLOCK_ENV_VAR)
    if (
        clock_override is not None
        and clock_override.strip()
        and parse_instant(clock_override) is None
    ):
        _error_print(f"{CLOCK_ENV_VAR}={clock_override!r} is not an ISO 8601 instant.")
        raise typer.Exit(code=2)
    seed_override = os.environ.get(SEED_ENV_VAR)
    if seed_override is not None and seed_override.strip():
        try:
            int(seed_override.strip(), 10)
        except ValueError:
            _error_print(f"{SEED_ENV_VAR}={seed_override!r} is not an integer.")
            raise typer.Exit(code=2) from None
    if quiet:
        log_level = logging.WARNING
    elif verbose:
        log_level = logging.DEBUG
    # stderr, not stdout: a warning raised mid-run (a config key ignored, a
    # parallel import falling back) would otherwise be interleaved into the
    # JSON/CSV array a script is parsing. ``force=True`` is required: without
    # it, a second ``basicConfig`` (e.g. the callback running again in the
    # same process, as in tests or embedded use) is silently ignored and
    # ``RESEMBL_LOG_LEVEL`` never applies.
    logging.basicConfig(
        level=log_level,
        stream=sys.stderr,
        force=True,
    )
    for handler in logging.getLogger().handlers:
        handler.setFormatter(
            _LogFormatter(
                "%(asctime)s %(levelname)s %(name)s %(message)s", datefmt="%Y-%m-%dT%H:%M:%S%z"
            )
        )
    if _log_has_reader(ctx.invoked_subcommand, log_level):
        for handler in logging.getLogger().handlers:
            handler.setFormatter(_TerminalFormatter())
            handler.addFilter(lambda record: not getattr(record, "in_result", False))

    try:
        _read_config_dict()
    except ConfigError as e:
        # A present but malformed/unreadable config.toml must fail fast at
        # startup, the way `serve` already does: the CLI answers every
        # find/stats/list from this config, so a silently discarded tuned
        # threshold (top_n=999 + a typo line) would run the whole command
        # on defaults with exit 0 and an ERROR log line interleaved in
        # stderr, while `config set` on the same file exits 1.  load_config
        # keeps its report-and-default contract for library callers; the
        # CLI boundary is where the fail-fast belongs.
        _error_print(str(e))
        raise typer.Exit(code=USAGE_ERROR) from e
    state.config = load_config()
    if format_opt is not None:
        state.format = format_opt
    elif output_format == "json":
        state.format = "json"
    elif output_format == "text":
        state.format = "table"
    else:
        state.format = state.config.format
    if state.format not in FORMATS:
        # An unknown format is a usage error, not a silent fallback: the
        # renderers branch on this value, so an unrecognized one used to
        # print a table the caller had asked not to get, with exit 0.
        _error_print(f"--format must be one of {', '.join(FORMATS)}, got '{state.format}'.")
        raise typer.Exit(code=2)
    if state.format == "json" and output_format != "text":
        # `--format json` (or a config default of json) is structured
        # output too: its failures carry the same stderr envelope `-o json`
        # uses, so a script parsing stdout as JSON can parse stderr the
        # same way. Checked after the format is validated. An explicit
        # `-o text` wins over both, exactly as it wins over `--json` in
        # find_client: the caller asked for text errors alongside a JSON
        # data document.
        _output_choice.set("json")
    try:
        state.tz = _zone_get(tz_name)
    except ValueError as e:
        _error_print(f"{e!s}.")
        raise typer.Exit(code=2) from e
    # serve opens the database itself, and not at all under --stateless; verify-backup reads only
    # the backup, and opening the configured database would create the default one in the cwd.
    if ctx.invoked_subcommand not in ("serve", "verify-backup"):
        _db_open()


def _db_open() -> None:
    """Create the configured database's tables and bind ``state.session`` to it.

    Exits 1 with the URL (password masked) when the database cannot be opened.
    """
    try:
        db_create()
    except SQLAlchemyError as e:
        # The URL may carry credentials (DATABASE_URL=...://user:pass@host/db):
        # mask them before the message reaches the terminal.  The URL comes
        # from the same resolver the engine used, so the message names the
        # database that actually failed.
        _error_print(f"cannot open the database ({db_url_mask(db_url_get())}): {e}")
        raise typer.Exit(code=1) from e
    _close_active_session()
    state.session = Session(get_engine())
    _bind_active_session(state.session)


@app.command("schema")
def schema_cmd(
    command: list[str] | None = typer.Argument(
        None, help="Command to print alone, e.g. 'name add'."
    ),
) -> None:
    """Print the commands and their options as JSON (clispec 0.3)."""
    from .clispec import build_schema

    path = " ".join(command or [])
    document = build_schema(path or None)
    if path and not document["commands"]:
        _fail(f"no command matches {path!r}", code=USAGE_ERROR, kind="usage")
    sys.stdout.write(json.dumps(document, separators=(",", ":")) + "\n")


@app.command()
def add(
    name: str = typer.Argument(help="Name of the snippet."),
    code: str = typer.Argument(help="Assembly code of the snippet."),
) -> None:
    """Add a snippet, or another name for stored code.

    Examples:
      resembl add "memcpy" "mov ecx, ebx"
      resembl add "memcpy" "mov ecx, ebx; add eax, 1"

    On one line ';' separates statements, as in find --query.
    """
    code = _query_inline_statements(code)
    stored = snippet_get(state.session, string_checksum(code))
    before = stored.name_list if stored else []
    snippet = snippet_add(
        state.session,
        name,
        code,
        ngram_size=state.config.ngram_size,
        num_perm=state.config.num_permutations,
    )
    if snippet:
        if state.format in ("json", "csv"):
            _echo_format({"checksum": snippet.checksum, "names": snippet.name_list})
        else:
            added = [value for value in snippet.name_list if value not in before]
            label = _snippet_label(snippet.checksum, before)
            if not stored:
                _echo(f"Added {_snippet_label(snippet.checksum, snippet.name_list)}.")
            elif added:
                _echo(f"Added name '{_display(added[0])}' to {label}.")
            else:
                _echo(
                    f"Snippet [bold]{snippet.checksum[:12]}[/bold] already has this code "
                    f"and the name '{_display(name.strip())}'."
                )
    else:
        if state.format in ("json", "csv"):
            _fail("Failed to add snippet.")
        else:
            _error_print("The snippet has no code. Nothing was added.")
        raise typer.Exit(code=1)


@app.command("export")
def export_cmd(
    directory: str = typer.Argument(
        help="Directory to write to. It is created when it does not exist."
    ),
    force: bool = _force_option(),
) -> None:
    """Write every snippet to a file in a directory."""
    _confirm(
        (
            f"Update '{directory}', replace files of the same name and remove obsolete exports?"
            if os.path.isdir(directory) and os.listdir(directory)
            else f"Export all snippets to '{directory}'?"
        ),
        force,
    )

    try:
        result = snippet_export(state.session, directory)
    except OSError as e:
        _error_print(f"Export failed: {e!s}")
        raise typer.Exit(code=1) from e

    if state.format in ("json", "csv"):
        _echo_format(result)
    else:
        rows = [
            ("Snippets exported", f"{result['num_exported']:,}"),
            _time_elapsed_row(result),
        ]
        if result["num_exported"] > 1:
            rows.append(_avg_per_item_row(result))
        if result.get("num_removed"):
            # A re-run over a directory an earlier export wrote drops the files
            # of snippets that have since been renamed or deleted; say so,
            # because the deletion is the only destructive part of the command.
            rows.append(("Stale files removed", f"{result['num_removed']:,}"))
        _echo_kv_table(rows)


@app.command("export-yara")
def export_yara_cmd(
    output_file: str = typer.Argument(help="File to write the rules to."),
    force: bool = _force_option(),
) -> None:
    """Write every snippet as a YARA rule."""
    _confirm(
        (
            f"Replace '{output_file}' with the YARA rules of this database?"
            if os.path.exists(output_file)
            else f"Write the YARA rules to '{output_file}'?"
        ),
        force,
    )

    try:
        result = snippet_export_yara(state.session, output_file)
    except OSError as e:
        _error_print(f"YARA export failed: {e!s}")
        raise typer.Exit(code=1) from e

    if state.format in ("json", "csv"):
        _echo_format(result)
        return

    rows = [
        ("Rules exported", f"{result['num_exported']:,}"),
        _time_elapsed_row(result),
    ]
    if result["num_exported"] > 1:
        rows.append(_avg_per_item_row(result, label="Average per rule"))
    _echo_kv_table(rows)


def _import_prepare_file(args: tuple[str, int, int]) -> tuple[str, str, str, bytes] | None:
    """Worker: read a file and compute its checksum + MinHash fingerprint.

    Top-level and pure (no database access) so it can run in a process pool.
    Returns a ``snippet_prepare`` tuple, or ``None`` if the file is empty
    or unreadable (a failure here must never silently drop rows — see
    ``import_cmd``, which counts rejects).
    """
    file_path, ngram_size, num_perm = args
    try:
        with open(file_path, encoding="utf-8") as f:
            code = f.read()
    except OSError, UnicodeDecodeError:
        # Unreadable or non-UTF-8 files are rejected, never fatal.
        return None
    name = os.path.splitext(os.path.basename(file_path))[0]
    return snippet_prepare(name, code, ngram_size, num_perm)


@app.command("import")
def import_cmd(
    path: str = typer.Argument(
        help="A .asm or .txt file, or a directory that is searched with its subdirectories."
    ),
    force: bool = _force_option(),
    jobs: int | None = typer.Option(
        None,
        "--jobs",
        "-j",
        help="Worker processes. Default: one for each 100 files, at most one for each CPU.",
    ),
) -> None:
    """Import snippets from a file or a directory."""
    file_paths: list[str]
    if os.path.isfile(path):
        file_paths = [path]
    elif os.path.isdir(path):
        # Case-insensitive extension match so a directory imports identically
        # on every platform: glob patterns are folded by os.path.normcase on
        # Windows but matched verbatim on Linux/macOS, so "*.asm" silently
        # skipped FOO.ASM there.
        #
        # The list is sorted because ``os.walk`` yields directory entries in
        # readdir order, which is not stable across runs of the same tree.  Rows
        # are written in this order, so an unsorted list made the resulting
        # database's row order (and every later score tie, which is broken by
        # insertion order) depend on the filesystem.
        file_paths = []
        for root, _dirs, files in os.walk(path):
            file_paths.extend(
                os.path.join(root, fname)
                for fname in files
                # ASCII-fold only: ``casefold`` maps the long s (U+017F) to
                # s, so ``FOO.A<long-s>M`` would pass as ``.asm`` and be imported
                # under an extension no other tool recognizes.
                if fname.translate(_ASCII_LOWER_TABLE).endswith((".asm", ".txt"))
            )
        file_paths.sort()
    else:
        _error_print(f"Directory not found: {path}")
        raise typer.Exit(code=1)

    if not file_paths:
        # Reported before the confirmation prompt and before the run: a
        # directory of the wrong files used to answer "Snippets imported: 0"
        # and exit 0, which reads as a successful import of a directory the
        # user meant to load.  The same error the missing-directory case
        # gives, with the reason spelled out.
        _error_print(
            f"No .asm or .txt files found in {path} (searched recursively, case-insensitive)."
        )
        raise typer.Exit(code=1)

    if not force:
        _confirm(f"Import {_counted(len(file_paths), 'file')} from '{path}'?", force)

    start_time = monotonic_now()
    ngram_size = state.config.ngram_size
    num_perm = state.config.num_permutations

    if jobs is None:
        jobs = adaptive_worker_count(len(file_paths), available_cpu_count())
    elif jobs > 0:
        # An explicit request still caps at the CPUs this process may run
        # on: ``--jobs 64`` under a 2-CPU affinity mask must not spawn 64
        # bands.  ``jobs <= 0`` keeps its sequential meaning below.
        jobs = min(jobs, available_cpu_count())
    jobs = min(jobs, max(1, len(file_paths)))

    # Prepared results are flushed to the database in chunks, so importing a
    # very large directory never accumulates the whole dataset in memory.
    import_chunk_size = 10_000
    added_total = 0
    aliased_total = 0
    prepared: list[tuple[str, str, str, bytes]] = []

    def flush_prepared() -> None:
        nonlocal prepared, added_total, aliased_total
        if not prepared:
            return
        batch_result = snippet_add_batch(
            state.session, prepared, ngram_size=ngram_size, num_perm=num_perm
        )
        added_total += batch_result["added"]
        aliased_total += batch_result["aliased"]
        prepared = []
        # Drop the committed Snippet objects from the identity map.  Without
        # this, a multi-million-snippet import accumulates every row in memory
        # (≈2.8 GB per million snippets); the objects are fully persisted, so
        # detaching them is safe.
        state.session.expunge_all()

    # Phase 1 — parallel preparation (CPU-bound lexing + MinHash).  A process
    # pool is used because the work is pure Python and GIL-bound; a thread pool
    # would serialize it.  Spawn (rather than fork) so workers never inherit
    # the parent's SQLite connection.
    rejects = 0

    def handle_prepared(result: tuple[str, str, str, bytes] | None) -> None:
        nonlocal rejects
        if result is None:
            rejects += 1
        else:
            prepared.append(result)
            if len(prepared) >= import_chunk_size:
                flush_prepared()

    def prepare_sequential() -> None:
        for fp in file_paths:
            handle_prepared(_import_prepare_file((fp, ngram_size, num_perm)))

    if file_paths and jobs > 0:
        ctx = multiprocessing.get_context("spawn")
        try:
            from collections import deque

            with ProcessPoolExecutor(max_workers=jobs, mp_context=ctx) as executor:
                # Bound in-flight futures: submitting every file at once
                # keeps O(n) futures + results in memory (hundreds of MB for
                # a million files).  A small window keeps memory flat while
                # the workers stay saturated.
                file_iter = iter(file_paths)
                window = max(jobs * 4, 16)
                in_flight: deque[Future[tuple[str, str, str, bytes] | None]] = deque()

                def _submit_next() -> bool:
                    fp = next(file_iter, None)
                    if fp is None:
                        return False
                    in_flight.append(
                        executor.submit(_import_prepare_file, (fp, ngram_size, num_perm))
                    )
                    return True

                for _ in range(min(window, len(file_paths))):
                    _submit_next()

                def _completed_futures() -> Iterator[Future[tuple[str, str, str, bytes] | None]]:
                    # Results are consumed in submission order, never in the
                    # order the workers happen to finish: rows are written in
                    # this order, so consuming as-completed would make the
                    # row order (and with it the outcome of every later
                    # score tie) depend on worker scheduling.  A replay of
                    # the same file list then reproduces the same database.
                    # Yield only the ready prefix: a later future finishing
                    # early stays queued behind its earlier siblings, and
                    # new work is submitted only as each yielded slot frees.
                    while in_flight:
                        done, _ = wait(in_flight, return_when=FIRST_COMPLETED)
                        finished = set(done)
                        # still_running keeps submission order; the ready
                        # prefix is every leading future already done.
                        ready = 0
                        for future in in_flight:
                            if future not in finished:
                                break
                            ready += 1
                        prefix = list(in_flight)[:ready]
                        for _ in range(ready):
                            in_flight.popleft()
                        for future in prefix:
                            yield future
                            _submit_next()

                if state.quiet or state.format in ("json", "csv"):
                    for future in _completed_futures():
                        handle_prepared(future.result())
                else:
                    for future in track(
                        _completed_futures(),
                        total=len(file_paths),
                        description="Reading files",
                        console=err_console,
                        transient=True,
                    ):
                        handle_prepared(future.result())
        except Exception as exc:
            # The pool may be unavailable (e.g. spawned from a stdin script)
            # or a worker/flush may have failed mid-run; either way the
            # original failure must reach the log, not vanish behind a
            # generic fallback message.
            logger.warning(
                "Parallel import preparation failed (%s); falling back to in-process preparation.",
                exc,
                exc_info=True,
            )
            # A failed flush aborts the session's transaction; roll it back
            # or every write of the sequential redo fails with
            # PendingRollbackError instead of redoing the work.
            state.session.rollback()
            # Redo every file sequentially, exactly as the pool run would
            # have (inserts dedupe on checksum).  Counters for chunks
            # flush_prepared already committed stay: those rows are
            # committed, so the sequential redo sees them as already
            # present (added 0, aliased 0) and resetting would report
            # only the unflushed tail.  Only pending prepares are dropped
            # (their counters were never added); rejects are re-counted
            # by the redo.
            rejects = 0
            prepared = []
            prepare_sequential()
    elif file_paths:
        # jobs <= 0: no worker processes — import sequentially in-process,
        # matching `reindex --jobs 0` (marking every file as skipped here
        # would silently import nothing).
        prepare_sequential()

    # Phase 2 — flush any remaining prepared snippets (batched single-session
    # write; dedupes by checksum and merges alias names).
    flush_prepared()

    end_time = monotonic_now()
    # Null a pinned/poisoned reading at the producer (see
    # ``clock.usable_elapsed``); the average derives from it only when
    # usable, so a dead clock ships no verdict on either field.
    time_elapsed = usable_elapsed(end_time - start_time)
    stats = {
        "num_imported": added_total,
        # Files presented (the average's denominator), shipped so a JSON
        # reader can tell a pure re-import's measured per-file average
        # from a no-work guard 0.0 -- see ``_WORK_COUNT_FIELDS``.
        "num_files": len(file_paths),
        "aliased": aliased_total,
        "time_elapsed": time_elapsed,
        # Per file processed, not per newly added row: preparation and the
        # dedupe/alias flush run for every file, so dividing by added_total
        # alone reported 0.0 for a pure re-import (added_total == 0) and
        # inflated the figure by the known-file share otherwise.
        "avg_time_per_snippet": (
            avg_time_per_item(time_elapsed, len(file_paths)) if time_elapsed is not None else None
        ),
    }
    if rejects:
        stats["skipped"] = rejects

    if state.format in ("json", "csv"):
        _echo_format(stats)
    else:
        rows = [
            ("Files processed", f"{len(file_paths):,}"),
            ("Snippets added", f"{stats['num_imported']:,}"),
        ]
        if stats["aliased"]:
            rows.append(("Names added", f"{stats['aliased']:,}"))
        if rejects:
            rows.append(("Files skipped", f"{rejects:,} (empty or unreadable)"))
        rows.append(_time_elapsed_row(stats))
        if len(file_paths) > 1:
            rows.append(_avg_per_item_row(stats, label="Average per file"))
        _echo_kv_table(rows)


@app.command("list")
def list_cmd(
    range_str: str | None = typer.Option(
        None,
        "--range",
        metavar="<start-end>",
        help="Rows to list: 10-30 skips 10 rows and ends with row 30.",
    ),
) -> None:
    """List the snippets.

    The list is sorted by checksum.

    Examples:
      resembl list
      resembl list --range 10-30
      resembl --format json list
      resembl -o json list
    """
    start, end = 0, None
    if range_str:
        parts = range_str.split("-")
        # ASCII-only digits: ``isdigit`` is True for a fullwidth digit,
        # and ``int`` accepts it, so a fullwidth range would list 12-34 —
        # the range syntax names ASCII digits, and saying so is the
        # difference between the error and the silent acceptance.
        if len(parts) != 2 or not all(part.isascii() and part.isdigit() for part in parts):
            _error_print(f"Invalid --range: use start-end (e.g., 10-30), got '{range_str}'.")
            raise typer.Exit(code=USAGE_ERROR)
        start, end = map(int, parts)
        if end < start:
            _error_print(f"Invalid --range '{range_str}': start must not exceed end.")
            raise typer.Exit(code=USAGE_ERROR)

    if end is None:
        # Unbounded list: stream in batches so a large database never loads
        # every row (including the code column, which dominates the table)
        # into memory at once.  Use --range to page a specific window.
        _stream_list(state.session)
        return

    snippets = snippet_list(state.session, start, end)
    if state.format in ("json", "csv"):
        _echo_format([{"checksum": s.checksum, "names": s.name_list} for s in snippets])
    elif snippets:
        rows = [(s.checksum, s.name_list) for s in snippets]
        _echo(_snippet_table(rows, start + 1, start + len(rows)))
    else:
        _echo(f"No snippets in range {start}-{end}.")


def _stream_list(session: Session) -> None:
    """Render the unbounded ``list`` output in bounded-memory batches.

    Only the (checksum, names) columns are fetched (see
    ``snippet_names_stream``).  JSON output is the items document, CSV a
    header plus streamed rows — the same rows as the in-memory render — and
    table output is printed per batch so a huge
    listing never builds one giant table.  In table mode an empty database
    says so, instead of printing nothing at all.
    """
    if state.quiet:
        return

    if state.format == "json":
        _write_json_stream(
            {"checksum": checksum, "names": json.loads(raw)}
            for batch in snippet_names_stream(session)
            for checksum, raw in batch
        )
    elif state.format == "csv":
        writer = csv.DictWriter(
            sys.stdout, fieldnames=["checksum", "names"], lineterminator=_CSV_LINETERMINATOR
        )
        writer.writeheader()
        for batch in snippet_names_stream(session):
            for checksum, raw in batch:
                writer.writerow(
                    {
                        "checksum": _csv_safe(checksum),
                        "names": _csv_safe(", ".join(json.loads(raw))),
                    }
                )
    else:
        from sqlalchemy import func
        from sqlmodel import col, select

        from .models import Snippet as SnippetModel

        offset = 0
        total = session.exec(select(func.count(col(SnippetModel.checksum)))).one()
        for batch in snippet_names_stream(session):
            rows = [(checksum, json.loads(raw)) for checksum, raw in batch]
            _echo(_snippet_table(rows, offset + 1, total, show_header=not offset))
            offset += len(batch)
        if not offset:
            _echo(f"No snippets. {_NO_SNIPPETS_HINT}")


@app.command()
def show(
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
) -> None:
    """Show the code, names and tags of a snippet."""
    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)

    snippet = snippet_get(state.session, resolved)
    if not snippet:
        _error_print(f"Snippet with checksum {resolved} not found.")
        raise typer.Exit(code=1)

    if state.format in ("json", "csv"):
        _echo_format(
            {
                "checksum": snippet.checksum,
                "names": snippet.name_list,
                "code": snippet.code,
            }
        )
    else:
        # Deferred import: rich.syntax pulls in pygments.lexers (~30 ms),
        # which only `show`/`compare` render; every other command skips it.
        rows = [
            ("Names", ", ".join(_display(n) for n in snippet.name_list)),
            ("Checksum", snippet.checksum),
        ]
        if snippet.tag_list:
            rows.append(("Tags", ", ".join(_display(t) for t in snippet.tag_list)))
        if snippet.collection:
            rows.append(("Collection", _display(snippet.collection)))
        rows.append(("Length", _counted(len(snippet.code.splitlines()), "line")))
        _echo_kv_table(rows)
        _echo("")
        _echo(Text(terminal_text_clean("\n".join(_code_lines(snippet.code)))))


@app.command()
def rm(
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
    force: bool = _force_option(),
    backup_dir: str = _backup_dir_option("deletion"),
    no_backup: bool = _no_backup_option(),
) -> None:
    """Delete a snippet."""
    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)
    if not force:
        snippet = snippet_get(state.session, resolved)
        names = snippet.name_list if snippet else []
        _confirm(f"Delete snippet {resolved[:12]}{f' ({names[0]})' if names else ''}?", force)
    _backup_before_delete(backup_dir, no_backup)
    if not snippet_delete(state.session, resolved, quiet=True):
        _error_print(f"Snippet with checksum '{resolved}' not found.")
        raise typer.Exit(code=1)
    if state.format == "table":
        _echo(f"Deleted snippet [bold]{resolved[:12]}[/bold].")


def _sentence(message: str) -> str:
    """Return a finding of ``db_verify`` as a sentence, its commands in quotes."""
    text = message.replace("`", "'")
    return f"{text[:1].upper()}{text[1:]}."


def _sample_note(sampled: int, total: int) -> str:
    """Return how many of *total* snippets a figure rests on, nothing when it is all of them."""
    return f" (sample of {_counted(sampled, 'snippet')})" if sampled < total else ""


@app.command()
def stats() -> None:
    """Count the snippets and measure their size and similarity."""
    try:
        result = db_stats(state.session)
    except ValueError as e:
        # e.g. fingerprints written at mixed permutation counts (a merge
        # clears the stamps; the healing reindex runs on `find`, not here).
        # Report cleanly instead of a traceback — same contract as compare.
        _error_print(str(e))
        raise typer.Exit(code=1) from e
    if state.format in ("json", "csv"):
        _echo_format(result)
    else:
        _similarity = result["avg_jaccard_similarity"]
        _avg_size = result["avg_snippet_size"]
        total = result["num_snippets"]
        # A figure that decides nothing (an empty corpus, fewer than 2
        # snippets to compare, NaN/inf) leaves its row out, as the JSON
        # path nulls it.
        size = vocabulary = similarity = ""
        if _avg_size is not None:
            size = f"{_avg_size:,.0f} characters"
            vocabulary = _counted(result["vocabulary_size"], "token")
            vocabulary += _sample_note(result["vocabulary_sampled"], total)
        if _similarity is not None and _usable_similarity(_similarity):
            similarity = f"{_similarity:.2f}{_sample_note(result['similarity_sampled'], total)}"
        _echo_kv_table(
            [
                ("Number of snippets", f"{total:,}"),
                ("Average snippet size", size),
                ("Vocabulary size", vocabulary),
                ("Average Jaccard similarity", similarity),
            ],
        )
        sampled = (result["vocabulary_sampled"], result["similarity_sampled"])
        if any(0 < count < result["num_snippets"] for count in sampled):
            _echo(
                f"[dim]The sample is random. {SEED_ENV_VAR}={sample_seed_get()} repeats it.[/dim]"
            )


@app.command()
def verify() -> None:
    """Check the search index and the fingerprints.

    A missing index or old fingerprints are warnings: the next find repairs
    them. An index that does not match the snippets is an error: run
    'resembl reindex --force'. Only an error exits with 1.
    """
    result = db_verify(state.session)
    if state.format in ("json", "csv"):
        _echo_format(result)
        # The exit status is part of the contract in every format: a script
        # gating on `resembl --format json verify` must see the same failure the table
        # render reports, not a clean 0 carrying a non-empty ``issues`` list.
        if result["issues"]:
            raise typer.Exit(code=1)
    elif not result["num_snippets"] and not result["issues"]:
        # The warnings are about an index and fingerprints of snippets.
        _echo(f"No snippets. {_NO_SNIPPETS_HINT}")
    else:
        buckets = version = ""
        if result["expected_buckets"] is not None:
            buckets = f"{result['num_buckets']:,} of {result['expected_buckets']:,} expected"
        if result["fingerprint_version"] is not None:
            version = str(result["fingerprint_version"])
        _echo_kv_table(
            [
                ("Snippets", f"{result['num_snippets']:,}"),
                ("Index rows", buckets),
                ("Fingerprint version", version),
            ]
        )
        for warning in result["warnings"]:
            _echo(f"[yellow]Warning:[/yellow] {_display(_sentence(warning))}")
        for issue in result["issues"]:
            _echo(f"[red]Issue:[/red] {_display(_sentence(issue))}")
        if result["issues"]:
            raise typer.Exit(code=1)
        if not result["warnings"]:
            _echo("All checks passed.")


@app.command()
def reindex(
    force: bool = _force_option(),
    jobs: int | None = typer.Option(
        None,
        "--jobs",
        "-j",
        help="Worker processes. Default: one for each CPU.",
    ),
) -> None:
    """Compute the fingerprint of every snippet again."""
    _confirm(
        "Recompute the fingerprint of every snippet and drop the index?",
        force,
    )

    if jobs is None:
        jobs = available_cpu_count()
    elif jobs > 0:
        # Cap an explicit request at the affinity CPUs, as import does:
        # a pinned process must not spawn more bands than cores.
        jobs = min(jobs, available_cpu_count())
    result = db_reindex(
        state.session,
        ngram_size=state.config.ngram_size,
        jobs=jobs,
        num_perm=state.config.num_permutations,
        progress=(
            _build_progress_printer() if state.format == "table" and not state.quiet else None
        ),
    )
    if "error" in result:
        _error_print(str(result["error"]))
        raise typer.Exit(code=1)
    if state.format in ("json", "csv"):
        _echo_format(result)
    else:
        rows = [
            ("Snippets reindexed", f"{result['num_reindexed']:,}"),
            _time_elapsed_row(result),
        ]
        if result["num_reindexed"] > 0:
            rows.append(_avg_per_item_row(result))
        _echo_kv_table(rows)


@app.command()
def find(
    query: str | None = typer.Option(
        None, "--query", metavar="<code>", help="Assembly code to search for."
    ),
    file: typer.FileText | None = typer.Option(
        None,
        "--file",
        metavar="<path>",
        help="File with the query, '-' for standard input.",
        encoding="utf-8",
    ),
    top_n: int | None = typer.Option(
        None, "--top-n", help="Candidates to print. Default: the 'top_n' setting."
    ),
    threshold: float | None = typer.Option(
        None,
        "--threshold",
        help="LSH similarity threshold, from 0.0 to below 0.99. "
        "Default: the 'lsh_threshold' setting.",
    ),
    no_normalization: bool = typer.Option(
        False, "--no-normalization", help="Compare registers and numbers as written."
    ),
) -> None:
    """Find the snippets most similar to a query.

    The query comes from --query, from --file ('-' reads stdin), or from
    stdin itself when neither is given and stdin is not a terminal.

    Examples:
      resembl find --query "push ebp; mov ebp, esp"
      resembl find --file routine.asm --top-n 10
      cat routine.asm | resembl --format json find
    """
    effective_top_n = top_n if top_n is not None else state.config.top_n
    effective_threshold = threshold if threshold is not None else state.config.lsh_threshold

    # The banding requires b >= 2 bands; at 128 permutations that caps the
    # buildable threshold near 0.98 (0.981 gives b=1).  Reject unbuildable
    # values up front instead of a silent zero-result build failure.
    _validate_find_params(
        effective_threshold,
        state.config.num_permutations,
        state.config.ngram_size,
        effective_top_n,
    )

    query_string: str | None = None
    if query:
        _require_query_utf8(query)
        # Single-line ';' separates statements (see
        # ``_query_inline_statements``); multi-line input keeps NASM comments.
        query_string = _query_inline_statements(query)
    elif file:
        try:
            query_string = file.read()
        except UnicodeDecodeError:
            _fail("query input is not valid UTF-8.", code=USAGE_ERROR)
        # file.read() returns str here, but ty widens FileText.read()
        # to str | None when the handle may be at EOF; _fail raises, so
        # the None case never reaches _require_query_utf8.
        if query_string is None:
            query_string = ""
        _require_query_utf8(query_string)
    elif not sys.stdin.isatty():
        # A piped or redirected query: `resembl find < snippet.asm`.  Only
        # when neither --query nor --file was given, and only off a TTY, so an
        # interactive run is never left waiting on a terminal.
        try:
            piped = sys.stdin.buffer.read().decode("utf-8")
        except UnicodeDecodeError:
            _fail("query input is not valid UTF-8.", code=USAGE_ERROR)
        _require_query_utf8(piped)
        query_string = _query_inline_statements(piped) if piped.strip() else None

    if not query_string:
        _error_print("No query provided. Use --query, --file, or stdin.")
        raise typer.Exit(code=USAGE_ERROR)

    # Fast path: if a `serve` process is running for this database, ask it
    # (~ms) instead of paying interpreter startup (~450 ms).  Falls back to
    # the in-process path when no server is reachable.
    ngram_size = state.config.ngram_size
    server_payload = _find_via_server(
        query_string,
        effective_top_n,
        effective_threshold,
        not no_normalization,
        ngram_size,
    )
    if server_payload is not None:
        _render_find_payload(server_payload, effective_threshold)
        return

    # The LSH index is built lazily (and rebuilt when threshold/permutation
    # settings change), and fingerprints may need a one-time migration
    # reindex.  Pass a progress printer in table mode so long-running
    # operations report progress (it is a no-op below 100k snippets).
    build_progress = (
        _build_progress_printer() if state.format == "table" and not state.quiet else None
    )
    if state.format == "table" and not state.quiet:
        meta = lsh_meta_get(state.session)
        num_perm = state.config.num_permutations
        if not lsh_meta_matches(meta, effective_threshold, num_perm) and _database_has_snippets():
            _echo("[dim]Building the search index[/dim]")

    try:
        num_candidates, matches = snippet_find_matches(
            state.session,
            query_string,
            effective_top_n,
            effective_threshold,
            not no_normalization,
            ngram_size=ngram_size,
            num_permutations=state.config.num_permutations,
            jaccard_weight=state.config.jaccard_weight,
            progress=build_progress,
        )
    except IndexBuildError as e:
        _error_print(str(e))
        raise typer.Exit(code=1) from e

    _render_find_payload(snippet_matches_payload(num_candidates, matches), effective_threshold)


@app.command()
def find_batch(
    file: typer.FileText = typer.Option(
        ...,
        "--file",
        metavar="<path>",
        help="File with one query per line. A line that starts with '#' is skipped.",
        encoding="utf-8",
    ),
    top_n: int | None = typer.Option(
        None, "--top-n", help="Candidates to print for each query. Default: the 'top_n' setting."
    ),
    threshold: float | None = typer.Option(
        None,
        "--threshold",
        help="LSH similarity threshold, from 0.0 to below 0.99. "
        "Default: the 'lsh_threshold' setting.",
    ),
) -> None:
    """Find the snippets most similar to each line of a file.

    The process starts and loads the index once for all queries.
    """
    effective_top_n = top_n if top_n is not None else state.config.top_n
    effective_threshold = threshold if threshold is not None else state.config.lsh_threshold
    ngram_size = state.config.ngram_size
    _validate_find_params(
        effective_threshold,
        state.config.num_permutations,
        ngram_size,
        effective_top_n,
    )

    try:
        queries = [
            line.strip() for line in file if line.strip() and not line.lstrip().startswith("#")
        ]
    except UnicodeDecodeError:
        _fail("query input is not valid UTF-8.", code=USAGE_ERROR)
    if any(0xD800 <= ord(ch) <= 0xDFFF for line in queries for ch in line):
        _fail("query input is not valid UTF-8.", code=USAGE_ERROR)
    if not queries:
        _error_print("No queries found in the file.")
        raise typer.Exit(code=USAGE_ERROR)

    results: list[dict] = []
    # Same convenience as `find --query`: single-line ';' separates
    # statements (in a multi-line batch entry ';' stays a comment).
    converted = [_query_inline_statements(raw_query) for raw_query in queries]

    # Fast path: a running `serve` process answers the whole batch in one
    # round trip with a warm index (fall back to in-process otherwise).
    server_results = _find_batch_via_server(
        converted,
        effective_top_n,
        effective_threshold,
        True,
        ngram_size,
    )
    if server_results is not None:
        results = server_results
    else:
        try:
            for query_string in converted:
                num_candidates, matches = snippet_find_matches(
                    state.session,
                    query_string,
                    effective_top_n,
                    effective_threshold,
                    ngram_size=ngram_size,
                    num_permutations=state.config.num_permutations,
                    jaccard_weight=state.config.jaccard_weight,
                )
                results.append(
                    {
                        "query": query_string,
                        **snippet_matches_payload(num_candidates, matches),
                    }
                )
        except IndexBuildError as e:
            _error_print(str(e))
            raise typer.Exit(code=1) from e

    if state.format in ("json", "csv"):
        _echo_format(results)
    else:
        for i, result in enumerate(results, 1):
            if i > 1:
                _echo("")
            lines = (line.strip() for line in terminal_text_clean(result["query"]).splitlines())
            query = "; ".join(line for line in lines if line)
            _echo(Text(f"{i}. {query}", style="bold", no_wrap=True, overflow="ellipsis"))
            if "error" in result:
                # A per-query server-side failure (isolated by /find-batch)
                # must render as that query's error, not crash the whole
                # batch on the missing payload keys.
                _emit_kept_error(result["error"])
            else:
                _render_find_payload(result, effective_threshold)


@app.command()
def search(
    pattern: str = typer.Argument(help="Text that the name contains."),
    limit: int = typer.Option(50, "--limit", help="Most results to print."),
) -> None:
    """Find snippets by name.

    Upper and lower case count as the same.

    Examples:
      resembl search memcpy
      resembl search memcpy --limit 20
      resembl --format json search memcpy
    """
    snippets = snippet_search_by_name(state.session, pattern, limit=limit)

    if state.format in ("json", "csv"):
        _echo_format([{"checksum": s.checksum, "names": s.name_list} for s in snippets])
    else:
        if not snippets and not _database_has_snippets():
            _echo(f"No snippets. {_NO_SNIPPETS_HINT}")
            return
        if not snippets:
            # Names are matched as a substring, so a miss is usually a pattern
            # the user has to shorten.
            _echo(
                f"No name contains '{_display(pattern)}'. "
                "Try a shorter pattern, or list every snippet with 'resembl list'."
            )
            return
        _echo(_snippet_table((s.checksum, s.name_list) for s in snippets))
        if len(snippets) >= limit:
            _echo(f"[dim]First {_counted(limit, 'match')}. --limit prints more.[/dim]")


@app.command()
def compare(
    checksum1: str = typer.Argument(help="Checksum of a snippet, or its first characters."),
    checksum2: str = typer.Argument(help="Checksum of the other snippet."),
) -> None:
    """Show the similarity and the differences of two snippets."""
    resolved1 = _resolve_checksum(checksum1)
    resolved2 = _resolve_checksum(checksum2)
    if not resolved1 or not resolved2:
        raise typer.Exit(code=1)

    try:
        comparison = snippet_compare(
            state.session,
            resolved1,
            resolved2,
            ngram_size=state.config.ngram_size,
            num_permutations=state.config.num_permutations,
            jaccard_weight=state.config.jaccard_weight,
        )
    except ValueError as e:
        # e.g. a corrupt fingerprint (disk rot) — report cleanly, no traceback.
        _error_print(str(e))
        raise typer.Exit(code=1) from e
    if not comparison:
        _error_print("One or both snippets could not be found.")
        raise typer.Exit(code=1)

    if state.format in ("json", "csv"):
        _echo_format(comparison)
        return

    s1 = comparison["snippet1"]
    s2 = comparison["snippet2"]
    comp = comparison["comparison"]
    weight = state.config.jaccard_weight

    table = _PlainTable(show_header=False)
    table.add_column("Key", style="dim", no_wrap=True)
    table.add_column("Checksum", no_wrap=True)
    table.add_column("Names", overflow="fold")
    for number, side in enumerate((s1, s2), 1):
        names = ", ".join(_display(name) for name in side["names"])
        table.add_row(f"Snippet {number}", side["checksum"][:12], names)
    _echo(table)
    _echo("")
    _echo_kv_table(
        [
            ("Hybrid score", f"[bold]{comp['hybrid_score']:.2f}[/bold] of 100"),
            ("  Estimated Jaccard", f"{comp['jaccard_similarity']:.2f} of 1, weight {weight:g}"),
            (
                "  Indel similarity",
                f"{comp['levenshtein_score']:.2f} of 100, weight {1 - weight:g}",
            ),
            ("", " "),
            ("Control flow", f"{comp['cfg_similarity']:.2f} of 1"),
            ("Shared normalized tokens", f"{comp['shared_normalized_tokens']:,}"),
        ]
    )
    _echo("")
    snip1 = snippet_get(state.session, resolved1)
    snip2 = snippet_get(state.session, resolved2)
    if snip1 is None or snip2 is None:
        _error_print("One or both snippets could not be found.")
        raise typer.Exit(code=1)
    diff = list(
        difflib.unified_diff(
            _code_lines(snip1.code),
            _code_lines(snip2.code),
            fromfile=s1["checksum"][:12],
            tofile=s2["checksum"][:12],
            n=3,
            lineterm="",
        )
    )
    if diff:
        _echo(Text(terminal_text_clean("\n".join(diff))))
    else:
        _echo("Both snippets have the same code.")


@app.command()
def clean(
    force: bool = _force_option(),
    backup_dir: str = _backup_dir_option("deletion"),
    no_backup: bool = _no_backup_option(),
) -> None:
    """Delete the search index and compact the database.

    The next find builds the index again.
    """
    _confirm("Drop the LSH index and vacuum the database?", force)
    _backup_before_delete(backup_dir, no_backup)
    result = db_clean(state.session)
    if state.format in ("json", "csv"):
        _echo_format(result)
    else:
        rows = []
        if result.get("vacuum_success"):
            rows.append(("Database", "vacuumed"))
        rows.append(("Index", "dropped"))
        rows.append(_time_elapsed_row(result))
        _echo_kv_table(rows)


@app.command()
def backup(
    directory: str = typer.Argument(
        help="Directory to write to. It is created when it does not exist."
    ),
    keep: int = typer.Option(7, "--keep", help="Backups to keep. Older ones are deleted."),
    force: bool = _force_option(),
    allow_shared_volume: bool = typer.Option(
        False,
        "--allow-shared-volume",
        help="Accept a directory on the volume of the database.",
    ),
) -> None:
    """Copy the database to a backup file.

    Exits with 1 when the backup is on the volume of the database, because one
    failure would take both. --allow-shared-volume accepts that.
    """
    _confirm(
        f"Write a backup to '{directory}' and delete all but the newest {keep} backups there?",
        force,
    )
    try:
        result = db_backup(state.session, directory, keep=keep)
    except (ValueError, OSError) as e:
        _error_print(f"Backup failed: {e!s}")
        raise typer.Exit(code=1) from e
    if state.format in ("json", "csv"):
        _echo_format(result)
    else:
        rows = [
            ("Backup", _display(_short_path(result["backup"]))),
            ("Snippets", f"{result['num_snippets']:,}"),
        ]
        if result.get("verified") is False:
            rows.append(("Verified", "[red]no[/red]"))
            rows.extend(("Issue", _display(issue)) for issue in result.get("verify_issues", []))
        if result.get("num_removed"):
            rows.append(("Old backups removed", f"{result['num_removed']:,}"))
        _echo_kv_table(rows)
    if result.get("manifest_written") is False or result.get("verified") is False:
        _error_print(
            "Backup file is complete but its manifest could not be "
            "written; verify-backup cannot cross-check it. Treat it as unverified."
            if result.get("manifest_written") is False
            else "Backup failed verification; treat it as unrestorable."
        )
        raise typer.Exit(code=1)
    if result.get("shared_volume"):
        if not allow_shared_volume:
            _error_print(
                "The backup is written, but it is on the volume of the database. "
                "Use a directory on another disk, or --allow-shared-volume to accept that."
            )
        else:
            err_console.print(
                "[yellow]Warning:[/yellow] The backup is on the volume of the database."
            )
        if not allow_shared_volume:
            raise typer.Exit(code=1)


def _backup_advice(issues: Sequence[str]) -> str:
    """Return the next step after a backup failed its check with *issues*."""
    if any(issue.startswith("cannot open backup") for issue in issues):
        return "Check that you may read the file."
    if all("the limit is" in issue for issue in issues):
        return "Write a new one with 'resembl backup'."
    return "Do not restore it. Check another backup."


@app.command("verify-backup")
def verify_backup_cmd(
    backup_path: str = typer.Argument(help="Backup file to check."),
    max_age_days: float | None = typer.Option(
        None,
        "--max-age-days",
        help="Fail when the backup is older than this number of days.",
    ),
) -> None:
    """Check a backup against its manifest.

    Fails when the file does not open or holds another number of snippets.
    """
    if not os.path.isfile(backup_path):
        _error_print(f"File not found: {backup_path}")
        raise typer.Exit(code=1)
    result = db_verify_backup(None, backup_path, max_age_days=max_age_days)
    if state.format in ("json", "csv"):
        _echo_format(result)
    elif result["ok"]:
        rows = [("Snippets", f"{result['num_snippets']:,}"), ("Restorable", "yes")]
        rows.extend(("Issue", _display(issue)) for issue in result["issues"])
        _echo_kv_table(rows)
    else:
        # On stderr, so --quiet keeps the reason of the exit status.
        issues = "; ".join(result["issues"])
        _error_print(f"{_short_path(backup_path)}: {issues}. {_backup_advice(result['issues'])}")
    if not result["ok"]:
        raise typer.Exit(code=1)


@app.command()
def restore(
    backup_path: str = typer.Argument(help="Backup file to restore."),
    dest: str | None = typer.Option(
        None,
        "--dest",
        metavar="<path>",
        help="Database file to write. Default: the current database.",
    ),
    force: bool = _force_option(),
) -> None:
    """Replace the database with a backup."""
    if not os.path.isfile(backup_path):
        _error_print(f"File not found: {backup_path}")
        raise typer.Exit(code=1)
    try:
        target = _db_restore_destination(backup_path, dest)
    except ValueError as e:
        _error_print(f"Restore failed: {e!s}")
        raise typer.Exit(code=1) from e
    shown = _short_path(target)
    _confirm(
        (
            f"Replace '{shown}' with '{backup_path}'?"
            if os.path.exists(target)
            else f"Restore '{backup_path}' to the new file '{shown}'?"
        ),
        force,
    )
    try:
        result = db_restore(state.session, backup_path, target)
    except (ValueError, OSError) as e:
        _error_print(f"Restore failed: {e!s}")
        raise typer.Exit(code=1) from e
    # db_restore closed the old session/engine and rebuilt them; rebind
    # state.session so the atexit closer does not touch a dead session.
    state.session = Session(get_engine())
    _bind_active_session(state.session)
    if state.format in ("json", "csv"):
        _echo_format(result)
    else:
        rows = [
            ("Restored", _display(_short_path(result["restored"]))),
            ("Snippets", f"{result['num_snippets']:,}"),
            ("Verified", "yes" if result.get("verified") else "[red]no[/red]"),
        ]
        rows.extend(("Issue", _display(i)) for i in result.get("verify_issues", []))
        _echo_kv_table(rows)
    if not result.get("verified"):
        raise typer.Exit(code=1)


@app.command()
def merge(
    source: str = typer.Argument(help="Database file, or a URL such as postgresql+pg8000://..."),
    force: bool = _force_option(),
    backup_dir: str = _backup_dir_option("merge"),
    no_backup: bool = _no_backup_option(),
) -> None:
    """Add the snippets of another resembl database to this one."""
    source_path = source
    if "://" not in source:
        source_path = os.path.abspath(source)
        if not os.path.exists(source_path):
            _error_print(f"File not found: {source_path}")
            raise typer.Exit(code=1)

    if state.format not in ("json", "csv"):
        # A full source URL may embed credentials; mask them for display.
        _echo(f"Merging from {_display(db_url_mask(source_path))}")
    _confirm(
        f"Merge snippets from '{db_url_mask(source_path)}' into the current database?",
        force,
    )
    _backup_before_delete(backup_dir, no_backup, label="Pre-merge")
    result = db_merge(state.session, source_path)

    if "error" in result:
        _error_print(str(result["error"]))
        raise typer.Exit(code=1)

    if state.format in ("json", "csv"):
        _echo_format(result)
    else:
        _echo_kv_table(
            [
                ("Snippets in source", f"{result['total_source']:,}"),
                ("Added", f"{result['added']:,}"),
                ("Names or tags added", f"{result['updated']:,}"),
                ("Already present", f"{result['skipped']:,}"),
                _time_elapsed_row(result),
            ],
        )


@name_app.command("add")
def name_add_cmd(
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
    name: str = typer.Argument(help="Name to add."),
) -> None:
    """Add a name to a snippet."""
    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)
    _apply_snippet_field_mutation(
        lambda: snippet_name_add(state.session, resolved, name, quiet=True),
        checksum=resolved,
        get_values=operator.attrgetter("name_list"),
        plural="names",
        failure_message="The name is empty. Nothing was added.",
        unchanged=f"already has the name '{_display(name.strip())}'.",
    )


@name_app.command("remove")
def name_remove_cmd(
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
    name: str = typer.Argument(help="Name to remove."),
) -> None:
    """Remove a name from a snippet."""
    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)
    _apply_snippet_field_mutation(
        lambda: snippet_name_remove(state.session, resolved, name, quiet=True),
        checksum=resolved,
        get_values=operator.attrgetter("name_list"),
        plural="names",
        failure_message=f"'{name}' is the only name of the snippet and cannot be removed.",
        unchanged=f"has no name '{_display(name.strip())}'.",
    )


@tag_app.command("add")
def tag_add_cmd(
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
    tag: str = typer.Argument(help="Tag to add."),
) -> None:
    """Add a tag to a snippet."""
    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)
    _apply_snippet_field_mutation(
        lambda: snippet_tag_add(state.session, resolved, tag, quiet=True),
        checksum=resolved,
        get_values=operator.attrgetter("tag_list"),
        plural="tags",
        failure_message="The tag is empty. Nothing was added.",
        unchanged=f"already has the tag '{_display(tag.strip())}'.",
    )


@tag_app.command("remove")
def tag_remove_cmd(
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
    tag: str = typer.Argument(help="Tag to remove."),
) -> None:
    """Remove a tag from a snippet."""
    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)
    _apply_snippet_field_mutation(
        lambda: snippet_tag_remove(state.session, resolved, tag, quiet=True),
        checksum=resolved,
        get_values=operator.attrgetter("tag_list"),
        plural="tags",
        failure_message=f"Snippet with checksum '{resolved}' not found.",
        unchanged=f"has no tag '{_display(tag.strip())}'.",
    )


@collection_app.command("create")
def collection_create_cmd(
    name: str = typer.Argument(help="Name of the collection."),
    description: str = typer.Option(
        "", "--description", "-d", metavar="<text>", help="Description of the collection."
    ),
) -> None:
    """Create a collection."""
    from .models import Collection

    # ``collection_create`` converges on a name that already exists, so probe
    # first to report which of the two happened rather than claiming a fresh
    # creation on every run.
    already_existed = Collection.get_by_name(state.session, name) is not None
    try:
        col = collection_create(state.session, name, description)
    except ValueError as e:
        _error_print(str(e))
        raise typer.Exit(code=1) from e
    except SQLAlchemyError as e:
        # Driver text carries the SQL statement and its bind parameters, which
        # must not reach the terminal; the name is the caller's own input.
        logger.error("Could not create collection %r: %s", name, e)
        _error_print(f"could not create collection '{name}'.")
        raise typer.Exit(code=1) from e
    if already_existed:
        _echo(f"Collection '[bold]{_display(col.name)}[/bold]' already exists.")
    else:
        _echo(f"Created collection '[bold]{_display(col.name)}[/bold]'.")


@collection_app.command("delete")
def collection_delete_cmd(
    name: str = typer.Argument(help="Name of the collection."),
    force: bool = _force_option(),
    backup_dir: str = _backup_dir_option("deletion"),
    no_backup: bool = _no_backup_option(),
) -> None:
    """Delete a collection and keep its snippets."""
    from .models import Collection

    if Collection.get_by_name(state.session, name) is not None:
        _confirm(f"Delete collection '{name}' and keep its snippets?", force)
        _backup_before_delete(backup_dir, no_backup)
    if collection_delete(state.session, name, quiet=True):
        _echo(f"Deleted collection '[bold]{_display(name)}[/bold]'.")
    else:
        _error_print(
            f"Collection '{name}' not found. 'resembl collection list' prints the collections."
        )
        raise typer.Exit(code=1)


@collection_app.command("list")
def collection_list_cmd() -> None:
    """List the collections."""
    cols = collection_list(state.session)
    if state.format != "table":
        # An empty list is still a document: ``{"items", "total"}`` (json) or a
        # bare header (csv), never the human "No collections found." line, which
        # a parser would choke on.
        _echo_format(cols)
        return

    if not cols:
        _echo("No collections. Create one with 'resembl collection create NAME'.")
        return

    table = _PlainTable()
    table.add_column("Name", style="bold", overflow="fold")
    table.add_column("Snippets", justify="right", no_wrap=True)
    table.add_column("Created", no_wrap=True)
    table.add_column("Description", overflow="fold")
    for col in cols:
        table.add_row(
            _display(col["name"]),
            f"{col['snippet_count']:,}",
            _format_created_at(col["created_at"], "%Y-%m-%d", state.tz),
            _display(col["description"]),
        )
    _echo(table)


@collection_app.command("show")
def collection_show_cmd(
    name: str = typer.Argument(help="Name of the collection."),
) -> None:
    """List the snippets of a collection."""
    from .models import Collection

    if state.format == "table" and Collection.get_by_name(state.session, name) is None:
        _error_print(
            f"Collection '{name}' not found. 'resembl collection list' prints the collections."
        )
        raise typer.Exit(code=1)
    if state.quiet:
        return

    batches = snippet_collection_names_stream(state.session, name)
    first_batch = next(batches, None)
    if first_batch is None:
        if state.format != "table":
            # Keep the structured forms a document even when empty.
            _echo_format([])
        else:
            _echo(f"Collection '{_display(name)}' has no snippets.")
        return

    def rows() -> Iterator[tuple[str, str]]:
        yield from first_batch
        for batch in batches:
            yield from batch

    if state.format == "json":
        _write_json_stream(
            {"checksum": checksum, "names": json.loads(raw), "collection": name}
            for checksum, raw in rows()
        )
    elif state.format == "csv":
        writer = csv.DictWriter(
            sys.stdout,
            fieldnames=["checksum", "names", "collection"],
            lineterminator=_CSV_LINETERMINATOR,
        )
        writer.writeheader()
        for checksum, raw in rows():
            writer.writerow(
                {
                    "checksum": _csv_safe(checksum),
                    "names": _csv_safe(", ".join(json.loads(raw))),
                    "collection": _csv_safe(name),
                }
            )
    else:
        # The table is built from the streamed (checksum, names) rows; the
        # ORM objects and their ``code`` strings never enter memory.
        _echo(_snippet_table((checksum, json.loads(raw)) for checksum, raw in rows()))


@collection_app.command("add")
def collection_add_cmd(
    collection_name: str = typer.Argument(metavar="name", help="Name of the collection."),
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
) -> None:
    """Add a snippet to a collection."""
    from .models import Collection

    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)
    snippet = collection_add_snippet(state.session, collection_name, resolved, quiet=True)
    if snippet:
        _echo(
            f"Added {_snippet_label(snippet.checksum, snippet.name_list)} to collection "
            f"[bold]{_display(collection_name)}[/bold]."
        )
    else:
        if not state.quiet:
            _error_print(
                f"Collection '{collection_name}' not found. Create it with "
                f"'resembl collection create {collection_name}'."
                if Collection.get_by_name(state.session, collection_name) is None
                else f"Snippet with checksum '{resolved}' not found."
            )
        raise typer.Exit(code=1)


@collection_app.command("remove")
def collection_remove_cmd(
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
) -> None:
    """Remove a snippet from its collection."""
    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)
    before = snippet_get(state.session, resolved)
    collection = before.collection if before else None
    snippet = collection_remove_snippet(state.session, resolved, quiet=True)
    if snippet:
        label = _snippet_label(snippet.checksum, snippet.name_list)
        if collection:
            _echo(f"Removed {label} from collection '[bold]{_display(collection)}[/bold]'.")
        else:
            _echo(f"S{label[1:]} is in no collection.")
    else:
        if not state.quiet:
            _error_print(f"Snippet with checksum '{resolved}' not found.")
        raise typer.Exit(code=1)


@app.command("version")
def version_cmd(
    checksum: str = typer.Argument(help="Checksum of the snippet, or its first characters."),
) -> None:
    """List the recorded versions of a snippet."""
    resolved = _resolve_checksum(checksum)
    if not resolved:
        raise typer.Exit(code=1)
    # Table renders at most a screen; cap the fetch so a long history
    # does not materialize whole just to show its first rows. JSON
    # keeps the full history (machine consumers may page it).
    versions = snippet_version_list(
        state.session,
        resolved,
        limit=50 if state.format == "table" else None,
    )

    if state.format != "table":
        _echo_format(versions)
        return

    if not versions:
        _echo("No earlier version of this snippet is stored.")
        return

    table = _PlainTable()
    table.add_column("ID", justify="right")
    table.add_column("Created", no_wrap=True)
    for v in versions:
        table.add_row(
            str(v["id"]), _format_created_at(v["created_at"], "%Y-%m-%d %H:%M:%S %z", state.tz)
        )
    _echo(table)


@config_app.command("path")
def config_path_cmd() -> None:
    """Print the path of the configuration file."""
    typer.echo(config_path_get())


@config_app.command("list")
def config_list_cmd() -> None:
    """List the settings and their values."""
    full_config = load_config()
    if state.format in ("json", "csv"):
        _echo_format(dict(full_config.items()))
    else:
        _echo_kv_table((key, str(value)) for key, value in full_config.items())


def _bad_config_key(key: str) -> NoReturn:
    """Exit with a usage error naming the valid keys."""
    _fail(
        f"Invalid configuration key: '{key}'. Valid keys: {', '.join(DEFAULTS)}.",
        code=USAGE_ERROR,
    )


@config_app.command("get")
def config_get_cmd(
    key: str = typer.Argument(help="Name of the setting."),
) -> None:
    """Print one setting."""
    if key not in DEFAULTS:
        # Same rule as `config set`: an unknown key is a typo, not a value.
        # getattr's default would have answered "None" and exited 0.
        _bad_config_key(key)
    cfg = load_config()
    value = getattr(cfg, key)
    if state.format in ("json", "csv"):
        _echo_format({key: value})
    else:
        _echo(_display(str(value)))


@config_app.command("set")
def config_set_cmd(
    key: str = typer.Argument(help="Name of the setting."),
    value: str = typer.Argument(help="New value."),
) -> None:
    """Change one setting."""
    if key not in DEFAULTS:
        _bad_config_key(key)
    default_value = DEFAULTS[key]
    try:
        typed_value: int | float | str = type(default_value)(value)
    except (TypeError, ValueError, OverflowError) as exc:
        _error_print(f"Invalid value for '{key}': expected {expected_type(key)}, got '{value}'.")
        raise typer.Exit(code=USAGE_ERROR) from exc
    # "nan"/"inf" coerce to a float cleanly but would poison every downstream
    # calculation (a NaN jaccard_weight makes every similarity score NaN), and
    # a value outside the range the code works in (ngram_size 0, threshold 5.0)
    # is a silent misconfiguration rather than a setting: reject both here,
    # with the same checker the config file is read through (config.validate_value).
    problem = validate_value(key, typed_value)
    if problem is not None:
        _error_print(f"Invalid value for '{key}': {problem}, got '{value}'.")
        raise typer.Exit(code=USAGE_ERROR)
    try:
        new_config = update_config(key, typed_value)
    except OSError as e:
        _error_print(f"cannot write the config file: {e!s}")
        raise typer.Exit(code=1) from e
    _echo(f"Set [bold]{_display(key)}[/bold] to {_display(str(new_config[key]))}.")
    state.config.update(new_config)


@config_app.command("unset")
def config_unset_cmd(
    key: str = typer.Argument(help="Name of the setting."),
) -> None:
    """Return one setting to its default."""
    if key not in DEFAULTS:
        _bad_config_key(key)
    stored = key in _read_config_dict()
    try:
        new_config = remove_config_key(key)
    except OSError as e:
        _error_print(f"cannot write the config file: {e!s}")
        raise typer.Exit(code=1) from e
    default = _display(str(DEFAULTS[key]))
    if stored:
        _echo(f"[bold]{_display(key)}[/bold] has its default again: {default}")
    else:
        _echo(f"[bold]{_display(key)}[/bold] was not set. Its default is {default}.")
    state.config.update(new_config)


def _pre_scan_output(argv: list[str]) -> None:
    """Record ``-o``/``--output`` before Typer parses the command line.

    Typer validates the whole group before invoking the eager ``-o``
    callback: an unknown option or command at the group level fails the
    parse first, so ``-o json --badflag`` never reaches ``_accept_output``
    and the JSON error envelope would not be emitted for its own usage
    error.  Scanning the leading global options here mirrors the
    ``--no-color`` pre-scan below.
    """
    argv = list(argv)
    index = 0
    while index < len(argv):
        token = argv[index]
        if token in ("-o", "--output"):
            if index + 1 < len(argv):
                value = argv[index + 1]
                if value in _OUTPUT_CHOICES:
                    _output_choice.set(value)
                index += 2
                continue
            break
        if token.startswith("--output="):
            value = token.split("=", 1)[1]
            if value in _OUTPUT_CHOICES:
                _output_choice.set(value)
            index += 1
            continue
        if token.startswith("-") and token != "-":
            # A global flag that may take a value (--format, --tz) consumes
            # the next token; other flags do not.  Only the forms that can
            # precede -o matter, and every other token ends the scan: the
            # subcommand name is not a global option.
            if token in ("--format", "--tz"):
                index += 2
                continue
            if "=" in token:
                index += 1
                continue
            index += 1
            continue
        break


def main() -> None:
    """Entry point for the resembl command line interface."""
    _pre_scan_output(sys.argv[1:])
    # Before anything is written: a locale-encoded stdout raises
    # UnicodeEncodeError on the first snippet name it cannot represent, which
    # costs the user the whole report.
    console_utf8_reconfigure()
    if "--no-color" in sys.argv:
        # --no-color has to reach typer's own renderer, not just this module's
        # consoles: the --help panel is painted before the callback runs, and
        # typer forces color whenever GITHUB_ACTIONS, FORCE_COLOR or PY_COLORS
        # is set, even into a pipe.  Reading argv here is the one point that
        # runs before the help is built.
        from typer import rich_utils

        rich_utils.FORCE_TERMINAL = False
        rich_utils.COLOR_SYSTEM = None
    if sys.platform == "win32" and not sys.stdout.isatty():
        # Typer creates a separate console for help. Like our own consoles,
        # a redirected stream must not write styles to the Win32 screen.
        from functools import partial

        from typer import rich_utils

        original = rich_utils.Console
        try:
            setattr(rich_utils, "Console", partial(original, legacy_windows=False))  # noqa: B010
            app()
        finally:
            setattr(rich_utils, "Console", original)  # noqa: B010
        return
    app()


if __name__ == "__main__":
    main()
