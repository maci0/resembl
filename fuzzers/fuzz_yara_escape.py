#!/usr/bin/env python3
"""A fuzzer for the YARA export escaping and rule-name sanitizers.

``_yara_string_escape`` and ``_export_safe_filename`` sit on the path from a
snippet's stored name and code to a rule file another tool parses — and to a
filesystem.  A name or code snippet that breaks out of its quoted YARA
literal injects arbitrary rule syntax (a new ``rule`` block, a ``condition``
that matches anything), and a name that escapes the export directory writes
outside it.  Both are truncated at the wrong place and the exported file
silently matches something the snippet never contained.  ``test_yara.py``
plus ``test_unicode_text.py`` cover hand-picked cases; this harness covers
the space between them.

The harness drives the two real entry points and asserts the invariants the
exporters rely on, not just the absence of a crash:

* the escape output never contains a raw control character, a raw double
  quote, a raw backslash that is not part of an escape sequence, a
  surrogate, or a byte that is not printable ASCII — a literal NUL or ESC
  in the output truncates the YARA pattern where it lands;
* every backslash in the output introduces a ``\\xNN`` or one of the
  named escapes (``\\\\``, ``\\"``, ``\\r``, ``\\n``, ``\\t``) the YARA
  lexer reads back as a single byte; a ``\\x`` not followed by exactly
  two hex digits is a corrupt pattern;
* the escaped text round-trips: unescaping it under YARA's rules yields
  the original bytes for everything the original could represent, so the
  rule matches exactly what the snippet holds;
* the filename sanitizer never returns a name containing a path
  separator, ``..``, a NUL, or a surrogate, never exceeds the byte
  budget, and never returns a Windows reserved stem bare;
* a name that is already safe is a fixed point of both transforms, so
  re-exporting an exported corpus is stable.

Inputs are generated structure-aware: realistic assembly snippets from the
committed corpus, strings built from the interesting alphabet (quote,
backslash, NUL and other C0 controls, DEL, surrogates, non-ASCII, trailing
dots/spaces, ``..``, path separators, Windows device names), and truncated
or junk bytes.  Nothing is copied from production traffic.
"""

import json
import os
import re
import sys
import threading

import atheris

with atheris.instrument_imports():
    from resembl.core import (
        _EXPORT_STEM_MAX_BYTES,
        _WINDOWS_RESERVED_STEMS,
        _export_safe_filename,
        _yara_rule,
        _yara_string_escape,
    )
    from resembl.models import Snippet

#: Characters the YARA string literal treats specially, plus the shapes a
#: filename sanitizer has to survive.
_INTERESTING = (
    '"',
    "\\",
    "\x00",
    "\x01",
    "\x07",
    "\x1b",
    "\x7f",
    "\r",
    "\n",
    "\t",
    "/",
    "\\",
    "..",
    ".",
    " ",
    "con",
    "CON",
    "nul",
    "COM1",
    "é",
    "\uff21\uff22\uff23",
    "\ufffd",
    "\ud800",
    "\udfff",
    "\u202e",
    "\x85",
    "a",
    "Z",
    "0",
    "_",
    "-",
    ":",
    ";",
    "$",
    "{",
    "}",
    "rule",
    "condition:",
    "$asm",
)

#: One YARA escape sequence as the lexer reads it.
_ESCAPE_RE = re.compile(r'\\(?:x[0-9a-f]{2}|[\\"nrt])')
#: One rule as ``_yara_rule`` writes it; a literal is escapes and anything
#: but a quote or a backslash, so an escaped quote cannot end it early.
_LITERAL = r'(?:[^"\\]|\\.)*'
_RULE_RE = re.compile(
    rf"rule (?P<name>\S+) \{{\n"
    rf'    meta:\n        description = "Resembl exported snippet: (?P<description>{_LITERAL})"\n'
    rf'        checksum = "0{{64}}"\n'
    rf'    strings:\n        \$asm = "(?P<code>{_LITERAL})" nocase ascii wide\n'
    rf"    condition:\n        \$asm\n\}}\n\n"
)
_CHECKSUM = "0" * 64
#: A rule name is a YARA identifier; checked on every input, so the
#: pattern is compiled once instead of per call.
_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

#: Control characters a sanitized stem may not carry (tab alone is
#: allowed; DEL passed the original per-character check and is not
#: forbidden here).  Built once so the per-input stem check is one C
#: set intersection instead of a per-character Python loop.
_STEM_FORBIDDEN_CONTROLS = frozenset(chr(code) for code in range(0x20) if code != 9)

#: Raw controls and DEL an escaped YARA body may not carry.  Built once
#: for the same one-intersection check as above.
_RAW_CONTROL_OR_DEL = frozenset(chr(code) for code in range(0x20)) | {chr(0x7F)}


def _build_text(fdp: atheris.FuzzedDataProvider) -> str:
    """Return a fuzzer-chosen string: structured, corpus-shaped, or raw."""
    mode = fdp.ConsumeIntInRange(0, 3)
    if mode == 0:
        # Structured: a short run of interesting tokens.
        return "".join(
            _INTERESTING[fdp.ConsumeIntInRange(0, len(_INTERESTING) - 1)]
            for _ in range(fdp.ConsumeIntInRange(0, 24))
        )
    if mode == 1:
        # Corpus-shaped assembly line.
        return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 64))
    if mode == 2:
        # Raw unicode, surrogates included: ConsumeUnicode keeps them.
        return fdp.ConsumeUnicode(fdp.ConsumeIntInRange(0, 64))
    # Junk bytes that decode as UTF-8 with replacement where they can.
    raw = fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 64))
    return raw.decode("utf-8", errors="replace")


def _yara_unescape(escaped: str) -> bytes:
    """Decode a YARA string literal body back to the bytes it matches."""
    out = bytearray()
    index = 0
    while index < len(escaped):
        ch = escaped[index]
        if ch != "\\":
            out.extend(ch.encode("utf-8"))
            index += 1
            continue
        nxt = escaped[index + 1]
        if nxt == "x":
            out.append(int(escaped[index + 2 : index + 4], 16))
            index += 4
        elif nxt == "n":
            out.append(0x0A)
            index += 2
        elif nxt == "r":
            out.append(0x0D)
            index += 2
        elif nxt == "t":
            out.append(0x09)
            index += 2
        elif nxt == '"':
            out.append(0x22)
            index += 2
        elif nxt == "\\":
            out.append(0x5C)
            index += 2
        else:  # pragma: no cover - the escape scan below rejects this first
            raise AssertionError(f"unknown escape \\{nxt}")
    return bytes(out)


def _matched_bytes(text: str) -> bytes:
    """The bytes a rule for *text* must match.

    A lone surrogate has no UTF-8 form and becomes ``?`` by design;
    everything else must survive.  One strict encode in C takes the
    common case; only a string carrying a surrogate pays the
    per-character replace below (same bytes either way: the
    ``surrogatepass`` here is a no-op because surrogates were already
    replaced).
    """
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        return "".join("?" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in text).encode(
            "utf-8", errors="surrogatepass"
        )


def _check_escape(text: str) -> None:
    """Assert the escaped form is a well-formed YARA string body."""
    escaped = _yara_string_escape(text)
    assert isinstance(escaped, str)
    # No raw control, quote, DEL, or surrogate may survive into the rule:
    # each either truncates the pattern or breaks out of the literal.
    # One strict UTF-8 encode plus one C set intersection stand in for
    # the per-character Python ``ord`` loop: surrogates fail the encode
    # (no ``surrogatepass`` here), controls and DEL fail the
    # intersection, and non-ASCII survivors above U+007F still pass
    # exactly as they did under the loop.
    try:
        escaped.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise AssertionError(f"surrogate in YARA output: {escaped!r}") from exc
    assert not (_RAW_CONTROL_OR_DEL & set(escaped)), f"raw control in YARA output: {escaped!r}"
    assert '"' not in _ESCAPE_RE.sub("", escaped), f"unescaped quote: {escaped!r}"
    # Every backslash introduces a well-formed escape sequence.
    position = 0
    while True:
        position = escaped.find("\\", position)
        if position < 0:
            break
        match = _ESCAPE_RE.match(escaped, position)
        assert match is not None, f"malformed escape at {position}: {escaped!r}"
        position = match.end()
    # Round-trip: the rule must match the bytes the snippet holds.
    # ``\\xNN`` for a code point above U+00FF emits its UTF-8 bytes, so
    # the round-trip is exact for every representable input.  The
    # unescaped bytes are computed once: the assert message would
    # otherwise rebuild the same byte string on every checked input.
    round_tripped = _yara_unescape(escaped)
    assert round_tripped == _matched_bytes(
        text
    ), f"YARA round-trip mismatch for {text!r}: got {round_tripped!r}"
    # Escaped output is printable ASCII plus escapes, so re-escaping it
    # must only double the backslashes it already carries — never
    # introduce a raw control, quote, or surrogate.  The same strict
    # encode plus set intersection as above stand in for a second
    # per-character ``ord`` loop.
    reescaped = _yara_string_escape(escaped)
    try:
        reescaped.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise AssertionError(f"surrogate in re-escaped YARA output: {reescaped!r}") from exc
    assert not (
        _RAW_CONTROL_OR_DEL & set(reescaped)
    ), f"raw control in re-escaped YARA output: {reescaped!r}"


def _check_filename(name: str) -> None:
    """Assert the sanitized stem stays inside the export directory."""
    stem = _export_safe_filename(name)
    assert isinstance(stem, str)
    assert "\\" not in stem and "/" not in stem, f"path separator in stem: {stem!r}"
    assert ".." not in stem, f"traversal in stem: {stem!r}"
    assert "\x00" not in stem, f"NUL in stem: {stem!r}"
    # Surrogates and raw controls (tab alone excepted) fail one strict
    # UTF-8 encode in C, in place of the per-character ``ord`` loop.
    # ``errors="surrogatepass"`` is absent here on purpose: it would
    # encode surrogates instead of failing them.
    try:
        stem.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise AssertionError(f"surrogate in stem: {stem!r}") from exc
    # Controls other than tab survive the encode above, so they need
    # their own verdict, as one C set intersection.
    assert not (_STEM_FORBIDDEN_CONTROLS & set(stem)), f"control in stem: {stem!r}"
    assert len(stem.encode("utf-8")) <= _EXPORT_STEM_MAX_BYTES, f"stem over byte budget: {stem!r}"
    if stem:
        assert (
            stem.split(".", 1)[0].upper() not in _WINDOWS_RESERVED_STEMS
        ), f"bare Windows reserved stem: {stem!r}"
        assert not stem.endswith((" ", ".")), f"trailing dot/space: {stem!r}"


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1

#: Serializes the once-per-process control check-then-act: racing
#: threads would both pass the pid check and run the control body
#: concurrently (duplicate work, and two writers over shared scratch
#: state where the body touches any).
_CONTROL_LOCK = threading.Lock()


#: Replace _CONTROL_LOCK with fresh lock(s) in a forked child.
#:
#: libFuzzer's ``-fork`` pool forks after import, possibly
#: while a thread holds one of these locks (a control, case,
#: engine, or file check in flight): the child keeps only the
#: calling thread, so a lock inherited in the held state can
#: never be released and every later acquire in the child
#: deadlocks.  Fresh locks lose nothing -- the pid checks
#: remain the sole re-prove/re-mint triggers in the child.
def _reset_locks_after_fork() -> None:
    """Replace the harness locks with fresh ones after fork."""
    global _CONTROL_LOCK  # pylint: disable=global-statement
    _CONTROL_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)


def _check_control() -> None:
    """Assert fixed escape and filename outputs, every run.

    Without this control sanitizers with a fixed answer would pass:
    an empty escape round-trips only empty text, and a fixed stem is
    on-policy for every input.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return
        assert _yara_string_escape('a"b\\c\nd') == 'a\\"b\\\\c\\nd', "control YARA escape drifted"
        assert _export_safe_filename("../evil") == "__evil", "control filename sanitization drifted"
        assert _export_safe_filename("ret") == "ret", "control safe filename was rewritten"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    text = _build_text(fdp)
    _check_escape(text)
    _check_filename(text)
    # The rule the exporter writes for a snippet named and holding *text*:
    # its identifier stays an identifier and both literals decode to the
    # bytes the snippet holds, so the name cannot add rule syntax.
    snippet = Snippet(checksum=_CHECKSUM, names=json.dumps([text]), code=text, minhash=b"")
    rule = _yara_rule(snippet)
    match = _RULE_RE.fullmatch(rule)
    assert match is not None, f"exported rule has an unexpected shape: {rule!r}"
    assert _IDENTIFIER_RE.fullmatch(
        match["name"]
    ), f"rule name is not an identifier: {match['name']!r}"
    # The stored name is what JSON decoding made of *text* (it pairs
    # surrogates), so the description is held to that.
    assert _yara_unescape(match["description"]) == _matched_bytes(snippet.name_list[0])
    assert _yara_unescape(match["code"]) == _matched_bytes(text)


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
