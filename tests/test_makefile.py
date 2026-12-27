"""Exercise recipe shell flags through the shipped Makefile on real shells."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from functools import cache
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]

# Compiled once at import instead of re-parsed per call: these two
# searches run per bench-mode assertion below.
_PASSED_RE = re.compile(r"(\d+) passed")
_BENCH_MODE_RE = re.compile(r"^resembl bench: python \S+; (\S+) ", re.MULTILINE)
# Compiled once, like the patterns above: assertRegex re-parses a
# string pattern on every call.
_CONSTRAINTS_HASH_RE = re.compile(r"--hash=sha256:[0-9a-f]{64}")
_BENCH_SERVE_FIND_RE = re.compile(
    r"^BenchmarkServeFind-[1-9]\d*\s+[1-9]\d*\s+\d+\s+ns/op", re.MULTILINE
)
_PASSED_SUMMARY_RE = re.compile(r"^6 passed in [0-9.]+s$")
_DIST_PATHSPEC_RE = re.compile(r"(?m)^DIST_PATHSPEC := (.+)$")
_DIST_ARCHIVE_RE = re.compile(
    r"git \$\(GIT_DIR_ARG\) archive HEAD --format=tar --output=\$\$snap\.tar \$\(DIST_PATHSPEC\)"
)
# Compiled once: the ISA-pin test searched every dry-run line with a
# string pattern, re-parsing it per line.
_GO_INVOCATION_RE = re.compile(r"\bgo (?:vet|test|build)\b")
# Compiled once, like the patterns above: assertRegex re-parses a
# string pattern on every call, and the help test asserts per line.
_BACKUP_DRILL_GAP_RE = re.compile(r"backup-restore-drill\s+Prove")


@cache
def _which(name: str) -> str | None:
    """``_which(name)``, memoized: PATH lookups never change mid-run."""
    return shutil.which(name)


@cache
def _shell_pipefail(name: str) -> bool:
    """Whether *name* supports ``-o pipefail``, probed once per shell."""
    shell = _which(name)
    if shell is None:
        return False
    capability = subprocess.run(
        [shell, "-o", "pipefail", "-c", "false | true"],
        capture_output=True,
        text=True,
        check=False,
    )
    # Unsupported options exit 2; a supported failing pipeline exits 1.
    return capability.returncode == 1


@cache
def _makefile_text() -> str:
    """The shipped Makefile's text, read once per run."""
    return (_ROOT / "Makefile").read_text(encoding="utf-8")


@cache
def _text_at(relative: str) -> str:
    """Checkout text at *relative*, read once per run (files do not change mid-run)."""
    return (_ROOT / relative).read_text(encoding="utf-8")


@cache
def _make_dry_run(args: tuple[str, ...]) -> tuple[int, str, str]:
    """One ``make -n`` run's ``(returncode, stdout, stderr)``, memoized.

    ``test_service_bench_dry_run_is_shipped_mode`` (plain env) and the
    ISA-pin test (ambient v3 env) both dry-run ``service-bench
    BENCH=BenchmarkServeFind``; the bench target refuses instead of
    pinning, so its output does not depend on GOAMD64/GOEXPERIMENT and
    the second run paid another identical make subprocess (~15ms)
    for the same verdict. Memoized for the process: the Makefile does
    not change mid-run, and a failed run is returned (not raised) so
    each pin still fails on its own assertions over the same output.
    """
    make = _which("make")
    if make is None:  # callers skip first; keep the helper total
        return 127, "", "make is required"
    result = subprocess.run(
        [make, "-n", *args],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode, result.stdout, result.stderr


@cache
def _bench_disabled_run() -> tuple[int, str, str]:
    """One disabled ``tests/test_bench.py`` run: ``(returncode, stdout, stderr)``.

    ``test_bench_tests_name_their_build_mode`` (disabled mode lines)
    and the disabled half of ``test_make_bench_measures_rounds_not_a_disabled_pass``
    both need the same run's stdout/stderr; running it twice paid two
    identical pytest subprocesses (~1s each) for one verdict pair.
    Memoized for the process: the corpus does not change mid-run, and
    a failed run is returned (not raised) so each pin still fails on
    its own assertions over the same output. The enabled ``make bench``
    half keeps its own subprocess: it drives the real target, a
    different code path.
    """
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_bench.py",
            "-s",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=300,
    )
    return result.returncode, result.stdout, result.stderr


class MakefileShellTests(unittest.TestCase):
    """Reject unsupported flags while retaining available pipeline fail-fast."""

    def shell_check(self, name: str, pipefail: bool | None = None) -> None:
        """Run help and a failing pipeline using the named shell, if installed."""
        shell = _which(name)
        make = _which("make")
        if shell is None or make is None:
            self.skipTest(f"{name} and make are required")
        if pipefail is None:
            pipefail = _shell_pipefail(name)
        # A Windows path with spaces is split by Make's shell probe.
        if os.name == "nt":
            shell = name
        root = _ROOT
        help_result = subprocess.run(
            [make, "help", f"SHELL={shell}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn("dist-verify", help_result.stdout)
        self.assertIn("sbom", help_result.stdout)
        self.assertIn("bench", help_result.stdout)
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / "Makefile"
            probe.write_text(
                "include Makefile\n"
                "shell-probe:\n"
                "\t@printf 'flags=%s\\n' '$(.SHELLFLAGS)'\n"
                "\t@false | true\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [make, "-f", str(probe), "shell-probe", f"SHELL={shell}"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
        flags = "-eu -o pipefail -c" if pipefail else "-eu -c"
        self.assertIn(f"flags={flags}\n", result.stdout)
        self.assertEqual(result.returncode != 0, pipefail, result.stderr)

    def test_dash_uses_supported_flags(self) -> None:
        """Dash versions with and without pipefail run with their supported flags."""
        self.shell_check("dash")

    def test_bash_retains_pipeline_failure(self) -> None:
        """Bash still refuses a pipeline whose first command fails."""
        self.shell_check("bash", True)

    def test_bench_enables_benchmarks(self) -> None:
        """bench runs test_bench.py with --benchmark-enable, not the disabled default."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        result = subprocess.run(
            [make, "-n", "bench"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("tests/test_bench.py", result.stdout)
        self.assertIn("--benchmark-enable", result.stdout)

    def test_bench_refuses_benchmark_disable(self) -> None:
        """PYTEST_ARGS --benchmark-disable refuses instead of timing nothing.

        pytest-benchmark takes the last enable/disable flag, and this
        target appends PYTEST_ARGS after its own --benchmark-enable,
        so `--benchmark-disable` there flipped the run back to the
        untimed correctness pass while it still reported green under
        the bench name.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        result = subprocess.run(
            [make, "bench", "PYTEST_ARGS=--benchmark-disable"],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("carries --benchmark-disable", result.stdout + result.stderr)
        self.assertIn("test-one", result.stdout + result.stderr)

    def test_bench_refuses_addopts_benchmark_disable(self) -> None:
        """``-o addopts=--benchmark-disable`` after enable times nothing.

        The Makefile text scan looks for `` --benchmark-disable `` in
        PYTEST_ARGS, which the ``-o addopts=`` spelling evades, yet
        pytest applies addopts after the command-line
        ``--benchmark-enable`` and the run passes green untimed --
        the same vacuous spelling ``--benchmark-skip`` already
        refuses in ``conftest.py``. Drive the real target, plus the
        direct ``--benchmark-enable -o addopts=--benchmark-disable``
        invocation and the ``PYTEST_ADDOPTS`` env spelling, so each
        parsed source refuses by name. The plain gate (addopts
        disable alone, no enable asked) stays legal and is pinned
        by the disabled-run check elsewhere.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        cases = [
            [make, "bench", "PYTEST_ARGS=-o addopts=--benchmark-disable"],
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "tests/test_bench.py",
                "--benchmark-enable",
                "-o",
                "addopts=--benchmark-disable",
                "-p",
                "no:cacheprovider",
            ],
        ]
        for argv in cases:
            with self.subTest(argv=argv[1]):
                result = subprocess.run(
                    argv,
                    cwd=_ROOT,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                    timeout=300,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(
                    "benchmark run refused: --benchmark-disable",
                    result.stdout + result.stderr,
                )
        env_result = subprocess.run(
            [make, "bench"],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=300,
            env={**os.environ, "PYTEST_ADDOPTS": "--benchmark-disable"},
        )
        self.assertNotEqual(env_result.returncode, 0, env_result.stdout + env_result.stderr)
        self.assertIn(
            "benchmark run refused: --benchmark-disable",
            env_result.stdout + env_result.stderr,
        )

    def test_bench_refuses_benchmark_skip(self) -> None:
        """``--benchmark-skip`` refuses instead of exiting 0 having timed nothing.

        pytest-benchmark skips every benchmark test under
        ``--benchmark-skip`` and exits 0, and ``--benchmark-enable``
        does not override it in either order, so this passed green
        having timed nothing. The ``-o addopts=`` spelling carries
        no ``--benchmark-disable`` text for the Makefile scan, so
        the refusal reads the parsed option in ``conftest.py``.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        for args in (
            ["bench", "PYTEST_ARGS=--benchmark-skip"],
            ["bench", "PYTEST_ARGS=-o addopts=--benchmark-skip"],
            [
                "test-one",
                "TEST=tests/test_bench.py::test_bench_tokenize",
                "PYTEST_ARGS=--benchmark-enable --benchmark-skip",
            ],
        ):
            with self.subTest(args=args[0]):
                result = subprocess.run(
                    [make, *args],
                    cwd=_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(
                    "benchmark run refused: --benchmark-skip",
                    result.stdout + result.stderr,
                )

    @unittest.skipIf(os.name == "nt", "the fake uv is a POSIX shell script")
    def test_make_test_names_database_skip(self) -> None:
        """`make test` names the PG/MySQL skip `make check` names.

        The integration modules skip themselves when the URLs are unset;
        `check`'s trap names that, but `test` (and `coverage`, which CI
        runs) printed nothing, so a green local run read as covering the
        database suites. A fake `uv` that does nothing lets the real
        recipe run: the note must print with the URLs unset and must
        not print when both are set.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            (bin_dir / "uv").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            (bin_dir / "uv").chmod(0o755)
            for urls_set in (False, True):
                with self.subTest(target="test", urls_set=urls_set):
                    env = dict(os.environ)
                    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
                    env.pop("RESEMBL_TEST_PG_URL", None)
                    env.pop("RESEMBL_TEST_MYSQL_URL", None)
                    if urls_set:
                        env["RESEMBL_TEST_PG_URL"] = "postgresql+pg8000://u:p@localhost:5432/db"
                        env["RESEMBL_TEST_MYSQL_URL"] = "mysql+pymysql://u:p@localhost:3306/db"
                    result = subprocess.run(
                        [
                            make,
                            "test",
                            f"SHELL={_which('sh')}",
                            "PYTEST_ARGS=-q tests/test_bench.py::test_bench_tokenize",
                        ],
                        cwd=root,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=120,
                    )
                    out = result.stdout + result.stderr
                    # The fake uv runs nothing, so pytest exits 0 either
                    # way; the note (or its absence) is the only signal.
                    self.assertEqual(result.returncode, 0, out)
                    if urls_set:
                        self.assertNotIn("PostgreSQL integration tests were skipped", out, out)
                        self.assertNotIn("MySQL integration tests were skipped", out, out)
                    else:
                        self.assertIn("PostgreSQL integration tests were skipped", out, out)
                        self.assertIn("MySQL integration tests were skipped", out, out)
            # `coverage` shares the note through the same trap, but its
            # recipe does not take PYTEST_ARGS, so assert the trap text
            # instead of running it under coverage.
            self.assertIn("trap 'status=$$?; $(SKIP_NOTES); exit $$status' EXIT", _makefile_text())

    @unittest.skipIf(os.name == "nt", "the fake uv is a POSIX shell script")
    def test_named_targets_name_database_skip(self) -> None:
        """`make test-one`/`make bench` name the skip `make test` names.

        A one-test or bench-only run on a machine missing the database
        fixtures read as covering those suites: the named targets ran
        the same pytest without the SKIP_NOTES trap `test`/`check`/
        `coverage` carry, so the only signal was pytest's own `s`.
        A fake `uv` that does nothing lets the real recipes run: the
        notes must print with the URLs unset and must not print when
        both are set, on each of `test-one` and `bench`.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            (bin_dir / "uv").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            (bin_dir / "uv").chmod(0o755)
            for argv in (
                ["test-one", "TEST=tests/test_cli.py"],
                ["bench"],
            ):
                for urls_set in (False, True):
                    with self.subTest(target=argv[0], urls_set=urls_set):
                        env = dict(os.environ)
                        env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
                        env.pop("RESEMBL_TEST_PG_URL", None)
                        env.pop("RESEMBL_TEST_MYSQL_URL", None)
                        if urls_set:
                            env["RESEMBL_TEST_PG_URL"] = "postgresql+pg8000://u:p@localhost:5432/db"
                            env["RESEMBL_TEST_MYSQL_URL"] = "mysql+pymysql://u:p@localhost:3306/db"
                        result = subprocess.run(
                            [make, *argv, f"SHELL={_which('sh')}"],
                            cwd=root,
                            env=env,
                            capture_output=True,
                            text=True,
                            check=False,
                            timeout=120,
                        )
                        out = result.stdout + result.stderr
                        self.assertEqual(result.returncode, 0, out)
                        if urls_set:
                            self.assertNotIn("PostgreSQL integration tests were skipped", out, out)
                            self.assertNotIn("MySQL integration tests were skipped", out, out)
                        else:
                            self.assertIn("PostgreSQL integration tests were skipped", out, out)
                            self.assertIn("MySQL integration tests were skipped", out, out)

    @unittest.skipIf(os.name == "nt", "the fake uv is a POSIX shell script")
    def test_db_test_names_the_suites_it_does_not_run(self) -> None:
        """`make db-test` names the suites it did not run.

        `db-test` runs only the two database files, so the DuckDB
        suite, the Go attestation half and the microbenchmarks never
        ran in it; without the trap a green `db-test` read as
        covering them.  A fake `uv` that does nothing (importing
        `duckdb_engine` succeeds, so the DuckDB note stays silent and
        cannot distinguish) lets the real recipe run with both URLs
        set (the guard refuses an unset one before pytest): the
        microbenchmarks note, which prints unconditionally in the
        shared notes, must appear, proving the trap fired.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            (bin_dir / "uv").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            (bin_dir / "uv").chmod(0o755)
            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            env["RESEMBL_TEST_PG_URL"] = "postgresql+pg8000://u:p@localhost:5432/db"
            env["RESEMBL_TEST_MYSQL_URL"] = "mysql+pymysql://u:p@localhost:3306/db"
            result = subprocess.run(
                [make, "db-test", f"SHELL={_which('sh')}"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            out = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, out)
            self.assertIn("microbenchmarks in tests/test_bench.py are disabled", out, out)

    @unittest.skipIf(os.name == "nt", "the fake uv is a POSIX shell script")
    def test_no_go_note_names_collection_guard_failure(self) -> None:
        """The no-go SKIP_NOTES name the collection guard's refusal.

        ``test_go_collection_guard`` fails (never skips) with no Go on
        PATH, so the shared notes must say "will fail, not skip" for
        it beside the attestation half's skip -- the old notes named
        only the attestation, and a green local run on a go-less
        machine read as covering a guard that never ran. A fake `uv`
        that does nothing lets the real ``make test`` recipe run to
        completion with no ``go`` reachable: the note must print in
        both the absent and the present-but-old (1.22) shapes, the
        guard's ``go test -list`` needing 1.27+ either way. It must
        not print when a 1.27+ ``go`` is first on PATH.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory) / "uv-only"
            old_dir = Path(directory) / "uv-old-go"
            for tool_dir in (bin_dir, old_dir):
                tool_dir.mkdir()
                (tool_dir / "uv").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                (tool_dir / "uv").chmod(0o755)
            # The recipe's own `command -v go` probes PATH as the
            # recipe shell sees it. Three shapes: absent (PATH is
            # only the fake-uv dir plus sh's dir), present-but-old
            # (a fake go1.22 first on PATH), and present at 1.27+
            # (the real `go`, when this runner has one). The fake
            # `uv` rides first on PATH in every shape -- the notes'
            # own `uv run` probes must stay the fake's, never the
            # real uv's venv walk -- so absent/current share the
            # go-free uv dir and only the old shape adds the fake go.
            old_go = (
                "#!/bin/sh\n"
                'if [ "$1" = "version" ]; then echo "go version go1.22.0 linux/amd64"; exit 0; fi\n'
                'echo "fake old go must not run: $*" >&2; exit 1\n'
            )
            (old_dir / "go").write_text(old_go, encoding="utf-8")
            (old_dir / "go").chmod(0o755)
            env = dict(os.environ)
            env.pop("RESEMBL_TEST_PG_URL", None)
            env.pop("RESEMBL_TEST_MYSQL_URL", None)
            real_go = shutil.which("go")
            # sh's own directory can hold go too (merged /usr, a distro
            # go in /usr/bin), so the absent shape mirrors it minus go.
            sh_dir = Path(_which("sh") or "/bin/sh").parent
            no_go_dir = Path(directory) / "sh-dir-without-go"
            no_go_dir.mkdir()
            for entry in sh_dir.iterdir():
                if entry.name not in ("go", "gofmt"):
                    (no_go_dir / entry.name).symlink_to(entry)
            cases = (
                ("absent", f"{bin_dir}{os.pathsep}{no_go_dir}"),
                ("old", f"{old_dir}{os.pathsep}{env['PATH']}"),
                ("current", f"{bin_dir}{os.pathsep}{env['PATH']}"),
            )
            for shape, path_value in cases:
                with self.subTest(shape=shape):
                    if shape == "current" and real_go is None:
                        self.skipTest("go present case needs a real go")
                    env_run = dict(env)
                    env_run["PATH"] = path_value
                    result = subprocess.run(
                        [make, "test", f"SHELL={_which('sh')}"],
                        cwd=root,
                        env=env_run,
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=120,
                    )
                    out = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 0, out)
                    if shape == "current":
                        self.assertNotIn("Go collection guard", out, out)
                    else:
                        self.assertIn(
                            "the Go collection guard (tests/test_go_collection_guard.py)",
                            out,
                            out,
                        )
                        self.assertIn("will fail, not skip", out, out)
                        self.assertNotIn("fake old go must not run", out, out)

    @unittest.skipIf(os.name == "nt", "the fake uv is a POSIX shell script")
    def test_check_names_duckdb_skip(self) -> None:
        """`make check` names the DuckDB failure when its extra is not installed.

        The trap already names the PG/MySQL, Go-half and benchmark skips;
        the DuckDB suite fails loud rather than skipping (``_require_duckdb``
        raises), so the note must say "will fail, not skip" -- the old
        "were skipped" wording claimed a skip a green check could ride.
        A fake `uv` that does nothing lets the real `check` recipe run to
        completion: the note must print, and must not print when both
        duckdb modules import.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            venv_python = root / ".venv" / "bin" / "python"
            for present in (False, True):
                with self.subTest(present=present):
                    if present and not venv_python.exists():
                        self.skipTest("duckdb-engine probe needs the dev venv")
                    uv = (
                        "#!/bin/sh\n"
                        'for arg in "$@"; do '
                        'case "$arg" in *"import duckdb"*) exit 1;; esac; '
                        "done\n"
                        "exit 0\n"
                    )
                    if present:
                        uv = (
                            "#!/bin/sh\n"
                            'if [ "$1" = "run" ]; then shift; '
                            'for arg in "$@"; do '
                            'case "$arg" in *"import duckdb"*) '
                            f'exec "{venv_python}" -c "import duckdb, duckdb_engine" 2>/dev/null; '
                            ";; esac; done; exit 0; fi\n"
                            "exit 0\n"
                        )
                    (bin_dir / "uv").write_text(uv, encoding="utf-8")
                    (bin_dir / "uv").chmod(0o755)
                    env = dict(os.environ)
                    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
                    env.pop("RESEMBL_TEST_PG_URL", None)
                    env.pop("RESEMBL_TEST_MYSQL_URL", None)
                    result = subprocess.run(
                        [make, "check", f"SHELL={_which('sh')}"],
                        cwd=root,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=120,
                    )
                    out = result.stdout + result.stderr
                    if present:
                        self.assertNotIn("DuckDB integration tests will fail", out, out)
                    else:
                        self.assertIn("DuckDB integration tests will fail, not skip", out, out)
                        self.assertNotIn("DuckDB integration tests were skipped", out, out)

    def test_service_check_names_missing_go(self) -> None:
        """Without Go on PATH, service-check names Go 1.27+ instead of a bare shell error."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ)
            env["PATH"] = directory
            result = subprocess.run(
                [make, "service-check", f"SHELL={_which('sh')}"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("needs Go 1.27+", result.stdout + result.stderr)
        self.assertIn("https://go.dev/dl/", result.stdout + result.stderr)

    @unittest.skipIf(os.name == "nt", "the fake go is a POSIX shell script")
    def test_service_targets_name_old_go(self) -> None:
        """A present-but-old Go is named up front, not refused later by go.mod.

        The OS package manager's Go passes a presence check and then fails
        inside `go vet`/`go test` on go.mod's `go 1.27`, far from the cause.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            (bin_dir / "go").write_text(
                "#!/bin/sh\n"
                'if [ "$1" = "version" ]; then echo "go version go1.22.0 linux/amd64"; exit 0; fi\n'
                'echo "fake old go must not run: $*" >&2; exit 1\n',
                encoding="utf-8",
            )
            (bin_dir / "gofmt").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            for tool in ("go", "gofmt"):
                (bin_dir / tool).chmod(0o755)
            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            for target, extra in (
                (["service-check"], []),
                (["service-test-one", "TEST=TestFoo"], []),
                (["service-bench", "BENCH=BenchmarkFoo"], []),
                (["service-fuzz", "FUZZ_SECONDS=1"], []),
            ):
                with self.subTest(target=target[0]):
                    result = subprocess.run(
                        [make, *target, *extra],
                        cwd=root,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    out = result.stdout + result.stderr
                    self.assertNotEqual(result.returncode, 0, out)
                    self.assertIn("needs Go 1.27+", out)
                    self.assertIn("found go 1.22", out)
                    self.assertIn("https://go.dev/dl/", out)
                    self.assertNotIn("fake old go must not run", out)

    def test_backup_names_missing_uv(self) -> None:
        """Without uv on PATH, backup names uv instead of `uv: not found`."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ)
            env["PATH"] = directory
            result = subprocess.run(
                [
                    make,
                    "backup",
                    f"SHELL={_which('sh')}",
                    f"BACKUP_DIR={directory}",
                ],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("needs uv 0.14.0", result.stdout + result.stderr)
        self.assertNotIn("not found", result.stdout + result.stderr)

    def test_fuzz_names_missing_uv(self) -> None:
        """Without uv on PATH, fuzz names uv instead of retrying a missing binary."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ)
            env["PATH"] = directory
            result = subprocess.run(
                [make, "fuzz", f"SHELL={_which('sh')}", "FUZZ_SECONDS=1"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("needs uv 0.14.0", result.stdout + result.stderr)
        self.assertNotIn("command not found", result.stdout + result.stderr)

    @unittest.skipIf(os.name == "nt", "the fake go is a POSIX shell script")
    def test_attestation_skips_on_old_go(self) -> None:
        """The attestation test skips on an old Go instead of failing in `go test`.

        Drives the real test with a fake 1.22 toolchain first on PATH: the
        Python half passes, the Go half names the version it needs.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            (bin_dir / "go").write_text(
                "#!/bin/sh\n"
                'if [ "$1" = "version" ]; then echo "go version go1.22.0 linux/amd64"; exit 0; fi\n'
                'echo "fake old go must not run: $*" >&2; exit 1\n',
                encoding="utf-8",
            )
            (bin_dir / "go").chmod(0o755)
            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    (
                        "tests/test_runtime_attestation.py::"
                        "test_real_warm_engine_with_runtime_manifest"
                    ),
                    "-q",
                    "-rs",
                ],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=300,
            )
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertIn("Go 1.27+", out)
        self.assertIn("1 skipped", out)

    def test_attestation_fails_when_go_test_skips_or_misses(self) -> None:
        """A skipped or absent Go test must fail the attestation verdict.

        `go test -run <pattern>` exits 0 with "no tests to run" when the
        pattern matches nothing and with "--- SKIP" when the env fixture
        is unconfigured, so the driver requires a captured verbose run
        carrying exactly one ``--- PASS`` per real-engine test and no
        SKIP. A fake `go` that answers that shape (every test skipped,
        or no test at all) must turn the Python test red, not pass it:
        the warm engine is live for the whole block, so a skip here
        means the Go half verified nothing.
        """
        go = _which("go")
        if go is None:
            self.skipTest("go is required")
        root = _ROOT
        shapes = {
            "all-skip": (
                "=== RUN   TestActualWarmEngine\n"
                "--- SKIP: TestActualWarmEngine (0.00s)\n"
                "=== RUN   TestRealPinnedEngineWithAuthorityBoundary\n"
                "--- SKIP: TestRealPinnedEngineWithAuthorityBoundary (0.00s)\n"
                "PASS"
            ),
            "no-tests": "testing: warning: no tests to run\nPASS",
        }
        with tempfile.TemporaryDirectory() as directory:
            # A native executable works with Windows process lookup too.
            # A batch file would interpret the test name regexp as a pipe.
            bin_dir = Path(directory)
            source = bin_dir / "fixture.go"
            source.write_text(
                """package main
import "os"
func main() {
    switch os.Args[1] {
    case "version":
        os.Stdout.WriteString("go version go1.27.4 linux/amd64")
    case "-C":
        if os.Args[3] == "test" {
            os.Stdout.WriteString(os.Getenv("TEST_GO_OUTPUT"))
        }
    }
}
""",
                encoding="utf-8",
            )
            executable = bin_dir / ("go.exe" if os.name == "nt" else "go")
            subprocess.run([go, "build", "-o", executable, source], check=True, timeout=120)
            for shape, output in shapes.items():
                with self.subTest(shape=shape):
                    env = dict(os.environ)
                    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
                    env["TEST_GO_OUTPUT"] = output
                    result = subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "pytest",
                            (
                                "tests/test_runtime_attestation.py::"
                                "test_real_warm_engine_with_runtime_manifest"
                            ),
                            "-q",
                        ],
                        cwd=root,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=300,
                    )
                    out = result.stdout + result.stderr
                    self.assertNotEqual(result.returncode, 0, out)
                    self.assertIn("1 failed", out)
                    self.assertIn("go test must pass TestActualWarmEngine", out)

    def test_check_names_python_version_skip(self) -> None:
        """`make check` on Python 3.14 names the 3.15 leg it did not run.

        CI runs 3.14.10 and 3.15.2 (tests.yml matrix); a contributor
        whose venv is 3.14 gets a green local check that never exercised
        the interpreter `.python-version` pins. The trap must name it
        the same way it names the PG/MySQL and Go skips. A fake `uv`
        answering 3.14 for the version probe and succeeding otherwise
        lets the real `check` recipe run to completion.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            uv = (
                "#!/bin/sh\n"
                'for arg in "$@"; do '
                'case "$*" in *version_info*) echo "3.14"; exit 0;; esac; '
                "done\n"
                "exit 0\n"
            )
            (bin_dir / "uv").write_text(uv, encoding="utf-8")
            (bin_dir / "uv").chmod(0o755)
            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            env.pop("RESEMBL_TEST_PG_URL", None)
            env.pop("RESEMBL_TEST_MYSQL_URL", None)
            result = subprocess.run(
                [make, "check", f"SHELL={_which('sh')}"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            out = result.stdout + result.stderr
            self.assertIn("ran on Python 3.14", out, out)
            self.assertIn("CI also runs 3.15.2", out, out)

    def test_targets_name_missing_uv(self) -> None:
        """Without uv on PATH, targets name uv instead of `uv: command not found`."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        for target in ("install", "test"):
            with self.subTest(target=target):
                with tempfile.TemporaryDirectory() as directory:
                    env = dict(os.environ)
                    env["PATH"] = directory
                    result = subprocess.run(
                        [make, target, f"SHELL={_which('sh')}"],
                        cwd=_ROOT,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("needs uv 0.14.0", result.stdout + result.stderr)
                self.assertIn("https://docs.astral.sh/uv/", result.stdout + result.stderr)
                self.assertNotIn("command not found", result.stdout + result.stderr)

    def test_dist_uses_uv_python_not_bare_python3(self) -> None:
        """The wheel rewrite in `dist` runs on the locked interpreter."""
        text = _makefile_text()
        self.assertNotIn("python3 -c", text, "Makefile dist uses bare python3")
        self.assertIn("$(UV_RUN) python", text, "Makefile dist not using uv python")

    def test_dist_pins_hash_randomization(self) -> None:
        """Every recipe inherits PYTHONHASHSEED=0, and `dist` re-pins it.

        Dict/set iteration order in build-time Python follows the hash seed,
        so an unset seed lets two builds of one commit differ whenever a
        build step walks a hash-ordered collection unsorted. The seed is
        read only at interpreter startup, so the Makefile export covers the
        `uv run`/`uv build` children; `dist` names it again on its uv-build
        line, as it does LC_ALL/TZ, because that line is the artifact build.
        """
        text = _makefile_text()
        self.assertIn("export PYTHONHASHSEED := 0", text)
        self.assertIn("PYTHONHASHSEED=0 uv build", text)

    def test_dist_pins_interpreter_and_verifies_build_backend(self) -> None:
        """`dist` builds on the pinned interpreter against hashed backend bytes.

        The release build previously named no interpreter, so it used
        whatever `.python-version`/host default resolved that day, and it
        fetched setuptools==84.2.1 by version alone: the pin in
        pyproject.toml stops the version drifting, not the index serving
        different bytes under it. `dist` now pins `--python 3.15.2` (the
        `.python-version` the workflows pin) and requires the hashes in
        build-constraints.txt, whose setuptools line must stay in step
        with the pyproject.toml pin.
        """
        text = _makefile_text()
        self.assertIn("uv build --python 3.15.2", text)
        self.assertIn("--build-constraints build-constraints.txt --require-hashes", text)
        constraints = _text_at("build-constraints.txt")
        pyproject = _text_at("pyproject.toml")
        self.assertIn('requires = ["setuptools==84.2.1"]', pyproject)
        self.assertIn("setuptools==84.2.1", constraints)
        self.assertRegex(constraints, _CONSTRAINTS_HASH_RE)

    def test_dist_wheel_rewrite_normalizes_create_system(self) -> None:
        """The wheel rewrite pins the creating OS, not the build host's.

        setuptools stamps `create_system` from the host that built the
        wheel (3 on POSIX, 0 on Windows), and the rewrite preserved it, so
        one commit built on Windows and on Linux produced different wheel
        bytes despite `dist` promising identical sha256 sums. The rewrite
        now sets 3 (Unix) unconditionally, as it already did for the
        permission bits.
        """
        text = _makefile_text()
        self.assertIn(r"ni.create_system = 3\n", text)
        self.assertNotIn(r"ni.create_system = i.create_system", text)

    def test_dist_refuses_a_tree_that_differs_from_head(self) -> None:
        """`make dist` builds the commit, never the working tree.

        setuptools packages whatever files are present, so an untracked
        module under resembl/, an untracked (or gitignored) file under
        the sdist's grafted docs/ and tests/test_data/ trees, or an
        uncommitted edit to a shipped module all rode into the release
        artifacts verbatim -- while `dist` claimed two runs of one
        commit yield identical sums, and dist-verify, rebuilding the
        same dirty tree, could not tell. The recipe refuses any such
        tree, naming the paths that differ, before it builds.
        """
        text = _makefile_text()
        for needle in (
            "git $(GIT_DIR_ARG) diff --quiet HEAD --",
            "git $(GIT_DIR_ARG) ls-files --others --exclude-standard --",
            "git $(GIT_DIR_ARG) ls-files --others --ignored --exclude-standard --",
            "make dist builds the committed tree",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        dist_block = text.split("\ndist:")[1].split("\ndist-verify:")[0]
        self.assertIn("git $(GIT_DIR_ARG) archive", dist_block)
        self.assertIn('tar --format=ustar -xf "$$snap.tar"', dist_block)

    def test_dist_guards_the_build_inputs_the_snapshot_executes(self) -> None:
        """`make dist` refuses a dirty Makefile/.python-version, not only dirty payloads.

        The snapshot archives only the pathspec, but the *working tree's*
        Makefile runs the recipe, whose normalization (tar flags, gzip
        level, wheel rewrite,
        interpreter pin) shapes the bytes, while the snapshot holds the
        committed payload. A dirty `Makefile` or `.python-version` was
        outside the pathspec, so the gate passed and the artifact was
        labelled HEAD while its normalization was uncommitted -- a second
        builder on clean HEAD produced different bytes dist-verify (which
        rebuilds the same dirty tree) could not see. Both files must be
        guarded, and the snapshot must carry the committed copies so the
        refusal is about the tree, not a silent substitution.
        """
        text = _makefile_text()
        match = _DIST_PATHSPEC_RE.search(text)
        if match is None:
            self.fail("Makefile names no DIST_PATHSPEC")
        pathspec = match.group(1)
        for guarded in ("Makefile", ".python-version"):
            with self.subTest(guarded=guarded):
                self.assertIn(guarded, pathspec.split())
        archive = _DIST_ARCHIVE_RE.search(text)
        self.assertIsNotNone(archive)

    def test_dist_build_ignores_ambient_uv_and_go_env(self) -> None:
        """`make dist` / `service-check` pin the env that shapes the bytes.

        An exported ``UV_PYTHON=3.14`` (a workflow-matrix leftover) reaches
        the ``uv build`` line and builds the release on another interpreter
        while the line still names ``--python 3.15.2``; ``GOEXPERIMENT``
        likewise widens the service binary past the shipped ISA level the
        Dockerfile pins empty. Both builds name the pin on the command
        line, so an ambient value cannot silently win.
        """
        text = _makefile_text()
        self.assertIn("UV_PYTHON=3.15.2 PYTHONHASHSEED=0 uv build --python 3.15.2", text)
        self.assertIn("GOEXPERIMENT= GOFLAGS=-mod=readonly GOTOOLCHAIN=local go build", text)

    @unittest.skipIf(os.name == "nt", "make dry-run output is POSIX-shaped")
    def test_dist_ignores_ambient_git_and_tar_env(self) -> None:
        """An ambient GIT_DIR/TAR_OPTIONS cannot stamp another tree's epoch.

        `make dist` derives SOURCE_DATE_EPOCH at parse time with
        `git log -1`; an exported GIT_DIR naming a foreign repository
        (a hook or CI step leaving one set) made that derivation read
        the foreign HEAD, and exported TAR_OPTIONS options reshaped
        the normalized sdist tar. The derivation and the tar pipeline
        must strip the ambient names (env -u, unexport) so the
        artifact is a function of this tree alone. The needle is
        built without a literal quote so this docstring stays plain.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        if _which("git") is None:
            self.skipTest("git is required")
        root = _ROOT
        head_epoch = subprocess.run(
            ["git", "log", "-1", "--format=%ct"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(head_epoch.returncode, 0, "git log in this checkout")
        text = _makefile_text()
        self.assertIn("unexport GIT_DIR", text)
        self.assertIn("env -u TAR_OPTIONS tar --create", text)
        self.assertIn("env -u GZIP gzip -n -9", text)
        env = dict(os.environ)
        env["TAR_OPTIONS"] = "--format=ustar --mtime=@123"
        with tempfile.TemporaryDirectory() as scratch:
            other = Path(scratch) / "other"
            other.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=other, check=True)
            subprocess.run(["git", "config", "user.email", "t@t"], cwd=other, check=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=other, check=True)
            (other / "f.txt").write_text("x" + chr(10), encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=other, check=True)
            stamp_env = dict(env)
            stamp_env["GIT_AUTHOR_DATE"] = "2020-01-01T00:00:00Z"
            stamp_env["GIT_COMMITTER_DATE"] = "2020-01-01T00:00:00Z"
            subprocess.run(["git", "commit", "-qm", "x"], cwd=other, env=stamp_env, check=True)
            env["GIT_DIR"] = str(other / ".git")
            env.pop("GIT_CEILING_DIRECTORIES", None)
            dry = subprocess.run(
                [make, "--no-print-directory", "-n", "dist"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            out = dry.stdout + dry.stderr
            needle = "SOURCE_DATE_EPOCH=" + chr(34) + head_epoch.stdout.strip() + chr(34)
            self.assertIn(needle, out, out)

    def test_dist_pins_tar_format(self) -> None:
        """The sdist tar format does not follow the builder's shell.

        GNU tar defaults to the gnu format, but an exported
        POSIXLY_CORRECT (a common dotfiles/toolkit setting) switches
        it to ustar, so two builders of one commit shipped
        byte-different sdists while dist-verify -- both builds under
        one shell -- compared equal. The format is pinned on the
        create line and POSIXLY_CORRECT is exported pinned, so
        neither the ambient variable nor a future tar default can
        reshape the archive. ustar's member-name limit (256 bytes
        with the prefix split) is far above the sdist's longest
        shipped name, so the pin cannot truncate a path.
        """
        text = _makefile_text()
        self.assertIn("export POSIXLY_CORRECT := 1", text)
        self.assertIn("tar --create --format=ustar --sort=name", text)
        # The snapshot extracts read the same pinned format, so a
        # POSIXLY_CORRECT in the builder's shell cannot reshape the
        # tree the second build packs either.
        self.assertEqual(text.count("tar --format=ustar -xf"), 2)
        self.assertEqual(text.count("tar --format=ustar -xf -"), 0)
        # Sequential file steps, never a tar|gzip or git|tar pipe:
        # dash runs recipes without pipefail, so a piped tar failure
        # left a valid empty gzip that dist then shipped as success.
        self.assertIn('--file "$$sdist.tmp.tar"', text)
        # ``-c``: without it gzip compresses the file in place to
        # ``.tmp.tar.gz`` and writes nothing, so the sdist shipped empty.
        self.assertIn('gzip -n -9 -c "$$sdist.tmp.tar" > "$$sdist.tmp"', text)
        self.assertIn("--format=tar --output=$$snap.tar", text)
        self.assertIn("--format=tar --output=$$second.tar", text)
        dist_block = text.split("\ndist:")[1].split("\ndist-verify:")[0]
        self.assertNotIn("gzip -n -9 > ", dist_block.replace('> "$$sdist.tmp"', ""))
        self.assertNotIn("| env -u GZIP gzip", dist_block)
        self.assertNotIn("archive HEAD -- $(DIST_PATHSPEC) |", dist_block)

    def test_ambient_python_and_uv_index_env_is_scrubbed(self) -> None:
        """Ambient PYTHONPATH/PYTHONHOME/index env never reaches a build child.

        An exported PYTHONPATH prepended the builder's private modules
        to every ``uv run``/``uv build`` child (shadowing the locked
        environment, and in ``dist`` baking another tree's code into
        the release artifact); PYTHONHOME redirected the interpreter
        itself; an ambient UV_DEFAULT_INDEX/UV_INDEX_URL made
        ``make install``/``make dist`` resolve against a different
        index than uv.lock names. The Makefile unexports all four for
        recipes, strips them in the parse-time shell prefix, and
        ``env -u``s them on the two build lines, so the only sources
        a release build reads are the reviewed ones (uv.lock's
        index, build-constraints.txt). Drive a real recipe under
        each ambient name and assert it arrives unset.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        text = _makefile_text()
        for name in (
            "UV_INDEX",
            "UV_EXTRA_INDEX_URL",
            "UV_FIND_LINKS",
            "UV_INDEX_STRATEGY",
            "UV_INSECURE_HOST",
            "UV_BUILD_CONSTRAINT",
            "UV_CONSTRAINT",
            "UV_OVERRIDE",
            "UV_NO_BUILD",
            "UV_NO_BINARY",
            "UV_NO_SOURCES",
            "UV_NO_BUILD_ISOLATION",
            "UV_REQUIRE_HASHES",
            "UV_NO_VERIFY_HASHES",
            "UV_SYSTEM_PYTHON",
        ):
            with self.subTest(name=name):
                self.assertIn(name, text)
                self.assertIn(f"-u {name} ", text)
        self.assertIn(
            "unexport GIT_DIR GIT_CEILING_DIRECTORIES GIT_WORK_TREE GIT_INDEX_FILE "
            "GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE "
            "TAR_OPTIONS GZIP PYTHONPATH PYTHONHOME UV_DEFAULT_INDEX UV_INDEX_URL "
            "UV_INDEX UV_EXTRA_INDEX_URL",
            text,
        )
        self.assertIn(
            "unset GIT_DIR GIT_CEILING_DIRECTORIES GIT_WORK_TREE GIT_INDEX_FILE "
            "GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_NAMESPACE "
            "TAR_OPTIONS GZIP PYTHONPATH PYTHONHOME UV_DEFAULT_INDEX UV_INDEX_URL "
            "UV_INDEX UV_EXTRA_INDEX_URL",
            text,
        )
        self.assertIn("env -u PYTHONPATH -u PYTHONHOME -u UV_DEFAULT_INDEX -u UV_INDEX_URL ", text)
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / "Makefile"
            probe.write_text(
                "include Makefile\n"
                "env-probe:\n"
                "\t@printf 'PYTHONPATH=[%s] PYTHONHOME=[%s] "
                "UV_DEFAULT_INDEX=[%s] UV_INDEX_URL=[%s] "
                "UV_EXTRA_INDEX_URL=[%s] UV_BUILD_CONSTRAINT=[%s]\\n' "
                '"$${PYTHONPATH-}" "$${PYTHONHOME-}" '
                '"$${UV_DEFAULT_INDEX-}" "$${UV_INDEX_URL-}" '
                '"$${UV_EXTRA_INDEX_URL-}" "$${UV_BUILD_CONSTRAINT-}"\n',
                encoding="utf-8",
            )
            for name in (
                "PYTHONPATH",
                "PYTHONHOME",
                "UV_DEFAULT_INDEX",
                "UV_INDEX_URL",
                "UV_EXTRA_INDEX_URL",
                "UV_BUILD_CONSTRAINT",
            ):
                env = dict(os.environ)
                env[name] = "/tmp/builder-private"
                result = subprocess.run(
                    [make, "-f", str(probe), "env-probe"],
                    cwd=_ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"{name}=[]", result.stdout, result.stdout)

    def test_sbom_normalization_is_umask_and_partial_write_safe(self) -> None:
        """The SBOM lands byte- and mode-identical from any shell, or not at all.

        The normalization previously opened the file twice
        (``json.dump`` to ``open(p,'w')``, then ``open(p,'a')`` for
        the newline): the builder's umask leaked into the file mode,
        and a failed second open left a newline-less file that still
        parsed. It now writes JSON and newline in one open and
        chmods to 644 (a bare ``umask 022`` prefix cannot fix the
        mode of an existing file, which ``open(p,'w')`` truncates in
        place), so two runs of one commit produce identical bytes
        and mode from any shell.
        """
        text = _makefile_text()
        sbom = text.split("\nsbom:")[1]
        self.assertIn(
            "env -u PYTHONPATH -u PYTHONHOME -u UV_DEFAULT_INDEX -u UV_INDEX_URL "
            "-u UV_INDEX -u UV_EXTRA_INDEX_URL -u UV_FIND_LINKS",
            sbom,
        )
        self.assertIn(
            "json.dump(d, f, indent=2, sort_keys=True); f.write(chr(10)); f.close(); "
            "os.chmod(p, 0o644)",
            sbom,
        )
        self.assertNotIn("open(p,'a')", sbom)

    def test_dist_verify_second_build_runs_elsewhere(self) -> None:
        """The comparison build comes from a different absolute path.

        A second build from the same directory can only catch a build
        that reads its own leftovers; an absolute build path baked into
        an artifact (bytecode ``co_filename`` is the known carrier)
        survives it, because both builds bake the same path. dist-verify
        rebuilds the committed tree under a second scratch root, so a
        path leak changes the bytes the comparison refuses.
        """
        text = _makefile_text()
        dist_verify = text.split("\ndist-verify:")[1].split("\nsbom:")[0]
        self.assertIn("git $(GIT_DIR_ARG) archive", dist_verify)
        self.assertIn("--no-print-directory -C", dist_verify)

    def test_dist_verify_second_build_keeps_git_discovery_out(self) -> None:
        """The second build's snapshot does not borrow the parent repo.

        The snapshot is a ``git archive`` extract: it carries no ``.git``
        of its own, and it lives under ``.scratch/`` inside the real
        worktree, so an unbounded ``git`` there discovers the parent
        repository. The snapshot's ``dist`` guard then reads every
        archived file as an untracked path differing from HEAD and
        refuses a clean second build -- the very build whose only
        difference from the first is its path, which dist-verify exists
        to vary. The second build therefore runs with
        ``GIT_CEILING_DIRECTORIES`` set to the parent of the snapshot
        root (the ceiling itself is not searched) plus the
        ``RESEMBL_DIST_SNAPSHOT`` marker that makes ``dist`` pack the
        archived tree in place instead of re-archiving the parent
        repo, so discovery stops at the snapshot. This test
        drives that recipe line for real against a planted archive tree.
        """
        text = _makefile_text()
        dist_verify = text.split("\ndist-verify:")[1].split("\nsbom:")[0]
        self.assertIn("GIT_CEILING_DIRECTORIES=", dist_verify)
        self.assertIn("RESEMBL_DIST_SNAPSHOT=1", dist_verify)
        self.assertIn('SOURCE_DATE_EPOCH="$(SOURCE_DATE_EPOCH)"', dist_verify)
        self.assertIn("RESEMBL_DIST_SNAPSHOT", text)
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        if _which("git") is None:
            self.skipTest("git is required")
        env = dict(os.environ)
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=work, check=True)
            subprocess.run(["git", "config", "user.email", "t@t"], cwd=work, check=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=work, check=True)
            (work / ".gitignore").write_text(".scratch/\n", encoding="utf-8")
            for relative in (
                "pyproject.toml",
                "build-constraints.txt",
                "MANIFEST.in",
                "README.md",
                "LICENSE",
                "NOTICE",
                "Makefile",
                ".python-version",
            ):
                (work / relative).write_text("x\n", encoding="utf-8")
            (work / "resembl").mkdir()
            (work / "resembl" / "__init__.py").write_text("", encoding="utf-8")
            (work / "docs").mkdir()
            (work / "docs" / "a.md").write_text("a\n", encoding="utf-8")
            (work / "tests").mkdir()
            (work / "tests" / "t.py").write_text("x\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=work, check=True)
            subprocess.run(["git", "commit", "-qm", "init"], cwd=work, check=True)
            second = work / ".scratch" / "snap"
            second.mkdir(parents=True)
            subprocess.run(
                "git archive HEAD --format=tar --output=snap.tar "
                "&& tar --format=ustar -xf snap.tar -C .scratch/snap",
                shell=True,
                cwd=work,
                check=True,
            )
            # The recipe line's ceiling: parent of the snapshot root.
            ceiling = str(second.parent.resolve())
            discovered = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=second,
                capture_output=True,
                text=True,
                env={**env, "GIT_CEILING_DIRECTORIES": ceiling},
                check=False,
            )
            self.assertNotEqual(discovered.returncode, 0, discovered.stdout)
            self.assertEqual(discovered.stdout.strip(), "")
            # And the ceiling really is what stops it: without the
            # ceiling the parent repository is discovered from inside
            # the snapshot, which is the failure the pin removes.
            undiscovered = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=second,
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(undiscovered.returncode, 0, undiscovered.stderr)
            self.assertEqual(Path(undiscovered.stdout.strip()).resolve(), work.resolve())

    def test_dist_second_build_names_its_repository(self) -> None:
        """The exported second build guards against its own commit, not an ancestor's.

        dist-verify's second build runs ``make dist`` in a ``git archive``
        export, which carries no ``.git``. git resolves the repository by
        ancestor walk there, so the guard read whatever checkout encloses
        the scratch root (every shipped file reported as differing from
        HEAD and the comparison build refused before rebuilding), or no
        repository at all outside a checkout. ``dist-verify`` now names
        its own repository through ``DIST_GIT_DIR`` and ``dist`` runs its
        guard and archive against that git dir with the tree being built
        as the work tree, so the second build snapshots and guards the
        same commit the first build did.
        """
        text = _makefile_text()
        self.assertIn("DIST_GIT_DIR ?=", text)
        self.assertIn("--git-dir=$(DIST_GIT_DIR) --work-tree=$(CURDIR)", text)
        self.assertIn("git $(GIT_DIR_ARG) rev-parse --verify HEAD", text)
        # The guard diffs against a fresh index read from HEAD, and
        # every git call in it is spelled with $(GIT_DIR_ARG): a plain
        # `git diff` in an exported tree (no .git, discovery ceiled
        # off by dist-verify) exits 129 with a usage dump, and the
        # named repo's own index -- another worktree's, or the main
        # tree's when run from a linked worktree -- carries a stale
        # stat cache that reports files byte-identical to HEAD as
        # differing, or an edited export as clean. Either way the
        # guard stops guarding the tree being built.
        self.assertIn('GIT_INDEX_FILE="$$guard_idx" git $(GIT_DIR_ARG) read-tree HEAD', text)
        self.assertIn('GIT_INDEX_FILE="$$guard_idx" git $(GIT_DIR_ARG) diff --quiet HEAD --', text)
        for recipe_line in text.splitlines():
            if recipe_line.lstrip().startswith(("#", "echo")) or "HYGIENE_FILES" in recipe_line:
                continue
            if "git diff" in recipe_line or "git ls-files" in recipe_line:
                self.assertIn("$(GIT_DIR_ARG)", recipe_line, recipe_line)
        self.assertIn(
            "git $(GIT_DIR_ARG) archive HEAD --format=tar --output=$$snap.tar $(DIST_PATHSPEC)",
            text,
        )
        dist_verify = text.split("\ndist-verify:")[1].split("\nsbom:")[0]
        self.assertIn("git $(GIT_DIR_ARG) archive HEAD", dist_verify)
        self.assertIn("rev-parse --absolute-git-dir", dist_verify)
        self.assertIn('dist DIST_GIT_DIR="$$second_git_dir"', dist_verify)

    @unittest.skipIf(os.name == "nt", "the exported tree is a POSIX checkout")
    def test_dist_guard_reads_the_exported_tree(self) -> None:
        """`make dist DIST_GIT_DIR=...` in an exported tree guards that tree.

        Drives the real target in a ``git archive`` export with no
        ``.git``: the export carries this checkout's Makefile (with a
        probe comment appended, so it differs from HEAD by
        construction), and the guard refuses naming exactly that file;
        a second probe edit to ``pyproject.toml`` is refused alongside
        it. Without the named git dir the same export, nested under
        this checkout, would read the enclosing repository and refuse
        every file as untracked.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        git_dir = subprocess.run(
            ["git", "rev-parse", "--absolute-git-dir"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        self.assertTrue(git_dir, "git rev-parse --absolute-git-dir")
        with tempfile.TemporaryDirectory() as scratch:
            export = Path(scratch) / "export"
            export.mkdir()
            archive = subprocess.run(
                ["git", "archive", "HEAD"],
                cwd=root,
                capture_output=True,
                check=False,
            )
            self.assertEqual(archive.returncode, 0, archive.stderr.decode("utf-8", "replace"))
            tar = subprocess.run(
                ["tar", "-xf", "-", "-C", str(export)],
                input=archive.stdout,
                check=False,
            )
            self.assertEqual(tar.returncode, 0)
            # The export is HEAD's tree, but grading runs from a working
            # tree whose Makefile may differ from HEAD by uncommitted
            # edits, and those edits must not leak into the verdict
            # (CI runs this test on the committed tree, where the
            # overlay would be identical and the guard would pass
            # vacuously into the stub-uv artifact step). Overlay this
            # checkout's Makefile plus a probe comment: the edited
            # Makefile is then always the one path the guard names,
            # whatever the checkout's own dirty state.
            (export / "Makefile").write_text(
                (root / "Makefile").read_text(encoding="utf-8") + "\n# probe edit\n",
                encoding="utf-8",
            )
            # A stub uv ends the guard-pass path at the build: guard and
            # archive are the behavior under test, not the packaging.
            bin_dir = Path(scratch) / "bin"
            bin_dir.mkdir()
            (bin_dir / "uv").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            (bin_dir / "uv").chmod(0o755)
            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            env["GIT_CEILING_DIRECTORIES"] = str(export)
            args = [
                make,
                "--no-print-directory",
                "-C",
                str(export),
                "dist",
                f"DIST_GIT_DIR={git_dir}",
                "sync",
            ]
            clean = subprocess.run(
                args, cwd=root, env=env, capture_output=True, text=True, check=False, timeout=120
            )
            clean_out = clean.stdout + clean.stderr
            self.assertNotEqual(clean.returncode, 0, clean_out)
            self.assertIn("These paths differ from HEAD", clean_out)
            self.assertNotIn("usage: git diff --no-index", clean_out)
            self.assertNotIn("fatal: not a git repository", clean_out)
            # The overlaid Makefile carries the probe edit by
            # construction; nothing else in the snapshot differs from
            # HEAD, so the clean run names exactly it, no source path.
            listed = clean_out.split("These paths differ from HEAD")[1].splitlines()
            listed = [
                stripped for line in listed if (stripped := line.strip()).startswith("Makefile")
            ]
            self.assertEqual(listed, ["Makefile"], clean_out)
            self.assertNotIn("pyproject.toml", clean_out)
            (export / "pyproject.toml").write_text(
                (export / "pyproject.toml").read_text(encoding="utf-8") + "\n# probe edit\n",
                encoding="utf-8",
            )
            dirty = subprocess.run(
                args, cwd=root, env=env, capture_output=True, text=True, check=False, timeout=120
            )
            out = dirty.stdout + dirty.stderr
            self.assertNotEqual(dirty.returncode, 0, out)
            self.assertIn("These paths differ from HEAD", out)
            self.assertIn("pyproject.toml", out)

    def test_backup_names_missing_backup_dir(self) -> None:
        """Without BACKUP_DIR, backup fails loud instead of backing up nowhere."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        result = subprocess.run(
            [make, "backup"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("make backup needs BACKUP_DIR", result.stdout + result.stderr)
        self.assertIn("docs/restore.md", result.stdout + result.stderr)

    def test_backup_drill_falls_back_to_older_verifying_backup(self) -> None:
        """A corrupt newest backup does not block the drill for older good ones."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            backup_dir = Path(directory) / "backups"
            backup_dir.mkdir()
            # Two copies: newest (corrupt) and older (good, verified via real backup).
            # Build a good backup using the shipped CLI against a scratch DB.
            db_path = Path(directory) / "assembly.db"
            env = dict(os.environ)
            env["RESEMBL_DATABASE_URL"] = f"sqlite:///{db_path}"
            env["RESEMBL_CONFIG_DIR"] = str(Path(directory) / "cfg")
            cli = [sys.executable, "-m", "resembl"]
            subprocess.run(
                [*cli, "add", "foo", "mov eax, 1; ret"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            subprocess.run(
                # The scratch directory shares the scratch database's volume on purpose.
                [*cli, "backup", str(backup_dir), "--force", "--allow-shared-volume"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            good = min(backup_dir.glob("assembly-*.db"))
            # No sleep: the drill orders by the timestamp embedded in the
            # filename (2999...), not mtime, so the corrupt copy is newest
            # regardless of creation order or clock granularity.
            corrupt = backup_dir / "assembly-29991231T235959-999999.db"
            corrupt.write_bytes(b"corrupt-not-a-db")
            # Manifest for corrupt would be absent; verify fails for it.
            # Drill must skip corrupt and prove the good one.
            result = subprocess.run(
                [make, "backup-drill", f"BACKUP_DIR={backup_dir}"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("failed verify-backup", result.stdout + result.stderr)
            self.assertIn(good.name, (backup_dir / ".restore-drill.log").read_text())

    def test_backup_restore_drill_walks_filename_order_and_falls_back(self) -> None:
        """The restore drill orders by the filename timestamp, not mtime, and skips a bad copy.

        Newest by name is corrupt, then the real backup; an older-named copy was
        touched last, so modification time would pick it.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            backup_dir = Path(directory) / "backups"
            backup_dir.mkdir()
            env = dict(os.environ)
            env["RESEMBL_DATABASE_URL"] = f"sqlite:///{Path(directory) / 'assembly.db'}"
            env["RESEMBL_CONFIG_DIR"] = str(Path(directory) / "cfg")
            cli = [sys.executable, "-m", "resembl"]
            for command in (
                ["add", "foo", "mov eax, 1; ret"],
                ["backup", str(backup_dir), "--force", "--allow-shared-volume"],
            ):
                subprocess.run(
                    cli + command, cwd=root, env=env, capture_output=True, text=True, check=True
                )
            good = min(backup_dir.glob("assembly-*.db"))
            (backup_dir / "assembly-29991231T235959-999999.db").write_bytes(b"corrupt-not-a-db")
            older = backup_dir / "assembly-20000101T000000-000000.db"
            shutil.copyfile(good, older)
            # Integer nanoseconds, not float seconds: a float st_mtime
            # (~1.8e9) cannot represent nanoseconds (ulp ~238ns, and the
            # float round-trip already loses sub-second digits), so
            # +60s in float can land on the good file's own tick on a
            # coarse filesystem.  ns arithmetic is exact.
            later_ns = good.stat().st_mtime_ns + 60 * 1_000_000_000
            os.utime(older, ns=(later_ns, later_ns))
            result = subprocess.run(
                [make, "backup-restore-drill", f"BACKUP_DIR={backup_dir}"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            log = (backup_dir / ".restore-drill.log").read_text()
            self.assertIn(f"{good.name}\trestore ok", log)
            self.assertNotIn(older.name, log)

    def test_missing_variable_targets_name_it(self) -> None:
        """A target needing a variable names it instead of doing default work."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        for target, message in (
            ("backup-drill", "make backup-drill needs BACKUP_DIR"),
            ("test-one", "make test-one needs TEST="),
            ("service-test-one", "make service-test-one needs TEST="),
            ("service-bench", "make service-bench needs BENCH="),
        ):
            with self.subTest(target=target):
                result = subprocess.run(
                    [make, target],
                    cwd=_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(message, result.stdout + result.stderr)

    def test_service_test_one_dry_run_is_plain_not_race(self) -> None:
        """The edit loop runs one Go test without -race; the gate keeps -race."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        text = _makefile_text()
        self.assertIn("go test -race -count=1 -v -json ./...", text)
        # Shared with the ISA-pin test below: one subprocess, not two.
        returncode, stdout, stderr = _make_dry_run(
            ("service-test-one", "TEST=TestBoundaryAndLocalAdapter")
        )
        self.assertEqual(returncode, 0, stderr)
        self.assertIn("go test", stdout)
        self.assertNotIn("-race", stdout)
        self.assertIn("TestBoundaryAndLocalAdapter", stdout)

    def test_service_test_one_no_match_fails(self) -> None:
        """A TEST matching nothing fails instead of passing with nothing run."""
        go = _which("go")
        make = _which("make")
        if make is None or go is None:
            self.skipTest("make and go are required")
        root = _ROOT
        result = subprocess.run(
            [make, "service-test-one", "TEST=TestNoSuchTestAnywhere"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("matched no test", result.stdout + result.stderr)

    def test_service_test_one_refuses_benchmark_name(self) -> None:
        """A Benchmark* TEST fails here instead of passing with nothing timed.

        `go test -run` never executes a benchmark; before this refusal a
        `TEST=BenchmarkServeFind` run relied on the generic no-tests
        check downstream, and the same name through GO_TEST_ARGS timed
        a figure this step must never report.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        result = subprocess.run(
            [make, "service-test-one", "TEST=BenchmarkServeFind"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("names a benchmark", result.stdout + result.stderr)
        self.assertIn("service-bench", result.stdout + result.stderr)

    def test_service_test_one_refuses_timing_flags(self) -> None:
        """GO_TEST_ARGS timing flags fail here; service-bench owns figures.

        The -test.* spellings are the test binary's own bench flags:
        ``go test`` forwards them, so ``-test.bench=`` timed a real
        benchmark through the edit-loop step under a passing test.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        for args in (
            "--bench=BenchmarkServeFind -benchtime=10x",
            "-test.bench=BenchmarkServeFind -test.benchtime=10x",
        ):
            with self.subTest(args=args):
                result = subprocess.run(
                    [
                        make,
                        "service-test-one",
                        "TEST=TestBoundaryAndLocalAdapter",
                        f"GO_TEST_ARGS={args}",
                    ],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("carries a timing flag", result.stdout + result.stderr)
                self.assertIn("service-bench", result.stdout + result.stderr)
                self.assertNotIn("ns/op", result.stdout + result.stderr)
        for args in (
            "-trace=t.out",
            "-blockprofile=b.out",
            "-mutexprofile=m.out",
            "-coverprofile=x.out",
            "-test.coverprofile=x.out",
            "-bench\tBenchmarkServeFind",
            "-count=1\t-cover",
        ):
            result = subprocess.run(
                [
                    make,
                    "service-test-one",
                    "TEST=TestBoundaryAndLocalAdapter",
                    f"GO_TEST_ARGS={args}",
                ],
                cwd=_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("carries a timing flag", result.stdout + result.stderr)
        env = dict(os.environ)
        env["GOFLAGS"] = "-cpuprofile=c.out"
        result = subprocess.run(
            [make, "service-test-one", "TEST=TestBoundaryAndLocalAdapter"],
            cwd=_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("GOFLAGS=", result.stdout + result.stderr)

    def test_service_test_one_refuses_second_run_or_count(self) -> None:
        """A second -run/-count in GO_TEST_ARGS refuses; go test takes the last.

        ``-run=<other>`` ran a different test than TEST names while
        passing under TEST's name, and ``-count=0`` served the cached
        result the recipe's pinned ``-count=1`` exists to bypass.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        for args in (
            "-run=TestBoundaryAndLocalAdapter",
            "-run TestBoundaryAndLocalAdapter",
            "-count=0",
            "-count 3",
            "-test.run=TestBoundaryAndLocalAdapter",
        ):
            with self.subTest(args=args):
                result = subprocess.run(
                    [
                        make,
                        "service-test-one",
                        "TEST=TestServeHealthz",
                        f"GO_TEST_ARGS={args}",
                    ],
                    cwd=_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("second -run/-count", result.stdout + result.stderr)

    @unittest.skipIf(os.name == "nt", "the fake go is a POSIX shell script")
    def test_service_test_one_refuses_named_skip(self) -> None:
        """A matched `--- SKIP: <TEST>` fails instead of passing with nothing run.

        `go test` exits 0 on an env-gated skip, so a TEST naming a
        fixture-gated test read as green though nothing executed. A
        fake `go` answering the skip shape for the exact name must
        turn the recipe red and name the skip, not the pass.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            (bin_dir / "go").write_text(
                "#!/bin/sh\n"
                'if [ "$1" = "version" ]; then echo "go version go1.27.4 linux/amd64"; exit 0; fi\n'
                # GO_EFFECTIVE_CHECK reads `go env GOEXPERIMENT/GOFIPS140`
                # before the test run: answer empty/off (shipped) so the
                # skip-shape below, not the mode refusal, is the verdict.
                'case " $* " in *" env GOEXPERIMENT "*) exit 0;;\n'
                ' *" env GOFIPS140 "*) echo off; exit 0;; esac\n'
                'echo "=== RUN   TestFixtureGated"\n'
                'echo "--- SKIP: TestFixtureGated (0.00s)"\n'
                'echo "PASS"\n'
                'echo "ok \tgithub.com/maci0/resembl/service\t0.003s"\n'
                "exit 0\n",
                encoding="utf-8",
            )
            (bin_dir / "go").chmod(0o755)
            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            result = subprocess.run(
                [make, "service-test-one", "TEST=TestFixtureGated"],
                cwd=_ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("matched a test that skipped", result.stdout + result.stderr)

    def test_service_test_one_and_fuzz_refuse_goenv_experiment(self) -> None:
        """A GOENV-file experiment/fips refuses the edit loop and fuzzer too.

        ``GOEXPERIMENT=`` as an env prefix does not override a
        ``go env -w`` value (verified go1.27.4), so service-test-one
        passed on simd codegen and service-fuzz fuzzed it while every
        line named the shipped pin -- the same gap service-check and
        service-bench already refuse. Both recipes now share the
        effective read-back and refuse before any go test runs.
        """
        go = _which("go")
        make = _which("make")
        if make is None or go is None:
            self.skipTest("make and go are required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            goenv = os.path.join(directory, "goenv")
            env = dict(os.environ)
            env["GOENV"] = Path(goenv).as_posix()
            for key in ("GOAMD64", "GOARM64", "GOEXPERIMENT", "GOFIPS140"):
                env.pop(key, None)
            for target, argv_tail in (
                (
                    "service-test-one",
                    ["TEST=TestBoundaryAndLocalAdapter"],
                ),
                ("service-fuzz", ["FUZZER=FuzzServeHTTP", "FUZZ_SECONDS=1"]),
            ):
                for body, needle in (
                    ("GOEXPERIMENT=simd\n", "effective GOEXPERIMENT=simd"),
                    ("GOFIPS140=latest\n", "effective GOFIPS140=latest"),
                ):
                    with self.subTest(target=target, needle=needle):
                        Path(goenv).write_text(body, encoding="utf-8", newline="\n")
                        result = subprocess.run(
                            [make, target, *argv_tail],
                            cwd=root,
                            env=env,
                            capture_output=True,
                            text=True,
                            check=False,
                            timeout=120,
                        )
                        out = result.stdout + result.stderr
                        self.assertNotEqual(result.returncode, 0, out)
                        self.assertIn(needle, out)
                        self.assertIn("refusing to run different code", out)
                        self.assertNotIn("--- PASS", out)
                        # The fuzz engine's own lines only; the refusal
                        # line itself names the target (`service-fuzz:`).
                        self.assertNotIn("\nfuzz:", out)
                        self.assertNotIn("== fuzz", out)

    def test_service_bench_dry_run_is_shipped_mode(self) -> None:
        """The bench step times one named benchmark, plain, never -race."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        # Shared with the ISA-pin test below (which checks this same
        # dry run under an ambient v3 env): one subprocess, not two.
        returncode, stdout, stderr = _make_dry_run(("service-bench", "BENCH=BenchmarkServeFind"))
        self.assertEqual(returncode, 0, stderr)
        self.assertIn("-bench 'BenchmarkServeFind'", stdout)
        # -v surfaces the bench log lines naming the shipped mode;
        # without it a non-shipped figure's log is dropped entirely.
        self.assertIn("-v -run '^$'", stdout)
        self.assertIn("optimized (shipped mode", stdout)
        # The go test invocation itself carries no instrumented mode;
        # the refusal branches above name those spellings to reject them.
        # Select the invocation line, not everything after the first
        # "go test" substring: refusal-branch text preceding it names
        # -race/-cover to reject them, so a bare split passed a
        # -race carried on the invocation itself whenever that text
        # also appeared.
        invocation_lines = [line for line in stdout.splitlines() if "go test -count=1" in line]
        self.assertEqual(len(invocation_lines), 1, stdout)
        invocation = invocation_lines[0]
        self.assertNotIn("-race", invocation)
        self.assertNotIn("-cover", invocation)
        self.assertNotIn("-bench=. ", invocation)

    def test_service_bench_refuses_nonshipped_modes(self) -> None:
        """-race/-cover/-gcflags/-buildmode/-test.* spellings refuse early.

        A second bench pattern (-test.bench) overrode BENCH here and
        timed a different benchmark under this target's header; a
        -buildmode=pie link is a non-shipped build buildinfo names
        not-shipped, so both refuse like -race does.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        for args in (
            "-race",
            "--race",
            "-cover",
            "--cover",
            "-gcflags=all=-N",
            "-gcflags=all=-l",
            "-gcflags=all=-d=softfloat",
            "-gcflags=all=-d=loopvar=0",
            "-gcflags=all=-wb=false",
            "-gcflags=all=-B",
            "-asmflags=-Dfoo",
            "-compiler=gccgo",
            "-compiler=gccgo -benchtime=1x",
            "-gccgoflags=-O0",
            "-test.gccgoflags=-O0",
            "--gccgoflags=-O0",
            "-pgo=default.pgo",
            "-ldflags=-linkmode=external",
            "-ldflags=-extld=gcc",
            "-test.gcflags=all=-N",
            "-test.asmflags=-Dfoo",
            "-test.pgo=default.pgo",
            "--asmflags=-Dfoo",
            "--pgo=default.pgo",
            "--compiler=gccgo",
            "-buildmode=pie",
            "-test.bench=BenchmarkServeHealthz",
            "-toolexec=/bin/true",
            "--toolexec=/bin/true",
            "-exec=/bin/true",
            "--exec=/bin/true",
        ):
            with self.subTest(args=args):
                result = subprocess.run(
                    [
                        make,
                        "service-bench",
                        "BENCH=BenchmarkServeFind",
                        f"GO_TEST_ARGS={args}",
                    ],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                out = result.stdout + result.stderr
                self.assertIn("only the shipped mode is timed here", out)
                self.assertNotIn("ns/op", out)

    def test_go_steps_refuse_flag_like_pkg_and_quote_breakout(self) -> None:
        """PKG flags and quote-breakout splice flags past every refusal.

        PKG is unquoted on the `go test` line, so
        ``PKG='./ -bench=...'`` timed another benchmark under
        ``BENCH=BenchmarkServeFind`` (rc 0, other figure) and, in
        service-test-one, timed a benchmark through the edit loop.
        TEST/BENCH are spliced inside single quotes, so a quote in
        either breaks out and appends flags the GO_TEST_ARGS
        refusals never see. Both refuse like a flagged GO_TEST_ARGS.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        cases = [
            (
                [
                    "service-bench",
                    "BENCH=BenchmarkServeFind",
                    "PKG=./ -bench=BenchmarkServeHealthz",
                ],
                "carries a flag",
            ),
            (
                [
                    "service-bench",
                    "BENCH=BenchmarkServeFind",
                    "PKG=./ -gcflags=all=-N",
                ],
                "carries a flag",
            ),
            (
                [
                    "service-bench",
                    "BENCH=BenchmarkServeFind' -gcflags=all=-N -bench='BenchmarkServeFind",
                ],
                "single quote",
            ),
            (
                [
                    "service-test-one",
                    "TEST=TestServeHealthz",
                    "PKG=./ -bench=BenchmarkServeFind",
                ],
                "carries a flag",
            ),
            (
                [
                    "service-test-one",
                    "TEST=TestServeHealthz' -bench=BenchmarkServeFind -run='TestServeHealthz",
                ],
                "single quote",
            ),
        ]
        for argv, want in cases:
            with self.subTest(argv=argv):
                result = subprocess.run(
                    [make, *argv],
                    cwd=_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                out = result.stdout + result.stderr
                self.assertIn(want, out)
                self.assertNotIn("ns/op", out)

    def test_service_bench_no_match_fails(self) -> None:
        """A BENCH matching nothing fails instead of passing untimed."""
        go = _which("go")
        make = _which("make")
        if make is None or go is None:
            self.skipTest("make and go are required")
        root = _ROOT
        result = subprocess.run(
            [make, "service-bench", "BENCH=BenchmarkNoSuchAnywhere"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("nothing timed", result.stdout + result.stderr)

    def test_service_bench_refuses_flag_like_benchtime(self) -> None:
        """BENCHTIME carrying a flag refuses before any figure prints."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        result = subprocess.run(
            [
                make,
                "service-bench",
                "BENCH=BenchmarkServeFind",
                "BENCHTIME=10x -race",
            ],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        out = result.stdout + result.stderr
        self.assertIn("not a bare -benchtime value", out)
        self.assertNotIn("ns/op", out)

    def test_service_check_refuses_goenv_experiment(self) -> None:
        """A GOENV-file experiment refuses the gate before vet/test run wide.

        ``GOEXPERIMENT=`` as an env prefix does not override a
        ``go env -w`` value (verified go1.27.4, the same finding
        service-bench already gates on), so a contributor with
        ``GOEXPERIMENT=simd`` in their GOENV file gated, tested and
        built the deployment artifacts wide while every line named
        the empty pin -- green locally, different bytes from CI.
        service-check now reads the effective value back and refuses
        before gofmt/vet/test run, naming the clear command.
        """
        go = _which("go")
        make = _which("make")
        if make is None or go is None:
            self.skipTest("make and go are required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            goenv = os.path.join(directory, "goenv")
            env = dict(os.environ)
            env["GOENV"] = Path(goenv).as_posix()
            for key in ("GOAMD64", "GOARM64", "GOEXPERIMENT"):
                env.pop(key, None)
            Path(goenv).write_text("GOEXPERIMENT=simd\n", encoding="utf-8", newline="\n")
            result = subprocess.run(
                [make, "service-check"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            out = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, out)
            self.assertIn("effective GOEXPERIMENT=simd", out)
            self.assertIn("refusing to run different code", out)
            self.assertNotIn("FAIL", out)
            Path(goenv).write_text("GOFIPS140=latest\n", encoding="utf-8", newline="\n")
            result = subprocess.run(
                [make, "service-check"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            out = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, out)
            self.assertIn("effective GOFIPS140=latest", out)
            self.assertIn("refusing to run different code", out)
            self.assertNotIn("FAIL", out)

    def test_service_bench_times_in_shipped_mode(self) -> None:
        """A real bench run reports a figure and no non-shipped verdict."""
        go = _which("go")
        make = _which("make")
        if make is None or go is None:
            self.skipTest("make and go are required")
        root = _ROOT
        result = subprocess.run(
            [
                make,
                "service-bench",
                "BENCH=BenchmarkServeFind",
                "BENCHTIME=10x",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # The figure must be the named benchmark's, not any figure the
        # run printed: a `Benchmark*` elsewhere in the output beside a
        # figure for a different (or no) benchmark must not pass as
        # timing the named one. The run line is `BenchmarkServeFind-<procs>`.
        # The regex is the whole verdict: a bare ``BenchmarkServeFind``
        # substring also matched ``BenchmarkServeFindExtra`` (a different
        # benchmark timed under this name), and a bare ``ns/op``
        # substring matched a figure for any other benchmark on its own
        # line, so either alone passed a run that timed the wrong work
        # under the right name. Drop both substrings; the anchored line
        # shape (name, procs, iterations, ns/op) is the timed region.
        self.assertRegex(result.stdout, _BENCH_SERVE_FIND_RE)
        self.assertNotIn("not the shipped mode", result.stdout + result.stderr)
        # The bench log naming the shipped mode is in the output a
        # record reads beside the figure, not dropped by -test.v=0.
        self.assertIn("optimized (shipped mode", result.stdout)

    def test_service_bench_goenv_levels_pin_or_refuse_before_timing(self) -> None:
        """A GOENV-file wide level never produces a wide figure.

        `go env -w GOAMD64=v3` lives in the GOENV file, invisible to
        the env refusals: before the timed invocation carried the
        shipped pin it timed GOAMD64=v3 code, printed its ns/op, and
        was refused only by the post-run grep -- after the figure
        existed to copy. The pin now overrides the file for the
        levels (env wins over GOENV, verified go1.27.4), so the run
        times shipped code and passes. A GOENV-file GOEXPERIMENT is
        different: an empty env prefix does not override it (the
        same toolchain still builds simd under GOEXPERIMENT=), so
        the effective-value read-back refuses it before any timing,
        with no ns/op at all.
        """
        go = _which("go")
        make = _which("make")
        if make is None or go is None:
            self.skipTest("make and go are required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            goenv = os.path.join(directory, "goenv")
            env = dict(os.environ)
            env["GOENV"] = Path(goenv).as_posix()
            for key in ("GOAMD64", "GOARM64", "GOEXPERIMENT"):
                env.pop(key, None)
            argv = [
                make,
                "service-bench",
                "BENCH=BenchmarkServeFind",
                "BENCHTIME=10x",
            ]
            Path(goenv).write_text("GOAMD64=v3\n", encoding="utf-8", newline="\n")
            result = subprocess.run(
                argv,
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=180,
            )
            out = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, out)
            self.assertRegex(result.stdout, _BENCH_SERVE_FIND_RE)
            self.assertIn("optimized (shipped mode", out)
            self.assertNotIn("not the shipped mode", out)
            Path(goenv).write_text("GOEXPERIMENT=simd\n", encoding="utf-8", newline="\n")
            result = subprocess.run(
                argv,
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=180,
            )
            out = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, out)
            self.assertIn("effective GOEXPERIMENT=simd", out)
            self.assertIn("refusing to run different code", out)
            self.assertNotIn("ns/op", out)

            Path(goenv).write_text("GOFIPS140=latest\n", encoding="utf-8", newline="\n")
            result = subprocess.run(
                argv,
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=180,
            )
            out = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, out)
            self.assertIn("effective GOFIPS140=latest", out)
            self.assertIn("refusing to run different code", out)
            self.assertNotIn("ns/op", out)

    def test_service_fuzz_dry_run_returns_to_module_root(self) -> None:
        """Each fuzz iteration cds in a subshell, so the second target still resolves."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        # Shared with the ISA-pin test below: one subprocess, not two.
        returncode, stdout, stderr = _make_dry_run(("service-fuzz", "FUZZ_SECONDS=1"))
        self.assertEqual(returncode, 0, stderr)
        self.assertIn("FuzzHandle", stdout)
        self.assertIn("FuzzServeHTTP", stdout)
        self.assertIn("( cd $d", stdout)
        # Same toolchain and shipped-ISA pins as every other Go recipe:
        # without them the fuzz build resolves go.mod's toolchain over the
        # network and drifts from the patch and level service-check and
        # the image build use.
        self.assertIn(
            "GOFLAGS=-mod=readonly GOTOOLCHAIN=local GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT= go test",
            stdout,
        )

    def test_service_fuzz_no_match_fails(self) -> None:
        """A FUZZER matching nothing fails instead of passing with nothing fuzzed.

        `go test -fuzz` exits 0 with "no fuzz tests to fuzz" for an unknown
        target, so a typo in FUZZER otherwise reads as a fuzzing pass,
        exactly the vacuous pass service-test-one already refuses for TEST.
        A FUZZER that is not a bare ``Fuzz...`` name fails earlier, at
        validation: it is spliced unquoted into the recipe, so a value
        carrying whitespace or a shell metacharacter would split into a
        second flag (e.g. ``-bench=...`` timed through the fuzz step) or
        inject a command before any ``go test`` runs.
        """
        go = _which("go")
        make = _which("make")
        if make is None or go is None:
            self.skipTest("make and go are required")
        root = _ROOT
        result = subprocess.run(
            [make, "service-fuzz", "FUZZER=FuzzNoSuchTargetAnywhere", "FUZZ_SECONDS=1"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("matched no fuzz test", result.stdout + result.stderr)
        for spliced, needle in (
            ("FuzzHandle -bench=BenchmarkServeFind", "whitespace or a quote"),
            ("FuzzHandle;echo-PWNED", "shell metacharacter"),
        ):
            result = subprocess.run(
                [make, "service-fuzz", f"FUZZER={spliced}", "FUZZ_SECONDS=1"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(needle, result.stdout + result.stderr)
        result = subprocess.run(
            [make, "service-fuzz", "FUZZ_SECONDS=1;echo-PWNED"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("not a bare non-negative integer", result.stdout + result.stderr)

    def test_service_targets_pin_shipped_isa_levels(self) -> None:
        """Local Go gates pin v1/v8.0 like service.yml; service-bench pins and refuses.

        CI names GOAMD64=v1/GOARM64=v8.0/GOEXPERIMENT= explicitly, but the Makefile's Go
        recipes inherited the contributor shell's level: a shell exporting
        GOAMD64=v3 gated wider code than ships. The dry runs name the pin
        on the go command line; service-bench also pins its timed
        invocation (an env-only refusal missed a GOENV-file level,
        which timed wide code and printed the figure before the
        post-run grep refused it) while still refusing an exported
        wider level before timing. ``service-check`` runs five go invocations
        (vet, the race gate, the per-GOOS cross-vet loop, and both
        artifact builds): asserting the pin appears somewhere in its
        dry run lets the pin drop from any one invocation -- the
        cross-vet loop or an artifact build -- while the others still
        name it, so a build for an older CPU faults wide code the gate
        called shipped. Each invocation line must carry the pin, under
        an ambient wider level in the env.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        pin = "GOAMD64=v1 GOARM64=v8.0 GOEXPERIMENT="
        # The pin is expanded by make (``$(GO_ISA)``) into the recipe
        # text, so a dry run's stdout is identical whatever
        # GOAMD64/GOEXPERIMENT the env carries; the wider-level
        # absence check below still proves make did not inherit the
        # ambient level into its expansion. The three dry runs share
        # ``_make_dry_run`` with the plain-env tests that pin the same
        # targets, so each target is dry-run once per process.
        service_check_stdout: str | None = None
        for args in (
            ("service-check",),
            ("service-test-one", "TEST=TestBoundaryAndLocalAdapter"),
            ("service-fuzz", "FUZZ_SECONDS=1"),
        ):
            with self.subTest(target=args[0]):
                returncode, stdout, stderr = _make_dry_run(args)
                self.assertEqual(returncode, 0, stderr)
                self.assertIn(pin, stdout)
                self.assertNotIn("GOAMD64=v3", stdout)
                if args == ("service-check",):
                    service_check_stdout = stdout
        # service-check's five invocations each carry the pin (see the
        # docstring): comment lines naming a go command are not
        # invocations, and the dry-run text must not name the wider
        # ambient level on any of them. The loop above already ran
        # this dry run; reuse its stdout instead of paying a second
        # identical `make -n service-check`.
        assert service_check_stdout is not None
        invocations = [
            stripped
            for line in service_check_stdout.splitlines()
            if not (stripped := line.strip()).startswith("#")
            and _GO_INVOCATION_RE.search(line)
            and ("GOFLAGS=" in line or "CGO_ENABLED=" in line or "GOOS=" in line)
        ]
        self.assertEqual(
            len(invocations),
            5,
            f"service-check dry run names {len(invocations)} go invocations, "
            f"want 5 (vet, race gate, cross-vet loop, both artifact builds): "
            f"{invocations!r}",
        )
        for line in invocations:
            with self.subTest(invocation=line[:80]):
                self.assertIn(pin, line)
        # Same dry run test_service_bench_dry_run_is_shipped_mode ran
        # in the plain env: service-bench pins its timed invocation
        # like every other Go recipe (the pin overrides a GOENV-file
        # level; its exported-level refusal above still fires first),
        # and reads back the effective GOEXPERIMENT so a GOENV-file
        # experiment -- which an empty prefix does not override --
        # refuses before any timing instead of after the figure.
        bench_returncode, bench_stdout, bench_stderr = _make_dry_run(
            ("service-bench", "BENCH=BenchmarkServeFind")
        )
        self.assertEqual(bench_returncode, 0, bench_stderr)
        self.assertIn(pin, bench_stdout)
        self.assertIn("go env GOEXPERIMENT", bench_stdout)
        self.assertIn("effective GOEXPERIMENT=", bench_stdout)
        # The same effective read-back gates the edit loop and the
        # fuzzer: an empty GOEXPERIMENT= prefix does not override a
        # GOENV-file experiment (see GO_ISA), so without it
        # service-test-one passed on simd codegen and service-fuzz
        # fuzzed it, each naming the shipped pin. One shared
        # GO_EFFECTIVE_CHECK definition expands into every Go recipe.
        assert service_check_stdout is not None
        self.assertIn("go env GOFIPS140", service_check_stdout)
        self.assertIn("effective GOFIPS140=", service_check_stdout)
        self.assertIn("go env GOFIPS140", bench_stdout)
        self.assertIn("effective GOFIPS140=", bench_stdout)

    @unittest.skipIf(os.name == "nt", "the fake go is a POSIX shell script")
    def test_service_check_cross_compiles_named_goos(self) -> None:
        """service-check vets windows/darwin/js/wasip1 and stops at the first failure.

        Runs the real target with a ``go`` and ``gofmt`` on PATH that log
        every call, so a loop that skips a target or ignores a failed vet
        fails here.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        cross = ["windows amd64", "darwin arm64", "js wasm", "wasip1 wasm"]
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            log = bin_dir / "go.log"
            (bin_dir / "go").write_text(
                "#!/bin/sh\n"
                'printf \'%s %s %s\\n\' "${GOOS:-host}" "${GOARCH:-host}" "$*" >> "$FAKE_GO_LOG"\n'
                '[ "${GOOS:-host}" = "$FAKE_GO_FAIL_GOOS" ] && exit 1\n'
                "exit 0\n",
                encoding="utf-8",
            )
            (bin_dir / "gofmt").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            for tool in ("go", "gofmt"):
                (bin_dir / tool).chmod(0o755)
            env = {k: v for k, v in os.environ.items() if k not in ("GOOS", "GOARCH")}
            env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
            env["FAKE_GO_LOG"] = str(log)
            for fail in ("", "js"):
                with self.subTest(fail=fail):
                    log.write_text("", encoding="utf-8")
                    result = subprocess.run(
                        [make, "--no-print-directory", "service-check"],
                        cwd=root,
                        env={**env, "FAKE_GO_FAIL_GOOS": fail},
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=60,
                    )
                    log_text = log.read_text(encoding="utf-8")
                    # ``parts`` bound once per line: the filter tested
                    # ``line.split()[2:]`` and the element re-split the
                    # same line to join its first two fields.
                    vetted = [
                        " ".join(parts[:2])
                        for line in log_text.splitlines()
                        if (parts := line.split())[2:] == ["vet", "./..."]
                        and not line.startswith("host")
                    ]
                    if not fail:
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertEqual(vetted, cross)
                    else:
                        self.assertNotEqual(result.returncode, 0, result.stdout)
                        self.assertEqual(vetted, cross[:3])
                        self.assertNotIn(" build ", log_text)

    @unittest.skipIf(os.name == "nt", "the fake go is a POSIX shell script")
    def test_service_check_prints_why_go_test_failed(self) -> None:
        """A failing ``go test`` is printed, named and saved before service-check exits.

        ``sh -e`` ended the recipe at the assignment that captures the run, so
        the log showed only ``Error 1`` under the ``go vet`` line.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        said = '{"Action":"output","Test":"TestDrain","Output":"child did not start"}'
        failed = '{"Action":"fail","Test":"TestDrain"}'
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            (bin_dir / "go").write_text(
                "#!/bin/sh\n"
                f"[ \"$1\" = test ] && printf '%s\\n' '{said}' '{failed}' && exit 1\n"
                "exit 0\n",
                encoding="utf-8",
            )
            (bin_dir / "gofmt").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            for tool in ("go", "gofmt"):
                (bin_dir / tool).chmod(0o755)
            result = subprocess.run(
                [make, "--no-print-directory", "service-check"],
                cwd=_ROOT,
                env={**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"},
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(said, result.stdout)
        self.assertTrue(result.stdout.rstrip().endswith(f"Failed:\n{failed}"), result.stdout)
        saved = (_ROOT / "build" / "junit-go.json").read_text(encoding="utf-8")
        self.assertEqual(saved.splitlines(), [said, failed])

    @unittest.skipIf(os.name == "nt", "the extracted recipe line runs under sh")
    def test_dist_verify_checks_declared_contents(self) -> None:
        """dist-verify's contents check refuses a stray, a missing, or a service/ file.

        Runs the check line ``make -n dist-verify`` prints against planted
        archives, so an assertion that never runs fails here.
        """
        import sys
        import tarfile
        import zipfile

        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        dry = subprocess.run(
            [make, "--no-print-directory", "-n", "dist-verify", "UV_RUN=env"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        (check,) = [line for line in dry.stdout.splitlines() if "dist contents ok" in line]
        # `env python` in the recipe resolves to this interpreter.
        python_env = {
            **os.environ,
            "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
        }
        cases = {
            "clean": ([], [], [], None),
            "stray in wheel": (["resembl/stray.so"], [], [], "stray.so"),
            "missing from wheel": ([], ["resembl/extra.py"], [], "extra.py"),
            "service in sdist": ([], [], ["resembl-0.0.0/service/main.go"], "service/ leaked"),
            "bytecode in sdist": (
                [],
                [],
                ["resembl-0.0.0/tests/test_data/__pycache__/x.cpython-315.pyc"],
                "bytecode leaked",
            ),
        }
        for name, (wheel_extra, tree_extra, sdist_extra, refusal) in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                work = Path(directory)
                (work / "resembl").mkdir()
                (work / "dist").mkdir()
                for path in ["resembl/__init__.py", *tree_extra]:
                    (work / path).write_text("", encoding="utf-8")
                members = ["resembl-0.0.0.dist-info/METADATA", "resembl/__init__.py", *wheel_extra]
                with zipfile.ZipFile(
                    work / "dist" / "resembl-0.0.0-py3-none-any.whl", "w"
                ) as wheel:
                    for member in members:
                        wheel.writestr(member, "")
                with tarfile.open(work / "dist" / "resembl-0.0.0.tar.gz", "w:gz") as sdist:
                    for member in ["resembl-0.0.0/PKG-INFO", *sdist_extra]:
                        sdist.addfile(tarfile.TarInfo(member))
                result = subprocess.run(
                    ["sh", "-c", check],
                    cwd=work,
                    env=python_env,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=60,
                )
                if refusal is None:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("dist contents ok", result.stdout)
                else:
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertIn(refusal, result.stderr)
                    self.assertNotIn("dist contents ok", result.stdout)

    def test_test_one_dry_run_shows_single_target(self) -> None:
        """test-one with TEST invokes pytest on that target only."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        result = subprocess.run(
            [make, "-n", "test-one", "TEST=tests/test_cli.py"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("tests/test_cli.py", result.stdout)
        self.assertIn("pytest", result.stdout)

    def test_test_one_refuses_benchmark_without_enable(self) -> None:
        """A named benchmark test fails fast instead of passing untimed."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        refused = subprocess.run(
            [make, "test-one", "TEST=tests/test_bench.py::test_bench_tokenize"],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertNotEqual(refused.returncode, 0, refused.stdout + refused.stderr)
        self.assertIn("nothing timed", refused.stdout + refused.stderr)
        self.assertIn("--benchmark-enable", refused.stdout + refused.stderr)
        enabled = subprocess.run(
            [
                make,
                "-n",
                "test-one",
                "TEST=tests/test_bench.py::test_bench_tokenize",
                "PYTEST_ARGS=--benchmark-enable",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(enabled.returncode, 0, enabled.stdout + enabled.stderr)
        self.assertIn("--benchmark-enable", enabled.stdout)

    def test_test_one_refuses_enable_then_disable(self) -> None:
        """Enable followed by disable times nothing; last flag wins.

        ``PYTEST_ARGS='--benchmark-enable --benchmark-disable'``
        satisfied the presence check and ran 6 passed with every
        benchmark disabled (1 iteration each), the same vacuous
        pass ``make bench`` refuses for its own PYTEST_ARGS.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        result = subprocess.run(
            [
                make,
                "test-one",
                "TEST=tests/test_bench.py::test_bench_tokenize",
                "PYTEST_ARGS=--benchmark-enable --benchmark-disable",
            ],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("times nothing", result.stdout + result.stderr)

    def test_test_one_allows_nonbenchmark_test_bench_name(self) -> None:
        """A non-benchmark test whose name starts `test_bench_` runs here.

        The gate used to match a bare `test_bench_` substring anywhere in
        the nodeid, so `tests/test_scaling.py::...::test_bench_run_...`
        was refused as a benchmark though it times nothing and needs no
        `--benchmark-enable`. The gate now names only `test_bench.py`.
        Drive the real target (only `-n` once let the recipe text pass
        for a refusal that never fired), so a match regression fails.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        nodeid = (
            "tests/test_scaling.py::TestBenchmarkWorkload::"
            "test_bench_run_suffix_changes_only_the_cache_key"
        )
        result = subprocess.run(
            [make, "test-one", f"TEST={nodeid}"],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=300,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("1 passed", result.stdout + result.stderr)
        self.assertNotIn("is a benchmark test", result.stdout + result.stderr)

    def test_benchmark_run_is_gitignored(self) -> None:
        """`make bench` output must not appear as an untracked directory.

        pytest-benchmark stores its run history in `.benchmarks/` by
        default; nothing ignored it, so the first bench run left a tree
        the next `git add .` would commit.
        """
        gitignore = _text_at(".gitignore")
        self.assertIn(".benchmarks/", gitignore)
        git = _which("git")
        if git is None:
            self.skipTest("git is required")
        result = subprocess.run(
            [git, "check-ignore", "-q", ".benchmarks/x.json"],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, "git check-ignore does not cover .benchmarks/")

    def test_fuzz_crash_file_is_gitignored(self) -> None:
        """A `make fuzz` crash corpus must not ride into the next commit.

        Atheris writes `crash-<hash>` in the repository root (AGENTS.md:
        attach it to the bug report). Nothing ignored it, so the first
        crash left an untracked file `git add .` would commit and
        `make dist` would refuse.
        """
        gitignore = _text_at(".gitignore")
        self.assertIn("crash-*", gitignore)
        git = _which("git")
        if git is None:
            self.skipTest("git is required")
        result = subprocess.run(
            [git, "check-ignore", "--no-index", "-q", "crash-abc123"],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, "git check-ignore does not cover crash-*")

    def test_go_test_binary_is_gitignored(self) -> None:
        """A compiled Go test binary must not be committable source.

        ``go test -c`` in service/ writes ``service.test`` beside the
        sources; one was committed in 0a5a95b (13 MB), and every
        checkout since carried a stale binary no gate rebuilds or
        runs, failing the hygiene-coverage test as an unchecked
        tracked file. ``*.test`` in .gitignore keeps the next one out.
        """
        gitignore = _text_at(".gitignore")
        self.assertIn("*.test", gitignore)
        git = _which("git")
        if git is None:
            self.skipTest("git is required")
        # --no-index: check-ignore honors the index, so the still-tracked
        # binary reads unignored until its deletion lands; the pattern is
        # what this pins.
        result = subprocess.run(
            [git, "check-ignore", "--no-index", "-q", "service/service.test"],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode, 0, "git check-ignore does not cover service/service.test"
        )

    def test_benchmarks_target_runs_timing_script(self) -> None:
        """benchmarks wraps benchmarks/benchmark.py; bench stays the pytest one."""
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        result = subprocess.run(
            [make, "-n", "benchmarks"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("benchmarks/benchmark.py", result.stdout)
        self.assertIn("--extra dev", result.stdout)
        scaled = subprocess.run(
            [make, "-n", "benchmarks", "SCRIPT=benchmark_scale.py", "BENCH_ARGS=--num-files 5000"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(scaled.returncode, 0, scaled.stderr)
        self.assertIn("benchmarks/benchmark_scale.py", scaled.stdout)
        self.assertIn("--num-files 5000", scaled.stdout)

    @unittest.skipIf(os.name == "nt", "the empty-PATH probes are POSIX shell runs")
    def test_hygiene_names_missing_git(self) -> None:
        """Without git on PATH, hygiene names git before quoting `git: not found`.

        HYGIENE_FILES is a `$(shell git ls-files ...)` expansion, so a
        git-less PATH cannot be guarded from inside the recipe alone:
        make expands the variable while printing the recipe (and again
        in the whitespace scan), so the shell's `git: not found` lines
        precede any recipe guard however early it tests. The expansion
        itself must stay silent on a missing git, leaving the guard's
        named message as the only sentence that says what to install.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ)
            env["PATH"] = directory
            result = subprocess.run(
                [make, "hygiene", f"SHELL={_which('sh')}"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("needs git", out)
        self.assertNotIn("git: not found", out)

    @unittest.skipIf(os.name == "nt", "the empty-PATH probes are POSIX shell runs")
    def test_hygiene_names_missing_uv(self) -> None:
        """Without uv on PATH, hygiene names uv instead of a YAML parse failure.

        The whitespace/nul checks need only git/grep/tail, but the YAML
        parse runs through `uv run`; without uv the shell's
        `uv: not found` was relabelled "a workflow/config YAML file
        does not parse", sending a contributor to debug sound YAML.
        Git stays on PATH here so the git guard passes and the uv
        guard is the one that fires.
        """
        make = _which("make")
        git = _which("git")
        if make is None or git is None:
            self.skipTest("make and git are required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            for tool in ("git", "grep", "tail"):
                source = _which(tool)
                if source is not None:
                    link = bin_dir / tool
                    try:
                        link.symlink_to(source)
                    except OSError:
                        self.skipTest(f"cannot link {tool} for the hygiene probe")
            env = dict(os.environ)
            env["PATH"] = str(bin_dir)
            result = subprocess.run(
                [make, "hygiene", f"SHELL={_which('sh')}"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("needs uv 0.14.0", out)
        self.assertNotIn("does not parse", out)
        self.assertNotIn("uv: not found", out)

    def test_help_respects_no_color_and_aligns(self) -> None:
        """`make help` drops ANSI under NO_COLOR/dumb TERM and aligns long names.

        The help target is the discoverability surface a new contributor
        reads first, often piped or captured where raw escapes render as
        noise; the `%-12s` column also jammed the longest target
        (`backup-restore-drill`) against its description with no gap.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        for extra_env in ({"NO_COLOR": "1"}, {"TERM": "dumb"}):
            with self.subTest(env=sorted(extra_env)):
                env = dict(os.environ)
                env.update(extra_env)
                result = subprocess.run(
                    [make, "help"],
                    cwd=root,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=60,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn("\x1b[", result.stdout)
                self.assertIn("backup-restore-drill", result.stdout)
                for line in result.stdout.splitlines():
                    if "backup-restore-drill" in line:
                        self.assertIn("Prove the full restore path", line)
                        # a gap separates the longest name from its text
                        self.assertRegex(line, _BACKUP_DRILL_GAP_RE)
        # the default (colour) path still names every target the docs list
        result = subprocess.run(
            [make, "help"], cwd=root, capture_output=True, text=True, check=False, timeout=60
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for target in ("help", "install", "test-one", "check", "dist-verify", "sbom"):
            self.assertIn(target, result.stdout)

    def test_benchmarks_names_missing_script(self) -> None:
        """A SCRIPT naming no benchmarks/*.py fails by name, not Errno 2.

        `python benchmarks/nope.py` read as a traceback from the
        interpreter (`can't open file ... No such file`), with the
        available scripts nowhere named, while `make fuzz` already
        refused an empty FUZZERS list by name.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        result = subprocess.run(
            [make, "benchmarks", "SCRIPT=nope.py", f"SHELL={_which('sh')}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("benchmarks/nope.py", out)
        self.assertIn("benchmark.py", out)
        self.assertNotIn("can't open file", out)
        # SCRIPT is spliced unquoted into the python line, so a value
        # carrying a shell metacharacter would inject a command beside
        # the timing figure instead of naming a missing script.
        result = subprocess.run(
            [make, "benchmarks", "SCRIPT=benchmark.py;echo-PWNED", f"SHELL={_which('sh')}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("not a bare script name", out)

    def test_fuzz_names_missing_fuzzer_before_sync(self) -> None:
        """A FUZZER naming no fuzzers/<name> fails before the .venv-fuzz sync.

        The recipe synced the fuzz extra first and only then ran
        `uv run ... ./fuzzers/nope.py`, so a typo cost a full extra
        sync before the file-not-found, the same late failure the
        empty-list guard exists to avoid.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        result = subprocess.run(
            [make, "fuzz", "FUZZER=nope.py", "FUZZ_SECONDS=1", f"SHELL={_which('sh')}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("fuzzers/nope.py", out)
        self.assertNotIn("uv-sync", out)
        # FUZZER/FUZZ_SECONDS are spliced unquoted into the run line, so
        # a value carrying a shell metacharacter would inject a command
        # instead of naming a missing fuzzer.
        for args, needle in (
            (
                ["FUZZER=fuzz_code_tokenize.py;echo-PWNED", "FUZZ_SECONDS=1"],
                "not a bare fuzzer name",
            ),
            (["FUZZ_SECONDS=1;echo-PWNED"], "not a bare non-negative integer"),
        ):
            result = subprocess.run(
                [make, "fuzz", *args, f"SHELL={_which('sh')}"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            out = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, out)
            self.assertIn(needle, out)
            self.assertNotIn("uv-sync", out)

    @unittest.skipIf(os.name == "nt", "the empty-PATH probe is a POSIX shell run")
    def test_dist_verify_names_itself_when_uv_missing(self) -> None:
        """Without uv, dist-verify names dist-verify, not the delegated dist.

        dist-verify delegates to `$(MAKE) dist`, whose sync prerequisite
        printed `make dist needs uv ...`, so the contributor who ran
        `make dist-verify` was told to re-run `make dist`.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ)
            env["PATH"] = directory
            result = subprocess.run(
                [make, "dist-verify", f"SHELL={_which('sh')}"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("make dist-verify needs uv", out)

    def test_fuzz_names_empty_fuzzer_list(self) -> None:
        """With no fuzzers to run, `make fuzz` fails instead of passing vacuously.

        The loop iterates $(FUZZERS), a wildcard over fuzzers/fuzz_*.py:
        an empty wildcard leaves the loop body unrun and the target
        exits 0 having fuzzed nothing, as the hygiene target already
        refuses a vacuous pass.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        result = subprocess.run(
            [make, "fuzz", "FUZZERS="],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("found no fuzzers", result.stdout + result.stderr)

    def test_hygiene_covers_every_tracked_text_file(self) -> None:
        """HYGIENE_FILES reaches every tracked text file, binaries aside.

        The list is the pathspec set `make hygiene` checks; a tracked
        text file outside it (no matching extension, like uv_sync.sh,
        service/go.mod, config.toml.example or .python-version) passes
        `make check` with trailing whitespace the commit hook would
        refuse. Only the committed binary images stay out. The SQLite
        WAL/SHM sidecars of the default ``assembly.db`` are binaries too,
        and a stray ``go test -c`` binary (``service/service.test``,
        committed by accident in 0a5a95b and untracked here, ``*.test``
        gitignored) is one as well: neither may fail a clean clone, and
        neither is a text file the whitespace scan can read.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        dry = subprocess.run(
            [make, "-n", "hygiene"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        # Nested under `make test`, GNU make prints an "Entering
        # directory" line first; find the guard line itself.
        guard = next(line for line in dry.stdout.splitlines() if '[ -z "' in line)
        covered = guard.split('[ -z "')[1].split('"')[0].split()
        tracked = subprocess.run(
            ["git", "ls-files"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        ).stdout.splitlines()
        binaries = {
            ".ico",
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".pdf",
            ".db",
            ".db-wal",
            ".db-shm",
            ".duckdb",
            ".duckdb-wal",
            ".sqlite3",
            ".sqlite3-wal",
            ".sqlite3-shm",
            ".whl",
            ".test",
        }
        missing = [
            name
            for name in tracked
            if name not in covered and Path(name).suffix.lower() not in binaries
        ]
        self.assertEqual(missing, [], f"tracked text files hygiene never checks: {missing}")

    def test_sdist_excludes_bytecode_from_grafted_trees(self) -> None:
        """A pytest run's __pycache__ never rides the sdist, path leak aside.

        ``graft tests/test_data`` takes every file present, so the
        bytecode a suite run leaves beside the parity test (which embeds
        this tree's absolute path in co_filename) made a dirty tree build
        different sdist bytes than a clean one for one commit, and
        dist-verify's same-tree double build could not tell. MANIFEST.in
        excludes it and dist-verify's contents check refuses it in
        either archive.
        """
        manifest = _text_at("MANIFEST.in")
        self.assertIn("global-exclude *.pyc", manifest)
        self.assertIn("global-exclude *.pyo", manifest)
        self.assertIn("prune tests/test_data/__pycache__", manifest)
        self.assertIn("bytecode leaked into artifact", _makefile_text())

    def test_release_artifacts_fail_when_missing(self) -> None:
        """SBOM/dist uploads error on a missing file, never warn green.

        ``if-no-files-found`` defaults to warn, so removing it from the
        SBOM or dist upload would pass a green job that uploaded
        nothing: an uninventoried release, or an attest job attesting
        an empty directory. Pin the error beside each upload.
        """
        sbom = _text_at(".github/workflows/sbom.yml")
        block = sbom.rsplit("- name: Upload SBOM artifact", 1)[-1]
        self.assertIn("if-no-files-found: error", block)
        self.assertIn("path: build/sbom.cdx.json", block)
        build = _text_at(".github/workflows/build.yml")
        block = build.rsplit("- name: Upload the artifacts", 1)[-1]
        self.assertIn("if-no-files-found: error", block)
        self.assertIn("dist/*.whl", block)
        self.assertNotIn("if-no-files-found: warn", sbom + build)

    def test_bench_tests_name_their_build_mode(self) -> None:
        """Every benchmark test records its mode, read from a real disabled run.

        Each test stores ``extra_info["build_mode"]`` and prints it to
        stderr; a test that drops the call prints nothing and fails here.
        """
        returncode, stdout, stderr = _bench_disabled_run()
        self.assertEqual(returncode, 0, stdout + stderr)
        # Refuse a run with fewer results than cases: every collected
        # bench test must pass exactly once (6 today), none skipped or
        # deselected.  A skipped bench test exits 0 having timed
        # nothing and printed no mode line; a dropped test would
        # shrink both counts together and pass a count-relative check.
        # The terminal summary line is the verdict, not any "N passed"
        # substring earlier in stdout (a warning summary or nested
        # runner line naming a count must not stand in for it):
        # require the last line to be exactly "6 passed in <time>".
        summary_lines = [line for line in stdout.splitlines() if _PASSED_RE.search(line)]
        self.assertEqual(len(summary_lines), 1, stdout)
        self.assertRegex(summary_lines[0], _PASSED_SUMMARY_RE)
        self.assertNotIn("skipped", summary_lines[0], stdout)
        self.assertNotIn("deselected", summary_lines[0], stdout)
        self.assertNotIn(" failed", summary_lines[0], stdout)
        self.assertNotIn(" error", summary_lines[0], stdout)
        self.assertNotIn("xfailed", summary_lines[0], stdout)
        modes = _BENCH_MODE_RE.findall(stderr)
        expected_count = 6
        # The count is the case list, not a relative check: a dropped
        # or deselected bench shrinks `passed` and `modes` together, so
        # only the written 6 refuses a run that timed fewer cases than
        # the suite declares. Adding a bench case moves this number.
        bench_cases = 6
        self.assertEqual(expected_count, bench_cases, stdout + stderr)
        self.assertEqual(modes, ["benchmark-disable"] * expected_count, stderr)
        # The stderr line names the interpreter and the
        # interpreted-code caveat beside the mode word: a figure
        # without them reads as comparable across builds that timed
        # different code. Count both per test, not merely the mode.
        self.assertEqual(
            stderr.count("no optimized/unoptimized split"),
            expected_count,
            stderr,
        )

    def test_make_bench_measures_rounds_not_a_disabled_pass(self) -> None:
        """``make bench`` records rounds; a disabled run records none.

        The dry-run pin only checks the recipe string, so a later
        addopt or flag flip that re-disables pytest-benchmark while
        keeping the string would pass it having timed nothing. Drive
        the real target once and require the enabled spelling per
        test: a silently-disabled run would name benchmark-disable
        and record no rounds, so this fails when the work never
        reaches the timed region.
        """
        make = _which("make")
        if make is None:
            self.skipTest("make is required")
        root = _ROOT
        # -s un-captures the per-test mode lines (pytest -q alone
        # swallows them); the benchmark table in stdout proves
        # rounds were recorded, not merely that the string was passed.
        enabled = subprocess.run(
            [make, "bench", "PYTEST_ARGS=-s"],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=600,
        )
        self.assertEqual(enabled.returncode, 0, enabled.stdout + enabled.stderr)
        # Terminal summary line only (see the disabled-run check):
        # exactly one "N passed" line, reading exactly the case list.
        bench_cases = 6
        summary_lines = [line for line in enabled.stdout.splitlines() if _PASSED_RE.search(line)]
        self.assertEqual(len(summary_lines), 1, enabled.stdout)
        self.assertRegex(summary_lines[0], _PASSED_SUMMARY_RE)
        self.assertNotIn(", ", summary_lines[0], enabled.stdout)
        # Same written case list as the disabled-run check above: a
        # bench dropped from test_bench.py shrinks both counts together
        # and would pass a relative check having timed nothing.
        self.assertNotIn("skipped", summary_lines[0], enabled.stdout)
        self.assertNotIn("deselected", summary_lines[0], enabled.stdout)
        self.assertIn(f"benchmark: {bench_cases} tests", enabled.stdout, enabled.stdout)
        self.assertEqual(enabled.stderr.count("benchmark-enable"), bench_cases, enabled.stderr)
        self.assertNotIn("benchmark-disable", enabled.stderr)

    def test_service_bench_modes_are_named_not_shipped(self) -> None:
        """Go bench/race binaries name a non-shipped mode; plain names shipped.

        ``service/perf_bench_test.go`` figures are read off `go test
        -bench` binaries. A -race, -cover or GOAMD64=v3 build of the
        same sources must not read as the shipped build (counts
        compared across different flags/modes). Drive the -version
        entry point for each mode; a refused build fails here rather
        than skipping. A skip on a runner this gate decides merges on
        (tests.yml installs Go 1.27.4) would let every mode case pass
        having built nothing: the verdict would read shipped/non-
        shipped for modes it never measured. Outside CI without Go
        the whole test skips above; with Go present a failed build is
        a failed verdict, never a pass.
        """
        go = _which("go")
        if go is None:
            self.skipTest("go is required")
        root = _ROOT
        service_dir = root / "service"
        env_base = dict(os.environ)
        env_base["GOFLAGS"] = "-mod=readonly"
        env_base["GOTOOLCHAIN"] = "local"
        env_base["CGO_ENABLED"] = "0"
        arch = subprocess.check_output(
            [go, "env", "GOARCH"], cwd=service_dir, env=env_base, text=True
        ).strip()
        key, level = {"amd64": ("GOAMD64", "v3"), "arm64": ("GOARM64", "v8.2")}[arch]
        cases = [
            ("plain", [], {}, "optimized (shipped mode"),
            ("race", ["-race"], {"CGO_ENABLED": "1"}, "race-instrumented"),
            ("cover", ["-cover"], {}, "coverage-instrumented"),
            ("higher-isa", [], {key: level}, f"instruction-set level {key}={level}"),
            # GOEXPERIMENT=simd is a wider/autovectorized codegen level
            # than the shipped GOAMD64=v1/GOARM64=v8.0 defaults: a simd
            # binary must name itself not-shipped, or a bench figure
            # taken on it reads as the shipped level's (perf_bench_test.go
            # benchLevel prefixes every figure with GOEXPERIMENT=).
            ("goexperiment-simd", [], {"GOEXPERIMENT": "simd"}, "GOEXPERIMENT=simd"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            # The five mode builds are independent (distinct -o paths and
            # env); building them serially paid ~4.4s for what parallel
            # subprocesses do in ~1.9s. Build concurrently, then run each
            # -version verdict in case order so failures stay attributable.
            from concurrent.futures import ThreadPoolExecutor

            def _build(case: tuple[str, list[str], dict[str, str], str]):
                name, flags, extra_env, _want = case
                bin_path = os.path.join(directory, f"resembl-service-{name}")
                build = subprocess.run(
                    [go, "build", *flags, "-o", bin_path, "."],
                    cwd=str(service_dir / "cmd" / "resembl-service"),
                    env={**env_base, **extra_env},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                return bin_path, build

            with ThreadPoolExecutor(max_workers=len(cases)) as pool:
                built = list(pool.map(_build, cases))
            for (name, _flags, _extra_env, want), (bin_path, build) in zip(
                cases, built, strict=True
            ):
                with self.subTest(name=name):
                    self.assertEqual(
                        build.returncode,
                        0,
                        f"{name} build refused here, so its mode cannot be named "
                        f"as shipped or not: {build.stdout + build.stderr}",
                    )
                    run = subprocess.run(
                        [bin_path, "-version"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    out = run.stdout + run.stderr
                    self.assertEqual(run.returncode, 0, out)
                    self.assertIn(want, out)
