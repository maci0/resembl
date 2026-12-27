"""The CI service containers and runners stay pinned.

A tag alone moves between pulls, so an unpinned `image:` in a workflow
would test against a different database image than the one reviewed.
Each workflow that declares a service container must pin it by digest,
and every pinned image must be watched by Dependabot's docker ecosystem
so a new upstream release only arrives as a reviewed pull request.

The same holds for the hosted runner OS: a `-latest` label migrates
between OS versions under a green run, so every `runs-on:` and every
portability matrix entry must name a versioned label. The portability
matrix is covered by the `runs-on:` check through its `${{ matrix.os }}`
indirection: the matrix values are the labels, so they are checked too.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOWS = sorted((_ROOT / ".github" / "workflows").glob("*.yml"))
_UV_SYNC_SCRIPT = _ROOT / ".github" / "actions" / "uv-sync" / "uv_sync.sh"
# The stub-driven tests start the script with POSIX-shell stubs for `uv` and `sleep` found through
# PATH. On the Windows runner the stubs never ran (run 46573257000: the call log was never
# written), so those tests skip there; the portability job's "Install dependencies" step runs
# this script through Git Bash (the uv-sync action) on Windows and covers it.
_STUBS_UNSUPPORTED = sys.platform == "win32"
_PINNED = re.compile(r"image:\s*\S+@sha256:[0-9a-f]{64}\s*$", re.MULTILINE)
_UNPINNED = re.compile(r"image:\s*\S+\s*$", re.MULTILINE)
_GO_MODULE_RE = re.compile(r"^go (\d+\.\d+)$", re.MULTILINE)
_GO_PINNED_RE = re.compile(r"go-version:\s*'(\d+\.\d+\.\d+)'")
_UV_VERSION_RE = re.compile(r'UV_VERSION: "([^"]+)"')
_UV_DIGEST_RE = re.compile(r'UV_INSTALLER_SHA256: "([0-9a-f]{64})"')
_RUNS_ON_RE = re.compile(r"^runs-on:\s+\S+-\d")
_MATRIX_OS_RE = re.compile(r"^(ubuntu|macos|windows)-\d+(?:\.\d+)?$")
_RUNS_ON_LIST_RE = re.compile(r"^runs-on:\s+\[(.+)\]\s*$")
_MATRIX_OS_LIST_RE = re.compile(r"\bos:\s*\[([^\]]*)\]")
_MATRIX_LABEL_TOKEN_RE = re.compile(r"[^\s,\[\]]+")
_GO_IMAGE_PIN_RE = re.compile(r"ARG GO_IMAGE=\S+@sha256:[0-9a-f]{64}")
_PERMISSIONS_RE = re.compile(r"(?m)^permissions:\s*\n")
_RUN_UV_SYNC_RE = re.compile(r"(?m)^\s*run: uv sync\b")
_RESOLVING_UV_RE = re.compile(
    r"\buv\s+(run|export|sync|lock)\b(?!\s+--frozen(?:\s+--extra\s+dev)?\b)"
)
_JOB_SPLIT_RE = re.compile(r"\n  (?=[a-z][a-z0-9_-]*:\n)")
_WIDE_LEVEL_RE = re.compile(
    # ``[:=]`` plus optional ``=`` covers ``KEY=v3``, ``KEY = v3``,
    # ``KEY: v3`` (YAML env) and the Makefile/shell ``KEY:=v3`` / ``KEY := v3``
    # forms; a quoted value and a leading flags word (``GOFLAGS=... GOAMD64=v3``)
    # are the same assignment to the go tool.  ``GOAMD64: v1`` / ``v8.0``
    # (the shipped spellings in service.yml) must not fire.
    # Any level but the shipped default (``service/internal/buildinfo``
    # ``levelDiffers``: above AND below differ -- v0, v1.1, v5, v10 and
    # GOARM64 v7.9/v10 are all different codegen, so a v[234]-only
    # pattern passes them as shipped).  GOAMD64 shipped is exactly
    # ``v1`` (optional ``.0`` minor, as buildinfo parses ``v1.0`` as
    # shipped beside ``v1``); GOARM64 shipped is exactly ``v8.0``
    # (``v8`` / ``v8.00`` parse shipped too).  Negative lookahead for
    # the shipped spelling, then any ``v<digits>[.<digits>]`` value:
    # a wider/future level fires without enumerating majors.
    # No trailing ``\b``: a suffixed token (``v3_x``, ``v1_x``) is still
    # a recorded level buildinfo names not-shipped (``parseLevel``
    # requires end-of-string after the digits), so ``_`` where ``\b``
    # needs a non-word char must not read it as the shipped pin.
    # Case-insensitive ``v`` prefix and zero-padded components judge
    # by numeric value, as buildinfo's ``parseLevel`` does (verified
    # go1.27.4: ``GOAMD64=V2``/``V3`` parse as majors 2/3 and differ
    # from shipped ``v1``; ``V1``/``v01``/``v1.00`` parse shipped and
    # must not fire). The shipped spellings are therefore spelled
    # out below as exact numeric values -- ``0*1`` / ``0*8`` majors
    # with an all-zero minor -- instead of a single literal digit,
    # and any ``,extension`` suffix (``GOARM64=v8.0,lse``/``,crypto``,
    # which buildinfo names not-shipped) fires by failing the
    # shipped lookahead wherever it follows the base level.
    r"GOAMD64\s*[:=]=?\s*[\"']?(?:[&*][\w-]+[ \t]*)?\[?[ \t]*[vV]"
    r"(?!0*1(?:\.0+)?(?![\w.,]))\d+(?:\.\d+)?"
    r"|GOAMD64\s*[:=]=?\s*[\"']?(?:[&*][\w-]+[ \t]*)?\[?[ \t]*[vV]0*1(?:\.0+)?,"
    r"|GOARM64\s*[:=]=?\s*[\"']?(?:[&*][\w-]+[ \t]*)?\[?[ \t]*[vV]"
    r"(?!0*8(?:\.0+)?(?![\w.,]))\d+(?:\.\d+)?"
    r"|GOARM64\s*[:=]=?\s*[\"']?(?:[&*][\w-]+[ \t]*)?\[?[ \t]*[vV]0*8(?:\.0+)?,"
    # YAML block scalars and anchors/aliases name a value without a
    # literal ``KEY: v<N>`` on one line (``GOAMD64: |`` then ``v3`` on
    # the next line, ``GOAMD64: &lvl v3``, ``GOEXPERIMENT: *lvl``):
    # the anchor/alias step above covers the inline form, and this arm
    # fires on the block header itself -- any ``KEY: |``/``KEY: >`` in
    # a scanned file is a non-literal level arriving at build time,
    # while the shipped pins are literal one-line values beside it.
    r"|(?:GOAMD64|GOARM64|GOEXPERIMENT)\s*:[ \t]*[|>]"
    r"|(?:GOAMD64|GOARM64|GOEXPERIMENT)\s*:[ \t]*\*"
    # ``GOEXPERIMENT=simd`` (any recorded experiment): shipped builds
    # record none (``service/internal/buildinfo`` names any recorded
    # value not-shipped), and simd autovectorization is a wider codegen
    # level than GOAMD64=v1/GOARM64=v8.0 -- a build carrying it must not
    # pass as the shipped level. The Makefile bench target already
    # refuses any GOEXPERIMENT; the release builds must refuse it too.
    # An empty assignment (``GOEXPERIMENT=``) records none and must not fire
    # -- including mid-command-line, where the next word is a separate
    # assignment (``GOEXPERIMENT= GOFLAGS=... go build``): a shell ``=``
    # form carries its value attached, so whitespace after ``=`` fires
    # only in the spaced Makefile form (``GOEXPERIMENT = simd``) and the
    # YAML ``:`` form (``GOEXPERIMENT: simd``). The no-space-before-``=``
    # spaced-value spelling (``GOEXPERIMENT= simd``) takes the same
    # next-word value in a Makefile variable, so it fires too -- with a
    # negative lookahead for a following assignment word
    # (``GOEXPERIMENT= GOFLAGS=...`` is still the shipped empty pin,
    # the next word being a separate assignment, not the value).
    r"|GOEXPERIMENT(?:[ \t]*:=[ \t]*|[ \t]*:[ \t]*|[ \t]+=[ \t]*"
    r"|[ \t]*=[ \t]+(?![A-Za-z_][\w]*=)"
    r"|=(?=[\"']?[\w,]))[\"']?[\w,]"
    # An indirect level (``GOAMD64=${GOAMD64:-v3}``, ``GOAMD64=$(cat
    # level.txt)``, a backtick command substitution, or a workflow
    # ``GOAMD64: ${{ vars.GOAMD64 }}`` expression) names its value at
    # build time, so no literal ``v<N>`` arm can judge it: the shipped
    # pins below are literal, and any indirect spelling is a reviewed
    # change arriving with its own literal pin, never a drive-by.
    # A bare ``$NAME`` (``GOAMD64=$LEVEL``) names its value at build
    # time in the same way, one spelling shorter than ``${...}``:
    # the ``$`` followed by a name character fires, while a
    # Makefile-escaped ``$${...}`` (the second ``$`` starts the
    # expansion make performs, and the guard lines reading
    # ``${GOAMD64:-}`` carry no ``KEY=`` assignment before it) and
    # the shipped literal pins never match.
    r"|(?:GOAMD64|GOARM64|GOEXPERIMENT)\s*[:=]=?\s*[\"']?(?:\$\{|\$\(|`|\$\{\{|\$[A-Za-z_])"
    # ``-march=native`` / ``-march = native`` / ``target-cpu=native``
    # and any non-baseline ``-march=x86-64-v<N>`` (N>1): ``\s*=\s*``
    # covers the spaced compiler-flag spellings a Makefile variable or
    # shell word can carry the native march in.  ``-march=x86-64-v1``
    # is the shipped baseline spelling and must not fire.
    r"|(?:march|mcpu|target-cpu|target_cpu)\s*=\s*[\"']?"
    # ``x86-64-v<N>`` with N>1, any digit count: a single-digit
    # ``v[2-9]`` followed by ``\b`` let ``v10`` pass as the baseline
    # (the word boundary after ``v1``), the same hole the GOAMD64
    # arm already closes for ``v10``. ``v1`` itself must not fire.
    # No trailing ``\b`` on the native arm: ``native_x`` (a suffixed
    # native spelling) put an underscore where ``\b`` needs a
    # non-word char, so the whole march arm missed it and read the
    # host level as shipped. The ``x86-64-v<N>``/``armv8.x`` arms
    # likewise drop the trailing ``\b``: a suffixed token
    # (``x86-64-v3_x``) is a widened level plus a suffix, not the
    # baseline spelling, and ``v1``/``v8.0`` shipped values still
    # never reach these arms.
    r"(?:[a-z0-9_]*native|x86-64-v(?:[2-9]|\d{2,})|armv(?:8(?:\.[1-9])|9))"
    r"|-(?:mavx2|mavx512f|mfma)(?![\w])"
    # ``-mavx2``/``-mavx512f``/``-mfma`` and ``armv9`` name a wider ISA
    # than GOAMD64=v1/GOARM64=v8.0 with no ``=`` spelling for the
    # march arm to catch (``-march=armv9-a`` read as shipped, and a
    # bare ``-mavx2`` in CGO flags likewise). ``armv8`` alone is the
    # GOARM64 baseline's arch spelling and must not fire; only
    # ``armv8.<nonzero>`` and ``armv9`` widen it.
)
_RESOLVING_RUN_RE = re.compile(r"uv run\b[^`\n]*--locked\b")
# Compiled once at import instead of re-parsed per call, like the patterns
# above: these run per workflow/doc below (per-file findall / loop asserts).
_JSON_REDIRECT_RE = re.compile(r">\s*(\S+\.json)")
_JUNITXML_WRITE_RE = re.compile(r"--junitxml=(\S+)")
_STEP_NAME_RE = re.compile(r"(?m)^\s+name: (.+?)\s*$")
_DRIFTING_UV_SYNC_RE = re.compile(r"uv sync\b(?! --locked\b)[^`\n]*")
_PYTHON_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
_USES_RE = re.compile(r"uses:\s*(\S+)")
_COMMIT_PIN_RE = re.compile(r"@[0-9a-f]{40}$")
# Per-path compiled upload-path patterns, memoized: the timing-artifacts
# test asserts one per (workflow, path) pair, and building the f-string
# pattern per pair paid re.escape + re-cache lookup on every run.
_UPLOADED_PATH_RES: dict[str, re.Pattern[str]] = {}
_UPLOADED_PATH_RES_LOCK = threading.Lock()


def _uploaded_path_re(uploaded_path: str) -> re.Pattern[str]:
    """Compiled ``path: <uploaded_path>`` line pattern, memoized per path.

    The check-then-set runs under ``_UPLOADED_PATH_RES_LOCK``: unlocked,
    concurrent first callers for one path each compile (and on a
    free-threaded build race the dict resize of the competing insert,
    the same hazard ``_TEXT_CACHE`` below locks against).
    """
    with _UPLOADED_PATH_RES_LOCK:
        pattern = _UPLOADED_PATH_RES.get(uploaded_path)
        if pattern is None:
            pattern = re.compile(rf"(?m)^\s+path: {re.escape(uploaded_path)}\s*$")
            _UPLOADED_PATH_RES[uploaded_path] = pattern
    return pattern


#: Memoized ``read_text`` for the checkout's small config/docs files.
#: Many tests in this module read the same workflow/Makefile files; the
#: files do not change during a run, so one read per path suffices.
#: Bounded by the number of distinct paths read here (dozens of small
#: text files), retained for the process lifetime.  The lock makes the
#: memoization single-publication: concurrent first readers (a threaded
#: runner) must not each read-and-publish over one another -- on a
#: free-threaded build the unsynchronized check-then-set can publish a
#: torn interleaving of dict resize with the competing insert.  Holding
#: the lock across the read also bounds it: the file is read at most
#: once per path instead of once per racing thread.
_TEXT_CACHE: dict[Path, str] = {}
_TEXT_CACHE_LINES: dict[Path, list[str]] = {}
_TEXT_CACHE_LOCK = threading.Lock()


def _cached_text(path: Path) -> str:
    """``path.read_text(encoding="utf-8")``, memoized per path for this run."""
    # Every cache access under the lock: an unlocked fast-path ``get``
    # races a concurrent insert's dict resize on a free-threaded build
    # (and needlessly re-reads on a GIL build); the lock is uncontended
    # on a hit, so there is no fast path worth the race.
    with _TEXT_CACHE_LOCK:
        text = _TEXT_CACHE.get(path)
        if text is None:
            text = Path(path).read_text(encoding="utf-8")
            _TEXT_CACHE[path] = text
    return text


def _workflow_texts() -> dict[Path, str]:
    """The contents of ``_WORKFLOWS`` in this checkout, read once."""
    return {path: _cached_text(path) for path in _WORKFLOWS}


def _cached_lines(path: Path) -> list[str]:
    """``_cached_text(path).splitlines()``, memoized per path for this run.

    splitlines allocates a fresh list on every call, and several tests
    scan the same workflow two or three times (the image-pin test counts
    image lines and then re-scans for expression values). Memoizing
    beside _TEXT_CACHE, with the same lock and single-publication rule,
    pays the split once per path instead of once per scan. Returns a
    copy: handing out the memoized list itself let one caller's
    mutation (append/sort/pop) corrupt every later caller's scan,
    and a concurrent mutation raced another thread's iteration.
    """
    with _TEXT_CACHE_LOCK:
        lines = _TEXT_CACHE_LINES.get(path)
        if lines is None:
            text = _TEXT_CACHE.get(path)
            if text is None:
                text = Path(path).read_text(encoding="utf-8")
                _TEXT_CACHE[path] = text
            lines = text.splitlines()
            _TEXT_CACHE_LINES[path] = lines
        return list(lines)


#: The uv release CI installs and each installer's SHA-256 as astral-sh/uv
#: publishes it (``gh release view <version> -R astral-sh/uv --json assets``,
#: assets ``uv-installer.sh`` and ``uv-installer.ps1``). The POSIX and
#: Windows steps each carry their own ``UV_VERSION``/``UV_INSTALLER_SHA256``
#: pair, so the tuple names both in file order; bumping one platform's pair
#: without the other leaves the two runners on different uv releases.
_UV_INSTALLER = (
    "0.14.0",
    "1cf969be5fcc047c827961e3d01261692caa370a456a3c422cdb1e8baed247f3",
    "e4ab7a4097f3b735d0b4bf472ef1887a25a383c5b244d966f090ac35530b1535",
)

#: The files that name the Go version, by path relative to the repository root.
_GO_VERSION_FILES = (
    "service/go.mod",
    "service/Dockerfile",
    "Makefile",
    "CONTRIBUTING.md",
    "service/README.md",
    ".github/workflows/service.yml",
)
#: A Go build image, ``golang:<minor>-alpine`` or ``golang:<minor>.<patch>-alpine``.
_GO_IMAGE_RE = re.compile(r"golang:(\d+\.\d+)(?:\.(\d+))?-alpine")


def _go_version_texts() -> dict[str, str]:
    """The contents of ``_GO_VERSION_FILES`` in this checkout."""
    return {path: _cached_text(_ROOT / path) for path in _GO_VERSION_FILES}


def go_version_disagreements(texts: dict[str, str]) -> list[str]:
    """Each place in *texts* (``_GO_VERSION_FILES`` contents) naming another Go than the rest.

    go.mod gives the minor; service.yml must pin an exact patch of it, because
    go-version-file names only the minor and setup-go would resolve the latest
    patch at run time. A Dockerfile image naming a patch must name that same
    patch, so the CI binary and the image binary are built by one Go.
    """
    module_version = _GO_MODULE_RE.search(texts["service/go.mod"])
    if module_version is None:
        return ["no go directive in service/go.mod"]
    version = module_version.group(1)
    problems: list[str] = []
    workflow = texts[".github/workflows/service.yml"]
    if "go-version-file: service" in workflow:
        problems.append("service.yml resolves Go from go.mod's minor")
    pinned_match = _GO_PINNED_RE.search(workflow)
    pinned = pinned_match.group(1) if pinned_match else None
    if pinned is None:
        problems.append("service.yml does not pin an exact Go patch")
    elif not pinned.startswith(version + "."):
        problems.append(f"service.yml Go {pinned} does not match go.mod {version}")
    images = _GO_IMAGE_RE.findall(texts["service/Dockerfile"])
    if not images:
        problems.append(f"Dockerfile names no golang:{version}-alpine image")
    for minor, patch in images:
        if minor != version:
            problems.append(f"Dockerfile Go {minor} does not match go.mod {version}")
        elif patch and pinned is not None and f"{minor}.{patch}" != pinned:
            problems.append(f"Dockerfile Go {minor}.{patch} does not match service.yml {pinned}")
    problems.extend(
        f"{relative} does not name Go {version}"
        for relative in ("Makefile", "CONTRIBUTING.md", "service/README.md")
        if f"Go {version}" not in texts[relative]
    )
    return problems


class CiImagePinTests(unittest.TestCase):
    def test_workflow_actions_are_commit_pinned(self) -> None:
        """Every external ``uses:`` names a full commit SHA, not a tag.

        A tag is a mutable ref: ``actions/checkout@v7`` can be repointed
        to new code between pulls, so CI would run an unreviewed action
        under a green run -- the same defect the digest pin above refuses
        for service images. Local ``./.github/actions/...`` uses are this
        repository's own files and carry no ref to pin. The per-file
        floor keeps a workflow whose action lines the finder missed from
        passing on the other workflows' pins.
        """
        pinned_re = _COMMIT_PIN_RE
        uses_re = _USES_RE
        checked = 0
        for workflow in _WORKFLOWS:
            lines = _cached_lines(workflow)
            found = 0
            for number, line in enumerate(lines, 1):
                match = uses_re.search(line)
                if match is None or match.group(1).startswith("./"):
                    continue
                found += 1
                with self.subTest(workflow=workflow.name, line=number):
                    self.assertRegex(
                        match.group(1),
                        pinned_re,
                        f"{workflow.name}:{number}: {match.group(1)!r} is not "
                        "pinned to a full commit SHA",
                    )
            if found:
                checked += 1
            elif any("uses:" in line for line in lines):
                self.fail(f"{workflow.name}: uses: lines present but none checked")
        self.assertGreater(checked, 0, "no workflow actions found to check")

    def test_service_images_are_digest_pinned(self) -> None:
        checked = 0
        found_workflows = 0
        for workflow in _WORKFLOWS:
            text = _cached_text(workflow)
            lines = _cached_lines(workflow)
            images = _UNPINNED.findall(text)
            with self.subTest(workflow=workflow.name):
                for line in images:
                    self.assertRegex(
                        line,
                        _PINNED,
                        f"{workflow.name}: {line.strip()!r} is not digest-pinned",
                    )
                # Per-workflow count: a service block whose image line
                # the finder missed (a quoted value, a block scalar)
                # would pass while the other workflows' pinned images
                # satisfy the global floor below. Count literal and
                # judged-expression image lines alike. One memoized
                # lines list serves this count and the expression scan
                # below instead of re-splitting the text per scan.
                # One ``strip()`` per line serves both this count and the
                # expression scan below: same stripped strings, same
                # count, same fail verdict -- one scan instead of two
                # over the same lines.
                image_lines = 0
                for line in lines:
                    stripped = line.strip()
                    if stripped.startswith("image:"):
                        image_lines += 1
                        # An expression value (``image: ${{ matrix.image }}``)
                        # never matches the ``\S+`` finder above (the
                        # expression contains spaces), so it was checked by
                        # nobody: the ``checked`` floor passed on the other
                        # workflows' literal images while this one's image
                        # ran unpinned. Judge every image line, expressions
                        # included, by the same pin.
                        if "${{" in stripped:
                            self.fail(
                                f"{workflow.name}: {stripped!r} names no digest-pinned "
                                "image (expression value checked by no pin)"
                            )
                self.assertEqual(
                    len(images),
                    image_lines,
                    f"{workflow.name}: {len(images)} image lines matched the "
                    f"pin finder but {image_lines} image: lines exist",
                )
                checked += len(images)
                if images:
                    found_workflows += 1
        self.assertGreater(checked, 0, "no service images found to check")
        # Exactly the two workflows that declare DB services today
        # (tests, coverage, two images each): a third declaring one
        # must extend this count with its existence reviewed, and a
        # dropped service must not pass on the surviving workflow's
        # images. Per-workflow floors above keep a missed finder line
        # from satisfying this total.
        self.assertEqual(found_workflows, 2, "expected tests and coverage to declare services")

    def test_runner_labels_are_version_pinned(self) -> None:
        """No workflow may use a floating `-latest` runner label.

        Every label form is judged, including the ones the scalar
        check missed: a flow list ``runs-on: [ubuntu-latest]`` reads
        as ``runs-on: [`` to the scalar regex (a floating label that
        passed as pinned), a block sequence's ``- ubuntu-latest``
        items never start with ``runs-on:`` at all, and a matrix
        ``os:`` list spanning lines after ``os: [`` held only its
        label-shaped tokens -- ``ubuntu-latest`` has no digit, so the
        label finder skipped it and the ``checked`` floor still
        passed on other workflows' labels. A ``self-hosted`` label is
        a runner, just not a version-named GitHub one: it must not
        pass as checked either.
        """
        checked = 0
        checked_workflows = 0
        for workflow in _WORKFLOWS:
            text = _cached_text(workflow)
            with self.subTest(workflow=workflow.name):
                before = checked
                # Matrix os lists in every spelling: flow form on the
                # os: line, and block form on following ``- label``
                # lines (the ``os:`` key's block). Tokens are split on
                # commas/brackets, never filtered to label shape, so
                # a floating or self-hosted token is judged, not
                # skipped for lacking a digit.
                for body in _MATRIX_OS_LIST_RE.findall(text):
                    for label in _MATRIX_LABEL_TOKEN_RE.findall(body):
                        self.assertRegex(
                            label,
                            _MATRIX_OS_RE,
                            f"{workflow.name}: unpinned matrix os {label!r}",
                        )
                        checked += 1
                lines = _cached_lines(workflow)
                for idx, line in enumerate(lines):
                    stripped = line.strip()
                    if stripped.startswith("runs-on:"):
                        if "${{" in stripped:
                            # Only the matrix.os indirection is judged
                            # elsewhere (the matrix values above). Any
                            # other expression -- ``${{ matrix.runner }}``
                            # over a ``runner: [ubuntu-latest]`` list, a
                            # vars/context indirection, a fromJSON list
                            # -- names its labels nowhere this test
                            # reads, so skipping it passed a floating
                            # label as checked on the other workflows'
                            # literal labels. Refuse it: name the label
                            # (or the matrix.os list) in the workflow.
                            if "matrix.os" not in stripped:
                                self.fail(
                                    f"{workflow.name}: {stripped!r} names its runner "
                                    "through an unchecked expression (only "
                                    "matrix.os values are judged here)"
                                )
                            continue
                        list_match = _RUNS_ON_LIST_RE.match(stripped)
                        if list_match is not None:
                            for label in _MATRIX_LABEL_TOKEN_RE.findall(list_match.group(1)):
                                self.assertRegex(
                                    label,
                                    _MATRIX_OS_RE,
                                    f"{workflow.name}: unpinned runs-on label {label!r}",
                                )
                                checked += 1
                            continue
                        self.assertRegex(
                            stripped,
                            _RUNS_ON_RE,
                            f"{workflow.name}: unpinned runs-on: {stripped!r}",
                        )
                        checked += 1
                    if stripped == "os:":
                        # Block matrix: following lines at a deeper
                        # indent carrying ``- label`` are the labels.
                        indent = len(line) - len(line.lstrip())
                        for following in lines[idx + 1 :]:
                            # ``lstrip()`` length is the indent test the
                            # old ``len(following) - len(following.lstrip())``
                            # recomputed per line; the stripped copy below
                            # is the same string, so the indent is its
                            # length gap -- one ``lstrip`` serves both.
                            lstripped = following.lstrip()
                            if not lstripped:
                                continue
                            if len(following) - len(lstripped) <= indent:
                                break
                            stripped_following = lstripped.strip()
                            item = stripped_following
                            if item.startswith("- "):
                                label = item[2:].strip().strip("'\"")
                                self.assertRegex(
                                    label,
                                    _MATRIX_OS_RE,
                                    f"{workflow.name}: unpinned matrix os {label!r}",
                                )
                                checked += 1
                # Per-workflow floor: a workflow whose every label the
                # finders missed (an empty ``[]``, a ``runs-on:`` block
                # sequence, a renamed key) would pass on other
                # workflows' labels while running on a floating label.
                # Refuse it where it declares jobs at all.
                if checked > before:
                    checked_workflows += 1
                elif "jobs:" in text:
                    self.fail(f"{workflow.name}: declares jobs but no runner label was checked")
        self.assertGreater(checked, 0, "no runner labels found to check")
        self.assertEqual(checked_workflows, len(_WORKFLOWS), "unchecked workflow with jobs")

    def test_dependabot_watches_docker(self) -> None:
        text = _cached_text(_ROOT / ".github" / "dependabot.yml")
        self.assertIn("package-ecosystem: docker", text)

    def test_service_build_names_no_wide_instruction_level(self) -> None:
        """The shipped Go binary stays at the Go baseline ISA level.

        The Dockerfile and the Makefile's service artifact builds pin
        ``GOAMD64=v1`` / ``GOARM64=v8.0`` / ``GOEXPERIMENT=`` explicitly
        (the Go defaults: v1, the x86-64 baseline every amd64 host has),
        matching service.yml's env — deliberate, not an oversight: a
        level is a promise about where the binary runs, and an ambient
        builder env (``GOAMD64=v3``, ``GOEXPERIMENT=simd``) must not
        silently widen it. Naming ``v2``/``v3``/``v4`` (or a native
        march anywhere in the workflows) would fault on older CPUs and
        must arrive as a reviewed change that also says so, never as a
        drive-by flag. Benchmarks and tests run on the same level the
        binary ships, so a measured gain is a gain at the shipped level.
        """
        texts = {
            "service/Dockerfile": _cached_text(_ROOT / "service/Dockerfile"),
            "Makefile": _cached_text(_ROOT / "Makefile"),
        }
        scan_paths = {
            "service/Dockerfile": _ROOT / "service/Dockerfile",
            "Makefile": _ROOT / "Makefile",
        }
        for workflow in _WORKFLOWS:
            texts[workflow.name] = _cached_text(workflow)
            scan_paths[workflow.name] = workflow
        # Every spelling a build can carry the level in: ``KEY=value``,
        # a quoted value, and the YAML ``KEY: value`` env form a workflow
        # uses. ``GOARM64`` above the shipped ``v8.0`` is the same fault
        # on ARM (buildinfo names ``v8.5``/``v9`` not-shipped), so it is
        # judged here too, not only the amd64 levels.
        wide_level = _WIDE_LEVEL_RE
        for name in texts:
            with self.subTest(file=name):
                # Full-line comments cannot widen a build (``make``,
                # ``docker build`` and YAML all ignore them), but the
                # Makefile's own prose names the refused ambient levels
                # (``go env -w GOAMD64=v3``) in comments, and a raw scan
                # failed on that prose instead of on a build spelling.
                # Strip only lines whose first non-space char is ``#``
                # (a Makefile recipe comment ``@# ...`` is the same
                # prose line with the silent-execute ``@`` in front --
                # the recipe echo of it names the shipped pins in
                # prose, ``GOEXPERIMENT= pin the...``, which the
                # spaced-value arm above would otherwise read as a
                # widening assignment); trailing comments and every
                # code spelling still scan.
                # Search per line: wide_level has no multiline construct
                # spanning lines (no ``^``/``$`` anchors, no ``.``), so the
                # join-then-search verdict is identical per line. Lines
                # come from ``_cached_lines`` -- the memoized
                # ``text.splitlines()`` of the same ``_cached_text`` --
                # instead of re-splitting every file (the Makefile
                # alone is ~1.2k lines) on each run: same lines, same
                # order, same first match.
                widened_match = next(
                    (
                        match
                        for line in _cached_lines(scan_paths[name])
                        if not line.lstrip().startswith(("#", "@#"))
                        if (match := wide_level.search(line))
                    ),
                    None,
                )
                self.assertIsNone(widened_match, f"{name} widens the shipped ISA level")
        # Planted faults: each spelling below widens the level and must
        # be caught, or the check above passes a widened build as the
        # shipped one and its figures read as comparable when they are
        # not. The shipped levels themselves must not fire.
        for widened in (
            "GOAMD64=v3\n",
            'GOAMD64 = "v3"\n',
            "GOAMD64: v3\n",
            "GOAMD64='v2'\n",
            "GOAMD64:=v3\n",
            "GOAMD64 := v3\n",
            "GOFLAGS=-mod=readonly GOAMD64=v3 go build ./...\n",
            # Non-default in either direction differs from shipped
            # (buildinfo levelDiffers): v0/v1.1/v5/v10 and GOARM64
            # v7.9/v8.1/v10.0 are different codegen a v[234]-only
            # pattern passed as the shipped level.
            "GOAMD64=v0\n",
            "GOAMD64=v1.1\n",
            "GOAMD64=v5\n",
            "GOAMD64=v10\n",
            "GOARM64=v7.9\n",
            "GOARM64=v8.1\n",
            "GOARM64=v10.0\n",
            "GOARM64=v8.5\n",
            "GOARM64: v9.0\n",
            "GOARM64:=v8.5\n",
            "GOEXPERIMENT=simd\n",
            "GOEXPERIMENT: simd\n",
            'GOEXPERIMENT="arenas,simd"\n',
            "GOEXPERIMENT=arenas\n",
            "GOEXPERIMENT:=simd\n",
            "GOEXPERIMENT = simd\n",
            "export GOAMD64=v3\n",
            'GOAMD64: "v3"\n',
            "GOARM64: 'v9'\n",
            "-march=native\n",
            "-march = native\n",
            "target-cpu=native\n",
            "-march=x86-64-v3\n",
            # Two-digit levels widen exactly as v2-v4 do: a
            # single-digit pattern with ``\b`` read ``v10`` as the
            # baseline ``v1`` plus a trailing ``0`` and passed it.
            "-march=x86-64-v10\n",
            "-march=x86-64-v20\n",
            # Every native spelling the build flags take: a leading
            # dash/dash-dash, the ``-mcpu=``/``--target-cpu=`` forms,
            # and a native value suffixed past the word boundary.
            # The shipped-level list below must stay clean for the
            # baseline spelling of each.
            "-mcpu=native\n",
            "--target-cpu=native\n",
            "-march=native_x\n",
            # An indirect spelling names its level at build time, so
            # the literal arms above cannot judge it: a shell default,
            # a command substitution, or a workflow expression could
            # widen the shipped level with no ``v<N>`` in the file at
            # all, and the gate read it as the shipped pin.
            "GOAMD64=${GOAMD64:-v3}\n",
            "GOAMD64=$(cat level.txt)\n",
            "GOAMD64=`cat level.txt`\n",
            "GOAMD64: ${{ vars.GOAMD64 }}\n",
            "GOEXPERIMENT=${GOEXPERIMENT:-simd}\n",
            # A bare ``$NAME`` indirect spelling names no literal
            # level either: ``GOAMD64=$LEVEL`` in a workflow step env
            # or Makefile recipe takes the ambient value at build
            # time, so the ``v<N>`` arm cannot judge it and the
            # literal pins below are the only guard -- the same
            # hole the ``${...}`` arm above closes, one spelling
            # shorter. A bare ``$v3`` is a literal flag value in the
            # file, named here so the arm fires on the ``$`` itself,
            # not on a digit the ``v<N>`` arm might claim.
            "GOAMD64=$GOAMD64\n",
            "GOAMD64=$LEVEL\n",
            "GOARM64=$ARM_LEVEL\n",
            "GOEXPERIMENT=$GOEXPERIMENT\n",
            "GOAMD64=$v3\n",
            # Spaced ``=`` with the value in the next word: the
            # attached ``=(?=[\w,])`` arm needs the value touching
            # ``=`` to fire, so ``GOEXPERIMENT= simd`` (no space
            # before ``=``, value in the next word) passed as the
            # shipped empty pin while a spaced-Makefile reader
            # still takes ``simd`` as the value.
            "GOEXPERIMENT= simd\n",
            "GOEXPERIMENT=\tsimd\n",
            # A suffixed token is still a recorded level buildinfo
            # names not-shipped (``parseLevel`` needs end-of-string):
            # the trailing ``\b`` read ``v3_x``/``v1_x`` as the
            # shipped pin plus a suffix, and ``native_x`` already
            # proved that hole on the march arm.
            "GOAMD64=v3_x\n",
            "GOAMD64=v1_x\n",
            "GOAMD64=v3foo\n",
            "GOARM64=v8.0_x\n",
            "-march=x86-64-v3_x\n",
            # YAML wrappers name the value off the literal line: a
            # flow sequence, an anchor/alias, or a block scalar
            # header whose ``v3`` sits on the next line.
            "GOAMD64: [v3]\n",
            "GOAMD64: &lvl v3\n",
            "GOEXPERIMENT: *lvl\n",
            "GOAMD64: |\n",
            "GOAMD64: >\n",
            "GOEXPERIMENT: |\n",
            # Uppercase ``V`` prefix and extension suffixes judge by
            # buildinfo's numeric parse, not the literal ``v<N>``
            # spelling: ``GOAMD64=V3`` reads as major 3 (``V1`` reads
            # shipped, pinned below), and ``GOARM64=v8.0,lse`` names
            # the shipped base level plus an extension buildinfo
            # names not-shipped -- both read as shipped while the
            # literal arms above missed the ``V``/comma entirely.
            "GOAMD64=V3\n",
            "GOAMD64=V2\n",
            "GOARM64=v8.0,lse\n",
            "GOARM64=v8.0,crypto\n",
            # ``armv9`` and bare AVX/FMA flags widen the ISA with no
            # ``=`` for the march arm to catch; ``target_cpu`` is the
            # underscore spelling of the ``target-cpu`` flag.
            "-march=armv9-a\n",
            "-mavx2\n",
            "-mfma\n",
            "target_cpu=native\n",
        ):
            stripped_widened = widened.strip()
            with self.subTest(widened=stripped_widened):
                self.assertIsNotNone(wide_level.search(widened), stripped_widened)
        for shipped in (
            "GOAMD64=v1\n",
            "GOAMD64: v1\n",
            "GOAMD64:=v1\n",
            "GOAMD64=v1.0\n",
            "GOARM64=v8.0\n",
            "GOARM64=v8\n",
            "-march=x86-64-v1\n",
            "GOEXPERIMENT=\n",
            # Shipped-equivalent spellings judge shipped by numeric
            # value (buildinfo ``parseLevel``): uppercase ``V1``/``V01``,
            # zero-padded ``v01``/``v1.00``/``v08.0``/``v8.00`` are the
            # same codegen as ``v1``/``v8.0``, so the widened arms
            # above must not fire on them.
            "GOAMD64=V1\n",
            "GOAMD64=V01\n",
            "GOAMD64=v01\n",
            "GOAMD64=v1.00\n",
            "GOARM64=V8.0\n",
            "GOARM64=v08.0\n",
            "GOARM64=v8.00\n",
            "-march=armv8-a\n",
            "GOEXPERIMENT= GOFLAGS=-mod=readonly go build ./...\n",
            "GOFLAGS=-mod=readonly GOTOOLCHAIN=local go build ./...\n",
        ):
            stripped_shipped = shipped.strip()
            with self.subTest(shipped=stripped_shipped):
                self.assertIsNone(wide_level.search(shipped), stripped_shipped)
        # The shipped pins must be present, not merely not-wide: a
        # dropped pin reopens the ambient-env widening above while
        # this check stays green. The Dockerfile ENV, both
        # service-check artifact builds and the GO_ISA definition (every
        # other local Go invocation) name the shipped level.
        dockerfile = texts["service/Dockerfile"]
        makefile = texts["Makefile"]
        with self.subTest(file="service/Dockerfile shipped ISA pin"):
            self.assertIn("GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT=", dockerfile)
        with self.subTest(file="Makefile shipped ISA pin"):
            self.assertEqual(makefile.count("GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT="), 3)
        # The workflow env pins ride the same contract (service.yml and
        # tests.yml both export the shipped levels so a runner image
        # cannot widen test/benchmark codegen): pin them literally,
        # since an indirect spelling (``${{ vars.... }}``, a shell
        # default) would otherwise pass the not-wide scan above with
        # no level named in the file at all.
        for workflow_name in ("service.yml", "tests.yml"):
            with self.subTest(file=f"{workflow_name} shipped ISA pin"):
                workflow_text = texts[workflow_name]
                self.assertIn("GOAMD64: v1", workflow_text)
                self.assertIn("GOARM64: v8.0", workflow_text)
                self.assertIn('GOEXPERIMENT: ""', workflow_text)

    def test_service_dockerfile_is_digest_pinned(self) -> None:
        text = _cached_text(_ROOT / "service" / "Dockerfile")
        # The build stage pins its base image through the GO_IMAGE arg;
        # the runtime stage is `scratch` and needs no pin.
        self.assertRegex(text, _GO_IMAGE_PIN_RE)
        self.assertIn("FROM ${GO_IMAGE} AS build", text)
        # The module download runs before ENV sets GOTOOLCHAIN=local for
        # the build RUN, so it names the pin itself: otherwise go.mod's
        # toolchain line fetches a newer Go over the network and the
        # image's modules are resolved by a toolchain no pin names.
        self.assertIn("GOFLAGS=-mod=readonly GOTOOLCHAIN=local go mod download", text)

    def test_dockerfile_mtime_normalization_needs_no_gnu_date(self) -> None:
        """The build stage's mtime pin runs on busybox, not GNU coreutils.

        The stage is `golang:…-alpine`, whose `date` is busybox's: it rejects
        GNU's `-d @EPOCH` form, so a `touch -t $(date -u -d @…)` line fails
        the image build outright (and reads as a broken Go build, far from
        the cause). `touch -d @EPOCH` parses the epoch in both GNU and
        busybox `touch`, so the normalization runs in either variant.
        """
        text = _cached_text(_ROOT / "service" / "Dockerfile")
        self.assertIn('touch -d "@${SOURCE_DATE_EPOCH}"', text, "Dockerfile mtime normalization")
        # Executable lines only: the comment above the RUN names the old
        # form to explain why it went.
        bad_line = next(
            (
                line
                for line in _cached_lines(_ROOT / "service" / "Dockerfile")
                if not line.lstrip().startswith("#") and "date -u -d" in line
            ),
            None,
        )
        self.assertIsNone(bad_line, f"Dockerfile uses GNU-only `date -d`: {bad_line!r}")

    def test_db_service_wiring_agrees_between_workflows(self) -> None:
        """tests.yml and coverage.yml declare the same PostgreSQL/MySQL services.

        Both workflows stand up the integration databases so the reported
        coverage covers them too. A change to one file's service block
        (image, credential, health check, integration URL) without the
        other would make the two runs test different databases while
        claiming the same coverage.
        """
        tests = _cached_text(_ROOT / ".github" / "workflows" / "tests.yml")
        coverage = _cached_text(_ROOT / ".github" / "workflows" / "coverage.yml")
        for needle in (
            "image: postgres:",
            "image: mysql:",
            "POSTGRES_PASSWORD:",
            "MYSQL_ROOT_PASSWORD:",
            "MYSQL_PASSWORD:",
            "pg_isready",
            "mysqladmin ping",
            "RESEMBL_TEST_PG_URL:",
            "RESEMBL_TEST_MYSQL_URL:",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, tests)
                self.assertIn(needle, coverage)
        # Each workflow wires each service exactly once: a second copy
        # would hide a drifted duplicate.
        for name, text in (("tests.yml", tests), ("coverage.yml", coverage)):
            with self.subTest(workflow=name):
                self.assertEqual(text.count("image: postgres:"), 1)
                self.assertEqual(text.count("image: mysql:"), 1)

    def test_portability_job_names_its_database_skips(self) -> None:
        """The portability legs name the database suites they cannot run.

        The ``portability`` job sets neither ``RESEMBL_TEST_PG_URL``
        nor ``RESEMBL_TEST_MYSQL_URL``, so
        ``test_pg_integration.py`` / ``test_mysql_integration.py``
        skip themselves there (named by ``-rs`` beside the verdict).
        Without a job-log line a green portability leg read alone --
        the junit artifact beside it -- does not say the database
        suites ran nowhere on macOS/Windows; the Linux ``test`` job
        above is the only leg that runs them. The note step must
        name both suites, before the test step, and the job must
        still set neither URL (a URL appearing here without a
        service would fail the suites, not extend them).
        """
        tests = _cached_text(_ROOT / ".github" / "workflows" / "tests.yml")
        portability = tests.split("\n  portability:\n", 1)[1].split("\n  fuzz:\n", 1)[0]
        for needle in (
            "Name the database suites this job does not run",
            (
                "the PostgreSQL integration tests were skipped on this OS leg "
                "(unset RESEMBL_TEST_PG_URL)"
            ),
            (
                "the MySQL integration tests were skipped on this OS leg "
                "(unset RESEMBL_TEST_MYSQL_URL)"
            ),
            (
                "the database suites run on the Linux test job above; "
                "this leg covers the portability surface only"
            ),
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, portability)
        # The note stands before the suite, so it prints even when
        # the suite fails; a note after the test step would be
        # skipped on failure (no `if: always()`), hiding the gap
        # exactly on the red runs someone reads.
        self.assertLess(
            portability.index("Name the database suites this job does not run"),
            portability.index("name: Run tests"),
            "portability DB-skip note must precede the test step",
        )
        # The claim stays true: no DB URL in this job (the env: keys
        # of the Linux job live above the split), and no service
        # container stood up for one.
        self.assertNotIn("RESEMBL_TEST_PG_URL:", portability)
        self.assertNotIn("RESEMBL_TEST_MYSQL_URL:", portability)
        self.assertNotIn("services:", portability)

    def test_pylint_scope_agrees_everywhere(self) -> None:
        """The pre-commit hook, Makefile, CI and AGENTS.md lint the same trees.

        A scope that differs between the commit gate and CI lets a file
        pass locally and fail remotely (or the reverse): the benchmarks/ move
        left the hook checking fewer trees than `make check` and pylint.yml.
        """
        scope = "resembl/ tests/ fuzzers/ benchmarks/"
        pre_commit = _cached_text(_ROOT / ".pre-commit-config.yaml")
        for tree in ("resembl/", "tests/", "fuzzers/", "benchmarks/"):
            self.assertIn(f'"{tree}"', pre_commit, f".pre-commit-config.yaml {tree}")
        pylint_yml = _cached_text(_ROOT / ".github" / "workflows" / "pylint.yml")
        self.assertIn(scope, pylint_yml, "pylint.yml pylint invocation")
        makefile = _cached_text(_ROOT / "Makefile")
        self.assertIn(scope, makefile, "Makefile pylint invocation")
        agents = _cached_text(_ROOT / "AGENTS.md")
        self.assertIn(scope, agents, "AGENTS.md pylint scope")

    def test_pylint_ignores_the_optional_fuzz_runtime(self) -> None:
        """A clean clone's pylint needs no atheris installed to pass.

        `atheris` lives only in the `fuzz` extra (synced into
        `.venv-fuzz` by `make fuzz`), so a `make install` clone
        has no importable copy: without the named module pylint fails
        E0401 on every fuzz target, and `make lint`/`make check`
        and the pre-commit hook go red on a correct setup while the
        per-file suppressions that used to paper over it trip
        `useless-suppression` whenever the optional env exists.
        `ty` already allows the same unresolved import; pylint's
        config form is `ignored-modules`.
        """
        pyproject = _cached_text(_ROOT / "pyproject.toml")
        self.assertIn('ignored-modules = ["atheris"]', pyproject)
        self.assertIn('allowed-unresolved-imports = ["atheris"]', pyproject)

    def test_pre_commit_hooks_carry_the_dev_extra(self) -> None:
        """Every local hook runs from the dev extra the Makefile names.

        black, ruff and pylint live in the dev extra (pyproject.toml); the ty
        hook already names `--extra dev`. A hook entry without it runs against
        whatever environment is on disk: after a runtime-only sync it fails to
        spawn at all, and from a clean clone it builds a runtime-only
        environment for the commit gate, so the local gate and CI's
        `--extra dev` gate can disagree.
        """
        text = _cached_text(_ROOT / ".pre-commit-config.yaml")
        for tool in ("black", "ruff check", "pylint"):
            with self.subTest(tool=tool):
                self.assertIn(f"entry: uv run --locked --extra dev {tool}", text)

    def test_build_workflow_smoke_install_verifies_hashes(self) -> None:
        """The Build smoke install checks the locked hashes it exports.

        `uv export --no-hashes` strips the lockfile hashes, and a
        `--constraint` without hashes pins versions only: a wrong wheel
        served for a right version installs unchecked. The export must keep
        hashes, and the install must run with `--require-hashes` over a
        requirements file that hashes the artifact under test itself (a bare
        path arg has no hash to check in that mode).
        """
        text = _cached_text(_ROOT / ".github" / "workflows" / "build.yml")
        self.assertNotIn("--no-hashes", text, "build.yml strips the locked hashes")
        self.assertIn("--require-hashes", text)
        for line in _cached_lines(_ROOT / ".github" / "workflows" / "build.yml"):
            self.assertNotIn("--require-build-hashes", line.lstrip("#"), line.strip())
        self.assertIn("--hash=sha256:", text, "artifact requirement carries its digest")
        # The sdist install builds through the build backend, which is not
        # in uv.lock: its bytes must be checked against build-constraints.txt
        # (the publisher's digests `make dist` verifies), or the smoke test
        # runs on whatever the index serves that day for the pinned version.
        self.assertIn("--build-constraints build-constraints.txt", text)
        sdist_block = text.rsplit("- name: Install the sdist", 1)[-1]
        self.assertIn("--build-constraints build-constraints.txt", sdist_block)

    def test_default_python_matches_the_pinned_matrix_python(self) -> None:
        """`.python-version` names the same patch the workflows pin.

        The file is what uv reads when a job passes no python-version; the
        workflows pin 3.15.2 explicitly. A bump of one without the other
        builds the release artifacts on a different interpreter than the
        tested matrix, with no test noticing.
        """
        default = _cached_text(_ROOT / ".python-version").strip()
        self.assertRegex(default, _PYTHON_VERSION_RE)
        for path in (_ROOT / ".github" / "workflows" / "build.yml",):
            with self.subTest(workflow=path.name):
                self.assertIn(f"python-version: '{default}'", _cached_text(path))
        makefile = _cached_text(_ROOT / "Makefile")
        self.assertIn(f"--python {default}", makefile, "Makefile fuzz python")

    def test_uv_cache_paths_exist_on_their_platform(self) -> None:
        """The setup-uv cache paths name the dirs uv actually writes.

        actions/cache fails the step on a listed path that does not exist,
        and on macOS uv keeps its cache under ``~/Library/Caches/uv`` --
        the POSIX step listed the Linux XDG roots (``~/.cache/uv``,
        ``~/.local/share/uv``) for every non-Windows runner, so the macOS
        portability leg carried paths macOS uv never reads, and the cache
        it restored was keyed for directories the macOS build ignores.
        Each platform lists its own cache root, and the macOS step names
        the Library path.
        """
        text = _cached_text(_ROOT / ".github" / "actions" / "setup-uv" / "action.yml")
        self.assertIn("runner.os == 'macOS'", text)
        self.assertIn("~/Library/Caches/uv", text)
        self.assertIn("~/.cache/uv", text)

    def test_uv_cache_hit_and_key_are_named(self) -> None:
        """The setup-uv step names its cache hit/miss and key in the job log.

        `actions/cache` prints a hit/miss line, but a restored cache
        whose restore-keys prefix fired (partial hit) or a key that
        never matches still reads as an ordinary green setup step, so
        a cache that stopped saving time is invisible until someone
        reads the step's own log. Naming the outcome and the key --
        exact, prefix-restored, or cold -- turns that into one line
        every job carries, the same way the tokenless Codecov upload
        and the fuzz smoke job name what they did not do.
        """
        text = _cached_text(_ROOT / ".github" / "actions" / "setup-uv" / "action.yml")
        self.assertEqual(text.count("id: cache-"), 3, "one cache step per platform")
        for platform in ("linux", "macos", "windows"):
            with self.subTest(platform=platform):
                self.assertIn(f"id: cache-{platform}", text)
        self.assertIn("cache-hit", text, "cache outcome output is surfaced")
        self.assertIn("exact key hit", text, "exact-hit line is named")
        self.assertIn("prefix restore", text, "partial-restore line is named")
        self.assertIn("cold cache", text, "cold-cache line is named")

    def test_go_cache_hit_and_key_are_named(self) -> None:
        """Every setup-go step names its Go cache outcome and key in the job log.

        setup-go caches the module and build caches keyed on go.sum,
        and without a named outcome a cache that stopped hitting
        reads as an ordinary green setup step -- the same invisible
        miss the uv cache note above exists to prevent. Each of the
        five setup-go jobs (tests x2, coverage, service, CodeQL Go) carries an
        ``id: setup-go`` and a note step reading its cache-hit,
        cache-primary-key and cache-matched-key outputs: exact hit,
        prefix restore, or cold, with the key that decided it.
        """
        found = 0
        for workflow in _WORKFLOWS:
            text = _cached_text(workflow)
            setups = text.count("actions/setup-go@")
            if not setups:
                continue
            with self.subTest(workflow=workflow.name):
                self.assertEqual(
                    text.count("id: setup-go"),
                    setups,
                    f"{workflow.name}: every setup-go step needs id: setup-go",
                )
                self.assertEqual(
                    text.count("- name: Name the Go cache outcome"),
                    setups,
                    f"{workflow.name}: every setup-go job names its cache outcome",
                )
                self.assertIn("steps.setup-go.outputs.cache-hit", text)
                self.assertIn("steps.setup-go.outputs.cache-primary-key", text)
                self.assertIn("steps.setup-go.outputs.cache-matched-key", text)
                self.assertIn("Go cache exact key hit", text)
                self.assertIn("Go cache prefix restore", text)
                self.assertIn("Go cache cold cache", text)
            found += setups
        self.assertEqual(found, 5, "expected tests x2, coverage, service and codeql setup-go steps")

    def test_fork_pull_request_skip_is_named(self) -> None:
        """The release-drafter job names a fork-PR skip it would otherwise hide.

        A job-level `if:` that excludes a fork pull request skips the
        whole job with no step in its log saying why, so a green
        workflow reads as drafted-and-commented when nothing ran. The
        note step carries the complementary `if:` (fork PR only), so
        exactly one of them runs and the skip is named where the run
        is read.
        """
        text = _cached_text(_ROOT / ".github" / "workflows" / "release-drafter.yml")
        self.assertIn("github.event.pull_request.head.repo.full_name != github.repository", text)

    def test_attest_skip_is_named(self) -> None:
        """The Build workflow names the non-tag provenance-attestation skip.

        The `attest` job carries a tag-only job-level `if:`, so every
        push and pull-request run skips it with no step in any log
        saying why, and a green Build run reads as attested when no
        provenance was minted. The note step in the `dist` job carries
        the complementary condition (every non-tag ref), so exactly one
        of them runs and the skip is named where the run is read -- the
        fork-PR note in release-drafter.yml, the same shape.
        """
        text = _cached_text(_ROOT / ".github" / "workflows" / "build.yml")
        self.assertIn("startsWith(github.ref, 'refs/tags/v')", text)
        self.assertIn("!startsWith(github.ref, 'refs/tags/v')", text)
        self.assertIn("provenance attestation skipped", text)

    def test_benchmark_disabled_skips_are_named(self) -> None:
        """Every pytest CI job names the bench bodies it runs untimed.

        `pyproject.toml` addopts carries `--benchmark-disable`, so
        `tests/test_bench.py` runs once-untimed in every pytest job
        and no CI job times it (`make bench` is local only). Without
        a job-log line a green job reads as covering timed bench
        bodies it never timed. The local Makefile trap names this
        skip; the CI jobs must name it where the run is read, before
        the suite so the line stands on red runs too.
        """
        note = "the microbenchmarks in tests/test_bench.py are disabled in this run"
        tests = _cached_text(_ROOT / ".github" / "workflows" / "tests.yml")
        # Both pytest jobs in tests.yml: the Linux `test` job's own
        # step and the portability legs' DB-skip step.
        self.assertEqual(tests.count(note), 2, "tests.yml: both pytest jobs name the bench skip")
        linux = tests.split("\n  portability:\n", 1)[0]
        self.assertLess(
            linux.index("Name the microbenchmarks this job does not time"),
            linux.index("name: Run tests"),
            "Linux bench-skip note must precede the test step",
        )
        portability = tests.split("\n  portability:\n", 1)[1].split("\n  fuzz:\n", 1)[0]
        self.assertLess(
            portability.index(note),
            portability.index("name: Run tests"),
            "portability bench-skip note must precede the test step",
        )
        coverage = _cached_text(_ROOT / ".github" / "workflows" / "coverage.yml")
        self.assertEqual(coverage.count(note), 1, "coverage.yml names the bench skip once")
        self.assertLess(
            coverage.index("Name the microbenchmarks this job does not time"),
            coverage.index("name: Run tests and generate coverage report"),
            "coverage bench-skip note must precede the suite",
        )

    def test_real_engine_skip_is_named_in_service_job(self) -> None:
        """The service job names the real-engine tests it cannot run.

        The job sets no `RESEMBL_TEST_ENGINE_URL`, so
        `TestActualWarmEngine` and
        `TestRealPinnedEngineWithAuthorityBoundary` t.Skip there;
        `-v` names each skip, but a green service job read alone
        does not say they ran nowhere in this workflow. The
        `tests.yml`/coverage run with Go 1.27+ proves them
        (`tests/test_runtime_attestation.py`); naming both here,
        before `service-check`, keeps a green service log from
        reading as real-engine coverage.
        """
        text = _cached_text(_ROOT / ".github" / "workflows" / "service.yml")
        self.assertIn("Name the real-engine tests this job does not run", text)
        for name in ("TestActualWarmEngine", "TestRealPinnedEngineWithAuthorityBoundary"):
            self.assertIn(name, text, f"{name} named in the service-job skip note")
        self.assertNotIn("RESEMBL_TEST_ENGINE_URL:", text)
        self.assertLess(
            text.index("Name the real-engine tests this job does not run"),
            text.index("name: Check formatting, vet and test"),
            "real-engine skip note must precede service-check",
        )

    def test_documented_docker_build_pins_the_epoch(self) -> None:
        """The documented `docker build` passes the commit-clock epoch through.

        The Dockerfile defaults SOURCE_DATE_EPOCH to 0; service.yml passes the
        HEAD commit time explicitly for exactly that reason. The commands an
        operator copies from service/README.md and the Dockerfile header must
        carry the same build-arg, or the documented build stamps 1970 while
        CI stamps the commit time and the two images differ.
        """
        for rel in ("service/README.md", "service/Dockerfile"):
            text = _cached_text(_ROOT / rel)
            with self.subTest(file=rel):
                self.assertIn(
                    '--build-arg SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"',
                    text,
                    f"{rel} docker build example lacks the epoch build-arg",
                )

    def test_exports_name_the_pinned_python(self) -> None:
        """Every uv export resolves for 3.15.2, the interpreter the build pins.

        Without --python, uv export resolves for whatever interpreter
        the host offers, so the SBOM and the build.yml constraints
        could describe a dependency set no shipped artifact installs.
        dist already pins --python 3.15.2 on uv build; the exports
        name it too, so the lock is read for one interpreter everywhere.
        """
        makefile = _cached_text(_ROOT / "Makefile")
        self.assertIn(
            "uv export --frozen --preview-features sbom-export --format cyclonedx1.5",
            makefile,
        )
        self.assertIn(
            "--no-dev --python 3.15.2 --quiet", makefile, "Makefile sbom export python pin"
        )
        build = _cached_text(_ROOT / ".github" / "workflows" / "build.yml")
        self.assertIn(
            "uv export --frozen --no-dev --no-emit-project --python 3.15.2",
            build,
            "build.yml constraints export python pin",
        )

    def test_sbom_validation_uses_uv_python(self) -> None:
        """The SBOM JSON check runs on the pinned interpreter, not bare python3.

        The runner's system python3 is unpinned and uncached, so the check
        would parse with whatever the image ships while uv manages 3.15.2.
        It also carries `--extra dev` like every other `uv run` in CI and
        the Makefile's UV_RUN: a bare `--frozen` without the extra reads a
        runtime-only environment the job never synced (its export ran
        under `--extra dev` via `make sbom`), diverging from the set
        tests.yml runs every other `uv run` under.
        """
        text = _cached_text(_ROOT / ".github" / "workflows" / "sbom.yml")
        self.assertNotIn("python3 -c", text, "sbom.yml uses bare python3")
        self.assertIn("uv run --frozen --no-build --extra dev python", text, "sbom.yml validation")
        self.assertNotIn("uv run --frozen python", text, "sbom.yml validation omits --extra dev")

    def test_no_if_condition_reads_secrets(self) -> None:
        """GitHub rejects a workflow whose ``if:`` reads the ``secrets`` context.

        The whole file then fails to load ("workflow file issue"), so
        none of its jobs run; coverage.yml's skipped-upload note did this
        on every push. A secret's presence reaches a condition through
        ``env`` instead.
        """
        for workflow in _WORKFLOWS:
            for number, line in enumerate(_cached_text(workflow).splitlines(), 1):
                with self.subTest(workflow=workflow.name, line=number):
                    stripped = line.strip()
                    if stripped.startswith(("if:", "- if:")):
                        self.assertNotIn("secrets.", stripped)

    def test_uv_installer_is_https_only_and_retried(self) -> None:
        """The uv installer fetch refuses non-HTTPS and retries transient failures.

        `curl | sh` with no protocol restriction would silently follow a
        downgrade to plain HTTP if astral.sh ever redirected, and a transient
        5xx would fail the whole job instead of retrying the pinned download.
        The Windows fetch carries the same guards in PowerShell form:
        `-MaximumRedirection 0` refuses any redirect and the request URI is
        re-checked https before the checksum, mirroring curl's
        `--proto-redir`. astral.sh/uv/<v>/install.ps1 answers 301, so the
        fetch names the release URL it redirects to; `pwsh` (PowerShell 7)
        exposes the URI as `RequestMessage.RequestUri` (5.1's
        `ResponseUri` is null there) and spells the pause `-RetryIntervalSec`.
        """
        text = _cached_text(_ROOT / ".github" / "actions" / "setup-uv" / "action.yml")
        self.assertIn("--proto '=https'", text, "uv installer curl protocol")
        # `--proto` governs only the initial request; `-L` follows redirects,
        # whose scheme `--proto-redir` alone controls. Without it a redirect
        # to plain HTTP downgrades the fetch the checksum is meant to guard.
        self.assertIn("--proto-redir '=https'", text, "uv installer curl redirect protocol")
        self.assertIn("--retry", text, "uv installer curl retry")
        self.assertIn("-MaximumRedirection 0", text, "Windows uv installer redirect refusal")
        self.assertIn("StartsWith('https://')", text, "Windows uv installer final-URI check")
        self.assertIn(
            "https://releases.astral.sh/github/uv/releases/download/"
            "$env:UV_VERSION/uv-installer.ps1",
            text,
            "Windows uv installer fetches the non-redirecting release URL",
        )
        self.assertIn("RequestMessage.RequestUri.AbsoluteUri", text, "pwsh 7 request URI")
        self.assertIn("-RetryIntervalSec 5", text, "Windows uv installer retry pause")
        self.assertNotIn("MaximumRetryCountInterval", text, "no such Invoke-WebRequest parameter")
        self.assertNotIn("ResponseUri", text, "PS 5.1 property is null under pwsh")

    def test_uv_installer_hash_is_the_published_one_for_its_version(self) -> None:
        """UV_VERSION and UV_INSTALLER_SHA256 are a pair: bumping one alone breaks every job.

        5.4.1 moved UV_VERSION from 0.13.6 to 0.13.10 and kept 0.13.6's installer
        hash, so the checksum step failed in every job from then on and no test
        ran in CI.  The recorded hash is the publisher's: the ``digest`` of the
        ``uv-installer.sh`` asset of astral-sh/uv's GitHub release of that version.
        Both install steps are judged, in file order: ``search`` reads only
        the first ``UV_VERSION``/``UV_INSTALLER_SHA256``, so a bump of the
        Windows pair alone (or a stale Windows hash) passed while the
        Windows portability leg fetched a different uv -- or none, once its
        checksum step rejected the download. ``findall`` also reads a
        duplicated or reordered pair instead of silently satisfying the
        count, so the pair count itself is pinned.
        """
        text = _cached_text(_ROOT / ".github" / "actions" / "setup-uv" / "action.yml")
        versions = _UV_VERSION_RE.findall(text)
        digests = _UV_DIGEST_RE.findall(text)
        self.assertEqual(versions, [_UV_INSTALLER[0]] * len(digests))
        self.assertEqual(tuple(digests), _UV_INSTALLER[1:])
        # The cache key names the release and hashes build-constraints.txt
        # beside uv.lock: a setuptools bump changes only the constraints,
        # and a uv bump changes the cache layout, so either restored a
        # cache keyed for a build that no longer exists. Every keyed copy
        # is judged, not one: the action repeats the key in three platform
        # cache steps and again in the outcome-naming lines, and a drifted
        # copy (a macOS key still on the old release) restored a cache for
        # a layout the installed uv no longer writes, reading green.
        self.assertEqual(text.count(f"uv-{_UV_INSTALLER[0]}-"), 8)
        self.assertNotIn("uv-{{", text)
        self.assertIn(f"key: uv-{_UV_INSTALLER[0]}-", text)
        self.assertIn("hashFiles('uv.lock', 'build-constraints.txt')", text)

    def test_macos_gnu_make_is_version_pinned(self) -> None:
        """The macOS GNU Make install refuses any series but the pinned one.

        A bare `brew install make` floats to whatever Homebrew serves
        that day, so the macOS portability leg could run on a GNU Make
        no review named. Homebrew has no versioned formula (`make@4.4`
        does not exist, and installing it failed every macOS leg), so
        the step installs `make` and fails unless `gmake --version`
        names the 4.4 series; bump it like the other toolchain pins.
        """
        text = _cached_text(_ROOT / ".github" / "actions" / "setup-uv" / "action.yml")
        self.assertNotIn("make@", text, "Homebrew has no versioned make formula")
        self.assertIn('GNU_MAKE_SERIES: "4.4"', text, "macOS GNU Make series pin")
        self.assertIn('"GNU Make $GNU_MAKE_SERIES"|"GNU Make $GNU_MAKE_SERIES."*', text)
        self.assertIn("brew --prefix make)/libexec/gnubin", text, "macOS GNU Make on PATH")
        # The contributor docs teach the same install a clean macOS
        # checkout copies, and name the series CI holds it to.
        for doc in ("CONTRIBUTING.md", "AGENTS.md"):
            with self.subTest(doc=doc):
                doc_text = _cached_text(_ROOT / doc)
                self.assertNotIn("make@", doc_text, f"{doc} names a nonexistent formula")
                self.assertIn("GNU Make 4.4", doc_text, f"{doc} GNU Make series")

    def test_contributor_docs_use_frozen_uv_run(self) -> None:
        """README/CONTRIBUTING teach the flag make and CI run: `--frozen`, not `--locked`.

        `uv run --locked` re-checks the lock against the atheris release URLs on
        every call (the failure that broke `make coverage` in CI); `--frozen`
        reads uv.lock as it is. A contributor docs loop on `--locked` therefore
        diverges from `make test`/`make check` and can fail on a network check
        the gates never make. The one-time sync and the pre-commit hooks keep
        `--locked`/`--frozen` as their configs state; only `uv run` in the
        contributor docs is held here.
        """
        # Flags may sit between `uv run` and `--locked` (`--python 3.15.2`
        # in the fuzz examples), so the ban is a regex over the whole
        # invocation, not the adjacent substring: the adjacent form passed
        # while CONTRIBUTING taught exactly the resolving call.
        resolving_run = _RESOLVING_RUN_RE
        for doc in ("README.md", "CONTRIBUTING.md"):
            text = _cached_text(_ROOT / doc)
            with self.subTest(doc=doc):
                self.assertIsNone(resolving_run.search(text), f"{doc} teaches a resolving `uv run`")
                self.assertIn("uv run --frozen", text, f"{doc} teaches `uv run --frozen`")
        # Every documented one-time sync installs exactly uv.lock: a bare
        # `uv sync --extra duckdb` re-resolves and can rewrite the lockfile
        # a release is built from, which is why custom_database.md already
        # carries `--locked` and man.md now matches it.
        for doc in ("README.md", "CONTRIBUTING.md", "docs/man.md", "docs/custom_database.md"):
            text = _cached_text(_ROOT / doc)
            with self.subTest(doc=doc):
                self.assertNotRegex(
                    text,
                    _DRIFTING_UV_SYNC_RE,
                    f"{doc} teaches a drifting `uv sync`",
                )

    def test_readme_quickstart_runs_noninteractively(self) -> None:
        """The README example import carries `--force`; batch needs its file.

        `resembl import` asks for confirmation on a terminal and refuses
        off one ("needs a terminal to confirm, or --force"), so the
        copy-pasted quickstart failed exactly where first-run examples
        are pasted: a script, a pipe, CI, an agent shell. The find-batch
        example also used `queries.txt` without creating it, so the
        second command of the example died on a missing file.
        """
        text = _cached_text(_ROOT / "README.md")
        self.assertIn("uv run --frozen resembl import --force tests/test_data", text)
        self.assertIn("uv run --frozen resembl find-batch --file queries.txt", text)
        self.assertIn("> queries.txt", text)

    def test_contributor_docs_name_the_uv_version_ci_installs(self) -> None:
        text = _cached_text(_ROOT / ".github" / "actions" / "setup-uv" / "action.yml")
        version = _UV_VERSION_RE.search(text)
        assert version is not None
        for doc in ("AGENTS.md", "CONTRIBUTING.md"):
            prose = " ".join(_cached_text(_ROOT / doc).split())
            stated = f"CI installs uv {version.group(1)}."
            self.assertTrue(stated in prose, f"{doc} does not say {stated!r}")

    def test_contributing_make_free_check_matches_make_check(self) -> None:
        """CONTRIBUTING's make-free gate spells out every `make check` uv step.

        Windows has no make by default, so CONTRIBUTING promises the loop is
        reachable without it; a make-free block spelling only the install
        left the pre-push gate itself make-only. Each line below must stay
        the command `make check` runs (ty, ruff, black --check, pylint,
        pytest, in that order).
        """
        text = _cached_text(_ROOT / "CONTRIBUTING.md")
        for command in (
            "uv run --frozen --extra dev ty check --error-on-warning",
            "uv run --frozen --extra dev ruff check .",
            "uv run --frozen --extra dev black --check .",
            "uv run --frozen --extra dev pylint resembl/ tests/ fuzzers/ benchmarks/",
            "uv run --frozen --extra dev pytest -q",
        ):
            self.assertIn(command, text, f"CONTRIBUTING make-free gate missing {command!r}")

    def _run_sync_script(self, failures: int) -> tuple[subprocess.CompletedProcess[str], list[str]]:
        """uv_sync.sh under a fake ``uv`` failing *failures* times and a ``sleep`` that logs."""
        with tempfile.TemporaryDirectory() as scratch:
            bindir = Path(scratch)
            calls, count = bindir / "calls", bindir / "count"
            count.write_text("0", encoding="utf-8")
            for name, body in (
                (
                    "uv",
                    (
                        f'echo "uv $*" >> "{calls}"\n'
                        f'n=$(( $(cat "{count}") + 1 )); echo "$n" > "{count}"\n'
                        f'[ "$n" -gt {failures} ]\n'
                    ),
                ),
                ("sleep", f'echo "sleep $*" >> "{calls}"\n'),
            ):
                fake = bindir / name
                fake.write_text("#!/bin/sh\n" + body, encoding="utf-8")
                fake.chmod(0o755)
            result = subprocess.run(
                ["bash", str(_UV_SYNC_SCRIPT), "--locked", "--extra", "dev"],
                env={**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}"},
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            return result, calls.read_text(encoding="utf-8").splitlines()

    @unittest.skipIf(_STUBS_UNSUPPORTED, "POSIX-shell stubs; the Windows sync step covers it")
    def test_a_failed_uv_sync_is_retried_after_a_growing_pause(self) -> None:
        result, calls = self._run_sync_script(failures=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        sync = "uv sync --locked --extra dev"
        self.assertEqual(calls, [sync, "sleep 5", sync, "sleep 10", sync])

    @unittest.skipIf(_STUBS_UNSUPPORTED, "POSIX-shell stubs; the Windows sync step covers it")
    def test_a_uv_sync_failing_every_attempt_fails(self) -> None:
        result, calls = self._run_sync_script(failures=3)
        self.assertEqual(result.returncode, 1)
        self.assertIn("uv sync failed after 3 attempts", result.stderr)
        self.assertEqual(sum(line.startswith("uv sync") for line in calls), 3)

    @unittest.skipIf(shutil.which("make") is None, "make not on PATH")
    def test_make_install_syncs_through_the_retrying_script(self) -> None:
        """`make install`, run by people and landing scripts, meets the failed download CI meets."""
        commands = subprocess.run(
            ["make", "-n", "install"],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        ).stdout.splitlines()
        self.assertIn("bash .github/actions/uv-sync/uv_sync.sh --locked --extra dev", commands)
        self.assertFalse([line for line in commands if line.startswith("uv sync")], commands)

    def test_no_uv_call_resolves_outside_the_retrying_sync(self) -> None:
        """Only uv_sync.sh resolves; every other uv call reads uv.lock as it is.

        `uv run --locked` and `uv export --locked` re-check the lock against the
        release-URL atheris wheel on every call, and one such check read GitHub's
        501 page (Code Coverage run 46577099815, `make coverage`). A Makefile
        recipe or workflow line that runs `uv run` or `uv export` without
        `--frozen`, or `uv sync` or `uv lock` itself, is a download no retry
        covers. `uv build` and `uv pip install` fetch from PyPI, not from a
        release URL, and are not matched here.
        """
        resolving = _RESOLVING_UV_RE
        for path in [_ROOT / "Makefile", *_WORKFLOWS]:
            for number, line in enumerate(_cached_lines(path), 1):
                if line.lstrip().startswith("#"):
                    continue
                with self.subTest(file=path.name, line=number):
                    self.assertIsNone(resolving.search(line), line.strip())
        makefile = _cached_text(_ROOT / "Makefile")
        self.assertIn("UV_SYNC := bash .github/actions/uv-sync/uv_sync.sh\n", makefile)
        self.assertIn("UV_RUN := uv run --frozen --extra dev\n", makefile)

    def test_make_test_loop_names_the_dev_extra(self) -> None:
        """`make test`/`make lint` from a clean clone carry `--extra dev`.

        A bare `uv run --frozen` with no .venv (or after a runtime-only
        `uv sync`) creates a runtime-only environment: pytest then rejects
        addopts' `--benchmark-disable` and black/pylint fail to spawn,
        because every tool the loop runs lives in the dev extra. CI never
        saw it (its sync step passes `--extra dev` first); a fresh clone
        following CONTRIBUTING hit it before `make install` ran.
        """
        make = shutil.which("make")
        if make is None:
            self.skipTest("make not on PATH")
        for goal, needles in (
            ("test", ("--extra dev", "pytest")),
            ("lint", ("--extra dev", "pylint")),
            ("format", ("--extra dev", "black")),
            ("types", ("--extra dev", "ty check")),
        ):
            with self.subTest(goal=goal):
                out = subprocess.run(
                    ["make", "-n", goal],
                    cwd=_ROOT,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=True,
                ).stdout
                for needle in needles:
                    self.assertIn(needle, out)
        for doc in ("README.md", "CONTRIBUTING.md"):
            text = _cached_text(_ROOT / doc)
            with self.subTest(doc=doc):
                self.assertIn("uv run --frozen --extra dev pytest", text)

    def test_pre_commit_hooks_name_the_dev_extra(self) -> None:
        """The commit gate carries `--extra dev` like the Makefile loop does.

        Fresh-clone bootstrap is `uv sync --locked` (runtime-only) followed
        by a commit, or a `.venv` synced without the dev extra: the hooks
        then fail with `Failed to spawn: black` at commit time, while
        `make test`/`make lint` self-heal because UV_RUN names the extra.
        `ty` already carried it; black/ruff/pylint must too, so the first
        commit works without `make install` having run.
        """
        text = _cached_text(_ROOT / ".pre-commit-config.yaml")
        for entry in (
            "uv run --locked --extra dev black",
            "uv run --locked --extra dev ruff check",
            "uv run --locked --extra dev ty check",
            "uv run --locked --extra dev pylint",
        ):
            with self.subTest(entry=entry):
                self.assertIn(entry, text)

    def test_every_uv_sync_retries_through_the_shared_action(self) -> None:
        """Every workflow sync runs uv_sync.sh through the uv-sync action.

        uv reads the release-URL atheris wheel's METADATA with a suffix range request,
        which GitHub's release storage answers 501 with an XHTML page; now and then the
        bytes uv then reads start with that page and the sync fails without a retry of
        its own. The lock's hashes refuse wrong bytes, so a retry is safe.
        """
        script = _cached_text(_UV_SYNC_SCRIPT)
        for needed in (
            "MAX_ATTEMPTS=3",
            "RETRY_BASE_DELAY_SECONDS=5",
            "for ((attempt = 1; attempt <= MAX_ATTEMPTS; attempt++))",
            "sleep $((attempt * RETRY_BASE_DELAY_SECONDS))",
            'uv sync "$@"',
        ):
            with self.subTest(needed=needed):
                self.assertIn(needed, script)
        action = _cached_text(_UV_SYNC_SCRIPT.parent / "action.yml")
        self.assertIn("UV_SYNC_ARGS: ${{ inputs.args }}", action)
        self.assertIn('bash "${GITHUB_ACTION_PATH}/uv_sync.sh" "${sync_args[@]}"', action)
        syncing = 0
        for path in _WORKFLOWS:
            text = _cached_text(path)
            with self.subTest(workflow=path.name):
                self.assertNotRegex(text, _RUN_UV_SYNC_RE, "sync without retries")
            syncing += text.count("uses: ./.github/actions/uv-sync")
        # Exact count, not >0: five sync jobs (coverage 1, pylint 1,
        # tests 3) run through the retrying action; a >0 check passed
        # a workflow that dropped the action for a bare sync in one
        # job while another job still used it.
        self.assertEqual(syncing, 5)

    def test_os_classifiers_match_ci_portability_matrix(self) -> None:
        """pyproject.toml OS classifiers name exactly the CI-tested platforms.

        The classifiers are the claim indexers and users read; the CI matrix
        is the evidence.  A classifier added without a runner (or a runner
        dropped without removing the classifier) makes support asserted and
        never tested.  Linux is the `test` job's `ubuntu-26.04`; macOS and
        Windows are the `portability` job's matrix.
        """
        text = _cached_text(_ROOT / "pyproject.toml")
        for classifier in (
            "Operating System :: POSIX :: Linux",
            "Operating System :: MacOS",
            "Operating System :: Microsoft :: Windows",
        ):
            with self.subTest(classifier=classifier):
                self.assertIn(classifier, text)
        self.assertNotIn('"Operating System :: OS Independent"', text)
        workflows = _cached_text(_ROOT / ".github" / "workflows" / "tests.yml")
        self.assertIn("runs-on: ubuntu-26.04", workflows)
        self.assertIn("os: [macos-15, windows-2025]", workflows)

    def test_dockerignore_patterns_agree(self) -> None:
        """Root and service .dockerignore files carry the same patterns.

        service/Dockerfile is built from the root context, so the root
        file is the one Docker reads. The service/ copy is kept in sync
        by eye; a pattern present in one but not the other lets a local
        database, WAL sidecar or benchmark cache drift back into the
        context the other file excludes.
        """

        def patterns(path: Path) -> set[str]:
            result: set[str] = set()
            for line in _cached_lines(path):
                stripped = line.strip()
                # ``stripped`` starts with the same first non-whitespace
                # character ``line.lstrip()`` did (trailing whitespace
                # cannot move the first character), so the comment
                # test on it is the old ``lstrip()`` test verbatim --
                # one strip per line instead of two.
                if stripped and not stripped.startswith("#"):
                    result.add(stripped)
            return result

        root = patterns(_ROOT / ".dockerignore")
        service = patterns(_ROOT / "service" / ".dockerignore")
        self.assertEqual(root, service)
        for needed in (
            "benchmarks",
            "*.db-wal",
            "**.db-wal",
            "*.db-shm",
            "**.db-shm",
            "*.duckdb",
            "**.duckdb",
            "*.duckdb-wal",
            "**.duckdb-wal",
            "*.sqlite3-wal",
            "**.sqlite3-wal",
            "*.sqlite3-shm",
            "**.sqlite3-shm",
        ):
            with self.subTest(pattern=needed):
                self.assertIn(needed, root)

    def test_go_version_agrees_everywhere(self) -> None:
        """go.mod, Dockerfile, Makefile, docs and service.yml name one Go version."""
        self.assertEqual(go_version_disagreements(_go_version_texts()), [])

    def test_every_pytest_job_installs_the_pinned_go(self) -> None:
        """A job that runs pytest installs the Go patch service.yml pins.

        The suite drives `make service-test-one` and the Go half of the
        runtime attestation, and the Makefile runs Go with GOTOOLCHAIN=local.
        On the runner's own Go 1.26.11, go.mod's `go 1.27` is refused and
        `test_service_test_one_no_match_fails` fails (run 47747571538).
        """
        service = _cached_text(_ROOT / ".github" / "workflows" / "service.yml")
        pinned = _GO_PINNED_RE.search(service)
        assert pinned is not None
        # Per-workflow floor: a workflow whose job split matched no
        # pytest/coverage job (or lost its ``jobs:`` block) would pass
        # on other workflows' jobs alone, running its Go-driving suite
        # on the runner's ambient Go while this gate stayed green.
        # Name which workflow went unchecked instead of guessing later.
        checked = 0
        for workflow in _WORKFLOWS:
            text = _cached_text(workflow)
            jobs = _JOB_SPLIT_RE.split(text.split("\njobs:\n", 1)[1])
            gated = 0
            for job in jobs:
                if "pytest" not in job and "make coverage" not in job:
                    continue
                gated += 1
                with self.subTest(workflow=workflow.name, job=job.split(":", 1)[0].strip()):
                    self.assertTrue("actions/setup-go@" in job, "no setup-go step")
                    self.assertTrue(f"go-version: '{pinned.group(1)}'" in job, "Go not pinned")
            if gated:
                checked += 1
            elif "pytest" in text or "make coverage" in text:
                self.fail(f"{workflow.name}: pytest/coverage present but no job chunk matched")
        self.assertEqual(
            checked,
            2,
            "expected the tests and coverage workflows' pytest/coverage jobs to be checked",
        )

    def test_docker_jobs_run_on_a_github_hosted_only_label(self) -> None:
        """A job needing Docker never names a label the self-hosted runner carries.

        The repository's self-hosted runner has no Docker by design and
        registers ``ubuntu-24.04``, so a ``services:`` or ``docker`` job on
        that label landed there and failed at "Initialize containers".
        Labels only AND together, so the job names ``ubuntu-26.04``, which
        only GitHub-hosted runners carry.
        """
        docker_jobs = 0
        for workflow in _WORKFLOWS:
            text = _cached_text(workflow)
            for job in _JOB_SPLIT_RE.split(text.split("\njobs:\n", 1)[1]):
                if "services:" not in job and "docker " not in job:
                    continue
                docker_jobs += 1
                with self.subTest(workflow=workflow.name, job=job.split(":", 1)[0].strip()):
                    self.assertIn("runs-on: ubuntu-26.04", job)
                    self.assertNotIn("runs-on: ubuntu-24.04", job)
        # coverage, tests.yml's test job, and service.yml's image build.
        self.assertEqual(docker_jobs, 3)

    def test_codeql_go_analysis_installs_the_pinned_go(self) -> None:
        """CodeQL's Go extractor runs `go`, so the job installs the pinned patch.

        Without setup-go it used whatever Go the runner carried, and a
        runner with none failed the analysis ("exec: go: executable file
        not found").
        """
        service = _cached_text(_ROOT / ".github" / "workflows" / "service.yml")
        pinned = _GO_PINNED_RE.search(service)
        assert pinned is not None
        codeql = _cached_text(_ROOT / ".github" / "workflows" / "codeql.yml")
        self.assertIn("actions/setup-go@", codeql)
        self.assertIn(f"go-version: '{pinned.group(1)}'", codeql)
        self.assertIn("if: matrix.language == 'go'", codeql)
        self.assertLess(codeql.index("actions/setup-go@"), codeql.index("codeql-action/init@"))

    def test_a_dockerfile_go_patch_must_be_the_one_service_yml_pins(self) -> None:
        """Another patch or another minor in the Dockerfile image is a disagreement."""
        texts = _go_version_texts()
        dockerfile = texts["service/Dockerfile"]
        image = _GO_IMAGE_RE.search(dockerfile)
        assert image is not None
        minor, patch = image.group(1), image.group(2)
        major, minor_number = minor.split(".")
        # The "other patch" must differ from the patch service.yml pins,
        # not just from the Dockerfile's: a minor-only image (no patch)
        # with pinned patch 1 would generate 0+1 == the pinned patch,
        # which agrees and falsely fails this test.
        pinned_match = _GO_PINNED_RE.search(texts[".github/workflows/service.yml"])
        pinned_patch = int(pinned_match.group(1).rsplit(".", 1)[1]) if pinned_match else -1
        other_patch = int(patch or 0) + 1
        if other_patch == pinned_patch:
            other_patch += 1
        for label, replacement in (
            ("other patch", f"golang:{minor}.{other_patch}-alpine"),
            ("other minor", f"golang:{major}.{int(minor_number) + 1}-alpine"),
        ):
            with self.subTest(label):
                changed = dict(texts)
                changed["service/Dockerfile"] = dockerfile.replace(image.group(0), replacement)
                self.assertNotEqual(go_version_disagreements(changed), [])

    def test_every_workflow_declares_top_level_permissions(self) -> None:
        """Every workflow declares a top-level `permissions:` block.

        Without one, a workflow inherits the repository default token
        permissions (which may be broader than `contents: read`) instead
        of the least privilege the job needs. A job-level block cannot
        narrow a workflow that declares none; the top level is the
        ceiling for every job in the file.
        """
        # An empty glob (workflows moved/renamed) would loop over
        # nothing and pass while no workflow declares permissions.
        self.assertGreater(len(_WORKFLOWS), 0, "no workflow files found to check")
        for workflow in _WORKFLOWS:
            text = _cached_text(workflow)
            with self.subTest(workflow=workflow.name):
                self.assertRegex(
                    text,
                    _PERMISSIONS_RE,
                    f"{workflow.name}: no top-level permissions: block",
                )

    def test_write_permissions_belong_to_the_job_that_writes(self) -> None:
        """A workflow of several jobs grants no write scope to all of them."""
        for workflow in _WORKFLOWS:
            head, _, jobs = _cached_text(workflow).partition("\njobs:")
            if len(re.findall(r"(?m)^  [\w-]+:$", jobs)) < 2:
                continue
            with self.subTest(workflow=workflow.name):
                self.assertNotRegex(head, r"(?m)^  [a-z-]+: write\b")

    def test_run_steps_build_no_package(self) -> None:
        """`uv run` in a workflow uses the synced environment and never runs a setup script."""
        runs = [
            (workflow.name, line.strip())
            for workflow in _WORKFLOWS
            for line in _cached_text(workflow).splitlines()
            if re.search(r"^\s*(?:run: )?uv run ", line)
        ]
        self.assertGreaterEqual(len(runs), 7)
        for name, line in runs:
            with self.subTest(workflow=name, line=line[:60]):
                self.assertIn(" --no-build ", line)

    def test_service_smoke_step_is_pipefail_safe(self) -> None:
        """The service image smoke step must not pipe `-h` into grep.

        `resembl-service -h` exits 1 (Go's flag package), so a
        `docker run ... -h 2>&1 | grep -q` pipeline fails under any
        shell with `pipefail` even when the usage line is present,
        while the default GitHub shell (no pipefail) masks a docker
        failure whose output happens to match. Capturing the output
        first and grepping the capture works under both.
        """
        text = _cached_text(_ROOT / ".github" / "workflows" / "service.yml")
        self.assertNotIn(
            "docker run --rm resembl-service:ci -h 2>&1 | grep",
            text,
            "service smoke step pipes the exit-1 -h output into grep",
        )
        self.assertIn("|| true", text)
        self.assertIn("Usage of resembl-service:", text)

    def test_timing_artifacts_fail_when_missing(self) -> None:
        """A junit upload with no file fails the job instead of warning.

        `if-no-files-found: warn` reads as a green step with no timings
        saved: a pytest run that never wrote its --junitxml (crashed
        before the report, wrong path) then hides the per-test times
        the upload exists to keep, and the job still passes.

        Presence checks must pair up: every junitxml the suite writes
        needs an upload whose ``path:`` names that same file with an
        error on missing, and every junit upload needs a writer.  A
        bare ``in`` check passes when the upload points at a stale or
        differently named file (error never fires, timings never
        uploaded) or when a second junitxml has no upload at all --
        a dropped result line read as a pass.
        """
        # The coverage workflow runs `make coverage`, whose recipe is
        # the junitxml writer; pair its upload path with the Makefile.
        makefile = _cached_text(_ROOT / "Makefile")
        pairs = {
            ".github/workflows/tests.yml": (
                ("junit-test.xml", "junit-test.xml"),
                ("junit-portability.xml", "junit-portability.xml"),
            ),
            ".github/workflows/coverage.yml": (
                ("build/junit-coverage.xml", "build/junit-coverage.xml"),
            ),
            ".github/workflows/service.yml": (("build/junit-go.json", "build/junit-go.json"),),
        }
        for rel, pairs_for_file in pairs.items():
            text = _cached_text(_ROOT / rel)
            writer_text = makefile if rel.endswith(("coverage.yml", "service.yml")) else text
            with self.subTest(workflow=rel):
                self.assertNotIn("if-no-files-found: warn", text)
                # A `continue-on-error` writer step turns a failing
                # suite into a green job whose junit file still uploads
                # (`if: always()` below): the timings would read as a
                # passing verdict over failures nobody gated on.
                self.assertNotIn("continue-on-error", text)
                self.assertIn("if-no-files-found: error", text)
                # Every timings writer must be one of the paired
                # files, and every pair must be written and uploaded.
                # Python writes via --junitxml=<path>; the Go leg
                # captures `go test -json` output to its file.
                if any(p.endswith(".json") for p, _ in pairs_for_file):
                    self.assertIn("go test -race -count=1 -v -json", writer_text)
                    written = _JSON_REDIRECT_RE.findall(writer_text)
                else:
                    written = _JUNITXML_WRITE_RE.findall(writer_text)
                self.assertEqual(sorted(written), sorted(p for p, _ in pairs_for_file), writer_text)
                for written_path, uploaded_path in pairs_for_file:
                    with self.subTest(junitxml=written_path):
                        if not written_path.endswith(".json"):
                            self.assertIn(f"--junitxml={written_path}", writer_text)
                        self.assertRegex(text, _uploaded_path_re(uploaded_path))
                        # The upload block naming this path must carry
                        # the error setting within its first lines
                        # (before retention-days / the next step).
                        block = text.split(f"path: {uploaded_path}", 1)[1]
                        self.assertIn("if-no-files-found: error", "\n".join(block.splitlines()[:3]))

    def test_artifact_names_are_unique_per_run(self) -> None:
        """Concurrent runs of one workflow must not collide on artifact names.

        `upload-artifact` v4+ refuses a second upload under a name that
        already exists in the run's artifact namespace, and a commit
        pushed to `main` and then tagged fires both a branch run and a
        tag run for the same sha: sha-only names (`resembl-dist-<sha>`,
        `sbom-cyclonedx-<sha>`) collide across those runs, and the
        concurrency group is keyed on `github.ref` (branch and tag refs
        differ, and a sha group let a main push cancel the tag run that
        attests), so it does not serialize them either. The name
        therefore carries the run id and attempt like the junit names
        do, however the group is keyed. The concurrency group keys on
        the ref, not the sha (each workflow's head comment gives the
        reason: a sha group put the tag run that attests/inventories
        in the same group as the main run and let a later main push
        cancel it), so the run-id-and-attempt in the name is what
        keeps the unserialized branch and tag runs from colliding.
        Tag runs never cancel.
        """
        for rel in (".github/workflows/build.yml", ".github/workflows/sbom.yml"):
            text = _cached_text(_ROOT / rel)
            with self.subTest(workflow=rel):
                head = text.split("jobs:", 1)[0]
                self.assertIn("group: ", head)
                self.assertIn("${{ github.ref }}", head)
                self.assertNotIn("github.sha }}", head)
                self.assertIn(
                    "cancel-in-progress: ${{ !startsWith(github.ref, 'refs/tags/') }}",
                    head,
                    "tag runs must never be cancelled by a later group member",
                )
                # \S+ can never match these names: the ${{ ... }}
                # expressions contain spaces, so the old pattern
                # collected zero names and the loop below decided
                # nothing (a sha-only artifact name, or one dropped
                # entirely, passed). Match the whole remainder of
                # the line and require at least one sha-named
                # artifact per workflow was actually checked.
                checked = 0
                for name in _STEP_NAME_RE.findall(text):
                    if "${{ github.sha }}" in name:
                        checked += 1
                        with self.subTest(artifact=name):
                            self.assertIn("${{ github.run_id }}", name)
                            self.assertIn("${{ github.run_attempt }}", name)
                self.assertGreater(checked, 0, f"no sha-named artifact in {rel} to check")

    def test_every_matrix_workflow_disables_fail_fast(self) -> None:
        """Every matrix workflow sets `fail-fast: false`, so no leg is cancelled unseen.

        The default cancels the sibling legs when one leg fails: a
        cancelled leg records no verdict and no timings, so the run
        shows one leg's failure and never the other's result --
        tests.yml and codeql.yml already opt out. pylint.yml was the
        one matrix that did not, so a 3.14 failure cancelled the
        3.15.2 leg before pylint ever ran on it. Count strategies
        against opt-outs per file: a file-level presence check passes
        when a second matrix job in the same file forgets its own.
        """
        checked = 0
        for workflow in _WORKFLOWS:
            lines = _cached_lines(workflow)
            # One strip per line counts both spellings in a single scan
            # instead of two ``strip()`` passes over the same lines:
            # same stripped strings, same two counts.
            strategies = 0
            opt_outs = 0
            for line in lines:
                stripped = line.strip()
                if stripped == "strategy:":
                    strategies += 1
                elif stripped == "fail-fast: false":
                    opt_outs += 1
            if not strategies:
                continue
            checked += 1
            with self.subTest(workflow=workflow.name):
                self.assertEqual(
                    opt_outs,
                    strategies,
                    f"{workflow.name}: {strategies} matrix job(s) but "
                    f"{opt_outs} fail-fast: false opt-out(s)",
                )
        self.assertEqual(
            checked,
            3,
            "expected the tests, codeql and pylint matrix workflows to be checked",
        )


if __name__ == "__main__":
    unittest.main()
