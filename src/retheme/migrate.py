"""Taking over what retheme 0.1 kept: snapshots, installed themes and undo steps.

There, a snapshot was a folder ``snapshots/NAME`` that saving replaced, and the files of
retheme's own themes had no version in their names. All become versions of themes. The
snapshots' folders are kept aside, as ``old-snapshots``, until ``retheme clean``.

And what 0.11 kept: a Konsole profile for each theme (``_one_profile``).
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from retheme import config, konsole, paths, state, store
from retheme.kconfig import KFile
from retheme.layers import OLD_FILE, UNKNOWN_THEN, Content, Layer, Ref, capture, digest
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
    return out + _one_profile()


def _one_profile() -> list[str]:
    """Before 0.12, every installed theme had its profile in Konsole's folder, and so in its menus. Take
    them out, and have the one in use as that for all themes."""
    files = {f"{konsole.FOLDER}{f.name}" for f in paths.place(konsole.FOLDER + "x").parent.glob("*.profile")}
    entries = store.register() if files - set(konsole.SHARED) else {}
    old: dict[str, list[Layer]] = {}
    for name in files & entries.keys() - set(konsole.SHARED):
        found = [v for text in entries[name] if (v := store.get(Ref.parse(text)))]
        if not found or any(name == f"{konsole.FOLDER}{v.value(konsole.FILE, *konsole.DEFAULT)}" for v in found):
            old[name] = found
    for name in files - entries.keys():  # a profile of the user's may be made from a theme's
        old.pop(konsole.FOLDER + Path(KFile.read(paths.place(name)).get("General", "Parent") or "").name, None)
    if not old:
        return []
    settings = KFile.read(paths.config() / konsole.FILE)
    default = settings.get(*konsole.DEFAULT) or ""
    if found := old.get(konsole.FOLDER + default):
        now = state.loaded().get(konsole.PART)
        v = max(found, key=lambda v: (str(v.ref) == now, store.age(v.date)))
        try:
            store.use_profile(v.ref, default)
        except store.StoreError:
            return []  # there is a profile of that name: loading a theme says so
        settings.set(*konsole.DEFAULT, konsole.PROFILE)
        settings.write(paths.config() / konsole.FILE)
    for file in konsole.PANELS:  # these follow Konsole if they have no default of their own
        content = KFile.read(paths.config() / file)
        if konsole.FOLDER + (content.get(*konsole.DEFAULT) or "") in old:
            content.set(*konsole.DEFAULT, None)
            content.drop_empty(konsole.DEFAULT[0])
            content.write(paths.config() / file)
    store.delete(map(paths.place, old))
    store.set_register({n: owners for n, owners in store.register().items() if n not in old})
    return [f"Konsole has one profile for all themes now, “{konsole.NAME}”, in place of one for each"]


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
