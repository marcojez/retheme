#!/usr/bin/env python3
"""Draw the README's picture of themes on top of each other, for GitHub's light and dark pages:
docs/images/layers-light.svg and layers-dark.svg. Run it again after changing something here."""

from pathlib import Path
from xml.sax.saxutils import quoteattr

OUT = Path(__file__).resolve().parents[1] / "docs/images"
PARTS = ("colours", "title bars", "wallpaper", "icons", "fonts", "menus", "panels", "shortcuts")
THEME = PARTS[:-1]  # what the default themes have
#: in the order they are loaded: name, what it is, its colour, its parts, and which of these are loaded
LAYERS = (
    ("your desktop", "as it is now", "", PARTS, PARTS),
    ("nord", "a whole theme", "#3b6fb6", THEME, THEME),
    ("win95:icons", "one part of another", "#b35900", THEME, ("icons",)),
    ("myfonts", "a small one of yours", "#8250df", ("fonts",), ("fonts",)),
    ("topmenu", "a tweak", "#bf3069", ("menus",), ("menus",)),
)
#: text, pale text, the slab of a layer, its edge, your desktop, text on that, and the themes' names as text on the page
PAGES = {
    "light": ("#1f2328", "#59636e", "#f6f8fa", "#d1d9e0", "#6e7781", "#ffffff", ("#3b6fb6", "#a65200", "#7c4ad9", "#bf3069")),
    "dark": ("#f0f6fc", "#9198a1", "#151b23", "#3d444d", "#656c76", "#ffffff", ("#79a7e8", "#e8964a", "#b794f6", "#f07ba8")),
}
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', 'Noto Sans Mono', monospace"
LEFT, CELL, GAP, HIGH, STEP = 190, 88, 6, 38, 58
WIDTH = LEFT + len(PARTS) * (CELL + GAP) + 10


def wins(part: str) -> int:
    """The last layer that loads it."""
    return max(i for i, (*_, loaded) in enumerate(LAYERS) if part in loaded)


def draw(page: str) -> str:
    ink, pale, slab, edge, own, on, names = PAGES[page]
    first = 84
    result = first + len(LAYERS) * STEP + 32
    height = result + HIGH + 66
    out = []

    def text(x: float, y: float, words: str, size: int, fill: str, font: str = SANS, more: str = "") -> None:
        out.append(f'<text x="{x:g}" y="{y:g}" font-family={quoteattr(font)} font-size="{size}" fill="{fill}" {more}>{words}</text>')

    def box(x: float, y: float, fill: str, kind: str, line: str = "", wide: int = CELL, high: int = HIGH) -> None:
        line = line or fill
        look = {
            "used": f'fill="{fill}"',
            "covered": f'fill="{fill}" fill-opacity="0.16" stroke="{line}" stroke-opacity="0.6" stroke-dasharray="4 3"',
            "left out": f'fill="none" stroke="{line}" stroke-opacity="0.45"',
        }[kind]
        out.append(f'<rect x="{x:g}" y="{y:g}" width="{wide}" height="{high}" rx="{high / 6:.0f}" {look}/>')
        if kind == "left out":
            r = max(high * 0.13, 3.5)
            a, b = x + (wide - high * 0.4 if wide == CELL else wide / 2), y + high / 2
            out.append(f'<path d="M{a - r:.1f} {b - r:.1f}l{2 * r:.1f} {2 * r:.1f}m0 {-2 * r:.1f}l{-2 * r:.1f} {2 * r:.1f}" '
                       f'stroke="{line}" stroke-opacity="0.8" stroke-width="2" stroke-linecap="round"/>')

    command = f'<tspan fill="{pale}">$ retheme</tspan>' + "".join(
        f' <tspan fill="{colour}">{name}</tspan>' for (name, *_), colour in zip(LAYERS[1:], names, strict=True))
    text(10, 24, command, 17, ink, MONO, 'font-weight="600" xml:space="preserve"')
    at = [LEFT + i * (CELL + GAP) for i in range(len(PARTS))]
    rows = [first + i * STEP for i in range(len(LAYERS))]
    for x, part in zip(at, PARTS, strict=True):
        text(x + CELL / 2, first - 17, part, 14, pale, more='text-anchor="middle"')
    for i, (y, (name, about, *_)) in enumerate(zip(rows, LAYERS, strict=True)):
        out.append(f'<rect x="1" y="{y - 7}" width="{WIDTH - 2}" height="{HIGH + 14}" rx="9" fill="{slab}" stroke="{edge}"/>')
        text(12, y + 16, name, 15, ink, MONO if i else SANS, 'font-weight="600"')
        text(12, y + 34, about, 13, pale)
    text(12, result + HIGH / 2 + 6, "What you get", 16, ink, more='font-weight="600"')
    for x, part in zip(at, PARTS, strict=True):
        winner, middle = wins(part), x + CELL / 2
        for i, y in enumerate(rows):
            _, _, colour, has, loaded = LAYERS[i]
            if part in has:
                box(x, y, colour or own, "used" if i == winner else "covered" if part in loaded else "left out", (pale, *names)[i])
        name, _, colour, *_ = LAYERS[winner]
        colour = colour or own
        out.append(f'<path d="M{middle:g} {rows[winner] + HIGH}V{result - 9}" stroke="{colour}" stroke-width="3" fill="none"/>'
                   f'<path d="M{middle:g} {result - 2}l-7 -10h14z" fill="{colour}"/>')
        box(x, result, colour, "used")
        text(middle, result + HIGH / 2 + 5, name.partition(":")[0] if winner else "as it was", 14, on, more='text-anchor="middle" font-weight="600"')
    y = height - 9
    for x, kind, words in ((LEFT, "covered", "covered by a theme that comes later"), (LEFT + 330, "left out", "left out, as only the icons were asked for")):
        box(x, y - 12, own, kind, pale, 26, 16)
        text(x + 35, y + 1, words, 13, pale)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}">\n'
            + "\n".join(out) + "\n</svg>\n")  # fmt: skip


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for page in PAGES:
        (OUT / f"layers-{page}.svg").write_text(draw(page), encoding="utf-8")
