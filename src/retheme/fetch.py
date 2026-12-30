"""Getting packs: ``retheme install`` and ``retheme update``."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin

from retheme import paths, source, store
from retheme.archive import Pack, Report, opened
from retheme.config import Config
from retheme.layers import Layer, Ref

#: asks whether to go on with a pack from elsewhere: its name, programs and unusual parts
Ask = Callable[[str, list[str], list[str]], bool]
Say = Callable[[str], None]


@dataclass
class Result:
    """What became of the packs that were asked for."""

    reports: list[Report] = field(default_factory=list)
    current: list[str] = field(default_factory=list)  # nothing to do for these
    refused: list[str] = field(default_factory=list)
    themes: list[Ref] = field(default_factory=list)  # all that were asked for, in that order


class Fetcher:
    def __init__(self, settings: Config, ask: Ask, say: Say, single: bool = False) -> None:
        """``single``: refuse packs with several themes."""
        self.settings, self.ask, self.say, self.single = settings, ask, say, single
        self.result = Result()
        self._index: dict[str, source.Entry] | None = None

    @property
    def index(self) -> dict[str, source.Entry]:
        """The repository's, downloaded once."""
        if self._index is None:
            self._index = source.index(self.settings.repository)
        return self._index

    # -------------------------------------------------------------- what to get

    def get(self, wanted: str, name: str | None = None) -> None:
        """An address, a file, or the name of a theme in the repository."""
        if source.is_address(wanted):
            self.from_address(wanted, name)
        elif "/" in wanted or wanted.lower().endswith((".tar.gz", ".tgz", ".zip", ".retheme")):
            file = Path(wanted).expanduser()
            if not file.is_file():
                raise source.SourceError(f"there is no file {wanted}")
            self._note(self._take(file, str(file), source.of_file(file), name))
        else:
            theme, _, version = wanted.partition("@")
            if theme not in self.index:
                raise source.SourceError(f"the repository has no theme called {theme}; it has "
                                         f"{', '.join(self.index)}")  # fmt: skip
            self.from_index(self.index[theme], version or None, name)

    def from_index(self, entry: source.Entry, version: str | None = None, name: str | None = None) -> None:
        pack, name = entry.find(version), name or entry.name
        origin = urljoin(self.settings.repository, f"{entry.name}{source.SUFFIX}")
        here = next((v for v in store.versions(name) if v.hash == pack.version), None)
        if here and not store.damage(here) and not _lacks(here, pack.assets):
            if here.origin not in (origin, source.SNAPSHOT):
                store.rewrite(here, origin=origin)
            self.result.current.append(here.ref.short)
        else:
            self._download(pack.address, origin, name if name != entry.name else None, pack)
            here = next((v for v in store.versions(name) if v.hash == pack.version), None)
        if here and not version:  # the newest there is the newest here, whatever the dates say
            store.make_newest(here)
        self.result.themes += [here.ref] if here else []

    def from_address(self, address: str, name: str | None = None) -> None:
        if address.lower().startswith("http:"):
            self.say(f"warning: {address} is not encrypted: anyone on the way could change what you get")
        self._note(self._download(address, address, name))

    def _note(self, found: list[Ref]) -> None:
        self.result.themes += found

    def update(self, names: Iterable[str]) -> None:
        """Newer versions of these themes, each from where it came."""
        done = set()
        for name in names:
            v = store.newest(name)
            if v is None:
                raise store.StoreError(f"no theme called {name}")
            entry = self.entry_of(v)
            if entry:
                self.from_index(entry, name=name)
            elif source.is_address(v.origin) and v.origin not in done:
                done.add(v.origin)  # it may have several themes
                alone = [n for n in store.names() if (t := store.newest(n)) and t.origin == v.origin] == [name]
                self._download(v.origin, v.origin, name if alone else None)

    def entry_of(self, v: Layer) -> source.Entry | None:
        """What a theme is in the repository, if it came from there."""
        base = self.settings.repository
        if not v.origin.startswith(base) and not (base == source.REPOSITORY and source.is_default(v.origin)):
            return None
        return self.index.get(v.origin.rpartition("/")[2].removesuffix(source.SUFFIX))

    # -------------------------------------------------------------- getting it

    def _download(self, address: str, origin: str, name: str | None,
                  pack: source.Pack | None = None) -> list[Ref]:  # fmt: skip
        size = f" ({pack.size / 1e6:.1f} MB)" if pack and pack.size else ""
        self.say(f"Downloading {pack.name if pack else address}{size}")
        paths.themes().mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix=".download-", dir=paths.themes()))
        try:
            source.download(address, folder / "pack", pack.sha256 if pack else None)
            return self._take(folder / "pack", address, origin, name)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def _take(self, file: Path, called: str, origin: str, name: str | None) -> list[Ref]:
        with opened(file, called) as pack:
            if self.single and len(pack.main) > 1:
                raise source.SourceError(
                    f"{called} has {len(pack.main)} themes, so --load does not say which to load; install it "
                    f"without, then: retheme NAME ({', '.join(v.name for v in pack.main)})")  # fmt: skip
            pack.name(name)
            if not self.settings.trusts(origin) and not self._wanted(pack, called):
                self.result.refused.append(called)
                return []
            report = pack.take(origin)
        if report.main and all(r.short in report.kept for r in report.main):
            self.result.current += [r.short for r in report.main]
        else:
            self.result.reports.append(report)
        return report.main

    def _wanted(self, pack: Pack, called: str) -> bool:
        if all((here := store.get(v.ref)) and not store.damage(here) for v in pack.main):
            return True
        programs, parts = pack.programs(), pack.unusual()
        return self.ask(called, programs, parts) if programs or parts else True


def _lacks(v: Layer, packed: Iterable[str]) -> bool:
    """Is something missing here that the pack may have? Icons and fonts are not part of the
    version, so one that did not change can have got them later."""
    absent = [n for n in packed if not (p := paths.place(n)).exists() and not p.is_symlink()]
    return bool(absent) and any(t.kind == "error" for t in store.missing(store.follow(v)[0]))
