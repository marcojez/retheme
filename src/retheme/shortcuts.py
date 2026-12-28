"""Global shortcuts: KDE's text for keys, and Qt's numbers for them.

KWin holds the shortcuts in memory and writes ``kglobalshortcutsrc`` itself, so an edited
file would be overwritten: running sessions are told over D-Bus instead, in numbers.
``data/keys.json`` has Qt's key names (``tools/export_keys.py``).
"""

from __future__ import annotations

import functools
import json
import re
from importlib import resources

_MODIFIERS = {"Shift+": 0x02000000, "Ctrl+": 0x04000000, "Alt+": 0x08000000, "Meta+": 0x10000000,
              "Num+": 0x20000000}  # fmt: skip


def active(value: str | None) -> list[str]:
    """The keys in effect, from ``keys,default keys,description`` (keys split by ``\\\\t``)."""
    if value is None:
        return []
    first = re.split(r"(?<!\\),", value, maxsplit=1)[0].replace("\\,", ",")
    return [k for k in first.split("\\t") if k and k != "none"]


def same(group: str, key: str, old: str | None, new: str | None) -> bool:
    """Whether two entries mean the same keys (None: there is no entry). Descriptions change
    with the language, and do not count."""
    if key.startswith("_k_"):
        return True
    if (old is None) != (new is None) and group.startswith("services]["):
        return False  # without an entry, a program has the keys its desktop file asks for
    return set(active(old)) == set(active(new))  # KWin has an order of its own


@functools.cache
def _names() -> dict[str, int]:
    return json.loads(resources.files("retheme").joinpath("data/keys.json").read_text())


def code(text: str) -> tuple[int, int, int, int]:
    """Qt's numbers for a key combination, or a sequence of up to four of them."""
    numbers = []
    for step in text.split(", ") if ", " in text and text != ", " else [text]:
        number, rest = 0, step
        found = True
        while found:
            found = False
            for name, bit in _MODIFIERS.items():
                if rest.startswith(name) and len(rest) > len(name):
                    number, rest, found = number | bit, rest[len(name) :], True
        key = _names().get(rest)
        if key is None:
            if len(rest) != 1:
                raise ValueError(f"unknown key {rest!r} in {text!r}")
            key = ord(rest.upper())
        numbers.append(number | key)
    if len(numbers) > 4:
        raise ValueError(f"too many keys in {text!r}")
    return tuple(numbers + [0] * (4 - len(numbers)))  # type: ignore[return-value]


def action(group: str, key: str) -> list[str]:
    """KGlobalAccel's name for a line of the file: component, action (descriptions blank)."""
    return [group.split("][")[-1], key, "", ""]
