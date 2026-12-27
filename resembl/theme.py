"""The output palette, in one place.

Structure (column heads, labels) has no hue: a head is gray, a name is bold.
A color is a status. Green means a byte-identical result and nothing else, so
resembl, which measures similarity, never prints it: a finished command prints
in the terminal's own color, a warning label in the warning color, a failure in red.

The palettes are ``resembl.status_colors``, a copy of the shared relumea export
that ``brand-source.json`` records. Change them there, not here.
"""

from __future__ import annotations

from . import status_colors
from .status_colors import LIGHT, TERMINAL

__all__ = ["LIGHT", "RICH_STYLES", "TERMINAL"]

#: The shared styles, plus ``dim`` as the stub gray, because a terminal's own
#: faint text can fall under 4.5:1. A progress bar has no color: Rich's is green.
RICH_STYLES: dict[str, str] = {
    **status_colors.RICH_STYLES,
    "dim": TERMINAL["stub"],
    "bar.back": TERMINAL["stub"],
    "bar.complete": "none",
    "bar.finished": "none",
    "bar.pulse": "none",
    "progress.percentage": "none",
    "progress.remaining": "none",
    "progress.elapsed": "none",
}
