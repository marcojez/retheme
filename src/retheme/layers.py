"""Themes as they are stored, loaded and put on top of each other.

A layer is a table: part (``look.icons``) -> its content. A part it has stands for all
settings of that part, so loading it also removes those it does not mention, and nothing is
left over from the theme before. A part it does not have stays as it is.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple

from retheme import clock, jsonc, konsole, layout, maximized, paths, personal, shortcuts, source, zoom
from retheme.kconfig import KFile, base_name
from retheme.parts import (
    APPLETS, BAR, DEFAULTS, DOLPHIN, INTERFACE, LAYOUT, MAXIMIZED, MAYBE, MENU, PARTS, PERSONAL, Settings, part_of,
    within,
)  # fmt: skip

FORMAT = 2
FILE = "theme.json"
OLD_FILE = "snapshot.json"
STEP = "undo"  # what the undo steps are called, which no theme is


class Ref(NamedTuple):
    """One version of a theme: ``amiga@9c41e07…``."""

    name: str
    hash: str

    def __str__(self) -> str:
        return f"{self.name}@{self.hash}" if self.hash else self.name

    @property
    def short(self) -> str:
        return str(Ref(self.name, self.hash[: paths.SHORT]))

    @classmethod
    def parse(cls, text: str) -> Ref:
        name, _, version = text.partition("@")
        return cls(name, version)


@dataclass
class Wallpaper:
    """One screen's wallpaper: Plasma's plugin and its settings."""

    screen: int
    plugin: str
    config: dict[str, object]
    copy: str | None = None  # the picture's file name in the theme's folder


@dataclass
class Content:
    """What a theme has for one part. Most have only settings."""

    settings: Settings = field(default_factory=dict)
    #: ``config/kate/...`` -> SHA-256, or None: there was no such file
    files: dict[str, str | None] = field(default_factory=dict)
    wallpapers: list[Wallpaper] = field(default_factory=list)
    #: see :mod:`retheme.personal`
    personal: dict[str, dict[str, dict[str, str | None]]] = field(default_factory=dict)
    package: str | None = None  # kdedefaults/package, the Global Theme's name
    pictures: dict[str, str] = field(default_factory=dict)  # wallpaper-0.jpg -> SHA-256
    #: instead of all that: the version of another theme to take this part from
    pointer: str = ""
    #: the versions whose files in KDE's folders the settings name
    uses: list[str] = field(default_factory=list)
    # not stored: the theme it is from, and where its files are, by root (config, data, home)
    theme: str = ""
    source: Mapping[str, Path] | None = None
    folder: Path | None = None
    #: settings files of this part that it says nothing about: they stay as they are
    silent: tuple[str, ...] = ()

    def stored(self) -> dict[str, object]:
        if self.pointer:
            return {"from": self.pointer}
        data = {"settings": self.settings, "files": self.files, "personal": self.personal,
                "wallpapers": [asdict(w) for w in self.wallpapers], "pictures": self.pictures,
                "package": self.package, "uses": sorted(self.uses)}  # fmt: skip
        return {k: v for k, v in data.items() if v}

    @classmethod
    def read(cls, data: Mapping, theme: str, folder: Path | None) -> Content:
        pictures = [Wallpaper(**w) for w in data.get("wallpapers", ())]
        return cls(
            data.get("settings", {}), data.get("files", {}), pictures, data.get("personal", {}),
            data.get("package"), data.get("pictures", {}), data.get("from", ""),
            data.get("uses", []), theme, stored(folder) if folder else None, folder,
        )  # fmt: skip

    def refs(self) -> list[Ref]:
        """The versions it depends on."""
        return [Ref.parse(x) for x in ((self.pointer,) if self.pointer else self.uses)]


@dataclass
class Layer:
    name: str
    parts: dict[str, Content] = field(default_factory=dict)
    origin: str = source.SNAPSHOT  # or where it was installed from
    title: str = ""
    date: str = ""
    folder: Path | None = None
    family: str = ""  # the same in all versions of a theme, and in no other theme
    #: its files in KDE's folders, by portable name -> SHA-256
    assets: dict[str, str] = field(default_factory=dict)
    hash: str = ""
    #: parts that were made its own (see :mod:`retheme.bake`) -> the version they are from
    baked: dict[str, str] = field(default_factory=dict)

    @property
    def ref(self) -> Ref:
        return Ref(self.name, self.hash)

    # ------------------------------------------------------------------ files

    def body(self) -> dict[str, object]:
        """What makes a version: all but names and dates. The same on every computer."""
        parts = {k: c.stored() for k, c in self.parts.items()}
        if self.name != STEP:
            parts = zoom.together(parts, self.parts[DOLPHIN].silent if DOLPHIN in parts else ())
            parts = maximized.together(parts)
        data = {"parts": parts, "assets": self.assets}
        if self._lack():
            data["lacks"] = [DOLPHIN]
        return paths.portable(data, self.hash if self.assets else "")

    def _lack(self) -> dict | None:
        """See :func:`retheme.zoom.lacks`."""
        return None if DOLPHIN in self.parts else zoom.lacks({k: c.stored() for k, c in self.parts.items()})

    def digest(self) -> str:
        text = json.dumps(self.body(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()

    def dump(self) -> str:
        data = {
            "format": FORMAT, "name": self.name, "origin": self.origin, "title": self.title,
            "date": self.date, "family": self.family, **self.body(),
        }  # fmt: skip
        if self.baked:
            data["baked"] = self.baked
        if self._lack() is not None:
            data["lacks"] = [DOLPHIN]
        return json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n"

    @classmethod
    def parse(cls, text: str, folder: Path | None = None) -> Layer:
        d = json.loads(text)
        if d.get("format") == 1:
            return _from_snapshot(d, folder)
        if d.get("format") != FORMAT:
            raise ValueError(f"unknown theme format {d.get('format')!r}")
        version = folder.name if folder and re.fullmatch("[0-9a-f]{64}", folder.name) else ""
        ref, assets = str(Ref(d["name"], version)), d.get("assets", {})
        stored, silent = zoom.apart(paths.local(d["parts"], version if assets else ""))
        stored = maximized.apart(stored)
        parts = {p: Content.read(stored[p], ref, folder) for p in PARTS if p in stored and p not in d.get("lacks", ())}
        if DOLPHIN in parts:
            parts[DOLPHIN].silent = silent
        return cls(
            d["name"], parts,
            source.modern(d["origin"], d["name"]), d["title"], d["date"], folder, d.get("family", ""), assets, version,
            {str(p): str(ref) for p, ref in d.get("baked", {}).items()},
        )  # fmt: skip

    @classmethod
    def load(cls, folder: Path) -> Layer:
        file = folder / FILE
        if not file.exists():
            file = folder / OLD_FILE
        return cls.parse(file.read_text(encoding="utf-8"), folder)

    def save(self, folder: Path) -> None:
        """Write to ``folder`` (replaced if it exists), copying files and pictures along."""
        fresh = folder.with_name(f".{folder.name}.new")
        self.write(fresh)
        self.move(fresh, folder)

    def write(self, fresh: Path) -> None:
        shutil.rmtree(fresh, ignore_errors=True)
        fresh.mkdir(parents=True)
        for part, content in self.parts.items():
            if content.pointer:
                continue
            before, content.pictures = content.pictures, {}
            if part == LOCK and (picture := lock_picture(content, before)):
                name = f"lockscreen{picture.suffix}"
                shutil.copyfile(picture, fresh / name)
                content.pictures[name] = digest(fresh / name) or ""
            for w in content.wallpapers:
                picture = image_file(w)
                kept = content.folder / w.copy if content.folder and w.copy else None
                if picture and not picture.is_file() and kept and kept.is_file():
                    picture = kept
                elif not (picture and picture.is_file()
                          and picture.is_relative_to(Path.home())):  # fmt: skip
                    w.copy = None
                    continue
                w.copy = f"wallpaper-{w.screen}{picture.suffix}"
                shutil.copyfile(picture, fresh / w.copy)
                content.pictures[w.copy] = digest(fresh / w.copy) or ""
            for name in (n for n, digest in content.files.items() if digest):
                target = paths.place(name, stored(fresh))
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(paths.place(name, content.source), target)
        (fresh / FILE).write_text(self.dump(), encoding="utf-8")

    def move(self, fresh: Path, folder: Path) -> None:
        if folder.exists():
            shutil.rmtree(folder)
        fresh.rename(folder)
        self.folder = folder
        for content in self.parts.values():
            content.folder, content.source = folder, stored(folder)

    def contents(self) -> list[str]:
        """The names of the files that come with it."""
        return sorted(n for c in self.parts.values() for n, digest in c.files.items() if digest)

    # ------------------------------------------------------------------ parts

    def only(self, parts: Iterable[str]) -> Layer:
        keep = set(parts)
        return replace(self, parts={k: v for k, v in self.parts.items() if k in keep})

    def has(self, group: str) -> bool:
        return any(within(p, group) for p in self.parts)

    @property
    def wallpapers(self) -> list[Wallpaper]:
        return self.parts["look.wallpaper"].wallpapers if "look.wallpaper" in self.parts else []

    def value(self, file: str, group: str, key: str) -> str | None:
        """The setting in effect: the file's own, else the Global Theme's."""
        for name in (file, f"kdedefaults/{file}"):
            for content in self.parts.values():
                found = content.settings.get(name, {}).get(group, {}).get(key)
                if found is not None:
                    return found
        return None


def stack(layers: Iterable[Layer], names: Iterable[str] = ()) -> Layer:
    """Several layers as one: for each part, the last that has it wins."""
    layers = list(layers)
    parts: dict[str, Content] = {}
    for layer in layers:
        parts |= layer.parts
    titles = [layer.title or layer.name for layer in layers]
    return Layer(
        name=" ".join(names) or " ".join(layer.name for layer in layers),
        parts={p: parts[p] for p in PARTS if p in parts}, title=" + ".join(titles),
        origin=layers[0].origin if len(layers) == 1 else "", folder=layers[0].folder,
    )  # fmt: skip


#: the parts snapshots had before there was a tree -> what they are now
OLD_PARTS = {
    "look": ("look",), "panels": LAYOUT, "shortcuts": ("shortcuts",),
    "windows": ("windows",), "apps": ("apps",), "extra": ("extra",),
}  # fmt: skip


#: parts of the look that 0.1 did not know. Nor did its themes change them.
UNKNOWN_THEN = ("look.switcher", MAXIMIZED, *MAYBE)


def _from_snapshot(d: Mapping, folder: Path | None) -> Layer:
    """Format 1, of retheme 0.1. A saved look was ``complete``: it stood for every setting of
    its parts. Installed themes were not."""
    parts: dict[str, Content] = {}
    if d["complete"]:
        for old in d["parts"]:
            for name in (p for p in PARTS if any(within(p, n) for n in OLD_PARTS[old])):
                parts[name] = Content()
    for settings in d["parts"].values():
        for name, content in sort(settings).items():
            if name in parts or name == DOLPHIN:  # (that was in "apps")
                parts.setdefault(name, Content()).settings = content.settings
            elif not d["complete"]:
                parts[name] = content
    for old, names in d.get("files", {}).items():
        for name, digest in names.items():
            where = "extra" if old == "extra" else _with_tree(name)
            parts.setdefault(where, Content()).files[name] = digest
    for name in UNKNOWN_THEN:
        if name in parts and not parts[name].settings:
            del parts[name]
    if DOLPHIN in parts and not parts[DOLPHIN].settings and "apps.dolphin" not in parts:
        parts[DOLPHIN].silent = (zoom.FILE,)
    if "panels" in parts:
        _take_out_personal(parts)
    if d["wallpapers"]:
        parts["look.wallpaper"] = Content(wallpapers=[Wallpaper(**w) for w in d["wallpapers"]])
    else:
        parts.pop("look.wallpaper", None)
    if "look.colors" in parts:
        parts["look.colors"].package = d["package"]
    if not parts.get("extra", Content(files={"": ""})).files:
        del parts["extra"]
    for content in parts.values():
        content.theme, content.folder = d["name"], folder
        content.source = stored(folder) if folder else None
    return Layer(
        d["name"], {p: parts[p] for p in PARTS if p in parts},
        source.standard(d["name"]) if d["kind"] == "theme" else source.SNAPSHOT, d["title"], "", folder,
    )  # fmt: skip


def _with_tree(name: str) -> str:
    return next((p.name for p in PARTS.values() if any(within_path(name, t) for t in p.trees)),
                "extra")  # fmt: skip


def within_path(name: str, tree: str) -> bool:
    return name == tree or name.startswith(f"{tree}/")


def _take_out_personal(parts: dict[str, Content]) -> None:
    _take_apart(parts["panels"].settings.pop(APPLETS, {}),
                {name: parts.setdefault(name, Content()) for name in LAYOUT})


def _take_apart(file: personal.Layout, parts: dict[str, Content]) -> None:
    """Fill these parts with what is theirs in the layout file."""
    rest, values = personal.split(clock.themed(file))
    desktops, bars = layout.split(rest)
    for name, content in parts.items():
        if name == BAR:
            content.personal = layout.value(layout.menus(rest))
        elif name in PERSONAL:
            content.personal = values[name]
        else:
            content.settings[APPLETS] = bars if name == "panels" else desktops


def sort(settings: Settings) -> dict[str, Content]:
    """Settings by the part they belong to. An absent one (None) only means something for
    shortcuts; in other parts, everything that is not mentioned is absent."""
    out: dict[str, Content] = {}
    for file, groups in settings.items():
        for group, keys in groups.items():
            for key, value in keys.items():
                name = part_of(file, group, key)
                if name and (value is not None or within(name, "shortcuts")):
                    content = out.setdefault(name, Content())
                    content.settings.setdefault(file, {}).setdefault(group, {})[key] = value
    return {p: out[p] for p in PARTS if p in out}


def placed(folder: Path) -> dict[str, Path]:
    """Where a version keeps its files for KDE's folders."""
    return {root: folder / "kde" / root for root in ("config", "data")}


def stored(folder: Path) -> dict[str, Path]:
    return {root: folder / "files" / root for root in ("config", "data", "home")}


def image_file(w: Wallpaper) -> Path | None:
    image = w.config.get("Image")
    if not isinstance(image, str) or not image:
        return None
    return Path(image.removeprefix("file://"))


LOCK = "look.lockscreen"
_LOCKER = "kscreenlockerrc"


def lock_address(content: Content) -> str:
    """The picture that the locked screen's settings name, if they name one."""
    files = [content.settings.get(f, {}) for f in (_LOCKER, f"{DEFAULTS}{_LOCKER}")]
    plugin = next(filter(None, (f.get("Greeter", {}).get("WallpaperPlugin") for f in files)), "org.kde.image")
    group = f"Greeter][Wallpaper][{plugin}][General"
    return next(filter(None, (f.get(group, {}).get("Image") for f in files)), "")


def lock_picture(content: Content, kept: Mapping[str, str]) -> Path | None:
    """The user's own picture on the locked screen, or the copy that this version has."""
    path = Path(lock_address(content).removeprefix("file://"))
    if path.is_file() and path.is_relative_to(Path.home()):
        return path
    name = f"lockscreen{path.suffix}"
    copy = content.folder / name if content.folder and name in kept else None
    return copy if copy and copy.is_file() and not path.is_file() else None


def with_pictures(part: str, content: Content) -> Content:
    """With the addresses of pictures as they are here: a pack or the theme itself may have them."""
    if part == "look.wallpaper":
        return replace(content, wallpapers=[replace(w, config={
            k: paths.here(v) if k in _PICTURES and isinstance(v, str) else v for k, v in w.config.items()
        }) for w in content.wallpapers])  # fmt: skip
    if part != LOCK:
        return content
    own = lock_address(content)
    copy = f"lockscreen{Path(own).suffix}"

    def address(text: str | None) -> str | None:
        new = paths.here(text or "")
        if text == own and not Path(new.removeprefix("file://")).exists() and copy in content.pictures:
            return f"file://{content.folder}/{copy}"
        return new if text else text

    return replace(content, settings={
        file: {group: {k: address(v) if k in _PICTURES else v for k, v in keys.items()}
               for group, keys in groups.items()} for file, groups in content.settings.items()
    })  # fmt: skip


_PICTURES = ("Image", "PreviewImage")


def digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except (FileNotFoundError, NotADirectoryError):
        return None


def absent(file: str, config: Path) -> bool:
    """Whether a file is of a program that is not there, or that is no use as it is."""
    if not any(file in PARTS[p].files for p in MAYBE):
        return False
    path = config / file
    there = path.parent.is_dir() if path.suffix == ".json" else path.exists()
    return not there or jsonc.read(path) is None


# ------------------------------------------------------------------ taking one


def capture(
    name: str,
    parts: Iterable[str],
    title: str = "",
    source: Mapping[str, Path] | None = None,
    extra: Iterable[str] = (),
) -> Layer:
    """The settings as they are, or those below other folders (``source``); without the
    wallpaper, which only Plasma knows (``live.wallpapers``). ``extra``: the paths of that
    part."""
    where = source or paths.roots()
    config = where["config"]
    wanted = [p for p in PARTS if p in set(parts)]
    taken = {p: Content(theme=name, source=where) for p in wanted}
    for file in dict.fromkeys(f for p in wanted for f in PARTS[p].files):
        content = jsonc.read(config / file) or KFile()
        for group in content.groups():
            for key, value in content.items(group).items():
                part = part_of(file, group, key)
                if part in taken:
                    taken[part].settings.setdefault(file, {}).setdefault(group, {})[key] = value
    for part in wanted:
        trees = tuple(extra) if part == "extra" else PARTS[part].trees
        taken[part].files = {n: digest(paths.place(n, where)) for n in _walk(trees, where)}
    if konsole.PART in taken and source is None:
        group = taken[konsole.PART].settings.get(konsole.FILE, {}).get(konsole.DEFAULT[0], {})
        group.update({k: konsole.own(v) for k, v in group.items()})
    if any(p in taken for p in LAYOUT):
        _take_apart(_groups(config / APPLETS), {p: taken[p] for p in LAYOUT if p in taken})
    if MENU in taken:
        from retheme import favourites

        programs = favourites.read(config)
        taken[MENU].personal = menu(programs or [])
        if programs is None:
            del taken[MENU]
    if "look.colors" in taken:
        package = config / "kdedefaults" / "package"
        taken["look.colors"].package = package.read_text().strip() if package.exists() else None
    taken.pop("look.wallpaper", None)
    for part in MAYBE:
        if all(absent(file, config) for file in PARTS[part].files):
            taken.pop(part, None)
    if "extra" in taken and not taken["extra"].files:
        del taken["extra"]
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    return Layer(name, taken, title=title or name, date=now)


def menu(programs: Iterable[str]) -> dict[str, dict[str, dict[str, str | None]]]:
    """The menu's favourites in the form of the other launchers."""
    return {"menu": {"": {"favourites": ",".join(programs)}}}


def _groups(file: Path) -> personal.Layout:
    content = KFile.read(file)
    return {group: dict(content.items(group)) for group in content.groups()}


def _walk(trees: Iterable[str], where: Mapping[str, Path]) -> list[str]:
    """Every regular file in the trees (links are followed for files only)."""
    names = []
    for tree in trees:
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
    part: str = "look.colors"


def personal_values(target: Layer) -> personal.Values:
    """The launchers and personal settings the desktop will have: the theme's own if it brings
    any, else the present ones, else the last ones seen."""
    _, present = personal.split(_groups(paths.config() / APPLETS))
    own = {p: target.parts[p].personal for p in PERSONAL if p in target.parts}
    # a set of launchers is for every taskbar, also for those it does not know
    kept = {p: v for p, v in personal.together(personal.remembered(), present).items()
            if p not in own}  # fmt: skip
    return {**kept, **own}


def _letters(target: Layer) -> clock.Letters:
    """What the text in menus is like once ``target`` is loaded."""
    key = "kdeglobals", "General", "font"
    if INTERFACE in target.parts:
        return clock.letters(target.only([INTERFACE]).value(*key))
    files = (KFile.read(paths.config() / folder / key[0]) for folder in ("", DEFAULTS))
    return clock.letters(next((font for f in files if (font := f.get(*key[1:]))), None))


def _planned(target: Layer) -> tuple[personal.Layout, personal.Layout]:
    """The layout file as loading ``target`` makes it, and the panels' sizes. What the theme does
    not have stays, also inside of what it has: its panels get the user's pinned programs, and
    the menus stay where they are."""
    now, _ = personal.split(_groups(paths.config() / APPLETS))
    views = _groups(paths.config() / layout.VIEWS)
    desktops, bars = layout.split(now)
    if "desktop" in target.parts:
        desktops = target.parts["desktop"].settings.get(APPLETS, {})
    if "panels" in target.parts:
        own = target.parts["panels"].settings
        bars, sizes = clock.fitted(own.get(APPLETS, {}), _letters(target)), own.get(layout.VIEWS, {})
        # which of its updates Plasma has made is not for every theme to say
        views = {g: k for g, k in views.items() if not g.startswith(layout.VIEW)
                 and g not in sizes} | sizes  # fmt: skip
    elif INTERFACE in target.parts:
        bars = clock.refitted(bars, _letters(target))
    full, views = layout.join(desktops, bars, views)
    menus = target.parts[BAR].personal if BAR in target.parts else None
    full, views = layout.with_menus(
        full, views, layout.stored(menus) if menus else layout.menus(now))  # fmt: skip
    return personal.fill(full, personal_values(target)), views


def plan(target: Layer) -> tuple[list[Change], dict[str, KFile]]:
    """What loading ``target`` changes in the settings, and the edited files."""
    config = paths.config()
    changes: list[Change] = []
    edited: dict[str, KFile] = {}

    def compare(part: str, file: str, wanted: dict, present: dict, content: KFile,
                own: Mapping = MappingProxyType({})) -> None:  # fmt: skip
        """``own``: groups, or (group, key), that are in another part than the rest."""
        if not within(part, "shortcuts"):  # those of programs the theme does not know stay
            wanted |= {name: None for name in present if name not in wanted}
        set_names = {(g, base_name(k)) for (g, k), v in wanted.items() if v is not None}
        for (group, key), value in wanted.items():
            old = content.get(group, key) if part != konsole.PART else konsole.own(content.get(group, key))
            if value is None and old is not None and (group, base_name(key)) in set_names:
                continue  # the same key with other options is about to be set
            if within(part, "shortcuts") and shortcuts.same(group, key, old, value):
                continue
            if not content.same(old, value) or (value is not None and (group, key) not in present):
                content.set(group, key, value)
                if value is None:
                    content.drop_empty(group)
                owner = own.get((group, base_name(key)), own.get(group, part))
                changes.append(Change(file, group, key, old, value, owner))
                edited[file] = content

    files: dict[str, list[str]] = {}
    for part, own in target.parts.items():
        for file in dict.fromkeys((*own.settings, *PARTS[part].files)):
            if file not in own.silent:
                files.setdefault(file, []).append(part)
    if any(p in target.parts for p in LAYOUT) or (INTERFACE in target.parts and clock.follows(_groups(config / APPLETS))):
        for file, groups in zip((APPLETS, layout.VIEWS), _planned(target), strict=True):
            files.pop(file, None)
            now = _groups(config / file)
            own = {**dict.fromkeys(layout.split(now)[0], "desktop"),
                   **dict.fromkeys(layout.split(groups)[0], "desktop"),
                   **personal.owners(now), **personal.owners(groups)}  # fmt: skip
            compare("panels", file, {(g, k): v for g, keys in groups.items() for k, v in keys.items()},
                    {(g, k): v for g, keys in now.items() for k, v in keys.items()},
                    KFile.read(config / file), own if file == APPLETS else {})  # fmt: skip
    for file, names in files.items():
        if absent(file, config):
            continue
        content = jsonc.read(config / file) or KFile()
        present: dict[str, dict] = {}
        for group in content.groups():
            for key, value in content.items(group).items():
                present.setdefault(part_of(file, group, key) or "", {})[group, key] = value
        for part in names:
            wanted = {(g, k): v for g, keys in target.parts[part].settings.get(file, {}).items()
                      for k, v in keys.items()}  # fmt: skip
            compare(part, file, wanted, present.get(part, {}), content)
    return changes, edited


def plan_bar(target: Layer) -> list[Change]:
    """Whether loading ``target`` moves programs' menus. (``plan`` has the widgets for it.)"""
    if BAR not in target.parts:
        return []
    now = layout.menus(_groups(paths.config() / APPLETS))
    new = layout.stored(target.parts[BAR].personal)
    return [] if now == new else [Change(APPLETS, "", "menus", now, new, BAR)]


def plan_menu(target: Layer) -> list[Change]:
    """Whether loading ``target`` changes the application menu's favourites."""
    if MENU not in target.parts:
        return []
    from retheme import favourites

    now = favourites.read()
    new = target.parts[MENU].personal["menu"][""]["favourites"] or ""
    old = None if now is None else ",".join(now)
    return [] if old in (None, new) else [Change(favourites.ORDER, "Favorites", "", old, new, MENU)]


def plan_files(target: Layer) -> list[Change]:
    """The files loading ``target`` replaces, adds or removes. Files a theme does not mention
    stay; the ones it knows to have been absent (only undo states do) go."""
    out = []
    for part, content in target.parts.items():
        for name, new in content.files.items():
            old = digest(paths.place(name))
            if old != new:
                out.append(Change(name, "", "", old, new, part))
    return out
