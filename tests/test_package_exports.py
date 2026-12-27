"""The package's own export surface.

``resembl.__init__`` resolves exports lazily through ``__getattr__``, so a
name it does not list is invisible rather than broken at import time.  These
tests fail when a module is added to the tree and not registered there, and
when ``resembl-find``'s hand-copied find defaults drift from
``ResemblConfig``.
"""

import math
import unittest
from pathlib import Path

import resembl
from resembl.config import ResemblConfig
from resembl.find_client import _CFG_DEFAULTS

PACKAGE_DIR = Path(resembl.__file__).parent


def package_modules() -> set[str]:
    """Return the importable module names shipped in the package.

    ``__init__`` and ``__main__`` are the package itself and the ``python -m``
    shim, not names a caller reaches as ``resembl.<name>``.
    """
    return {path.stem for path in PACKAGE_DIR.glob("*.py") if not path.stem.startswith("_")}


class TestExportSurface(unittest.TestCase):
    """Tests for the lazily resolved names ``import resembl`` exposes."""

    def test_every_module_is_registered(self):
        """A new module in the tree is reachable as ``resembl.<name>``."""
        self.assertEqual(package_modules() - resembl.SUBMODULES, set())

    def test_registered_submodules_resolve(self):
        """Each registered name resolves, and is the module it claims to be."""
        for name in sorted(resembl.SUBMODULES):
            with self.subTest(name=name):
                module = getattr(resembl, name)
                self.assertEqual(module.__name__, f"resembl.{name}")

    def test_public_names_resolve(self):
        """Every name in ``__all__`` resolves to its owning module's object.

        ``assertIsNotNone`` passes a dispatch returning a placeholder;
        identity against ``resembl.core``/``resembl.models`` is the
        contract ``__getattr__`` promises.
        """
        # Hoist the two owner modules once: a per-name __import__ re-walks
        # the import lock + sys.modules lookup for every __all__ entry
        # (measured ~70x the hoisted attribute reads over the same sweep).
        import resembl.core
        import resembl.models

        owners = {"resembl.core": resembl.core, "resembl.models": resembl.models}
        for name in resembl.__all__:
            with self.subTest(name=name):
                resolved = getattr(resembl, name)
                self.assertIsNotNone(resolved, name)
                owner_name = "resembl.core" if name in resembl.CORE_EXPORTS else "resembl.models"
                owner = owners[owner_name]
                self.assertIs(resolved, getattr(owner, name), name)

    def test_unknown_name_raises(self):
        """An unregistered name is an error, not a silent None."""
        with self.assertRaises(AttributeError):
            _ = resembl.not_a_module

    def test_core_and_model_exports_cover_all(self):
        """Every ``__all__`` name is dispatched via CORE or MODEL_EXPORTS.

        ``__all__`` is the documented public surface; a name listed there
        but in neither dispatch set would raise AttributeError on access
        despite passing ``test_public_names_resolve``'s not-None check
        only if the lazy lookup were bypassed.
        """
        self.assertEqual(set(resembl.__all__), resembl.CORE_EXPORTS | resembl.MODEL_EXPORTS)
        self.assertEqual(resembl.CORE_EXPORTS & resembl.MODEL_EXPORTS, frozenset())
        self.assertEqual(len(resembl.__all__), len(set(resembl.__all__)))

    def test_status_colors_reexports_theme_palettes(self):
        """``theme`` passes the palettes on as they are."""
        from resembl import status_colors, theme

        self.assertIs(status_colors.LIGHT, theme.LIGHT)
        self.assertIs(status_colors.TERMINAL, theme.TERMINAL)
        # The CLI adds styles of its own and changes no shared one.
        self.assertLessEqual(status_colors.RICH_STYLES.items(), theme.RICH_STYLES.items())


class TestFindClientDefaults(unittest.TestCase):
    """``resembl-find`` answers on defaults without importing the config."""

    def test_defaults_mirror_resembl_config(self):
        """The client's copied defaults equal ``ResemblConfig``'s fields.

        The client stays off the config import graph deliberately, so the
        copy is what keeps it in step; nothing else would catch a change to a
        default, and a stale one silently changes which matches a query
        returns.
        """
        # One instance serves every field; constructing a fresh
        # ResemblConfig per field re-ran its whole defaults path
        # (env/config resolution) once per compared key.
        config = ResemblConfig()
        self.assertEqual(
            _CFG_DEFAULTS,
            {key: getattr(config, key) for key in _CFG_DEFAULTS},
        )

    def test_bounds_mirror_config_value_bounds(self):
        """``find_client._within_bounds`` enforces the same ranges as the config.

        The client cannot import ``resembl.config`` (it must stay
        stdlib-only), so its bounds are literals; this test is the only thing
        that fails when either side moves. Without it, a bound change in
        ``VALUE_BOUNDS`` would silently let out-of-range values leave the
        client (or be refused there while the server accepts them).
        """
        # ``math`` at module scope of the test: importing it inside the
        # per-key loop re-bound the same stdlib module for every bound.
        from resembl.config import VALUE_BOUNDS
        from resembl.find_client import _within_bounds

        for key, bounds in VALUE_BOUNDS.items():
            with self.subTest(key=key):
                # Step by one ulp (``math.nextafter``), not a fixed 1e-9:
                # an absolute epsilon pins nothing between the bound and
                # bound +/- 1e-9, so a client bound of 0.98 passed against
                # a config bound of 0.99 and wrongly refused the valid
                # threshold 0.985. One ulp is the tightest outside value
                # at every magnitude (at 4096 an ulp is ~9e-13, far below
                # 1e-9, so 4096 + 1e-9 would not be "just outside").

                # Just inside low and just inside high must pass.
                self.assertTrue(_within_bounds(key, bounds.low))
                if bounds.high_inclusive:
                    self.assertTrue(_within_bounds(key, bounds.high))
                elif bounds.high != float("inf"):
                    self.assertFalse(_within_bounds(key, bounds.high))
                    # One ulp inside an exclusive high must still pass:
                    # this is what pins the bound's exact value.
                    self.assertTrue(_within_bounds(key, math.nextafter(bounds.high, -math.inf)))
                # Just outside must fail.
                self.assertFalse(_within_bounds(key, math.nextafter(bounds.low, -math.inf)))
                if bounds.high != float("inf"):
                    self.assertFalse(_within_bounds(key, math.nextafter(bounds.high, math.inf)))
                self.assertFalse(_within_bounds(key, float("nan")))
                self.assertFalse(_within_bounds(key, float("inf")))
                # A huge int overflows float conversion; except the one
                # unbounded-above key (``top_n``), it must read outside.
                if bounds.high != float("inf"):
                    self.assertFalse(_within_bounds(key, 10**400))
                    self.assertFalse(_within_bounds(key, -(10**400)))


if __name__ == "__main__":
    unittest.main()
