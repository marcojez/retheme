"""The module that puts the menus of GTK programs at the top of the screen.

As soon as a panel has the Global Menu widget, Plasma adds it to the modules that GTK programs load; as soon as
none has one, it takes it out, and they unload it. But it cannot be unloaded: something of it stays behind
that is called when such a panel comes back, and then they crash, among them the one that shows other programs' file
dialogs (xdg-desktop-portal-gtk). So once it is in the list, it stays there. Without such a panel it does nothing.
"""

from __future__ import annotations

from retheme import paths
from retheme.kconfig import KFile

MODULE = "appmenu-gtk-module"
FILE = "gtk-3.0/settings.ini"
AT = ("Settings", "gtk-modules")


def _listed(content: KFile) -> list[str]:
    return [m for m in (content.get(*AT) or "").split(":") if m]


def has_menus() -> bool:
    """Whether GTK programs have been told to load it."""
    return MODULE in _listed(KFile.read(paths.config() / FILE))


def keep_menus() -> None:
    """Put it back if Plasma took it out. To be done before programs hear of new colours, when they
    also look at the list."""
    file = paths.config() / FILE
    content = KFile.read(file)
    if MODULE not in (modules := _listed(content)):
        content.set(*AT, ":".join((*modules, MODULE)))
        content.write(file)
