"""Themes as single files, to keep or to take to another computer.

A gzipped tar: ``retheme.json`` (what is in it), ``themes/NAME/HASH/`` (the theme, and the
versions of others it depends on) and ``assets/`` (the icons, fonts and so on that it uses, as
far as they are in the user's home).
"""

from __future__ import annotations

import io
import json
import os
import re
import secrets
import shutil
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

from retheme import assets, paths, store
from retheme.choose import NAME
from retheme.layers import OLD_FILE, Content, Layer, Ref, stored

FORMAT = 2
SUFFIX = ".retheme"
#: the only places an archive may add themes, icons and fonts to
PLACES = re.compile(
    r"data/(icons|color-schemes|konsole|wallpapers|aurorae/themes|kwin/decorations|themes"
    r"|plasma/(look-and-feel|desktoptheme|plasmoids))/[^/]+"
    r"|data/org\.kde\.syntax-highlighting/themes/[^/]+\.theme"
    r"|data/fonts/.+|config/Kvantum/[^/]+|home/\.(icons|themes)/[^/]+|home/\.fonts/.+"
)
#: and the only files a version of a retheme theme may bring for KDE's folders
OWN = re.compile(
    r"data/(color-schemes|konsole)/Retheme[^/]+|data/fonts/retheme/[^/]+"
    r"|data/(aurorae/themes|kwin/decorations|plasma/desktoptheme|wallpapers)/Retheme-.+"
    r"|data/plasma/look-and-feel/org\.retheme\..+|config/Kvantum/Retheme-.+"
    r"|data/org\.kde\.syntax-highlighting/themes/Retheme-[^/]+\.theme"
    r"|config/fontconfig/conf\.d/99-retheme\.conf"
)
#: these come with Plasma, or everywhere
USUAL = re.compile(r"(?i)breeze|org\.kde\.|hicolor$|default$|adwaita$|noto sans|hack$|"
                   r"/usr/share/wallpapers/Next/?$")  # fmt: skip


class ArchiveError(RuntimeError):
    pass


@dataclass
class Report:
    name: str
    version: str = ""
    size: int = 0
    packed: list[str] = field(default_factory=list)  # in words
    themes: list[str] = field(default_factory=list)  # the versions it depends on
    notes: list[str] = field(default_factory=list)
    elsewhere: list[str] = field(default_factory=list)  # needed, from the system's packages
    kept: list[str] = field(default_factory=list)  # already there when importing
    missing: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ packing


def export(v: Layer, file: Path) -> Report:
    """Write the version ``v`` and all it depends on to ``file``. If it is only some parts of a
    stored one, that makes a theme of its own."""
    if not v.folder:
        raise ArchiveError(f"{v.name} is not stored")
    whole, trouble = store.follow(v)
    lost = [t.text for t in trouble if t.kind == "error"]
    if lost:
        raise ArchiveError("; ".join(lost))
    report = Report(v.name)
    work = Path(tempfile.mkdtemp(prefix=".export-", dir=paths.themes()))
    part = file.with_name(f".{file.name}.part")
    try:
        stored = store.get(v.ref)
        partial = stored is None or list(stored.parts) != list(v.parts)
        if partial or any(t.kind == "warning" for t in trouble):
            v = _anew(v, whole, work, partial)
        needed = store.closure(store.links(v))
        report.themes = sorted(r.short for r in needed)
        contents = _gather(whole, report)
        about = {"format": FORMAT, "name": v.name, "version": v.hash,
                 "themes": sorted(map(str, needed)), "assets": sorted(contents),
                 "elsewhere": report.elsewhere}  # fmt: skip
        with tarfile.open(part, "w:gz", compresslevel=6) as tar:
            _add_text(tar, "retheme.json", about)
            for ref, folder in ((v.ref, v.folder), *((r, _folder(r)) for r in sorted(needed))):
                _add(tar, f"themes/{ref.name}/{ref.hash}", folder, ())
            tops = tuple(f"{p.resolve()}/" for p in contents.values())
            for name, path in sorted(contents.items()):
                _add(tar, f"assets/{name}", path, tops)
        report.size = part.stat().st_size
        part.replace(file)
    finally:
        part.unlink(missing_ok=True)
        shutil.rmtree(work, ignore_errors=True)
    return report


def _folder(ref: Ref) -> Path:
    return paths.themes() / ref.name / ref.hash


def _anew(v: Layer, whole: Layer, work: Path, partial: bool) -> Layer:
    """The version with only the parts it has, and with pointers to what is there."""
    if v.origin == "builtin":
        raise ArchiveError(f"{v.name} can only be exported as a whole; save the parts under a name "
                           "of your own first")  # fmt: skip
    parts = {p: Content(pointer=c.pointer) if c.pointer else c for p, c in whole.parts.items()}
    new = replace(v, parts=parts, hash="", family=secrets.token_hex(8) if partial else v.family)
    new.write(work / "new")
    new.hash = new.digest()
    new.move(work / "new", work / new.hash)
    return new


def _gather(s: Layer, report: Report) -> dict[str, Path]:
    """The files and folders to pack besides retheme's own, by portable name."""
    ours = store.register()
    contents: dict[str, Path] = {}
    system: dict[str, Path] = {}
    with store.visible(s):
        needs = [*assets.needs(s), *assets.extras(s)]
    for need in needs:
        for path in need.found:
            if path.is_relative_to(paths.themes()):
                continue
            try:
                name = paths.name(path)
            except ValueError:  # not in the home folder
                if not USUAL.match(need.name):
                    system.setdefault(str(need), path)
                continue
            if name in ours or any(n.startswith(f"{name}/") for n in ours):
                continue
            if not PLACES.fullmatch(name):
                raise ArchiveError(f"cannot pack {path}: not a place for themes")
            if name not in contents and str(need) not in report.packed:
                report.packed.append(str(need))
            contents[name] = path
        if not need.found:
            report.missing.append(str(need))
    _add_linked(contents, report)
    report.elsewhere = [_with_package(line, path) for line, path in system.items()]
    return contents


def _add_linked(contents: dict[str, Path], report: Report) -> None:
    """Icon themes also link to others that they do not name as their parents: pack those
    too, once, instead of a copy for each of thousands of links."""
    queue = [p for name, p in contents.items() if "icons/" in name]
    while queue:
        top = queue.pop()
        around = os.path.realpath(top.parent) + "/"
        found = set()
        for folder, folders, files in os.walk(top):
            for path in (f"{folder}/{n}" for n in (*folders, *files)):
                if os.path.islink(path) and (real := os.path.realpath(path)).startswith(around):
                    found.add(Path(around, real.removeprefix(around).partition("/")[0]))
        for other in found - {p.resolve() for p in contents.values()}:
            contents[paths.name(top.parent / other.name)] = top.parent / other.name
            report.packed.append(f"icon theme “{other.name}” (linked by {top.name})")
            queue.append(other)


def _with_package(line: str, path: Path) -> str:
    """Name the package something comes from, on systems that can tell."""
    try:
        out = subprocess.run(["dpkg-query", "-S", str(path).rstrip("/")], capture_output=True,
                             text=True, timeout=20)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return line
    package = out.stdout.partition(":")[0]
    return f"{line} (package {package})" if out.returncode == 0 and "," not in package else line


def _entry(name: str) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)  # without the user's name
    info.mode = 0o644
    return info


def _add_text(tar: tarfile.TarFile, name: str, data: object) -> None:
    content = (json.dumps(data, indent=1, ensure_ascii=False) + "\n").encode()
    info = _entry(name)
    info.size = len(content)
    tar.addfile(info, io.BytesIO(content))


def _add(tar: tarfile.TarFile, name: str, path: Path, tops: tuple[str, ...],
         above: tuple[str, ...] = ()) -> None:  # fmt: skip
    """Add a file or folder. Links to something else in the archive stay links (icon themes
    have thousands), other links become what they point to. ``above``: the real folders this
    is in, from the outermost."""
    is_link = os.path.islink(path)
    # only links need the slow way
    real = os.path.realpath(path) if is_link or not above else f"{above[-1]}/{path.name}"
    if is_link:
        if not os.path.exists(real) or real in above:
            return
        if above and f"{real}/".startswith(tops):
            info = _entry(name)
            info.type = tarfile.SYMTYPE
            info.linkname = os.path.relpath(real, above[-1])
            tar.addfile(info)
            return
    if os.path.isdir(real):
        for child in sorted(os.listdir(real)):
            _add(tar, f"{name}/{child}", Path(real, child), tops, (*above, real))
    elif os.path.isfile(real):
        with open(real, "rb") as f:
            status = os.fstat(f.fileno())
            info = _entry(name)
            info.size, info.mtime = status.st_size, int(status.st_mtime)
            info.mode = 0o755 if status.st_mode & 0o100 else 0o644
            tar.addfile(info, f)


# ------------------------------------------------------------------ unpacking


def describe(file: Path) -> dict:
    """What an archive says about itself."""
    try:
        with tarfile.open(file, "r:*") as tar:
            first = tar.next()
            reader = tar.extractfile(first) if first and first.name == "retheme.json" else None
            about = json.load(reader) if reader else {}
    except (tarfile.TarError, EOFError, ValueError) as error:
        raise ArchiveError(f"{file} is not a retheme archive ({error})") from None
    if about.get("format") not in (1, FORMAT) or not NAME.fullmatch(str(about.get("name"))):
        raise ArchiveError(f"{file} is not a retheme archive, or from a newer version")
    return about


def restore(file: Path, name: str | None = None) -> Report:
    """Take over the theme in ``file``, as ``name`` if given, and what it depends on. What is
    here already stays as it is; nothing is loaded."""
    about = describe(file)
    report = Report(name or about["name"], elsewhere=list(about["elsewhere"]))
    for wanted in about["assets"]:
        if not PLACES.fullmatch(wanted) or ".." in Path(wanted).parts:
            raise ArchiveError(f"{file} wants to write to {wanted}, which is no place for themes")
    paths.themes().mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".import-", dir=paths.themes()))
    try:
        try:
            with tarfile.open(file, "r:*") as tar:
                tar.extractall(work, filter="data")
        except (tarfile.TarError, EOFError) as error:
            raise ArchiveError(f"{file} cannot be unpacked: {error}") from None
        if about["format"] == 1:
            versions = [_from_old(work / "snapshot", report.name)]
        else:
            versions = _versions(work, about, file)
            _rename(versions, name, report)
        _unpack_assets(work, about["assets"], report)
        if about["format"] == 1:
            _install_old(about["themes"], versions[0], report)
        done: dict[str, str] = {}
        for v in versions:
            report.version = _take_over(v, done, report)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    v = store.newest(report.name)
    if v:
        report.missing = [t.text for t in store.missing(store.follow(v)[0])]
    return report


def _versions(work: Path, about: dict, file: Path) -> list[Layer]:
    """The versions in an archive, checked, the main one last."""
    out = []
    for text in (*about["themes"], f"{about['name']}@{about['version']}"):
        ref = Ref.parse(text)
        if not NAME.fullmatch(ref.name) or not re.fullmatch("[0-9a-f]{64}", ref.hash):
            raise ArchiveError(f"{file} is damaged: {text} is no version")
        try:
            v = Layer.load(work / "themes" / ref.name / ref.hash)
            broken = store.damage(v)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise ArchiveError(f"{file} is damaged: {ref.short}: {error}") from None
        if broken or v.name != ref.name:
            raise ArchiveError(f"{file} is damaged: {ref.short}: {', '.join(broken[:3])}")
        bad = [n for n in v.assets if not OWN.fullmatch(n) or ".." in Path(n).parts]
        if bad or (v.assets and v.family != store.RETHEME):
            raise ArchiveError(f"{file} wants to write to {(bad or [*v.assets])[0]}, which is not "
                               "for a theme to bring")  # fmt: skip
        out.append(v)
    # what others depend on first, so that they can be told new names
    order: list[Layer] = []
    left = {v.ref: v for v in out[:-1]}
    while left:
        ready = [r for r, v in left.items() if not set(store.links(v)) & set(left) - {r}]
        if not ready:
            raise ArchiveError(f"{file} is damaged: its themes depend on each other in a circle")
        order += [left.pop(r) for r in ready]
    return [*order, out[-1]]


def _rename(versions: list[Layer], name: str | None, report: Report) -> None:
    """Find a name for each theme under which there is no other theme here."""
    from retheme.theme import themes

    main = versions[-1]
    for v in versions:
        here = store.newest(v.name)
        ours = v.family == store.RETHEME
        if v is main and name and name != v.name:
            if ours:
                raise ArchiveError(f"{v.name} is one of retheme's own themes and keeps its name")
            v.name, here = name, store.newest(name)
        other = (here is not None and here.family != v.family) or (v.name in themes()) != ours
        if other and v is main:
            raise ArchiveError(f"there is another theme called {v.name}; give this one a new name "
                               "with --name")  # fmt: skip
        if other:  # nobody asked for this one: it makes way by itself
            v.title = v.name
            v.name = f"{v.name}-for-{name or main.name}"
            report.notes.append(f"{v.title} is another theme here: added as {v.name}")
    report.name = main.name


def _take_over(v: Layer, done: dict[str, str], report: Report) -> str:
    """Store a version from an archive, and return what it is here. ``done``: what became of
    those before it."""
    from retheme.install import known

    old = v.ref  # its name may be new, but the others know it by what is in the file
    before = str(Ref(Path(v.folder).parent.name, v.hash)) if v.folder else ""
    for content in v.parts.values():
        content.pointer = done.get(content.pointer, content.pointer)
        content.uses = [done.get(u, u) for u in content.uses]
    if store.get(old) and all(k == n for k, n in done.items()):
        report.kept.append(old.short)
        done[before] = str(old)
        return str(old)
    here = store.newest(v.name)
    if v.family == store.RETHEME:
        if here:  # a plain "amiga" stays the one that was installed here
            v.date = min(v.date, here.date, key=store.age)
        if not known(v):
            report.notes.append(f"{old.short} was not made by a release of retheme that this one "
                                "knows")  # fmt: skip
        target = paths.themes() / v.name / v.hash
        target.parent.mkdir(parents=True, exist_ok=True)
        folder = Path(str(v.folder))
        (folder / store.FILE).write_text(v.dump(), encoding="utf-8")
        folder.rename(target)
        v.folder = target
    else:
        v.origin = "imported"
        store.add(v, dated=True)
    done[before] = str(v.ref)
    top = store.newest(v.name)
    if top and top.assets:
        store.place(top)
    if v.name != report.name:
        report.themes.append(v.ref.short)
    return str(v.ref)


def _from_old(folder: Path, name: str) -> Layer:
    """From a file made by retheme 0.1."""
    text = (folder / OLD_FILE).read_text(encoding="utf-8")
    v = Layer.parse(json.dumps(paths.local(json.loads(text))), folder)
    v.name, v.origin = name, "imported"
    from retheme.theme import themes

    if store.newest(name) or name in themes():
        raise ArchiveError(f"there is another theme called {name}; give this one a new name with "
                           "--name")  # fmt: skip
    for wanted in v.contents():
        if not paths.place(wanted, stored(folder)).is_file():
            raise ArchiveError(f"the file lacks {wanted}")
    return v


def _install_old(names: list[str], v: Layer, report: Report) -> None:
    """Themes of retheme that 0.1 only named: build them, and use their new files."""
    from retheme.install import install
    from retheme.theme import themes

    for name in (n for n in names if n in themes()):
        if not store.newest(name):
            install(themes()[name])
            report.themes.append(name)
        there = store.newest(name)
        if there:
            v.parts = {p: store.renamed(c, there, p) for p, c in v.parts.items()}
    store.note_uses(v)


def _unpack_assets(work: Path, names: list[str], report: Report) -> None:
    fonts = False
    for wanted in names:
        source, target = work / "assets" / wanted, paths.place(wanted)
        if target.exists() or target.is_symlink():
            report.kept.append(wanted)
        elif source.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(source, target)
            report.packed.append(wanted)
            fonts |= "/fonts/" in wanted or "/.fonts/" in wanted
    if fonts:
        subprocess.run(["fc-cache"], check=False, timeout=120)
