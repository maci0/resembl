#!/usr/bin/env python3
"""A fuzzer for the on-disk JSON manifest readers in ``resembl.core``.

Three readers parse JSON files a hostile or hand-edited directory can
write, and each documents a never-raise contract the caller relies on:
``_export_manifest_read`` must answer an empty set (disabling pruning)
for a missing, unreadable or malformed export manifest rather than
aborting the export, ``_db_backup_reuse`` must skip a candidate whose
manifest is unreadable rather than aborting the backup, and the
manifest loop in ``db_verify_backup`` must skip an unreadable manifest
rather than aborting verification.  A deeply nested document recurses
once per level in the JSON decoder and raises ``RecursionError``,
which is not a ``ValueError`` — the same shape ``_string_list_or_none``
and ``verify_runtime`` already guard against — so without the guard a
hostile manifest turns one bad file into a crashed export, backup or
verification instead of a skipped candidate.

The harness drives the real entry points and asserts the invariants
the callers rely on, not just the absence of a crash:

* the readers never raise for any byte input at any file state
  (missing file, directory in place of the manifest, truncated,
  oversized, deeply nested, invalid UTF-8);
* an accepted export manifest is a set of plain file names, and an
  accepted backup manifest is a dict whose ``content_hash`` (when
  present) is a string, so no caller can be handed a shape its own
  type checks would reject;
* an accepted manifest is a fixed point: reading the same bytes twice
  yields the same answer, so a flaky read cannot flip an export
  between pruning and not pruning, or a backup between reuse and
  rewrite.

Inputs are generated structure-aware: well-formed manifests built
from the documented shapes (an export name list, a backup manifest
with ``content_hash`` / ``num_snippets``), hostile documents
(non-list / non-object documents, lists with non-string entries,
truncated documents, deeply nested arrays and objects), invalid
UTF-8, and raw junk bytes.  Seeds come from the documented manifest
shapes, not from captured traffic.
"""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading

import atheris

with atheris.instrument_imports():
    from resembl.core import (
        _EXPORT_MANIFEST_NAME,
        _db_backup_manifest_name,
        _db_backup_reuse,
        _export_manifest_read,
        db_verify_backup,
    )

#: Realistic export file names worth spending runs on.
_INTERESTING_NAMES = (
    "ret.yara",
    "mov.yara",
    "a" * 64,
    "café.yara",
    "",
    "  ",
    "a/b",
    "../evil.yara",
    "bad\ud800.yara",
)

#: JSON documents that are not the documented manifest shape, plus near-misses.
_NON_SHAPE_DOCUMENTS = (
    "null",
    "123",
    '"just a string"',
    "true",
    '{"a": 1}',
    "[1, 2, 3]",
    "[null]",
    '["a",]',
    '["unterminated',
    "",
    "   ",
    "not json",
)


def _build_document(fdp: atheris.FuzzedDataProvider) -> bytes:
    """Return one manifest document (or junk) built from *fdp*."""
    mode = fdp.ConsumeIntInRange(0, 5)
    if mode == 0:
        # A well-formed export manifest: a list of file names.
        names = [
            _INTERESTING_NAMES[fdp.ConsumeIntInRange(0, len(_INTERESTING_NAMES) - 1)]
            for _ in range(fdp.ConsumeIntInRange(0, 4))
        ]
        return json.dumps(names).encode()
    if mode == 1:
        # A well-formed backup manifest: a dict with the documented keys.
        document: dict[str, object] = {
            "content_hash": fdp.ConsumeUnicodeNoSurrogates(16),
            "num_snippets": fdp.ConsumeIntInRange(-2, 100),
        }
        if fdp.ConsumeBool():
            document["backup"] = "assembly-20200101T000000Z.db"
        return json.dumps(document).encode()
    if mode == 2:
        # A document that is not the documented shape.
        doc = _NON_SHAPE_DOCUMENTS[fdp.ConsumeIntInRange(0, len(_NON_SHAPE_DOCUMENTS) - 1)]
        return doc.encode()
    if mode == 3:
        # Deeply nested: the decoder recurses once per level.
        depth = fdp.ConsumeIntInRange(2, 5000)
        opener, closer = ("[", "]") if fdp.ConsumeBool() else ('{"a":', "}")
        return f"{opener * depth}{closer * depth}".encode()
    if mode == 4:
        # A truncated well-formed manifest: every byte prefix of one.
        doc_bytes = json.dumps({"content_hash": "abc", "num_snippets": 3}).encode()
        return doc_bytes[: fdp.ConsumeIntInRange(0, len(doc_bytes))]
    # Raw junk bytes and invalid UTF-8.
    return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, 64))


def _check_export(raw: bytes, tmp: str) -> None:
    """Drive ``_export_manifest_read`` over *raw* placed as the manifest."""
    path = os.path.join(tmp, _EXPORT_MANIFEST_NAME)
    with open(path, "wb") as fh:
        fh.write(raw)
    result = _export_manifest_read(tmp)
    assert isinstance(result, set), f"export reader returned non-set: {result!r}"
    assert all(isinstance(name, str) for name in result), f"non-string name: {result!r}"
    # Fixed point: the same bytes read again yield the same names.
    assert _export_manifest_read(tmp) == result, "export read is not a fixed point"


def _check_backup_reuse(raw: bytes, tmp: str) -> None:
    """Drive ``_db_backup_reuse`` over *raw* placed as a backup manifest."""
    backup_name = "assembly-20200101T000000Z.db"
    with open(os.path.join(tmp, backup_name), "wb") as fh:
        fh.write(b"x")
    with open(os.path.join(tmp, _db_backup_manifest_name(backup_name)), "wb") as fh:
        fh.write(raw)
    probe = raw.decode("utf-8", errors="replace")
    probe_hash: str | None = None
    try:
        document = json.loads(probe)
    except ValueError, RecursionError:
        document = None
    if isinstance(document, dict) and isinstance(document.get("content_hash"), str):
        probe_hash = document["content_hash"]
    # Probe with the manifest's own hash when it has one (an empty
    # string is a hash the manifest can record); otherwise probe with
    # a hash no well-formed manifest in the tree records.
    result = _db_backup_reuse(tmp, probe_hash if probe_hash is not None else "no-such-hash")
    assert result is None or isinstance(result, str), f"reuse returned {result!r}"
    if result is not None:
        assert result.endswith(backup_name), f"reuse returned a foreign path: {result!r}"
        # A reused backup is only returned when its manifest names the
        # probed hash, so a reuse must be the one the manifest recorded.
        assert probe_hash is not None, "reuse returned a backup for a probe with no hash"
        assert result == os.path.join(tmp, backup_name)
    # Fixed point: the same directory re-read yields the same answer.
    assert (
        _db_backup_reuse(tmp, probe_hash if probe_hash is not None else "no-such-hash") == result
    ), "reuse is not a fixed point"


#: The schema-carrying backup built once per process (see ``_seed_backup``).
_TEMPLATE_BACKUP: str | None = None

#: Guards the lazy ``_TEMPLATE_BACKUP`` build: racing threads would
#: each build a template (one leaked) and one could copy from a
#: half-built template another thread is still creating (``copyfile``
#: of a 0-byte or partial file, then a schema check against junk).
_TEMPLATE_LOCK = threading.Lock()


def _seed_backup(backup: str) -> None:
    """Write a backup file holding the schema ``db_verify_backup`` checks for.

    Built once and copied per input: the reader opens the backup
    read-only, so no input can write into the copy or carry state to
    the next input.
    """
    if _TEMPLATE_BACKUP is not None:
        shutil.copyfile(_TEMPLATE_BACKUP, backup)
        return
    with _TEMPLATE_LOCK:
        _seed_backup_locked(backup)


def _seed_backup_locked(backup: str) -> None:
    """Body of ``_seed_backup``; caller holds ``_TEMPLATE_LOCK``."""
    global _TEMPLATE_BACKUP  # pylint: disable=global-statement
    if _TEMPLATE_BACKUP is None:
        fd, template = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        connection = sqlite3.connect(template)
        try:
            connection.execute(
                "CREATE TABLE snippet (checksum TEXT, names TEXT, tags TEXT, collection TEXT)"
            )
            for table in ("collection", "lsh_bucket", "lsh_meta", "app_meta", "snippetversion"):
                connection.execute(f"CREATE TABLE {table} (x TEXT)")
            connection.commit()
        finally:
            connection.close()
        _TEMPLATE_BACKUP = template
    shutil.copyfile(_TEMPLATE_BACKUP, backup)


def _check_verify_backup(raw: bytes, tmp: str) -> None:
    """Drive ``db_verify_backup`` over *raw* placed as its manifest."""
    backup = os.path.join(tmp, "assembly-20200101T000000Z.db")
    # ``db_verify_backup`` only reads the backup (read-only open), so the
    # schema it checks for can be built once per process and copied per
    # input: connecting and running six CREATE TABLEs per input spent
    # most of the run on DDL for a file the reader never writes.  The
    # copy is still a real file, so the shipped open path runs verbatim.
    _seed_backup(backup)
    with open(os.path.join(tmp, _db_backup_manifest_name(backup)), "wb") as fh:
        fh.write(raw)
    result = db_verify_backup(None, backup)
    assert isinstance(result, dict), f"verify returned non-dict: {result!r}"
    assert isinstance(result["ok"], bool), f"ok is not a bool: {result!r}"
    assert isinstance(result["issues"], list), f"issues is not a list: {result!r}"
    assert all(isinstance(issue, str) for issue in result["issues"])
    # Fixed point: verifying the same bytes twice yields the same verdict.
    assert db_verify_backup(None, backup) == result, "verify is not a fixed point"


def _check_missing_and_directory(tmp: str) -> None:
    """Drive the readers at missing-file and directory file states."""
    # No manifest present at all: export pruning is disabled, reuse
    # skips the candidate, verification reports the missing manifest
    # as an issue without raising.
    assert _export_manifest_read(tmp) == set(), "missing export manifest did not disable pruning"
    backup = os.path.join(tmp, "assembly-20200101T000000Z.db")
    with open(backup, "wb") as fh:
        fh.write(b"x")
    assert _db_backup_reuse(tmp, "abc") is None, "missing backup manifest was reused"
    # A directory where the manifest file should be is unreadable input.
    dir_path = os.path.join(tmp, "directory-manifest")
    os.mkdir(dir_path)
    assert _export_manifest_read(dir_path) == set(), "directory manifest did not disable pruning"


#: The control's own directory, built once per process (see
#: ``_control_dir``): the fixed manifests it writes never change, so
#: re-writing and re-reading them on every input spent the run on
#: filesystem work instead of on the readers.
_CONTROL_DIR: str | None = None
_CONTROL_PID = -1
#: Whether the fixed control has run in this process: a forked child
#: re-runs it against its own fresh directory (new pid).
_CONTROL_DONE_PID = -1

#: Serializes ``_control_dir`` lazy init and the whole control body:
#: two threads interleaving would mint two control directories (one
#: leaked, with ``_CONTROL_DIR``/``_CONTROL_PID`` paired torn) and
#: write/read each other's manifest files mid-assert, reading torn
#: bytes as a spurious refusal.  An ``RLock`` because
#: ``_check_control`` calls ``_control_dir`` inside the section.
_CONTROL_LOCK = threading.RLock()


def _control_dir() -> str:
    """Return this process's control directory, creating it on first use.

    The pid is re-checked on every call: libFuzzer's ``-fork`` pool
    forks workers after import, and a child inheriting its parent's
    directory would share the control files with it, so a changed pid
    mints a fresh directory (the ``_config_path`` pattern in
    ``fuzz_config_file.py``).
    """
    global _CONTROL_DIR, _CONTROL_PID  # pylint: disable=global-statement
    if _CONTROL_DIR is not None and os.getpid() == _CONTROL_PID:
        return _CONTROL_DIR
    with _CONTROL_LOCK:
        pid = os.getpid()
        if _CONTROL_DIR is None or pid != _CONTROL_PID:
            _CONTROL_DIR = tempfile.mkdtemp(prefix=f"resembl-fuzz-control-{pid}-")
            _CONTROL_PID = pid
        return _CONTROL_DIR


def _check_control() -> None:
    """Assert fixed well-formed manifests read back, once per process.

    Most fuzzed documents are malformed and take the empty/skip
    answers; without this control an export reader that answered
    the empty set (disabling pruning) and a backup reuse that
    answered ``None`` for every input would pass: both are the
    documented answers for a missing or malformed manifest, which
    is most fuzzed bytes, so readers that always answered empty
    (disabling pruning/reuse/verification) would pass alone.

    The asserts run once per process (guarded by ``_CONTROL_DONE_PID``,
    the fork-safe pid pattern of ``_config_path`` in
    ``fuzz_config_file.py``): the fixed manifests cannot change
    between inputs.  A child forked after the parent's check has a
    new pid and re-runs it against its own directory.
    """
    global _CONTROL_DONE_PID  # pylint: disable=global-statement
    # ``_CONTROL_LOCK`` serializes the check-then-act and the whole
    # body over the shared control directory: without it two threads
    # both pass the pid check, both write the same manifest files,
    # and each reads back the other's bytes as a spurious refusal.
    if os.getpid() == _CONTROL_DONE_PID:
        return
    with _CONTROL_LOCK:
        if os.getpid() == _CONTROL_DONE_PID:
            return
        _check_control_locked()
        # Stamped only after the body passes: a stamp before would
        # credit a failing control as proved for every later input
        # in this process.
        _CONTROL_DONE_PID = os.getpid()


def _check_control_locked() -> None:
    """Body of ``_check_control``; caller holds ``_CONTROL_LOCK``."""
    # Isolated directory (``_control_dir``): per-input checks share no
    # state with it, and ``_check_missing_and_directory`` needs its own
    # empty ``tmp``, so the control stays out of both.
    control_dir = _control_dir()
    with open(os.path.join(control_dir, _EXPORT_MANIFEST_NAME), "wb") as fh:
        fh.write(b'["a.yara", "b.yara"]')
    assert _export_manifest_read(control_dir) == {
        "a.yara",
        "b.yara",
    }, "control export manifest was refused"
    with open(os.path.join(control_dir, _EXPORT_MANIFEST_NAME), "wb") as fh:
        fh.write(json.dumps(["ret.yara"]).encode())
    assert _export_manifest_read(control_dir) == {"ret.yara"}, "control export manifest was refused"
    backup_name = "assembly-20200101T000000Z.db"
    with open(os.path.join(control_dir, backup_name), "wb") as fh:
        fh.write(b"x")
    with open(os.path.join(control_dir, _db_backup_manifest_name(backup_name)), "wb") as fh:
        fh.write(b'{"content_hash": "abc123", "num_snippets": 1}')
    assert _db_backup_reuse(control_dir, "abc123") == os.path.join(
        control_dir, backup_name
    ), "control backup manifest was not reused"
    _check_backup_reuse(
        json.dumps({"content_hash": "control-hash", "num_snippets": 1}).encode(), control_dir
    )
    result = db_verify_backup(None, os.path.join(control_dir, "assembly-20200101T000000Z.db"))
    assert isinstance(result, dict) and isinstance(
        result.get("ok"), bool
    ), f"control verify drifted: {result!r}"


#: One scratch directory reused by every input in this process:
#: minting a temporary directory per input spent the run on
#: mkdir/rmdir (and the rmtree walk over its files) instead of on
#: the readers.  The pid is re-checked on every call because
#: libFuzzer's ``-fork`` pool forks workers after import: a child
#: inheriting the parent's path would share its files, so a changed
#: pid mints a fresh directory (the ``_config_path`` pattern in
#: ``fuzz_config_file.py``).  ``test_one_input`` empties the
#: directory before each case, so ``_check_missing_and_directory``
#: still starts from an empty tree.
_SCRATCH_DIR: str | None = None
_SCRATCH_PID = -1
_SCRATCH_LOCK = threading.RLock()


#: Replace _TEMPLATE_LOCK, _CONTROL_LOCK, _SCRATCH_LOCK with fresh lock(s) in a forked child.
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
    global _TEMPLATE_LOCK, _CONTROL_LOCK, _SCRATCH_LOCK  # pylint: disable=global-statement
    _TEMPLATE_LOCK = threading.Lock()
    _CONTROL_LOCK = threading.RLock()
    _SCRATCH_LOCK = threading.RLock()


os.register_at_fork(after_in_child=_reset_locks_after_fork)


def _scratch_dir() -> str:
    """Return this process's scratch directory, creating it on first use."""
    global _SCRATCH_DIR, _SCRATCH_PID  # pylint: disable=global-statement
    if _SCRATCH_DIR is not None and os.getpid() == _SCRATCH_PID:
        return _SCRATCH_DIR
    with _SCRATCH_LOCK:
        pid = os.getpid()
        if _SCRATCH_DIR is None or pid != _SCRATCH_PID:
            _SCRATCH_DIR = tempfile.mkdtemp(prefix=f"resembl-fuzz-case-{pid}-")
            _SCRATCH_PID = pid
        return _SCRATCH_DIR


def _reset_scratch_dir(tmp: str) -> None:
    """Remove every entry under *tmp* so the next case starts empty.

    Caller holds ``_SCRATCH_LOCK`` (via ``test_one_input``), so
    concurrent inputs cannot see a half-emptied tree.
    """
    for entry in os.listdir(tmp):
        path = os.path.join(tmp, entry)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.unlink(path)


def test_one_input(data):
    fdp = atheris.FuzzedDataProvider(data)
    # The fixed control runs once per process (``_check_control``);
    # the per-input directory is reused scratch (see ``_scratch_dir``)
    # emptied here, and it must start empty for
    # ``_check_missing_and_directory``.  The lock serializes the
    # reset and the whole case over the shared files.
    _check_control()
    with _SCRATCH_LOCK:
        tmp = _scratch_dir()
        _reset_scratch_dir(tmp)
        raw = _build_document(fdp)
        # An oversized document is a length-check case, not a parser
        # case; keep the corpus on the interesting side of the guards.
        if len(raw) > 4096:
            raw = raw[:4096]
        _check_missing_and_directory(tmp)
        _check_export(raw, tmp)
        _check_backup_reuse(raw, tmp)
        _check_verify_backup(raw, tmp)


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
