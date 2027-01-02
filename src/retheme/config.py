"""The user's configuration, ``~/.config/retheme/config.toml``.

retheme writes the file once, with everything in it explained, and never changes it.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from retheme import paths, source
from retheme.kconfig import write_atomic
from retheme.parts import DOLPHIN, SAVED, UnknownPart, about, expand, resolve, tree

#: short for origins that are addresses or files
DEFAULT = ("default", "builtin")  # as it was called until 0.10, when it began to mean something else
WORDS = (*DEFAULT, "imported")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Choice:
    """A ``[[load]]`` or ``[[save]]`` rule: which parts of the themes it matches."""

    themes: str
    origin: str | None = None
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()

    def matches(self, name: str, origin: str) -> bool:
        return self._from(origin) and bool(re.fullmatch(self.themes, name))

    def _from(self, origin: str) -> bool:
        if self.origin in WORDS:
            default = source.is_default(origin)
            return default if self.origin in DEFAULT else origin not in (source.SNAPSHOT, source.BUILT_IN) and not default
        return self.origin is None or bool(re.fullmatch(self.origin, origin))

    def __str__(self) -> str:
        words = [f"themes “{self.themes}”"]
        words += [f"from {self.origin}"] if self.origin else []
        words += [f"only {', '.join(self.include)}"] if self.include else []
        words += [f"without {', '.join(self.exclude)}"] if self.exclude else []
        return ", ".join(words)


@dataclass(frozen=True)
class Config:
    always: tuple[str, ...] = ()
    extra: tuple[str, ...] = ()
    load: tuple[Choice, ...] = ()
    save: tuple[Choice, ...] = ()
    #: where the packs of plain names are, with a / at the end
    repository: str = source.REPOSITORY

    def trusts(self, origin: str) -> bool:
        """Whether a theme is the user's own or from the repository. Those from elsewhere load only
        the usual parts by themselves."""
        return (origin in (source.SNAPSHOT, source.BUILT_IN) or source.is_default(origin)
                or origin.startswith(self.repository))  # fmt: skip

    def chosen(self, action: str, name: str, origin: str, parts: Iterable[str]) -> list[str]:
        """The parts to load from a theme that has ``parts``, or to save."""
        parts = list(parts)
        rules = [r for r in getattr(self, action) if r.matches(name, origin)]
        now = set(expand(SAVED)) if action == "save" or not self.trusts(origin) else set(parts)
        for rule in rules:
            now = set(expand(rule.include)) if rule.include else now
            now -= set(expand(rule.exclude))
        return [p for p in parts if p in now]

    def matching(self, action: str, name: str, origin: str) -> list[Choice]:
        return [r for r in getattr(self, action) if r.matches(name, origin)]


def file() -> Path:
    return paths.config() / "retheme" / "config.toml"


def read() -> Config:
    """The configuration; the default one if there is no file."""
    try:
        text = file().read_text(encoding="utf-8")
    except FileNotFoundError:
        text = default()
    return parse(text)


def ensure() -> bool:
    """Write the default file if there is none. Returns whether it did."""
    if file().exists():
        return False
    write_atomic(file(), default().encode())
    return True


def parse(text: str) -> Config:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{file()}: {error}") from None
    _known(data, ("always", "extra", "reset_zoom", "repository", "load", "save"), "")
    load = _choices(data, "load")
    if not _switch(data, "reset_zoom", True):  # how 0.6 had it, before that was a part
        load += (Choice(".*", exclude=(DOLPHIN,)),)
    return Config(
        always=_texts(data, "always", ""), extra=_texts(data, "extra", ""), load=load,
        save=_choices(data, "save"), repository=_repository(data),
    )  # fmt: skip


def _repository(data: Mapping) -> str:
    value = data.get("repository", source.REPOSITORY)
    if not isinstance(value, str) or not source.is_address(value):
        raise ConfigError(f"{file()}: repository must be an address that starts with https://")
    return value.removesuffix(source.INDEX).rstrip("/") + "/"


def _switch(data: Mapping, name: str, usual: bool) -> bool:
    value = data.get(name, usual)
    if not isinstance(value, bool):
        raise ConfigError(f"{file()}: {name} must be true or false, without quotes")
    return value


def _known(data: Mapping, names: tuple[str, ...], where: str) -> None:
    for name in data:
        if name not in names:
            raise ConfigError(f"{file()}: {where}no setting called “{name}”; there are "
                              f"{', '.join(names)}")  # fmt: skip


def _texts(data: Mapping, name: str, where: str) -> tuple[str, ...]:
    value = data.get(name, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f'{file()}: {where}{name} must be a list of texts, like ["one", "two"]')
    return tuple(value)


def _choices(data: Mapping, name: str) -> tuple[Choice, ...]:
    entries = data.get(name, [])
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ConfigError(f"{file()}: {name} must be written as [[{name}]], in double brackets")
    out = []
    for number, entry in enumerate(entries, 1):
        where = f"[[{name}]] number {number}: "
        _known(entry, ("themes", "origin", "include", "exclude"), where)
        pattern, origin = entry.get("themes", ".*"), entry.get("origin")
        for key, value in (("themes", pattern), ("origin", origin or "")):
            try:
                re.compile(value)
            except (re.error, TypeError) as error:
                raise ConfigError(f"{file()}: {where}{key} = {value!r}: {error}") from None
        lists = {k: _texts(entry, k, where) for k in ("include", "exclude")}
        for part in (p for names in lists.values() for p in names if p != "all"):
            try:
                resolve(part)
            except UnknownPart as error:
                raise ConfigError(f"{file()}: {where}{error}") from None
        out.append(Choice(pattern, origin, **lists))
    return tuple(out)


def extra_paths() -> tuple[str, ...]:
    """The user's own files and folders, by portable name. Before there was a configuration,
    they were in a file of their own, one per line."""
    try:
        old = (paths.config() / "retheme/extra-paths").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        old = []
    lines = [line.strip() for line in (*read().extra, *old)]
    found = (paths.name(paths.expand(x)) for x in lines if x and not x.startswith("#"))
    return tuple(dict.fromkeys(found))


# ------------------------------------------------------------------ the default file


def keep_loading(names: list[str]) -> None:
    """Add a rule for what retheme 0.1 saved, when loading only brought back look and panels."""
    pattern = "|".join(re.escape(n).replace("\\ ", " ") for n in names)
    text = file().read_text(encoding="utf-8") if file().exists() else default()
    rule = f"""
# Written by retheme: you saved these before version 0.2, when loading one only brought back
# its look and what is on the panels and the desktop. This keeps it so. Delete the rule to have
# everything loaded.
[[load]]
themes = '{pattern}'
include = ["look", "panels", "menubar", "desktop"]
"""
    write_atomic(file(), (text.rstrip("\n") + "\n\n" + rule).encode())


def default() -> str:
    """The file's text."""
    lines = []
    for depth, name in tree():
        label = "    " * depth + name.rpartition(".")[2]
        lines.append(f"#   {label:<22} {about(name)}".rstrip())
    return _TEXT.replace("@PARTS@", "\n".join(lines)).replace("@REPOSITORY@", source.REPOSITORY)


_TEXT = r'''# retheme's configuration.
#
# Lines that start with # do nothing. A setting right after the # (#always = []) shows its
# default: take the # away and change it. What is further to the right is an example.
#
#   retheme config             checks this file and shows what its rules do to your themes
#   retheme config --default   prints this text again, for the version that is installed
#   retheme help               explains the rest


# ---- Parts -----------------------------------------------------------------------------------
#
# A theme is made of parts. Loading it changes only the parts it has. These are all of them:
#
@PARTS@
#
# Write a part with everything above it: "look.fonts.fixed". Its end is enough if no other
# part ends the same: "fixed". A group stands for all that is in it: "look.fonts", "look".
# "all" stands for everything.
#
# On the command line, parts follow the theme's name after a colon:
#
#   retheme macintosh                     the whole theme
#   retheme macintosh:look.icons          only its icons
#   retheme macintosh:look,-look.fonts    the look without the letters; - leaves something out
#   retheme macintosh:-wallpaper          everything but the wallpaper
#   retheme mine@-1:look.colors           only the colours, as they were one version ago
#   retheme mine:all                      everything, whatever the rules below say
#   retheme macintosh win95:icons mine:panels
#                                         several, one on top of the other: the last one that
#                                         has a part wins


# ---- always ----------------------------------------------------------------------------------
#
# Themes that go on top of whatever you load, in this order. Good for what should never change:
# save it as a small theme of its own first, for example with
#
#   retheme save myfonts:look.fonts
#
# Only a part you name on the command line (retheme win95:fonts) wins over these. A theme can be
# given with a version, too (mine@9c41); without one, it is always the newest.
#
# The tweaks built into retheme are good for this, too ("retheme list" shows them): with
# "notitle", maximized windows have no title bar whatever you load, and "retheme win95 title"
# makes an exception. With "kdepanel", every theme gets KDE's own panel in place of its own.
#
#     always = ["myfonts", "mine:look.pointer.size", "notitle"]

#always = []


# ---- extra -----------------------------------------------------------------------------------
#
# Files and folders in your home folder that make up the part "extra". They are saved only with
# "retheme save NAME:all" or NAME:extra, or by a rule for saving (below). This setting and the
# one above have to stay above the first [[...]].
#
#     extra = ["~/.config/starship.toml", "~/.vimrc"]

#extra = []


# ---- repository ------------------------------------------------------------------------------
#
# Where "retheme install NAME" gets themes from: an address with an index.json and packs. Like
# the settings above, it has to stay above the first [[...]].

#repository = "@REPOSITORY@"


# ---- [[load]] --------------------------------------------------------------------------------
#
# Which parts a plain "retheme NAME" loads. Without a rule: everything the theme has. Parts named
# on the command line replace these rules for that theme.
#
#   themes    which themes, as a regular expression for the whole name:
#               "mine"          only mine
#               "work-.*"       all that start with work-
#               "win95|win31"   these two
#               ".*"            all of them (the default)
#   origin    optional: only themes from there, as a regular expression, too. It is "snapshot" for
#             those you saved, else the address or file a theme was installed from ("retheme show
#             NAME" has it). In single quotes, backslashes need no doubling:
#               'snapshot'                    what you saved
#               '.+:.+'                       everything else
#               'https://example\.org/.*'     from that site
#               'file:.*'                     from files
#             "default" is short for the default themes, "imported" for those from anywhere else.
#   include   only these parts
#   exclude   not these parts
#
# Write [[load]] again for each rule. All that match are applied from top to bottom: include
# chooses parts anew, exclude takes some away from those chosen so far.
#
# Keep your wallpaper and the size of the pointer, whatever you load:
#
#     [[load]]
#     exclude = ["look.wallpaper", "look.pointer.size"]
#
# Keep your own panels and menus with the default themes:
#
#     [[load]]
#     origin = "default"
#     exclude = ["panels", "menubar"]
#
# Keep the size of icons you chose in Dolphin. (A theme's own size replaces it otherwise.)
#
#     [[load]]
#     exclude = ["look.apps.dolphin"]
#
# Leave Kate and VS Code alone:
#
#     [[load]]
#     exclude = ["look.apps.kate", "look.apps.vscode"]
#
# Themes from elsewhere load only their look, panels, menubar and desktop by themselves, as other
# parts could change your files or keys. Everything, for those from a site you trust:
#
#     [[load]]
#     origin = 'https://example\.org/.*'
#     include = ["all"]
#
# Take only colours and icons from themes that others made:
#
#     [[load]]
#     origin = "imported"
#     include = ["look.colors", "look.icons"]
#
# The two together: of my backups everything but the shortcuts, except for the newest one.
#
#     [[load]]
#     themes = "backup-.*"
#     exclude = ["shortcuts"]
#
#     [[load]]
#     themes = "backup-new"
#     include = ["all"]


# ---- [[save]] --------------------------------------------------------------------------------
#
# Which parts "retheme save NAME" keeps. Without a rule: look, panels, menubar and
# desktop. The rules are written like those for loading (origin makes no difference here).
#
# Programs you pinned (launchers) and personal settings of widgets (widgets) are left out unless
# you ask for them, so that loading a theme does not bring back old ones.
#
# Everything, for themes called backup-something:
#
#     [[save]]
#     themes = "backup-.*"
#     include = ["all"]
#
# Always without the wallpaper:
#
#     [[save]]
#     exclude = ["look.wallpaper"]
'''
