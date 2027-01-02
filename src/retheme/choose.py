"""From what is typed to what is loaded: ``macintosh win95@9c41:look.icons,-look.pointer``."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from retheme import config, source, store, tweaks
from retheme.layers import Layer, stack
from retheme.parts import UnknownPart, expand, phrase

NAME = re.compile(r"\w[\w .+-]*")


class ChoiceError(ValueError):
    pass


@dataclass
class Chosen:
    """A theme from the command line or the configuration, with the parts to load."""

    text: str
    layer: Layer
    named: frozenset[str]  # the parts that were asked for by name, or by that of a tweak: the configuration has no say in them
    left_out: list[str] = field(default_factory=list)
    rules: list[config.Choice] = field(default_factory=list)
    trouble: list[store.Trouble] = field(default_factory=list)
    foreign: bool = False  # from elsewhere, so that only the usual parts load by themselves


def split(text: str) -> tuple[str, str | None, str | None]:
    """The theme's name, the version after the @, and the parts after the colon."""
    theme, colon, parts = text.partition(":")
    name, at, version = theme.partition("@")
    return name.strip(), version.strip() if at else None, parts if colon else None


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


def find(name: str, version: str | None = None) -> Layer:
    tweak = tweaks.get(name)
    if tweak and (not version or (not store.newest(name) and len(version) > 3 and tweak.hash.startswith(version))):
        return tweak
    if name in source.known() and not store.newest(name):
        raise ChoiceError(f"{name} is not installed; run: retheme install {name}")
    try:
        return store.find(name, version)
    except store.StoreError as error:
        raise ChoiceError(f"{error}" if store.newest(name) else f"{error}; see: retheme list") from None


def choose(text: str, settings: config.Config) -> Chosen:
    """The theme with the parts to load. Parts it takes from others are filled in."""
    name, version, parts = split(text)
    layer = find(name, version)
    left_out: list[str] = []
    rules: list[config.Choice] = []
    foreign = False
    tweak = tweaks.is_one(layer)
    if parts is not None:
        wanted = named = only(name, parts, layer.parts)
    else:
        named = [tweaks.ALL[name].part] if tweak else []
        allowed = settings.chosen("load", name, layer.origin, layer.parts)
        wanted = [p for p in layer.parts if p in named or p in allowed]
        left_out = [p for p in layer.parts if p not in wanted]
        rules = settings.matching("load", name, layer.origin)
        foreign = not tweak and not settings.trusts(layer.origin)
    full, trouble = store.follow(layer.only(wanted))
    return Chosen(text, full, frozenset(named), left_out, rules, trouble, foreign)


def only(name: str, parts: str, available: Iterable[str]) -> list[str]:
    """:func:`pick`, with the theme's name in the error."""
    try:
        return pick(parts, available)
    except ChoiceError as error:
        reason = str(error)
        raise ChoiceError(f"{name} {reason}" if reason.startswith("has ") else reason) from None


def merge(texts: Iterable[str], settings: config.Config) -> tuple[Layer, list[Chosen]]:
    """The themes as one layer, with those of ``always`` on top: below only the parts that were
    named on the command line, as what tweaks are for is."""
    asked = [choose(text, settings) for text in texts]
    try:
        always = [choose(text, settings) for text in settings.always]
    except ChoiceError as error:
        raise ChoiceError(f"{config.file()}, always: {error}") from None
    named = {p for c in asked for p in c.named}
    for c in always:
        c.layer = c.layer.only([p for p in c.layer.parts if p not in named])
    chosen = asked + [c for c in always if c.layer.parts]
    merged = stack([c.layer for c in chosen], [c.text for c in chosen])
    if not merged.parts:
        for c in chosen:
            if c.foreign and c.left_out:
                raise ChoiceError(f"{c.text} is from elsewhere and only has parts that change more than "
                                  f"the look ({phrase(c.left_out)}); to load them: retheme {c.text}:all")  # fmt: skip
        raise ChoiceError(f"nothing is left of {' '.join(c.text for c in asked)} to load")
    return merged, chosen

