"""Plasma's layout: the desktops and the panels, which share one file.

They are two parts of a theme, and where programs show their menus is a third: Plasma has no
setting for it, a panel has the Global Menu widget or not. This takes the file apart and puts it
together again. Another file has the panels' sizes ("views" below).
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from retheme.personal import Layout

VIEWS = "plasmashellrc"
VIEW = "PlasmaViews"
PANEL = "org.kde.panel"
TRAY = "org.kde.plasma.private.systemtray"  # apart from its panel in older versions
MENUS = "org.kde.plasma.appmenu"
#: widgets that are nothing by themselves
_GAPS = ("org.kde.plasma.panelspacer", "org.kde.plasma.marginsseparator")

GLOBAL, WINDOW = "global", "window"
TOP = "3"  # Plasma::Types::TopEdge
_TOP = re.compile(r"Containments\]\[(\d+)")
_WIDGET = re.compile(r"Containments\]\[(\d+)\]\[Applets\]\[(\d+)")
_NUMBER = re.compile(r"(?<=Containments\]\[)\d+|(?<=Applets\]\[)\d+")


def panels(layout: Layout) -> list[str]:
    """The groups of the panels, and of what belongs to them."""
    return [g for g, keys in layout.items()
            if _TOP.fullmatch(g) and keys.get("plugin") in (PANEL, TRAY)]  # fmt: skip


def _below(group: str, tops: list[str]) -> bool:
    return any(group == t or group.startswith(f"{t}][") for t in tops)


def split(layout: Layout) -> tuple[Layout, Layout]:
    """The desktops (and everything else in the file), and the panels."""
    tops = panels(layout)
    return ({g: k for g, k in layout.items() if not _below(g, tops)},
            {g: k for g, k in layout.items() if _below(g, tops)})  # fmt: skip


def _numbers(layout: Layout) -> set[int]:
    return {int(n) for g in layout for n in _NUMBER.findall(g)}


def join(desktops: Layout, bars: Layout, views: Layout) -> tuple[Layout, Layout]:
    """Both in one file. Widgets are known by numbers: if some are taken, the panels get
    others."""
    used, own = _numbers(desktops), _numbers(bars)
    if not used & own:
        return {**desktops, **bars}, views
    step = max(used | own) + 1 - min(own)

    def more(match: re.Match) -> str:
        return str(int(match[0]) + step)

    moved = {}
    for group, keys in bars.items():
        keys = dict(keys)
        for key in ("AppletOrder", "SystrayContainmentId"):
            if keys.get(key):
                keys[key] = re.sub(r"\d+", more, keys[key] or "")
        moved[_NUMBER.sub(more, group)] = keys
    sizes = {re.sub(r"(?<=\]\[Panel )\d+", more, g): k for g, k in views.items()}
    return {**desktops, **moved}, sizes


# ------------------------------------------------------------------ menus


def _widgets(layout: Layout) -> dict[str, dict[str, str]]:
    """Panel -> its widgets, group -> plugin."""
    out: dict[str, dict[str, str]] = {p: {} for p in panels(layout) if layout[p]["plugin"] == PANEL}
    for group, keys in layout.items():
        match = _WIDGET.fullmatch(group)
        if match and (panel := f"Containments][{match[1]}") in out:
            out[panel][group] = keys.get("plugin") or ""
    return out


def menus(layout: Layout) -> str:
    """Where programs show their menus: ``GLOBAL`` or ``WINDOW``."""
    found = any(MENUS in own.values() for own in _widgets(layout).values())
    return GLOBAL if found else WINDOW


def _order(layout: Layout, panel: str) -> list[str]:
    text = layout.get(f"{panel}][General", {}).get("AppletOrder") or ""
    return text.split(";") if text else [g.rpartition("[")[2] for g in _widgets(layout)[panel]]


def with_menus(layout: Layout, views: Layout, where: str) -> tuple[Layout, Layout]:
    """The layout with the menus there, and nothing else changed."""
    if menus(layout) == where:
        return layout, views
    layout = {g: dict(k) for g, k in layout.items()}
    return _with_bar(layout, views) if where == GLOBAL else _without_bar(layout, views)


def _with_bar(layout: Layout, views: Layout) -> tuple[Layout, Layout]:
    """In the panel at the top of the first screen, before its first gap; without one, in a new
    thin panel."""
    new = max(_numbers(layout), default=0) + 1
    found = _widgets(layout)
    tops = [p for p in found if layout[p].get("location") == TOP
            and int(layout[p].get("lastScreen") or 0) <= 0]  # fmt: skip
    if not tops:
        panel = f"Containments][{new}"
        layout[panel] = {"activityId": "", "formfactor": "2", "immutability": "1",
                         "lastScreen": "0", "location": TOP, "plugin": PANEL,
                         "wallpaperplugin": "org.kde.image"}  # fmt: skip
        views = {**views, f"{VIEW}][Panel {new}": {"floating": "0"},
                 f"{VIEW}][Panel {new}][Defaults": {"thickness": "26"}}  # fmt: skip
        new, order, at = new + 1, [], 0
    else:
        panel = tops[0]
        order = _order(layout, panel)
        gaps = [i for i, n in enumerate(order)
                if found[panel].get(f"{panel}][Applets][{n}") == _GAPS[0]]  # fmt: skip
        at = gaps[0] if gaps else len(order)
    layout[f"{panel}][Applets][{new}"] = {"immutability": "1", "plugin": MENUS}
    order.insert(at, str(new))
    layout.setdefault(f"{panel}][General", {})["AppletOrder"] = ";".join(order)
    return layout, views


def _without_bar(layout: Layout, views: Layout) -> tuple[Layout, Layout]:
    """Without the widget, and without a panel that had nothing else in it."""
    gone: list[str] = []
    for panel, own in _widgets(layout).items():
        bars = [g for g, plugin in own.items() if plugin == MENUS]
        if bars and all(p == MENUS or p in _GAPS for p in own.values()):
            gone.append(panel)
        elif bars:
            numbers = {g.rpartition("[")[2] for g in bars}
            general = layout.get(f"{panel}][General", {})
            if general.get("AppletOrder"):
                left = [n for n in _order(layout, panel) if n not in numbers]
                general["AppletOrder"] = ";".join(left)
            gone += bars
    sizes = [f"{VIEW}][Panel {p.rpartition('[')[2]}" for p in gone if _TOP.fullmatch(p)]
    return ({g: k for g, k in layout.items() if not _below(g, gone)},
            {g: k for g, k in views.items() if not _below(g, sizes)})  # fmt: skip


def stored(where: Mapping) -> str:
    """The value in the form personal settings are stored in, and back."""
    return where["menubar"][""]["menus"]


def value(where: str) -> dict[str, dict[str, dict[str, str | None]]]:
    return {"menubar": {"": {"menus": where}}}
