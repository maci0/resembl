#!/usr/bin/env python3
"""A fuzzer for the ISO 8601 instant parser and timestamp normalizer.

``parse_instant`` gates every ``created_at`` value: timestamps are
stored as aware-UTC ISO 8601 strings and ordered by string
comparison (``SnippetVersion.get_by_checksum`` relies on it), so a
value that parses but normalizes to a different ordering corrupts
the ordering silently, and a value that should parse but does not
gets left verbatim and sorts where it was written.  Imported
timestamps come from foreign databases — a merge source writes them
verbatim — so they are untrusted input.

The harness drives the real entry points and asserts the invariants
the ordering relies on, not just the absence of a crash:

* ``parse_instant`` never raises for any string: a malformed
  instant answers ``None`` and is left verbatim by
  ``timestamp_normalize``;
* a parsed instant normalizes to an aware-UTC ISO string whose
  parsed form equals the original moment, so normalization never
  fabricates or drops an offset;
* normalized values sort chronologically: for two values
  ``a <= b`` chronologically, ``normalize(a) <= normalize(b)`` as
  strings — the property the stored ordering depends on;
* a value ``parse_instant`` rejects is returned verbatim, never
  rewritten (a merge never rewrites metadata it cannot read).

Inputs are generated structure-aware: well-formed instants built
from the documented shape (extended format, each offset spelling,
fractional seconds, ``z``/``Z``), near-misses the gate must refuse
(date-only, week-date, basic-format, minute-precision, ``-00:00``),
and raw junk strings.  Seeds come from the documented timestamp
shape, not from captured traffic.
"""

import os
import sys
import threading
from datetime import UTC, datetime

import atheris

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


with atheris.instrument_imports():
    from resembl.models import parse_instant, timestamp_normalize

#: Offset spellings worth spending runs on: each documented form,
#: plus the ``-00:00`` "unknown offset" refusal shape.
_OFFSETS = ("+00:00", "-00:00", "-0000", "-00", "+05:30", "-08:00", "Z", "z", "")

#: Instant shapes the gate must refuse: none names a full instant.
_NON_INSTANTS = (
    "2024-06-01",
    "2024-W01-1",
    "20240601T100000",
    "2024-06-01T10:00",
    "2024-06-01 10:00:00-00:00",
    "2024-06-01T10:00:00-00:00",
    "not a date",
    "",
    "   ",
    "2024-13-45T99:99:99",
)


def _build_instant(fdp: atheris.FuzzedDataProvider) -> str:
    """Return one instant (or near-miss) built from *fdp*."""
    mode = fdp.ConsumeIntInRange(0, 3)
    if mode == 0:
        year = fdp.ConsumeIntInRange(1, 9999)
        month = fdp.ConsumeIntInRange(1, 12)
        day = fdp.ConsumeIntInRange(1, 28)
        hour = fdp.ConsumeIntInRange(0, 23)
        minute = fdp.ConsumeIntInRange(0, 59)
        second = fdp.ConsumeIntInRange(0, 59)
        base = f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:{second:02d}"
        if fdp.ConsumeBool():
            base += f".{fdp.ConsumeIntInRange(0, 999999):06d}"
        return base + _OFFSETS[fdp.ConsumeIntInRange(0, len(_OFFSETS) - 1)]
    if mode == 1:
        return _NON_INSTANTS[fdp.ConsumeIntInRange(0, len(_NON_INSTANTS) - 1)]
    if mode == 2:
        # A well-formed instant with one field bent: an out-of-range
        # month/day/hour the gate must refuse without raising.
        return (
            f"{fdp.ConsumeIntInRange(0, 9999):04d}-{fdp.ConsumeIntInRange(0, 99):02d}-"
            f"{fdp.ConsumeIntInRange(0, 99):02d}T{fdp.ConsumeIntInRange(0, 99):02d}:"
            f"{fdp.ConsumeIntInRange(0, 99):02d}:{fdp.ConsumeIntInRange(0, 99):02d}"
        )
    return fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 32))


def _documented_refusal(value: str) -> bool:
    """Return whether ``parse_instant`` must refuse this value.

    Mirrors the gate exactly: an ASCII-only extended shape
    ``YYYY-MM-DD[Tt ]HH:MM:SS`` (the separator may be a lowercase
    ``t`` or a space), the ``-00:00`` unknown-offset spellings, and
    whatever ``datetime.fromisoformat`` still rejects after the
    ``z``/``Z`` and lowercase-``t`` spellings are rewritten.  Anything
    else must parse; a refusal outside this set fails the run instead
    of passing as a verbatim keep, so a parser that refused one offset
    spelling (``-0000``, ``+05``, a fractional offset) cannot pass
    here on rejected draws alone.
    """
    text = value.strip()
    if not text.isascii():
        return True
    if len(text) < 19 or text[4] != "-" or text[7] != "-" or text[10] not in ("T", "t", " "):
        return True
    if text[13] != ":" or text[16] != ":":
        return True
    if text.endswith(("z", "Z")):
        text = text[:-1] + "+00:00"
    if text[10] == "t":
        text = text[:10] + "T" + text[11:]
    if text.endswith(("-00:00", "-0000", "-00", "-00:00:00")):
        return True
    try:
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is not None:
            # The UTC conversion itself can overflow (a year-1 instant
            # behind a positive offset), and the parser refuses those
            # too: mirror the conversion, not just the parse.
            moment.astimezone(UTC)
    except ValueError, OverflowError:
        return True
    return False


def _check_control() -> None:
    """Assert fixed instants parse, normalize and refuse as documented.

    Most fuzzed draws are off-shape and take the rejected-verbatim
    branch; without this control a parser that refused every value
    (and a normalizer that returned it verbatim) would pass on
    rejected fuzzed text alone, and a parser that refused every
    well-formed instant (or normalized it to a different moment)
    would pass on those inputs alone.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_PID:
            return

        parsed = parse_instant("2024-06-01T10:00:00+05:30")
        assert parsed is not None, "control instant was refused"
        normalized = timestamp_normalize("2024-06-01T10:00:00+05:30")
        assert normalized == "2024-06-01T04:30:00+00:00", "control normalization drifted"
        assert parse_instant("2024-06-01T10:00:00Z") is not None, "control instant was refused"
        assert (
            normalized == "2024-06-01T04:30:00+00:00"
        ), "control instant normalized to a different moment"
        assert parse_instant("2024-06-01") is None, "control non-instant was accepted"
        # Pin each documented spelling against a fixed literal, not
        # only against ``_documented_refusal``: the mirror in this
        # harness and the parser share the production branches, so a
        # fault that moved both (a dropped ``-0000`` refusal, a
        # ``z`` rewrite, a space-separator gate) read as agreement
        # on every fuzzed draw while these literals still failed.
        # Accepted spellings normalize to the stated UTC form; the
        # ``-00*`` unknown-offset spellings and the overflow instant
        # stay verbatim.
        for spelling, stored in (
            ("2024-06-01T10:00:00+00:00", "2024-06-01T10:00:00+00:00"),
            ("2024-06-01T10:00:00-08:00", "2024-06-01T18:00:00+00:00"),
            ("2024-06-01T10:00:00z", "2024-06-01T10:00:00+00:00"),
            ("2024-06-01t10:00:00Z", "2024-06-01T10:00:00+00:00"),
            ("2024-06-01 10:00:00+00:00", "2024-06-01T10:00:00+00:00"),
            ("2024-06-01T10:00:00", "2024-06-01T10:00:00+00:00"),
            (
                "2024-06-01T10:00:00.123456+00:00",
                "2024-06-01T10:00:00.123456+00:00",
            ),
        ):
            assert parse_instant(spelling) is not None, f"control spelling refused: {spelling!r}"
            assert (
                timestamp_normalize(spelling) == stored
            ), f"control spelling normalized wrong: {spelling!r}"
        for refused in (
            "2024-06-01T10:00:00-00:00",
            "2024-06-01T10:00:00-0000",
            "2024-06-01T10:00:00-00",
            "2024-06-01T10:00:00-00:00:00",
            "0001-01-01T00:00:00+05:30",
            "2024-06-01T10:00",
            "20240601T100000",
        ):
            assert parse_instant(refused) is None, f"control refused shape accepted: {refused!r}"
            assert (
                timestamp_normalize(refused) == refused
            ), f"control refused shape rewritten: {refused!r}"
        _CONTROL_PID = os.getpid()


def test_one_input(data):
    _check_control()
    fdp = atheris.FuzzedDataProvider(data)
    first_raw = _build_instant(fdp)
    second_raw = _build_instant(fdp)

    # Both raws are parsed and normalized once here; the ordering
    # check below reuses these results instead of re-parsing and
    # re-normalizing the same two strings.
    first_raw_parsed = parse_instant(first_raw)
    first_raw_normalized = timestamp_normalize(first_raw)
    second_raw_parsed = parse_instant(second_raw)
    second_raw_normalized = timestamp_normalize(second_raw)
    for raw, parsed, normalized in (
        (first_raw, first_raw_parsed, first_raw_normalized),
        (second_raw, second_raw_parsed, second_raw_normalized),
    ):
        if parsed is None:
            # A rejected value is returned verbatim, never rewritten.
            # The refusal must also be documented: a well-formed
            # instant turned away here would pass as a verbatim keep,
            # and the fixed controls (one ``+05:30``, one ``Z``) would
            # not see it.
            assert _documented_refusal(raw), f"undocumented refusal: {raw!r}"
            assert normalized == raw, f"rejected value rewritten: {raw!r} -> {normalized!r}"
            continue
        assert not _documented_refusal(raw), f"accepted a value that must be refused: {raw!r}"
        assert isinstance(normalized, str), f"normalized non-string: {normalized!r}"
        reparsed = parse_instant(normalized)
        assert reparsed is not None, f"normalized value does not reparse: {normalized!r}"
        # Normalization preserves the moment: the stored value names
        # the same instant, in UTC (a naive parsed value is read as
        # UTC exactly as timestamp_normalize reads it).
        parsed_dt = parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
        assert reparsed.astimezone(UTC) == parsed_dt.astimezone(
            UTC
        ), f"normalization changed the instant: {raw!r} -> {normalized!r}"

    if first_raw_parsed is not None and second_raw_parsed is not None:
        first_norm = first_raw_normalized
        second_norm = second_raw_normalized
        # The loop above already asserted each normalized value is a
        # str on this path; restating it lets the type checker narrow
        # the reused values without re-parsing or re-normalizing.
        assert isinstance(first_norm, str) and isinstance(second_norm, str)
        # String order of the stored form must match chronological
        # order — the property SnippetVersion.get_by_checksum relies on.
        first_dt = (
            first_raw_parsed
            if first_raw_parsed.tzinfo is not None
            else first_raw_parsed.replace(tzinfo=UTC)
        )
        second_dt = (
            second_raw_parsed
            if second_raw_parsed.tzinfo is not None
            else second_raw_parsed.replace(tzinfo=UTC)
        )
        # Both directions, always: a one-sided ``if first <= second``
        # check skips the assert whenever the later instant is drawn
        # first, so a normalizer that reversed stored order passed on
        # half the draw orders.  Equal instants spelled differently
        # must also normalize to equal strings, or two stored forms of
        # one moment sort apart.
        if first_dt <= second_dt:
            assert first_norm <= second_norm, (
                f"stored order disagrees with chronological order: "
                f"{first_raw!r} -> {first_norm!r}, {second_raw!r} -> {second_norm!r}"
            )
        if second_dt <= first_dt:
            assert second_norm <= first_norm, (
                f"stored order disagrees with chronological order: "
                f"{first_raw!r} -> {first_norm!r}, {second_raw!r} -> {second_norm!r}"
            )
        # Equality must match in both directions: equal instants must
        # store identically, and distinct instants must never merge
        # onto one stored string (the ``<=`` checks above pass on a
        # merge, since equal strings compare ``<=`` both ways).
        assert (first_dt == second_dt) == (first_norm == second_norm), (
            f"instant equality disagrees with stored equality: "
            f"{first_raw!r} -> {first_norm!r}, {second_raw!r} -> {second_norm!r}"
        )


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
