"""The pinned runtime refuses changed or unlisted loaded code."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from resembl.runtime_attestation import _MAX_MANIFEST_BYTES, verify_runtime

#: Compiled once: ``_leading_digits`` runs per version component, and
#: ``re.match`` on a fresh literal pays the compile-cache lookup per call.
_LEADING_DIGITS = re.compile(r"[0-9]*")

#: ``str(Path(sys.executable).resolve())``, computed once: the interpreter
#: path is a process constant, and ``resolve()`` re-walks symlinks (~25 us)
#: on every use, though only three tests name it.  Hoisted like
#: ``_LEADING_DIGITS`` above; the string is identical, so manifest keys
#: and digests are unchanged.
_EXECUTABLE = str(Path(sys.executable).resolve())


def _go_version_too_old(token: str) -> bool:
    """Whether a ``go version`` token names a toolchain older than 1.27.

    ``token`` is one whitespace-separated field of ``go version`` output
    (``go1.27.0``, ``go1.26rc1``, a bare ``go1``/``go2``, or a non-version
    field such as ``devel``).  Non-version fields and fields without a
    digit after ``go`` decide nothing (``False``) and let ``go test``
    answer for itself, loudly.  A bare major (``go1``, ``go2``) has no
    minor component: reading it as minor 0 makes ``go1`` too old and
    ``go2`` new enough, where requiring two components left ``go1``
    undecided and turned a clean skip into a hard ``go test`` failure
    against go.mod's ``go 1.27``.  Compare ``(major, minor)`` as
    integers so ``go1.9`` reads older than ``go1.27`` (a lexical compare
    would invert them) and ``go10.0`` reads newer.  Leading digit runs
    only, so ``go1.26rc1`` is 1.26.
    """
    # ASCII digit only, matching ``_LEADING_DIGITS`` below: ``isdigit``
    # also accepts non-ASCII digits (Arabic-Indic, superscripts), whose
    # leading run then reads empty -- ``go1.<Arabic 27>`` decided minor
    # 0 (too old, a clean skip of a new-enough toolchain) instead of
    # undecided.  ``go version`` prints ASCII; anything else is a shim
    # spelling this gate must not read as a version.
    if len(token) < 3 or not token.startswith("go") or not "0" <= token[2] <= "9":
        return False
    parts = token[2:].split(".")[:2]

    def _leading(component: str) -> str:
        match = _LEADING_DIGITS.match(component)
        assert match is not None  # [0-9]* matches even the empty string
        return match.group()

    def _version_key(digits: str) -> tuple[int, str]:
        # ``int()`` on a >4300-digit run raises ValueError (the
        # int-string conversion limit), so a wrapped/shim toolchain
        # printing ``go1.<5000 digits>`` crashed this gate instead of
        # deciding.  Comparing ``(len(stripped), stripped)`` gives
        # exact numeric order for digit runs of any length without
        # converting -- the same shaping ``test_changelog`` uses for
        # release versions.  A flat ``10**6`` cap collided a
        # legitimate ``1000000`` with every larger component: harmless
        # against the fixed ``(1, 27)`` threshold today, but it
        # encoded truncation where exact comparison costs the same.
        stripped = digits.lstrip("0") or "0"
        return (len(stripped), stripped)

    major_digits = _leading(parts[0])
    if not major_digits:
        return False
    minor_digits = _leading(parts[1]) if len(parts) > 1 else ""
    if len(parts) > 1 and not minor_digits:
        # A dot with no ASCII digit after it (``go1.`` or a non-ASCII
        # minor): undecided like an empty major, not minor 0.  Reading
        # it as 0 made ``go1.<non-ASCII 27>`` too old and skipped a
        # new-enough toolchain.  A bare major (no dot) still decides
        # as minor 0 above.
        return False
    major = _version_key(major_digits)
    minor = _version_key(minor_digits) if minor_digits else (1, "0")
    return (major, minor) < ((1, "1"), (2, "27"))


def test_go_version_gate_reads_bare_major_and_components() -> None:
    # Bare majors decide as minor 0: go1 (1.0) is too old, go2 is not.
    # The pre-fix gate required len(token) > 3 and two components, so
    # ``go version go1 linux/amd64`` left token empty, skipped the
    # verdict, and failed hard inside ``go test`` instead of skipping.
    assert _go_version_too_old("go1") is True
    assert _go_version_too_old("go2") is False
    assert _go_version_too_old("go0") is True
    # Ordinary dotted forms, integer (not lexical) component compare.
    assert _go_version_too_old("go1.26") is True
    assert _go_version_too_old("go1.27") is False
    assert _go_version_too_old("go1.9") is True
    assert _go_version_too_old("go1.27.0") is False
    assert _go_version_too_old("go10.0") is False
    assert _go_version_too_old("go1.26rc1") is True
    assert _go_version_too_old("go1.27rc1") is False
    assert _go_version_too_old("go0.9") is True
    # Non-version fields decide nothing.
    assert _go_version_too_old("") is False
    assert _go_version_too_old("go") is False
    assert _go_version_too_old("devel") is False
    assert _go_version_too_old("linux/amd64") is False
    # Non-ASCII digits decide nothing either: ``isdigit`` accepted
    # Arabic-Indic/superscript digits, whose ASCII leading run is
    # empty, so ``go1.<Arabic 27>`` read as minor 0 (too old) and
    # skipped a new-enough toolchain instead of letting ``go test``
    # answer.  Real ``go version`` output is ASCII.
    assert _go_version_too_old("go1.\u0662\u0667") is False
    assert _go_version_too_old("go\u0661.27") is False
    assert _go_version_too_old("go\u00b2.27") is False
    assert _go_version_too_old("go1.\u00b27") is False
    # Past the old six-digit cap the verdict stays exact, never
    # truncated: a seven-digit minor is newer than 27 however large,
    # and a seven-digit major dwarfs 1.  A >4300-digit run decides
    # without ``int()`` (the conversion limit crashed the gate).
    assert _go_version_too_old("go1.1000000") is False
    assert _go_version_too_old("go1.1000001") is False
    assert _go_version_too_old("go1000001.0") is False
    assert _go_version_too_old("go0.1000001") is True
    assert _go_version_too_old("go1." + "9" * 5000) is False
    assert _go_version_too_old("go" + "9" * 5000 + ".0") is False
    # Token selection in the warm-engine test must use the same ASCII
    # gate: ``isdigit`` picked ``go².27`` out of
    # ``go version go².27 go1.26 ...``, decided undecided, and ran
    # ``go test`` against the old toolchain instead of skipping.
    parts = ["go", "version", "go\u00b2.27", "go1.26", "linux/amd64"]
    token = next(
        (
            part
            for part in parts
            if len(part) >= 3 and part.startswith("go") and "0" <= part[2] <= "9"
        ),
        "",
    )
    assert _go_version_too_old(token) is True


def _file_sha256(path: str | Path) -> str:
    """Streamed SHA-256 hex digest of one file.

    ``verify_runtime`` hashes in 1 MiB chunks (see its ``MAX_BYTES`` budget);
    these tests pin its contract, so manifest building must pay the same
    streaming cost rather than loading a whole file — the 34 MB interpreter
    binary is the largest fixture — per ``read_bytes()``.
    """
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def test_runtime_file_change_and_unknown_module_refuse(tmp_path: Path) -> None:
    module = tmp_path / "module.py"
    module.write_text("value = 1\n", encoding="utf-8")
    executable = _EXECUTABLE
    files = [executable, str(module.resolve())]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({p: _file_sha256(p) for p in files}))
    digest = _file_sha256(manifest)
    with patch.dict(sys.modules, {"fixture": SimpleNamespace(__file__=str(module))}, clear=True):
        verify_runtime(str(manifest), digest)
        module.write_text("value = 2\n", encoding="utf-8")
        with pytest.raises(ValueError, match="runtime file mismatch"):
            verify_runtime(str(manifest), digest)
        with pytest.raises(ValueError, match="manifest mismatch"):
            verify_runtime(str(manifest), "0" * 64)


def test_real_warm_engine_with_runtime_manifest(tmp_path, monkeypatch) -> None:
    import threading
    import urllib.request

    from sqlmodel import Session, SQLModel, create_engine

    import resembl.models  # noqa: F401
    from resembl import server
    from resembl.pinned_snapshot import index_digest

    database = tmp_path / "runtime.db"
    monkeypatch.setenv("RESEMBL_CACHE_DIR", str(tmp_path / "cache"))
    engine = create_engine(f"sqlite:///{database}")
    SQLModel.metadata.create_all(engine)
    httpd = server.serve(f"sqlite:///{database}", port=0)
    # poll_interval=0.01: shutdown() blocks until the serve loop notices
    # (default poll is 0.5s), so the default left ~0.5s of pure wait per
    # run here; every other scoped serve_forever thread already passes it.
    thread = threading.Thread(
        target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        url = f"http://127.0.0.1:{httpd.server_address[1]}"
        warm = urllib.request.Request(
            url + "/find", data=b'{"query":"ret"}', headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(warm, timeout=10) as response:
            assert response.status == 200
        with Session(httpd.engine) as session:
            index = index_digest(session.connection())
        import importlib.util

        paths = {_EXECUTABLE}
        for mod in tuple(sys.modules.values()):
            name = getattr(mod, "__file__", None)
            if isinstance(name, str):
                if name.endswith(".pyc"):
                    try:
                        name = importlib.util.source_from_cache(name)
                    except ValueError:
                        pass
                paths.add(str(Path(name).resolve()))
        manifest = tmp_path / "runtime.json"
        manifest.write_text(json.dumps({p: _file_sha256(p) for p in paths}))
        pin = _file_sha256(manifest)
        monkeypatch.setenv("RESEMBL_RUNTIME_MANIFEST", str(manifest))
        body = {
            "query": "ret",
            "index_sha256": index,
            "artifact_sha256": pin,
            "generation": httpd.runtime_generation,
        }
        request = urllib.request.Request(
            url + "/find-pinned",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.load(response)
        assert result["artifact_sha256"] == pin and result["index_sha256"] == index
        go = shutil.which("go")
        if go is None:
            print(
                "note: the Go half of this test was skipped (no go on PATH);"
                " the Python half above passed."
            )
            pytest.skip("Python half passed; the Go half needs a go toolchain")
        # An older toolchain fails the same way `make service-test-one` once
        # did (run 47747571538): `go test` refuses go.mod's `go 1.27`, so a
        # present-but-old go turns this into a failure on an otherwise
        # correct setup instead of naming what is missing.  Skip with the
        # found version, as the Makefile's GO_CHECK does.
        version = subprocess.run(
            [go, "version"], capture_output=True, text=True, check=False, timeout=30
        )
        found = version.stdout.strip()
        parts = found.split()
        # Any ``go<major>.<minor>`` token, not only ``go1.``: a ``go2.0``
        # toolchain carries no ``go1.`` token, so the old prefix search
        # left ``token`` empty and let the tuple compare below pass on
        # ``[""]`` by luck.  Compare ``(major, minor)`` as integers so
        # ``go1.9`` reads older than ``go1.27`` (a lexical compare would
        # invert them) and ``go10.0`` reads newer than ``go1.27``.
        # ASCII digit only, as ``_go_version_too_old`` requires:
        # ``isdigit`` also accepts non-ASCII digits (superscripts,
        # Arabic-Indic), so a shim printing ``go².27`` before the real
        # ``go1.26`` token won the search, decided undecided (``False``),
        # and turned a clean skip into a hard ``go test`` failure.
        token = next(
            (
                part
                for part in parts
                if len(part) >= 3 and part.startswith("go") and "0" <= part[2] <= "9"
            ),
            "",
        )
        too_old = _go_version_too_old(token)
        if too_old:
            print(
                f"note: the Go half of this test was skipped (found {found!r},"
                " need go >= 1.27; see service/go.mod); the Python half passed."
            )
            pytest.skip(f"Python half passed; the Go half needs Go 1.27+ (found {token})")
        env = os.environ.copy()
        env.update(
            GOTOOLCHAIN="local",
            GOFLAGS="-mod=readonly",
            # Shipped ISA level, as the Makefile's GO_ISA and CI pin it: a
            # contributor shell exporting GOAMD64=v3 or a non-empty
            # GOEXPERIMENT otherwise runs this direct `go test` at a level
            # that never ships (and an unknown experiment fails it outright
            # on an otherwise correct setup).
            GOAMD64="v1",
            GOARM64="v8.0",
            GOEXPERIMENT="",
            # Pin GOFIPS140 off: a non-empty env value overrides a
            # GOENV-file FIPS module too (verified go1.27.4, unlike
            # empty GOEXPERIMENT= below), so no exported or GOENV-file
            # value builds the FIPS module in this subprocess.
            GOFIPS140="off",
            RESEMBL_TEST_ENGINE_URL=url,
            RESEMBL_TEST_INDEX=index,
            RESEMBL_TEST_ARTIFACT=pin,
            RESEMBL_TEST_GENERATION=httpd.runtime_generation,
        )
        # Effective GOEXPERIMENT still escapes the empty pin above: an
        # empty GOEXPERIMENT= env prefix does not override a GOENV-file
        # value (verified go1.27.4, the Makefile's GO_EFFECTIVE_CHECK
        # finding), so a contributor with `go env -w GOEXPERIMENT=simd`
        # ran these two real-engine tests on different codegen while the
        # attestation named the shipped pin. Read the effective value
        # back through `go env` in this same env (GOENV file included)
        # and skip the Go half -- visibly, like the too-old skip above --
        # rather than passing it on code that never ships. GOFIPS140
        # needs no read-back: the off pin above overrides the GOENV
        # file, and off records no FIPS build (buildinfo refuses any
        # recorded value).
        _eff_exp = subprocess.run(
            [go, "-C", "service", "env", "GOEXPERIMENT"],
            capture_output=True,
            text=True,
            check=False,
            env=env,
            timeout=30,
        )
        _exp = _eff_exp.stdout.strip()
        if _eff_exp.returncode == 0 and _exp != "":
            print(
                f"note: the Go half of this test was skipped (effective GOEXPERIMENT={_exp!r} "
                "is set beyond the shipped empty pin; clear it with "
                "'go env -u GOEXPERIMENT'); the Python half passed."
            )
            pytest.skip(
                f"Python half passed; the Go half needs no effective GOEXPERIMENT "
                f"(found GOEXPERIMENT={_exp})"
            )
        # The warm engine is live for this whole block, so both real-engine
        # Go tests must RUN here: a `-run` pattern is a regexp, and a
        # renamed, deleted or env-skipped test makes `go test` exit 0
        # ("no tests to run" / "--- SKIP") -- the Python half above would
        # then pass having exercised no Go adapter at all. Capture the
        # verbose output and require exactly one --- PASS line per named
        # test, no SKIP, or the run is a vacuous pass. Both tests run in
        # one invocation against the one warm engine; neither takes the
        # other as a precondition.
        go_tests = ("TestActualWarmEngine", "TestRealPinnedEngineWithAuthorityBoundary")
        pattern = "^(" + "|".join(go_tests) + ")$"
        result = subprocess.run(
            ["go", "-C", "service", "test", "-v", "-run", pattern, "-count=1"],
            capture_output=True,
            text=True,
            check=False,
            env=env,
            timeout=60,
        )
        output = result.stdout + result.stderr
        assert result.returncode == 0, f"go test failed (exit {result.returncode}):\n{output}"
        lines = output.splitlines()
        for name in go_tests:
            passed = [line for line in lines if line.startswith(f"--- PASS: {name}")]
            skipped = [line for line in lines if line.startswith(f"--- SKIP: {name}")]
            assert len(passed) == 1 and not skipped, (
                f"go test must pass {name} exactly once and never skip it "
                f"here (warm engine is configured):\n{output}"
            )
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)
        assert not thread.is_alive(), "serve_forever thread did not exit after shutdown"
        engine.dispose()


def _manifest(tmp_path: Path, document: object) -> tuple[str, str]:
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(document))
    return str(path), _file_sha256(path)


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ({}, "invalid runtime manifest"),
        ([], "invalid runtime manifest"),
        ({"/not/the/executable": "0" * 64}, "unverified runtime module"),
    ],
)
def test_manifest_must_cover_the_runtime(tmp_path: Path, document: object, message: str) -> None:
    path, digest = _manifest(tmp_path, document)
    with patch.dict(sys.modules, {}, clear=True):
        with pytest.raises(ValueError, match=message):
            verify_runtime(path, digest)


def test_manifest_digest_must_be_a_sha256_string(tmp_path: Path) -> None:
    executable = _EXECUTABLE
    path, digest = _manifest(tmp_path, {executable: "short"})
    with patch.dict(sys.modules, {}, clear=True):
        with pytest.raises(ValueError, match="invalid runtime digest"):
            verify_runtime(path, digest)


def test_oversized_manifest_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "big.json"
    path.write_bytes(b" " * (_MAX_MANIFEST_BYTES + 1))
    with pytest.raises(ValueError, match="manifest mismatch"):
        verify_runtime(str(path), _file_sha256(path))


def test_manifest_read_stops_at_its_byte_limit(tmp_path: Path) -> None:
    """A refused oversized manifest must not first be loaded whole into memory."""
    path = tmp_path / "oversized.json"
    limit = _MAX_MANIFEST_BYTES
    with path.open("wb") as output:
        output.seek(3 * limit - 1)
        output.write(b" ")
    transferred = 0
    with path.open("rb") as source:
        real_read = source.read

        def counted_read(size: int = -1) -> bytes:
            nonlocal transferred
            data = real_read(size)
            transferred += len(data)
            return data

        with (
            patch.object(Path, "open", return_value=source),
            patch.object(source, "read", side_effect=counted_read),
            pytest.raises(ValueError, match="manifest mismatch"),
        ):
            verify_runtime(str(path), "0" * 64)
    assert transferred == limit + 1


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"{not json", "invalid runtime manifest"),
        (b"[" * 200000 + b"]" * 200000, "invalid runtime manifest"),
        (b"", "invalid runtime manifest"),
        (b"null", "invalid runtime manifest"),
        (b'"just a string"', "invalid runtime manifest"),
    ],
)
def test_malformed_manifest_is_a_value_error(tmp_path: Path, raw: bytes, message: str) -> None:
    """Every malformed manifest is a ``ValueError``, never a second type.

    A deeply nested document recurses in the JSON decoder and raises
    ``RecursionError``, which is not a ``ValueError``; the handler
    answers ``ValueError`` as the pinned-query refusal and any other
    type as a ``503`` with internal error text in the log.
    """
    path = tmp_path / "manifest.json"
    path.write_bytes(raw)
    with pytest.raises(ValueError, match=message):
        verify_runtime(str(path), _file_sha256(path))


@pytest.mark.parametrize("missing", [True, False])
def test_unreadable_manifest_is_a_value_error(tmp_path: Path, missing: bool) -> None:
    """A missing or directory manifest path is a ``ValueError``.

    ``Path.read_bytes`` raises ``FileNotFoundError`` /
    ``IsADirectoryError`` (both ``OSError``) there; the handler's
    ``ValueError``-only contract needs them wrapped.
    """
    target = tmp_path / "missing.json" if missing else tmp_path
    with pytest.raises(ValueError, match="runtime manifest unreadable"):
        verify_runtime(str(target), "0" * 64)


def test_verification_byte_limit(tmp_path: Path, monkeypatch) -> None:
    executable = _EXECUTABLE
    # MAX_BYTES=1 trips on size before any hashing, so the digest value
    # is never compared; a placeholder avoids hashing the interpreter.
    path, digest = _manifest(tmp_path, {executable: "0" * 64})
    monkeypatch.setattr("resembl.runtime_attestation.MAX_BYTES", 1)
    with patch.dict(sys.modules, {}, clear=True):
        with pytest.raises(ValueError, match="runtime verification limit"):
            verify_runtime(path, digest)
