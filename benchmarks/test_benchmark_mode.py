"""``benchmark_mode_line`` names the ISA level beside every figure.

The script figures are wall times over numpy batch lanes (dispatched
at runtime by the wheel); without the arch and the enabled SIMD
extensions named, a figure timed on AVX-512 reads as the shipped
level's. ``tests/test_bench.py`` names them for the pytest-benchmark
figures; the bulk scripts (``benchmark.py`` / ``benchmark_scale.py``)
publish theirs through ``benchmark_mode_line``, so it has to name
them too — and say the shipped level is undeclared (no
``-march``/target flag in tree), mirroring ``test_bench.py``.
"""

import platform
import sys
import types
import unittest
from unittest.mock import patch

from benchmarks.benchmark import _numpy_simd_extensions, benchmark_mode_line


class TestBenchmarkModeLine(unittest.TestCase):
    """The mode line carries arch, SIMD extensions and the level caveat."""

    def test_line_names_arch_and_numpy_simd_level(self) -> None:
        line = benchmark_mode_line()
        self.assertIn(f"arch {platform.machine()}", line)
        self.assertIn(f"numpy SIMD runtime {_numpy_simd_extensions()}", line)
        self.assertIn("shipped ISA level undeclared", line)
        self.assertIn("numpy wheel dispatch is runtime", line)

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
                    self.assertEqual(_numpy_simd_extensions(), "unavailable (numpy import failed)")
                    self.assertIn(
                        "numpy SIMD runtime unavailable (numpy import failed)",
                        benchmark_mode_line(),
                    )

    def test_enabled_features_sorted_and_empty_is_none(self) -> None:
        """Enabled extensions ride sorted; none enabled reads ``none``."""
        cases = (
            ({"SSE2": True, "AVX2": True, "AVX512F": False}, "AVX2,SSE2"),
            ({"SSE2": False}, "none"),
            ({}, "none"),
        )
        for features, want in cases:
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
                    self.assertEqual(_numpy_simd_extensions(), want)


if __name__ == "__main__":
    unittest.main()
