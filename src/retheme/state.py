"""What is in use: which theme each part of the desktop came from, and the steps of undo and redo."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from retheme import paths
from retheme.kconfig import write_atomic
from retheme.layers import Ref
from retheme.parts import PARTS

LOADED = "loaded.json"
UNDO, REDO = "undo", "redo"  # both keep states of the desktop, in folders called so


def loaded() -> dict[str, str]:
    """Part -> the version it came from ("amiga@9c41…"), as far as retheme loaded it."""
    return read(paths.state())


def read(folder: Path) -> dict[str, str]:
    try:
        found = json.loads((folder / LOADED).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {p: found[p] for p in PARTS if p in found}


def set_loaded(parts: Mapping[str, str | None]) -> None:
    """Note where these parts are from (None: not from a theme); the others stay."""
    write(paths.state(), {**loaded(), **parts})


def write(folder: Path, parts: Mapping[str, str | None]) -> None:
    text = json.dumps({p: parts[p] for p in PARTS if parts.get(p)}, indent=1, ensure_ascii=False)
    write_atomic(folder / LOADED, (text + "\n").encode())


def current() -> str:
    """The name of the theme most of the look came from ("" if none): that of its colours."""
    return Ref.parse(loaded().get("look.colors", "")).name


def folder(kind: str) -> Path:
    return paths.state() / kind


def entries(kind: str) -> list[Path]:
    """Saved states, newest first: the one that undo or redo goes to next."""
    return sorted((p for p in folder(kind).glob("[0-9]*") if p.is_dir()), reverse=True)


def undo_folder() -> Path:
    return folder(UNDO)


def undo_entries() -> list[Path]:
    return entries(UNDO)


def steps() -> list[tuple[str, Path]]:
    """All of both, with what they are called: "undo step 1". Whatever they need has to stay."""
    return [(f"{kind} step {number}", path) for kind in (UNDO, REDO) for number, path in enumerate(entries(kind), 1)]
