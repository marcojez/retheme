"""Where things live, following the XDG variables."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path


def _xdg(variable: str, default: str) -> Path:
    value = os.environ.get(variable)
    return Path(value) if value else Path.home() / default


def config() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config")


def data() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share")


def state() -> Path:
    return _xdg("XDG_STATE_HOME", ".local/state") / "retheme"


def installed() -> Path:
    """The installed built-in themes."""
    return data() / "retheme" / "themes"


def snapshots() -> Path:
    """All other themes: saved and imported ones."""
    return data() / "retheme" / "snapshots"


def data_dirs() -> list[Path]:
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [data(), *(Path(p) for p in system.split(":") if p)]


def find_data(relative: str) -> Path | None:
    """The first ``relative`` path under the data folders, the user's first."""
    return next((d / relative for d in data_dirs() if (d / relative).exists()), None)


# ------------------------------------------------------------------ portable names


def roots() -> dict[str, Path]:
    return {"config": config(), "data": data(), "home": Path.home()}


def expand(text: str) -> Path:
    """An absolute path from what a user writes (``~/x``, or relative to the home)."""
    return Path(os.path.normpath(Path.home() / Path(text).expanduser()))


def name(path: Path) -> str:
    """``~/.config/kate/x`` as ``config/kate/x``: the same on every computer."""
    for root, folder in roots().items():
        if path != folder and path.is_relative_to(folder):
            return f"{root}/{path.relative_to(folder)}"
    raise ValueError(f"{path} is not inside the home folder")


def place(name: str, where: Mapping[str, Path] | None = None) -> Path:
    """The inverse of :func:`name`; refuses to leave the home folder."""
    root, _, rest = name.partition("/")
    folder = (where or roots()).get(root)
    if folder is None or not rest or ".." in Path(rest).parts or Path(rest).is_absolute():
        raise ValueError(f"not a path retheme can use: {name}")
    return folder / rest
