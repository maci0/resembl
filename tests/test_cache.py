"""Tests for the cache module."""

import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from resembl.cache import (
    db_checksum_path_get,
    lsh_cache_load,
    lsh_cache_path_get,
    lsh_cache_save,
    lsh_index_build,
)
from resembl.paths import cache_dir_get


def _unpickle_canary() -> None:
    """Called only if a hostile pickle blob is ever deserialized."""
    raise AssertionError("hostile pickle blob was deserialized")


class TestCache(unittest.TestCase):
    """Tests for caching functionality."""

    def setUp(self):
        """Set up a mock session for each test.

        The mock is only for the legacy-cache file tests, which never
        reach a query.  Tests that exercise a real build path use their
        own in-memory engine instead: a MagicMock accepts any SQL, so a
        build that skipped validation and queried anyway would still
        return a value from the mock and pass.
        """
        self.session = MagicMock()
        # LSH metadata lookup (SQLite-backed index) returns "no index built".
        self.session.exec.return_value.one_or_none.return_value = None

    def test_lsh_cache_path_get(self):
        """Test the LSH cache path generation.

        The threshold is formatted ``%.2f`` (two decimals, round-half-even
        on the binary value), so this pins both the exact spelling for
        dyadic values and the collision the formatting creates: distinct
        thresholds in the same cent bucket (0.751 and 0.754) map to the
        same legacy file, which is why the path must never be treated as
        identifying a threshold.

        Exact basenames: an ``endswith`` check passes ``lsh_0.750.pkl``
        or a path under the wrong directory, and a 0.75-only probe misses
        ``f"{threshold:.2f}"`` drifting (0.5 -> ``lsh_0.5.pkl``).
        """
        judged = 0
        for threshold, basename in (
            (0.75, "lsh_0.75.pkl"),
            (0.5, "lsh_0.50.pkl"),
            (0.0, "lsh_0.00.pkl"),
            (1.0, "lsh_1.00.pkl"),
            (0.751, "lsh_0.75.pkl"),
            (0.756, "lsh_0.76.pkl"),
            # Exact dyadic ties (0.125 = 1/8) take round-half-even on the
            # binary value, not decimal half-up: 0.125 -> 0.12 (even) but
            # 0.375 -> 0.38.  A Decimal half-up reformat would rename the
            # legacy file to lsh_0.13.pkl and leave lsh_0.12.pkl behind.
            (0.125, "lsh_0.12.pkl"),
            (0.375, "lsh_0.38.pkl"),
            (0.625, "lsh_0.62.pkl"),
            (0.875, "lsh_0.88.pkl"),
            # Non-dyadic decimal ties pin binary rounding, not decimal:
            # 0.005 is stored slightly above 1/200 so it rounds up,
            # 0.015 slightly below 3/200 so it rounds down to the even
            # cent, and 2.675 (the classic binary-float case) rounds
            # down. A Decimal(str(x)) half-up reformat would move all
            # three. These are legacy filenames only; lsh_index_build
            # rejects >1 thresholds below regardless of the name.
            (0.005, "lsh_0.01.pkl"),
            (0.015, "lsh_0.01.pkl"),
            (2.675, "lsh_2.67.pkl"),
        ):
            judged += 1
            with self.subTest(threshold=threshold):
                path = lsh_cache_path_get(threshold)
                self.assertEqual(os.path.basename(path), basename)
                self.assertEqual(os.path.dirname(path), os.path.normpath(cache_dir_get()))
        self.assertEqual(judged, 13, f"judged {judged} cache paths, want 13 (table truncated?)")
        self.assertEqual(lsh_cache_path_get(0.751), lsh_cache_path_get(0.754))
        self.assertNotEqual(lsh_cache_path_get(0.75), lsh_cache_path_get(0.76))
        # -0.0 compares equal to 0.0 but formats distinctly; NaN (which
        # ``lsh_index_build`` rejects) still formats as a literal name.
        # Exact basenames, not endswith: ``lsh_-0.00.pkl`` is a suffix of
        # a drifted ``xlsh_-0.00.pkl`` name too, and the docstring above
        # already refuses endswith for exactly that reason.
        self.assertEqual(os.path.basename(lsh_cache_path_get(-0.0)), "lsh_-0.00.pkl")
        self.assertNotEqual(lsh_cache_path_get(-0.0), lsh_cache_path_get(0.0))
        self.assertEqual(os.path.basename(lsh_cache_path_get(float("nan"))), "lsh_nan.pkl")
        # -inf formats as a literal too, and a tiny negative that rounds
        # to zero aliases the -0.0 name, not the +0.0 one: the path is a
        # legacy filename, never a threshold identity (all are rejected
        # by lsh_index_build below).
        self.assertEqual(os.path.basename(lsh_cache_path_get(float("-inf"))), "lsh_-inf.pkl")
        self.assertEqual(os.path.basename(lsh_cache_path_get(-0.004)), "lsh_-0.00.pkl")
        self.assertNotEqual(lsh_cache_path_get(-0.004), lsh_cache_path_get(0.0))
        checksum_path = db_checksum_path_get()
        self.assertEqual(os.path.basename(checksum_path), "db_checksum.txt")
        self.assertEqual(os.path.dirname(checksum_path), os.path.normpath(cache_dir_get()))

    def test_cache_dir_respects_xdg(self):
        """$XDG_CACHE_HOME/resembl is used when no RESEMBL_CACHE_DIR is set."""
        with tempfile.TemporaryDirectory() as xdg:
            # Empty string means "unset" for this resolution.
            with patch.dict(os.environ, {"XDG_CACHE_HOME": xdg, "RESEMBL_CACHE_DIR": ""}):
                self.assertEqual(cache_dir_get(), os.path.join(xdg, "resembl"))

    def test_cache_dir_override_beats_xdg(self):
        """RESEMBL_CACHE_DIR takes precedence over $XDG_CACHE_HOME."""
        with tempfile.TemporaryDirectory() as override, tempfile.TemporaryDirectory() as xdg:
            env = {"RESEMBL_CACHE_DIR": override, "XDG_CACHE_HOME": xdg}
            with patch.dict(os.environ, env):
                self.assertEqual(cache_dir_get(), override)

    def test_cache_dir_unresolvable_home_falls_back_to_temp(self):
        """A home expanduser cannot resolve must not yield a literal '~' path.

        Pin the exact fallback: ``<tempdir>/resembl-home-fallback/.cache/resembl``
        (the ``~/.cache/resembl`` default with ``~`` replaced).  The old
        substring checks also passed a path nested under a ``~`` directory
        or anywhere else in the temp tree.
        """
        import tempfile

        with patch("os.path.expanduser", side_effect=lambda p: p):
            with patch.dict(os.environ, {"XDG_CACHE_HOME": "", "RESEMBL_CACHE_DIR": ""}):
                result = cache_dir_get()
                expected = os.path.join(
                    tempfile.gettempdir(), "resembl-home-fallback", ".cache", "resembl"
                )
                self.assertEqual(result, os.path.normpath(expected))

    def test_cache_dir_home_fallback_is_normalized(self):
        """The temp fallback is normalized like a resolved home path.

        Without it Windows returned ``...\\resembl-home-fallback\\.cache/resembl``
        (run 47747571538); on every platform a ``..`` segment survived.
        """
        with patch("os.path.expanduser", side_effect=lambda p: p):
            with patch.dict(os.environ, {"RESEMBL_CACHE_DIR": "~/a/../cache"}):
                self.assertEqual(
                    cache_dir_get(),
                    os.path.join(tempfile.gettempdir(), "resembl-home-fallback", "cache"),
                )

    def test_load_nonexistent_cache(self):
        """Test loading a nonexistent cache file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"RESEMBL_CACHE_DIR": tmpdir}):
                loaded_lsh = lsh_cache_load(self.session, 0.5)
                self.assertIsNone(loaded_lsh)

    def test_load_corrupted_cache_ignored(self):
        """A corrupted legacy cache file is ignored (no exception, no load)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"RESEMBL_CACHE_DIR": tmpdir}):
                cache_path = lsh_cache_path_get(0.5)
                with open(cache_path, "wb") as f:
                    f.write(b"corrupted")

                self.assertIsNone(lsh_cache_load(self.session, 0.5))

    def test_legacy_pickle_cache_file_is_not_unpickled(self):
        """A legacy pickle cache in the cache dir must not execute on load."""
        import pickle

        class _Canary:
            def __reduce__(self):  # detonates only if the blob is unpickled
                return _unpickle_canary, ()

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"RESEMBL_CACHE_DIR": tmpdir}):
                with open(lsh_cache_path_get(0.5), "wb") as f:
                    f.write(b"RESEMBL-CACHE-V2" + pickle.dumps(_Canary()))
                self.assertIsNone(lsh_cache_load(self.session, 0.5))

    def test_save_removes_stale_legacy_cache_files(self):
        """Saving the index state removes any legacy cache file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"RESEMBL_CACHE_DIR": tmpdir}):
                with open(lsh_cache_path_get(0.5), "wb") as f:
                    f.write(b"stale")
                lsh_cache_save(self.session, 0.5)
                self.assertFalse(os.path.exists(lsh_cache_path_get(0.5)))

    def test_remove_pickle_cache_failure_is_best_effort(self):
        """An undeletable legacy cache file is skipped, never raised.

        Callers run the removal after their database writes are already
        committed; a read-only cache directory must not crash an operation
        that actually succeeded.
        """
        import stat

        from resembl.cache import lsh_pickle_cache_remove

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"RESEMBL_CACHE_DIR": tmpdir}):
                cache_file = lsh_cache_path_get(0.5)
                with open(cache_file, "wb") as f:
                    f.write(b"stale")
                # Canary deletion is the capability the test needs: root and
                # Windows both remove from the directory after the chmod
                # (Windows maps the mode to a read-only attribute that does
                # not deny writes), so the premise only holds where the
                # filesystem enforces the write bit.
                canary = os.path.join(tmpdir, "canary")
                with open(canary, "wb") as f:
                    f.write(b"x")
                os.chmod(tmpdir, stat.S_IRUSR | stat.S_IXUSR)
                try:
                    try:
                        os.remove(canary)
                    except OSError:
                        denied = True
                    else:
                        denied = False
                    # A shown capability may skip (root/Windows ignore the
                    # bit); anything else must run the real call below.
                finally:
                    os.chmod(tmpdir, stat.S_IRWXU)
                if not denied:
                    self.skipTest(
                        "filesystem does not enforce directory write permissions "
                        "(canary removed under read-only directory)"
                    )
                # cache_file was written before the chmod, so it persists;
                # re-chmod only for the removal attempt.
                self.assertTrue(os.path.exists(canary), "canary vanished despite denied probe")
                os.chmod(tmpdir, stat.S_IRUSR | stat.S_IXUSR)
                try:
                    with self.assertLogs("resembl.cache", level="WARNING"):
                        lsh_pickle_cache_remove(0.5)  # must not raise
                finally:
                    os.chmod(tmpdir, stat.S_IRWXU)
                self.assertTrue(os.path.exists(cache_file))
                self.assertTrue(os.path.exists(canary), "canary must survive the denied removal")

    def test_lsh_index_build_invalid_params(self):
        """Test that building LSH with invalid params returns None.

        Non-finite thresholds are invalid too: ``0.0 <= nan <= 1.0`` is
        False (every NaN comparison is false), so NaN and Inf must be
        rejected here rather than reaching the banding integral.
        ``True`` is rejected as a bool (it would otherwise read as the
        valid threshold 1.0), ``1`` as a band-less threshold, and a
        huge int as non-finite-overflow -- all must return None via
        the ValueError path, never raise TypeError/OverflowError.

        Driven against a real in-memory engine, not the mock session:
        validation must refuse before any query, and a build that
        skipped it would query the real tables and fail here instead
        of being handed a mock answer.  Each refusal also leaves no
        index metadata behind.
        """
        from sqlmodel import Session, SQLModel, create_engine

        import resembl.models  # noqa: F401
        from resembl.lsh import lsh_meta_get

        engine = create_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            judged = 0
            for threshold in (
                2.0,
                -1.0,
                -0.004,
                float("nan"),
                float("inf"),
                float("-inf"),
                True,
                1,
                10**400,
            ):
                judged += 1
                with self.subTest(threshold=threshold):
                    with self.assertLogs("resembl", level="ERROR"):
                        self.assertIsNone(lsh_index_build(session, threshold, 128))
                    self.assertIsNone(lsh_meta_get(session))
            self.assertEqual(judged, 9, f"judged {judged} thresholds, want 9 (table truncated?)")
        engine.dispose()

    def test_cache_dir_respects_env_override(self):
        """Verify that cache_dir_get reads the env var at call time."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"RESEMBL_CACHE_DIR": tmpdir}):
                self.assertEqual(cache_dir_get(), tmpdir)
                self.assertEqual(db_checksum_path_get(), os.path.join(tmpdir, "db_checksum.txt"))

    def test_score_hybrid_perfect_match_corner(self):
        """Pin perfect-match scores at sampled weights, ends snapped exact.

        ``score_hybrid(1.0, 100.0, w)`` is ``100*w + 100*(1-w)`` in binary
        float: most weights land on 100.0 exactly (a few ulps over, clamped),
        and the weights where the weighted sum landed a few ulps under
        (0.00011, 0.0007, 0.0016) now snap to exactly 100.0 in ``scoring``
        (both ends of the range snap), so a perfect match reads exactly
        the documented 100 at every weight sampled here.
        """
        import struct

        from resembl.scoring import score_hybrid

        def _bits(value: float) -> bytes:
            return struct.pack(">d", value)

        judged = 0
        for weight in (0.0, 0.4, 1.0, 0.00011, 0.0007, 0.0016):
            judged += 1
            with self.subTest(weight=weight):
                # Bits, not ``==``: a -0.0 or 1-ulp-off result must fail.
                self.assertEqual(_bits(score_hybrid(1.0, 100.0, weight)), _bits(100.0))
        self.assertEqual(judged, 6, f"judged {judged} weights, want 6 (table truncated?)")
        self.assertEqual(_bits(score_hybrid(0.0, 0.0, 0.4)), _bits(0.0))


if __name__ == "__main__":
    unittest.main()
