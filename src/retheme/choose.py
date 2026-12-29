"""From what is typed to what is loaded: ``macintosh win95:look.icons,-look.pointer``."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from retheme import config, paths
from retheme.layers import FILE, OLD_FILE, Layer, stack
from retheme.parts import UnknownPart, expand

NAME = re.compile(r"\w[\w .+-]*")


class ChoiceError(ValueError):
    pass


@dataclass
class Chosen:
    """A theme from the command line or the configuration, with the parts to load."""

    text: str
    layer: Layer
    named: bool  # its parts were named, instead of left to the configuration
    left_out: list[str] = field(default_factory=list)
    rules: list[config.Choice] = field(default_factory=list)


def split(text: str) -> tuple[str, str | None]:
    """The theme's name, and the text after the colon."""
    name, colon, parts = text.partition(":")
    return name.strip(), parts if colon else None


def pick(text: str, available: Iterable[str]) -> list[str]:
    """The parts that ``look,-look.fonts`` means, of those that are available."""
    available = list(available)
    words = [w.strip() for w in text.split(",") if w.strip()]
    if not words:
        raise ChoiceError("no part is named after the colon")
    include = [w for w in words if not w.startswith("-")] or ["all"]
    exclude = [w[1:].strip() for w in words if w.startswith("-")]
    try:
        for word in include:
            if word != "all" and not set(expand([word])) & set(available):
                raise ChoiceError(f"has no {word}")
        chosen = set(expand(include)) - set(expand(exclude))
    except UnknownPart as error:
        raise ChoiceError(str(error)) from None
    return [p for p in available if p in chosen]


# ------------------------------------------------------------------ finding themes


def folders() -> dict[str, Path]:
    """Every theme that can be loaded, and where it is."""
    found = {}
    for top in (paths.snapshots(), paths.installed()):
        for folder in sorted(top.glob("[!.]*")):
            if (folder / FILE).exists() or (folder / OLD_FILE).exists():
                found[folder.name] = folder
    return found


def find(name: str) -> Layer:
    folder = folders().get(name)
    if folder:
        return Layer.load(folder)
    from retheme.theme import themes

    if name in themes():
        raise ChoiceError(f"{name} is not installed; run: retheme install {name}")
    raise ChoiceError(f"no theme called {name}; see: retheme list")


def choose(text: str, settings: config.Config) -> Chosen:
    name, parts = split(text)
    layer = find(name)
    if parts is not None:
        try:
            wanted = pick(parts, layer.parts)
        except ChoiceError as error:
            reason = str(error)
            raise ChoiceError(f"{name} {reason}" if reason.startswith("has ") else reason) from None
        return Chosen(text, layer.only(wanted), True)
    wanted = settings.chosen("load", name, layer.origin, layer.parts)
    return Chosen(text, layer.only(wanted), False, [p for p in layer.parts if p not in wanted],
                  settings.matching("load", name, layer.origin))  # fmt: skip


def merge(texts: Iterable[str], settings: config.Config) -> tuple[Layer, list[Chosen]]:
    """The themes as one layer, with those of ``always`` on top: below only the parts that were
    named on the command line."""
    asked = [choose(text, settings) for text in texts]
    try:
        always = [choose(text, settings) for text in settings.always]
    except ChoiceError as error:
        raise ChoiceError(f"{config.file()}, always: {error}") from None
    named = {p for c in asked if c.named for p in c.layer.parts}
    for c in always:
        c.layer = c.layer.only([p for p in c.layer.parts if p not in named])
    chosen = asked + [c for c in always if c.layer.parts]
    merged = stack([c.layer for c in chosen], [c.text for c in chosen])
    if not merged.parts:
        raise ChoiceError(f"nothing is left of {' '.join(c.text for c in asked)} to load")
    return merged, chosen

