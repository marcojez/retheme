"""Which settings make up which part of a desktop.

KDE keeps the look, the window layout and private state in the same files; these rules
say which keys belong together. Programs' other files (Kate's tools, tool bar layouts) and
the user's extra paths are copied whole.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase

from retheme import paths
from retheme.kconfig import KFile, base_name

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
    """``without``: settings of these parts are left to them. ``trees``: files and folders
    copied whole, written like ``config/kate`` (see :func:`retheme.paths.place`)."""

    name: str
    rules: tuple[Rule, ...] = ()
    without: tuple[Part, ...] = ()
    trees: tuple[str, ...] = ()

    @property
    def files(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(r.file for r in self.rules))

    def matches(self, file: str, group: str, key: str) -> bool:
        return any(r.file == file and r.matches(group, key) for r in self.rules) and not any(
            p.matches(file, group, key) for p in self.without
        )

    def all_trees(self) -> tuple[str, ...]:
        return self.trees + (extra_paths() if self.name == "extra" else ())

    def select(self, file: str, content: KFile) -> Iterator[tuple[str, str, str]]:
        """(group, raw key, value) of every key of ``content`` in this part."""
        for group in content.groups():
            for key, value in content.items(group).items():
                if self.matches(file, group, key):
                    yield group, key, value


# KDE keeps the rest of GTK's settings (fonts, icons, pointer, dark or light) in step itself
_GTK = ("gtk-theme-name",)

LOOK = Part(
    "look",
    (
        Rule("kdeglobals", "Colors:*"),
        Rule("kdeglobals", "ColorEffects:*"),
        Rule("kdeglobals", "WM"),
        Rule("kdeglobals", "Icons"),
        Rule("kdeglobals", "General", (
            "ColorScheme", "ColorSchemeHash", "AccentColor", "LastUsedCustomAccentColor",
            "accentColorFromWallpaper", "font", "fixed", "menuFont", "smallestReadableFont",
            "toolBarFont", "TitlebarIsAccentColored", "TintFactor",
        )),
        Rule("kdeglobals", "KDE", (
            "LookAndFeelPackage", "widgetStyle", "contrast", "frameContrast",
            "AutomaticLookAndFeel", "DefaultLightLookAndFeel", "DefaultDarkLookAndFeel",
        )),
        Rule("kwinrc", "org.kde.kdecoration2"),
        Rule("kcminputrc", "Mouse", ("cursorTheme", "cursorSize")),
        Rule("plasmarc", "Theme"),
        Rule("ksplashrc", "KSplash"),
        Rule("Kvantum/kvantum.kvconfig"),
        Rule("konsolerc", "Desktop Entry", ("DefaultProfile",)),
        Rule("breezerc"),
        Rule("gtk-3.0/settings.ini", "Settings", _GTK),
        Rule("gtk-4.0/settings.ini", "Settings", _GTK),
        Rule("kscreenlockerrc", "Greeter*"),
        *(Rule(f"kdedefaults/{f}") for f in (
            "kcminputrc", "kdeglobals", "ksplashrc", "kwinrc", "plasmarc", "kscreenlockerrc",
        )),
    ),
)  # fmt: skip

APPLETS = "plasma-org.kde.plasma.desktop-appletsrc"

# the desktop's widgets and wallpaper are in there too; loading puts the wallpaper right
PANELS = Part("panels", (Rule(APPLETS), Rule("plasmashellrc")))

SHORTCUTS = Part("shortcuts", (Rule("kglobalshortcutsrc"),))

WINDOWS = Part("windows", (Rule("kwinrc"), Rule("kwinrulesrc")), without=(LOOK,))

APPS = Part(
    "apps",
    tuple(Rule(f) for f in (
        "dolphinrc", "katerc", "konsolerc", "krunnerrc", "klipperrc", "ksmserverrc",
        "kscreenlockerrc", "kiorc", "plasmanotifyrc", "kdeglobals", "kcminputrc", "plasmarc",
    )),
    without=(LOOK,),
    trees=("config/kate", "data/kxmlgui5"),
)  # fmt: skip

EXTRA = Part("extra")

PARTS: dict[str, Part] = {p.name: p for p in (LOOK, PANELS, SHORTCUTS, WINDOWS, APPS, EXTRA)}
#: What ``retheme load`` restores unless told otherwise.
USUAL = ("look", "panels")


def extra_paths() -> tuple[str, ...]:
    """The user's own additions, one path per line in ``~/.config/retheme/extra-paths``."""
    try:
        lines = (paths.config() / "retheme/extra-paths").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return ()
    found = []
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#"):
            found.append(paths.name(paths.expand(line)))
    return tuple(dict.fromkeys(found))
