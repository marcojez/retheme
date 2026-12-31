"""How large the clock in a panel is.

Plasma's clock takes its size in points and turns it into pixels with the screen's physical density. All
other text uses 96 dots per inch, whatever the screen has. So the same number of points is another size
on every screen, and never that of the text next to it: 12 points are 16 pixels in a menu, but 24 in the
clock of a laptop with 142 dots per inch.

A theme can say how many pixels it wants (``PIXELS``, next to the clock's own settings, where Plasma does
not mind it). Loading then writes the points that come closest on this screen, and notes these and the theme's own
(``POINTS``). Reading gives the theme's own again, as long as nobody chose another size in Plasma since. Older
versions of retheme use the points that are in the theme.
"""

from __future__ import annotations

import functools
import json
import math
import os
import re
import subprocess
from collections.abc import Mapping

from retheme.personal import Layout

PLUGIN = "org.kde.plasma.digitalclock"
SIZE, USUAL = "fontSize", "10"  # Plasma does not write down what is usual
PIXELS, POINTS = "rethemePixels", "rethemePoints"
_WIDGET = re.compile(r"(Containments\]\[\d+)\]\[Applets\]\[\d+")
#: what Qt takes for a screen that does not say how large it is
UNKNOWN = 100.0


def points(pixels: int, density: float) -> int:
    """The whole points, since Plasma takes no others, that come closest. Of two, the larger: most panels
    are so thin that they limit the clock, and then it is right."""
    return min(range(1, 2 * pixels + 1), key=lambda p: (abs(round(p / 72 * density) - pixels), -p))


@functools.cache
def densities() -> tuple[float, ...]:
    """Dots per inch of the screens, in Plasma's order. Empty if nobody can say."""
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        return ()  # the program would crash
    try:
        out = subprocess.run(["kscreen-doctor", "-j"], capture_output=True, text=True, timeout=5)
        screens = [s for s in json.loads(out.stdout)["outputs"] if s.get("enabled") and s.get("connected", True)]
        return tuple(_density(s) for s in sorted(screens, key=lambda s: s.get("priority") or 99))
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return ()


def _density(screen: dict) -> float:
    """By the diagonals, so that it does not matter how a screen is turned."""
    size = next((m["size"] for m in screen.get("modes", ()) if m["id"] == screen.get("currentModeId")), screen["size"])
    wide, high = (float(size[k]) / float(screen.get("scale") or 1) for k in ("width", "height"))
    mm = [float((screen.get("sizeMM") or {}).get(k) or 0) for k in ("width", "height")]
    return math.hypot(wide, high) / math.hypot(*mm) * 25.4 if min(mm) > 0 else UNKNOWN  # KWin says -1 if it does not know


def _clocks(layout: Layout) -> list[tuple[str, int]]:
    """The groups with clocks' settings, and the screen each is on."""
    out = []
    for group, keys in layout.items():
        match = _WIDGET.fullmatch(group)
        if match and keys.get("plugin") == PLUGIN:
            screen = layout.get(match[1], {}).get("lastScreen") or "0"
            out += [(g, max(int(screen), 0)) for g in layout if g.startswith(f"{group}][") and PIXELS in layout[g]]
    return out


def fitted(layout: Layout) -> Layout:
    """A theme's layout with its clocks as large on this screen as it wants them."""
    found = _clocks(layout)
    if not found:
        return layout
    screens, out = densities(), dict(layout)
    for group, screen in found:
        pixels, own = out[group][PIXELS] or "", out[group].get(SIZE) or ""
        size = own
        if screens and pixels.isdecimal() and 0 < int(pixels) < 1000:
            size = str(points(int(pixels), screens[min(screen, len(screens) - 1)]))
        out[group] = out[group] | {SIZE: size, POINTS: f"{size} {own}"}
    return out


def themed(layout: Layout) -> Layout:
    """The other way: the layout as the theme has it. A size that somebody chose since then is their own."""
    out = dict(layout)
    for group, _ in _clocks(layout):
        keys = dict(out[group])
        if note := keys.pop(POINTS, None):
            size, _, own = note.partition(" ")
            if keys.get(SIZE, USUAL) == size:
                keys[SIZE] = own
            else:
                del keys[PIXELS]
            out[group] = keys
    return out


def kept(keys: Mapping[str, str | None], own: str | None) -> bool:
    """Whether a clock still has the size that loading gave it, for a theme with this one."""
    return PIXELS in keys and keys.get(POINTS) == f"{keys.get(SIZE, USUAL)} {own or ''}"
