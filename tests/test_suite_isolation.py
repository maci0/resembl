"""The suite never reads or writes the developer's own database, config or cache."""

import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing

from sqlmodel import Session, SQLModel, create_engine

from resembl.core import snippet_add

#: One shipped test that adds a snippet through the CLI.
_SHIPPED_TEST = "tests/test_cli.py::TestCLICommands::test_add_command"

# Compiled once at import: raw-string ``re.search`` pays the re-cache
# lookup on every call, as in ``tests/test_benchmark.py``'s timing patterns.
_PASSED_RE = re.compile(r"(?:^|\s)([0-9]+) passed(?:\s|,|$)")
_SKIPPED_RE = re.compile(r"(?:^|\s)([0-9]+) skipped(?:\s|,|$)")
_FAILED_RE = re.compile(r"(?:^|\s)([0-9]+) failed(?:\s|,|$)")
# The workflow-scan patterns below were raw-string ``re.search`` /
# ``re.findall`` / ``re.split`` calls inside the per-workflow and
# per-job-chunk loops: each call re-walked the re cache (and, on a
# cold cache, recompiled) for a pattern that never changes. Hoisted
# once here, like the summary patterns above; semantics unchanged.
# ``go`` as a command word, not only at a step's start: a step may
# prefix it with ``cd service &&``, an env assignment or ``env``
# (``run: cd service && go test``, ``run: GOAMD64=v3 go test``), and
# the start-anchored spelling skipped such a workflow entirely, so
# it tested the ambient ISA level under no pin at all. A comment
# naming ``go test`` also matches, which only forces the pin check
# on that workflow -- failing closed, never open. A path-prefixed
# toolchain (``run: /usr/local/go/bin/go test``, ``$GOROOT/bin/go``,
# ``GOWASM=x /opt/go/bin/go build``) drives Go exactly the same way,
# so ``/`` is a word boundary too: without it the lookbehind set was
# whitespace/separators only and a pathed ``go`` read as not driving,
# skipping the pin check while the wider level ran. Widening to ``/``
# cannot match ``xgo``/``my-go`` (those need a preceding separator
# class char, not a letter or ``-``), so prose like ``xgo test``
# stays unmatched. The global ``go -C <dir>`` flag (``go -C service
# test``, ``go -C=service build`` -- verified go1.27.4: both forms
# drive the subcommand in <dir>) sits between ``go`` and the
# subcommand, so requiring the subcommand immediately after ``go``
# read a ``go -C`` step as not driving Go at all and its workflow
# carried no pin check while it ran at the ambient level. The
# optional ``-C`` group covers both spellings; its directory token
# stops at whitespace, so ``go -C service test`` still names ``test``
# as the subcommand while ``xgo``/``my-go`` stay unmatched (the
# leading boundary is unchanged).
# The toolchain word is not only the bare ``go``: a Windows runner
# invokes ``go.exe`` (``C:\Go\bin\go.exe test``, ``.\go.exe build``
# -- the backslash is a word boundary alongside ``/``), a channel
# build invokes ``go1.27``/``go1.27.4``/``gotip``, and the compiler
# itself is invoked as ``go tool compile``/``asm``/``link`` (verified
# go1.27.4: ``GOAMD64=v3 go tool compile`` emits different object
# code than ``v1``, so it compiles at the ambient level exactly as
# ``go build`` does). ``go fix`` likewise loads and type-checks the
# packages (and compiles a ``-fixtool`` program) at the ambient
# level. Requiring the literal word ``go`` plus one of the six
# subcommands read every one of those spellings as not driving Go,
# so a workflow using it carried no pin check while it compiled at
# the ambient level -- a verdict that passes a wider-level build as
# shipped. The versioned forms require the dotted digits, so prose
# like ``go1 text`` or ``go1.28x test`` stays unmatched, as do the
# non-compiling subcommands (``doc``/``list``/``env``/``version``).
_GO_DRIVING_RE = re.compile(
    r"(?m)(?:^|[\s;&|(/\"'\\])"
    r"(?:(?:go(?:\.exe|1\.\d+(?:\.\d+)?)?|gotip)[\"']?[ \t]+"
    r"|[\"'](?:go(?:\.exe|1\.\d+(?:\.\d+)?)?|gotip)[\"'])[ \t]*"
    r"(?:-C(?:[ \t]+[^\s;&|]+|=[^\s;&|]*|[^\s;&|]+)[ \t]*)?"
    r"(?:(?:test|build|vet|run|install|generate|fix)\b"
    r"|tool[ \t]+(?:compile|asm|link)\b)"
)
# ``make`` with flags between the command word and the service
# target (``make -C service service-check``, ``make -f Makefile
# service-check``, ``make --directory=service service-check``,
# ``make -j4 service-check``, ``make -j 4 service-check``,
# ``make --jobs=4 service-check``, ``make -ks service-bench``,
# ``make --silent service-check``, ``make FOO=bar service-check``,
# ``make -fMakefile service-check``) drives the same service
# targets as a bare ``make service-*``: every flag token sits
# between ``make`` and the target, so requiring the target (or a
# ``-C``/``-f`` flag) immediately after ``make[ \t]+`` missed every
# other spelling and its workflow carried no pin check while it
# ran at the ambient level. The loop below consumes any sequence
# of make options and ``VAR=value`` assignments before the target:
# ``-C``/``--directory`` and ``-f``/``--file`` and ``-j``/``--jobs``
# take a value (glued, ``=``-joined or separate-word), other short
# options (``-k``, ``-ks``, ``-B``, ``--silent``) take none, and a
# variable assignment (``FOO=bar``) precedes the target exactly as
# a flag does. ``make[ \t]+`` (any run of blanks, including a tab)
# and the ``gmake``/quoted/pathed spellings (``/usr/bin/make``,
# ``"make"``) are the same executable, so the leading boundary
# admits ``/`` and a quote as for the ``go`` regex above; a word
# merely ending in ``make`` (``makefile``) still does not match. A
# non-service target behind the
# same flags (``make -j4 test``, ``make -C . test``) still does
# not drive: it names no Go service work.
# ``install``/``generate`` above compile Go exactly as ``build``
# does (verified go1.27.4: ``GOAMD64=v3 go install`` records
# GOAMD64=v3), so both drive; ``doc``/``list``/``env`` do not
# compile and stay uncounted. A quoted command word (``"go" test``,
# ``'go' test``) is the same executable to the shell, so a quote
# opens the boundary set exactly as ``/`` does.
_MAKE_DRIVING_RE = re.compile(
    r"(?m)(?:^|[\s;&|(])"
    r"(?:[^\s;&|\"']*/)?[\"']?g?make[\"']?[ \t]+"
    r"(?:"
    r"(?:-C|--directory)(?:=[^\s;&|]+|[ \t]+[^\s;&|]+|[^\s;&|]+)[ \t]+|"
    r"(?:-f|--file)(?:=[^\s;&|]+|[ \t]+[^\s;&|]+|[^\s;&|]+)[ \t]+|"
    r"(?:-j|--jobs)(?:=[^\s;&|]+|[ \t]+[^\s;&|]+|[^\s;&|]+)[ \t]+|"
    r"-[^\s;&|]+[ \t]+|"
    r"--[A-Za-z-]+(?:=[^\s;&|]+)?[ \t]+|"
    r"[A-Za-z_][A-Za-z0-9_]*=[^\s;&|]+[ \t]+"
    r")*"
    r"(?:service-[\w-]+|coverage)\b"
)
# Every ISA-level variable buildinfo names (GOAMD64/GOARM64/GOEXPERIMENT
# plus the other arches' GO386/GOARM/GORISCV64/GOPPC64/GOMIPS/GOMIPS64/
# GOWASM), longest first so GOARM64 wins over GOARM (and GOAMD64 over a
# shorter prefix). ``_GO_ASSIGN_RE`` covers the YAML ``VAR: value``
# spelling; ``_GO_INLINE_TOKEN_RE`` covers the shell spelling prefixing
# a ``run:`` command (``GOAMD64=v3 go test``, ``export GO386=softfloat``,
# ``GOEXPERIMENT=simd go build``), which the YAML scan alone missed: a
# workflow pinned in its env block but widened inline on the go command
# itself passed while its Go steps ran the wider level -- the workflow
# was checked, no mapping pin was found in the step, and the
# non-shipped level passed. Matching the shell assignment pins the
# value exactly where the command is driven. The inline value is a
# quoted shell word when quoted (``GOEXPERIMENT="simd"``, ``GOAMD64='v3'``
# -- stopping at the opening quote read those as the shipped empty
# level while the shell ran the wider value) and otherwise stops at
# shell separators and ``)`` (``GOAMD64=v1)`` in prose, `` `GOAMD64=v1` ``
# in a comment), and may be bare-empty (``GOEXPERIMENT=`` records no
# experiment); a trailing comma is a sentence punctuation in a comment,
# not part of a level, so it is stripped before judging. A shell
# indirection (``GOEXPERIMENT=$E``, ``GOEXPERIMENT=${E:-simd}``,
# ``GOEXPERIMENT=$(cat exp.txt)``, backticks, ``GOEXPERIMENT=''simd``)
# used to match with an empty value -- the stopping set excluded
# ``$``/backtick/quote -- and empty is the shipped level for
# GOEXPERIMENT/GOWASM, so those spellings read clean while the shell
# expanded a wider level at run time. ``_inline_isa_value`` normalizes
# them instead: only a provably empty or provably shipped literal is
# clean (see there); anything expanded is judged ``<indirect>`` and
# refused, never read as shipped.
_ISA_VARS = "GOAMD64|GOARM64|GORISCV64|GOPPC64|GOMIPS64|GOEXPERIMENT|GO386|GOMIPS|GOWASM|GOARM"
_GO_ASSIGN_RE = re.compile(rf"(?m)^(\s*)[\"']?({_ISA_VARS})[\"']?[ \t]*:[ \t]*(.+?)[ \t]*$")
# Flow-map YAML (``env: {GOAMD64: v3}``) is the same assignment as the
# block spelling above, but the line-anchored pattern never matches it:
# the key follows ``{``/``,`` mid-line, so a wider level in flow form
# passed while GitHub Actions set it. This pattern judges the token
# exactly as the inline scan judges ``$``-expanded values: only a
# provably shipped literal is clean (see ``_yaml_flow_isa_value``);
# anything expanded or composed is refused by sentinel, never skipped.
_GO_FLOW_ASSIGN_RE = re.compile(
    rf"(?<![A-Za-z0-9_\"'])[\"']?({_ISA_VARS})[\"']?[ \t]*:[ \t]*([^\s,}}\]]+)"
)


def _yaml_flow_isa_value(raw: str) -> str:
    """Normalize one flow-map value token as YAML composes it.

    A token carrying ``$`` or a backtick is expanded by the shell or
    Actions expression layer at run time (``${{ vars.LEVEL }}``,
    ``$LEVEL``): its value is whatever the runner exports, so it
    returns the ``<indirect>`` sentinel no shipped level names --
    refused for every variable, never read as the shipped-empty
    GOEXPERIMENT/GOWASM read. Otherwise the token is its quoted
    pieces joined (``"si"md`` composes to ``simd`` in YAML) and
    quote-normalized by ``_unquote``.
    """
    if "$" in raw or "`" in raw:
        return "<indirect>"
    joined = _QUOTED_PIECE_RE.sub(lambda match: match.group(0)[1:-1], raw)
    return _unquote(joined)


# The full inline token, quote pieces and shell expansions included
# (``$E``, ``${E:-simd}``, ``$(...)``, backticks, ``''simd``,
# ``"si"md``): the token runs to the next shell separator, and
# ``_inline_isa_value`` composes the quoted pieces and names any
# expansion ``<indirect>`` exactly as the shell would expand it, so an
# expanded value is judged by the sentinel, never skipped by a regex
# that stops at ``$`` and matches nothing. A bare-empty token
# (``GOEXPERIMENT= ``) still matches nothing here and is judged no
# assignment at all, which reads as shipped empty exactly as before.
_GO_INLINE_TOKEN_RE = re.compile(
    rf"(?<![A-Za-z0-9_])({_ISA_VARS})=((?:\"[^\"]*\"|'[^']*'|[^\s;&'\") ])+)"
)


def _is_go_driving(text: str) -> bool:
    """Whether *text* drives a Go build/test/analysis step.

    ``github/codeql-action/`` counts beside setup-go, ``make service-*``
    / ``make coverage`` (bare or behind ``-C``/``-f``/
    ``--directory``/``--file`` flags, ``_MAKE_DRIVING_RE``) and a
    literal ``go test|build|vet|run|install|generate``: the
    CodeQL Go leg compiles service/ with its extractor (codeql.yml
    names ``'go'`` in its matrix), so a runner exporting a wider level
    there extracts wider code than ships exactly as a ``go test`` step
    would test it. Failing closed on a Python-only CodeQL workflow
    (forced to carry the pins) costs only the pin text.
    """
    return bool(
        "actions/setup-go@" in text
        or "github/codeql-action/" in text
        or "make service-" in text
        or "make coverage" in text
        or _GO_DRIVING_RE.search(text)
        or _MAKE_DRIVING_RE.search(text)
    )


_JOB_SPLIT_RE = re.compile(r"(?m)^  (?=[\w-]+:\s*$)")

# The shipped level of every ISA variable, quote-normalized: a YAML
# ``""`` (the quoted empty a workflow env block writes for GOEXPERIMENT)
# and an inline bare empty (``GOEXPERIMENT=``) both normalize to "".
# GOWASM ships with no recorded value at all, so "" is its only clean
# level. The numeric levels (GOAMD64/GOARM64/GOARM) are judged
# numerically by ``_isa_level_is_shipped``: buildinfo reads them via
# ``parseLevel``/``atoiLevel``, so a leading-zero spelling of the
# shipped level (``GOAMD64=v01``, ``GOARM=007`` -- both verified to
# build shipped codegen on go1.27.4) is the shipped level here too,
# while ``GOARM=017`` (17, not octal 15) stays refused.
_SHIPPED_ISA = {
    "GOAMD64": "v1",
    "GOARM64": "v8.0",
    "GO386": "sse2",
    "GOARM": "7",
    "GORISCV64": "rva20u64",
    "GOPPC64": "power8",
    "GOMIPS": "hardfloat",
    "GOMIPS64": "hardfloat",
    "GOWASM": "",
    "GOEXPERIMENT": "",
}


def _isa_level_is_shipped(var: str, value: str) -> bool:
    """Whether *value* names the shipped level of *var*, numerically.

    The string variables (and the empty GOEXPERIMENT/GOWASM) compare
    exactly against ``_SHIPPED_ISA``. The numeric ones mirror
    buildinfo's ``parseLevel`` (``v<major>[.<minor>]``, absent minor
    is 0) and ``atoiLevel`` (unsigned decimal) instead: leading zeros
    carry no magnitude, so ``v01``/``007`` are the shipped ``v1``/``7``
    (the toolchain builds them as shipped codegen, verified
    go1.27.4) and ``v8``/``v8.00`` are ``v8.0`` exactly as buildinfo
    reads them. Components compare as zero-stripped digit strings,
    never via ``int()``: an arbitrarily long digit run cannot hit
    ``int``'s conversion limit or overflow, and a signed or
    non-digit component (``v-1``, ``v8.-1``) is refused, never read
    numerically -- the same fail-closed verdicts ``atoiLevel`` gives.
    """
    shipped = _SHIPPED_ISA[var]
    if var == "GOARM":
        return value.isascii() and value.isdigit() and (value.lstrip("0") or "0") == shipped
    if var in ("GOAMD64", "GOARM64"):
        # Case-insensitive "v" prefix, as buildinfo's parseLevel:
        # verified go1.27.4 builds GOAMD64=V1/V01 instruction-
        # identical to v1 and records it verbatim, so V1 is the
        # shipped level here too (V2 still parses as major 2 and
        # is refused; GOARM64=V8.0 is rejected by the toolchain
        # outright, so no recorded build carries it).
        if not value.startswith(("v", "V")):
            return False
        major, dot, minor = value[1:].partition(".")
        if not (major.isascii() and major.isdigit()):
            return False
        if dot and not (minor.isascii() and minor.isdigit()):
            return False
        ship_major, _, ship_minor = shipped[1:].partition(".")
        return (major.lstrip("0") or "0") == ship_major and (
            (minor.lstrip("0") or "0") if dot else "0"
        ) == (ship_minor or "0")
    return value == shipped


def _unquote(value: str) -> str:
    """Normalize one scanned level value to the value the runner sets.

    Surrounding whitespace and one matching pair of quotes come off.
    A YAML trailing comment comes off too: in a block mapping
    (``GOAMD64: v1 # pinned``) the parser sets ``v1``, so judging
    the comment as part of the level refused the shipped pin --
    while the flow spelling of the same assignment
    (``{GOAMD64: v1}``) tokenized at the space and read shipped.
    The comment cut is a space followed by ``#`` outside quotes
    (``v1#x`` keeps its ``#``, and a quoted ``"v1 # x"`` keeps the
    ``#`` inside the quotes); a quoted scalar followed by a comment
    (``"v1" # pinned``) keeps only the quoted part. Inline shell
    tokens carry no whitespace, so the cut never fires there.
    """
    value = value.strip()
    if len(value) >= 2 and value[0] in "\"'":
        closing = value.find(value[0], 1)
        if closing != -1:
            remainder = value[closing + 1 :].strip()
            if not remainder or remainder.startswith("#"):
                return value[1:closing]
    else:
        comment = value.find(" #")
        if comment != -1:
            value = value[:comment].rstrip()
    value = value.rstrip(",")
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


#: Quoted pieces of one inline shell token, compiled once: a raw
#: ``re.sub`` pattern re-walked the re cache (and recompiled cold) on
#: every assignment of every workflow the pin test scans, for a
#: pattern that never changes. Semantics unchanged.
_QUOTED_PIECE_RE = re.compile(r'"[^"]*"|\'[^\']*\'')


def _inline_isa_value(_var: str, raw: str) -> str:
    """Normalize one inline ``VAR=value`` token as the shell composes it.

    A token carrying ``$`` or a backtick expands at run time: its
    value is whatever the runner exports (``GOEXPERIMENT=$E``,
    ``GOEXPERIMENT=${E:-simd}``, ``GOEXPERIMENT=$(cat exp.txt)``), and
    nothing here proves it empty, so it returns the ``<indirect>``
    sentinel no shipped level names -- refused for every variable,
    never read as the shipped-empty GOEXPERIMENT/GOWASM read. A token
    without expansion is its quoted pieces joined (``''simd`` and
    ``"si"md`` compose to ``simd`` in the shell, so stripping one
    outer pair judged them by a fragment), then quote-normalized by
    ``_unquote``. ``raw`` is the whole token, so a ``$`` inside
    quotes (``"$E"``) is indirect too.
    """
    if "$" in raw or "`" in raw:
        return "<indirect>"
    joined = _QUOTED_PIECE_RE.sub(lambda match: match.group(0)[1:-1], raw)
    return _unquote(joined)


def _held_open(path: str) -> bool:
    """Whether this process has *path* open.

    Reads ``/proc/self/fd`` where it exists. Where it does not (macOS,
    Windows), the check cannot run, so it *raises* instead of returning
    False: a vacuous False passed the leak verdict on platforms that
    cannot measure it, i.e. silently decided nothing. Failing closed
    with a named skip-worthy error makes the unmeasured platform
    visible in the verdict. The caller below converts this to a skip
    only where the platform truly has no /proc; on Linux the check
    itself runs.
    """
    fds = "/proc/self/fd"
    if not os.path.isdir(fds):
        raise RuntimeError(f"cannot check open handles: {fds} unavailable on this platform")
    target = os.path.realpath(path)
    for fd in os.listdir(fds):
        try:
            link = os.readlink(os.path.join(fds, fd))
        except OSError:  # the fd closed (or was listdir's own) between listing and reading
            continue
        # Fast path: the link target is usually already absolute and
        # canonical, so compare before paying a stat per fd.  Deleted
        # suffixes (``path (deleted)``) cannot be the live database.
        if link == target:
            return True
        if link.endswith(" (deleted)"):
            continue
        if os.path.realpath(link) == target:
            return True
    return False


class TestWorkflowGoIsaPins(unittest.TestCase):
    def test_every_go_driving_workflow_pins_the_shipped_isa_level(self):
        """Every workflow that drives Go names the shipped ISA level.

        The shipped Go level is GOAMD64=v1/GOARM64=v8.0 with no
        experiment (service.yml, the Dockerfile and the Makefile
        artifact builds name it). tests.yml and coverage.yml run the
        same suite, which drives `make service-test-one` and a direct
        `go test` for the runtime attestation; the direct call
        inherits the workflow env, so a workflow without the pin
        tests whatever the runner exports -- wider code or a simd
        build -- while reading as the shipped level. A widened
        spelling is refused elsewhere, but a dropped pin reopens the
        ambient env silently, so presence is asserted here. Each
        checked workflow must also drive Go, or the pin would read
        as coverage of nothing.
        """
        from pathlib import Path

        # GitHub Actions accepts both ``.yml`` and ``.yaml`` workflow
        # filenames: globbing only ``*.yml`` silently dropped a
        # ``.yaml`` Go-driving workflow (``checked`` still passed on
        # the remaining ``.yml`` files) while its steps ran at the
        # ambient ISA level under no pin.
        _wf_dir = Path(__file__).resolve().parent.parent / ".github" / "workflows"
        workflows = sorted({*_wf_dir.glob("*.yml"), *_wf_dir.glob("*.yaml")})
        checked = 0
        for workflow in workflows:
            text = workflow.read_text(encoding="utf-8")
            # A workflow can drive Go without the setup-go action: a
            # ``run:`` step invoking ``go``/``make service-*`` on a
            # runner that happens to carry a Go toolchain tests the
            # ambient ISA level, exactly the hole the pin exists to
            # close. ``setup-go`` is only one spelling of driving Go;
            # gate on Go-driving steps (``go test``/``go build``/
            # ``go vet``/``go run``, ``make service-*``/``make coverage``
            # -- every ``make service-*`` target, bench included: a
            # ``make service-check``/``service-test-one``-only gate
            # skipped a workflow whose only Go step was a timed
            # ``make service-bench`` run, so its figure read as the
            # shipped level's while the workflow carried no pin at
            # all -- or the setup-go action itself), never on the
            # action alone.
            _go_driving = _is_go_driving(text)
            if not _go_driving:
                continue
            checked += 1
            for needle in ("  GOAMD64: v1\n", "  GOARM64: v8.0\n", '  GOEXPERIMENT: ""\n'):
                with self.subTest(workflow=workflow.name, needle=needle.strip()):
                    self.assertIn(needle, text)
            # Presence alone lets a second, wider assignment anywhere
            # in the same workflow (a job-level env overriding the
            # workflow pin) pass while its Go steps run the wider
            # level. Every ISA assignment in a Go-driving workflow
            # must name the shipped level, in either spelling: the
            # YAML ``VAR: value`` env form covering every arch's level
            # variable buildinfo judges (GO386/GOARM/GORISCV64/GOPPC64/
            # GOMIPS/GOMIPS64/GOWASM included, not only amd64/arm64),
            # and the inline shell ``VAR=value`` form prefixing a
            # ``run:`` go/make command, which overrides the env pin
            # for that one step while the env block still reads clean.
            # Numeric levels judge numerically (see _isa_level_is_shipped):
            # GOARM's padded 07 (and 007) is the shipped 7, GOAMD64's v01
            # is the shipped v1, exactly as buildinfo reads them.
            for _indent, var, value in _GO_ASSIGN_RE.findall(text):
                stripped_value = _unquote(value)
                with self.subTest(workflow=workflow.name, assignment=f"{var}={stripped_value}"):
                    self.assertTrue(
                        _isa_level_is_shipped(var, stripped_value),
                        f"{workflow.name}: {var}={stripped_value!r} widens the shipped level",
                    )
            # Inline shell assignments are collected once and judged
            # here: the separate "pin each inline value" pass below
            # re-judged this same list (the same texts, the same
            # _unquote, the same shipped table), so each workflow
            # paid the regex scan and every subTest twice for one
            # verdict. The subTest label stays "inline" (the later
            # pass's label) so a failure still names the inline
            # spelling it came from.
            for var, value in _GO_INLINE_TOKEN_RE.findall(text):
                # A trailing comma is YAML comment punctuation
                # (``GOAMD64=v1, GOARM64=v8.0`` in prose), not part of
                # the level; ``_inline_isa_value`` strips it (via
                # ``_unquote``) before judging, and reads an expanded
                # or composed token (``$E``, ``$(...)``, ``''simd``)
                # as the ``<indirect>`` sentinel rather than the
                # empty fragment it used to judge: that fragment read
                # as the shipped empty GOEXPERIMENT while the shell
                # ran the wider level. ``GOEXPERIMENT=""`` still
                # reads as the shipped empty.
                stripped_value = _inline_isa_value(var, value)
                with self.subTest(workflow=workflow.name, inline=f"{var}={stripped_value}"):
                    self.assertTrue(
                        _isa_level_is_shipped(var, stripped_value),
                        f"{workflow.name}: inline {var}={stripped_value!r} "
                        "widens the shipped level",
                    )
            # Flow-map YAML assignments (``env: {GOAMD64: v3}``) are the
            # same env spelling as the block form, but the line-anchored
            # scan never matches a key following ``{``/``,`` mid-line, so
            # a wider flow level passed while Actions set it. Judge each
            # flow token by the shipped table via the same sentinel rule
            # as the inline scan: expanded values refuse, literals pin.
            for var, value in _GO_FLOW_ASSIGN_RE.findall(text):
                stripped_value = _yaml_flow_isa_value(value)
                with self.subTest(workflow=workflow.name, flow=f"{var}={stripped_value}"):
                    self.assertTrue(
                        _isa_level_is_shipped(var, stripped_value),
                        f"{workflow.name}: flow {var}={stripped_value!r} "
                        "widens the shipped level",
                    )
            # Every job that drives Go must itself or its workflow
            # carry all three pins before its go/make-service steps:
            # a second job without env inherits only the workflow
            # `env:` block, which text presence above cannot prove
            # covers it (an env block scoped wrongly, or a job added
            # under a `jobs:` sibling, reopens the ambient env for
            # that job alone). Split on top-level job keys and
            # require, per Go-installing job, either the workflow pin
            # text at top level or all three pins inside the job.
            workflow_env = text.split("jobs:", 1)[0]
            has_workflow_pin = all(
                needle.strip() in workflow_env
                for needle in ("GOAMD64: v1", "GOARM64: v8.0", 'GOEXPERIMENT: ""')
            )
            jobs_text = text.split(chr(10) + "jobs:", 1)[1] if chr(10) + "jobs:" in text else ""
            job_chunks = _JOB_SPLIT_RE.split(jobs_text)
            go_chunks = 0
            for chunk in job_chunks:
                if not _is_go_driving(chunk):
                    continue
                go_chunks += 1
                with self.subTest(workflow=workflow.name, job_pin="per-job shipped level"):
                    if has_workflow_pin:
                        continue
                    for needle in ("GOAMD64: v1", "GOARM64: v8.0", 'GOEXPERIMENT: ""'):
                        self.assertIn(needle, chunk)
            # Per-workflow floor: the pin checks above run inside the
            # chunk loop, so a split that matched no Go-driving chunk
            # (a renamed job, a ``jobs:`` spelling the splitter missed)
            # passed this workflow on the workflow-level needle and
            # other workflows' chunks alone.
            self.assertGreater(
                go_chunks, 0, f"{workflow.name}: no Go-driving job chunk was checked"
            )
            with self.subTest(workflow=workflow.name, needle="go-driving run"):
                self.assertTrue(
                    "pytest" in text
                    or "make coverage" in text
                    or "make service-" in text
                    or "github/codeql-action/" in text,
                    "pins the ISA level but never drives Go",
                )
            # (Inline shell assignments were pinned in the single
            # pass above; a second identical scan here judged the
            # same texts against the same table for nothing.)
        self.assertGreater(checked, 0, "no workflow installs Go")


class TestWorkflowGoIsaPinParsing(unittest.TestCase):
    """Quoted inline ISA assignments and CodeQL Go extraction.

    The inline regex stopped at the opening quote, so
    ``GOEXPERIMENT="simd" go test`` read as the shipped empty level
    and ``GOAMD64="v3"`` read as empty (not ``v1``) -- both evaded
    the pin while the shell ran the wider value. CodeQL's Go leg
    compiles service/ with its extractor but never matched the
    Go-driving gate, so its env pin was never required.
    """

    def test_quoted_inline_assignments_name_their_value(self):
        cases = {
            'GOEXPERIMENT="simd" go test ./...': ("GOEXPERIMENT", "simd"),
            "GOAMD64='v3' go test ./...": ("GOAMD64", "v3"),
            'GOAMD64="v1" go test ./...': ("GOAMD64", "v1"),
            'GOWASM="satconv" go vet ./...': ("GOWASM", "satconv"),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                matches = _GO_INLINE_TOKEN_RE.findall(text)
                self.assertEqual(len(matches), 1, text)
                var, value = matches[0]
                self.assertEqual(var, expected[0])
                self.assertEqual(_inline_isa_value(var, value), expected[1])

    def test_indirect_and_composed_inline_assignments_are_not_shipped(self):
        """A shell-expanded level is not the shipped level.

        ``GOEXPERIMENT=$E`` / ``${E:-simd}`` / ``$(cat exp.txt)`` /
        backticks tokenize with an empty value, and empty is
        GOEXPERIMENT's shipped level, so the judged fragment read
        clean while the shell expanded a wider level at run time.
        Quote concatenation (``''simd``, ``"si"md``) composes to
        ``simd`` in the shell but judged by its first fragment.
        Composition and expansion both refuse (``<indirect>`` names
        no shipped level); a provably empty literal still reads as
        shipped. Planted fault: judging the raw first fragment
        instead of composing/indirect makes every case below read
        shipped and this test fails.
        """
        cases = {
            "GOEXPERIMENT=$E go test ./...": ("GOEXPERIMENT", "<indirect>"),
            "GOEXPERIMENT=${E:-simd} go test ./...": ("GOEXPERIMENT", "<indirect>"),
            "GOEXPERIMENT=$(cat exp.txt) go test ./...": ("GOEXPERIMENT", "<indirect>"),
            "GOEXPERIMENT=`echo simd` go test ./...": ("GOEXPERIMENT", "<indirect>"),
            'GOEXPERIMENT="$E" go test ./...': ("GOEXPERIMENT", "<indirect>"),
            "GOEXPERIMENT=''simd go test ./...": ("GOEXPERIMENT", "simd"),
            'GOEXPERIMENT="si"md go test ./...': ("GOEXPERIMENT", "simd"),
            "GOWASM=$WASM go vet ./...": ("GOWASM", "<indirect>"),
            "GOAMD64=$L go test ./...": ("GOAMD64", "<indirect>"),
            "GOEXPERIMENT= go test ./...": ("GOEXPERIMENT", ""),
            'GOEXPERIMENT="" go test ./...': ("GOEXPERIMENT", ""),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                matches = _GO_INLINE_TOKEN_RE.findall(text)
                if expected[1] == "" and text.startswith(("GOEXPERIMENT= ",)):
                    self.assertEqual(matches, [])
                    continue
                self.assertEqual(len(matches), 1, text)
                var, value = matches[0]
                self.assertEqual(var, expected[0])
                judged = _inline_isa_value(var, value)
                self.assertEqual(judged, expected[1])
                if expected[1] == "<indirect>":
                    self.assertNotEqual(judged, _SHIPPED_ISA[var])

    def test_quoted_yaml_env_keys_name_their_value(self):
        """A quoted env key (``"GOAMD64": v3``) is the same assignment.

        YAML permits quoted mapping keys; the assignment regex
        anchored the bare name, so a quoted wider level matched
        nothing and read clean while GitHub Actions set it. Single-
        and double-quoted keys, and space before the colon, judge by
        the same shipped table; a prefixed name (``XGOAMD64``) is not
        this variable and still matches nothing.
        """
        cases = {
            '  "GOAMD64": v3\n': ("GOAMD64", "v3"),
            "  'GOEXPERIMENT': simd\n": ("GOEXPERIMENT", "simd"),
            '  "GOAMD64" : v3\n': ("GOAMD64", "v3"),
            "  GOAMD64: v3\n": ("GOAMD64", "v3"),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                matches = _GO_ASSIGN_RE.findall(text)
                self.assertEqual(len(matches), 1, text)
                _indent, var, value = matches[0]
                self.assertEqual(var, expected[0])
                self.assertEqual(_unquote(value), expected[1])
        self.assertEqual(_GO_ASSIGN_RE.findall('  "XGOAMD64": v3\n'), [])

    def test_yaml_trailing_comment_is_not_part_of_the_level(self):
        """A block-mapping trailing comment is not part of the value.

        YAML sets ``v1`` for ``GOAMD64: v1 # pinned`` (the comment
        follows a separation space), so the block scan must judge
        ``v1`` -- judging ``v1 # pinned`` refused the shipped pin
        while the flow spelling ``{GOAMD64: v1}``, tokenized at the
        space, read shipped: the same assignment, two verdicts. A
        ``#`` with no preceding space stays in the value
        (``v1#x``), and a ``#`` inside quotes stays in the quoted
        value (``"v1 # x"``), exactly as YAML parses them; a widened
        level stays widened behind its comment. Planted fault:
        keeping the comment in the judged value makes every shipped
        case below read widened and this test fails.
        """
        shipped = {
            "  GOAMD64: v1 # pinned\n": ("GOAMD64", "v1"),
            '  GOAMD64: "v1" # pinned\n': ("GOAMD64", "v1"),
            "  GOAMD64: 'v1' # pinned\n": ("GOAMD64", "v1"),
            '  GOEXPERIMENT: "" # empty\n': ("GOEXPERIMENT", ""),
            "  GOARM: 007 # pinned\n": ("GOARM", "007"),
        }
        for text, expected in shipped.items():
            with self.subTest(text=text):
                matches = _GO_ASSIGN_RE.findall(text)
                self.assertEqual(len(matches), 1, text)
                _indent, var, value = matches[0]
                self.assertEqual(var, expected[0])
                unquoted = _unquote(value)
                self.assertEqual(unquoted, expected[1])
                self.assertTrue(_isa_level_is_shipped(var, unquoted), text)
        widened = {
            "  GOAMD64: v3 # pinned\n": ("GOAMD64", "v3"),
            '  GOAMD64: "v1 # not a comment"\n': ("GOAMD64", "v1 # not a comment"),
            "  GOAMD64: v1#notcomment\n": ("GOAMD64", "v1#notcomment"),
            "  GOEXPERIMENT: simd # c\n": ("GOEXPERIMENT", "simd"),
        }
        for text, expected in widened.items():
            with self.subTest(text=text):
                matches = _GO_ASSIGN_RE.findall(text)
                self.assertEqual(len(matches), 1, text)
                _indent, var, value = matches[0]
                unquoted = _unquote(value)
                self.assertEqual((var, unquoted), expected)
                self.assertFalse(_isa_level_is_shipped(var, unquoted), text)

    def test_padded_numeric_levels_name_the_shipped_level(self):
        """Leading-zero spellings of a numeric level are that level.

        String comparison refused ``GOARM=007`` and ``GOAMD64=v01``
        -- both verified to build shipped codegen on go1.27.4 and to
        read clean in buildinfo's numeric ``parseLevel``/``atoiLevel``
        -- so a workflow pinning the shipped level in padded form
        failed this suite while running the shipped level. The
        numeric judge mirrors buildinfo: padding is magnitude-free,
        an absent minor is 0 (``v8`` is ``v8.0``), a signed or
        non-digit component never reads numerically (``v-1``,
        ``v8.-1``), and the decimal parse makes ``017`` seventeen,
        not octal fifteen -- still refused. A digit run past
        ``int``'s conversion limit compares by stripped string, so
        it refuses (or accepts a padded shipped level) instead of
        raising. Planted fault: judging by string equality makes
        every padded case below read widened and this test fails.
        The go tool accepts and records ``GOAMD64=v01``,
        ``GOARM64=v8.00`` and ``GOARM=007`` verbatim and builds the
        shipped level with them, so a padded spelling of the shipped
        number is the shipped level, not a wider one -- string
        equality refused them while buildinfo read them shipped, the
        same level judged two ways across the gate. ``<indirect>``
        is refused for every variable.
        """
        shipped_cases = [
            ("GOARM", "7"),
            ("GOARM", "07"),
            ("GOARM", "007"),
            ("GOARM", "0007"),
            ("GOARM", "0" * 5000 + "7"),
            ("GOAMD64", "v1"),
            ("GOAMD64", "v01"),
            ("GOAMD64", "v001"),
            ("GOAMD64", "v1.0"),
            ("GOAMD64", "v1.00"),
            ("GOAMD64", "V1"),
            ("GOAMD64", "V01"),
            ("GOAMD64", "V1.0"),
            ("GOAMD64", "v" + "0" * 5000 + "1"),
            ("GOARM64", "v8.0"),
            ("GOARM64", "v8.00"),
            ("GOARM64", "v8"),
            ("GOARM64", "v08.0"),
            ("GO386", "sse2"),
            ("GOEXPERIMENT", ""),
            ("GOWASM", ""),
        ]
        for var, value in shipped_cases:
            with self.subTest(var=var, value=value[:20]):
                self.assertTrue(_isa_level_is_shipped(var, value), f"{var}={value[:20]!r}")
        widened_cases = [
            ("GOARM", "017"),
            ("GOARM", "5"),
            ("GOARM", "0" * 5000 + "17"),
            ("GOARM", "-7"),
            ("GOARM", "+7"),
            ("GOARM", "7.0"),
            ("GOAMD64", "v10"),
            ("GOAMD64", "v1.1"),
            ("GOAMD64", "v01.1"),
            ("GOAMD64", "v-1"),
            ("GOAMD64", "v+1"),
            ("GOAMD64", "v02"),
            ("GOAMD64", "V2"),
            ("GOAMD64", "V3"),
            ("GOAMD64", "v1."),
            ("GOAMD64", "<indirect>"),
            ("GOARM64", "v8.-1"),
            ("GOARM64", "v8."),
            ("GOARM64", "v8.0.1"),
            ("GOARM64", "v08.1"),
            ("GOARM64", "v8.01"),
            ("GOARM64", "v9.0"),
            ("GOARM", "008"),
            ("GOARM64", "v8.0,lse"),
            ("GOARM64", "v8.0,crypto"),
            ("GOARM64", "v8.00,lse"),
            ("GOARM", "7,hardfloat"),
            ("GOARM", "7,softfloat"),
            ("GOARM", "07,hardfloat"),
            ("GO386", "softfloat"),
            ("GO386", "sse3"),
            ("GOEXPERIMENT", "simd"),
            ("GOWASM", "satconv"),
        ]
        for var, value in widened_cases:
            with self.subTest(var=var, value=value[:20]):
                self.assertFalse(_isa_level_is_shipped(var, value), f"{var}={value[:20]!r}")

    def test_pathed_go_toolchain_counts_as_go_driving(self):
        """``/usr/local/go/bin/go test`` drives Go like bare ``go test``.

        The boundary set was whitespace/separators only, so a
        path-prefixed toolchain (absolute, ``$GOROOT/bin/go``, or
        after an inline assignment) read as not driving and its
        workflow carried no pin check while the wider level ran.
        ``/`` is a boundary; ``xgo``/``my-go`` still are not.
        """
        for text in (
            "run: /usr/local/go/bin/go test ./...",
            "run: $GOROOT/bin/go test ./...",
            "run: GOWASM=x /opt/go/bin/go build ./...",
            "run: ./bin/go vet ./...",
        ):
            with self.subTest(text=text):
                self.assertTrue(_is_go_driving(text), text)
        self.assertFalse(_is_go_driving("run: xgo test ./..."), "xgo is not the go tool")

    def test_go_c_flag_counts_as_go_driving(self):
        """``go -C <dir> test`` drives Go like bare ``go test``.

        The global ``-C`` flag sits between ``go`` and the subcommand
        (``go -C service test``, ``go -C=service build``, beside an
        inline level assignment), so requiring the subcommand right
        after ``go`` read a ``go -C`` step as not driving at all and
        its workflow carried no ISA-pin check while it ran at the
        ambient level. ``xgo``/``my-go`` still do not drive.
        """
        for text in (
            "run: go -C service test ./...",
            "run: go -C=service build ./...",
            "run: go -C service vet ./...",
            "run: go -C service run ./cmd/...",
            "run: GOAMD64=v3 go -C service test ./...",
            "run: cd service && go -C . test ./...",
        ):
            with self.subTest(text=text):
                self.assertTrue(_is_go_driving(text), text)
        self.assertFalse(_is_go_driving("run: xgo test ./..."), "xgo is not the go tool")
        self.assertFalse(_is_go_driving("run: my-go test ./..."), "my-go is not the go tool")

    def test_install_and_generate_and_quoted_go_count_as_go_driving(self):
        """``go install``/``go generate``/quoted ``go`` drive Go.

        ``install`` compiles packages and dependencies exactly as
        ``build`` does (verified go1.27.4: ``GOAMD64=v3 go install``
        records GOAMD64=v3) and ``generate`` compiles and runs the
        generator program, so both ran at the ambient ISA level
        under no pin when only ``test|build|vet|run`` counted. A
        quoted command word (``"go" test``, ``'go' test``) is the
        same executable to the shell, so the quote opens the
        boundary and closes the word. Non-compiling subcommands
        (``doc``/``list``/``env``) still do not drive, and
        ``xgo``/``my-go`` inside quotes still are not the go tool.
        Planted fault: dropping ``install|generate`` or the quote
        boundary makes the driving cases below read not-driving
        and this test fails.
        """
        for text in (
            "run: go install ./...",
            "run: go generate ./...",
            "run: go -C service install ./...",
            "run: GOAMD64=v3 go install ./...",
            'run: "go" test ./...',
            "run: 'go' test ./...",
            'run: "go install" ./...',
        ):
            with self.subTest(text=text):
                self.assertTrue(_is_go_driving(text), text)
        for text in (
            "run: go doc fmt",
            "run: go list ./...",
            "run: go env -w GOAMD64=v3",
            'run: "xgo" test ./...',
            "run: 'my-go' test ./...",
        ):
            with self.subTest(text=text):
                self.assertFalse(_is_go_driving(text), text)

    def test_versioned_and_tool_go_spellings_count_as_go_driving(self):
        """``go.exe``/``go1.27``/``gotip``/``go tool compile`` drive Go.

        A Windows runner invokes ``go.exe`` (``C:\\Go\\bin\\go.exe
        test``, ``.\\go.exe build``), a channel build invokes
        ``go1.27``/``go1.27.4``/``gotip``, ``go tool
        compile``/``asm``/``link`` is the compiler/assembler/linker
        itself (verified go1.27.4: ``GOAMD64=v3 go tool compile``
        emits different object code than ``v1``), and ``go fix``
        loads and type-checks the packages at the ambient level.
        Requiring the literal word ``go`` plus a bare subcommand
        read every one as not driving, so a workflow using it
        carried no pin check while it compiled at the ambient
        level. The dotted digits are required, so ``go1 text`` and
        ``go1.28x test`` stay unmatched, as do the non-compiling
        ``go tool pprof``/``go tool cover`` and ``xgo``/``my-go``.
        Planted fault: dropping any alternative below makes its
        case read not-driving and this test fails.
        """
        for text in (
            "run: go.exe test ./...",
            r"run: C:\Go\bin\go.exe test ./...",
            r"run: .\go.exe build ./...",
            "run: go1.27 test ./...",
            "run: go1.27.4 build ./...",
            "run: /opt/go/bin/go1.27 test ./...",
            "run: gotip test ./...",
            "run: go tool compile x.go",
            "run: go tool asm x.s",
            "run: go tool link x.o",
            "run: go -C service tool compile x.go",
            "run: go fix ./...",
            "run: go -C service fix ./...",
        ):
            with self.subTest(text=text):
                self.assertTrue(_is_go_driving(text), text)
        for text in (
            "run: go1 text",
            "run: go1.28x test ./...",
            "run: gotipx test ./...",
            "run: go tool pprof x.prof",
            "run: go tool cover x.out",
            "run: xgo test ./...",
            "run: my-go test ./...",
        ):
            with self.subTest(text=text):
                self.assertFalse(_is_go_driving(text), text)

    def test_make_directory_and_file_flags_count_as_go_driving(self):
        """``make -C/-f/--directory/--file service-*`` drives Go.

        The directory/file flag sits between ``make`` and the
        target (``make -C service service-check``, ``make -f
        Makefile service-check``, ``make --directory=service
        service-check``, ``make --file=Makefile
        service-test-one``, glued ``make -C. service-check``), so a
        bare ``make service-`` substring missed it and its workflow
        carried no ISA-pin check while it ran at the ambient level.
        A non-service target behind the same flags (``make -C .
        test``) still does not drive this gate: it names no Go
        service work. Planted fault: dropping ``_MAKE_DRIVING_RE``
        makes every flagged case below read not-driving and this
        test fails.
        """
        for text in (
            "run: make -C service service-check",
            "run: make -f Makefile service-check",
            "run: make --directory=service service-check",
            "run: make --file=Makefile service-test-one",
            "run: make -C. service-check",
            "run: make -C service -f Makefile service-bench BENCH=X",
            "run: make -Cservice service-check",
        ):
            with self.subTest(text=text):
                self.assertTrue(_is_go_driving(text), text)
        self.assertFalse(_is_go_driving("run: make -C . test"), "make test names no Go work")

    def test_make_option_and_assignment_spellings_count_as_go_driving(self):
        """``make -j/-k/--jobs/FOO=bar service-*`` drives Go.

        Any make option or variable assignment sits between
        ``make`` and the target exactly as ``-C``/``-f`` do
        (``make -j4 service-check``, ``make -j 4 service-check``,
        ``make --jobs=4 service-check``, ``make -ks
        service-bench``, ``make --silent service-check``,
        ``make FOO=bar service-check``, glued ``make -fMakefile
        service-check``, ``make  service-check`` with two blanks,
        a tab, ``gmake``, a pathed ``/usr/bin/make`` and quoted
        ``"make"``), so a gate admitting only ``-C``/``-f`` (or one
        blank) read every one of these as not driving and its
        workflow carried no ISA-pin check while it ran at the
        ambient level. A non-service target behind the same flags
        (``make -j4 test``) still does not drive. Planted fault:
        admitting only ``-C``/``-f`` before the target makes every
        flagged case below read not-driving and this test fails.
        """
        for text in (
            "run: make -j4 service-check",
            "run: make -j 4 service-check",
            "run: make --jobs=4 service-check",
            "run: make --jobs 4 service-check",
            "run: make -ks service-bench BENCH=X",
            "run: make -B -k service-check",
            "run: make --silent service-check",
            "run: make -C service -j4 service-check",
            "run: make -C service -j 4 -f Makefile service-check",
            "run: make FOO=bar service-check",
            "run: make -fMakefile service-check",
            "run: make  service-check",
            "run: make\tservice-check",
            "run: gmake -j4 service-check",
            "run: /usr/bin/make -j4 service-check",
            'run: "make" -j4 service-check',
            "run: make -j4 coverage",
            "run: make --directory service service-check",
            "run: make --file Makefile service-check",
        ):
            with self.subTest(text=text):
                self.assertTrue(_is_go_driving(text), text)
        for text in (
            "run: make -j4 test",
            "run: make -j4 check",
            "run: makefile service-check",
        ):
            with self.subTest(text=text):
                self.assertFalse(_is_go_driving(text), text)

    def test_codeql_go_leg_counts_as_go_driving(self):
        from pathlib import Path

        path = Path(__file__).resolve().parent.parent / ".github/workflows/codeql.yml"
        text = path.read_text(encoding="utf-8")
        self.assertTrue(_is_go_driving(text), "codeql.yml Go leg is not counted as Go-driving")
        # The matrix carries the Go leg beside Python; the workflow
        # env already pins the shipped level for both legs.
        for needle in ("  GOAMD64: v1\n", "  GOARM64: v8.0\n", '  GOEXPERIMENT: ""\n'):
            self.assertIn(needle, text)
        self.assertIn("'go'", text)

    def test_flow_map_assignments_name_their_value(self):
        """Flow-map YAML (``env: {GOAMD64: v3}``) is the same assignment.

        The block scan anchors at line start, so a flow key following
        ``{``/``,`` matched nothing and read clean while Actions set
        the wider level. Each flow token judges by the shipped table;
        an expanded token (``$LEVEL``, ``${{ vars.X }}``) refuses by
        sentinel, never read as the shipped-empty GOEXPERIMENT.
        Planted fault: dropping the flow pass makes every widened
        case below read shipped and this test fails.
        """
        shipped = {
            "env: {GOAMD64: v1, GOARM64: v8.0}\n": [("GOAMD64", "v1"), ("GOARM64", "v8.0")],
            'env: {GOEXPERIMENT: ""}\n': [("GOEXPERIMENT", "")],
            "env: {'GOAMD64': 'v01'}\n": [("GOAMD64", "v01")],
        }
        for text, expected in shipped.items():
            with self.subTest(text=text):
                got = [
                    (v, _yaml_flow_isa_value(raw)) for v, raw in _GO_FLOW_ASSIGN_RE.findall(text)
                ]
                self.assertEqual(got, expected, text)
                for var, value in got:
                    self.assertTrue(_isa_level_is_shipped(var, value), f"{var}={value!r}")
        widened = {
            "env: {GOAMD64: v3}\n": ("GOAMD64", "v3"),
            "env: {GOAMD64: v3, GOARM64: v8.0}\n": ("GOAMD64", "v3"),
            "env: {GOEXPERIMENT: simd}\n": ("GOEXPERIMENT", "simd"),
            "env: {GOEXPERIMENT: $E}\n": ("GOEXPERIMENT", "<indirect>"),
            "env: {GOAMD64: $L}\n": ("GOAMD64", "<indirect>"),
        }
        for text, expected in widened.items():
            with self.subTest(text=text):
                matches = _GO_FLOW_ASSIGN_RE.findall(text)
                self.assertTrue(matches, text)
                var, raw = matches[0]
                self.assertEqual((var, _yaml_flow_isa_value(raw)), expected)
                self.assertFalse(_isa_level_is_shipped(var, _yaml_flow_isa_value(raw)))
        self.assertEqual(_GO_FLOW_ASSIGN_RE.findall("env: {XGOAMD64: v3}\n"), [])

    def test_extension_suffix_levels_are_not_the_shipped_level(self):
        """GOARM64/GOARM extension suffixes name a wider level.

        ``GOARM64=v8.0,lse``/``v8.0,crypto`` and ``GOARM=7,hardfloat``
        record verbatim and build different codegen (verified
        go1.27.4), and buildinfo names them not-shipped: a suffix
        spelling is never the shipped ``v8.0``/``7``. In block YAML
        and inline shell form the whole suffixed token reaches the
        judge and must refuse. In flow YAML an unquoted comma is
        YAML's own separator (``{GOARM64: v8.0,lse}`` sets
        ``GOARM64=v8.0`` plus a stray ``lse`` key), so only the
        quoted spelling carries the suffix to the runner -- and it
        must refuse, never read as the shipped level truncated at
        the comma. Planted fault: judging a suffix token by its
        prefix before the comma makes every widened case below read
        shipped and this test fails.
        """
        block_widened = {
            "  GOARM64: v8.0,lse\n": ("GOARM64", "v8.0,lse"),
            "  GOARM64: v8.0,crypto\n": ("GOARM64", "v8.0,crypto"),
            "  GOARM: 7,hardfloat\n": ("GOARM", "7,hardfloat"),
            "  GOARM: 7,softfloat\n": ("GOARM", "7,softfloat"),
        }
        for text, expected in block_widened.items():
            with self.subTest(text=text):
                matches = _GO_ASSIGN_RE.findall(text)
                self.assertEqual(len(matches), 1, text)
                _indent, var, value = matches[0]
                unquoted = _unquote(value)
                self.assertEqual((var, unquoted), expected)
                self.assertFalse(_isa_level_is_shipped(var, unquoted), text)
        for text, expected in {
            "GOARM64=v8.0,lse go test ./...": ("GOARM64", "v8.0,lse"),
            "GOARM64=v8.0,crypto go test ./...": ("GOARM64", "v8.0,crypto"),
            "GOARM=7,hardfloat go vet ./...": ("GOARM", "7,hardfloat"),
            "GOARM=7,softfloat go build ./...": ("GOARM", "7,softfloat"),
        }.items():
            with self.subTest(text=text):
                matches = _GO_INLINE_TOKEN_RE.findall(text)
                self.assertEqual(len(matches), 1, text)
                var, raw = matches[0]
                self.assertEqual((var, _inline_isa_value(var, raw)), expected)
                self.assertFalse(_isa_level_is_shipped(var, expected[1]), text)
        for text, expected in {
            'env: {GOARM64: "v8.0,lse"}\n': ("GOARM64", "v8.0,lse"),
            "env: {GOARM64: 'v8.0,crypto'}\n": ("GOARM64", "v8.0,crypto"),
            'env: {GOEXPERIMENT: "arenas,simd"}\n': ("GOEXPERIMENT", "arenas,simd"),
        }.items():
            with self.subTest(text=text):
                matches = _GO_FLOW_ASSIGN_RE.findall(text)
                self.assertTrue(matches, text)
                var, raw = matches[0]
                judged = _yaml_flow_isa_value(raw)
                self.assertEqual(var, expected[0])
                # The flow token stops at the comma even inside
                # quotes, so the judged fragment is never the
                # shipped prefix either: it must refuse outright.
                self.assertNotEqual(judged, expected[1].split(",", maxsplit=1)[0], text)
                self.assertFalse(_isa_level_is_shipped(var, judged), text)


class TestSuiteIsolation(unittest.TestCase):
    def test_an_exported_user_database_and_config_are_left_alone(self):
        with tempfile.TemporaryDirectory() as home:
            user_db = os.path.join(home, "user.db")
            engine = create_engine(f"sqlite:///{user_db}")
            SQLModel.metadata.create_all(engine)
            with Session(engine) as session:
                snippet_add(session, "users_own_routine", "push ebp\nret")
            engine.dispose()
            user_config = os.path.join(home, "config")
            env = {
                **os.environ,
                "RESEMBL_DATABASE_URL": f"sqlite:///{user_db}",
                "RESEMBL_CONFIG_DIR": user_config,
            }
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", _SHIPPED_TEST],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                check=False,
                timeout=300,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            # A skipped shipped test exits 0 having run no work: require
            # exactly one passed and no skipped, so a skip (e.g. a missing
            # optional dependency) cannot pass this isolation verdict
            # without exercising the CLI. Parse the summary counts
            # instead of substring-matching: "1 passed" inside a warning
            # line, or "21 passed" containing it, satisfied the old check
            # while the shipped test itself never ran. The anchored
            # patterns read the counts pytest prints ("1 passed",
            # "1 skipped") and refuse every other shape.
            passed = _PASSED_RE.search(result.stdout)
            self.assertIsNotNone(passed, result.stdout + result.stderr)
            assert passed is not None
            # Counts compare as zero-stripped digit strings, never via
            # ``int()`` (the ``_isa_level_is_shipped`` convention): a
            # digit run past ``int``'s conversion limit raised
            # ``ValueError`` instead of failing this assertion with
            # the subprocess output attached.
            self.assertEqual(passed.group(1).lstrip("0") or "0", "1", result.stdout + result.stderr)
            skipped = _SKIPPED_RE.search(result.stdout)
            if skipped is not None:
                self.assertEqual(
                    skipped.group(1).lstrip("0") or "0",
                    "0",
                    result.stdout + result.stderr,
                )
            failed = _FAILED_RE.search(result.stdout)
            if failed is not None:
                self.assertEqual(
                    failed.group(1).lstrip("0") or "0", "0", result.stdout + result.stderr
                )
            with closing(sqlite3.connect(user_db)) as connection:
                names = [row[0] for row in connection.execute("SELECT names FROM snippet")]
            self.assertEqual(names, ['["users_own_routine"]'])
            self.assertFalse(os.path.exists(user_config))
            # The handle check itself must run: where /proc/self/fd is
            # unavailable it raises rather than vacuously passing, and
            # this test skips only that sub-verdict (named), never the
            # isolation assertions above. On Linux it runs and fails
            # closed on a leaked handle.
            try:
                held = _held_open(user_db)
            except RuntimeError as exc:
                self.skipTest(f"open-handle check unavailable: {exc}")
            self.assertFalse(held, "user.db is still open")


if __name__ == "__main__":
    unittest.main()
