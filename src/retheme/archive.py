"""Packs: files with themes, to keep, to publish or to take to another computer.

A gzipped tar, or a zip: ``retheme.json`` (what is in it), ``themes/NAME/HASH/`` (the themes, and
the versions of others they depend on) and ``assets/`` (the icons, fonts and so on that they
use, as far as they are in the user's home). ``docs/packs.md`` has the rules.
"""

from __future__ import annotations

import gzip
import io
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile
import zlib
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path

from retheme import assets, paths, source, store
from retheme.choose import NAME
from retheme.layers import OLD_FILE, Content, Layer, Ref, stored
from retheme.parts import SAVED, expand

FORMAT = 3
#: for a single theme, as retheme 0.2 can read that
SINGLE = 2
SUFFIX = ".retheme"
ABOUT = "retheme.json"
LARGEST = 4 << 30  # bytes, unpacked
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
    name: str = ""
    size: int = 0
    main: list[Ref] = field(default_factory=list)  # the themes someone asked for
    packed: list[str] = field(default_factory=list)  # in words
    themes: list[str] = field(default_factory=list)  # the versions it depends on
    notes: list[str] = field(default_factory=list)
    elsewhere: list[str] = field(default_factory=list)  # needed, from the system's packages
    kept: list[str] = field(default_factory=list)  # already there when importing
    missing: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ packing


def export(chosen: Layer | Sequence[Layer], file: Path) -> Report:
    """Write these versions and all they depend on to ``file``. If one is only some parts of a
    stored one, that makes a theme of its own."""
    report = Report()
    work = Path(tempfile.mkdtemp(prefix=".export-", dir=paths.themes()))
    try:
        contents: dict[str, Path] = {}
        main = [_ready(v, work, contents, report)
                for v in ([chosen] if isinstance(chosen, Layer) else chosen)]  # fmt: skip
        report.size = write(file, main, contents, report.elsewhere)
        report.main = [v.ref for v in main]
        report.themes = sorted(r.short for r in _along(main))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return report


def _ready(v: Layer, work: Path, contents: dict[str, Path], report: Report) -> Layer:
    """The version as it goes into a pack. Adds what it needs to ``contents``."""
    if not v.folder:
        raise ArchiveError(f"{v.name} is not stored")
    whole, trouble = store.follow(v)
    lost = [t.text for t in trouble if t.kind == "error"]
    if lost:
        raise ArchiveError("; ".join(lost))
    kept = store.get(v.ref)
    partial = kept is None or list(kept.parts) != list(v.parts)
    if partial or any(t.kind == "warning" for t in trouble):
        v = _anew(v, whole, work / v.name, partial)
    contents |= _gather(whole, report)
    return v


def _along(main: Iterable[Layer]) -> set[Ref]:
    """What they depend on, besides each other."""
    main = list(main)
    return store.closure(r for v in main for r in store.links(v)) - {v.ref for v in main}


def write(file: Path, main: Sequence[Layer], contents: Mapping[str, Path], elsewhere: Iterable[str] = (),
          *, dated: bool = True) -> int:  # fmt: skip
    """Write a pack with these stored themes and ``contents``, files and folders by portable name.
    Returns its size. Without ``dated``, the same content always makes the same file."""
    needed = _along(main)
    about: dict[str, object] = {"format": FORMAT, "main": [str(v.ref) for v in main]}
    if len(main) == 1:
        about = {"format": SINGLE, "name": main[0].name, "version": main[0].hash}
    about |= {"themes": sorted(map(str, needed)), "assets": sorted(contents), "elsewhere": [*elsewhere]}
    part = file.with_name(f".{file.name}.part")
    pack = _Writer(dated)
    try:
        # named: the header has the time and the file's name otherwise
        with part.open("wb") as raw, gzip.GzipFile("", "wb", 6, raw, mtime=0) as packed, tarfile.open(
            fileobj=packed, mode="w"
        ) as pack.tar:
            pack.text(ABOUT, about)
            for ref, folder in (*((v.ref, v.folder) for v in main), *((r, _folder(r)) for r in sorted(needed))):
                pack.add(f"themes/{ref.name}/{ref.hash}", folder, ())
            tops = tuple(f"{p.resolve()}/" for p in contents.values())
            for name, path in sorted(contents.items()):
                pack.add(f"assets/{name}", path, tops)
        size = part.stat().st_size
        part.replace(file)
    finally:
        part.unlink(missing_ok=True)
    return size


def _folder(ref: Ref) -> Path:
    return paths.themes() / ref.name / ref.hash


def _anew(v: Layer, whole: Layer, work: Path, partial: bool) -> Layer:
    """The version with only the parts it has, and with pointers to what is there."""
    if v.assets:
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
                continue  # in the folder of its theme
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


class _Writer:
    """Adds to a tar, without anything about this computer."""

    tar: tarfile.TarFile

    def __init__(self, dated: bool) -> None:
        self.dated = dated

    def _entry(self, name: str) -> tarfile.TarInfo:
        info = tarfile.TarInfo(name)  # without the user's name
        info.mode = 0o644
        return info

    def text(self, name: str, data: object) -> None:
        content = (json.dumps(data, indent=1, ensure_ascii=False) + "\n").encode()
        info = self._entry(name)
        info.size = len(content)
        self.tar.addfile(info, io.BytesIO(content))

    def add(self, name: str, path: Path, tops: tuple[str, ...], above: tuple[str, ...] = ()) -> None:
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
                info = self._entry(name)
                info.type = tarfile.SYMTYPE
                info.linkname = os.path.relpath(real, above[-1])
                self.tar.addfile(info)
                return
        if os.path.isdir(real):
            for child in sorted(os.listdir(real)):
                self.add(f"{name}/{child}", Path(real, child), tops, (*above, real))
        elif os.path.isfile(real):
            with open(real, "rb") as f:
                status = os.fstat(f.fileno())
                info = self._entry(name)
                info.size = status.st_size
                info.mtime = int(status.st_mtime) if self.dated else 0
                info.mode = 0o755 if status.st_mode & 0o100 else 0o644
                self.tar.addfile(info, f)


# ------------------------------------------------------------------ unpacking


@dataclass
class Pack:
    """An unpacked pack, before anything of it is taken over."""

    file: str  # its name, for messages
    folder: Path
    about: dict
    main: list[Layer]
    along: list[Layer]  # what those depend on, each after what it depends on itself
    report: Report = field(default_factory=Report)
    named: bool = False

    def name(self, name: str | None = None) -> None:
        """Find names for its themes under which there are no others here; ``name`` for its only
        one."""
        if name and len(self.main) > 1:
            raise ArchiveError(f"{self.file} has {len(self.main)} themes, so --name does not say which to "
                               "rename")  # fmt: skip
        _rename([*self.along, *self.main], self.main, name, self.report)
        self.named = True

    def programs(self) -> list[str]:
        """What in it runs as a program, in words."""
        found: dict[str, int] = {}
        for v in (*self.along, *self.main):
            here = store.get(v.ref)
            for path in _files(v.folder) if v.folder and not here else ():
                if _runs(path):
                    parts = path.relative_to(v.folder).parts
                    where = "/".join(parts[1:-1][:4]) or path.name
                    found[f"{v.name}: {where}"] = found.get(f"{v.name}: {where}", 0) + 1
        for name in self.about["assets"]:
            top = self.folder / "assets" / name
            count = 0 if paths.place(name).exists() else sum(map(_runs, _files(top)))
            if count:
                found[name] = count
        return [f"{_plain(where)} ({store.count(n, 'file')})" for where, n in found.items()]

    def unusual(self) -> list[str]:
        """Parts of its themes that are more than a look."""
        usual = set(expand(SAVED))
        return list(dict.fromkeys(p for v in self.main for p in v.parts if p not in usual))

    def take(self, origin: str, name: str | None = None) -> Report:
        """Take over its themes, one of them as ``name`` if given, and what they depend on.
        What is here already stays as it is; nothing is loaded."""
        report = self.report
        report.elsewhere = list(self.about["elsewhere"])
        if not self.named:
            self.name(name)
        if self.about["format"] == 1:
            _install_old(self.about["themes"], self.main[0], report)
        brought = _unpack_assets(self.folder, self.about["assets"], report)
        done: dict[str, str] = {}
        for v in self.along:
            _take_over(v, origin, done, report)
            report.themes.append(v.ref.short)
        report.main = [Ref.parse(_take_over(v, origin, done, report)) for v in self.main]
        store.note_brought(brought, [Ref.parse(r) for r in done.values()])
        report.name = ", ".join(r.name for r in report.main)
        for ref in report.main:
            if v := store.get(ref):
                report.missing += [t.text for t in store.missing(store.follow(v)[0])
                                   if t.text not in report.missing]  # fmt: skip
        return report


def _files(top: Path) -> Iterator[Path]:
    if top.is_file():
        yield top
    for folder, _, files in os.walk(top):
        yield from (Path(folder, f) for f in files)


#: files that something runs, whatever their permissions say
PROGRAM = re.compile(r".*\.(qml|js|mjs|py|sh|so|desktop|kwinscript)", re.IGNORECASE)


def _runs(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    if path.name.endswith(".desktop"):  # icon and other themes describe themselves in such files
        return b"\nExec" in path.read_bytes()
    if path.name.endswith(".profile"):  # Konsole's: what it starts, and with which variables
        return bool(re.search(rb"(?im)^\s*(Command|Environment)\b", path.read_bytes()))
    if PROGRAM.fullmatch(path.name):
        return True
    with path.open("rb") as f:
        return f.read(2) in (b"#!", b"\x7fE")


def _plain(name: str) -> str:
    """For the terminal, where a name with codes in it could hide others."""
    return "".join(c if c.isprintable() else "?" for c in name)


@contextmanager
def opened(file: Path, called: str = "") -> Iterator[Pack]:
    """Unpack and check a pack, for as long as this lasts. ``called``: what to call it."""
    called = called or str(file)
    paths.themes().mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".import-", dir=paths.themes()))
    try:
        _unpack(file, work, called)
        folder = _top(work, called)
        about = _about(folder / ABOUT, called)
        for wanted in about["assets"]:
            if not PLACES.fullmatch(wanted) or ".." in Path(wanted).parts:
                raise ArchiveError(f"{called} wants to write to {wanted}, which is no place for themes")
        if about["format"] == 1:
            yield Pack(called, folder, about, [_from_old(folder / "snapshot", about["name"])], [])
        else:
            main, along = _versions(folder, about, called)
            yield Pack(called, folder, about, main, along)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def restore(file: Path, name: str | None = None, origin: str = "") -> Report:
    """Take over all of ``file`` without asking."""
    with opened(file) as pack:
        return pack.take(origin or source.of_file(file), name)


def _icons_here(name: str) -> bool:
    """Whether this is in an icon theme that is here. It would be left out later, too, but the
    larger ones have 20,000 files."""
    found = re.match(r"(?:\./)?(?:[^/]+/)?assets/data/icons/([^/]+)/", name)
    return bool(found) and found[1] != ".." and (paths.data() / "icons" / found[1]).is_dir()


def _unpack(file: Path, work: Path, called: str) -> None:
    try:
        if zipfile.is_zipfile(file):
            _unzip(file, work, called)
            return
        with tarfile.open(file, "r:*") as tar:
            size = 0
            for member in tar:
                if _icons_here(member.name):
                    continue
                size += member.size
                if size > LARGEST:
                    raise ArchiveError(f"{called} is larger than {LARGEST >> 30} GB unpacked")
                tar.extract(member, work, filter="data")
    except (tarfile.TarError, zipfile.BadZipFile, EOFError, OSError, ValueError, RuntimeError,
            NotImplementedError, zlib.error) as error:  # fmt: skip
        if isinstance(error, ArchiveError):
            raise
        raise ArchiveError(f"{called} is not a retheme pack, or damaged ({error})") from None


def _unzip(file: Path, work: Path, called: str) -> None:
    """Python's own way leaves out links, which icon themes are full of."""
    links = []
    with zipfile.ZipFile(file) as pack:
        if sum(i.file_size for i in pack.infolist()) > LARGEST:
            raise ArchiveError(f"{called} is larger than {LARGEST >> 30} GB unpacked")
        for info in pack.infolist():
            if _icons_here(info.filename):
                continue
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                links.append((info.filename, pack.read(info).decode()))
                continue
            path = Path(pack.extract(info, work))
            if path.is_file():
                path.chmod(0o755 if mode & 0o100 else 0o644)
    root = work.resolve()
    for name, target in links:  # last, so that nothing is written through one
        path = root / name
        if ".." in Path(name).parts or os.path.isabs(target) or not Path(
            os.path.normpath(path.parent / target)
        ).is_relative_to(root):
            raise ArchiveError(f"{called} has a link that leads out of it: {name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        if not os.path.lexists(path):
            path.symlink_to(target)
    for name, _ in links:
        if not (root / name).resolve().is_relative_to(root):
            raise ArchiveError(f"{called} has a link that leads out of it: {name}")


def _top(work: Path, called: str) -> Path:
    """The folder with the description: this one, or the only one in it, as in the archives that
    GitHub makes of a repository."""
    inside = [p for p in work.iterdir() if p.is_dir() and not p.is_symlink()]
    for folder in (work, *(inside if len(inside) == 1 else ())):
        if (folder / ABOUT).is_file() and not (folder / ABOUT).is_symlink():
            return folder
    raise ArchiveError(f"{called} is not a retheme pack: it has no {ABOUT}")


def _about(file: Path, called: str) -> dict:
    """What a pack says about itself."""
    try:
        about = json.loads(file.read_text(encoding="utf-8"))
        number = about["format"]
        if number not in (1, SINGLE, FORMAT):
            raise ArchiveError(f"{called} needs a newer retheme")
        if number == SINGLE:
            about["main"] = [f"{about['name']}@{about['version']}"]
        lists = [about[k] for k in ("themes", "assets", "elsewhere", *(["main"] if number > 1 else []))]
        if not all(isinstance(x, list) and all(isinstance(t, str) and t.isprintable() for t in x) for x in lists):
            raise ValueError("its lists are none")
        if number == 1 and not NAME.fullmatch(about["name"]) or number > 1 and not about["main"]:
            raise ValueError("it names no theme")
    except (ValueError, KeyError, TypeError) as error:
        raise ArchiveError(f"{called} is not a retheme pack ({error})") from None
    return about


def _versions(work: Path, about: dict, file: str) -> tuple[list[Layer], list[Layer]]:
    """The versions in a pack, checked: the main ones and the others."""
    out: dict[Ref, Layer] = {}
    for text in (*about["themes"], *about["main"]):
        ref = Ref.parse(text)
        if not NAME.fullmatch(ref.name) or not re.fullmatch("[0-9a-f]{64}", ref.hash):
            raise ArchiveError(f"{file} is damaged: {text} is no version")
        try:
            v = Layer.load(work / "themes" / ref.name / ref.hash)
            broken = store.damage(v)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise ArchiveError(f"{file} is damaged: {ref.short}: {error}") from None
        broken += [f"{p.name} is a link" for p in _files(Path(str(v.folder)) / "kde") if p.is_symlink()]
        v.title = "".join(filter(str.isprintable, v.title))
        if broken or v.name != ref.name:
            raise ArchiveError(f"{file} is damaged: {ref.short}: {', '.join(broken[:3])}")
        bad = [n for n in v.assets if not OWN.fullmatch(n) or ".." in Path(n).parts or not n.isprintable()]
        if bad:
            raise ArchiveError(f"{file} wants to write to {_plain(bad[0])}, which is not for a theme to bring")
        out[v.ref] = v
    # what others depend on first, so that they can be told new names
    order: list[Layer] = []
    left = dict(out)
    while left:
        ready = [r for r, v in left.items() if not set(store.links(v)) & set(left) - {r}]
        if not ready:
            raise ArchiveError(f"{file} is damaged: its themes depend on each other in a circle")
        order += [left.pop(r) for r in ready]
    main = [Ref.parse(t) for t in about["main"]]
    return [v for v in order if v.ref in main], [v for v in order if v.ref not in main]


def _rename(versions: list[Layer], main: list[Layer], name: str | None, report: Report) -> None:
    """Find a name for each theme under which there is no other theme here."""
    for v in versions:
        asked = any(v is m for m in main)
        if asked and name:
            v.name = name
        here = store.newest(v.name)
        if here is None or store.same(here, v):
            continue
        if asked:
            raise ArchiveError(f"there is another theme called {v.name} ({source.words(here.origin)}); "
                               "give this one a new name with --name")  # fmt: skip
        # nobody asked for this one: it makes way by itself
        v.title = v.title or v.name
        old, v.name = v.name, f"{v.name}-for-{main[-1].name}"
        report.notes.append(f"{old} is another theme here: added as {v.name}")


def _take_over(v: Layer, origin: str, done: dict[str, str], report: Report) -> str:
    """Store a version from a pack, and return what it is here. ``done``: what became of those
    before it."""
    old = v.ref  # its name may be new, but the others know it by what is in the file
    before = str(Ref(Path(v.folder).parent.name, v.hash)) if v.folder else ""
    for content in v.parts.values():
        content.pointer = done.get(content.pointer, content.pointer)
        content.uses = [done.get(u, u) for u in content.uses]
    here = store.get(old)
    if here and store.damage(here):  # what is in the pack is whole
        shutil.rmtree(here.folder or "", ignore_errors=True)
        here = None
    if here and all(k == n for k, n in done.items()):
        report.kept.append(old.short)
        if here.origin != source.SNAPSHOT and source.is_default(origin):
            store.rewrite(here, origin=origin)
        done[before] = str(old)
        return str(old)
    v.origin = origin
    top = store.newest(v.name)
    if top and source.is_default(top.origin) and not source.is_default(origin):
        # a plain "amiga" stays the one from the repository, whatever this pack says of itself
        v.date = min(v.date, store.earlier(top.date), key=store.age)
    if v.assets:  # as it is: its files have the version in their names
        target = paths.themes() / v.name / v.hash
        target.parent.mkdir(parents=True, exist_ok=True)
        folder = Path(str(v.folder))
        v.date = v.date or store.now()
        (folder / store.FILE).write_text(v.dump(), encoding="utf-8")
        shutil.move(folder, target)
        v.folder = target
    else:
        store.add(v, dated=True)
    done[before] = str(v.ref)
    top = store.newest(v.name)
    if top and top.assets:
        store.place(top)
    return str(v.ref)


def _from_old(folder: Path, name: str) -> Layer:
    """From a file made by retheme 0.1."""
    text = (folder / OLD_FILE).read_text(encoding="utf-8")
    v = Layer.parse(json.dumps(paths.local(json.loads(text))), folder)
    v.name = name
    for wanted in v.contents():
        if not paths.place(wanted, stored(folder)).is_file():
            raise ArchiveError(f"the file lacks {wanted}")
    return v


def _install_old(names: list[str], v: Layer, report: Report) -> None:
    """Default themes that 0.1 only named: use the files of those that are here."""
    lack = [n for n in names if not store.newest(n)]
    if lack:
        raise ArchiveError(f"this file from retheme 0.1 needs other themes first: retheme install "
                           f"{' '.join(lack)}")  # fmt: skip
    for there in filter(None, map(store.newest, names)):
        v.parts = {p: store.renamed(c, there, p) for p, c in v.parts.items()}
        report.themes.append(there.ref.short)
    store.note_uses(v)


def _fonts_in(path: Path) -> set[str]:
    files = path.rglob("*") if path.is_dir() and "/fonts/" in str(path) else [path]
    return {f.name for f in files if f.suffix.lower() in (".ttf", ".otf", ".ttc", ".pfb", ".pcf")}


def _unpack_assets(work: Path, names: list[str], report: Report) -> list[str]:
    """Add what is not here yet. Returns that, and what other packs had brought before."""
    fonts, brought, before = False, [], store.brought()
    have: set[str] = set()
    if any(_fonts_in(work / "assets" / wanted) for wanted in names):
        have = {face.path.name for faces in assets.font_files().values() for face in faces}
    for wanted in names:
        packed, target = work / "assets" / wanted, paths.place(wanted)
        files = _fonts_in(packed)
        if target.exists() or target.is_symlink() or (
            files <= have if files else wanted.startswith("data/icons/") and assets.icon_theme(target.name)
        ):  # here, or in the system's folders
            report.kept.append(wanted)
            brought += [wanted] if wanted in before else []
        elif packed.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(packed, target)
            report.packed.append(wanted)
            brought.append(wanted)
            fonts |= "/fonts/" in wanted or "/.fonts/" in wanted
    if fonts:
        subprocess.run(["fc-cache"], check=False, timeout=120)
    return brought
