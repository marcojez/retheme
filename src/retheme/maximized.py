"""Whether maximised windows have a title bar: a part of its own (``look.titlebars.maximized``), also in themes
from before retheme 0.8.

These had the setting with the rest of ``windows.other``, if they had it at all, and still are stored that
way: so a version keeps its hash. The functions here are about parts as they are stored.
"""

from __future__ import annotations

from collections.abc import Mapping

from retheme.parts import MAXIMIZED

FILE, GROUP, KEY = "kwinrc", "Windows", "BorderlessMaximizedWindows"
BEFORE = "windows.other"


def apart(parts: Mapping[str, dict]) -> dict[str, dict]:
    """Parts as they are stored -> with the setting as one of them. If the others are to be taken from
    another theme, then this too, should it have it (:func:`retheme.store.follow`)."""
    out = dict(parts)
    have = out.get(BEFORE, {})
    if MAXIMIZED in out or not have:
        return out
    if "from" in have:
        return out | {MAXIMIZED: {"from": have["from"]}}
    groups = have.get("settings", {}).get(FILE, {})
    keys = dict(groups.get(GROUP, {}))
    if KEY not in keys:
        return out
    value = keys.pop(KEY)
    left = {g: k for g, k in (groups | {GROUP: keys}).items() if k}
    settings = {f: g for f, g in (have["settings"] | {FILE: left}).items() if g}
    out[BEFORE] = {k: v for k, v in (have | {"settings": settings}).items() if v}
    return out | {MAXIMIZED: {"settings": {FILE: {GROUP: {KEY: value}}}}}


def together(parts: Mapping[str, dict]) -> dict[str, dict]:
    """The way back: how the parts are stored."""
    if MAXIMIZED not in parts or BEFORE not in parts:
        return dict(parts)
    out = {name: content for name, content in parts.items() if name != MAXIMIZED}
    have, own = parts[BEFORE], parts[MAXIMIZED]
    if "from" not in have and "settings" in own:
        groups = have.get("settings", {}).get(FILE, {})
        groups = groups | {GROUP: groups.get(GROUP, {}) | own["settings"][FILE][GROUP]}
        out[BEFORE] = have | {"settings": have.get("settings", {}) | {FILE: groups}}
    return out if apart(out) == dict(parts) else dict(parts)
