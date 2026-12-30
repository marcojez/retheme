"""How large Dolphin shows icons: a part of its own (``look.apps.dolphin``), also in themes from before
retheme 0.7.

A theme's sizes are defaults (``kdedefaults``); what somebody chose in Dolphin itself, in ``dolphinrc``,
wins over them. The part has both. Before, the first were stored with ``look.colors``, which has all
defaults that belong nowhere else, and the second with the rest of ``apps.dolphin``.

They still are, wherever reading them again gives the same: so older versions of retheme can load such a
theme, and a version keeps its hash. A theme with one of those parts that does not have this one says so
(``lacks``). The functions here are about parts as they are stored.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from retheme.parts import DEFAULTS, DOLPHIN, part_of

FILE = "dolphinrc"
USUAL = f"{DEFAULTS}{FILE}"
COLOURS, REST = "look.colors", "apps.dolphin"
NOTE = "zoom.json"  # in undo steps of 0.6

Stored = dict[str, dict]
Silent = tuple[str, ...]


def _taken(content: Mapping, file: str) -> tuple[dict, dict]:
    """What a part has without the sizes in this file, and these."""
    sizes: dict[str, dict] = {}
    left: dict[str, dict] = {}
    for group, keys in content.get("settings", {}).get(file, {}).items():
        for key, value in keys.items():
            of = sizes if part_of(FILE, group, key) == DOLPHIN else left
            of.setdefault(group, {})[key] = value
    if not sizes:
        return dict(content), {}
    settings = {f: groups for f, groups in (content["settings"] | {file: left}).items() if groups}
    return {k: v for k, v in (dict(content) | {"settings": settings}).items() if v}, sizes


def _given(content: Mapping, file: str, sizes: Mapping) -> dict:
    """What a part has together with these sizes."""
    settings = content.get("settings", {})
    groups = dict(settings.get(file, {}))
    for group, keys in sizes.items():
        groups[group] = groups.get(group, {}) | keys
    return dict(content) | {"settings": settings | {file: groups}}


def apart(parts: Mapping[str, dict]) -> tuple[Stored, Silent]:
    """Parts as they are stored -> with the sizes as one of them, and the files for which a theme from
    before does not say anything: what is there stays."""
    out = dict(parts)
    if DOLPHIN in out or not {COLOURS, REST} & set(out):
        return out, ()
    own: dict = {}
    usual: dict = {}
    if REST in out:
        out[REST], own = _taken(out[REST], FILE)
    if COLOURS in out:
        out[COLOURS], usual = _taken(out[COLOURS], USUAL)
    if own or usual:
        sizes = {f: found for f, found in ((FILE, own), (USUAL, usual)) if found}
        out[DOLPHIN] = {"settings": sizes}
    elif pointer := next((out[p]["from"] for p in (REST, COLOURS) if "from" in out.get(p, {})), ""):
        out[DOLPHIN] = {"from": pointer}
        return out, ()
    else:
        out[DOLPHIN] = {}
    if COLOURS not in out:
        return out, (USUAL,)
    return out, (FILE,) if REST not in out and not usual else ()


def together(parts: Mapping[str, dict], silent: Iterable[str] = ()) -> Stored:
    """The way back: how the parts are stored. ``silent``: what ``apart`` said about them."""
    silent = tuple(silent)
    out = {name: content for name, content in parts.items() if name != DOLPHIN}
    if DOLPHIN not in parts:
        return out
    settings = parts[DOLPHIN].get("settings", {})
    for name, file in ((REST, FILE), (COLOURS, USUAL)):
        if settings.get(file) and name in out and "from" not in out[name]:
            out[name] = _given(out[name], file, settings[file])
    if apart(out) == (dict(parts), silent):
        return out
    if silent and not parts[DOLPHIN]:  # alone it would say that there are no sizes
        return {name: content for name, content in parts.items() if name != DOLPHIN}
    return dict(parts)


def lacks(parts: Mapping[str, dict]) -> dict | None:
    """For parts without the sizes: what one would take a theme from before for that has these. If that is
    a pointer, it would be another theme; else only one that is silent, which older versions may well read."""
    found = apart(parts)[0].get(DOLPHIN)
    return None if found is None or found.get("settings") else found


def noted(folder: Path) -> tuple[dict, Silent] | None:
    """For an undo step from before 0.7: the sizes that were chosen in Dolphin, and what it is silent
    about. 0.6 noted them next to the step if they were about to go; else they stay as they are."""
    file = folder / "theme.json"
    data = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"parts": {}}
    have = data["parts"]
    if DOLPHIN in have or "lacks" in data or REST in have or COLOURS not in have:
        return None
    try:
        found = json.loads((folder / NOTE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, (FILE,)
    sizes: dict[str, dict] = {}
    for group, key, size in found:
        sizes.setdefault(group, {})[key] = size
    return sizes, ()
