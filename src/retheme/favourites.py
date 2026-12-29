"""The application menu's favourites, which KDE keeps apart from the panels.

Which programs they are is in the activity manager's database, and is changed by asking it.
Their order is in a file, once for each menu, which the menu reads when Plasma starts.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from retheme import live, paths
from retheme.kconfig import KFile

ORDER = "kactivitymanagerd-statsrc"
AGENT = "org.kde.plasma.favorites.applications"


def _database() -> Path:
    return paths.data() / "kactivitymanagerd/resources/database"


def _short(resource: str) -> str:
    return resource.removeprefix("applications:")


def _links() -> dict[str, list[str]]:
    """Program -> the activities it is a favourite in."""
    out: dict[str, list[str]] = {}
    with sqlite3.connect(f"file:{_database()}?mode=ro", uri=True, timeout=3) as base:
        rows = base.execute("SELECT targettedResource, usedActivity FROM ResourceLink "
                            "WHERE initiatingAgent = ?", (AGENT,)).fetchall()  # fmt: skip
    base.close()
    for resource, activity in rows:
        out.setdefault(_short(resource), []).append(activity)
    return out


def read(config: Path | None = None) -> list[str] | None:
    """The programs, in order; None if there is no telling."""
    if not _database().exists():
        return None
    try:
        have = _links()
    except sqlite3.Error:
        return None
    order: list[str] = []
    content = KFile.read((config or paths.config()) / ORDER)
    for group in sorted(content.groups(), key=lambda g: not g.endswith("-global")):
        if group.startswith("Favorites-"):
            order += [_short(p) for p in (content.get(group, "ordering") or "").split(",")]
    return [p for p in dict.fromkeys(order) if p in have] + [p for p in have if p not in order]


def write(programs: list[str]) -> None:
    """Make these the favourites. Plasma must not be running, or keeps its own order."""
    have = _links()
    for program in have.keys() - set(programs):
        for activity in have[program]:
            live.link_favourite(AGENT, _resource(program), activity, False)
    for program in programs:
        if program not in have:
            live.link_favourite(AGENT, _resource(program), ":global", True)
    file = paths.config() / ORDER
    content = KFile.read(file)
    for group in content.groups():
        if group.startswith("Favorites-"):
            content.set(group, "ordering", ",".join(programs))
    content.write(file)


def _resource(program: str) -> str:
    return program if "://" in program or program.startswith("/") else f"applications:{program}"
