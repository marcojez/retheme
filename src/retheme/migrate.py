"""Taking over what retheme 0.1 kept: snapshots, installed themes and undo steps.

There, a snapshot was a folder ``snapshots/NAME`` that saving replaced, and the files of
retheme's own themes had no version in their names. All become versions of themes. The
snapshots' folders are kept aside, as ``old-snapshots``, until ``retheme clean``.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from retheme import config, paths, state, store
from retheme.layers import OLD_FILE, UNKNOWN_THEN, Content, Layer, capture, digest
from retheme.parts import PARTS, within


def _snapshots() -> Path:
    return paths.data() / "retheme" / "snapshots"


def kept() -> Path:
    """The snapshots as they were, for going back to 0.1."""
    return paths.data() / "retheme" / "old-snapshots"


def run() -> list[str]:
    """Convert what is there, and say so in words. Costs next to nothing if there is nothing."""
    built = [f.parent for f in sorted(paths.themes().glob(f"*/{OLD_FILE}"))]
    saved = [f.parent for f in sorted(_snapshots().glob(f"[!.]*/{OLD_FILE}"))]
    steps = [f.parent for f in sorted(state.undo_folder().glob(f"[0-9]*/{OLD_FILE}"))]
    for folder in built:
        _built_in(folder)
    for folder in saved:
        layer = Layer.load(folder)
        layer.name, layer.date = folder.name, _date(folder / OLD_FILE)
        _complete(layer)
        store.note_uses(layer)
        store.add(layer)
        target = kept() / folder.name
        shutil.rmtree(target, ignore_errors=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        folder.rename(target)
    if _snapshots().is_dir() and not any(_snapshots().iterdir()):
        _snapshots().rmdir()
    for folder in steps:
        layer = Layer.load(folder)
        store.note_uses(layer)
        layer.save(folder)
        state.write(folder, _look_from(layer.title))
    now = paths.state() / "current"
    if now.exists():
        if not state.loaded():
            state.set_loaded(_look_from(now.read_text(encoding="utf-8").strip()))
        now.unlink()
    out = []
    if saved:
        names = [f.name for f in saved]
        config.keep_loading(names)
        out.append(f"Your snapshots are themes now: {', '.join(names)}. They load the same parts "
                   f"as before, and Kate's, VS Code's and Alt+Tab's looks, which themes change now. "
                   f"{config.file()} can change that")  # fmt: skip
    return out


def _complete(layer: Layer) -> None:
    """Add how the programs look now that 0.1 left alone, so that this theme brings it back after
    one that changes them."""
    if any(within(p, "look") for p in layer.parts):
        lack = [p for p in UNKNOWN_THEN if p not in layer.parts]
        for name, content in capture(layer.name, lack).parts.items():
            layer.parts[name] = Content(content.settings, theme=layer.name)
        layer.parts = {p: layer.parts[p] for p in PARTS if p in layer.parts}


def _date(file: Path) -> str:
    return datetime.fromtimestamp(file.stat().st_mtime).astimezone().isoformat()


def _look_from(name: str) -> dict[str, str]:
    """What the note of the last theme's name says about each part."""
    v = store.newest(name) if name else None
    return {p: str(v.ref) for p in v.parts if p in PARTS and within(p, "look")} if v else {}


def _built_in(folder: Path) -> None:
    try:
        listing = json.loads((folder / "files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        listing = {}
    here = [Path(f) for names in listing.values() for f in names]
    homes = tuple(paths.roots().values())  # not where the home folder was once
    names = {paths.name(f): f for f in here if f.is_file() and any(map(f.is_relative_to, homes))}
    layer = Layer.load(folder)
    layer.date, layer.family = _date(folder / OLD_FILE), store.RETHEME
    layer.assets = {name: digest(file) or "" for name, file in names.items()}
    store.add(layer, {name: file.read_bytes() for name, file in names.items()})
    entries = store.register()
    for name in names:
        owners = entries.setdefault(name, [])
        if str(layer.ref) not in owners:
            owners.append(str(layer.ref))
    store.set_register(entries)
    for old in (OLD_FILE, "files.json"):
        (folder / old).unlink(missing_ok=True)
