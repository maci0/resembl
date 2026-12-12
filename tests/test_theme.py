"""Unit tests for the output palette."""

import math
import unittest

from rich.color import Color

from resembl.theme import (
    ACCENT,
    LIGHT,
    RICH_STYLES,
    SCORE_STRONG,
    SCORE_WEAK,
    TERMINAL,
    score_color,
)


class TestTheme(unittest.TestCase):
    """Tests for the color decisions in ``resembl.theme``."""

    def test_score_color_tiers(self):
        """A score's color follows the tier boundaries, inclusive below.

        ``- 0.01`` is the human gap; ``nextafter`` is the float gap: the
        largest double strictly below the boundary must still read as
        the lower tier, so a computed score landing one ULP under 80.0
        (e.g. a hybrid sum whose exact value is 80) cannot flip tier
        on rounding alone. ``SCORE_STRONG - 0.01`` is 79.99, far from
        the boundary, and would pass even if the comparison were
        ``>`` on a rounded-to-2dp score.
        """
        self.assertEqual(score_color(SCORE_STRONG), "green")
        self.assertEqual(score_color(100.0), "green")
        self.assertEqual(score_color(SCORE_STRONG - 0.01), "yellow")
        self.assertEqual(score_color(math.nextafter(SCORE_STRONG, -math.inf)), "yellow")
        self.assertEqual(score_color(SCORE_WEAK), "yellow")
        self.assertEqual(score_color(SCORE_WEAK - 0.01), "red")
        self.assertEqual(score_color(math.nextafter(SCORE_WEAK, -math.inf)), "red")
        self.assertEqual(score_color(0.0), "red")

    def test_score_color_covers_the_whole_scale(self):
        """Every score in 0-100 maps to its spec tier, not just any tier.

        Membership in {green, yellow, red} alone would pass a wrong
        interior tier (e.g. 60.0 reading green): the sweep pins the
        tier each hundredth must take. The expected tier is computed
        in integer hundredths (8000 / 5000), not by re-running the
        float ``>= SCORE_STRONG`` comparison under test: an oracle
        sharing the implementation's constants and float division
        adapts to a wrong threshold (8.0 for 80.0) or a binary-float
        boundary slip and passes the mutated implementation. The
        input score still arrives as ``hundredths / 100``, the same
        double a caller formatting to two decimals produces.
        """
        # Tier counts and per-score tiers pin the whole sweep:
        # green/yellow/red totals must match the thresholds exactly,
        # and any mis-tiered interior score moves a count and fails
        # its per-score assertion. Boundaries are pinned precisely
        # in test_score_color_tiers.
        counts = {"green": 0, "yellow": 0, "red": 0}
        for hundredths in range(10001):
            score = hundredths / 100
            expected = "green" if hundredths >= 8000 else "yellow" if hundredths >= 5000 else "red"
            actual = score_color(score)
            self.assertEqual(actual, expected, f"score {score}")
            counts[actual] += 1
        strong_h = round(SCORE_STRONG * 100)
        weak_h = round(SCORE_WEAK * 100)
        self.assertEqual(counts["green"], 10001 - strong_h)
        self.assertEqual(counts["yellow"], strong_h - weak_h)
        self.assertEqual(counts["red"], weak_h)

    def test_score_color_nonfinite_and_out_of_range(self):
        """Non-finite / out-of-range scores clamp to the nearest tier.

        Production callers feed ``score_hybrid`` output, which is validated
        to [0, 100]; a NaN must not silently read as a strong green match
        and an out-of-range number must not upgrade beyond its tier.
        """
        self.assertEqual(score_color(float("nan")), "red")
        self.assertEqual(score_color(float("inf")), "green")
        self.assertEqual(score_color(float("-inf")), "red")
        self.assertEqual(score_color(-1.0), "red")
        self.assertEqual(score_color(101.0), "green")
        self.assertNotEqual(score_color(math.nan), "green")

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
        """RICH_STYLES resolves every stock name to a TERMINAL hex."""
        # An emptied mapping would loop over nothing and pass.
        self.assertGreater(len(RICH_STYLES), 0, "RICH_STYLES is empty")
        terminal_hexes = set(TERMINAL.values())
        for style_name, style_value in RICH_STYLES.items():
            hex_part = style_value.replace("bold ", "").strip()
            self.assertIn(hex_part, terminal_hexes, f"{style_name}={style_value!r}")
        # Both bold spellings exist for every base name.
        for base in ("green", "cyan", "blue", "magenta", "yellow", "red"):
            self.assertIn(base, RICH_STYLES)
            self.assertIn(f"bold {base}", RICH_STYLES)
            self.assertIn(f"{base} bold", RICH_STYLES)

    def test_accent_is_a_renderable_color(self):
        """The accent is a hex rich can paint, not a typo it silently drops."""
        self.assertEqual(Color.parse(ACCENT).name.lower(), ACCENT.lower())


if __name__ == "__main__":
    unittest.main()
