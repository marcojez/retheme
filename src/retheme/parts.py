"""The parts a desktop's settings are divided into.

KDE keeps the look, the window layout and private state in the same files; the rules here say
which keys belong together. Parts form a tree (``look.fonts.fixed``): only its ends have
content, the others are names for all that is below them. The descriptions are what
``retheme help parts`` and the configuration file show.
"""

from __future__ import annotations

import functools
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase

from retheme.kconfig import base_name

#: file -> group -> raw key -> value (None: the key is not set)
Settings = dict[str, dict[str, dict[str, str | None]]]


@dataclass(frozen=True)
class Rule:
    """Keys of a file under ``~/.config``; ``group`` and ``keys`` are shell patterns."""

    file: str
    group: str = "*"
    keys: tuple[str, ...] = ("*",)

    def matches(self, group: str, key: str) -> bool:
        return fnmatchcase(group, self.group) and any(
            fnmatchcase(base_name(key), k) for k in self.keys
        )


@dataclass(frozen=True)
class Part:
    """``trees``: files and folders copied whole, written like ``config/kate`` (see
    :func:`retheme.paths.place`). ``where``: in words, for parts that are not (only) settings
    in files."""

    name: str
    about: str
    rules: tuple[Rule, ...] = ()
    trees: tuple[str, ...] = ()
    where: str = ""

    @property
    def files(self) -> tuple[str, ...]:
        """The settings files with keys of this part."""
        own = dict.fromkeys(r.file for r in self.rules)
        if self.name == REST:
            return (*own, *(f"{DEFAULTS}{f}" for f in DEFAULTED))
        look = self.name.startswith("look.")
        return (*own, *(f"{DEFAULTS}{f}" for f in own if look and f in DEFAULTED))


#: What the Global Theme sets, which Plasma keeps apart: a key there belongs to the part it is
#: the default for.
DEFAULTS = "kdedefaults/"
DEFAULTED = (
    "kcminputrc", "kdeglobals", "ksplashrc", "kwinrc", "plasmarc", "kscreenlockerrc", "dolphinrc",
)  # fmt: skip
#: ... or else to this one, which also has the Global Theme's name
REST = "look.colors"

APPLETS = "plasma-org.kde.plasma.desktop-appletsrc"
_GTK = ("gtk-theme-name",)
_DECORATION = "org.kde.kdecoration2"

#: These programs may not be there: a theme has nothing for them then, and loading one does not
#: make them files. (Kate finds its colours by itself when it is started for the first time.)
MAYBE = ("look.apps.kate", "look.apps.vscode")

#: How large Dolphin shows icons. Themes from before 0.7 have this in other parts (see :mod:`retheme.zoom`).
INTERFACE = "look.fonts.interface"
DOLPHIN = "look.apps.dolphin"
_SIZES = ("IconSize", "PreviewSize")

#: Whether maximised windows have a title bar. Before 0.8, "windows.other" had this (see :mod:`retheme.maximized`).
MAXIMIZED = "look.titlebars.maximized"

#: names for several parts
GROUPS = {
    "look": "everything you see: colours, shapes, letters and pictures",
    "look.titlebars": "windows' title bars",
    "look.pointer": "the mouse pointer",
    "look.fonts": "letters",
    "look.apps": "colours, fonts and sizes inside programs",
    "launchers": "the programs you pinned; only saved if you ask for them",
    "windows": "how windows behave",
    "shortcuts": "global keyboard shortcuts",
    "apps": "how programs behave, not how they look",
}

# In this order: a key belongs to the first part with a rule for it.
_ALL = (
    Part(INTERFACE, "menus, buttons, lists and small text", (
        Rule("kdeglobals", "General", ("font", "menuFont", "toolBarFont", "smallestReadableFont")),
    )),
    Part("look.fonts.fixed", "code and other text with letters of one width", (
        Rule("kdeglobals", "General", ("fixed",)),
    )),
    Part("look.fonts.titles", "title bars", (Rule("kdeglobals", "WM", ("activeFont",)),)),
    Part("look.colors", "colour scheme and accent colour", (
        Rule("kdeglobals", "Colors:*"),
        Rule("kdeglobals", "ColorEffects:*"),
        Rule("kdeglobals", "WM"),
        Rule("kdeglobals", "General", (
            "ColorScheme", "ColorSchemeHash", "AccentColor", "LastUsedCustomAccentColor",
            "accentColorFromWallpaper", "TitlebarIsAccentColored", "TintFactor",
        )),
        Rule("kdeglobals", "KDE", ("LookAndFeelPackage", "contrast", "frameContrast")),
    )),
    Part("look.controls", "buttons, menus, scroll bars and the like: widget style and Kvantum", (
        Rule("kdeglobals", "KDE", ("widgetStyle",)),
        Rule("Kvantum/kvantum.kvconfig"),
    )),
    Part("look.titlebars.style", "their theme, and the windows' borders", (
        Rule("kwinrc", _DECORATION, ("library", "theme", "NoPlugin", "BorderSize*")),
    )),
    Part("look.titlebars.buttons", "which buttons, and on which side", (
        Rule("kwinrc", _DECORATION, ("ButtonsOnLeft", "ButtonsOnRight")),
    )),
    Part(MAXIMIZED, "whether maximized windows have one, too", (
        Rule("kwinrc", "Windows", ("BorderlessMaximizedWindows",)),
    )),
    Part("look.panelstyle", "how panels and their pop-ups are drawn: the Plasma style", (
        Rule("plasmarc", "Theme"),
    )),
    Part("look.icons", "icon theme", (Rule("kdeglobals", "Icons"),)),
    Part("look.pointer.theme", "its shape", (Rule("kcminputrc", "Mouse", ("cursorTheme",)),)),
    Part("look.pointer.size", "its size", (Rule("kcminputrc", "Mouse", ("cursorSize",)),)),
    Part("look.wallpaper", "the desktop's picture, on each screen", where="asked from Plasma"),
    Part("look.splash", "what is shown while logging in", (Rule("ksplashrc", "KSplash"),)),
    Part("look.lockscreen", "the locked screen's look and picture", (
        Rule("kscreenlockerrc", "Greeter*"),
    )),
    Part("look.breeze", "options of the Breeze widgets and title bars", (Rule("breezerc"),)),
    Part("look.gtk", "theme of GTK programs", (
        Rule("gtk-3.0/settings.ini", "Settings", _GTK),
        Rule("gtk-4.0/settings.ini", "Settings", _GTK),
    )),
    Part("look.daynight", "automatic change between a light and a dark Global Theme", (
        Rule("kdeglobals", "KDE", (
            "AutomaticLookAndFeel", "DefaultLightLookAndFeel", "DefaultDarkLookAndFeel",
        )),
    )),
    Part("look.switcher", "how Alt+Tab shows the windows", (
        Rule("kwinrc", "TabBox", ("LayoutName",)),
    )),
    Part(DOLPHIN, "how large icons are in the file manager", (
        *(Rule("dolphinrc", view, _SIZES) for view in ("IconsMode", "CompactMode", "DetailsMode")),
        Rule("dolphinrc", "PlacesPanel", ("IconSize",)),
    )),
    Part("look.apps.konsole", "the terminal's profile, with its colours and font", (
        Rule("konsolerc", "Desktop Entry", ("DefaultProfile",)),
    )),
    Part("look.apps.kate", "colours and font of Kate and KWrite", tuple(
        Rule(file, "KTextEditor Renderer", (
            "Color Theme", "Auto Color Theme Selection", "Text Font", "Text Font Features"))
        for file in ("katerc", "kwriterc")
    )),
    Part("look.apps.vscode", "colours and font of VS Code and VSCodium", tuple(
        Rule(f"{name}/User/settings.json", "", (
            "workbench.colorTheme", "workbench.preferred*ColorTheme",
            "window.autoDetectColorScheme", "workbench.colorCustomizations",
            "editor.tokenColorCustomizations", "editor.semanticTokenColorCustomizations",
            "editor.fontFamily", "editor.fontSize", "terminal.integrated.fontFamily",
            "terminal.integrated.fontSize"))
        for name in ("Code", "VSCodium", "Code - OSS")
    )),
    Part("panels", "which panels, where, and with which widgets", (
        Rule(APPLETS), Rule("plasmashellrc"),
    )),
    Part("menubar", "programs' menus: at the top of the screen, or in each window",
         where=f"{APPLETS}: whether a panel has the Global Menu widget"),
    Part("desktop", "widgets on the desktop, where its icons are, and its mouse actions",
         where=f"{APPLETS}: all but the panels"),
    Part("launchers.taskbar", "programs pinned to the taskbar",
         where=f"{APPLETS}: launchers of task managers, launcherUrls of Quicklaunch"),
    Part("launchers.menu", "favourites of the application menu",
         where="the activity manager's database, and ~/.config/kactivitymanagerd-statsrc"),
    Part("widgets", "personal settings of panel widgets; only saved if you ask for them",
         where=f"{APPLETS}: the weather's place, time zones and calendars, hidden tray icons, "
               "notes, the menu's own key"),
    Part("windows.focus", "which window gets the keyboard, and when it comes to the front", (
        Rule("kwinrc", "Windows", (
            "FocusPolicy", "NextFocusPrefersMouse", "FocusStealingPreventionLevel", "ClickRaise",
            "AutoRaise", "AutoRaiseInterval", "DelayFocusInterval", "SeparateScreenFocus",
            "ActiveMouseScreen",
        )),
    )),
    Part("windows.effects", "animations, transparency and KWin scripts", (
        Rule("kwinrc", "Effect-*"), Rule("kwinrc", "Compositing"), Rule("kwinrc", "Plugins"),
        Rule("kwinrc", "Script-*"), Rule("kdeglobals", "KDE", ("AnimationDurationFactor",)),
    )),
    Part("windows.desktops", "virtual desktops", (Rule("kwinrc", "Desktops"),)),
    Part("windows.switcher", "changing windows with Alt+Tab", (Rule("kwinrc", "TabBox*"),)),
    Part("windows.rules", "rules for particular windows", (Rule("kwinrulesrc"),)),
    Part("windows.other", "tiling, screen edges, mouse actions, night light and the rest", (
        Rule("kwinrc"),
    )),
    Part("shortcuts.windows", "those of the window manager", (Rule("kglobalshortcutsrc", "kwin"),)),
    Part("shortcuts.programs", "those of Plasma and of programs", (Rule("kglobalshortcutsrc"),)),
    Part("apps.dolphin", "file manager", (Rule("dolphinrc"),)),
    Part("apps.kate", "text editor, with its sessions and tools", (Rule("katerc"),),
         ("config/kate",)),
    Part("apps.konsole", "terminal", (Rule("konsolerc"),)),
    Part("apps.krunner", "search", (Rule("krunnerrc"),)),
    Part("apps.clipboard", "clipboard history", (Rule("klipperrc"),)),
    Part("apps.notifications", "notifications", (Rule("plasmanotifyrc"),)),
    Part("apps.session", "logging in and out", (Rule("ksmserverrc"),)),
    Part("apps.locking", "when the screen locks", (Rule("kscreenlockerrc"),)),
    Part("apps.input", "mouse and touchpad", (Rule("kcminputrc"),)),
    Part("apps.toolbars", "the tool bars and keys of KDE's programs", (), ("data/kxmlgui5",)),
    Part("apps.common", "what KDE's programs share: file dialogs, clicks, formats", (
        Rule("kdeglobals"), Rule("kiorc"), Rule("plasmarc"),
    )),
    Part("extra", "files and folders you list in the configuration", where="your own paths"),
)  # fmt: skip

#: What the user sees, in this order.
_ORDER = ("look.colors", "look.controls", "look.titlebars", "look.panelstyle", "look.icons",
          "look.pointer", "look.fonts", "look", "panels", "menubar", "desktop", "launchers",
          "widgets")  # fmt: skip


def _place(part: Part) -> tuple[int, int]:
    first = next((i for i, n in enumerate(_ORDER) if within(part.name, n)), len(_ORDER))
    return first, _ALL.index(part)


def within(name: str, group: str) -> bool:
    return name == group or name.startswith(f"{group}.")


PARTS: dict[str, Part] = {p.name: p for p in sorted(_ALL, key=_place)}
#: These live inside the layout file of the panels, and are taken out of it.
PERSONAL = ("launchers.taskbar", "widgets")
MENU = "launchers.menu"
BAR = "menubar"
#: All these are in the layout file: one is not to be changed without the others.
LAYOUT = ("panels", "desktop", BAR, *PERSONAL)
#: What is saved, unless the user or the configuration says otherwise.
SAVED = ("look", "panels", BAR, "desktop")


@functools.lru_cache(maxsize=None)
def part_of(file: str, group: str, key: str) -> str | None:
    """The part a setting belongs to. (Personal settings are not told from the panels here.)"""
    if file.startswith(DEFAULTS):
        found = part_of(file.removeprefix(DEFAULTS), group, key) or ""
        return found if found.startswith("look.") else REST
    return next((p.name for p in _ALL if any(r.file == file and r.matches(group, key)
                                             for r in p.rules)), None)  # fmt: skip


# ------------------------------------------------------------------ names


class UnknownPart(ValueError):
    pass


def resolve(text: str) -> str:
    """The full name of a part or group; the end of one is enough if nothing else has it."""
    names = (*GROUPS, *PARTS)
    if text in names:
        return text
    found = [n for n in dict.fromkeys(names) if n.endswith(f".{text}")]
    if len(found) == 1:
        return found[0]
    if found:
        raise UnknownPart(f"“{text}” could be {' or '.join(found)}")
    raise UnknownPart(f"no part called “{text}”; see: retheme help parts")


def expand(names: Iterable[str]) -> tuple[str, ...]:
    """The ends of the tree below these (full or short) names; ``all`` is the whole tree."""
    full = [n if n == "all" else resolve(n) for n in names]
    return tuple(p for p in PARTS if any(n == "all" or within(p, n) for n in full))


def summary(names: Iterable[str]) -> list[str]:
    """As few names as possible for these parts: a group if all of it is there."""
    left, out = set(names), []
    for name in (*GROUPS, *PARTS):
        inside = {p for p in PARTS if within(p, name)}
        if inside <= left:
            out.append(name)
            left -= inside
    order = {p: i for i, p in enumerate(PARTS)}
    return sorted(out, key=lambda n: min(order[p] for p in PARTS if within(p, n)))


def phrase(names: Iterable[str]) -> str:
    """These parts in as few words as possible: "look without wallpaper, panels"."""
    names, out = set(names), []
    for top in dict.fromkeys(p.partition(".")[0] for p in PARTS):
        inside = [p for p in PARTS if within(p, top)]
        have = summary(names & set(inside))
        # that a program is not there goes without saying
        lack = summary(set(inside) - names - (set(MAYBE) if set(MAYBE) - names else set()))
        if have and lack and len(lack) < len(have):
            *first, last = (n.removeprefix(f"{top}.") for n in lack)
            out.append(f"{top} without " + (f"{', '.join(first)} and {last}" if first else last))
        else:
            out += have
    return ("; " if any(", " in x for x in out) else ", ").join(out)


def tree(names: Iterable[str] = ()) -> Iterator[tuple[int, str]]:
    """(depth, name) of every group and part, or of those that lead to ``names``."""
    seen: set[str] = set()
    for part in names or PARTS:
        steps = part.split(".")
        for depth in range(len(steps)):
            name = ".".join(steps[: depth + 1])
            if name not in seen:
                seen.add(name)
                yield depth, name


def about(name: str) -> str:
    return PARTS[name].about if name in PARTS else GROUPS[name]
