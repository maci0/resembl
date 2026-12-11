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
import unittest

from benchmarks.benchmark import _numpy_simd_extensions, benchmark_mode_line


class TestBenchmarkModeLine(unittest.TestCase):
    """The mode line carries arch, SIMD extensions and the level caveat."""

    def test_line_names_arch_and_numpy_simd_level(self) -> None:
        line = benchmark_mode_line()
        self.assertIn(f"arch {platform.machine()}", line)
        self.assertIn(f"numpy SIMD runtime {_numpy_simd_extensions()}", line)
        self.assertIn("shipped ISA level undeclared", line)
        self.assertIn("numpy wheel dispatch is runtime", line)


if __name__ == "__main__":
    unittest.main()
