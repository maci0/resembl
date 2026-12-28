"""Tests for db_backup and db_verify_backup (durability / restore).

A backup is the only copy of the snippet corpus that survives instance
loss, a deleted ``assembly.db``, or a corrupted store.  These tests drive
the real entry points: a file-backed SQLite database is populated through
``snippet_add``, backed up through ``db_backup`` (the online backup API),
verified through ``db_verify_backup``, and then restored by pointing a new
engine at the backup file and reading it back through the normal query
path.  A backup whose manifest disagrees with its contents must fail
verification rather than pass on the strength of having been written.
"""

import json
import os
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

from sqlmodel import Session, SQLModel, create_engine

from resembl.core import db_backup, db_restore, db_verify_backup, snippet_add, snippet_name_add
from tests import require_value
from tests.test_collections_merge import BaseDBTest


class FileDBTest(BaseDBTest):
    """File-backed SQLite database, so backup has a real file to copy."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.db_path = os.path.join(self._tmpdir.name, "assembly.db")
        self.engine = create_engine(f"sqlite:///{self.db_path}")
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close()
        self.engine.dispose()
        self._tmpdir.cleanup()


class TestDbBackup(FileDBTest):
    """db_backup writes a restorable copy and records its manifest."""

    def test_backup_does_not_follow_symlink_at_predictable_temp_name(self):
        """A planted symlink at the old ``{stem}.{pid}.tmp`` name is not followed.

        ``db_backup`` used to build its manifest temp as
        ``{manifest}.{pid}.tmp`` and ``os.open(..., O_TRUNC)`` follows a
        symlink planted there, truncating the victim.  ``mkstemp``
        (O_EXCL, random suffix) must ignore the planted name.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        os.makedirs(backup_dir)
        victim = os.path.join(self._tmpdir.name, "victim.txt")
        with open(victim, "w", encoding="utf-8") as f:
            f.write("secret")
        # The old predictable manifest temp name is unknown until the
        # backup stem exists, so plant the victim at every plausible
        # pid-suffixed name the same directory could use.
        for pid in (os.getpid(),):
            for stem in ("assembly", "backup"):
                planted = os.path.join(backup_dir, f"{stem}.json.{pid}.tmp")
                if not os.path.exists(planted):
                    os.symlink(victim, planted)
        result = db_backup(self.session, backup_dir)
        self.assertTrue(os.path.isfile(result["backup"]))
        with open(victim, encoding="utf-8") as f:
            self.assertEqual(f.read(), "secret")

    def test_backup_is_restorable_and_verifies(self):
        """A backup opens as a database and holds the source's snippets."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        snippet_add(self.session, "bar", "xor ebx, ebx\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        self.assertEqual(result["num_snippets"], 2)
        self.assertTrue(os.path.isfile(result["backup"]))
        # The manifest is the contract a restore is verified against.
        manifest_name = os.path.splitext(os.path.basename(result["backup"]))[0] + ".json"
        with open(os.path.join(backup_dir, manifest_name), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["num_snippets"], 2)
        self.assertEqual(manifest["backup"], os.path.basename(result["backup"]))

        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check["issues"])
        self.assertEqual(check["num_snippets"], 2)

        # Restore: point a new engine at the backup file and read it back
        # through the normal query path.
        restored_engine = create_engine(f"sqlite:///{result['backup']}")
        try:
            with Session(restored_engine) as restored:
                from resembl.core import snippet_list

                names = sorted(
                    name for snippet in snippet_list(restored) for name in snippet.name_list
                )
        finally:
            restored_engine.dispose()
        self.assertEqual(names, ["bar", "foo"])

    def test_backup_file_permissions_are_private(self):
        """The backup file holding the full corpus is mode 0600 like its manifest."""
        if sys.platform == "win32":
            self.skipTest("POSIX file modes do not apply on Windows")
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        mode = stat.S_IMODE(os.stat(result["backup"]).st_mode)
        self.assertEqual(mode, 0o600)

    def test_backup_without_fchmod_succeeds(self):
        """Simulated Windows (no os.fchmod) must not abort the backup.

        ``os.fchmod`` is POSIX-only; an unguarded call raised AttributeError
        on the claimed windows-2025 CI leg.  Deleting the attribute
        reproduces that platform, and the backup must still publish.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        # Hide the name entirely, as on Windows, via ``mock.patch.dict``
        # (the TestFchmodPortability idiom below) rather than a bare
        # ``delattr`` restored by hand: patch restores the attribute
        # on the same thread that removed it, so a concurrent reader
        # (a backup/export in a worker thread) never observes the
        # module-global missing outside this test's body, and an
        # interruption inside ``db_backup`` cannot strand it deleted.
        with mock.patch.dict(os.__dict__, {"fchmod": None}):
            del os.__dict__["fchmod"]
            result = db_backup(self.session, backup_dir)
        self.assertTrue(os.path.isfile(result["backup"]))
        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check["issues"])

    def test_backup_includes_config_sidecar_and_verifies_it(self):
        """db_backup copies config.toml beside the backup; verify checks it.

        ``config.toml`` is the only tuned state outside the corpus; a
        backup that dropped it would restore an untuned database.  The
        sidecar must be byte-identical to the live config and its SHA-256
        recorded in the manifest.
        """
        import hashlib

        snippet_add(self.session, "foo", "mov eax, 1\nret")
        config_path = os.path.join(self._tmpdir.name, "config.toml")
        config_bytes = b"top_n = 7\nlsh_threshold = 0.8\n"
        with open(config_path, "wb") as f:
            f.write(config_bytes)
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        with mock.patch("resembl.core.config_path_get", return_value=config_path):
            result = db_backup(self.session, backup_dir)
        stem = os.path.splitext(os.path.basename(result["backup"]))[0]
        sidecar = os.path.join(backup_dir, f"{stem}.config.toml")
        self.assertTrue(os.path.isfile(sidecar))
        with open(sidecar, "rb") as f:
            self.assertEqual(f.read(), config_bytes)
        with open(os.path.join(backup_dir, f"{stem}.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["config_sha256"], hashlib.sha256(config_bytes).hexdigest())
        self.assertEqual(manifest["config"], f"{stem}.config.toml")
        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check["issues"])

    def test_backup_includes_runtime_manifest_sidecar_and_verifies_it(self):
        """db_backup copies RESEMBL_RUNTIME_MANIFEST beside the backup.

        It pins interpreter + module hashes for /find-pinned and cannot
        be regenerated without re-attesting the exact runtime.
        """
        import hashlib

        snippet_add(self.session, "foo", "mov eax, 1\nret")
        runtime_path = os.path.join(self._tmpdir.name, "runtime.json")
        runtime_bytes = b'{"python":"deadbeef"}\n'
        with open(runtime_path, "wb") as f:
            f.write(runtime_bytes)
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        with mock.patch.dict(os.environ, {"RESEMBL_RUNTIME_MANIFEST": runtime_path}):
            result = db_backup(self.session, backup_dir)
        stem = os.path.splitext(os.path.basename(result["backup"]))[0]
        sidecar = os.path.join(backup_dir, f"{stem}.runtime-manifest.json")
        self.assertTrue(os.path.isfile(sidecar))
        with open(sidecar, "rb") as f:
            self.assertEqual(f.read(), runtime_bytes)
        with open(os.path.join(backup_dir, f"{stem}.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["runtime_sha256"], hashlib.sha256(runtime_bytes).hexdigest())
        self.assertEqual(manifest["runtime_manifest"], f"{stem}.runtime-manifest.json")
        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check["issues"])

    def test_corrupted_runtime_sidecar_fails_verification(self):
        """A runtime sidecar that disagrees with its manifest must fail."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        runtime_path = os.path.join(self._tmpdir.name, "runtime.json")
        with open(runtime_path, "wb") as f:
            f.write(b'{"python":"deadbeef"}\n')
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        with mock.patch.dict(os.environ, {"RESEMBL_RUNTIME_MANIFEST": runtime_path}):
            result = db_backup(self.session, backup_dir)
        stem = os.path.splitext(os.path.basename(result["backup"]))[0]
        sidecar = os.path.join(backup_dir, f"{stem}.runtime-manifest.json")
        with open(sidecar, "wb") as f:
            f.write(b'{"python":"beefdead"}\n')
        check = db_verify_backup(self.session, result["backup"])
        self.assertFalse(check["ok"])
        self.assertTrue(any("runtime mismatch" in i for i in check["issues"]), check["issues"])

    def test_backup_without_runtime_manifest_records_absent(self):
        """No RESEMBL_RUNTIME_MANIFEST: manifest records null, verify passes."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        env = {k: v for k, v in os.environ.items() if k != "RESEMBL_RUNTIME_MANIFEST"}
        with mock.patch.dict(os.environ, env, clear=True):
            result = db_backup(self.session, backup_dir)
        stem = os.path.splitext(os.path.basename(result["backup"]))[0]
        self.assertFalse(os.path.exists(os.path.join(backup_dir, f"{stem}.runtime-manifest.json")))
        with open(os.path.join(backup_dir, f"{stem}.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIsNone(manifest["runtime_sha256"])
        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check["issues"])

    def test_backup_without_config_records_absent_config(self):
        """No live config.toml: manifest records null, verify still passes."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        missing = os.path.join(self._tmpdir.name, "nope.toml")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        with mock.patch("resembl.core.config_path_get", return_value=missing):
            result = db_backup(self.session, backup_dir)
        stem = os.path.splitext(os.path.basename(result["backup"]))[0]
        self.assertFalse(os.path.exists(os.path.join(backup_dir, f"{stem}.config.toml")))
        with open(os.path.join(backup_dir, f"{stem}.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIsNone(manifest["config_sha256"])
        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check["issues"])

    def test_corrupted_config_sidecar_fails_verification(self):
        """A config sidecar that disagrees with its manifest must fail.

        A truncated or tampered sidecar would restore wrong tuned state;
        verify-backup must report it as unrestorable rather than pass on
        the database copy alone.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        config_path = os.path.join(self._tmpdir.name, "config.toml")
        with open(config_path, "wb") as f:
            f.write(b"top_n = 7\n")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        with mock.patch("resembl.core.config_path_get", return_value=config_path):
            result = db_backup(self.session, backup_dir)
        stem = os.path.splitext(os.path.basename(result["backup"]))[0]
        sidecar = os.path.join(backup_dir, f"{stem}.config.toml")
        with open(sidecar, "wb") as f:
            f.write(b"top_n = 999\n")
        check = db_verify_backup(self.session, result["backup"])
        self.assertFalse(check["ok"])
        self.assertTrue(any("config mismatch" in i for i in check["issues"]), check["issues"])

    def test_backup_prunes_to_keep(self):
        """Old backups beyond ``keep`` are removed, newest retained.

        Each run adds a snippet first, so every backup holds distinct
        content and is written: identical re-runs converge on one backup
        (see ``test_repeated_backup_of_unchanged_content_is_convergent``)
        and pruning applies only to genuinely new backups.
        """
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        for i in range(3):
            snippet_add(self.session, f"s{i}", f"mov eax, {i}\nret")
            db_backup(self.session, backup_dir, keep=2)
        backups = sorted(
            name
            for name in os.listdir(backup_dir)
            if name.startswith("assembly-") and name.endswith(".db")
        )
        self.assertEqual(len(backups), 2)

    def test_older_retained_backups_verify_against_their_own_counts(self):
        """Every retained backup verifies: the manifest must be per-backup.

        Regression test: a single shared manifest described only the
        newest backup, so ``verify-backup`` reported a snippet-count
        mismatch on every older retained copy and the oldest good
        restores looked unrestorable exactly when the newest was lost.
        """
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        results = []
        for i in range(3):
            snippet_add(self.session, f"s{i}", f"mov eax, {i}\nret")
            results.append(db_backup(self.session, backup_dir, keep=7))
        for result, expected in zip(results, (1, 2, 3), strict=True):
            check = db_verify_backup(self.session, result["backup"])
            self.assertTrue(check["ok"], (result["backup"], check["issues"]))
            self.assertEqual(check["num_snippets"], expected)

    def test_backup_rejects_keep_below_one(self):
        """``keep=0`` would delete the backup just taken."""
        with self.assertRaises(ValueError):
            db_backup(self.session, os.path.join(self._tmpdir.name, "backups"), keep=0)

    def test_backup_rejects_negative_bool_and_float_keep(self):
        """Retention counts refuse every non-positive/non-int shape.

        ``keep=-1`` passed the ``keep < 1``-style guard above (0 is
        its only refused lane): the prune window
        ``candidates[:max(0, len-keep)]`` retained ``len+1`` files, so
        retention silently grew instead of refusing. ``True == 1``
        and ``2.0`` likewise reached retention math as counts. All
        refuse before any backup is written, like the ``keep=0``
        lane.
        """
        for bad in (-1, True, 2.0):
            with self.subTest(keep=bad):
                with self.assertRaises(ValueError):
                    db_backup(
                        self.session,
                        os.path.join(self._tmpdir.name, "backups"),
                        keep=bad,  # ty: ignore[invalid-argument-type]
                    )

    def test_prune_never_deletes_the_backup_just_written(self):
        """A directory already over ``keep`` cannot prune the newest backup.

        The directory already holds more than ``keep`` ``assembly-*.db``
        files (e.g. a user-supplied copy with a later timestamp, or a
        clock skew), so the retention window counts it as the newest
        and the fresh backup as the oldest.  Without the preserve
        guard the prune would delete the backup ``db_backup`` just
        wrote, reporting success for a directory from which it was
        already gone.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        os.makedirs(backup_dir)
        # An existing backup with a *later* timestamp than the new one.
        far_future = os.path.join(backup_dir, "assembly-29991231T235959-999999.db")
        with open(far_future, "wb") as f:
            f.write(b"not a real backup")
        result = db_backup(self.session, backup_dir, keep=1)
        self.assertTrue(os.path.isfile(result["backup"]), result)
        self.assertTrue(db_verify_backup(self.session, result["backup"])["ok"])

    def test_backup_self_verifies_before_reporting_success(self):
        """The published backup verifies against its manifest at write time.

        ``db_backup`` hands back a backup a restore drill would trust by
        name order, so the copy must pass ``db_verify_backup`` before
        success is reported.  A backup whose manifest write failed was
        already untrustworthy; this guards the published file itself.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        self.assertTrue(result["manifest_written"])
        self.assertTrue(result["verified"])
        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check["issues"])

    def test_backup_name_uses_utc_regardless_of_local_zone(self):
        """``db_backup`` filenames are UTC so prune sorting stays chronological across DST.

        Regression: stamps used local time, so the repeated wall-clock hour
        at a fall-back (2024-11-03 01:30 EDT and 01:30 EST) produced
        identical timestamp prefixes and the second backup could sort
        oldest, making prune delete the newest backup.
        """
        import calendar
        from unittest import mock

        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")

        # Pin the logical clock to a fixed instant so the stamp is exact and
        # the test does not depend on wall-clock timing (the old ±60s window
        # was flaky under CI load and second-boundary straddles). The pin is
        # parsed as UTC by resembl.clock, never via the host local zone, so
        # no global time.localtime patch is needed: that patch raced every
        # other thread calling time.localtime (logging, other tests) for its
        # whole window while db_backup never called it (traced: zero calls).
        pinned_epoch = calendar.timegm((2024, 6, 1, 12, 0, 0, 0, 0, 0))
        with mock.patch.dict(
            os.environ,
            {"RESEMBL_NOW": "2024-06-01T12:00:00+00:00"},
        ):
            result = db_backup(self.session, backup_dir)
        backup_name = os.path.basename(result["backup"])
        stamp_str = backup_name.removesuffix(".db").removeprefix("assembly-").rsplit("-", 1)[0]
        parsed = time.strptime(stamp_str, "%Y%m%dT%H%M%S")
        epoch_from_stamp = calendar.timegm(parsed)
        self.assertEqual(epoch_from_stamp, pinned_epoch)

    def test_backup_stamp_second_and_microsecond_come_from_one_read(self):
        """A stamp's microsecond belongs to its own second field.

        Regression: the stamp combined two clock reads (``gmtime()`` for
        the second, ``time_ns()`` for the microsecond); straddling a second
        boundary stamped the next second's microsecond onto this second, so
        a backup could sort before one taken earlier in the same second and
        prune could delete the newer file.
        """
        import calendar
        from unittest import mock

        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        epoch_s = calendar.timegm((2024, 6, 1, 12, 0, 0, 0, 0, 0))
        # db_backup reads the logical clock (``timestamp_now``), not a
        # second wall-clock source: pin it to the same instant the old
        # ``time_ns`` mock used to return, so the second and microsecond
        # still come from one read.
        with (
            mock.patch.object(
                time, "time_ns", return_value=(epoch_s + 1) * 1_000_000_000 + 123_456_000
            ),
            mock.patch.dict(
                os.environ,
                {"RESEMBL_NOW": "2024-06-01T12:00:01.123456+00:00"},
            ),
        ):
            result = db_backup(self.session, backup_dir)
        backup_name = os.path.basename(result["backup"])
        self.assertTrue(
            backup_name.endswith("T120001-123456.db"),
            f"stamp must be one consistent instant, got {backup_name}",
        )

    def test_backup_replays_byte_for_byte_under_pinned_clock(self):
        """``RESEMBL_NOW`` pins backup filenames and manifests, not just rows.

        Regression: ``db_backup`` read ``time_ns()`` directly while
        ``created_at`` honored ``RESEMBL_NOW``, so a pinned replay's
        database rows matched but its backup names and manifests never
        did — the one wall-clock read the replay could not reproduce.
        Two fresh databases backed up under the same pinned instant must
        produce the same backup name and the same manifest.
        """
        from unittest import mock

        pinned = {"RESEMBL_NOW": "2024-06-01T12:00:00+00:00"}
        results: list[tuple[str, dict]] = []
        for _ in range(2):
            # Fresh database per run (the filename bump for distinct
            # content is covered by the sibling test), so the pinned
            # instant alone decides the name.
            with mock.patch.dict(os.environ, pinned):
                snippet_add(self.session, "foo", "mov eax, 1\nret")
                backup_dir = os.path.join(self._tmpdir.name, "backups")
                result = db_backup(self.session, backup_dir)
                manifest_name = os.path.splitext(os.path.basename(result["backup"]))[0] + ".json"
                with open(os.path.join(backup_dir, manifest_name), encoding="utf-8") as f:
                    manifest = json.load(f)
                results.append((os.path.basename(result["backup"]), manifest))
                self.session.rollback()
                # Remove the row so the next run's content matches the
                # first; the backup directory already holds the first
                # backup, so clear it too.
                from sqlmodel import delete

                from resembl.models import Snippet

                self.session.exec(delete(Snippet))
                self.session.commit()
                os.remove(result["backup"])
                os.remove(os.path.join(backup_dir, manifest_name))
        first = results[0]
        second = results[1]
        self.assertEqual(first[0], "assembly-20240601T120000-000000.db")
        self.assertEqual(second[0], first[0])
        self.assertEqual(first[1], second[1])
        self.assertEqual(first[1]["created_at"], "2024-06-01T12:00:00+00:00")

    def test_pinned_clock_same_instant_backups_get_distinct_names(self):
        """A second distinct backup at a pinned instant does not overwrite.

        The microsecond suffix is a prune sort key, not a uniqueness
        guarantee at a pinned instant: bumping it keeps two distinct
        backups from colliding while staying deterministic."""
        from unittest import mock

        with mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-06-01T12:00:00+00:00"}):
            backup_dir = os.path.join(self._tmpdir.name, "backups")
            snippet_add(self.session, "foo", "mov eax, 1\nret")
            first = db_backup(self.session, backup_dir)
            snippet_add(self.session, "bar", "xor ebx, ebx\nret")
            second = db_backup(self.session, backup_dir)
        self.assertEqual(os.path.basename(first["backup"]), "assembly-20240601T120000-000000.db")
        self.assertEqual(os.path.basename(second["backup"]), "assembly-20240601T120000-000001.db")

    def test_pinned_clock_microsecond_overflow_carries_into_next_second(self):
        """Bumping past 999999 microseconds carries into the next second.

        The old loop incremented the microsecond counter past 999999 and
        formatted it as a 7-digit field (``-1000000``), which sorts after
        every 6-digit stamp of the original second: a backup taken at
        12:00:00.999999+1 bump could sort as the newest and prune could
        delete a genuinely newer backup.  Carrying into the next second
        keeps the fixed width, so lexicographic order stays chronological.
        """
        from unittest import mock

        with mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-06-01T12:00:00.999999+00:00"}):
            backup_dir = os.path.join(self._tmpdir.name, "backups")
            snippet_add(self.session, "foo", "mov eax, 1\nret")
            first = db_backup(self.session, backup_dir)
            snippet_add(self.session, "bar", "xor ebx, ebx\nret")
            second = db_backup(self.session, backup_dir)
        self.assertEqual(os.path.basename(first["backup"]), "assembly-20240601T120000-999999.db")
        self.assertEqual(os.path.basename(second["backup"]), "assembly-20240601T120001-000000.db")

    def test_backup_rejects_non_sqlite(self):
        """Non-SQLite backends must use their own backup tooling.

        The guard is ``bind.dialect.name != "sqlite"`` in ``db_backup``;
        drive it with a fake non-SQLite bind (the same pattern as
        ``test_pg_dialect``) so the test actually refuses, instead of
        backing up an in-memory SQLite database and asserting a key
        exists — which passed even if the guard were deleted.
        """
        for backend in ("postgresql", "mysql", "duckdb"):
            with self.subTest(backend=backend):
                fake_session = mock.MagicMock()
                fake_session.get_bind.return_value.dialect.name = backend
                backup_dir = os.path.join(self._tmpdir.name, f"{backend}-backups")
                with self.assertRaisesRegex(
                    ValueError, f"db_backup supports SQLite only.*{backend!r}"
                ):
                    db_backup(fake_session, backup_dir)
                self.assertFalse(os.path.exists(backup_dir))

    def test_repeated_backup_of_unchanged_content_is_convergent(self):
        """A re-run of ``db_backup`` on unchanged data writes no second file.

        Regression: every run wrote a new timestamped copy and pruned the
        oldest retained one, so a retried run (a double-scheduled cron
        job, a script re-run, a caller that lost the first response)
        consumed two retention slots for one logical backup and deleted
        the oldest restorable copy with identical content.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        first = db_backup(self.session, backup_dir, keep=7)
        for _ in range(3):
            again = db_backup(self.session, backup_dir, keep=7)
            self.assertEqual(again["backup"], first["backup"])
            self.assertEqual(again["num_removed"], 0)
        backups = [
            name
            for name in os.listdir(backup_dir)
            if name.startswith("assembly-") and name.endswith(".db")
        ]
        self.assertEqual(backups, [os.path.basename(first["backup"])])
        self.assertTrue(db_verify_backup(self.session, first["backup"])["ok"])

    def test_backup_after_a_content_change_writes_a_new_file(self):
        """The reuse check is on content, not on the directory being non-empty."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        first = db_backup(self.session, backup_dir, keep=7)
        snippet_add(self.session, "bar", "xor ebx, ebx\nret")
        second = db_backup(self.session, backup_dir, keep=7)
        self.assertNotEqual(second["backup"], first["backup"])
        self.assertTrue(db_verify_backup(self.session, second["backup"])["ok"])

    def test_backup_after_a_metadata_change_writes_a_new_file(self):
        """An alias/tag change is a content change: the old backup is stale."""
        snippet = require_value(snippet_add(self.session, "foo", "mov eax, 1\nret"))
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        first = db_backup(self.session, backup_dir, keep=7)
        snippet_name_add(self.session, snippet.checksum, "alias")
        second = db_backup(self.session, backup_dir, keep=7)
        self.assertNotEqual(second["backup"], first["backup"])
        self.assertTrue(db_verify_backup(self.session, second["backup"])["ok"])

    def test_backup_after_a_fingerprint_change_writes_a_new_file(self):
        """A reindex rewrites minhash blobs for the same checksums: that is a
        content change the reuse check must see."""
        from sqlmodel import select

        from resembl.core import db_reindex
        from resembl.models import Snippet

        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        first = db_backup(self.session, backup_dir, keep=7)
        self.assertTrue(db_verify_backup(self.session, first["backup"])["ok"])
        row = self.session.exec(select(Snippet)).first()
        assert row is not None
        row.minhash = b"rewritten-fingerprint-blob"
        self.session.add(row)
        self.session.commit()
        second = db_backup(self.session, backup_dir, keep=7)
        self.assertNotEqual(second["backup"], first["backup"])
        self.assertTrue(db_verify_backup(self.session, second["backup"])["ok"])
        db_reindex(self.session, jobs=1)
        third = db_backup(self.session, backup_dir, keep=7)
        self.assertNotEqual(third["backup"], second["backup"])

    def test_backup_reuse_does_not_drain_the_retention_window(self):
        """Duplicate runs never prune: only genuinely new content does."""
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        for i in range(7):
            snippet_add(self.session, f"s{i}", f"mov eax, {i}\nret")
            db_backup(self.session, backup_dir, keep=7)
        before = sorted(
            name
            for name in os.listdir(backup_dir)
            if name.startswith("assembly-") and name.endswith(".db")
        )
        self.assertEqual(len(before), 7)
        for _ in range(5):
            db_backup(self.session, backup_dir, keep=7)
        after = sorted(
            name
            for name in os.listdir(backup_dir)
            if name.startswith("assembly-") and name.endswith(".db")
        )
        self.assertEqual(after, before)

    def test_legacy_manifest_without_a_content_hash_is_not_reused(self):
        """A pre-hash manifest never matches, so a fresh backup is written."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        first = db_backup(self.session, backup_dir, keep=7)
        manifest_name = os.path.splitext(os.path.basename(first["backup"]))[0] + ".json"
        manifest_path = os.path.join(backup_dir, manifest_name)
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        del manifest["content_hash"]
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        second = db_backup(self.session, backup_dir, keep=7)
        self.assertNotEqual(second["backup"], first["backup"])
        third = db_backup(self.session, backup_dir, keep=7)
        self.assertEqual(third["backup"], second["backup"])

    def test_corrupted_reused_backup_is_replaced(self):
        """A reused backup corrupted after it was written is not handed back.

        Regression: the reuse path returned the existing file by manifest
        hash alone, so a backup corrupted in place (bit rot, a truncated
        copy) was reported as a fresh verified success and the system
        kept no restorable copy. The reuse path now re-verifies, so the
        corrupt file is replaced by a fresh verified backup.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        first = db_backup(self.session, backup_dir, keep=7)
        reused = db_backup(self.session, backup_dir, keep=7)
        self.assertEqual(reused["backup"], first["backup"])
        self.assertTrue(reused["verified"])
        with open(reused["backup"], "r+b") as f:
            f.truncate(10)
        self.assertFalse(db_verify_backup(self.session, reused["backup"])["ok"])
        replaced = db_backup(self.session, backup_dir, keep=7)
        self.assertNotEqual(replaced["backup"], first["backup"])
        self.assertTrue(replaced["verified"])
        self.assertTrue(db_verify_backup(self.session, replaced["backup"])["ok"])

    def test_unreadable_backup_dir_logs_warning_on_reuse_and_prune(self):
        """An unreadable backup dir must not silently skip reuse/prune.

        Regression: ``_db_backup_reuse`` and ``_db_backup_prune`` returned
        ``None``/``0`` on ``os.listdir`` failure with no log, so an operator
        could not tell whether iteration was skipped or there were no
        backups.  The failure is now logged at WARNING.
        """
        from resembl.core import _db_backup_prune, _db_backup_reuse

        backup_dir = os.path.join(self._tmpdir.name, "backups")
        os.makedirs(backup_dir)
        with mock.patch("os.listdir", side_effect=PermissionError("denied")):
            with self.assertLogs("resembl.core", level="WARNING") as logs:
                self.assertIsNone(_db_backup_reuse(backup_dir, "abc"))
                self.assertEqual(_db_backup_prune(backup_dir, 7), 0)
        self.assertTrue(any("Could not list backup directory" in m for m in logs.output))

    def test_backup_warns_when_co_located_on_same_filesystem(self):
        """A backup on the live DB's filesystem warns about instance loss.

        The warning is the failure-domain signal: co-located backups
        protect only against a deleted file, not disk loss.  FileDBTest
        co-locates backup_dir with assembly.db on one tmpdir, so the
        warning must fire.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        with self.assertLogs("resembl.core", level="WARNING") as logs:
            result = db_backup(self.session, backup_dir)
        self.assertTrue(result["verified"])
        self.assertTrue(any("same filesystem" in m for m in logs.output))


class TestDbVerifyBackup(FileDBTest):
    """db_verify_backup fails a backup whose contents disagree with its manifest."""

    def test_missing_file_fails(self):
        """A nonexistent backup is reported, not trusted."""
        result = db_verify_backup(self.session, "/nonexistent/backup.db")
        self.assertFalse(result["ok"])

    def test_truncated_backup_fails(self):
        """A truncated file is not a restorable backup."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        with open(result["backup"], "r+b") as f:
            f.truncate(10)
        check = db_verify_backup(self.session, result["backup"])
        self.assertFalse(check["ok"])

    def test_count_mismatch_fails(self):
        """A manifest that disagrees with the file fails verification."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        manifest_name = os.path.splitext(os.path.basename(result["backup"]))[0] + ".json"
        manifest_path = os.path.join(backup_dir, manifest_name)
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        manifest["num_snippets"] = 999
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        check = db_verify_backup(self.session, result["backup"])
        self.assertFalse(check["ok"])
        self.assertTrue(any("mismatch" in issue for issue in check["issues"]))

    def test_missing_manifest_still_verifies_contents(self):
        """A backup predating manifests verifies on its contents alone."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        manifest_name = os.path.splitext(os.path.basename(result["backup"]))[0] + ".json"
        os.remove(os.path.join(backup_dir, manifest_name))
        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check["issues"])
        # `ok` alone would pass if verify miscounted the contents (0 for
        # the one stored snippet) while merely lacking a manifest to
        # disagree with it: a missing-manifest pass must still prove it
        # read the file it claims to verify.
        self.assertEqual(check["num_snippets"], 1)
        self.assertTrue(any("manifest" in issue for issue in check["issues"]))

    def test_content_hash_mismatch_fails(self):
        """A manifest whose content_hash does not match the rows fails.

        Regression: verify compared only the snippet count, so a backup
        whose rows were replaced (half-overwritten copy, truncated-then-
        padded file) passed as long as the count agreed.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        manifest_name = os.path.splitext(os.path.basename(result["backup"]))[0] + ".json"
        manifest_path = os.path.join(backup_dir, manifest_name)
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        manifest["content_hash"] = "0" * 64
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        check = db_verify_backup(self.session, result["backup"])
        self.assertFalse(check["ok"], check)
        self.assertTrue(any("hash" in issue for issue in check["issues"]))

    def test_corrupted_page_fails(self):
        """A backup with a corrupt page fails even when COUNT(*) answers."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        with open(result["backup"], "r+b") as f:
            data = bytearray(f.read())
            # Corrupt the schema page (page 2, at page_size): a flip at
            # ``len(data) // 2`` can land in a free/unallocated page
            # (half the 60 KiB file is empty), where ``integrity_check``
            # still answers "ok" and the corruption this test exists to
            # catch goes unseen. Page 2 holds ``sqlite_master`` rows;
            # flipping its btree header breaks the walk deterministically.
            # SQLite stores the page size at bytes 16-17 big-endian, with
            # the value 1 meaning 65536 (the field cannot hold 65536);
            # reading it raw put the offset at byte 1 inside the header
            # for a 64 KiB-page database, corrupting the format string
            # instead of page 2 and passing for the wrong reason.
            stored_page_size = int.from_bytes(data[16:18], "big")
            # Only 1 and powers of two in [512, 32768] are valid stored
            # sizes (1 encodes 65536); any other field is a corrupt
            # header, not a 65536 page -- corrupting at 65536 in a
            # short file would flip nothing and verify the wrong thing.
            self.assertTrue(
                stored_page_size == 1
                or (
                    512 <= stored_page_size <= 32768
                    and stored_page_size & (stored_page_size - 1) == 0
                ),
                f"backup carries invalid SQLite page size {stored_page_size}",
            )
            page_size = 65536 if stored_page_size == 1 else stored_page_size
            offset = page_size
            for i in range(offset, offset + 16):
                data[i] ^= 0xFF
            f.seek(0)
            f.write(data)
            f.truncate()
        check = db_verify_backup(self.session, result["backup"])
        self.assertFalse(check["ok"], check)

    def test_wal_sidecar_beside_backup_fails(self):
        """A -wal beside the backup must fail: restore copies only the .db.

        The read-only verify open would replay the wal and measure
        main+wal, while the documented restore ships the single file —
        so a backup that verifies with a wal present can restore empty.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        with open(result["backup"] + "-wal", "wb") as f:
            f.write(b"\x00" * 32)
        check = db_verify_backup(self.session, result["backup"])
        self.assertFalse(check["ok"], check)
        self.assertTrue(any("wal sidecar" in i for i in check["issues"]), check["issues"])

    def test_backup_reuse_skips_wal_sidecar_backup(self):
        """A retained backup with a -wal sidecar is never reused as a
        successful backup.

        ``db_verify_backup`` refuses a backup with a -wal/-shm sidecar
        because the documented restore copies only the .db file.  The
        reuse path must therefore drop such a trio and write a fresh
        single-file backup instead of returning the sidecarred copy as
        the newest restore point.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        first = db_backup(self.session, backup_dir)
        with open(first["backup"] + "-wal", "wb") as f:
            f.write(b"\x00" * 32)
        second = db_backup(self.session, backup_dir)
        self.assertNotEqual(second["backup"], first["backup"])
        self.assertTrue(second["verified"])
        self.assertTrue(db_verify_backup(self.session, second["backup"])["ok"])
        self.assertFalse(os.path.exists(first["backup"]))

    def test_stale_backup_fails_age_bound_and_fresh_passes(self):
        """A backup older than max_age_days fails; a fresh one passes.

        Retention is by count, not age, so a directory whose newest copy
        is weeks old verifies on contents alone while the RPO gap stays
        invisible.  ``db_verify_backup(..., max_age_days=...)`` must
        report the stale copy as unrestorable.  Age is measured from the
        manifest ``created_at`` against the logical clock (RESEMBL_NOW),
        not mtime, so the check replays deterministically.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        os.makedirs(backup_dir)
        # Pinned-clock backup: created_at is 2024-06-01.
        with mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-06-01T12:00:00+00:00"}):
            old_result = db_backup(self.session, backup_dir)
        self.assertTrue(old_result["verified"])
        old_path = old_result["backup"]
        # Fresh check long after: 2024-06-10 -> 9 days old.
        with mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-06-10T12:00:00+00:00"}):
            stale = db_verify_backup(self.session, old_path, max_age_days=7)
        self.assertFalse(stale["ok"], stale)
        self.assertIn("backup is 9.0 days old, the limit is 7 days", stale["issues"])
        # Exactly at the bound passes, one second past it fails: the
        # 9-day probe above cannot tell ``>`` from ``>=``, so a ``>=``
        # regression would fail a backup aged precisely max_age_days
        # (2024-06-08T12:00:00 is exactly 7 days after the 06-01 stamp).
        for rewrite, want_ok in (
            ("2024-06-08T12:00:00+00:00", True),
            ("2024-06-08T12:00:01+00:00", False),
        ):
            with self.subTest(rewrite=rewrite):
                with mock.patch.dict(os.environ, {"RESEMBL_NOW": rewrite}):
                    at_bound = db_verify_backup(self.session, old_path, max_age_days=7)
                self.assertEqual(at_bound["ok"], want_ok, at_bound)

        # Fresh backup at the later instant passes the same bound.  The
        # content is unchanged so db_backup would reuse the old file;
        # add a snippet first so a genuinely new backup is written.
        snippet_add(self.session, "bar", "mov eax, 2\nret")
        with mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-06-10T12:00:00+00:00"}):
            new_result = db_backup(self.session, backup_dir)
        self.assertTrue(new_result["verified"])
        self.assertNotEqual(new_result["backup"], old_path)
        with mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-06-10T12:00:00+00:00"}):
            fresh = db_verify_backup(self.session, new_result["backup"], max_age_days=7)
        self.assertTrue(fresh["ok"], fresh)
        # Without a bound the stale copy still passes on contents alone.
        with mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-06-10T12:00:00+00:00"}):
            unbounded = db_verify_backup(self.session, old_path)
        self.assertTrue(unbounded["ok"], unbounded)

        # Invalid bounds fail loud, never silently skip the age
        # check: NaN makes every ``age > max_age_days`` comparison
        # false, so an unvalidated NaN bound passed a 9-day-old
        # backup as fresh; a negative bound is meaningless. Each
        # must report the invalid bound and fail ok. ``-inf`` (every
        # age exceeds it, but for the wrong reason), ``True`` (a bool
        # is an int subclass: unguarded it reads as a usable 1-day
        # bound and reports the age, never the bound), a huge int
        # (``math.isfinite(10**400)`` overflows the float conversion),
        # and a non-numeric bound (``age > "7"`` raises) pin the
        # remaining validation lanes the NaN/Inf/-1 probes cannot see.
        for bad in (float("nan"), float("inf"), float("-inf"), -1.0, True, 10**400, "7"):
            with self.subTest(max_age_days=bad):
                with mock.patch.dict(os.environ, {"RESEMBL_NOW": "2024-06-01T12:00:00+00:00"}):
                    # ty: ignore[invalid-argument-type]: non-numeric probe ("7" above)
                    invalid = db_verify_backup(self.session, old_path, max_age_days=bad)
                self.assertFalse(invalid["ok"], invalid)
                self.assertIn("is not a number of days, zero or more", " ".join(invalid["issues"]))

    def test_legacy_manifest_without_created_at_skips_age_check(self):
        """A legacy manifest with no created_at is not failed on age."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        manifest_path = result["backup"].rsplit(".db", 1)[0] + ".json"
        with open(manifest_path, encoding="utf-8") as f:
            data = json.load(f)
        data.pop("created_at", None)
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        check = db_verify_backup(self.session, result["backup"], max_age_days=0.001)
        self.assertTrue(check["ok"], check)
        # As in the missing-manifest case, `ok` without the count would
        # pass a verify that never read the snippet table at all.
        self.assertEqual(check["num_snippets"], 1)

    def test_rebackup_of_corrupted_retained_backup_writes_fresh(self):
        """A corrupt retained backup is not reused as a successful backup.

        The reuse check keys on the manifest's content hash, which a
        truncated on-disk copy still matches.  Without re-verification,
        ``db_backup`` would return the corrupt file as its newest
        restore point and report success.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        first = db_backup(self.session, backup_dir)
        with open(first["backup"], "r+b") as f:
            f.truncate(10)
        second = db_backup(self.session, backup_dir)
        self.assertNotEqual(second["backup"], first["backup"])
        self.assertTrue(second["verified"])
        self.assertTrue(db_verify_backup(self.session, second["backup"])["ok"])

    def test_sqlite_error_text_is_not_returned(self):
        """Driver error text (SQL, file paths) must not reach the caller.

        ``db_verify_backup`` answers ``{"ok": False, "issues": [...]}``;
        a caller may surface those issues to a chat or log.  The raw
        ``sqlite3.Error`` text names the SQL statement and the backup
        path, so the read/open failures report only the failure class.
        """
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        check = db_verify_backup(self.session, result["backup"])
        self.assertTrue(check["ok"], check)
        joined = " ".join(check["issues"])
        self.assertNotIn("sqlite3", joined.casefold())
        self.assertNotIn("select ", joined.casefold())

    def test_read_bounded_file_refuses_oversize(self):
        from resembl.core import _MAX_SIDECAR_BYTES, _read_bounded_file

        small = os.path.join(self._tmpdir.name, "small.bin")
        with open(small, "wb") as f:
            f.write(b"hello")
        self.assertEqual(_read_bounded_file(small), b"hello")
        # Sparse oversize file: seek to one byte past the bound instead
        # of materializing ``_MAX_SIDECAR_BYTES + 1`` bytes in memory
        # and on disk to prove the same refusal.  The boundary verdict
        # (exactly-at-limit reads, one-past refuses) is unchanged; the
        # allocation that staged it was the cost.
        big = os.path.join(self._tmpdir.name, "big.bin")
        with open(big, "wb") as f:
            f.seek(_MAX_SIDECAR_BYTES)
            f.write(b"x")
        with self.assertRaises(ValueError):
            _read_bounded_file(big)
        # Exactly at the bound still reads (same sparse staging).
        at_bound = os.path.join(self._tmpdir.name, "at-bound.bin")
        with open(at_bound, "wb") as f:
            f.seek(_MAX_SIDECAR_BYTES - 1)
            f.write(b"x")
        self.assertEqual(len(_read_bounded_file(at_bound)), _MAX_SIDECAR_BYTES)


class TestFchmodPortability(FileDBTest):
    """``os.fchmod`` is POSIX-only; Windows lacks it (windows-2025 CI leg).

    The sidecar/manifest writes in core.py used to call it unconditionally,
    raising ``AttributeError`` on Windows and aborting backup/export.
    Simulating its absence must not abort the write: the helper falls
    back to ``os.chmod`` by path.
    """

    def test_backup_without_fchmod(self):
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        with mock.patch.object(os, "fchmod", side_effect=AttributeError, create=True):
            # Hide the name entirely, as on Windows: getattr(os, "fchmod", None)
            # must return None, not raise.
            with mock.patch.dict(os.__dict__, {"fchmod": None}):
                del os.__dict__["fchmod"]
                result = db_backup(self.session, backup_dir)
        self.assertTrue(result["verified"])
        self.assertTrue(db_verify_backup(self.session, result["backup"])["ok"])


class TestDbRestore(FileDBTest):
    """db_restore copies a verified backup over the live path and proves it."""

    def test_restore_overwrites_live_and_verifies(self):
        """Restore puts the backup's snippets back at the live path."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        backup = db_backup(self.session, backup_dir)["backup"]
        snippet_add(self.session, "extra", "xor ebx, ebx\nret")
        dest = os.path.join(self._tmpdir.name, "live2.db")
        result = db_restore(self.session, backup, dest)
        self.assertTrue(result["verified"])
        self.assertEqual(result["num_snippets"], 1)
        # Read the restored file through a fresh engine.
        engine = create_engine(f"sqlite:///{dest}")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as restored:
            from resembl.core import snippet_list

            names = sorted(name for s in snippet_list(restored) for name in s.name_list)
        self.assertEqual(names, ["foo"])
        engine.dispose()

    def test_restore_does_not_overwrite_a_linked_temp_victim(self):
        """A planted hardlink at the former PID temp name cannot redirect restore."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup = db_backup(self.session, os.path.join(self._tmpdir.name, "backups"))["backup"]
        dest = os.path.join(self._tmpdir.name, "restored.db")
        victim = os.path.join(self._tmpdir.name, "keep.txt")
        with open(victim, "wb") as output:
            output.write(b"keep this file")
        planted = os.path.join(self._tmpdir.name, f".restored.db.restore.{os.getpid()}.tmp")
        os.link(victim, planted)

        result = db_restore(self.session, backup, dest)

        with open(victim, "rb") as source:
            self.assertEqual(source.read(), b"keep this file")
        self.assertTrue(os.path.samefile(victim, planted))
        self.assertFalse(os.path.samefile(victim, dest))
        self.assertTrue(result["verified"])
        self.assertEqual(result["num_snippets"], 1)

    def test_restore_cleans_temp_when_the_verified_source_disappears(self):
        """A source-open failure closes the copy descriptor and preserves the destination."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup = db_backup(self.session, os.path.join(self._tmpdir.name, "backups"))["backup"]
        dest = os.path.join(self._tmpdir.name, "restored.db")
        with open(dest, "wb") as output:
            output.write(b"keep live contents")

        def remove_after_verify(session, path):
            checked = db_verify_backup(session, path)
            self.assertTrue(checked["ok"])
            os.remove(path)
            return checked

        with (
            mock.patch("resembl.core.db_verify_backup", side_effect=remove_after_verify),
            self.assertRaises(FileNotFoundError),
        ):
            db_restore(self.session, backup, dest)
        with open(dest, "rb") as source:
            self.assertEqual(source.read(), b"keep live contents")
        self.assertEqual(
            [
                name
                for name in os.listdir(self._tmpdir.name)
                if name.startswith(".restored.db.restore.")
            ],
            [],
        )

    def test_restore_refuses_unverified_backup(self):
        """A corrupt backup is never copied over the live path."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        backup = db_backup(self.session, backup_dir)["backup"]
        with open(backup, "r+b") as f:
            f.truncate(8)
        dest = os.path.join(self._tmpdir.name, "live2.db")
        with self.assertRaises(ValueError):
            db_restore(self.session, backup, dest)
        self.assertFalse(os.path.exists(dest))

    def test_backup_reports_shared_volume(self):
        """A backup beside the live DB reports shared_volume (same st_dev)."""
        snippet_add(self.session, "foo", "mov eax, 1\nret")
        backup_dir = os.path.join(self._tmpdir.name, "backups")
        result = db_backup(self.session, backup_dir)
        live_dir = os.path.dirname(os.path.abspath(self.db_path))
        backup_real = os.path.realpath(backup_dir)
        if os.stat(live_dir).st_dev == os.stat(backup_real).st_dev:
            self.assertTrue(result["shared_volume"])
        else:
            self.assertFalse(result["shared_volume"])


if __name__ == "__main__":
    unittest.main()
