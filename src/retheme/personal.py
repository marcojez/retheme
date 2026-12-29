"""Settings inside the panels' layout that belong to the user, not to a layout: pinned
programs, the weather's place, time zones.

Plasma keeps them with the widget they are for. They are taken out of a layout when it is
saved, and put into the widgets of the one that is loaded.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping

from retheme import paths
from retheme.kconfig import base_name, write_atomic

#: a layout's settings: group -> key -> value
Layout = dict[str, dict[str, str | None]]
#: part -> widget -> group below the widget's -> key -> value. Widgets are named by what they do,
#: their screen and their place among those on it: "tasks 0 0".
Values = dict[str, dict[str, dict[str, dict[str, str | None]]]]

_GENERAL = "Configuration][General"
_CLOCK = ("selectedTimeZones", "lastSelectedTimezone", "enabledCalendarPlugins")
_TRAY = {"General": ("hiddenItems", "shownItems"), _GENERAL: ("hiddenItems", "shownItems")}
#: part -> kind of widget -> (its plugins, its personal settings)
KINDS: dict[str, dict[str, tuple[tuple[str, ...], dict[str, tuple[str, ...]]]]] = {
    "launchers.taskbar": {
        "tasks": (("org.kde.plasma.icontasks", "org.kde.plasma.taskmanager"),
                  {_GENERAL: ("launchers",)}),
        "quicklaunch": (("org.kde.plasma.quicklaunch",), {_GENERAL: ("launcherUrls", "popupUrls")}),
    },
    "widgets": {
        "clock": (("org.kde.plasma.digitalclock",), {"Configuration][Appearance": _CLOCK}),
        "weather": (("org.kde.plasma.weather",), {"Configuration][WeatherStation": (
            "placeDisplayName", "provider", "placeInfo", "source")}),
        "tray": (("org.kde.plasma.systemtray", "org.kde.plasma.private.systemtray"), _TRAY),
        "menu": (("org.kde.plasma.kickoff", "org.kde.plasma.kicker", "org.kde.plasma.kickerdash"),
                 {"Shortcuts": ("global",)}),
        "notes": (("org.kde.plasma.notes",), {_GENERAL: ("noteId",)}),
    },
}  # fmt: skip
_WIDGET = re.compile(r"Containments\]\[(\d+)((?:\]\[Applets\]\[\d+)*)")


def _get(keys: Mapping[str, str | None], name: str) -> str | None:
    return next((v for k, v in keys.items() if base_name(k) == name), None)


def _widgets(layout: Layout) -> dict[str, tuple[str, str]]:
    """The widgets with personal settings: group -> (part, name)."""
    kinds = {plugin: (part, kind) for part, all_ in KINDS.items()
             for kind, (plugins, _) in all_.items() for plugin in plugins}  # fmt: skip
    found = []
    for group, keys in layout.items():
        match = _WIDGET.fullmatch(group)
        if match and (kind := kinds.get(_get(keys, "plugin") or "")):
            top = f"Containments][{match[1]}"
            screen = max(int(_get(layout.get(top, {}), "lastScreen") or 0), 0)
            order = (_get(layout.get(f"{top}][General", {}), "AppletOrder") or "").split(";")
            number = re.findall(r"\d+", match[2] or match[1])
            place = order.index(number[0]) if number[0] in order else len(order)
            found.append((screen, int(match[1]), place, [int(n) for n in number], group, kind))
    out: dict[str, tuple[str, str]] = {}
    count: dict[tuple[str, int], int] = {}
    for screen, _, _, _, group, (part, kind) in sorted(found):
        nth = count[kind, screen] = count.get((kind, screen), -1) + 1
        out[group] = (part, f"{kind} {screen} {nth}")
    return out


def _keys(part: str, widget: str) -> dict[str, tuple[str, ...]]:
    return KINDS[part][widget.split()[0]][1]


def owners(layout: Layout) -> dict[tuple[str, str], str]:
    """The part each personal setting is in, by group and key."""
    return {(f"{group}][{below}", key): part for group, (part, name) in _widgets(layout).items()
            for below, keys in _keys(part, name).items() for key in keys}  # fmt: skip


def split(layout: Layout) -> tuple[Layout, Values]:
    """The layout without what is personal, and that. A setting that is not made counts too:
    a taskbar without its key has Plasma's usual programs."""
    rest = {group: dict(keys) for group, keys in layout.items()}
    values: Values = {part: {} for part in KINDS}
    for group, (part, name) in _widgets(layout).items():
        own = values[part][name] = {}
        for below, names in _keys(part, name).items():
            keys = rest.get(f"{group}][{below}", {})
            for key in [k for k in keys if base_name(k) in names]:
                own.setdefault(below, {})[key] = keys.pop(key)
            if not keys:
                rest.pop(f"{group}][{below}", None)
    return rest, values


def fill(layout: Layout, values: Values) -> Layout:
    """The layout with these settings in its widgets. A widget that there are none for gets
    those of the first of its kind."""
    out = {group: dict(keys) for group, keys in layout.items()}
    for group, (part, name) in _widgets(layout).items():
        have = values.get(part, {})
        kind = name.split()[0]
        alike = sorted((n for n in have if n.split()[0] == kind),
                       key=lambda n: [int(x) for x in n.split()[1:]])  # fmt: skip
        source = name if name in have else alike[0] if alike else None
        for below, keys in (have[source] if source else {}).items():
            out.setdefault(f"{group}][{below}", {}).update(keys)
    return out


# ------------------------------------------------------------------ kept for later


def _file():
    return paths.data() / "retheme" / "personal.json"


def remembered() -> Values:
    """The last ones seen, for layouts whose taskbar the present one lacks."""
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remember(values: Values) -> None:
    text = json.dumps(values, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    write_atomic(_file(), text.encode())


def together(*several: Values) -> Values:
    """The later ones win, widget by widget."""
    out: Values = {}
    for values in several:
        for part, widgets in values.items():
            out[part] = {**out.get(part, {}), **widgets}
    return out


def programs(widgets: Mapping[str, Mapping[str, Mapping[str, str | None]]]) -> list[str]:
    """The pinned programs in a part's content, without repeats."""
    lists: Iterable[str | None] = (v for w in widgets.values() for keys in w.values()
                                   for v in keys.values())  # fmt: skip
    return list(dict.fromkeys(p for text in lists for p in (text or "").split(",") if p))
