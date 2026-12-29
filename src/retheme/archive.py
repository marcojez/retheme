"""Themes as single files, to keep or to take to another computer.

A gzipped tar: ``retheme.json`` (what is in it), ``theme/`` (the theme's folder) and
``assets/`` (the themes, icons and fonts it uses, as far as they are in the user's home).
Files of retheme's own themes are not packed: the themes are installed again on arrival.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from retheme import assets, paths
from retheme.install import install, installed, owned
from retheme.layers import FILE, OLD_FILE, Layer, stored

FORMAT = 2
#: the folder and file with the theme itself, in each format
THEME = {1: ("snapshot", OLD_FILE), 2: ("theme", FILE)}
SUFFIX = ".retheme"
HOME = "@HOME@"  # stands for the home folder in an archive's settings
#: the only places an archive may add themes, icons and fonts to
PLACES = re.compile(
    r"data/(icons|color-schemes|konsole|wallpapers|aurorae/themes|kwin/decorations|themes"
    r"|plasma/(look-and-feel|desktoptheme|plasmoids))/[^/]+"
    r"|data/fonts/.+|config/Kvantum/[^/]+|home/\.(icons|themes)/[^/]+|home/\.fonts/.+"
)
#: these come with Plasma, or everywhere
USUAL = re.compile(r"(?i)breeze|org\.kde\.|hicolor$|default$|adwaita$|noto sans|hack$|"
                   r"/usr/share/wallpapers/Next/?$")  # fmt: skip


class ArchiveError(RuntimeError):
    pass


@dataclass
class Report:
    name: str
    size: int = 0
    packed: list[str] = field(default_factory=list)  # in words
    themes: list[str] = field(default_factory=list)  # retheme's own
    elsewhere: list[str] = field(default_factory=list)  # needed, from the system's packages
    kept: list[str] = field(default_factory=list)  # already there when importing
    missing: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ packing


def export(s: Layer, file: Path) -> Report:
    """Write ``s`` and what it uses to ``file``."""
    if not s.folder:
        raise ArchiveError(f"{s.name} is not a saved theme")
    report = Report(s.name)
    contents = _gather(s, report)
    about = {"format": FORMAT, "name": s.name, "themes": report.themes,
             "assets": sorted(contents), "elsewhere": report.elsewhere}  # fmt: skip
    settings = _swap(json.loads(s.dump()), str(Path.home()), HOME)
    part = file.with_name(f".{file.name}.part")
    try:
        with tarfile.open(part, "w:gz", compresslevel=6) as tar:
            _add_text(tar, "retheme.json", about)
            _add_text(tar, f"theme/{FILE}", settings)
            for w in s.wallpapers:
                if w.copy:
                    _add(tar, f"theme/{w.copy}", s.folder / w.copy, ())
            for name in s.contents():
                _add(tar, f"theme/files/{name}", paths.place(name, stored(s.folder)), ())
            tops = tuple(f"{p.resolve()}/" for p in contents.values())
            for name, path in sorted(contents.items()):
                _add(tar, f"assets/{name}", path, tops)
        report.size = part.stat().st_size
        part.replace(file)
    finally:
        part.unlink(missing_ok=True)
    return report


def _gather(s: Layer, report: Report) -> dict[str, Path]:
    """The files and folders to pack, by portable name."""
    ours = {path: t for t in installed() for path in owned(t)}
    contents: dict[str, Path] = {}
    system: dict[str, Path] = {}
    for need in (*assets.needs(s), *assets.extras(s)):
        for path in need.found:
            theme = ours.get(str(path)) or next(
                (t for p, t in ours.items() if p.startswith(f"{path}/")), None
            )
            if theme:
                if theme not in report.themes:
                    report.themes.append(theme)
                continue
            try:
                name = paths.name(path)
            except ValueError:  # not in the home folder
                if not USUAL.match(need.name):
                    system.setdefault(str(need), path)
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


def _swap(value, old: str, new: str):
    """Replace a home folder in every text of the settings."""
    if isinstance(value, str):
        return re.sub(re.escape(old) + r"(?=/|$)", lambda m: new, value)
    if isinstance(value, list):
        return [_swap(v, old, new) for v in value]
    if isinstance(value, dict):
        return {_swap(k, old, new): _swap(v, old, new) for k, v in value.items()}
    return value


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
    if about.get("format") not in THEME:
        raise ArchiveError(f"{file} is not a retheme archive, or from a newer version")
    return about


def restore(file: Path, name: str, *, replace: bool = False) -> Report:
    """Unpack ``file`` as the theme ``name``. Themes, icons and fonts that are there
    already are kept as they are; nothing is loaded."""
    from retheme.theme import themes

    about = describe(file)
    report = Report(name, elsewhere=list(about["elsewhere"]))
    for wanted in about["assets"]:
        if not PLACES.fullmatch(wanted) or ".." in Path(wanted).parts:
            raise ArchiveError(f"{file} wants to write to {wanted}, which is no place for themes")
    folder = paths.snapshots() / name
    if folder.exists() and not replace:
        raise ArchiveError(f"{name} exists already")
    folder.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".import-", dir=folder.parent))
    try:
        try:
            with tarfile.open(file, "r:*") as tar:
                tar.extractall(work, filter="data")
        except (tarfile.TarError, EOFError) as error:
            raise ArchiveError(f"{file} cannot be unpacked: {error}") from None
        inside, main = THEME[about["format"]]
        fresh = work / inside
        text = (fresh / main).read_text(encoding="utf-8")
        s = Layer.parse(json.dumps(_swap(json.loads(text), HOME, str(Path.home()))), fresh)
        s.name, s.origin = name, "imported"
        for part in s.contents():
            if not paths.place(part, stored(fresh)).is_file():
                raise ArchiveError(f"{file} lacks {part}")
        (fresh / main).unlink()
        (fresh / FILE).write_text(s.dump(), encoding="utf-8")

        have = installed()
        for t in about["themes"]:
            if t in themes() and t not in have:
                install(themes()[t])
                report.themes.append(t)
        fonts = False
        for wanted in about["assets"]:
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
        if folder.exists():
            shutil.rmtree(folder)
        fresh.rename(folder)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    report.missing = assets.missing(Layer.load(folder))
    return report
