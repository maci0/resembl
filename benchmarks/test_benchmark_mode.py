"""``benchmark_mode_line`` names the ISA level beside every figure.

The script figures are wall times over numpy batch lanes (dispatched
at runtime by the wheel); without the arch and the dispatched SIMD
targets named, a figure timed on AVX-512 reads as the shipped
level's. ``tests/test_bench.py`` names them for the pytest-benchmark
figures; the bulk scripts (``benchmark.py`` / ``benchmark_scale.py``)
publish theirs through ``benchmark_mode_line``, so it has to name
them too — and say the shipped level is undeclared (no
``-march``/target flag in tree), mirroring ``test_bench.py``. A
pinned ``RESEMBL_SEED`` rides along likewise: the timed children
inherit the environment, so under a seed pin their sampled values
repeat one fixed stream rather than varying per process.
"""

import platform
import sys
import types
import unittest
from unittest.mock import patch

from benchmarks.benchmark import _SEED_ENV_VAR, _numpy_simd_extensions, benchmark_mode_line


class TestBenchmarkModeLine(unittest.TestCase):
    """The mode line carries arch, SIMD extensions and the level caveat."""

    def test_seed_env_var_literal_matches_diagnostics(self) -> None:
        """The literal copy names the same variable the source defines.

        ``benchmarks.benchmark`` names ``SEED_ENV_VAR`` literally instead
        of importing ``resembl.diagnostics`` (which pulls the ORM stack
        into every mode-line print); this pin fails if the source
        constant is ever renamed, so the copy cannot silently desync.
        """
        from resembl.diagnostics import SEED_ENV_VAR

        self.assertEqual(_SEED_ENV_VAR, SEED_ENV_VAR)

    def test_line_names_arch_and_numpy_simd_level(self) -> None:
        line = benchmark_mode_line()
        self.assertIn(f"arch {platform.machine()}", line)
        self.assertIn(f"numpy SIMD runtime {_numpy_simd_extensions()}", line)
        self.assertIn("shipped ISA level undeclared", line)
        self.assertIn("numpy wheel dispatch is runtime", line)

    def test_pinned_seed_named_beside_figures(self) -> None:
        """A pinned ``RESEMBL_SEED`` rides beside the figures.

        The timed subprocesses inherit this process's environment,
        and under a seed pin (``resembl.diagnostics.sample_rng``)
        their sampled values repeat one fixed stream instead of
        varying per process, so a figure timed there is not the
        same sampled work an unpinned run times. Mirrors
        ``tests/test_bench.py``: the pin is read from the variables
        directly, so an unparseable value still names itself here
        rather than raising out of the mode line. A blank value
        counts as unset, as in ``sample_rng``.
        """
        import os as _os

        for value, want in (
            ("123", True),
            ("not-a-date", True),
            ("   ", False),
        ):
            with self.subTest(value=value):
                with patch.dict(_os.environ, {"RESEMBL_SEED": value}):
                    self.assertEqual("RESEMBL_SEED pinned" in benchmark_mode_line(), want)
        with patch.dict(_os.environ, {}, clear=True):
            self.assertNotIn("RESEMBL_SEED pinned", benchmark_mode_line())

    def test_absent_database_footprint_refused_not_zero(self) -> None:
        """An absent database refuses footprint figures, never prints 0.

        ``minhash_bytes_per_snippet`` over a missing path used to
        ``sqlite3.connect`` it into a stray empty file and crash on
        the missing table (leaving a poisoned path), while
        ``benchmark_scale.main`` printed ``db_size_mib``'s missing-
        file ``0.0`` as ``0.00 MiB`` over an import that landed
        nothing -- a zero-size figure reading as measured. Both
        must refuse by name, and the refusal must not create the
        file it names.
        """
        import os as _os
        import tempfile

        from benchmarks.benchmark_scale import minhash_bytes_per_snippet

        with tempfile.TemporaryDirectory() as work:
            missing = _os.path.join(work, "absent.db")
            with self.assertRaisesRegex(RuntimeError, "no database at"):
                minhash_bytes_per_snippet(missing)
            self.assertFalse(_os.path.exists(missing))

    def test_tiny_database_size_refused_not_zero(self) -> None:
        """``%.2f`` prints a sub-0.005 MiB database as ``0.00 MiB``.

        A 10-byte file beside the imported database reads as a
        measured zero-size figure at the print boundary; the helper
        refuses it by name instead.  A missing file keeps its
        pinned ``0.0`` fallback (``main`` refuses that case before
        printing), and a file at the boundary still measures.
        """
        import os as _os
        import tempfile

        from benchmarks.benchmark_scale import db_size_mib

        with tempfile.TemporaryDirectory() as work:
            tiny = _os.path.join(work, "tiny.db")
            with open(tiny, "wb") as handle:
                handle.write(b"x" * 10)
            with self.assertRaisesRegex(RuntimeError, "not measurable"):
                db_size_mib(tiny)
            self.assertEqual(db_size_mib(_os.path.join(work, "absent.db")), 0.0)
            sized = _os.path.join(work, "sized.db")
            with open(sized, "wb") as handle:
                handle.write(b"x" * 20_000)
            self.assertEqual(f"{db_size_mib(sized):.2f}", "0.02")

    def test_reshaped_cpu_features_names_unavailable_not_crash(self) -> None:
        """A non-mapping ``__cpu_features__`` degrades to the named fallback.

        Only the import was guarded, so ``None.items()`` raised
        ``AttributeError`` out of ``benchmark_mode_line`` and took the
        shipped-level naming (and every figure after it) down with it.
        A reshaped runtime dict must read as unavailable, like an
        import failure, never as a crash or as ``none``.
        """
        for features in (None, [("AVX2", True)]):
            with self.subTest(features=features):
                fake_umath = types.ModuleType("numpy._core._multiarray_umath")
                fake_umath.__cpu_features__ = features  # ty: ignore[missing-attribute]
                fake_core = types.ModuleType("numpy._core")
                # pylint: disable=protected-access  # fake mirrors numpy's private path
                fake_core._multiarray_umath = fake_umath  # ty: ignore[missing-attribute]
                fake_numpy = types.ModuleType("numpy")
                fake_numpy._core = fake_core  # ty: ignore[missing-attribute]
                # pylint: enable=protected-access
                modules = {
                    "numpy": fake_numpy,
                    "numpy._core": fake_core,
                    "numpy._core._multiarray_umath": fake_umath,
                }
                with patch.dict(sys.modules, modules):
                    self.assertEqual(
                        _numpy_simd_extensions(),
                        "unavailable (numpy import failed; decides nothing)",
                    )
                    self.assertIn(
                        "numpy SIMD runtime unavailable (numpy import failed; decides nothing)",
                        benchmark_mode_line(),
                    )

    def test_string_shaped_cpu_dicts_name_unavailable_not_garbled_level(self) -> None:
        """A str baseline/features iterates characters, never a level.

        ``"X86_V2"`` as ``__cpu_baseline__`` joined to
        ``X+8+6+_+V+2`` -- a garbled ISA name a saved figure would
        be credited to -- and a str ``__cpu_features__`` with an
        empty dispatch read baseline-only with no crash. Only a
        list/tuple of strings over a dict names a level; every
        other shape is the unavailable fallback.
        """
        cases = (
            ("X86_V2", [], {}),
            (["X86_V2"], [], "AVX2"),
            (["X86_V2"], "X86_V3", {"X86_V3": True}),
            (b"X86_V2", [], {}),
        )
        for baseline, dispatch, features in cases:
            with self.subTest(baseline=baseline, dispatch=dispatch, features=features):
                fake_umath = types.ModuleType("numpy._core._multiarray_umath")
                fake_umath.__cpu_baseline__ = baseline  # ty: ignore[missing-attribute]
                fake_umath.__cpu_dispatch__ = dispatch  # ty: ignore[missing-attribute]
                fake_umath.__cpu_features__ = features  # ty: ignore[missing-attribute]
                fake_core = types.ModuleType("numpy._core")
                # pylint: disable=protected-access  # fake mirrors numpy's private path
                fake_core._multiarray_umath = fake_umath  # ty: ignore[missing-attribute]
                fake_numpy = types.ModuleType("numpy")
                fake_numpy._core = fake_core  # ty: ignore[missing-attribute]
                # pylint: enable=protected-access
                modules = {
                    "numpy": fake_numpy,
                    "numpy._core": fake_core,
                    "numpy._core._multiarray_umath": fake_umath,
                }
                with patch.dict(sys.modules, modules):
                    self.assertEqual(
                        _numpy_simd_extensions(),
                        "unavailable (numpy import failed; decides nothing)",
                    )
                    self.assertIn(
                        "numpy SIMD runtime unavailable (numpy import failed; decides nothing)",
                        benchmark_mode_line(),
                    )

    def test_dispatched_targets_named_not_host_features(self) -> None:
        """Baseline + dispatched targets ride; raw host features do not.

        Mirrors ``tests/test_bench.py``: ``AVX2``/``AVX512F`` host
        features in no dispatch target must not read as the lanes
        timed, and an empty dispatch names only the baseline. A
        reshaped dict (missing baseline/dispatch) degrades to the
        named unavailable fallback, never ``none``.
        """
        cases = (
            (
                ["X86_V2"],
                ["X86_V3", "X86_V4", "AVX512_SPR"],
                {
                    "X86_V3": True,
                    "X86_V4": True,
                    "AVX512_SPR": False,
                    "AVX2": True,
                    "AVX512F": True,
                },
                "X86_V2+X86_V3+X86_V4",
            ),
            (["X86_V2"], [], {}, "X86_V2"),
            ([], [], {}, "none"),
        )
        for baseline, dispatch, features, want in cases:
            with self.subTest(want=want):
                fake_umath = types.ModuleType("numpy._core._multiarray_umath")
                fake_umath.__cpu_baseline__ = baseline  # ty: ignore[missing-attribute]
                fake_umath.__cpu_dispatch__ = dispatch  # ty: ignore[missing-attribute]
                fake_umath.__cpu_features__ = features  # ty: ignore[missing-attribute]
                fake_core = types.ModuleType("numpy._core")
                # pylint: disable=protected-access  # fake mirrors numpy's private path
                fake_core._multiarray_umath = fake_umath  # ty: ignore[missing-attribute]
                fake_numpy = types.ModuleType("numpy")
                fake_numpy._core = fake_core  # ty: ignore[missing-attribute]
                # pylint: enable=protected-access
                modules = {
                    "numpy": fake_numpy,
                    "numpy._core": fake_core,
                    "numpy._core._multiarray_umath": fake_umath,
                }
                with patch.dict(sys.modules, modules):
                    self.assertEqual(_numpy_simd_extensions(), want)
        # Missing baseline/dispatch (reshaped runtime module) -> fallback.
        fake_umath = types.ModuleType("numpy._core._multiarray_umath")
        fake_umath.__cpu_features__ = {"AVX2": True}  # ty: ignore[missing-attribute]
        with patch.dict(sys.modules, {"numpy._core._multiarray_umath": fake_umath}):
            self.assertEqual(
                _numpy_simd_extensions(),
                "unavailable (numpy import failed; decides nothing)",
            )

    def test_enabled_features_named_beside_dispatched(self) -> None:
        """``NPY_ENABLE_CPU_FEATURES`` rides beside the dispatched targets.

        Mirrors ``tests/test_bench.py``: the enable knob forces
        baseline-only dispatch, so a figure saved under it must name
        the knob, or a knob-limited run reads as a host-limited one
        at the same dispatched level.
        """
        import os as _os

        fake_umath = types.ModuleType("numpy._core._multiarray_umath")
        fake_umath.__cpu_baseline__ = ["X86_V2"]  # ty: ignore[missing-attribute]
        fake_umath.__cpu_dispatch__ = ["X86_V3", "X86_V4"]  # ty: ignore[missing-attribute]
        fake_umath.__cpu_features__ = {  # ty: ignore[missing-attribute]
            "X86_V3": True,
            "X86_V4": True,
        }
        with (
            patch.dict(sys.modules, {"numpy._core._multiarray_umath": fake_umath}),
            patch.dict(_os.environ, {"NPY_ENABLE_CPU_FEATURES": "X86_V2"}),
        ):
            self.assertEqual(_numpy_simd_extensions(), "X86_V2+X86_V3+X86_V4 (enabled: X86_V2)")
            self.assertIn("(enabled: X86_V2)", benchmark_mode_line())

    def test_comma_separated_features_named_as_separate_features(self) -> None:
        """Comma-separated knob values name each feature separately.

        numpy parses ``NPY_DISABLE_CPU_FEATURES`` /
        ``NPY_ENABLE_CPU_FEATURES`` on both commas and whitespace
        (verified on numpy 2.5.5: ``X86_V3,X86_V4`` disables both
        targets), so a comma list echoed back as one space-joined
        token would credit a saved figure to a feature name no
        target carries. Leading/trailing/doubled separators name
        nothing extra.
        """
        import os as _os

        fake_umath = types.ModuleType("numpy._core._multiarray_umath")
        fake_umath.__cpu_baseline__ = ["X86_V2"]  # ty: ignore[missing-attribute]
        fake_umath.__cpu_dispatch__ = ["X86_V3", "X86_V4"]  # ty: ignore[missing-attribute]
        fake_umath.__cpu_features__ = {  # ty: ignore[missing-attribute]
            "X86_V3": True,
            "X86_V4": True,
        }
        cases = (
            (
                "NPY_DISABLE_CPU_FEATURES",
                "AVX512F,X86_V3",
                "X86_V2+X86_V3+X86_V4 (disabled: AVX512F X86_V3)",
            ),
            (
                "NPY_DISABLE_CPU_FEATURES",
                " AVX512F, X86_V3 ",
                "X86_V2+X86_V3+X86_V4 (disabled: AVX512F X86_V3)",
            ),
            (
                "NPY_ENABLE_CPU_FEATURES",
                "X86_V2,X86_V3",
                "X86_V2+X86_V3+X86_V4 (enabled: X86_V2 X86_V3)",
            ),
            (
                "NPY_ENABLE_CPU_FEATURES",
                ",X86_V2,,X86_V3,",
                "X86_V2+X86_V3+X86_V4 (enabled: X86_V2 X86_V3)",
            ),
            # numpy tokenizes on every non-[A-Za-z0-9_] byte, not only
            # commas/whitespace: ``;``/``:``/tab separators name two
            # features too (verified on numpy 2.5.5), so echoing the
            # joined token credited a saved figure to a feature name
            # no target carries while the wide loops kept running.
            (
                "NPY_DISABLE_CPU_FEATURES",
                "AVX512F;X86_V3",
                "X86_V2+X86_V3+X86_V4 (disabled: AVX512F X86_V3)",
            ),
            (
                "NPY_DISABLE_CPU_FEATURES",
                "AVX512F:X86_V3",
                "X86_V2+X86_V3+X86_V4 (disabled: AVX512F X86_V3)",
            ),
            (
                "NPY_DISABLE_CPU_FEATURES",
                "AVX512F\tX86_V3",
                "X86_V2+X86_V3+X86_V4 (disabled: AVX512F X86_V3)",
            ),
            (
                "NPY_DISABLE_CPU_FEATURES",
                " ;AVX512F, X86_V3; ",
                "X86_V2+X86_V3+X86_V4 (disabled: AVX512F X86_V3)",
            ),
            # A separator-only value tokenizes to nothing, like unset.
            ("NPY_DISABLE_CPU_FEATURES", ";:,", "X86_V2+X86_V3+X86_V4"),
        )
        for var, value, want in cases:
            with self.subTest(var=var, value=value):
                with (
                    patch.dict(sys.modules, {"numpy._core._multiarray_umath": fake_umath}),
                    patch.dict(_os.environ, {var: value}),
                ):
                    self.assertEqual(_numpy_simd_extensions(), want)

    def test_disabled_features_named_beside_dispatched(self) -> None:
        """``NPY_DISABLE_CPU_FEATURES`` rides beside the dispatched targets.

        The variable leaves ``__cpu_features__`` reading True while
        the wide loops stop, so the dict alone overclaims wide lanes:
        a figure saved there must name the disabled set, matching
        ``tests/test_bench.py``.
        """
        import os as _os

        fake_umath = types.ModuleType("numpy._core._multiarray_umath")
        fake_umath.__cpu_baseline__ = ["X86_V2"]  # ty: ignore[missing-attribute]
        fake_umath.__cpu_dispatch__ = ["X86_V3", "X86_V4"]  # ty: ignore[missing-attribute]
        fake_umath.__cpu_features__ = {  # ty: ignore[missing-attribute]
            "X86_V3": True,
            "X86_V4": True,
            "AVX512F": True,
        }
        with (
            patch.dict(sys.modules, {"numpy._core._multiarray_umath": fake_umath}),
            patch.dict(_os.environ, {"NPY_DISABLE_CPU_FEATURES": "AVX512F"}),
        ):
            self.assertEqual(_numpy_simd_extensions(), "X86_V2+X86_V3+X86_V4 (disabled: AVX512F)")
            self.assertIn("(disabled: AVX512F)", benchmark_mode_line())

    def test_tuple_shapes_and_missing_feature_key_name_their_level(self) -> None:
        """Tuple baseline/dispatch and a missing feature key name a level.

        Mirrors ``tests/test_bench.py``: only a list/tuple of strings
        over a dict names a level, so tuple shapes name theirs (the
        dispatch entry with no ``__cpu_features__`` key is
        baseline-only) instead of degrading to unavailable, while a
        ``None`` baseline or features names unavailable, never a
        crash out of ``_numpy_simd_extensions``. A tuple-hostile
        reshape of the private numpy dicts must not silently lose
        (or garble) the shipped-level naming a saved figure carries.
        """
        unavailable = "unavailable (numpy import failed; decides nothing)"
        cases = (
            (("X86_V2",), ("X86_V3",), {"X86_V3": True}, "X86_V2+X86_V3"),
            (["X86_V2"], ["X86_V3"], {}, "X86_V2"),
            (None, [], {}, unavailable),
            (["X86_V2"], [], None, unavailable),
        )
        for baseline, dispatch, features, want in cases:
            with self.subTest(baseline=baseline, dispatch=dispatch, want=want):
                fake_umath = types.ModuleType("numpy._core._multiarray_umath")
                fake_umath.__cpu_baseline__ = baseline  # ty: ignore[missing-attribute]
                fake_umath.__cpu_dispatch__ = dispatch  # ty: ignore[missing-attribute]
                fake_umath.__cpu_features__ = features  # ty: ignore[missing-attribute]
                with patch.dict(sys.modules, {"numpy._core._multiarray_umath": fake_umath}):
                    self.assertEqual(_numpy_simd_extensions(), want)


if __name__ == "__main__":
    unittest.main()
