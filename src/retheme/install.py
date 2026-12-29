"""Building the themes and putting their files where KDE looks for them."""

from __future__ import annotations

import json
import shutil
import subprocess
from importlib import resources
from pathlib import Path

from retheme import paths
from retheme.build import (
    aurorae, colorscheme, decoration, fontconfig, konsole, kvantum, package, plasmastyle, preview,
    wallpaper,
)  # fmt: skip
from retheme.kconfig import write_atomic
from retheme.layers import FILE, OLD_FILE, Content, Layer, Wallpaper, sort
from retheme.parts import PARTS
from retheme.theme import Theme


class InstallError(RuntimeError):
    pass


def files(t: Theme) -> dict[Path, bytes]:
    """Every file of a theme, by destination."""
    data, config = paths.data(), paths.config()
    out: dict[Path, bytes] = {data / f"color-schemes/{t.scheme}.colors":
                              colorscheme.text(t).encode()}  # fmt: skip
    for folder, parts in (
        (config / "Kvantum" / t.asset, kvantum.build(t)),
        (config / "Kvantum" / t.dolphin, kvantum.build_dolphin(t)),
        (data / "aurorae/themes" / t.asset, aurorae.build(t)),
        (data / "kwin/decorations" / t.asset, decoration.build(t)),
        (data / "plasma/desktoptheme" / t.asset, plasmastyle.build(t)),
        (data / "plasma/look-and-feel" / t.package, package.build(t)),
    ):
        out |= {folder / name: text.encode() for name, text in parts.items()}
    out |= {data / "plasma/look-and-feel" / t.package / k: v for k, v in preview.build(t).items()}
    out |= {data / "wallpapers" / t.asset / k: v for k, v in wallpaper.build(t).items()}
    out[data / f"konsole/{t.asset}.colorscheme"] = konsole.scheme(t).encode()
    out[data / f"konsole/{t.asset}.profile"] = konsole.profile(t).encode()
    return out


def shared(t: Theme) -> dict[Path, bytes]:
    """Files several themes use: fonts and the rule for pixel fonts."""
    source = resources.files("retheme").joinpath("data/fonts")
    out = {paths.data() / "fonts/retheme" / f: source.joinpath(f).read_bytes()
           for f in t.recipe.fonts}  # fmt: skip
    if t.recipe.fonts:
        out[paths.config() / "fontconfig/conf.d" / fontconfig.FILE] = fontconfig.rule().encode()
    return out


def manifest(t: Theme) -> Layer:
    parts = sort(package.settings(t))
    parts["look.colors"].package = t.package
    image = f"file://{paths.data() / 'wallpapers' / t.asset}/"
    parts["look.wallpaper"] = Content(wallpapers=[Wallpaper(0, "org.kde.image", {"Image": image})])
    return Layer(t.id, {p: parts[p] for p in PARTS if p in parts}, "builtin", t.name)


def _record(theme_id: str) -> Path:
    return paths.installed() / theme_id


def installed() -> list[str]:
    return sorted(p.parent.name for p in paths.installed().glob("*/files.json"))


def _owned(theme_id: str) -> dict[str, list[str]]:
    file = _record(theme_id) / "files.json"
    return json.loads(file.read_text()) if file.exists() else {"files": [], "shared": []}


def owned(theme_id: str) -> list[str]:
    """Every file an installed theme has, the shared ones included."""
    return [path for paths_ in _owned(theme_id).values() for path in paths_]


def install(t: Theme) -> int:
    """Install or update a theme; returns the number of files. Never replaces a file
    retheme did not write."""
    own, common = files(t), shared(t)
    before = _owned(t.id)
    ours = set(before["files"]).union(*(_owned(i)["shared"] for i in (*installed(), t.id)))
    clash = [p for p in (*own, *common) if p.exists() and str(p) not in ours]
    if clash:
        raise InstallError(f"{clash[0]} exists and is not retheme's; nothing was installed")
    record = _record(t.id)
    # recorded first, so an interrupted installation can still be removed
    listing = {"files": sorted(map(str, own)), "shared": sorted(map(str, common))}
    both = {k: sorted({*listing[k], *before[k]}) for k in listing}
    write_atomic(record / "files.json", (json.dumps(both, indent=1) + "\n").encode())
    for path, content in {**own, **common}.items():
        write_atomic(path, content)
    others = set().union(*(_owned(i)["shared"] for i in installed() if i != t.id))
    _remove(set(before["files"]) - set(listing["files"]))
    _remove(set(before["shared"]) - set(listing["shared"]) - others)
    write_atomic(record / FILE, manifest(t).dump().encode())
    (record / OLD_FILE).unlink(missing_ok=True)
    write_atomic(record / "files.json", (json.dumps(listing, indent=1) + "\n").encode())
    if any(p.suffix == ".ttf" for p in common):
        subprocess.run(["fc-cache", str(paths.data() / "fonts/retheme")], check=False, timeout=60)
    return len(own) + len(common)


def uninstall(theme_id: str) -> int:
    if theme_id not in installed():
        raise InstallError(f"{theme_id} is not installed")
    owned = _owned(theme_id)
    others = set().union(*(_owned(i)["shared"] for i in installed() if i != theme_id))
    gone = set(owned["files"]) | (set(owned["shared"]) - others)
    _remove(gone)
    shutil.rmtree(_record(theme_id))
    return len(gone)


def _remove(names: set[str]) -> None:
    """Delete files, then the folders that this leaves empty."""
    keep = {paths.data(), paths.config(), Path.home()}
    for name in sorted(names):
        path = Path(name)
        path.unlink(missing_ok=True)
        for folder in path.parents:
            if folder in keep or folder.parent in keep or any(folder.iterdir()):
                break
            folder.rmdir()
