"""Building retheme's own themes."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from importlib import resources

from retheme import layout, paths, store
from retheme.build import (
    aurorae, colorscheme, decoration, editors, fontconfig, konsole, kvantum, package, panels, plasmastyle,
    preview, wallpaper,
)  # fmt: skip
from retheme.layers import Content, Layer, Wallpaper, sort
from retheme.parts import BAR, PARTS
from retheme.theme import Theme, themes

KATE = "data/org.kde.syntax-highlighting/themes"
#: how many themes are built at the same time
JOBS = min(os.cpu_count() or 1, 6)


def files(t: Theme) -> dict[str, bytes]:
    """Every file of a theme for KDE's folders, by portable name. Names and texts mention the
    version as ``paths.VERSION``, as it is made from them."""
    out = {f"data/color-schemes/{t.scheme}.colors": colorscheme.text(t).encode()}
    for folder, parts in (
        (f"config/Kvantum/{t.asset}", kvantum.build(t)),
        (f"config/Kvantum/{t.dolphin}", kvantum.build_dolphin(t)),
        (f"data/aurorae/themes/{t.asset}", {} if decoration.wanted(t) else aurorae.build(t)),
        (f"data/kwin/decorations/{t.asset}", decoration.build(t)),
        (f"data/plasma/desktoptheme/{t.asset}", plasmastyle.build(t) | panels.build(t)),
        (f"data/plasma/look-and-feel/{t.package}", package.build(t)),
    ):
        out |= {f"{folder}/{name}": text.encode() for name, text in parts.items()}
    for folder, pictures in (
        (f"data/plasma/look-and-feel/{t.package}", preview.build(t)),
        (f"data/wallpapers/{t.asset}", wallpaper.build(t)),
    ):
        out |= {f"{folder}/{name}": content for name, content in pictures.items()}
    out[f"data/konsole/{t.terminal}.colorscheme"] = konsole.scheme(t).encode()
    out[f"data/konsole/{t.terminal}.profile"] = konsole.profile(t).encode()
    out[f"{KATE}/{t.asset}.theme"] = editors.kate(t).encode()
    return out | fonts(t)


def fonts(t: Theme) -> dict[str, bytes]:
    """What several themes share: fonts with their licences and credits, and the rule for
    how they are drawn."""
    if not t.recipe.fonts:
        return {}
    source = resources.files("retheme").joinpath("data/fonts")
    texts = sorted(f.name for f in source.iterdir() if f.name.endswith((".txt", ".md")))
    out = {f"data/fonts/retheme/{name}": source.joinpath(name).read_bytes()
           for name in (*t.recipe.fonts, *texts)}  # fmt: skip
    return out | {f"config/fontconfig/conf.d/{fontconfig.FILE}": fontconfig.rule().encode()}


def manifest(t: Theme) -> Layer:
    """The theme without its files."""
    parts = sort(package.settings(t))
    parts["look.colors"].package = t.package
    image = f"file://{paths.data() / 'wallpapers' / t.asset}/"
    parts["look.wallpaper"] = Content(wallpapers=[Wallpaper(0, "org.kde.image", {"Image": image})])
    parts["panels"] = Content(panels.settings(t))
    parts[BAR] = Content(personal=layout.value(panels.menus(t)))
    return Layer(t.id, {p: parts[p] for p in PARTS if p in parts}, "builtin", t.name,
                 family=store.RETHEME)  # fmt: skip


def installed() -> list[str]:
    return [t for t in themes() if store.newest(t)]


def build(names: Iterable[str]) -> Iterator[tuple[str, dict[str, bytes]]]:
    """The files of these themes, several at a time: drawing them takes most of the time."""
    names = list(names)
    if len(names) < 3 or JOBS < 2:
        yield from ((n, _build(n)) for n in names)
        return
    with ProcessPoolExecutor(min(JOBS, len(names))) as pool:
        yield from zip(names, pool.map(_build, names), strict=True)


def _build(name: str) -> dict[str, bytes]:
    return files(themes()[name])


def version(t: Theme, content: dict[str, bytes]) -> Layer:
    """The theme with these files, not stored yet."""
    layer = manifest(t)
    layer.assets = {name: hashlib.sha256(data).hexdigest() for name, data in content.items()}
    return layer


def install(t: Theme, content: dict[str, bytes] | None = None) -> tuple[Layer, bool]:
    """Keep the theme as this version of retheme builds it. Returns it, and whether it is new.
    Never replaces a file in KDE's folders that retheme did not write."""
    content = content or files(t)
    layer = version(t, content)
    new = store.add(layer, content)
    v = store.get(layer.ref)
    if v is None:
        raise store.StoreError(f"{t.id} could not be stored")
    try:
        store.place(v)
    except store.StoreError:
        if new:
            store.remove([v.ref])
        raise
    return v, new


def known(v: Layer) -> bool:
    """Whether some release of retheme built this version. (0.1 kept no record.)"""
    return v.hash in record().get(v.name, {})


def record() -> dict[str, dict[str, str]]:
    """Theme -> the hashes of its versions, oldest first -> the release they came with. Kept by
    ``tools/record_versions.py``."""
    file = resources.files("retheme").joinpath("data/versions.json")
    return json.loads(file.read_text(encoding="utf-8"))
