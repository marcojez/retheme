"""The README's picture of themes on top of each other: up to date, and what retheme does."""

import re
import runpy
from pathlib import Path

import pytest

from retheme import tweaks
from retheme.layers import Content, Layer, stack
from retheme.parts import PARTS

ROOT = Path(__file__).parents[1]
DIAGRAM = runpy.run_path(str(ROOT / "tools/diagram.py"))
CALLED = {
    "colours": "look.colors", "title bars": "look.titlebars.style", "wallpaper": "look.wallpaper", "icons": "look.icons",
    "fonts": "look.fonts.interface", "menus": "menubar", "panels": "panels", "shortcuts": "shortcuts.windows",
}  # fmt: skip


@pytest.mark.parametrize("page", DIAGRAM["PAGES"])
def test_the_picture_is_up_to_date(page):
    """If not: tools/diagram.py"""
    assert (ROOT / f"docs/images/layers-{page}.svg").read_text(encoding="utf-8") == DIAGRAM["draw"](page)
    assert f"docs/images/layers-{page}.svg" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_the_picture_shows_what_retheme_does():
    assert set(CALLED) == set(DIAGRAM["PARTS"]) and set(CALLED.values()) <= set(PARTS)
    layers = [Layer(name=name, parts={CALLED[p]: Content() for p in has}).only(CALLED[p] for p in loaded)
              for name, _, _, has, loaded in DIAGRAM["LAYERS"]]  # fmt: skip
    result = stack(layers)
    for part, called in CALLED.items():
        assert result.parts[called] is layers[DIAGRAM["wins"](part)].parts[called]
    command = "retheme " + " ".join(layer.name for layer in layers[1:])
    assert command in (ROOT / "README.md").read_text(encoding="utf-8")


def test_the_readme_shows_what_is_built_in():
    """If a picture is missing: tools/pictures.sh"""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert all(f"| `{name}` |" in text for name in tweaks.ALL)
    shown = set(re.findall(r'src="docs/images/([^"]+[.]png)"', text))
    assert shown == {p.name for p in (ROOT / "docs/images").glob("*.png")}
    for name, command in re.findall(r'src="docs/images/([^"]+)[.]png"><br><code>(.*?)</code>', text):
        theme = re.search(rf"\[{name}\]=(\w+)", (ROOT / "tools/pictures.sh").read_text(encoding="utf-8"))[1]
        assert command == f"retheme {theme} {name}" and name in tweaks.ALL
