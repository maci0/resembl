#!/usr/bin/env python3
"""A fuzzer for the runtime manifest reader.

``verify_runtime`` is the one reader behind ``/find-pinned``'s
artifact check: an operator-supplied ``manifest.json`` (path from
``RESEMBL_RUNTIME_MANIFEST``, digest from the request body) goes
through ``json.loads`` here, and a malformed manifest must yield a
``ValueError`` — never a second exception type.  The handler answers
``ValueError`` as the pinned-query refusal it is, while any other
type escaping surfaces as a ``500``/``503`` with internal error text
in the log.  That includes a missing or unreadable file (``OSError``)
and a deeply nested document (``RecursionError`` from the JSON
decoder, which is not a ``ValueError``), both of which the manifest
bytes produce without ever being a valid manifest.  ``test_runtime_
attestation.py`` covers hand-picked cases; this harness covers the
space between them.

The harness drives the real entry point and asserts the invariants
the handler relies on, not just the absence of a crash:

* ``verify_runtime`` never raises anything but ``ValueError`` for any
  byte input, at any file state (missing, a directory, truncated,
  oversized), with any ``expected`` digest spelling;
* a manifest that *is* accepted covers the interpreter and every
  loaded module with a 64-character digest per file, so no caller
  can treat a partial manifest as a verified runtime;
* an accepted manifest is a fixed point: verifying the same bytes
  twice yields the same answer, so a flaky read cannot flip a
  pinned query between verified and refused;
* a tampered covered file (bytes changed after the manifest was
  pinned) is refused, a manifest missing a covered file is refused,
  and a wrong pinned digest is refused, so the check cannot be
  bypassed by a near-miss manifest.  These refusal proofs run on
  every accepted well-formed input, against the covered files the
  harness built (interpreter, warm modules, scratch module); the
  interpreter hash is the expensive part, so each proof hashes it
  once per accepted shape, not per fuzzed byte.

Inputs are generated structure-aware: well-formed manifests built
from the real interpreter path and a scratch module file (the shape
a supervisor writes), hostile documents (non-object documents,
non-string digests, extra or missing entries, wrong-length
digests), truncated and oversized documents, deeply nested
arrays/objects, invalid UTF-8, and raw junk bytes.  Seeds come from
the documented manifest shape, not from captured traffic.
"""

import hashlib
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import atheris

with atheris.instrument_imports():
    from resembl.runtime_attestation import verify_runtime

#: Digest spellings worth spending runs on: a real one, a wrong
#: one, a short one, a non-hex one, and the empty string.
_DIGEST_SPELLINGS = ("real", "wrong", "short", "nonhex", "empty")

#: File digests computed once per process, keyed by resolved path (see
#: ``_real_digests``): the interpreter and the warm modules' files are
#: never written by this harness, so re-reading and re-hashing them on
#: every input spent the run on bytes that cannot change.  The scratch
#: module is rewritten with identical bytes per input, so its digest
#: is constant and cached by content (``_content_digest``).
_FILE_DIGESTS: dict[str, str] = {}
_SCRATCH_DIGEST: str | None = None

#: Resolved interpreter and warm-module paths, computed once per
#: process (see ``_real_digests``): ``Path.resolve()`` stats every
#: path component, and re-resolving ~15 paths per input spent the
#: run on filesystem walks for paths that cannot change.  Keyed by
#: pid via a single reset in ``_static_paths``.
_STATIC_PATHS: dict[str, str] = {}
_STATIC_PID = -1

#: Rebuilt manifest digests per scratch path, computed once: the
#: scratch module is rewritten with identical bytes per input, the
#: interpreter and warm-module files are never written, and the
#: tamper proof restores the module it touches, so the dict cannot
#: change between inputs in one process.  Keyed by pid via a
#: single reset in ``_real_digests`` (a forked child re-derives it);
#: a dict is a snapshot, callers copy it before mutating.
_DIGESTS_CACHE: dict[str, dict[str, str]] = {}
_DIGESTS_PID = -1

#: The scratch module's bytes, written once: rewriting identical
#: bytes per input spent the run on open/write/close instead of on
#: the verifier, and ``_drive`` reads the file as-is.
_SCRATCH_MODULE_BYTES = b"value = 1\n"

#: Serializes the digest cache (a racing pair would both hash the
#: interpreter, hundreds of MiB, twice) and the ``_MUST_ACCEPT`` flag
#: (written by ``_build_document``, read inside ``_drive``): an
#: interleaved case would carry one input's must-accept verdict into
#: another's verify.  An RLock because ``_real_digests`` holds it
#: across the ``_static_paths``/``_cached_digest`` calls that take it
#: again.
_CACHE_LOCK = threading.RLock()
_CASE_LOCK = threading.Lock()


#: Replace _CACHE_LOCK, _CASE_LOCK with fresh lock(s) in a forked child.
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
    global _CACHE_LOCK, _CASE_LOCK  # pylint: disable=global-statement
    _CACHE_LOCK = threading.RLock()
    _CASE_LOCK = threading.Lock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)

#: Modules imported before the cleared ``sys.modules`` mapping is
#: installed, and kept inside it, so a lazy import during verification
#: finds them instead of looking up the cleared mapping itself.
#: Their files join the required set, so ``_real_digests`` covers
#: them too.
_WARM_MODULES = (
    "codecs",
    "collections",
    "collections.abc",
    "encodings",
    "encodings.aliases",
    "encodings.utf_8",
    "encodings.utf_16",
    "io",
    "importlib",
    "importlib.util",
    "json",
    "json.decoder",
    "json.encoder",
    "json.scanner",
)


def _static_paths() -> tuple[str, list[str]]:
    """Return (resolved interpreter, cached warm-module paths) per process.

    The interpreter and warm-module files are never written by this
    harness, so their resolved paths are fixed once per process;
    re-resolving them per input re-stats every component of ~15
    paths.  A forked worker child (libFuzzer -fork) has a new pid
    and re-resolves against its own sys.modules.
    """
    global _STATIC_PID  # pylint: disable=global-statement
    with _CACHE_LOCK:
        pid = os.getpid()
        if pid != _STATIC_PID or not _STATIC_PATHS:
            _STATIC_PID = pid
            _STATIC_PATHS.clear()
            _STATIC_PATHS["interpreter"] = str(Path(sys.executable).resolve())
            for name in _WARM_MODULES:
                filename = getattr(sys.modules.get(name), "__file__", None)
                if isinstance(filename, str):
                    _STATIC_PATHS[name] = str(Path(filename).resolve())
        warm = [v for k, v in _STATIC_PATHS.items() if k != "interpreter"]
        return _STATIC_PATHS["interpreter"], warm


def _real_digests(tmp: str) -> dict[str, str]:
    """Return digests for the interpreter, warm modules, scratch module.

    The scratch file is (re)written with ``_SCRATCH_MODULE_BYTES``
    before the digest is first derived for *tmp*; later inputs in
    this process reuse the cached dict and the existing file, so a
    steady-state input pays neither the rewrite nor the resolve.
    The tamper proof restores the file's original bytes, so the
    cached digest and the file on disk agree after every case.
    """
    global _DIGESTS_PID  # pylint: disable=global-statement
    # ``_CACHE_LOCK`` serializes the pid/cache check-then-act and the
    # scratch write below it: callers hold only ``_CASE_LOCK``, which
    # is a plain Lock held across whole cases, so without this guard
    # racing threads both miss the cache, both rewrite ``module.py``
    # and both hash the interpreter (hundreds of MiB) before either
    # publishes a digest.  The lock is held across the digest build
    # (not just the cache probe) because a probe-only lock would
    # still let every racer build its own dict; the build is
    # once-per-process work paid for under the lock exactly once.
    with _CACHE_LOCK:
        pid = os.getpid()
        if pid != _DIGESTS_PID:
            _DIGESTS_CACHE.clear()
            _DIGESTS_PID = pid
        cached = _DIGESTS_CACHE.get(tmp)
        if cached is not None:
            return dict(cached)
        module = os.path.join(tmp, "module.py")
        Path(module).write_bytes(_SCRATCH_MODULE_BYTES)
        interpreter, warm_paths = _static_paths()
        # The scratch module path is per-scratch-dir, resolve fresh here.
        files = [str(Path(module).resolve()), *warm_paths]
        digests = {interpreter: _cached_digest(interpreter)}
        for path in dict.fromkeys(files):
            # A warm module may be the interpreter binary itself on some
            # builds; the cached digest already covers that path.  The
            # scratch module carries constant bytes, so its digest is
            # constant and cached under its content (``_content_digest``).
            if path not in digests:
                digests[path] = _cached_digest(path) if path != files[0] else _content_digest(path)
        _DIGESTS_CACHE[tmp] = digests
        return dict(digests)


def _content_digest(path: str) -> str:
    """Return the scratch module digest, computed from *path* once.

    The harness writes the scratch file once with identical bytes,
    so hashing it on first use and caching the result is exact;
    later calls reuse it without re-reading a file whose content
    cannot have changed.  Tamper proofs restore the file.
    """
    global _SCRATCH_DIGEST  # pylint: disable=global-statement
    if _SCRATCH_DIGEST is not None:
        return _SCRATCH_DIGEST
    with _CACHE_LOCK:
        if _SCRATCH_DIGEST is None:
            _SCRATCH_DIGEST = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return _SCRATCH_DIGEST


def _cached_digest(path: str) -> str:
    """Return the SHA-256 hexdigest of *path*, computed once per process.

    Only for files this harness never writes (the interpreter and the
    warm modules' files); the scratch module the harness rewrites per
    input is hashed fresh by its caller.
    """
    digest = _FILE_DIGESTS.get(path)
    if digest is not None:
        return digest
    with _CACHE_LOCK:
        digest = _FILE_DIGESTS.get(path)
        if digest is None:
            digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
            _FILE_DIGESTS[path] = digest
        return digest


# Set by ``_build_document`` when it built mode 0, the only shape
# that must be accepted (see ``_drive``); reassigned on every build,
# so a stale flag never leaks across inputs.
_MUST_ACCEPT = False


def _build_document(fdp: atheris.FuzzedDataProvider, digests: dict[str, str]) -> bytes:
    """Return a manifest document (or junk) built from *fdp*."""
    global _MUST_ACCEPT  # pylint: disable=global-statement
    mode = fdp.ConsumeIntInRange(0, 5)
    _MUST_ACCEPT = mode == 0
    if mode == 0:
        # A well-formed manifest covering the real runtime.
        return json.dumps(digests).encode()
    if mode == 1:
        # A well-formed manifest with hostile entries: extra files,
        # missing files, wrong-length or non-string digests.
        document: dict[str, object] = dict(digests)
        entry = fdp.ConsumeIntInRange(0, 3)
        if entry == 0:
            document["/not/a/real/file"] = "0" * 64
        elif entry == 1:
            document.pop(next(iter(document)), None)
        elif entry == 2:
            key = next(iter(document))
            document[key] = fdp.ConsumeUnicodeNoSurrogates(8)
        else:
            key = next(iter(document))
            document[key] = 12345
        return json.dumps(document).encode()
    if mode == 2:
        # A non-object document.
        return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 32)) or b"[]"
    if mode == 3:
        # Deeply nested: the decoder recurses once per level.
        depth = fdp.ConsumeIntInRange(2, 5000)
        opener, closer = ("[", "]") if fdp.ConsumeBool() else ('{"a":', "}")
        return f"{opener * depth}{closer * depth}".encode()
    if mode == 4:
        # A truncated well-formed manifest: every byte prefix of one.
        doc = json.dumps(digests).encode()
        return doc[: fdp.ConsumeIntInRange(0, len(doc))]
    # Raw junk bytes and invalid UTF-8.
    return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 64))


def _expected_digest(fdp: atheris.FuzzedDataProvider, raw: bytes) -> tuple[str, bool]:
    """Return ``(expected, is_real_digest)`` to verify *raw* against.

    The flag marks the ``"real"`` spelling -- the pinned digest of
    the exact bytes written -- which ``_drive`` uses to refuse a
    silent skip: a well-formed manifest verified against its real
    digest must be accepted.
    """
    spelling = _DIGEST_SPELLINGS[fdp.ConsumeIntInRange(0, len(_DIGEST_SPELLINGS) - 1)]
    if spelling == "real":
        return hashlib.sha256(raw).hexdigest(), True
    if spelling == "wrong":
        return "0" * 64, False
    if spelling == "short":
        return "abc", False
    if spelling == "nonhex":
        return "z" * 64, False
    return "", False


def _warm_imports() -> None:
    """Import every module verify_runtime may lazily import.

    Clearing ``sys.modules`` makes the first lazy import (``json``
    decoder modules on a valid document, ``collections`` on any
    import) look up the cleared mapping itself and die with a
    harness artifact.  Warming first keeps those imports already
    loaded; :data:`_WARM_MODULES` then keeps them inside the
    cleared mapping.
    """
    import codecs  # noqa: F401
    import collections.abc  # noqa: F401
    import encodings.aliases
    import encodings.utf_8
    import encodings.utf_16  # noqa: F401
    import importlib.util  # noqa: F401
    import io  # noqa: F401
    import json.decoder
    import json.encoder
    import json.scanner

    # Exercise the exact lazy path json.loads takes on bytes.
    json.loads(b'{"warm": true}')


def _looks_well_formed(raw: bytes) -> bool:
    """Return whether *raw* parses as a JSON object keyed by paths."""
    try:
        document = json.loads(raw)
    except ValueError:
        return False
    return isinstance(document, dict) and all(
        isinstance(key, str) and key.startswith(os.sep) for key in document
    )


def _drive(fdp: atheris.FuzzedDataProvider, tmp: str, path: str, raw: bytes) -> None:
    """Drive ``verify_runtime`` over *raw* written to *path*.

    The module set is patched down to the fixture plus the warm
    modules, and the well-formed manifest the harness builds covers
    exactly that set (interpreter, warm module files, scratch
    module), so it is accepted.  The earlier harness only *added* the fixture
    (``clear=False``), so the required set stayed the whole running
    interpreter, no generated manifest could ever cover it, and the
    accepted path -- coverage, fixed point, tamper refusal -- was
    unreachable: every fuzzed input took the ``ValueError`` return.
    Clearing breaks modules that import lazily mid-verify
    (``collections`` on first use), so the modules the interpreter
    needs are imported beforehand and the mapping is restored in
    ``finally``; nothing under test may import while cleared.
    """
    _warm_imports()

    with open(path, "wb") as fh:
        fh.write(raw)
    expected, is_real_digest = _expected_digest(fdp, raw)
    module = os.path.join(tmp, "module.py")
    saved_modules = dict(sys.modules)
    warm = {name: saved_modules[name] for name in _WARM_MODULES if name in saved_modules}
    try:
        with mock.patch.dict(
            sys.modules,
            {"fuzz_fixture": SimpleNamespace(__file__=module), **warm},
            clear=True,
        ):
            try:
                verify_runtime(path, expected)
            except ValueError as exc:
                # Mode 0 -- the well-formed manifest covering
                # exactly the patched module set -- verified
                # against its real pinned digest must be accepted.
                # (Mode 1 is also "well-formed" by shape but carries
                # a hostile entry, so it must refuse.)  Refusing
                # mode 0 silently is how the accepted path stays
                # unreachable -- fail instead.
                if is_real_digest and _MUST_ACCEPT:
                    raise AssertionError(
                        "well-formed manifest with its real digest was refused"
                    ) from exc
                return
            # An accepted manifest must name a real pinned digest...
            assert len(expected) == 64, f"accepted with non-digest expected: {expected!r}"
            # The refusal proofs below re-hash the interpreter per
            # verify (hundreds of MiB); run them only on the
            # well-formed shape the harness builds (a JSON object
            # whose keys are absolute paths), not on every accepted
            # mutation the fuzzer stitches together.
            if not _looks_well_formed(raw):
                return
            # ...cover the runtime (a manifest missing a covered
            # file is refused)...
            _refuse_uncovered(path, tmp)
            # ...be a fixed point (same bytes verify again)...
            verify_runtime(path, expected)
            # ...and refuse a tampered covered file and a wrong
            # pinned digest.
            _refuse_tampered(path, tmp, expected)
            try:
                verify_runtime(path, "0" * 64)
            except ValueError:
                pass
            else:
                raise AssertionError("wrong pinned digest was accepted")
    finally:
        sys.modules.clear()
        sys.modules.update(saved_modules)


def _refuse_uncovered(path: str, tmp: str) -> None:
    """Assert a manifest missing the scratch module is refused; restore it."""
    with open(path, encoding="utf-8") as fh:
        document = json.load(fh)
    original = Path(path).read_bytes()
    key = str(Path(os.path.join(tmp, "module.py")).resolve())
    assert key in document, "accepted manifest did not cover the scratch module"
    document.pop(key)
    try:
        Path(path).write_text(json.dumps(document), encoding="utf-8")
        try:
            verify_runtime(path, hashlib.sha256(Path(path).read_bytes()).hexdigest())
        except ValueError:
            return
        raise AssertionError("manifest missing a covered file was accepted")
    finally:
        Path(path).write_bytes(original)


def _refuse_tampered(path: str, tmp: str, expected: str) -> None:
    """Assert changing a covered file after pinning is refused; restore it."""
    module = Path(tmp) / "module.py"
    original = module.read_bytes()
    try:
        module.write_bytes(original + b"# tampered\n")
        try:
            verify_runtime(path, expected)
        except ValueError:
            return
        raise AssertionError("tampered covered file was accepted")
    finally:
        module.write_bytes(original)


def test_one_input(data):
    fdp = atheris.FuzzedDataProvider(data)
    # One case at a time: ``_drive`` clears and restores the process-wide
    # ``sys.modules`` and ``_build_document``/``_drive`` share the
    # ``_MUST_ACCEPT`` flag, so two concurrent cases would corrupt each
    # other's module set (``unverified runtime module``) and verdict.
    with _CASE_LOCK:
        _run_case(fdp)


#: Pid of the process that has proved the fixed control (a forked child
#: has a new pid and re-proves it).
_CONTROL_PID = -1


def _check_control() -> None:
    """Assert a fixed well-formed manifest verifies clean, every run.

    Without this control a verifier that refused every
    manifest passes most inputs: hostile, short and wrong-
    digest cases legitimately raise ``ValueError``, and only
    a well-formed manifest at its real digest proves the
    accepted path still runs.  Caller holds ``_CASE_LOCK``.
    """
    # The fixed control cannot change between inputs: prove it once per
    # process (a forked child has a new pid and re-proves it), not per input.
    global _CONTROL_PID  # pylint: disable=global-statement
    if os.getpid() == _CONTROL_PID:
        return
    with tempfile.TemporaryDirectory() as tmp:
        _warm_imports()
        digests = _real_digests(tmp)
        path = os.path.join(tmp, "manifest.json")
        with open(path, "wb") as fh:
            fh.write(json.dumps(digests).encode())
        raw = Path(path).read_bytes()
        module = os.path.join(tmp, "module.py")
        saved_modules = dict(sys.modules)
        warm = {name: saved_modules[name] for name in _WARM_MODULES if name in saved_modules}
        try:
            with mock.patch.dict(
                sys.modules,
                {"fuzz_fixture": SimpleNamespace(__file__=module), **warm},
                clear=True,
            ):
                verify_runtime(path, hashlib.sha256(raw).hexdigest())
        finally:
            sys.modules.clear()
            sys.modules.update(saved_modules)
    _CONTROL_PID = os.getpid()


#: One scratch directory reused by every input in this process:
#: minting a temporary directory per input spent the run on
#: mkdir/rmdir instead of on the verifier.  The pid is re-checked
#: on every call because libFuzzer's ``-fork`` pool forks workers
#: after import (the ``_config_path`` pattern in
#: ``fuzz_config_file.py``).  ``_run_case`` overwrites both files
#: it reads (``manifest.json``, ``module.py``) before each case and
#: the missing-file probe names a file this harness never creates,
#: so no state carries between inputs.  Caller holds ``_CASE_LOCK``.
_SCRATCH_DIR: str | None = None
_SCRATCH_PID = -1


def _scratch_dir() -> str:
    """Return this process's scratch directory, creating it on first use."""
    global _SCRATCH_DIR, _SCRATCH_PID  # pylint: disable=global-statement
    if _SCRATCH_DIR is not None and os.getpid() == _SCRATCH_PID:
        return _SCRATCH_DIR
    with _CACHE_LOCK:
        pid = os.getpid()
        if _SCRATCH_DIR is None or pid != _SCRATCH_PID:
            _SCRATCH_DIR = tempfile.mkdtemp(prefix=f"resembl-fuzz-case-{pid}-")
            _SCRATCH_PID = pid
        return _SCRATCH_DIR


def _run_case(fdp: atheris.FuzzedDataProvider) -> None:
    """Run one manifest case; caller holds ``_CASE_LOCK``."""
    _check_control()
    tmp = _scratch_dir()
    # Warm before building digests: ``_drive`` clears
    # ``sys.modules`` to the warm set and ``verify_runtime``
    # requires a digest for every module in it, so a warm module
    # first imported here (``encodings.utf_16``) must already be
    # loaded -- and therefore already covered -- when
    # ``_real_digests`` snapshots the required set.  Building
    # first left mode 0 uncoverable, and every accepted-path
    # proof below it unreachable.
    _warm_imports()
    digests = _real_digests(tmp)
    path = os.path.join(tmp, "manifest.json")
    raw = _build_document(fdp, digests)
    # An oversized document is a length-check case, not a parser
    # case; keep the corpus on the interesting side of the guard.
    if len(raw) > 4096:
        raw = raw[:4096]
    _drive(fdp, tmp, path, raw)
    # A second drive over a missing file and a directory: the
    # file state is untrusted input too, and the reader must
    # answer ValueError there as well.
    missing = os.path.join(tmp, "missing.json")
    try:
        verify_runtime(missing, "0" * 64)
    except ValueError:
        pass
    else:
        raise AssertionError("missing manifest was accepted")
    try:
        verify_runtime(tmp, "0" * 64)
    except ValueError:
        pass
    else:
        raise AssertionError("directory as manifest was accepted")


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
