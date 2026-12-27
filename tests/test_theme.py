"""Unit tests for the output palette."""

import unittest

from rich.color import Color

from resembl.theme import LIGHT, RICH_STYLES, TERMINAL


class TestTheme(unittest.TestCase):
    """Tests for the color decisions in ``resembl.theme``."""

    def test_palettes_share_the_same_roles(self):
        """LIGHT and TERMINAL carry the same role keys, all renderable."""
        self.assertEqual(set(LIGHT), set(TERMINAL))
        # An emptied palette would loop over nothing and pass while
        # every role renders unstyled: refuse the vacuous case by name.
        self.assertGreater(len(LIGHT), 0, "LIGHT palette is empty")
        self.assertGreater(len(TERMINAL), 0, "TERMINAL palette is empty")
        # Check each palette separately: ``{**LIGHT, **TERMINAL}`` keeps
        # only the TERMINAL value for a shared role, so a LIGHT value
        # mutated to a non-hex string passed while claiming renderable.
        for palette_name, palette in (("LIGHT", LIGHT), ("TERMINAL", TERMINAL)):
            for name, hex_value in palette.items():
                Color.parse(hex_value)
                self.assertTrue(hex_value.startswith("#"), f"{palette_name}.{name}={hex_value!r}")

    def test_rich_styles_map_stock_names_onto_terminal_palette(self):
        """RICH_STYLES resolves a stock name to a TERMINAL hex, yellow to the warning color."""
        # An emptied mapping would loop over nothing and pass.
        self.assertGreater(len(RICH_STYLES), 0, "RICH_STYLES is empty")
        terminal_hexes = set(TERMINAL.values())
        for style_name, style_value in RICH_STYLES.items():
            if style_name.startswith(("bar.", "progress.")) and style_value == "none":
                continue
            hex_part = style_value.replace("bold ", "").strip()
            if "yellow" in style_name:
                self.assertEqual(hex_part, TERMINAL["warn"], style_name)
            self.assertIn(hex_part, terminal_hexes, f"{style_name}={style_value!r}")
        # Both bold spellings exist for every base name.
        for base in ("green", "cyan", "blue", "magenta", "yellow", "red"):
            self.assertIn(base, RICH_STYLES)
            self.assertIn(f"bold {base}", RICH_STYLES)
            self.assertIn(f"{base} bold", RICH_STYLES)


if __name__ == "__main__":
    unittest.main()
