"""Where things live, following the XDG variables."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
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


def themes() -> Path:
    """Every version of every theme: ``themes/NAME/HASH``."""
    return data() / "retheme" / "themes"


#: folders laid out like ``roots()`` that are searched, too: versions not in KDE's folders now
_also: list[Path] = []


@contextmanager
def also(folders: Iterable[Path]) -> Iterator[None]:
    """Find what these versions of themes have as if it were in place."""
    before = _also[:]
    _also.extend(folders)
    try:
        yield
    finally:
        _also[:] = before


def data_dirs() -> list[Path]:
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [data(), *(Path(p) for p in system.split(":") if p)]


def find_data(relative: str) -> Path | None:
    """The first ``relative`` path under the data folders, the user's first."""
    folders = (*data_dirs(), *(f / "data" for f in _also))
    return next((d / relative for d in folders if (d / relative).exists()), None)


def find_config(relative: str) -> Path | None:
    folders = (config(), *(f / "config" for f in _also))
    return next((d / relative for d in folders if (d / relative).exists()), None)


def own_data() -> list[Path]:
    """The user's data folder, and those of versions that are searched, too."""
    return [data(), *(f / "data" for f in _also)]


def found(path: Path) -> Path | None:
    """The file or folder itself, or where a version that is not in KDE's folders has it."""
    try:
        inside = [f / name(path) for f in _also]
    except ValueError:  # not in the home folder
        inside = []
    return next((p for p in (path, *inside) if p.exists()), None)


def picture(path: Path) -> tuple[str, str]:
    """What a picture is called in the wallpaper folder if a pack brings it, and which file in there
    it is: a wallpaper can be a folder with several sizes. Only the path decides, as it is all
    that another computer knows."""
    found = re.fullmatch(r"/(?:.*/)?share/wallpapers/([^/]+)/?(.*)", str(path))
    if found:
        return found[1], found[2]
    mark = hashlib.sha256(str(path).encode()).hexdigest()[:8]
    return f"{path.stem}-{mark}{path.suffix}", ""


def here(address: str) -> str:
    """The address of a picture, or where a pack put it if it is not there."""
    path = Path(address.removeprefix("file://"))
    if not path.is_absolute() or path.exists():
        return address
    name, inside = picture(path)
    there = find_data(f"wallpapers/{name}")
    if not there:
        return address
    if inside and (there / inside).exists():
        there /= inside
    start, end = "file://" * address.startswith("file://"), "/" * address.endswith("/")
    return f"{start}{there}{end}"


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


# ------------------------------------------------------------------ portable texts

#: stands for a version's own hash in what the hash is made from
VERSION = "@VERSION@"
SHORT = 7  # how much of a hash is shown, and used in file names


def portable(value, version: str = ""):
    """Settings without what is only true here: the home folder and, for files of the theme
    itself, the name of its version."""
    for folder, mark in ((data(), "@DATA@"), (config(), "@CONFIG@"), (Path.home(), "@HOME@")):
        value = _swap(value, re.compile(re.escape(str(folder)) + r"(?=/|$)"), mark)
    return _swap(value, _version(version), f"-{VERSION}") if version else value


def local(value, version: str = ""):
    """The inverse of :func:`portable`."""
    for folder, mark in ((data(), "@DATA@"), (config(), "@CONFIG@"), (Path.home(), "@HOME@")):
        value = _swap(value, re.compile(f"{mark}(?=/|$)"), str(folder))
    return _swap(value, re.compile(f"-{VERSION}"), f"-{version[:SHORT]}") if version else value


def renamed(value, version: str, new: str):
    """With ``new`` in place of the dash and hash in the names of a version's files."""
    return _swap(value, _version(version), new)


def _version(version: str) -> re.Pattern:
    return re.compile(f"-{version[:SHORT]}(?![0-9a-f])")


def _swap(value, old: re.Pattern, new: str):
    if isinstance(value, str):
        return old.sub(lambda m: new, value)
    if isinstance(value, list):
        return [_swap(v, old, new) for v in value]
    if isinstance(value, dict):
        return {_swap(k, old, new): _swap(v, old, new) for k, v in value.items()}
    return value
