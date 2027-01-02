"""How large the clock in a panel is.

Plasma's clock takes its size in points and turns it into pixels with the screen's physical density. All
other text uses 96 dots per inch, whatever the screen has. So the same number of points is another size
on every screen, and never that of the text next to it: 12 points are 16 pixels in a menu, but 24 in the
clock of a laptop with 142 dots per inch.

A theme can say how many pixels it wants (``PIXELS``, next to the clock's own settings, where Plasma does
not mind it). Loading then writes the points that come closest on this screen, and notes these and the theme's own
(``POINTS``). Reading gives the theme's own again, as long as nobody chose another size in Plasma since. Older
versions of retheme use the points that are in the theme.

A layout that goes with any theme cannot know how many pixels that is. It says ``TEXT`` instead, and gets a clock as
large and as bold as the letters in menus, whatever the font is. This clock also follows when only the font changes.
"""

from __future__ import annotations

import contextlib
import functools
import json
import math
import os
import re
import subprocess
from collections.abc import Mapping
from typing import NamedTuple

from retheme.personal import Layout

PLUGIN = "org.kde.plasma.digitalclock"
SIZE, USUAL = "fontSize", "10"  # Plasma does not write down what is usual
PIXELS, POINTS = "rethemePixels", "rethemePoints"
TEXT = "text"  # in place of a number of pixels
WEIGHT, REGULAR = "fontWeight", "400"  # which Plasma does not write down either
_WIDGET = re.compile(r"(Containments\]\[\d+)\]\[Applets\]\[\d+")


class Letters(NamedTuple):
    """Those in menus: how many pixels high, and how bold. If no font is chosen, Plasma's has 10 points."""

    pixels: int = 13
    weight: str = REGULAR


USUAL_LETTERS = Letters()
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


def letters(font: str | None) -> Letters:
    """From how Qt writes a font down: ``Noto Sans,10,-1,5,400,…``, which is its name, points or pixels, and weight."""
    _, points, pixels, _, weight, *_ = (font or "").split(",") + [""] * 5
    size = USUAL_LETTERS.pixels
    with contextlib.suppress(ValueError, OverflowError):
        if int(pixels or 0) > 0:
            size = int(pixels)
        elif float(points) > 0:
            size = round(float(points) * 96 / 72)
    # (below 100, it is from Qt 5, which counted otherwise)
    return Letters(size, weight if weight.isdecimal() and 100 <= int(weight) <= 1000 else REGULAR)


def follows(layout: Layout) -> bool:
    """Whether it has a clock that is as large as the text in menus."""
    return any(layout[group][PIXELS] == TEXT for group, _ in _clocks(layout))


def refitted(layout: Layout, text: Letters) -> Layout:
    """The layout as it is now, with clocks of that kind like the text that will be."""
    now, out = themed(layout), dict(layout)
    fresh = fitted(now, text)
    return out | {group: fresh[group] for group, _ in _clocks(now) if now[group][PIXELS] == TEXT}


def fitted(layout: Layout, text: Letters = USUAL_LETTERS) -> Layout:
    """A theme's layout with its clocks as large on this screen as it wants them. ``text``: the letters in menus."""
    found = _clocks(layout)
    if not found:
        return layout
    screens, out = densities(), dict(layout)
    for group, screen in found:
        pixels, own = out[group][PIXELS] or "", out[group].get(SIZE) or ""
        size, note, bold = own, "", {}
        if pixels == TEXT:
            pixels = str(text.pixels)
            if WEIGHT not in out[group]:  # without one, some fonts give their thinnest letters
                bold, note = {WEIGHT: text.weight}, f" {text.weight}"
        if screens and pixels.isdecimal() and 0 < int(pixels) < 1000:
            size = str(points(int(pixels), screens[min(screen, len(screens) - 1)]))
        out[group] = out[group] | {SIZE: size, POINTS: f"{size} {own}{note}"} | bold
    return out


def themed(layout: Layout) -> Layout:
    """The other way: the layout as the theme has it. A size that somebody chose since then is their own."""
    out = dict(layout)
    for group, _ in _clocks(layout):
        keys = dict(out[group])
        if note := keys.pop(POINTS, None):
            size, own, weight = _noted(note)
            if keys.get(SIZE, USUAL) == size:
                keys[SIZE] = own
                if keys.get(WEIGHT, REGULAR) == weight:
                    keys.pop(WEIGHT, None)
            else:
                del keys[PIXELS]
            out[group] = keys
    return out


def _noted(note: str) -> tuple[str, str, str]:
    """What loading gave a clock: the points, those of the theme, and the weight if that is the text's."""
    size, own, weight, *_ = [*note.split(" "), "", ""]
    return size, own, weight


def kept(keys: Mapping[str, str | None], own: str | None) -> bool:
    """Whether a clock still is as loading made it, for a theme with this size."""
    size, before, weight = _noted(keys.get(POINTS) or "")
    return (PIXELS in keys and POINTS in keys and (size, before) == (keys.get(SIZE, USUAL), own or "")
            and weight in ("", keys.get(WEIGHT, REGULAR)))  # fmt: skip
