"""The panel layouts that are built into retheme: which widgets, in which bars. :mod:`retheme.tweaks` makes themes of them.

They have to go with any theme, so they name no files and nothing that does not come with Plasma. What belongs to the
user (pinned programs, the weather's place, hidden tray icons) is put in when one is loaded, as with any other layout.
"""

from __future__ import annotations

from dataclasses import dataclass

from retheme import clock, layout
from retheme.parts import APPLETS
from retheme.personal import Layout

FIRST = 701  # number of the first panel: high enough not to be taken by a desktop, as in the default themes
TOP, BOTTOM = layout.TOP, "4"  # Plasma::Types::Location
CENTRE = "132"  # Qt::AlignCenter
#: as Plasma writes them down
ADAPTIVE, OPAQUE, TRANSLUCENT = "0", "1", "2"
ALWAYS_THERE, MAKES_WAY = "0", "2"  # for windows that would cover it

_GENERAL, _LOOKS = "Configuration][General", "Configuration][Appearance"
#: without this, a menu adds its own favourites to the user's
_MENU = {_GENERAL: {"favoritesPortedToKAstats": "true"}}
#: name -> (plugin, its settings)
WIDGETS: dict[str, tuple[str, dict[str, dict[str, str]]]] = {
    "start": ("org.kde.plasma.kickoff", _MENU),
    "menu": ("org.kde.plasma.kicker", {_GENERAL: {**_MENU[_GENERAL], "icon": "start-here-kde-symbolic"}}),
    "pager": ("org.kde.plasma.pager", {}),
    "tasks": ("org.kde.plasma.taskmanager", {_GENERAL: {"groupingStrategy": "0", "maxTextLines": "1"}}),
    "icons": ("org.kde.plasma.icontasks", {}),
    "program": ("org.kde.plasma.windowlist", {}),  # the name and the icon of the one in use
    "menus": (layout.MENUS, {}),
    "gap": ("org.kde.plasma.panelspacer", {}),
    "margin": ("org.kde.plasma.marginsseparator", {}),
    "tray": ("org.kde.plasma.systemtray", {}),
    # the points are for versions of retheme that do not know what ``TEXT`` means
    "time": (clock.PLUGIN, {_LOOKS: {"showDate": "false", "autoFontAndSize": "false", clock.SIZE: "11", clock.PIXELS: clock.TEXT}}),
    "clock": (clock.PLUGIN, {}),
    "date": (clock.PLUGIN, {_LOOKS: {"dateDisplayFormat": "BelowTime"}}),
    "peek": ("org.kde.plasma.showdesktop", {}),
}


@dataclass(frozen=True)
class Bar:
    edge: str
    size: int
    widgets: str
    back: str = ADAPTIVE
    floating: bool = False
    short: bool = False  # only as long as what is in it
    hiding: str = ALWAYS_THERE


#: like the modern ones of the default themes
CLASSIC = (Bar(BOTTOM, 40, "menu pager tasks tray time", OPAQUE),)
#: What org.kde.plasma.desktop.defaultPanel makes in Plasma 6.7, where the letters have their usual size. Distributions may have
#: another one. Not taken over: a limit for very wide screens, and a widget for input methods in some languages.
KDE = (Bar(BOTTOM, 46, "start pager icons margin tray clock peek", floating=True),)
DOCK = (Bar(TOP, 30, "program menus gap tray date peek"),
        Bar(BOTTOM, 50, "start pager icons", TRANSLUCENT, floating=True, short=True, hiding=MAKES_WAY))  # fmt: skip


def settings(bars: tuple[Bar, ...]) -> dict[str, Layout]:
    """The layout, by file and group."""
    groups: Layout = {}
    views: Layout = {}
    number = FIRST
    for bar in bars:
        panel, number = number, number + 1
        top, order = f"Containments][{panel}", []
        groups[top] = {"activityId": "", "formfactor": "2", "immutability": "1", "lastScreen": "0",
                       "location": bar.edge, "plugin": layout.PANEL, "wallpaperplugin": "org.kde.image"}  # fmt: skip
        for name in bar.widgets.split():
            plugin, own = WIDGETS[name]
            place = f"{top}][Applets][{number}"
            groups[place] = {"immutability": "1", "plugin": plugin}
            groups |= {f"{place}][{group}": dict(keys) for group, keys in own.items()}
            order.append(str(number))
            number += 1
        groups[f"{top}][General"] = {"AppletOrder": ";".join(order)}
        view = f"{layout.VIEW}][Panel {panel}"
        views[view] = {"alignment": CENTRE, "floating": str(int(bar.floating)), "panelLengthMode": str(int(bar.short)),
                       "panelOpacity": bar.back, "panelVisibility": bar.hiding}  # fmt: skip
        views[f"{view}][Defaults"] = {"thickness": str(bar.size)}
    return {APPLETS: groups, layout.VIEWS: views}
