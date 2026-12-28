"""Thin client for ``resembl serve`` — instant warm finds.

This module deliberately imports nothing but the standard library (and
:mod:`resembl.paths`, which is itself standard-library-only) so the client
process starts in ~50 ms instead of ~450 ms.  It reads the same
``RESEMBL_DATABASE_URL`` / ``DATABASE_URL`` / ``RESEMBL_CACHE_DIR``
environment variables the CLI uses, locates the port file written by
``resembl serve``, and POSTs the query.

Usage::

    resembl serve            # once, in another terminal
    python -m resembl.find_client --query "push ebx; ret"
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
import textwrap
import threading
import tomllib
import urllib.error
import urllib.request
from typing import NoReturn, Protocol, TextIO

from .paths import (
    ascii_fold_lower,
    cache_dir_get,
    config_path_get,
    console_utf8_reconfigure,
    db_url_get,
    db_url_mask,
    server_port_parse,
    server_port_path,
    terminal_text_clean,
)
from .status_colors import TERMINAL

#: Hard ceiling on a find response the client will hold in memory.  The
#: server's own result payloads are bounded by its body cap (8 MiB for the
#: request, and the response is the matches list); 16 MiB is the documented
#: ceiling — a larger body is a misbehaving or hostile endpoint, not a
#: triage result, and reading it unbounded would let a local attacker pin
#: gigabytes via a port-file swap (see _read_bounded_response).
_MAX_RESPONSE_BYTES = 16 * 1024 * 1024

#: One process-lifetime no-proxy opener: ``build_opener`` wires a full
#: handler chain (~0.24 ms), paid per request when rebuilt.  ``ProxyHandler({})``
#: still disables proxies exactly as the per-call opener did.  Built lazily
#: so importing this module stays cheap for the thin client.
#: ``(opener, builder)`` published as one immutable tuple: a reader
#: grabs the reference atomically and can never observe an opener paired
#: with a different builder than the one that built it.  Serializes the
#: lazy build below.  ``find`` runs on one thread, but a process embedding
#: this client (tests, a wrapper) can call it from several: without the
#: lock every racer passed the ``None`` check and built its own opener
#: (measured: 8 threads, 8 builds).  The lock is construction machinery
#: only; never held across a request: the default handler chain is
#: stateless per request, so the published opener itself needs no
#: further synchronization.
# pylint: disable=invalid-name  # mutable module state, built once
_loopback_opener: tuple[urllib.request.OpenerDirector, object] | None = None
# pylint: enable=invalid-name
_loopback_opener_lock = threading.Lock()


def _loopback_opener_get() -> urllib.request.OpenerDirector:
    """Return the shared no-proxy opener, building it once.

    Loopback must not go through a proxy (``http_proxy``): the server is
    on this host, and a proxied request would either fail or send the
    corpus query to a third party.  ``ProxyHandler({})`` disables proxies.
    ``urlopen()``'s context is an SSLContext, not an opener: passing an
    opener there only wrapped it as an HTTPSHandler context, so the
    default opener's env ProxyHandler still proxied the http request.
    ``OpenerDirector.open()`` is the opener-aware path.

    The opener is rebuilt when ``urllib.request.build_opener`` itself has
    been replaced (tests patch it): identity of the builder function is
    the cache key, so a patch takes effect on the next request and the
    unpatched builder is restored afterwards without a manual reset.
    """
    global _loopback_opener
    builder = urllib.request.build_opener
    cached = _loopback_opener
    if cached is not None and cached[1] is builder:
        return cached[0]
    with _loopback_opener_lock:
        # Re-probe inside the lock: a racer that lost the build must not
        # build (or publish) a second opener for the same builder, and
        # the builder identity may have changed while this thread waited
        # for the lock.
        builder = urllib.request.build_opener
        cached = _loopback_opener
        if cached is None or cached[1] is not builder:
            cached = (builder(urllib.request.ProxyHandler({})), builder)
            _loopback_opener = cached
        return cached[0]


class _Readable(Protocol):
    def read(self, size: int, /) -> bytes: ...


def _read_bounded_response(response: _Readable, limit: int = _MAX_RESPONSE_BYTES) -> bytes:
    """Read up to *limit* bytes from *response*, refusing an oversize body.

    ``response.read()`` with no size would buffer an unbounded body
    (a hostile or compromised loopback server could stream indefinitely).
    Read in chunks and stop once the limit is exceeded, raising ValueError
    so the caller reports "server unreachable" instead of OOM.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = response.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ValueError("response exceeds size limit")
        chunks.append(chunk)
    return b"".join(chunks)


#: The find defaults this client falls back to, mirroring
#: ``ResemblConfig`` (resembl.config cannot be imported here: it pulls in
#: ``tomli_w`` and the scoring module, which this client must not pay for).
_CFG_DEFAULTS: dict[str, float] = {
    "top_n": 5,
    "lsh_threshold": 0.5,
    "ngram_size": 3,
    "num_permutations": 128,
    "jaccard_weight": 0.4,
}


def _find_payload_validate(payload: object) -> bool:
    """Return whether a find payload's columns can be rendered safely."""
    if not isinstance(payload, dict):
        return False
    candidates = payload.get("lsh_candidates")
    matches = payload.get("matches")
    if (
        not isinstance(candidates, int)
        or isinstance(candidates, bool)
        or candidates < 0
        or not isinstance(matches, list)
    ):
        return False
    for match in matches:
        if not isinstance(match, dict) or not isinstance(match.get("checksum"), str):
            return False
        names = match.get("names")
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            return False
        score = match.get("score")
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            return False
        try:
            if not math.isfinite(score):
                return False
        except OverflowError:
            return False
        # A hybrid score lives in [0, 100] (``score_hybrid`` clamps to
        # it): a payload naming -5 or 101 would render as a verdict
        # outside the scale every other producer stays inside.  ``-0.0``
        # passes this range check (it compares equal to 0.0); the text
        # renders fold it to ``0.00`` instead of printing ``-0.00``.
        if not 0.0 <= score <= 100.0:
            return False
    return True


def _load_config() -> dict:
    """Read the whole CLI config.toml, if present.

    The thin client must produce the same results as `resembl find`, which
    honors these settings — ignoring them would silently change matches.
    Returns the raw table; the caller picks the find keys (``top_n``,
    ``lsh_threshold``, ``ngram_size``, ``num_permutations``,
    ``jaccard_weight``).
    """
    path = config_path_get()
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}  # no config file: the documented default run
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, RecursionError) as exc:
        # A malformed or unreadable file must not be mistaken for an absent
        # one: the client answers on defaults, so a `top_n` the user set would
        # silently stop applying and the query would return a different result
        # set than `resembl find` on the same database.  Report it the way
        # ``resembl.config.load_config`` does and keep going.
        _message_print("Error:", f"cannot read {path}: {exc}")
        return {}


def _cfg_number[Num: (int, float)](cfg: dict, key: str, cast: type[Num]) -> Num:
    """Return *key* from *cfg* as *cast*, or the default when it is unusable.

    The config file is hand-editable, so a mistyped value must not take the
    client down: ``int(cfg.get("top_n"))`` on a quoted ``"abc"`` raised an
    uncaught ValueError traceback before the query was ever sent.  The CLI
    handles the same file the same way (warn, keep the default).

    The ``resembl.config`` loader also bounds-checks each value
    (``validate_value``: ``top_n >= 1``, ``lsh_threshold < 0.99``, ...).
    This client cannot import that module without paying for
    ``tomli_w``/``sqlmodel``, so it enforces only the low/high bounds here —
    an out-of-range value must never leave this process, where it would
    change the result set (or be refused by the server with whichever
    bound *it* enforces).
    """
    default = _CFG_DEFAULTS[key]
    value = cfg.get(key, default)
    if isinstance(value, bool) or (
        isinstance(value, str) and ascii_fold_lower(value.strip()) in ("true", "false")
    ):
        _message_print("Warning:", f"ignoring config value {key} = {value!r} (not a number)")
        return cast(default)
    try:
        number = cast(value)
    except TypeError, ValueError, OverflowError:
        _message_print("Warning:", f"ignoring config value {key} = {value!r} (not a number)")
        return cast(default)
    if cast is int and isinstance(value, float) and not float(value).is_integer():
        _message_print("Warning:", f"ignoring config value {key} = {value!r} (not an integer)")
        return cast(default)
    if not _within_bounds(key, number):
        _message_print("Warning:", f"ignoring config value {key} = {value!r} (out of range)")
        return cast(default)
    return number


def _within_bounds(key: str, number: float) -> bool:
    """True when *number* lies inside the range ``resembl.config`` enforces for *key*.

    Bounds are literals mirroring ``config.VALUE_BOUNDS`` (this module must
    stay stdlib-only and cannot import that module): ``lsh_threshold`` below
    0.99 (``THRESHOLD_MAX``, exclusive), ``num_permutations`` 2..4096
    (``scoring.MAX_NUM_PERM``), ``jaccard_weight`` 0..1, ``top_n`` /
    ``ngram_size`` at least 1.  ``test_bounds_mirror_config_value_bounds``
    fails if either side moves.
    """
    # Integers are finite; converting them to float can overflow.
    if isinstance(number, float) and not math.isfinite(number):
        return False
    if key == "lsh_threshold":
        return 0.0 <= number < 0.99
    if key == "num_permutations":
        return 2.0 <= number <= float(1 << 12)  # scoring.MAX_NUM_PERM
    if key == "jaccard_weight":
        return 0.0 <= number <= 1.0
    if key == "top_n":
        return number >= 1.0
    if key == "ngram_size":
        return 1.0 <= number <= 32.0
    return True


_VALUE_FLAGS = frozenset({"-o", "--output", "--query", "--file", "--top-n", "--threshold"})


def _schema_words(argv: list[str]) -> list[str] | None:
    """Return the words after a ``schema`` command, or None when it is not one."""
    index = 0
    while index < len(argv):
        token = argv[index]
        if token in _VALUE_FLAGS:
            index += 2
            continue
        if token.startswith("--") and "=" in token:
            index += 1
            continue
        if token in {"--json", "--no-normalization", "-h", "--help"}:
            index += 1
            continue
        if token == "schema":
            return argv[index + 1 :]
        return None
    return None


def _json_on(output: str, json_flag: bool) -> bool:
    """True when the caller asked for JSON. ``-o text`` wins over ``--json``."""
    if output == "text":
        return False
    return output == "json" or json_flag


def _output_scan(argv: list[str]) -> tuple[str, bool]:
    """Return ``(output, json_flag)`` scanned from *argv* before argparse runs.

    The last ``-o``/``--output`` (either spelling) wins, matching argparse;
    ``--json`` anywhere sets the flag.  Both pre-argparse paths (the
    ``schema`` shortcut and the parser's own error envelope) read the
    output mode from this one scan so they cannot drift apart.
    """
    output = "auto"
    for index, token in enumerate(argv):
        if token in {"-o", "--output"} and index + 1 < len(argv):
            output = argv[index + 1]
        elif token.startswith("--output="):
            output = token.split("=", 1)[1]
    return output, "--json" in argv


#: The labels of a message and their colors in the shared palette.
_LABEL_ROLES = {"Error:": "fail", "Warning:": "warn"}


def _escapes_shown(stream: TextIO) -> bool:
    """Return whether *stream* is a terminal that interprets color and dim codes."""
    return (
        stream.isatty()
        and os.name != "nt"
        and not os.environ.get("NO_COLOR")
        and os.environ.get("TERM") != "dumb"
    )


def _dim_codes(stream: TextIO) -> tuple[str, str]:
    """Return the codes around gray text on *stream*, empty where codes do not show."""
    return ("\x1b[2m", "\x1b[0m") if _escapes_shown(stream) else ("", "")


def _label_paint(label: str) -> str:
    """Return *label* in its color, as ``resembl`` prints it, or plain where codes do not show."""
    if not _escapes_shown(sys.stderr):
        return label
    rgb = bytes.fromhex(TERMINAL[_LABEL_ROLES[label]][1:])
    if os.environ.get("COLORTERM") in {"truecolor", "24bit"}:
        code = "2;" + ";".join(str(part) for part in rgb)
    else:
        # The nearest color of the 6x6x6 cube that 256-color terminals have.
        red, green, blue = (max(0, round((part - 55) / 40)) for part in rgb)
        code = f"5;{16 + 36 * red + 6 * green + blue}"
    return f"\x1b[38;{code}m{label}\x1b[0m"


def _terminal_wrap(text: str, indent: int = 0) -> str:
    """Return *text* for stderr, which on a terminal breaks between words.

    The first line starts after *indent* columns.
    """
    if not sys.stderr.isatty():
        return text
    lines = textwrap.fill(
        text,
        shutil.get_terminal_size().columns,
        initial_indent=" " * indent,
        break_long_words=False,
        break_on_hyphens=False,
    )
    return lines[indent:]


def _message_print(label: str, message: str) -> None:
    """Print *message* to stderr as a sentence after its label."""
    text = terminal_text_clean(message)
    sentence = _terminal_wrap(f"{text[:1].upper()}{text[1:].rstrip('.')}.", len(label) + 1)
    print(f"{_label_paint(label)} {sentence}", file=sys.stderr)


def _matches_print(matches: list[dict]) -> None:
    """Print the ranked matches.

    A terminal gets the columns of ``resembl find``. Redirected output keeps
    one ``rank. checksum…  names  score`` line for each match.
    """
    rows = [
        (
            str(rank),
            # ``+ 0.0`` folds a signed zero to ``0.00``: a server spelling a
            # zero score ``-0.0`` must not print a minus sign (``-0.00``).
            f"{match['score'] + 0.0:.2f}",
            terminal_text_clean(match["checksum"])[:12],
            ", ".join(terminal_text_clean(name) for name in match["names"]),
        )
        for rank, match in enumerate(matches, 1)
    ]
    if not sys.stdout.isatty():
        for rank, score, checksum, names in rows:
            print(f"{rank}. {checksum}…  {names}  {score}")
        return
    if not rows:
        return
    table = [("#", "Score", "Checksum", "Names"), *rows]
    wide = [max(len(row[column]) for row in table) for column in range(4)]
    column = sum(wide[:3]) + 6
    columns = max(shutil.get_terminal_size().columns, column + 8)
    dim, plain = _dim_codes(sys.stdout)
    for number, (rank, score, checksum, names) in enumerate(table):
        lines = textwrap.wrap(names, columns - column) or [""]
        head = f"{score:>{wide[1]}}  {checksum:<{wide[2]}}  {lines[0]}"
        if number == 0:
            print(f"{dim}{rank:>{wide[0]}}  {head}")
            print("─" * min(column + wide[3], columns) + plain)
            continue
        print(f"{dim}{rank:>{wide[0]}}{plain}  {head}")
        for line in lines[1:]:
            print(" " * column + line)


def _fail(
    message: str,
    code: int,
    *,
    json_on: bool,
    kind: str | None = None,
    hint: str = "",
) -> int:
    """Print one error. JSON mode writes the stderr envelope and returns *code*."""
    resolved = kind or ("usage" if code == 2 else "failure")
    if json_on:
        payload = {"error": {"kind": resolved, "message": message, "hint": hint}}
        sys.stderr.write(json.dumps(payload, separators=(",", ":")) + "\n")
    else:
        _message_print("Error:", message)
    return code


def _print_schema(words: list[str], *, json_on: bool) -> int:
    """Print the clispec document. No config read and no server connection."""
    from .clispec import build_find_schema

    if words and words[0] in {"-h", "--help"}:
        print(
            "usage: resembl-find schema [command]\n"
            "\nPrint the clispec 0.3 JSON document for resembl-find.\n"
            "With a command path (e.g. 'query'), only that command is included.\n"
            "\noptions:\n  -h, --help  Show this message and exit.",
        )
        return 0
    path = " ".join(words)
    document = build_find_schema(path or None)
    if path and not document["commands"]:
        return _fail(f"no command matches {path!r}", 2, json_on=json_on, kind="usage")
    sys.stdout.write(json.dumps(document, separators=(",", ":")) + "\n")
    return 0


def find_summary(matches: int, candidates: int, threshold: float) -> str:
    """Return the closing line of a result, for ``resembl find`` too.

    Every candidate gets a score and ``--top-n`` cuts the list, so the rows
    printed are the best of the candidates and not the ones that passed a test.
    """
    if not matches:
        advice = "Try a lower --threshold." if threshold > 0 else "Check the query."
        return f"No similar snippet found. {advice}"
    if matches < candidates:
        return (
            f"Showing the top {matches:,} of {candidates:,} candidates by hybrid score (0 to 100)."
        )
    noun = "candidate" if candidates == 1 else "candidates"
    return f"{candidates:,} {noun} ranked by hybrid score (0 to 100)."


def _main(argv: list[str] | None = None) -> int:
    # Match names are printed below; a locale-encoded stdout would raise
    # UnicodeEncodeError on the first one the platform's code page cannot
    # represent, losing the whole result table.
    console_utf8_reconfigure()
    args_list = list(sys.argv[1:] if argv is None else argv)
    schema_words = _schema_words(args_list)
    if schema_words is not None:
        output, json_flag = _output_scan(args_list)
        if output not in ("auto", "text", "json"):
            return _fail(
                f"--output must be one of auto, text, json, got {output!r}",
                2,
                json_on=False,
                kind="usage",
            )
        return _print_schema(schema_words, json_on=_json_on(output, json_flag))

    # JSON mode must be known before argparse reports a usage error, so
    # argparse's own error path can emit the stderr envelope instead of
    # its usage text.
    _pre_json_on = _json_on(*_output_scan(args_list))

    class _Parser(argparse.ArgumentParser):
        def error(self, message: str) -> NoReturn:
            _fail(message, 2, json_on=_pre_json_on, kind="usage")
            if not _pre_json_on:
                print("Run 'resembl-find --help' for the usage.", file=sys.stderr)
            raise SystemExit(2)

    parser = _Parser(
        prog="resembl-find",
        add_help=False,
        color=False,  # argparse paints short options green
        description=(
            "Send one query to a running 'resembl serve' and print the most similar snippets. "
            "'resembl-find schema' prints the commands and their options as JSON (clispec 0.3)."
        ),
    )
    parser.add_argument(
        "--query",
        metavar="CODE",
        help="Assembly code to search for; on one line ';' separates statements.",
    )
    parser.add_argument(
        "--file", metavar="PATH", help="File with the query, '-' for standard input."
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=None,
        metavar="N",
        help="Candidates to print. Default: the 'top_n' setting.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        metavar="N",
        help="LSH similarity threshold, from 0.0 to below 0.99. "
        "Default: the 'lsh_threshold' setting.",
    )
    parser.add_argument(
        "--no-normalization",
        action="store_true",
        help="Compare registers and numbers as written.",
    )
    parser.add_argument(
        "--output",
        "-o",
        choices=("auto", "text", "json"),
        default="auto",
        help="json prints results and errors as JSON. auto and text print a table.",
    )
    parser.add_argument("--json", action="store_true", help="The same as --output json.")
    parser.add_argument("--version", action="store_true", help="Print the version and exit.")
    parser.add_argument(
        "--quiet", "-q", action="store_true", help="Print the candidates and errors only."
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Also print the database that the query goes to.",
    )
    parser.add_argument("--help", "-h", action="help", help="Show this message and exit.")
    args = parser.parse_args(args_list)
    if args.version:
        from importlib.metadata import PackageNotFoundError, version

        try:
            version_str = version("resembl")
        except PackageNotFoundError:
            version_str = "unknown"
        print(f"resembl-find {version_str}")
        return 0
    json_on = _json_on(args.output, args.json)
    if args.verbose and not args.quiet:
        print(
            f"resembl-find: query via 127.0.0.1 port file for {db_url_mask(db_url_get())}",
            file=sys.stderr,
        )

    query = args.query
    if query is None and args.file == "-":
        try:
            query = sys.stdin.buffer.read().decode("utf-8")
        except UnicodeDecodeError:
            return _fail("query input is not valid UTF-8", 2, json_on=json_on, kind="usage")
    elif query is None and args.file:
        try:
            with open(args.file, encoding="utf-8") as f:
                query = f.read()
        except (OSError, UnicodeDecodeError) as exc:
            return _fail(f"cannot read {args.file}: {exc}", 1, json_on=json_on)
    elif query is None and not sys.stdin.isatty():
        # Same piping contract as `resembl find`: with neither --query nor
        # --file, a redirected stdin is the query.
        try:
            query = sys.stdin.buffer.read().decode("utf-8")
        except UnicodeDecodeError:
            return _fail("query input is not valid UTF-8", 2, json_on=json_on, kind="usage")
    if query and any(0xD800 <= ord(ch) <= 0xDFFF for ch in query):
        return _fail("query input is not valid UTF-8", 2, json_on=json_on, kind="usage")
    if query and ";" in query and "\n" not in query:
        query = query.replace(";", "\n")
    if not query:
        return _fail(
            "no query provided (--query, --file, or stdin)",
            2,
            json_on=json_on,
            kind="usage",
        )

    db_url = db_url_get()
    # The port file must resolve to the exact path `resembl serve` wrote.
    port_file = server_port_path(db_url, cache_dir_get())
    try:
        with open(port_file, encoding="utf-8") as f:
            port = server_port_parse(f.read())
    except OSError:
        return _fail(
            f"no server running for {db_url_mask(db_url)} (start 'resembl serve')",
            1,
            json_on=json_on,
        )
    if port is None:
        return _fail(
            f"no server running for {db_url_mask(db_url)} (start 'resembl serve')",
            1,
            json_on=json_on,
        )

    # The fallbacks below must mirror ``ResemblConfig``'s defaults
    # (resembl.config); this client stays stdlib-only and cannot import it.
    cfg = _load_config()
    effective_top_n = args.top_n if args.top_n is not None else _cfg_number(cfg, "top_n", int)
    effective_threshold = (
        args.threshold if args.threshold is not None else _cfg_number(cfg, "lsh_threshold", float)
    )
    effective_ngram = _cfg_number(cfg, "ngram_size", int)
    effective_perm = _cfg_number(cfg, "num_permutations", int)
    effective_jw = _cfg_number(cfg, "jaccard_weight", float)

    body = json.dumps(
        {
            "query": query,
            "top_n": effective_top_n,
            "threshold": effective_threshold,
            "normalize": not args.no_normalization,
            "ngram_size": effective_ngram,
            "num_permutations": effective_perm,
            "jaccard_weight": effective_jw,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/find",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with _loopback_opener_get().open(request, timeout=5) as response:
            payload = json.loads(_read_bounded_response(response).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # A 4xx answer carries the server's own JSON error envelope: report
        # it verbatim rather than the transport-level "HTTP Error 400", which
        # tells the caller nothing about which parameter was refused.
        try:
            detail = json.loads(_read_bounded_response(exc).decode("utf-8")).get("error", "")
        except ValueError, OSError, AttributeError, RecursionError:
            detail = ""
        return _fail(str(detail or exc.reason), 1, json_on=json_on)
    except (urllib.error.URLError, OSError, ValueError, RecursionError) as exc:
        return _fail(f"server unreachable: {exc}", 1, json_on=json_on)
    if not isinstance(payload, dict):
        return _fail("server returned a malformed find response", 1, json_on=json_on)
    if "error" in payload:
        return _fail(str(payload["error"]), 1, json_on=json_on)
    if not _find_payload_validate(payload):
        # Validate before text rendering or forwarding a JSON success.
        return _fail("server returned a malformed find response", 1, json_on=json_on)

    if json_on:
        print(json.dumps(payload, separators=(",", ":")))
        return 0

    _matches_print(payload["matches"])
    if not args.quiet:
        dim, plain = _dim_codes(sys.stderr) if payload["matches"] else ("", "")
        summary = _terminal_wrap(
            find_summary(len(payload["matches"]), payload["lsh_candidates"], effective_threshold)
        )
        print(f"{dim}{summary}{plain}", file=sys.stderr)
    return 0


def main() -> None:
    """Console-script entry point."""
    sys.exit(_main())


if __name__ == "__main__":
    main()
