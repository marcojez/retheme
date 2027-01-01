"""Konsole's profile: one for all themes, called "Retheme".

Konsole lists every profile it finds in its menus, so one for each theme would fill them; and open
windows only know those that were there when they started. So the profile of a theme stays in the theme's
folder, and Konsole has a single one that gets the content of the theme which is loaded
(``store.share_profile``). Open terminals read its colours again (``switch._terminals``), but keep their font.

Everywhere else a theme's profile goes by its own name, also in saved themes and undo steps: whoever
reads Konsole's settings sees that in place of the shared one (``own``).
"""

from __future__ import annotations

from pathlib import Path

from retheme import paths
from retheme.kconfig import KFile

PART = "look.apps.konsole"
FOLDER = "data/konsole/"
FILE = "konsolerc"
DEFAULT = ("Desktop Entry", "DefaultProfile")
#: programs with a terminal inside, which can have a default of their own
PANELS = ("dolphinrc", "katerc", "kwriterc", "yakuakerc", "kdeveloprc")

NAME = "Retheme"
PROFILE, COLOURS = f"{NAME}.profile", f"{NAME}.colorscheme"
#: portable names of the two files
SHARED = (f"{FOLDER}{PROFILE}", f"{FOLDER}{COLOURS}")
_NOTE = ("Retheme", "Profile")  # in the shared profile: which one it is a copy of
_COLOURS = ("Appearance", "ColorScheme")


def own(profile: str | None) -> str | None:
    """What the theme calls its profile, if this is the shared one."""
    return (KFile.read(paths.place(SHARED[0])).get(*_NOTE) or profile) if profile == PROFILE else profile


def in_use() -> bool:
    return KFile.read(paths.config() / FILE).get(*DEFAULT) == PROFILE


def find(profile: str) -> Path | None:
    """The file of a profile: in Konsole's folder or the theme's, or the shared one if that is a copy."""
    found = paths.find_data(f"konsole/{profile}")
    return found or (paths.find_data(f"konsole/{PROFILE}") if own(PROFILE) == profile else None)


def font(profile: str = PROFILE) -> str | None:
    file = find(profile)
    return KFile.read(file).get("Appearance", "Font") if file else None


def copies(source: Path) -> dict[str, bytes | None]:
    """What the shared files have to contain for this profile of a theme. Its colours get the shared
    name, too, as open terminals only know names: none if they are built into Konsole."""
    profile = KFile.read(source)
    scheme = f"{profile.get(*_COLOURS) or 'Breeze'}.colorscheme"
    beside = source.with_name(scheme)
    colours = beside if beside.exists() else paths.find_data(f"konsole/{scheme}")
    for key in list(profile.items("General")):
        if key.startswith("Name["):  # translated
            profile.set("General", key, None)
    profile.set("General", "Name", NAME)
    profile.set(*_NOTE, source.name)
    if not colours:
        return {SHARED[0]: profile.text().encode("utf-8", "surrogateescape"), SHARED[1]: None}
    profile.set(*_COLOURS, NAME)
    content = KFile.read(colours)
    content.set("General", "Description", NAME)
    return {n: c.text().encode("utf-8", "surrogateescape") for n, c in zip(SHARED, (profile, content), strict=True)}
