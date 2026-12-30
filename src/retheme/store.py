"""The themes on this computer: every version in a folder of its own, ``themes/NAME/HASH``.

A version never changes. Its name is the hash of its content, so the same content has the same
name everywhere. Parts can point to other themes' versions, and settings can name files that
other versions brought; both are dependencies.

KDE only finds files in its own folders. The newest version of each theme and those in use have
theirs copied there (``place``), under names that contain the version. ``placed.json`` says
which files are whose; others are never replaced or removed.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
import subprocess
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from retheme import assets, paths, source, state
from retheme.kconfig import write_atomic
from retheme.layers import FILE, Change, Content, Layer, Ref, digest, placed, stored

RETHEME = "retheme"  # the family of the default themes
DECORATION = ("kwinrc", "org.kde.kdecoration2")


class StoreError(RuntimeError):
    pass


@dataclass(frozen=True)
class Trouble:
    """Something about a theme that is not as it should be."""

    kind: str  # error (loading stops), warning (loads differently) or note
    part: str
    text: str
    advice: str = ""


# ------------------------------------------------------------------ finding


def names() -> list[str]:
    return sorted(p.name for p in paths.themes().glob("[!.]*") if _folders(p.name))


def _folders(name: str) -> list[Path]:
    return [p.parent for p in paths.themes().glob(f"{glob_safe(name)}/[!.]*/{FILE}")]


def glob_safe(name: str) -> str:
    return re.sub(r"([*?[])", r"[\1]", name)


def versions(name: str) -> list[Layer]:
    """The newest first."""
    found = [Layer.load(folder) for folder in _folders(name)]
    return sorted(found, key=lambda v: (age(v.date), v.hash), reverse=True)


def age(date: str) -> float:
    """For putting dates in order; the newest is the largest."""
    try:
        return datetime.fromisoformat(date).timestamp()
    except ValueError:
        return 0.0


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def earlier(date: str, seconds: float = 1) -> str:
    """Just before that."""
    moment = datetime.fromtimestamp(age(date) - seconds)
    return moment.astimezone().isoformat(timespec="microseconds")


def newest(name: str) -> Layer | None:
    return next(iter(versions(name)), None)


def get(ref: Ref) -> Layer | None:
    folder = paths.themes() / ref.name / ref.hash
    return Layer.load(folder) if ref.hash and (folder / FILE).exists() else None


def every() -> Iterator[Layer]:
    for name in names():
        yield from versions(name)


def find(name: str, version: str | None = None) -> Layer:
    """The version someone means by ``9c41``, ``-1`` (the one before the newest) or nothing."""
    have = versions(name)
    if not have:
        raise StoreError(f"no theme called {name}")
    if not version:
        return have[0]
    if re.fullmatch(r"-\d+", version):
        if int(version[1:]) < len(have):
            return have[int(version[1:])]
        raise StoreError(f"{name} has only {count(len(have), 'version')}")
    fits = [v for v in have if v.hash.startswith(version.lower())]
    if len(version) < 4 or len(fits) != 1:
        why = ("a version needs at least 4 characters" if len(version) < 4 else
               f"{name} has no version {version}" if not fits else
               f"{version} could be {' or '.join(v.ref.short for v in fits)}")  # fmt: skip
        raise StoreError(f"{why}; see: retheme versions {name}")
    return fits[0]


def count(number: int, what: str) -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"


# ------------------------------------------------------------------ adding


def add(layer: Layer, files: Mapping[str, bytes] | None = None, *, dated: bool = False) -> bool:
    """Keep ``layer`` as a version of the theme it names, and make it the newest one, or with
    ``dated`` put it in its place by date. Returns whether anything changed. ``files``: its
    files for KDE's folders, by portable name."""
    last = newest(layer.name)
    layer.family = layer.family or (last.family if last else secrets.token_hex(8))
    top = paths.themes() / layer.name
    fresh = top / ".new"
    layer.hash = ""
    layer.write(fresh)  # which also notes the wallpapers' hashes
    layer.hash = layer.digest()
    try:
        if last and last.hash == layer.hash:
            layer.date, layer.folder = last.date, last.folder
            return False
        for name, content in (files or {}).items():
            target = paths.place(paths.local(name, layer.hash), placed(fresh))
            write_atomic(target, _named(content, layer.hash))
        layer.date = layer.date or now()
        if last and not dated and age(layer.date) <= age(last.date):
            layer.date = now()
        (fresh / FILE).write_text(layer.dump(), encoding="utf-8")
        layer.move(fresh, top / layer.hash)
        for content in layer.parts.values():
            content.theme = str(layer.ref)
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    return True


def put(layer: Layer, files: Mapping[str, bytes]) -> tuple[Layer, bool]:
    """Keep a theme that brings files of its own, and put these in place. Returns it, and whether it
    is new. Never replaces a file in KDE's folders that retheme did not write."""
    layer.assets = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    new = add(layer, files)
    v = get(layer.ref)
    if v is None:
        raise StoreError(f"{layer.name} could not be stored")
    try:
        place(v)
    except StoreError:
        if new:
            remove([v.ref])
        raise
    return v, new


def rewrite(v: Layer, **facts: str) -> None:
    """Change what a version's hash does not cover: its origin, date or title."""
    for name, value in facts.items():
        setattr(v, name, value)
    if v.folder:
        write_atomic(v.folder / FILE, v.dump().encode())


def make_newest(v: Layer) -> None:
    """What a plain name means from now on."""
    top = newest(v.name)
    if top and top.hash != v.hash:
        rewrite(v, date=max(now(), earlier(top.date, -1), key=age))
        if v.assets:
            place(v)


def _named(content: bytes, version: str) -> bytes:
    return content.replace(f"-{paths.VERSION}".encode(), f"-{version[: paths.SHORT]}".encode())


def _unnamed(content: bytes, version: str) -> bytes:
    return content.replace(f"-{version[: paths.SHORT]}".encode(), f"-{paths.VERSION}".encode())


def damage(v: Layer) -> list[str]:
    """What of a version is not as it was stored."""
    if not v.folder:
        return []
    out = [] if v.digest() == v.hash else [FILE]
    for name, want in v.assets.items():
        try:
            file = paths.place(paths.local(name, v.hash), placed(v.folder))
            content = _unnamed(file.read_bytes(), v.hash)
        except OSError:
            content = b""
        if hashlib.sha256(content).hexdigest() != want:
            out.append(paths.local(name, v.hash))
    for content in v.parts.values():
        out += [n for n, want in content.files.items()
                if want and digest(paths.place(n, stored(v.folder))) != want]  # fmt: skip
        out += [n for n, want in content.pictures.items() if digest(v.folder / n) != want]
    return out


# ------------------------------------------------------------------ dependencies


def follow(layer: Layer, seen: tuple[Ref, ...] = ()) -> tuple[Layer, list[Trouble]]:
    """``layer`` with content in place of pointers. If a version is gone, the newest one of
    that theme stands in for it."""
    parts: dict[str, Content] = {}
    trouble: list[Trouble] = []

    def stand_in(part: str, ref: Ref) -> Layer | None:
        found = newest(ref.name)
        if found:
            trouble.append(Trouble(
                "warning", part, f"{ref.short} is gone, {found.ref.short} is used",
                f"load it and save it again to keep it so: retheme save {layer.name}"))  # fmt: skip
        else:  # for files it only names, ``missing`` finds out whether they are there
            kind = "error" if layer.parts[part].pointer else "warning"
            trouble.append(Trouble(kind, part, f"{ref.short} is gone", _how_to_get(ref.name)))
        return found

    for part, content in layer.parts.items():
        if not content.pointer:
            fixed = replace(content, uses=list(content.uses))
            for ref in content.refs():
                if not get(ref) and (found := stand_in(part, ref)):
                    fixed = renamed(fixed, found, part)
                    fixed.uses = [str(found.ref) if u == str(ref) else u for u in fixed.uses]
            if layer.assets:
                fixed.uses.append(str(layer.ref))
            parts[part] = fixed
            continue
        ref = Ref.parse(content.pointer)
        target = get(ref) or stand_in(part, ref)
        if target and target.ref not in seen:
            inner, more = follow(target.only([part]), (*seen, layer.ref))
            trouble += more
            if part in inner.parts:
                parts[part] = replace(inner.parts[part], theme=content.theme,
                                      pointer=str(target.ref))  # fmt: skip
                continue
        if target:
            trouble.append(Trouble("error", part, f"{target.ref.short} does not have it"))
    return replace(layer, parts=parts), trouble


def _how_to_get(name: str) -> str:
    return (f"retheme install {name}" if name in source.known() else
            "install it again, or remove what needs it")  # fmt: skip


def own_names(v: Layer) -> set[str]:
    """What the files a version brings are called, without the version: ``Retheme-amiga``,
    ``RethemeAmiga``, ``org.retheme.amiga``."""
    mark = f"-{paths.VERSION}"
    found = (part.partition(mark)[0] for name in v.assets for part in name.split("/") if mark in part)
    return set(found)


def same(a: Layer, b: Layer) -> bool:
    """Whether two versions are of the same theme, whatever it is called here."""
    return a.family == b.family and (not a.assets or not b.assets or own_names(a) == own_names(b))


def renamed(content: Content, version: Layer, part: str = "") -> Content:
    """Settings that name files of one version of a theme, for those of another."""
    names = own_names(version)
    if not names:
        return content
    own = "|".join(re.escape(x) for x in sorted(names, key=len, reverse=True))
    # not the profile of Konsole, which has the same name in each version
    pattern = re.compile(rf"({own})(?:-[0-9a-f]{{{paths.SHORT}}})?(?!\w|\.profile|\.colorscheme)")
    new = f"-{version.hash[: paths.SHORT]}"

    def swap(value):
        if isinstance(value, str):
            return pattern.sub(lambda m: m[1] + new, value)
        if isinstance(value, dict):
            return {swap(k): swap(v) for k, v in value.items()}
        return value

    out = replace(
        content, settings=swap(content.settings), package=swap(content.package),
        wallpapers=[replace(w, config=swap(w.config)) for w in content.wallpapers],
    )  # fmt: skip
    group = out.settings.get(DECORATION[0], {}).get(DECORATION[1], {})
    if part == "look.titlebars.style" and str(group.get("theme")).endswith(
        tuple(f"{name}{new}" for name in names)
    ):
        # it may be another kind of title bar by now
        there = version.parts[part].settings[DECORATION[0]][DECORATION[1]]
        group.update({k: there[k] for k in ("library", "theme")})
    return out


def links(layer: Layer) -> dict[Ref, list[str]]:
    """The versions a theme depends on, and the parts that need them."""
    out: dict[Ref, list[str]] = {}
    for part, content in layer.parts.items():
        for ref in content.refs():
            out.setdefault(ref, []).append(part)
    return out


def closure(refs: Iterable[Ref]) -> set[Ref]:
    """These versions and all they depend on. For one that is gone, the one standing in."""
    out: set[Ref] = set()
    queue = list(refs)
    while queue:
        ref = queue.pop()
        found = get(ref) or newest(ref.name)
        if found and found.ref not in out:
            out.add(found.ref)
            queue += links(found)
    return out


def reasons(always: Iterable[Ref] = ()) -> dict[Ref, list[str]]:
    """Who needs each version directly, in words."""
    out: dict[Ref, list[str]] = {}

    def note(ref: Ref, why: str) -> None:
        if why not in out.setdefault(ref, []):
            out[ref].append(why)

    for text in state.loaded().values():
        note(Ref.parse(text), "the desktop now")
    for ref in always:
        note(ref, "“always” in the configuration")
    for number, folder in enumerate(state.undo_entries(), 1):
        for ref in links(Layer.load(folder)):
            note(ref, f"undo step {number}")
    for v in every():
        for ref in links(v):
            note(ref, v.ref.short)
    return out


def remove(refs: Iterable[Ref]) -> None:
    """Delete versions, and their files in KDE's folders."""
    for ref in refs:
        _unplace(ref, fonts=True)
        _take_back(ref)
        folder = paths.themes() / ref.name / ref.hash
        shutil.rmtree(folder, ignore_errors=True)
        if folder.parent.is_dir() and not any(folder.parent.iterdir()):
            folder.parent.rmdir()
        back = newest(ref.name)
        if back and back.assets:
            place(back)


# ------------------------------------------------------------------ KDE's folders


def _register_file() -> Path:
    return paths.data() / "retheme" / "placed.json"


def register() -> dict[str, list[str]]:
    """Every file retheme put into KDE's folders -> the versions it belongs to."""
    try:
        return json.loads(_register_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def set_register(entries: Mapping[str, list[str]]) -> None:
    text = json.dumps(dict(sorted(entries.items())), indent=1, ensure_ascii=False) + "\n"
    write_atomic(_register_file(), text.encode())


def _brought_file() -> Path:
    return paths.data() / "retheme" / "brought.json"


def brought() -> dict[str, list[str]]:
    """The icon themes, pointers and fonts that packs added -> the versions that came with them."""
    try:
        return json.loads(_brought_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def note_brought(names: Iterable[str], refs: Iterable[Ref]) -> None:
    entries, refs = brought(), [str(r) for r in refs]
    for name in names:
        entries[name] = list(dict.fromkeys((*entries.get(name, ()), *refs)))
    if entries:
        _set_brought(entries)


def _set_brought(entries: Mapping[str, list[str]]) -> None:
    text = json.dumps(dict(sorted(entries.items())), indent=1, ensure_ascii=False) + "\n"
    write_atomic(_brought_file(), text.encode())


def _take_back(ref: Ref) -> None:
    """Delete what only this version had brought."""
    entries = brought()
    if not any(str(ref) in owners for owners in entries.values()):
        return
    for name, owners in list(entries.items()):
        if str(ref) in owners:
            owners.remove(str(ref))
        if not owners:
            del entries[name]
            target = paths.place(name)
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target, ignore_errors=True)
            else:
                target.unlink(missing_ok=True)
    _set_brought(entries)


def _is_font(name: str) -> bool:
    return name.startswith(("data/fonts/", "config/fontconfig/"))


def place(v: Layer, terminal: bool = False) -> set[str]:
    """Copy a version's files to where KDE finds them, and return those that changed.
    ``terminal``: its Konsole profile is about to be used. All versions share that name."""
    if not v.assets or not v.folder:
        return set()
    entries = register()
    where = {paths.local(name, v.hash): name for name in v.assets}
    for name in where:
        if name not in entries and paths.place(name).exists():
            raise StoreError(f"{paths.place(name)} exists and is not retheme's; nothing was changed")
    ref, top = str(v.ref), newest(v.name)
    newer = top is not None and top.hash == v.hash
    others = {r for r in state.loaded().values()
              if r != ref and Ref.parse(r).name == v.name and get(Ref.parse(r))}  # fmt: skip
    # noted first, so that an interrupted copy can still be removed
    for name in where:
        if ref not in entries.setdefault(name, []):
            entries[name].append(ref)
    set_register(entries)
    changed = set()
    for name, plain in where.items():
        source, target = paths.place(name, placed(v.folder)), paths.place(name)
        content = source.read_bytes()
        if target.exists():
            if target.read_bytes() == content:
                continue
            if paths.VERSION not in plain:  # a name that several versions share
                if _is_font(name) and not newer:
                    continue
                if not _is_font(name) and not (terminal or (newer and not others)):
                    continue
        write_atomic(target, content)
        changed.add(name)
    if any(name.endswith(".ttf") for name in changed):
        subprocess.run(["fc-cache", str(paths.data() / "fonts/retheme")], check=False, timeout=60)
    return changed


def _unplace(ref: Ref, fonts: bool = False) -> None:
    """Take a version's files out of KDE's folders again, unless another version has them, too.
    Fonts stay as long as the version exists: Plasma only knows those that were there when it
    started."""
    entries, gone = register(), []
    for name, owners in list(entries.items()):
        if str(ref) in owners and (fonts or not _is_font(name)):
            owners.remove(str(ref))
            if not owners:
                del entries[name]
                gone.append(paths.place(name))
    if gone:
        delete(gone)
        set_register(entries)


def delete(files: Iterable[Path]) -> None:
    """Delete files, then the folders that this leaves empty."""
    keep = {paths.data(), paths.config(), Path.home()}
    for path in sorted(files):
        path.unlink(missing_ok=True)
        for folder in path.parents:
            if folder in keep or folder.parent in keep or not folder.is_dir() or any(folder.iterdir()):
                break
            folder.rmdir()


def provide(layer: Layer) -> set[str]:
    """Put in place what ``layer`` (followed) needs of retheme's own files."""
    changed: set[str] = set()
    todo: dict[Ref, bool] = {}
    for part, content in layer.parts.items():
        for text in content.uses:
            ref = Ref.parse(text)
            todo[ref] = todo.get(ref, False) or part == "look.apps.konsole"
    for ref, terminal in todo.items():
        v = get(ref)
        if v:
            changed |= place(v, terminal)
    return changed


def tidy() -> None:
    """Take out what is neither the newest version of a theme nor in use."""
    here = {Ref.parse(r) for owners in register().values() for r in owners}
    keep = closure(Ref.parse(r) for r in state.loaded().values())
    for name in {r.name for r in here}:
        top = newest(name)
        keep |= {top.ref} if top else set()
    for ref in here - keep:
        _unplace(ref)


def visible(layer: Layer):
    """While this lasts, files of versions that ``layer`` uses are found without being in
    KDE's folders."""
    refs = {Ref.parse(u) for content in layer.parts.values() for u in content.uses}
    return paths.also(paths.themes() / r.name / r.hash / "kde" for r in refs)


def missing(layer: Layer, have: dict | None = None) -> list[Trouble]:
    """What a theme (followed) needs that is not on this computer."""
    with visible(layer):
        return [Trouble("error", need.part, f"{need} is not installed")
                for need in assets.needs(layer, have=have) if not need.found]  # fmt: skip


# ------------------------------------------------------------------ saving


def note_uses(layer: Layer) -> None:
    """Find which of retheme's files the settings name, and note whose they are."""
    entries = register() | brought()
    preferred = closure(Ref.parse(r) for r in state.loaded().values())
    dates: dict[str, float] = {}
    for part in layer.parts.values():
        part.uses = []

    def rank(text: str) -> tuple[bool, float]:
        ref = Ref.parse(text)
        if text not in dates:
            v = get(ref)
            dates[text] = age(v.date) if v else -1
        return ref in preferred, dates[text]

    own = layer.only([p for p, c in layer.parts.items() if not c.pointer])
    for need in (*assets.needs(own), *assets.extras(own)):
        for path in need.found:
            try:
                name = paths.name(path)
            except ValueError:
                continue
            owners = {o for n, os in entries.items() if n == name or n.startswith(f"{name}/")
                      for o in os}  # fmt: skip
            if not owners or need.part not in layer.parts:
                continue
            uses = layer.parts[need.part].uses
            if not owners & set(uses):
                uses.append(max(owners, key=rank))


def link(layer: Layer, changed) -> None:
    """Point to the themes that parts of the desktop (``layer``) are still as loaded from.
    ``changed(layer)``: what is different on the desktop, by part."""
    for part, text in state.loaded().items():
        ref = Ref.parse(text)
        origin = get(ref) if part in layer.parts else None
        if not origin or part not in origin.parts:
            continue
        whole, trouble = follow(origin.only([part]))
        if part not in whole.parts or any(t.kind == "error" for t in trouble) or changed(whole):
            continue
        content = whole.parts[part]
        target = content.pointer or text
        if Ref.parse(target).name != layer.name:
            layer.parts[part] = Content(pointer=target, theme=content.theme)
        elif not content.pointer:  # its own: exactly as it was, not as Plasma has rearranged it
            uses = [u for u in content.uses if u != text]
            layer.parts[part] = replace(content, uses=uses)


def describe(change: Change) -> str:
    where = f"{change.file} [{change.group}] {change.key}" if change.group else change.file
    return f"{where}: {change.old or 'not set'} → {change.new or 'not set'}"
