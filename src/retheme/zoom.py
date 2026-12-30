"""How large Dolphin shows icons: a theme says so in ``kdedefaults``, and what somebody chose in
Dolphin itself, in ``dolphinrc``, wins over that.

So that a theme looks as it is meant to, the user's sizes go when one is loaded that has icons and
sizes. An undo step keeps them, and a theme that is saved gets them as its own. ``reset_zoom`` in the
configuration turns both off. All other settings of Dolphin stay as they are.
"""

from __future__ import annotations

import json
from pathlib import Path

from retheme import config, paths
from retheme.kconfig import KFile, write_atomic
from retheme.layers import Change, Layer
from retheme.parts import DEFAULTS

FILE = "dolphinrc"
OWNER = "apps.dolphin"  # the part these belong to: a theme that has it brings its own
NOTE = "zoom.json"
KEYS = (
    *((view, key) for view in ("IconsMode", "CompactMode", "DetailsMode")
      for key in ("IconSize", "PreviewSize")),
    ("PlacesPanel", "IconSize"),
)  # fmt: skip

Sizes = dict[tuple[str, str], str]


def chosen(file: str = FILE) -> Sizes:
    """The sizes somebody chose in Dolphin."""
    content = KFile.read(paths.config() / file)
    found = {at: content.get(*at) for at in KEYS}
    return {at: size for at, size in found.items() if size is not None}


def _set(file: str, sizes: Sizes, *, only: bool) -> None:
    """Write these sizes. ``only``: and no others."""
    path = paths.config() / file
    before = KFile.read(path)
    old = before.text()
    for group, key in KEYS:
        if only or (group, key) in sizes:
            before.set(group, key, sizes.get((group, key)))
            before.drop_empty(group)
    if before.text() != old:
        before.write(path)


def resets(target: Layer) -> bool:
    """Whether the user's sizes make way for those of ``target``."""
    if "look.icons" not in target.parts or OWNER in target.parts or not config.read().reset_zoom:
        return False
    return any(target.value(FILE, *at) is not None for at in KEYS)


def changes(target: Layer) -> list[Change]:
    """The sizes that go when ``target`` is loaded."""
    if not resets(target):
        return []
    return [Change(FILE, *at, size, None, OWNER) for at, size in chosen().items()]


def forget() -> None:
    _set(FILE, {}, only=True)


def note(folder: Path) -> None:
    """Keep the user's sizes, or that there are none, in an undo step."""
    found = [[*at, size] for at, size in chosen().items()]
    write_atomic(folder / NOTE, (json.dumps(found) + "\n").encode())


def restore(folder: Path) -> None:
    """Back to what an undo step has noted, if it has."""
    try:
        found = json.loads((folder / NOTE).read_text(encoding="utf-8"))
        sizes = {(group, key): size for group, key, size in found}
    except (OSError, ValueError):
        return
    _set(FILE, sizes, only=True)


def adopt() -> None:
    """Make the user's sizes those of the look, which is about to be saved. Nothing looks different."""
    if own := chosen():
        _set(f"{DEFAULTS}{FILE}", own, only=False)
        forget()
