"""Finding what a look refers to: themes, icons, fonts."""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from retheme import paths
from retheme.kconfig import KFile
from retheme.parts import APPLETS
from retheme.layers import Layer, image_file


#: these come with Plasma, or everywhere
USUAL = re.compile(r"(?i)breeze|org\.kde\.|hicolor$|default$|adwaita$|noto sans|hack$|"
                   r"/usr/share/wallpapers/Next/?$")  # fmt: skip


@dataclass(frozen=True)
class Need:
    """Something a theme refers to by name, the files or folders that provide it, and the part
    it is for."""

    what: str
    name: str
    found: tuple[Path, ...]
    part: str = ""

    def __str__(self) -> str:
        return f"{self.what} “{self.name}”"


def icon_folder(name: str) -> Path | None:
    own = Path.home() / ".icons" / name
    return own if own.exists() else paths.find_data(f"icons/{name}")


def icon_theme(name: str) -> bool:
    return icon_folder(name) is not None


def linked(top: Path) -> set[Path]:
    """The icon themes next to this one that links in it lead to."""
    around, own = os.path.realpath(top.parent) + "/", os.path.realpath(top)
    found = set()
    for folder, folders, files in os.walk(top):
        for path in (f"{folder}/{n}" for n in (*folders, *files)):
            if os.path.islink(path) and (real := os.path.realpath(path)).startswith(around):
                found.add(top.parent / real.removeprefix(around).partition("/")[0])
    return {p for p in found if os.path.realpath(p) != own}


def _kvantum(name: str) -> Path | None:
    folders = (paths.config() / "Kvantum" / name, Path.home() / ".themes" / name / "Kvantum",
               paths.data() / "themes" / name / "Kvantum")  # fmt: skip
    # "MyThemeDark" may be the dark variant inside MyTheme's folder
    names = dict.fromkeys((name, name.removesuffix("#"), name.removesuffix("Dark")))
    own = (*folders, *(paths.config() / "Kvantum" / n for n in names))
    return next((f for f in own if f.exists()), None) or next(
        (p for n in names for find in (paths.find_data, paths.find_config)
         if (p := find(f"Kvantum/{n}"))), None
    )  # fmt: skip


@dataclass(frozen=True)
class Face:
    """A font file. Weight and slant are fontconfig's: 80 is regular, 200 bold; 0 upright,
    100 italic, 110 slanted. Variable fonts have no single weight."""

    path: Path
    weight: int | None = None
    slant: int = 0


#: Qt's weights and fontconfig's
WEIGHTS = {100: 0, 200: 40, 300: 50, 400: 80, 500: 100, 600: 180, 700: 200, 800: 205, 900: 210}


def font_files() -> dict[str, list[Face]]:
    """The installed font families and their files."""
    form = "%{file}\t%{weight}\t%{slant}\t%{family}\n"
    try:
        out = subprocess.run(["fc-list", "--format", form], capture_output=True, text=True,
                             timeout=30)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return {}
    found: dict[str, list[Face]] = {}
    for line in out.stdout.splitlines():
        file, weight, slant, families = line.split("\t", 3)
        face = Face(Path(file), int(weight) if weight.isdigit() else None,
                    int(slant) if slant.isdigit() else 0)  # fmt: skip
        for family in families.split(","):
            found.setdefault(family.strip(), []).append(face)
    return found


def families(files: Iterable[Path]) -> dict[Path, list[str]]:
    """The families in these font files, which need not be installed."""
    files = list(map(str, files))
    try:
        out = subprocess.run(["fc-scan", "--format", "%{file}\t%{family}\n", *files], capture_output=True,
                             text=True, timeout=30) if files else None  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return {}
    found: dict[Path, list[str]] = {}
    for line in out.stdout.splitlines() if out else ():
        file, _, names = line.partition("\t")
        found.setdefault(Path(file), []).extend(n.strip() for n in names.split(","))
    return found


def package(path: Path) -> str:
    """The package a file or folder is from, on systems that can tell."""
    try:
        out = subprocess.run(["dpkg-query", "-S", str(path).rstrip("/")], capture_output=True,
                             text=True, timeout=20)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return ""
    name = out.stdout.partition(":")[0]
    return name if out.returncode == 0 and "," not in name else ""


def _faces(faces: list[Face], weights: set[int]) -> tuple[Path, ...]:
    """The files programs will ask for: regular and bold, upright and italic, and the weights
    in the settings. Some families have dozens more."""
    wanted = {80, 200, *(WEIGHTS[min(WEIGHTS, key=lambda q: abs(q - w))] for w in weights)}
    leaning = 100 if any(f.slant == 100 for f in faces) else 110
    kept = [f.path for f in faces
            if f.weight is None or (f.weight in wanted and f.slant in (0, leaning))]  # fmt: skip
    return tuple(dict.fromkeys(kept or [f.path for f in faces]))


def _fonts(texts: Iterable[tuple[str, str | None]],
           have: dict[str, list[Face]] | None = None) -> Iterator[Need]:  # fmt: skip
    """The families in Qt's font descriptions ("Name,10,-1,5,400,0,..."), with their parts."""
    wanted: dict[str, set[int]] = {}
    parts: dict[str, str] = {}
    for part, text in texts:
        family, *rest = (text or "").split(",")
        if family:
            weight = rest[3] if len(rest) > 3 else ""
            wanted.setdefault(family, set()).update({int(weight)} if weight.isdigit() else ())
            parts.setdefault(family, part)
    have = have if have is not None else font_files() if wanted else {}
    for family in sorted(wanted):
        yield Need("font", family, _faces(have.get(family, []), wanted[family]), parts[family])


def _applet(name: str) -> Path | None:
    """Panel widgets are packages, or Qt plugins for the ones that come with Plasma."""
    return paths.find_data(f"plasma/plasmoids/{name}") or next(
        (p for lib in ("lib", "lib64", "lib/*")
         for p in Path("/usr").glob(f"{lib}/qt6/plugins/plasma/applets/{name}.so")), None
    )  # fmt: skip


def kate_colours(name: str) -> Path | None:
    """A colour theme of the user's. Its file may be called anything."""
    for path in (p for folder in paths.own_data()
                 for p in sorted(folder.glob("org.kde.syntax-highlighting/themes/*.theme"))):  # fmt: skip
        try:
            if json.loads(path.read_text(encoding="utf-8"))["metadata"]["name"] == name:
                return path
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def _data(folder: str, suffix: str = "") -> Callable[[str], Path | None]:
    return lambda name: paths.find_data(f"{folder}/{name}{suffix}")


def needs(s: Layer, *, fonts: bool = True,
          have: dict[str, list[Face]] | None = None) -> Iterator[Need]:  # fmt: skip
    """What ``s`` cannot do without. ``have``: the installed fonts, if they are known."""

    def need(part: str, what: str, name: str | None,
             find: Callable[[str], Path | None]) -> Iterator[Need]:  # fmt: skip
        if name and part in s.parts:
            path = find(name)
            yield Need(what, name, (path,) if path else (), part)

    yield from need("look.colors", "Global Theme", s.value("kdeglobals", "KDE", "LookAndFeelPackage"),
                    _data("plasma/look-and-feel"))  # fmt: skip
    yield from need("look.colors", "colour scheme", s.value("kdeglobals", "General", "ColorScheme"),
                    _data("color-schemes", ".colors"))  # fmt: skip
    yield from need("look.panelstyle", "Plasma style", s.value("plasmarc", "Theme", "name"),
                    _data("plasma/desktoptheme"))  # fmt: skip
    yield from need("look.icons", "icon theme", s.value("kdeglobals", "Icons", "Theme"), icon_folder)
    yield from need("look.pointer.theme", "pointer theme",
                    s.value("kcminputrc", "Mouse", "cursorTheme"), icon_folder)  # fmt: skip
    style = s.value("kdeglobals", "KDE", "widgetStyle") or ""
    if style.lower().startswith("kvantum") and "look.controls" in s.parts:
        file = "Kvantum/kvantum.kvconfig"
        own = s.parts["look.controls"].settings.get(file, {}).get("Applications", {})
        for name in (s.value(file, "General", "theme"), *(n for n, used in own.items() if used)):
            yield from need("look.controls", "Kvantum theme", name, _kvantum)
    decoration = s.value("kwinrc", "org.kde.kdecoration2", "theme") or ""
    if decoration.startswith("__aurorae__svg__"):
        yield from need("look.titlebars.style", "title bar theme",
                        decoration.removeprefix("__aurorae__svg__"), _data("aurorae/themes"))  # fmt: skip
    elif s.value("kwinrc", "org.kde.kdecoration2", "library") == "org.kde.kwin.aurorae":
        yield from need("look.titlebars.style", "title bar theme", decoration,
                        _data("kwin/decorations"))  # fmt: skip
    yield from need("look.apps.konsole", "Konsole profile",
                    s.value("konsolerc", "Desktop Entry", "DefaultProfile"), _data("konsole"))  # fmt: skip
    colours = s.value("katerc", "KTextEditor Renderer", "Color Theme") or ""
    if colours.startswith("Retheme-"):  # others may come with Kate
        yield from need("look.apps.kate", "Kate colours", colours, kate_colours)
    if fonts:
        yield from _fonts(((part, s.value("kdeglobals", group, key)) for part, group, key in (
            ("look.fonts.interface", "General", "font"), ("look.fonts.fixed", "General", "fixed"),
            ("look.fonts.titles", "WM", "activeFont")) if part in s.parts), have)  # fmt: skip
    for part, what in (("panels", "panel widget"), ("desktop", "desktop widget")):
        layout = s.parts[part].settings.get(APPLETS, {}) if part in s.parts else {}
        for name in sorted({keys["plugin"] or "" for keys in layout.values() if "plugin" in keys}):
            # containments without their own package (the desktop, the tray) are in Plasma itself
            if not name.startswith("org.kde."):
                yield from need(part, what, name, _applet)
    for w in s.wallpapers:
        picture = image_file(w)
        if picture and not w.copy:
            there = paths.found(picture)
            yield Need("wallpaper", str(picture), (there,) if there else (), "look.wallpaper")


def extras(s: Layer, *, have: dict[str, list[Face]] | None = None) -> Iterator[Need]:
    """What makes it complete, but is not missed enough to refuse loading it: the icon themes
    that others fall back to, the terminal's colours and the less prominent fonts."""
    seen: set[str] = set()
    queue = [s.value("kdeglobals", "Icons", "Theme"), s.value("kcminputrc", "Mouse", "cursorTheme")]
    while queue:
        name = queue.pop(0)
        # (hicolor holds the icons of installed programs)
        folder = icon_folder(name) if name and name not in {*seen, "hicolor"} else None
        if not name or not folder:
            continue
        seen.add(name)
        yield Need("icon theme", name, (folder,))
        parents = KFile.read(folder / "index.theme").get("Icon Theme", "Inherits") or ""
        queue += [p.strip() for p in parents.split(",")]
    fonts = [("look.fonts.interface", s.value("kdeglobals", "General", k))
             for k in ("menuFont", "toolBarFont", "smallestReadableFont")]  # fmt: skip
    name = s.value("katerc", "KTextEditor Renderer", "Color Theme")
    if name and (path := kate_colours(name)):
        yield Need("Kate colours", name, (path,), "look.apps.kate")
    profile = s.value("konsolerc", "Desktop Entry", "DefaultProfile")
    file = paths.find_data(f"konsole/{profile}") if profile else None
    if file:
        content = KFile.read(file)
        fonts.append(("look.apps.konsole", content.get("Appearance", "Font")))
        scheme = content.get("Appearance", "ColorScheme")
        colours = paths.find_data(f"konsole/{scheme}.colorscheme") if scheme else None
        if colours:
            yield Need("Konsole colours", str(scheme), (colours,))
    yield from (n for n in _fonts(fonts, have) if n.found)
