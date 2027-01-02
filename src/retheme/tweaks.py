"""Tweaks that are built into retheme: small themes to put on top of others, as in ``retheme win95 notitle``.

Most have one part with a setting or two. A panel layout has the panels, and takes from other tweaks where menus
are and whether maximized windows have a title bar, as suits it. None has files.

What a tweak is for is its first part, so naming a tweak is like naming that: the configuration's rules do not take it
away, and it wins over ``always``. What else a panel layout has only goes along, and both have a say in it.

They are like other themes in everything else. Loading one stores it, so that undo steps, saved themes and
exported files can depend on its version. Until then it is only here. A theme of the user's own with the same
name takes its place, unless it has the same content: then it is the tweak.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from retheme import layout, panels, source, store
from retheme.layers import Content, Layer
from retheme.parts import BAR, MAXIMIZED


@dataclass(frozen=True)
class Tweak:
    about: str
    parts: dict[str, Content]  # what it is for comes first

    @property
    def part(self) -> str:
        return next(iter(self.parts))


def _full_size(without: str) -> dict[str, Content]:
    return {MAXIMIZED: Content({"kwinrc": {"Windows": {"BorderlessMaximizedWindows": without}}})}


def _menus(where: str) -> dict[str, Content]:
    return {BAR: Content(personal=layout.value(where))}


def _buttons(left: str, right: str) -> dict[str, Content]:
    return {"look.titlebars.buttons": Content(
        {"kwinrc": {"org.kde.kdecoration2": {"ButtonsOnLeft": left, "ButtonsOnRight": right}}})}  # fmt: skip


#: in pairs, as each takes back what the other does
TWEAKS = {
    "notitle": Tweak("maximized windows have no title bar", _full_size("true")),
    "title": Tweak("maximized windows have a title bar", _full_size("false")),
    "topmenu": Tweak("programs' menus are at the top of the screen", _menus(layout.GLOBAL)),
    "windowmenu": Tweak("programs' menus are in their windows", _menus(layout.WINDOW)),
    "leftbuttons": Tweak("close, minimize and maximize are on the left", _buttons("XIA", "M")),
    "rightbuttons": Tweak("close, minimize and maximize are on the right", _buttons("M", "IAX")),
}  # fmt: skip


def _panels(about: str, bars: tuple[panels.Bar, ...], *others: str) -> Tweak:
    """``others``: the tweaks that suit it. It has what they have, and does not depend on them: somebody may have a theme
    of their own with the name of one."""
    more = {part: content for name in others for part, content in TWEAKS[name].parts.items()}
    return Tweak(about, {"panels": Content(panels.settings(bars)), **more})


PANELS = {
    "classicpanel": _panels("a bar at the bottom, with the titles of open windows", panels.CLASSIC, "windowmenu", "title"),
    "kdepanel": _panels("KDE's own: a floating bar at the bottom, with icons", panels.KDE, "windowmenu", "title"),
    "dockpanel": _panels("a bar with menus at the top, and a dock at the bottom", panels.DOCK, "topmenu", "notitle"),
}
ALL = TWEAKS | PANELS


def _made(name: str) -> Layer:
    v = Layer(name, deepcopy(ALL[name].parts), source.BUILT_IN, family=f"retheme-{name}")
    v.hash = v.digest()
    for content in v.parts.values():
        content.theme = str(v.ref)
    return v


def is_one(v: Layer) -> bool:
    """Whether a version is a tweak: one of retheme's, or the same saved by the user."""
    return v.name in ALL and (v.origin == source.BUILT_IN or v.hash == _made(v.name).hash)


def get(name: str) -> Layer | None:
    """The tweak of that name as it is in this retheme, stored or not. None if there is none, or if another
    theme has the name."""
    here = store.newest(name) if name in ALL else None
    if name not in ALL or (here and not is_one(here)):
        return None
    v = _made(name)
    return store.get(v.ref) or v


def every() -> list[Layer]:
    return [v for name in ALL if (v := get(name))]


def takes_titles(v: Layer) -> bool:
    """Whether a version is a tweak with which maximized windows have no title bar."""
    return is_one(v) and MAXIMIZED in v.parts and v.parts[MAXIMIZED].settings == _full_size("true")[MAXIMIZED].settings


def keep(v: Layer) -> None:
    """Store ``v``, or the tweak that it is a part of, if that is only here so far."""
    if v.origin == source.BUILT_IN and not v.folder:
        store.add(_made(v.name))
