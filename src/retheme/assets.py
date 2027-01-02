"""Finding what a look refers to: themes, icons, fonts."""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from retheme import konsole, paths
from retheme.kconfig import KFile
from retheme.parts import APPLETS
from retheme.layers import LOCK, Layer, image_file, lock_address


#: these come with Plasma, or everywhere
USUAL = re.compile(r"(?i)breeze|org\.kde\.|hicolor$|default$|adwaita(-dark)?$|/usr/share/wallpapers/Next/?$")
#: ... as do these plugins
PLUGINS = ("org.kde.breeze", "org.kde.oxygen", "org.kde.kwin.aurorae", "org.kde.kwin.aurorae.v2")
#: ... and what KWin has from these packages
KWINS = re.compile(r"(lib)?kwin(-(common|data|wayland|x11|addons))?|kdeplasma-addons.*|plasma-.*")
KWIN = ("kwin", "kwin-wayland", "kwin-x11")  # folders for additions to it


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


def icon_themes(*names: str | None) -> Iterator[tuple[str, Path]]:
    """These icon themes, and those that they fall back to. Not the last one of all: hicolor holds the
    icons of installed programs."""
    seen, queue = {"hicolor"}, [*names]
    while queue:
        name = queue.pop(0)
        folder = icon_folder(name) if name and name not in seen else None
        if not name or not folder:
            continue
        seen.add(name)
        yield name, folder
        parents = KFile.read(folder / "index.theme").get("Icon Theme", "Inherits") or ""
        queue += [p.strip() for p in parents.split(",")]


def icon(theme: str, names: Iterable[str]) -> str | None:
    """The first of these names for which an icon theme has an icon, or one that it falls back to."""
    names = list(names)
    for _, folder in icon_themes(theme):
        index = KFile.read(folder / "index.theme")
        listed = (index.get("Icon Theme", key) or "" for key in ("Directories", "ScaledDirectories"))
        sizes = [folder / size.strip() for sizes in listed for size in sizes.split(",") if size.strip()]
        for name in names:
            if any((size / f"{name}{end}").exists() for size in sizes for end in (".svg", ".png", ".svgz", ".xpm")):
                return name
    return None


def linked(top: Path) -> set[Path]:
    """The icon themes next to this one that links in it lead to."""
    around, own = os.path.realpath(top.parent) + "/", os.path.realpath(top)
    found: set[Path] = set()
    where: dict[str, str] = {}  # a folder as links write it -> the real one
    queue = [own]
    while queue:
        folder = queue.pop()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            if not entry.is_symlink():
                if entry.is_dir():
                    queue.append(entry.path)
                continue
            # Icon themes have thousands of links, nearly all to a neighbour. What those lead to is
            # looked at anyway, so only links that leave the theme are followed: that is what takes long.
            beside, slash, name = os.readlink(entry.path).rpartition("/")
            if not slash and name not in (".", ".."):
                continue
            beside = os.path.join(folder, beside + slash)
            if beside not in where:
                where[beside] = os.path.realpath(beside)
            if name not in ("", ".", "..") and f"{where[beside]}/".startswith(f"{own}/"):
                continue
            if (real := os.path.realpath(entry.path)).startswith(around):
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


#: how package managers say which package a file is from
_OWNERS = (("dpkg-query", "-S"), ("pacman", "-Qoq"), ("rpm", "-qf", "--queryformat", "%{NAME}\\n"))


def package(path: Path) -> str:
    """The package a file or folder is from, on systems that can tell."""
    # several packages may have a folder
    inside = sorted(p for p in path.iterdir() if p.is_file())[:1] if path.is_dir() else []
    for command in _OWNERS:
        for wanted in (path, *inside):
            try:
                out = subprocess.run([*command, str(wanted)], capture_output=True, text=True, timeout=20)
            except (OSError, subprocess.TimeoutExpired):
                break
            names = {line.partition(":")[0].strip() for line in out.stdout.splitlines()
                     if not line.startswith("diversion ")}  # fmt: skip
            if out.returncode == 0 and len(names) == 1 and "," not in (name := names.pop()):
                return name
    return ""


LICENCE = re.compile(r"(?i)(licen[cs]e|copying|copyright|ofl)([-_. ].*)?")


def licences(package: str) -> list[Path]:
    """The files in which a package of the system has its licences."""
    if not package:
        return []
    folder = Path("/usr/share/licenses") / package
    found = [Path("/usr/share/doc") / package / "copyright", *(sorted(folder.iterdir()) if folder.is_dir() else ())]
    return [p for p in found if p.is_file()]


def usual(need: Need, path: Path) -> bool:
    """Whether something from the system's folders is in every Plasma."""
    if need.what == "title bar plugin":
        return need.name in PLUGINS
    if any(p in KWIN for p in path.parts):
        return KWINS.fullmatch(package(path) or "kwin") is not None
    return USUAL.match(need.name) is not None


def moved(need: Need, path: Path) -> tuple[str, Path] | None:
    """The portable name that something from the system's folders gets in a pack, and what to pack
    for it; None if it only works on this system."""
    if need.what == "font":
        return f"data/fonts/{re.sub(r'[^A-Za-z0-9.-]', '', need.name) or 'font'}", path
    if need.what in ("wallpaper", "lock screen picture"):
        name, inside = paths.picture(path)
        return f"data/wallpapers/{name}", path.parents[len(Path(inside).parts) - 1] if inside else path
    for folder in paths.data_dirs()[1:]:
        if path.is_relative_to(folder):
            name = path.relative_to(folder)
            return f"{'config' if name.parts[0] == 'Kvantum' else 'data'}/{name}", path
    return None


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


def text_fonts(s: Layer) -> list[Path]:
    """The files of the fonts for titles, menus and all other text of the desktop."""
    keys = (("WM", "activeFont"), ("General", "font"), ("General", "menuFont"), ("General", "smallestReadableFont"))
    found = _fonts(("look.fonts", s.value("kdeglobals", *key)) for key in keys)
    return list(dict.fromkeys(path for need in found for path in need.found))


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
                    s.value("konsolerc", "Desktop Entry", "DefaultProfile"), konsole.find)  # fmt: skip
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
    named = s.value("kdeglobals", "Icons", "Theme"), s.value("kcminputrc", "Mouse", "cursorTheme")
    for name, folder in icon_themes(*named):
        yield Need("icon theme", name, (folder,))
    yield from _additions(s)
    fonts = [("look.fonts.interface", s.value("kdeglobals", "General", k))
             for k in ("menuFont", "toolBarFont", "smallestReadableFont")]  # fmt: skip
    fonts.append(("look.apps.kate", s.value("katerc", "KTextEditor Renderer", "Text Font")))
    for part, content in s.parts.items():
        for keys in (k for groups in content.settings.values() for k in groups.values()):
            named = [v for k, v in keys.items() if v and k.lower().endswith("fontfamily")]  # clocks, VS Code
            fonts += [(part, f.strip()) for v in named for f in re.split("[\"',\\\\]", v)]
    name = s.value("katerc", "KTextEditor Renderer", "Color Theme")
    if name and (path := kate_colours(name)):
        yield Need("Kate colours", name, (path,), "look.apps.kate")
    profile = s.value("konsolerc", "Desktop Entry", "DefaultProfile")
    file = konsole.find(profile) if profile else None
    if file:
        content = KFile.read(file)
        fonts.append(("look.apps.konsole", content.get("Appearance", "Font")))
        scheme = content.get("Appearance", "ColorScheme")
        colours = paths.find_data(f"konsole/{scheme}.colorscheme") if scheme else None
        if colours:
            yield Need("Konsole colours", str(scheme), (colours,))
    yield from (n for n in _fonts(fonts, have) if n.found)


def _additions(s: Layer) -> Iterator[Need]:
    """What Plasma's settings can download besides themes, icons and widgets."""

    def need(part: str, what: str, name: object, *folders: str) -> Iterator[Need]:
        if name and isinstance(name, str) and name != "None" and part in s.parts and not USUAL.match(name):
            path = next(filter(None, (paths.find_data(f"{f}/{name}") for f in folders)), None)
            yield Need(what, name, (path,) if path else (), part)

    yield from need("look.splash", "splash screen", s.value("ksplashrc", "KSplash", "Theme"), "plasma/look-and-feel")
    yield from need("look.switcher", "window switcher", s.value("kwinrc", "TabBox", "LayoutName"),
                    *(f"{k}/tabbox" for k in KWIN))  # fmt: skip
    for name in dict.fromkeys(s.value(f"gtk-{n}.0/settings.ini", "Settings", "gtk-theme-name") for n in (3, 4)):
        own = Path.home() / ".themes" / name if name else None
        if own and own.is_dir() and "look.gtk" in s.parts:
            yield Need("GTK theme", own.name, (own,), "look.gtk")
        else:
            yield from need("look.gtk", "GTK theme", name, "themes")
    for part, plugin in (*(("look.wallpaper", w.plugin) for w in s.wallpapers),
                         (LOCK, s.value("kscreenlockerrc", "Greeter", "WallpaperPlugin"))):  # fmt: skip
        yield from need(part, "wallpaper plugin", plugin, "plasma/wallpapers")
    if LOCK in s.parts and not s.parts[LOCK].pictures and (address := lock_address(s.parts[LOCK])):
        picture = Path(address.removeprefix("file://"))
        there = paths.found(picture)
        yield Need("lock screen picture", str(picture), (there,) if there else (), LOCK)
    effects = s.parts.get("windows.effects")
    for key, on in (effects.settings.get("kwinrc", {}).get("Plugins", {}) if effects else {}).items():
        name = key.removesuffix("Enabled")
        for what, kind in (("KWin effect", "effects"), ("KWin script", "scripts")) if on == "true" else ():
            # (those that are not files are built in)
            yield from (n for n in need("windows.effects", what, name, *(f"{k}/{kind}" for k in KWIN)) if n.found)


# ------------------------------------------------------------------ what is compiled


def plugins() -> list[Path]:
    """Where Qt's plugins are. None on systems that keep them elsewhere."""
    own = [Path(p) for p in os.environ.get("QT_PLUGIN_PATH", "").split(":") if p]
    usual = [p for lib in ("lib", "lib64", "lib/*") for p in Path("/usr").glob(f"{lib}/qt6/plugins")]
    return [p for p in (*own, *usual) if p.is_dir()]


def compiled(s: Layer) -> Iterator[Need]:
    """The widget style and the plugin for title bars, which no pack can bring: they are made for one
    version of Qt and Plasma."""
    folders = plugins()

    def need(part: str, what: str, name: str, pattern: str) -> Iterator[Need]:
        if folders and part in s.parts:
            found = next((f for folder in folders for f in sorted(folder.glob(f"{pattern.partition('/')[0]}/*.so"))
                          if re.fullmatch(pattern, f"{f.parent.name}/{f.name}", re.IGNORECASE)), None)  # fmt: skip
            yield Need(what, name, (found,) if found else (), part)

    style = s.value("kdeglobals", "KDE", "widgetStyle") or ""
    style = "Kvantum" if style.lower().startswith("kvantum") else style
    if style and style.lower() not in ("breeze", "oxygen", "fusion", "windows"):
        yield from need("look.controls", "widget style", style, rf"styles/.*{re.escape(style)}.*")
    library = s.value("kwinrc", "org.kde.kdecoration2", "library")
    if library:
        yield from need("look.titlebars.style", "title bar plugin", library,
                        rf"org.kde.kdecoration3/{re.escape(library)}\.so")  # fmt: skip


def how_to_get(need: Need) -> str:
    if need.name == "org.kde.kwin.aurorae.v2":
        return "it comes with Plasma 6.6 and newer"
    return "install it from your system's packages"
