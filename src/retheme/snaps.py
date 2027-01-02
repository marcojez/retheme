"""The theme's icons for programs installed as snaps.

The menu entry of a snap (Firefox, in Kubuntu) names a picture inside it, so no icon theme is ever asked. While
icons from a theme are loaded, the user's folder has a copy of the entry that names an icon instead. It goes by the same
file name, so it replaces the entry everywhere: in menus, pinned, as the default browser, and for open windows.

- Only entries whose icon the theme has are copied, and never over one that is there already. A copy starts with
  a checksum of itself: one that somebody changed is theirs from then on.
- With another icon theme, chosen in the system's settings, the name has to lead somewhere, too: the snap's picture is
  linked where icon themes look last.
- KDE ignores an entry whose ``TryExec`` is gone, so none stays in the menus when the snap is removed.
"""

from __future__ import annotations

import hashlib
import shlex
from collections.abc import Iterator
from pathlib import Path

from retheme import assets, paths
from retheme.kconfig import KFile, write_atomic

ENTRY = "Desktop Entry"
_MARK = "# Copied by retheme, for the theme's icon. To change it, take out this line. "
_LAST = "hicolor"


def follow(theme: str | None) -> None:
    """Give snaps the icons of this icon theme; None takes the copies away."""
    wanted = {}
    for file in _entries() if theme else ():
        entry = KFile.read(file)
        name = assets.icon(str(theme), _names(file, entry)) if _takes_picture(entry) else None
        if name:
            wanted[file.name] = entry, name
    folder = paths.data() / "applications"
    for copy in folder.glob("*_*.desktop"):
        if copy.name not in wanted and _ours(copy):
            _unlink_picture(KFile.read(copy))
            copy.unlink()
    for file, (entry, name) in wanted.items():
        copy = folder / file
        if (copy.exists() or copy.is_symlink()) and not _ours(copy):
            continue
        _link_picture(name, Path(str(entry.get(ENTRY, "Icon"))))
        entry.set(ENTRY, "Icon", name)
        entry.set(ENTRY, "TryExec", _program(entry))
        content = _marked(entry.text())
        if not copy.exists() or copy.read_bytes() != content:
            write_atomic(copy, content)


def _entries() -> Iterator[Path]:
    for folder in paths.data_dirs():
        if folder.parts[-2:] == ("snapd", "desktop"):
            yield from sorted((folder / "applications").glob("*_*.desktop"))


def _takes_picture(entry: KFile) -> bool:
    return (entry.get(ENTRY, "Icon") or "").startswith("/") and bool(_program(entry))


def _program(entry: KFile) -> str | None:
    """``/snap/bin/firefox``, which older versions of snapd start with ``env X=…``."""
    try:
        words = shlex.split(entry.get(ENTRY, "Exec") or "")
    except ValueError:
        return None
    return next((w for w in words if w.startswith("/")), None)


def _names(file: Path, entry: KFile) -> list[str]:
    """What icon themes may call it, the most exact first. Not just ``calc`` for a program of a snap with
    several, as that could be anyone's."""
    snap = (entry.get(ENTRY, "X-SnapInstanceName") or "").partition("_")[0]
    app, own = entry.get(ENTRY, "X-SnapAppName") or "", file.stem.partition("_")[2]
    names = [own if "." in own else "", entry.get(ENTRY, "X-SnapCommonID") or "",
             app if app == snap else f"{snap}-{app}"]  # fmt: skip
    return [n for n in names if n.strip("-") and "/" not in n]


def _marked(text: str) -> bytes:
    content = text.encode("utf-8", "surrogateescape")
    return f"{_MARK}{hashlib.sha256(content).hexdigest()}\n".encode() + content


def _ours(copy: Path) -> bool:
    try:
        content = copy.read_bytes()
    except OSError:
        return False
    return content == _marked(content.partition(b"\n")[2].decode("utf-8", "surrogateescape"))


def _link_picture(name: str, picture: Path) -> None:
    if any(any((d / "icons" / _LAST).glob(f"*/apps/{name}.*")) for d in paths.data_dirs()):
        return
    size = "scalable" if picture.suffix == ".svg" else "256x256"
    link = paths.data() / "icons" / _LAST / size / "apps" / f"{name}{picture.suffix}"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(picture)


def _unlink_picture(copy: KFile) -> None:
    name = copy.get(ENTRY, "Icon") or ""
    for link in (paths.data() / "icons" / _LAST).glob(f"*/apps/{name}.*"):
        if link.is_symlink() and "snap" in link.readlink().parts:
            link.unlink()
