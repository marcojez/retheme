"""Snapshots: a named copy of some parts of the desktop's settings.

An installed theme is stored in the same form. The difference: a snapshot is ``complete``
(loading it also removes settings of its parts that it does not have, so nothing is left
over from the previous look), a theme only sets what it names and keeps, say, the size of
the mouse pointer.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from retheme import paths, shortcuts
from retheme.kconfig import KFile, base_name
from retheme.parts import PARTS, Part, Settings

FORMAT = 1
#: part -> file (``config/kate/...``) -> SHA-256, or None: there was no such file
Files = dict[str, dict[str, str | None]]


@dataclass
class Wallpaper:
    """One screen's wallpaper: Plasma's plugin and its settings."""

    screen: int
    plugin: str
    config: dict[str, object]
    copy: str | None = None  # the picture's file name in the snapshot's folder


@dataclass
class Snapshot:
    name: str
    kind: str  # "theme" or "snapshot"
    parts: dict[str, Settings]
    complete: bool = True
    title: str = ""
    package: str | None = None  # kdedefaults/package, the Global Theme they belong to
    wallpapers: list[Wallpaper] = field(default_factory=list)
    files: Files = field(default_factory=dict)
    folder: Path | None = None
    #: where the files' contents are, by root (``config``, ``data``, ``home``)
    source: Mapping[str, Path] | None = None

    # ------------------------------------------------------------------ files

    def dump(self) -> str:
        data = {
            "format": FORMAT, "name": self.name, "kind": self.kind, "title": self.title,
            "complete": self.complete, "package": self.package, "parts": self.parts,
            "files": self.files, "wallpapers": [vars(w) for w in self.wallpapers],
        }  # fmt: skip
        return json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n"

    @classmethod
    def parse(cls, text: str, folder: Path | None = None) -> Snapshot:
        d = json.loads(text)
        if d.get("format") != FORMAT:
            raise ValueError(f"unknown snapshot format {d.get('format')!r}")
        return cls(
            name=d["name"], kind=d["kind"], parts=d["parts"], complete=d["complete"],
            title=d["title"], package=d["package"], files=d.get("files", {}),
            wallpapers=[Wallpaper(**w) for w in d["wallpapers"]], folder=folder,
            source=stored(folder) if folder else None,
        )  # fmt: skip

    @classmethod
    def load(cls, file: Path) -> Snapshot:
        return cls.parse(file.read_text(encoding="utf-8"), file.parent)

    def save(self, folder: Path) -> None:
        """Write to ``folder`` (replaced if it exists), copying files and pictures along."""
        fresh = folder.with_name(f".{folder.name}.new")
        shutil.rmtree(fresh, ignore_errors=True)
        fresh.mkdir(parents=True)
        for w in self.wallpapers:
            picture = image_file(w)
            if picture and picture.is_file() and picture.is_relative_to(Path.home()):
                w.copy = f"wallpaper-{w.screen}{picture.suffix}"
                shutil.copyfile(picture, fresh / w.copy)
        for name in self.contents():
            target = paths.place(name, stored(fresh))
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(paths.place(name, self.source), target)
        (fresh / "snapshot.json").write_text(self.dump(), encoding="utf-8")
        if folder.exists():
            shutil.rmtree(folder)
        fresh.rename(folder)
        self.folder, self.source = folder, stored(folder)

    def contents(self) -> list[str]:
        """The names of the files that come with it."""
        return sorted(n for names in self.files.values() for n, digest in names.items() if digest)

    # ------------------------------------------------------------------ parts

    def has(self) -> tuple[str, ...]:
        """The parts that are in it, in the usual order."""
        return tuple(p for p in PARTS if self.parts.get(p) or self.files.get(p))

    def only(self, parts: Iterable[str]) -> Snapshot:
        keep = set(parts)
        return replace(
            self, parts={k: v for k, v in self.parts.items() if k in keep},
            files={k: v for k, v in self.files.items() if k in keep},
            wallpapers=self.wallpapers if "look" in keep else [],
        )  # fmt: skip

    def with_panels(self, other: Snapshot) -> Snapshot:
        return replace(self, parts={**self.parts, "panels": other.parts["panels"]})

    # ------------------------------------------------------------------ settings

    def value(self, file: str, group: str, key: str) -> str | None:
        """The setting in effect: the file's own, else the Global Theme's."""
        for part in self.parts.values():
            for name in (file, f"kdedefaults/{file}"):
                found = part.get(name, {}).get(group, {}).get(key)
                if found is not None:
                    return found
        return None


def stored(folder: Path) -> dict[str, Path]:
    return {root: folder / "files" / root for root in ("config", "data", "home")}


def image_file(w: Wallpaper) -> Path | None:
    image = w.config.get("Image")
    if not isinstance(image, str) or not image:
        return None
    return Path(image.removeprefix("file://"))


def digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except (FileNotFoundError, NotADirectoryError):
        return None


# ------------------------------------------------------------------ taking one


def capture(
    name: str,
    parts: Iterable[str] = ("look",),
    title: str = "",
    source: Mapping[str, Path] | None = None,
) -> Snapshot:
    """The settings as they are, or those below other folders (``source``); without the
    wallpaper, which only Plasma knows (``live.wallpapers``)."""
    where = source or paths.roots()
    config = where["config"]
    taken: dict[str, Settings] = {}
    files: Files = {}
    for part in (PARTS[p] for p in parts):
        settings: Settings = {}
        for file in part.files:
            for group, key, value in part.select(file, KFile.read(config / file)):
                settings.setdefault(file, {}).setdefault(group, {})[key] = value
        taken[part.name] = settings
        if part.all_trees():
            files[part.name] = {n: digest(paths.place(n, where)) for n in _walk(part, where)}
    package = config / "kdedefaults" / "package"
    return Snapshot(
        name=name, kind="snapshot", parts=taken, title=title or name, files=files, source=where,
        package=package.read_text().strip() if package.exists() else None,
    )  # fmt: skip


def _walk(part: Part, where: Mapping[str, Path]) -> list[str]:
    """Every regular file in the part's trees (links are followed for files only)."""
    names = []
    for tree in part.all_trees():
        top = paths.place(tree, where)
        if top.is_file():
            names.append(tree)
        elif top.is_dir():
            names += [f"{tree}/{p.relative_to(top)}" for p in top.rglob("*") if p.is_file()]
    return sorted(names)


# ------------------------------------------------------------------ comparing


@dataclass(frozen=True)
class Change:
    file: str
    group: str
    key: str
    old: str | None
    new: str | None
    part: str = "look"


def plan(target: Snapshot) -> tuple[list[Change], dict[str, KFile]]:
    """What loading ``target`` changes in the settings, and the edited files."""
    config = paths.config()
    changes: list[Change] = []
    edited: dict[str, KFile] = {}
    for part_name, settings in target.parts.items():
        part = PARTS[part_name]
        # shortcuts of programs the snapshot does not know stay
        complete = (target.complete or part_name != "look") and part_name != "shortcuts"
        for file in dict.fromkeys((*settings, *(part.files if complete else ()))):
            content = edited.get(file) or KFile.read(config / file)
            wanted = {(g, k): v for g, keys in settings.get(file, {}).items()
                      for k, v in keys.items()}  # fmt: skip
            present = {(g, k): v for g, k, v in part.select(file, content)}
            if complete:
                wanted |= {gk: None for gk in present if gk not in wanted}
            set_names = {(g, base_name(k)) for (g, k), v in wanted.items() if v is not None}
            touched = False
            for (group, key), value in wanted.items():
                old = content.get(group, key)
                if value is None and old is not None and (group, base_name(key)) in set_names:
                    continue  # the same key with other options is about to be set
                if part_name == "shortcuts" and shortcuts.same(group, key, old, value):
                    continue
                if old != value or (value is not None and (group, key) not in present):
                    content.set(group, key, value)
                    content.drop_empty(group) if value is None else None
                    changes.append(Change(file, group, key, old, value, part_name))
                    touched = True
            if touched:
                edited[file] = content
    return changes, edited


def plan_files(target: Snapshot) -> list[Change]:
    """The files loading ``target`` replaces, adds or removes. Files a snapshot does not
    mention stay; the ones it knows to have been absent (only undo states do) go."""
    out = []
    for part, names in target.files.items():
        for name, new in names.items():
            old = digest(paths.place(name))
            if old != new:
                out.append(Change(name, "", "", old, new, part))
    return out
