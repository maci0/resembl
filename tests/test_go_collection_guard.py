"""Every declared Go service test is collected by a gate that runs it.

The Python half is ``test_collection_guard.py``: a ``test_*.py`` file
pytest never collects runs nowhere. The Go half had no such guard:
``go test ./...`` collects by package, so a test renamed out of the
``Test``/``Benchmark``/``Fuzz`` shape, a ``_test.go`` file moved under a
nested module, or a build tag that excludes a file on every gate
platform leaves its tests running nowhere while every gate stays
green. This guard declares coverage from the sources and requires the
host ``go test -list`` output to name each declared test, benchmark
and fuzz target at least once.

Build-tagged files name the gap this guard cannot close by listing:
a file tagged ``//go:build unix`` is collected on a Unix host and
excluded on Windows, and ``go test -list`` cannot run a foreign
GOOS binary. Those files are covered instead by the cross-compile
``go vet`` loop in ``make service-check`` (which typechecks test
files for windows/darwin/js/wasip1 without linking a binary nobody
runs); this guard requires each tagged file's tests to be declared
here so a new one cannot silently join that uncovered set without
naming it, and requires the Makefile loop to keep naming every GOOS
the tagged files need.
"""

import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

#: Declared Go test entry points, by line scan over the ASCII source.
_GO_TEST_RE = re.compile(r"^func (Test\w+|Benchmark\w+|Fuzz\w+)\s*\(", re.MULTILINE)
_GO_BUILD_TAG_RE = re.compile(r"^//go:build\s+(.+)$", re.MULTILINE)
#: Compiled once, like the patterns above: a raw-string ``re.findall``
#: re-walked the re cache on every tagged file / test below.
_GO_CROSS_TARGET_RE = re.compile(r'"(\w+) (\w+)"')
_TAG_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")

#: GOOS values the cross-compile vet loop in ``service-check`` must keep
#: naming. A tagged test file for one of these GOOSes is typechecked
#: only there; dropping the GOOS from the loop drops its compile check.
_CROSS_GOOS = ("windows", "darwin", "js", "wasip1")


def _go_test_list(root: Path) -> set[str]:
    """Return every test/benchmark/fuzz name ``go test -list`` reports.

    Runs the real toolchain in the shipped ISA pin (``GOAMD64=v1`` /
    ``GOARM64=v8.0`` / empty ``GOEXPERIMENT``), as the Makefile gates
    do, so a contributor shell exporting a wider level or a non-empty
    experiment cannot change what is collected here. ``-list`` compiles
    each test binary and prints the collected names without running
    them; the per-package ``ok`` lines are dropped.
    """
    env = os.environ.copy()
    env.update(
        GOFLAGS="-mod=readonly",
        GOTOOLCHAIN="local",
        GOAMD64="v1",
        GOARM64="v8.0",
        GOEXPERIMENT="",
        # Pin GOFIPS140 off: a non-empty env value overrides a
        # GOENV-file FIPS module (verified go1.27.4, unlike empty
        # GOEXPERIMENT=), so listing compiles the shipped codegen.
        # A GOENV-file GOEXPERIMENT still escapes the empty pin
        # (Makefile GO_EFFECTIVE_CHECK); -list only names collected
        # tests, which an experiment does not change, and the
        # Makefile gates refuse it before running any test binary.
        GOFIPS140="off",
    )
    result = subprocess.run(
        [shutil.which("go") or "go", "test", "-list", ".*", "./..."],
        cwd=root / "service",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=300,
        env=env,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"go test -list failed (exit {result.returncode}):\n"
            f"{result.stdout}\n{result.stderr}"
        )
    listed: set[str] = set()
    for line in result.stdout.splitlines():
        name = line.strip()
        if name and not name.startswith(("ok ", "?")):
            listed.add(name)
    return listed


class GoCollectionGuardTests(unittest.TestCase):
    """The collected Go test list covers every declared Go test."""

    def test_every_declared_go_test_is_collected(self) -> None:
        """Each declared Test/Benchmark/Fuzz appears in ``go test -list``.

        Declared names come from a line scan of every ``_test.go``
        under ``service/``. A test collected on the host must appear
        in the listing; a test excluded by a build tag on the host is
        allowed to be absent only when its file carries that tag, so
        the tag -- not a silent rename or move -- is what accounts
        for the absence, and the cross-GOOS vet loop below must still
        name a GOOS its tag admits.
        """
        if shutil.which("go") is None:
            # Fail, not skip: ``make test`` runs this guard on a machine
            # with no Go and the Makefile's SKIP_NOTES names the Go
            # attestation half's skip, but nothing else names this
            # guard's, so a green run read as every declared Go test
            # collected while the guard ran nowhere. CI installs Go
            # 1.27.4 in every job that runs this suite (tests.yml's
            # test and portability jobs, coverage.yml), so a missing
            # toolchain here is a broken local environment, not an
            # optional platform -- the same shape DuckDB's
            # ``_require_duckdb`` refuses. ``-rs`` in addopts would
            # print the skip reason, but a skip count beside a green
            # verdict still reads as covered at a glance.
            self.fail(
                "no go on PATH; the Go collection guard needs a toolchain "
                "(Go 1.27+; see service/go.mod). Install Go or run via a "
                "CI job that installs it (tests.yml/coverage.yml); "
                "refusing a silent skip of the collection verdict"
            )
        root = Path(__file__).resolve().parent.parent
        declared: dict[str, str] = {}
        tagged: dict[str, str] = {}
        for path in sorted((root / "service").rglob("*_test.go")):
            text = path.read_bytes().decode("utf-8", errors="replace")
            tag_match = _GO_BUILD_TAG_RE.search(text)
            tag = tag_match.group(1).strip() if tag_match else ""
            for name in _GO_TEST_RE.findall(text):
                declared[name] = path.relative_to(root).as_posix()
                if tag:
                    tagged[name] = tag
        self.assertTrue(declared, "no declared Go tests under service/; guard would pass vacuously")
        listed = _go_test_list(root)
        missing = sorted(name for name in declared if name not in listed and name not in tagged)
        self.assertEqual(
            missing,
            [],
            f"declared Go tests collected nowhere on this host: {missing}",
        )
        # Every tagged absence must be accounted for by a GOOS the
        # cross-compile loop still vets: the loop is the only gate
        # that compiles those files, so dropping its GOOS would leave
        # them compiling nowhere. Tags are tokenized, never substring
        # matched: ``"js" in "json"`` read a nonsense ``//go:build
        # json`` tag (compiles on no platform, listed nowhere) as
        # admitting the ``js`` GOOS, so its tests passed this guard
        # while running nowhere -- the exact silent-collection loss
        # this guard exists to refuse. A token admits its GOOS (``unix``
        # admits every Unix GOOS here, darwin included via the loop);
        # a negated token (``!windows``) admits the complement, which
        # the host listing above already covers where it applies.
        makefile = (root / "Makefile").read_text(encoding="utf-8")
        cross_targets = _GO_CROSS_TARGET_RE.findall(makefile)
        vetted_goos = {goos for goos, _arch in cross_targets if goos in _CROSS_GOOS}
        for name, tag in sorted(tagged.items()):
            tokens = set(_TAG_TOKEN_RE.findall(tag))
            admitted = {goos for goos in _CROSS_GOOS if goos in tokens}
            if "unix" in tokens:
                admitted.add("darwin")
            needs_loop = sorted(admitted & {"windows", "js", "wasip1"})
            for goos in needs_loop:
                self.assertIn(
                    goos,
                    vetted_goos,
                    f"{name} ({declared[name]}, tag {tag!r}) needs GOOS={goos} "
                    "in the service-check cross-compile loop, which is the "
                    "only gate compiling it",
                )
            self.assertTrue(
                admitted or "!" in tag,
                f"{name} ({declared[name]}) has build tag {tag!r} naming no "
                "covered GOOS; its tests compile nowhere",
            )

    def test_nonsense_build_tag_admits_no_goos(self) -> None:
        """Planted fault: ``//go:build json`` compiles nowhere.

        Substring matching read ``"js"`` inside ``"json"`` as the
        ``js`` GOOS, so a test under that tag was collected nowhere
        yet passed the guard. Tokenized admission names no covered
        GOOS for it, so the verdict above refuses it.
        """
        tokens = set(_TAG_TOKEN_RE.findall("json"))
        admitted = {goos for goos in _CROSS_GOOS if goos in tokens}
        self.assertEqual(admitted, set(), "json must not tokenize as the js GOOS")
        # Real tags still tokenize to their GOOS.
        win_tokens = set(_TAG_TOKEN_RE.findall("windows"))
        self.assertEqual({g for g in _CROSS_GOOS if g in win_tokens}, {"windows"})
        multi = set(_TAG_TOKEN_RE.findall("unix || windows || js || wasip1"))
        self.assertIn("unix", multi)


if __name__ == "__main__":
    unittest.main()
