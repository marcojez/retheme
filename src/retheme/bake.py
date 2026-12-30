"""Making what a theme takes from others its own, so that it no longer depends on them.

A version of a theme can bring files for KDE's folders. The default themes do; a baked one gets
copies of those its parts mention: the colour scheme, but not the title bar, if that is all it
took. They keep their names, but for the version in it. Icons, and fonts that are not a theme's own,
are not copied: they stay as long as any theme uses them (``store.remove``).
"""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from retheme import assets, paths, source, store
from retheme.compare import ASSETS
from retheme.layers import Content, Layer, Ref
from retheme.parts import within

KONSOLE = "data/konsole/"
FONTS = ("data/fonts/", "config/fontconfig/")
#: files that may name a font
READABLE = (".profile", ".qml", ".js", ".kvconfig")


class BakeError(ValueError):
    pass


@dataclass
class Report:
    version: Layer | None = None  # none if there was nothing to do
    #: where it took something from -> which parts
    taken: dict[Ref, list[str]] = field(default_factory=dict)
    #: icons and fonts that packs brought, which it goes on sharing with other themes, in words
    shared: list[str] = field(default_factory=list)


def bake(v: Layer, parts: Iterable[str], name: str = "") -> Report:
    """Make a version of ``v``, or a theme called ``name``, whose ``parts`` depend on nothing else.
    The other parts stay as they are."""
    parts = [p for p in parts if p in v.parts]
    whole, trouble = store.follow(v)
    lost = [t.text for t in trouble if t.kind == "error" and t.part in parts]
    if lost:
        raise BakeError(f"{v.ref.short} is not complete: {'; '.join(lost)}")
    out = replace(
        v, name=name or v.name, parts={}, hash="", date="", assets={}, folder=None, origin=source.SNAPSHOT,
        title=name if name and v.title == v.name else v.title, baked=dict(v.baked),
        family=(v.family if not name else "") or secrets.token_hex(8),
    )  # fmt: skip
    report, own, take = Report(), [str(v.ref)] if v.assets else [], {}
    for part, content in v.parts.items():
        if part in parts:
            full = whole.parts[part]
            others = [content.pointer] if content.pointer else [u for u in content.uses if u not in own]
            for text in others:
                out.baked[part] = others[0]
                report.taken.setdefault(Ref.parse(text), []).append(part)
            out.parts[part], take[part] = replace(full, pointer=""), list(map(Ref.parse, full.uses))
            if name and not others and v.origin != source.SNAPSHOT:
                out.baked[part] = str(v.ref)
        elif content.pointer:
            out.parts[part] = Content(pointer=content.pointer)
        else:
            out.parts[part] = replace(content, uses=[*content.uses, *own])
            take[part] = list(map(Ref.parse, own))
    if not report.taken:
        return report
    files = absorb(out, take, v.ref)
    report.version, _ = store.put(out, files)
    report.shared = store.shared(store.follow(report.version.only(parts))[0])
    return report


# ------------------------------------------------------------------ files


def absorb(layer: Layer, take: Mapping[str, Iterable[Ref]], first: Ref | None = None) -> dict[str, bytes]:
    """Have the parts of ``layer`` name copies of its own for the files of these versions, and return
    the ones they use, as :func:`store.put` wants them. ``first``: whose names are to stay."""
    wanted = {r for refs in take.values() for r in refs}
    found = {r: v for r in wanted if (v := store.get(r)) and v.assets}
    order = sorted(found, key=lambda r: (r == first, store.age(found[r].date), r), reverse=True)
    tags = _tags({r: found[r] for r in order})
    out: dict[str, bytes] = {}
    for ref in order:
        brings = _Files(found[ref], tags[ref], layer)
        for part, refs in take.items():
            if ref in refs:
                content = layer.parts[part] = brings.renamed(layer.parts[part])
                for name, data in brings.used(part, content):
                    out.setdefault(name, data)
    for part, refs in take.items():
        content = layer.parts[part]
        content.uses = [u for u in content.uses if Ref.parse(u) not in refs]
    return out


def _tags(found: Mapping[Ref, Layer]) -> dict[Ref, str]:
    """Two versions of the same theme have files of the same name: something to tell them apart."""
    out, used = {}, set()
    for ref, v in found.items():
        names, tag, letter = store.own_names(v), "", ord("b")
        while used & {f"{n}{tag}" for n in names}:
            tag, letter = f"_{chr(letter)}", letter + 1
        used |= {f"{n}{tag}" for n in names}
        out[ref] = tag
    return out


class _Files:
    """What a version has for KDE's folders, under the names it gets in another theme."""

    def __init__(self, v: Layer, tag: str, layer: Layer) -> None:
        self.v, self.mark = v, f"{tag}-{paths.VERSION}"
        self.name, self.called = layer.name, v.name if v.baked else ""
        #: Konsole's files have no version in their names. A theme needs its own all the same
        self.terminal = {s: f"{re.sub('-[0-9a-f]{8}$', '', s)}-{layer.family[:8]}"
                         for s in {Path(n).stem for n in v.assets if n.startswith(KONSOLE)}}  # fmt: skip
        self.units: dict[str, list[str]] = {}  # what only makes sense together
        for name in v.assets:
            steps = name.split("/")
            end = next((i for i, s in enumerate(steps) if re.match(r"Retheme|org\.retheme\.", s)), len(steps))
            self.units.setdefault("/".join(steps[: end + 1]), []).append(name)
        self._families: dict[str, list[str]] | None = None

    # -------------------------------------------------------------- names

    def _new(self, name: str) -> str:
        name = name.replace(f"-{paths.VERSION}", self.mark)
        if name.startswith(KONSOLE):
            path = Path(name)
            return f"{KONSOLE}{self.terminal[path.stem]}{path.suffix}"
        return name

    def renamed(self, content: Content) -> Content:
        """The settings, with the new names."""

        def swap(value):
            value = paths.renamed(value, self.v.hash, self.mark)
            return _each(value, lambda text: self._terminal_names(text, r"\.(?:profile|colorscheme)"))

        return replace(
            content, settings=swap(content.settings), package=swap(content.package),
            wallpapers=[replace(w, config=swap(w.config)) for w in content.wallpapers],
        )  # fmt: skip

    def _terminal_names(self, text: str, after: str) -> str:
        for old, new in self.terminal.items():
            text = re.sub(rf"{re.escape(old)}(?={after})", new, text)
        return text

    def _read(self, name: str) -> bytes:
        file = paths.place(paths.local(name, self.v.hash), store.placed(Path(str(self.v.folder))))
        data = file.read_bytes().replace(f"-{self.v.hash[: paths.SHORT]}".encode(), self.mark.encode())
        if name.startswith(KONSOLE) and name.endswith(".profile"):
            text = self._terminal_names(data.decode("utf-8", "surrogateescape"), r"\s*(?:\n|$)")
            # programs know profiles by this name
            text = re.sub(r"(?m)^(Name=.*?)[ \t]*$", lambda m: self._called(m[1]), text, count=1)
            data = text.encode("utf-8", "surrogateescape")
        return data

    def _called(self, text: str) -> str:
        return f"{text.removesuffix(f' ({self.called})') if self.called else text} ({self.name})"

    # -------------------------------------------------------------- what a part uses

    def used(self, part: str, content: Content) -> Iterator[tuple[str, bytes]]:
        """The files that a part with the new names mentions."""
        text = json.dumps(paths.portable(content.stored()), ensure_ascii=False)
        chosen = []
        for top in (t for t in self.units if not t.startswith(FONTS)):
            new = self._new(top)
            stem = re.sub(r"\.(colors|profile|colorscheme|theme)$", "", new.rpartition("/")[2])
            root, _, rest = new.partition("/")
            theirs = top.startswith("data/plasma/look-and-feel/") or any(
                top.startswith(folder) and within(part, p) for folder, p in ASSETS)  # fmt: skip
            if (theirs and _names(stem, text)) or _names(f"@{root.upper()}@/{rest}", text):
                chosen += self.units[top]
        files = {name: self._read(name) for name in chosen}
        text += "".join(data.decode("utf-8", "replace") for n, data in files.items() if n.endswith(READABLE))
        files |= {name: self._read(name) for name in self._fonts(text)}
        yield from ((self._new(name), data) for name, data in files.items())

    def _fonts(self, text: str) -> list[str]:
        """The fonts it mentions, with their licences and the rule for how to draw them."""
        ours = [n for n in self.v.assets if n.startswith(FONTS)]
        fonts = [n for n in ours if n.endswith((".ttf", ".otf"))]
        if self._families is None:
            where = {paths.place(n, store.placed(Path(str(self.v.folder)))): n for n in fonts}
            self._families = {where[p]: names for p, names in assets.families(where).items()}
        used = {n for n in fonts if any(_names(f, text) for f in self._families.get(n, ()))}
        return [n for n in ours if n in used or n not in fonts] if used else []


def _names(name: str, text: str) -> bool:
    """Whether the text has this name, and not only a longer one."""
    return re.search(rf"{re.escape(name)}(?![\w-]| \w)", text) is not None


def _each(value, change):
    if isinstance(value, str):
        return change(value)
    if isinstance(value, dict):
        return {_each(k, change): _each(v, change) for k, v in value.items()}
    return value
