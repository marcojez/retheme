"""Tweaks that are built into retheme: tiny themes to put on top of others, as in ``retheme win95 notitle``.

Each has one part with a setting or two, and no files. That part is all they are for, so naming a tweak is
like naming its part: the configuration's rules do not take it away, and it wins over ``always``.

They are like other themes in everything else. Loading one stores it, so that undo steps, saved themes and
exported files can depend on its version. Until then it is only here. A theme of the user's own with the same
name takes its place, unless it has the same content: then it is the tweak.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from retheme import layout, source, store
from retheme.layers import Content, Layer
from retheme.parts import BAR, MAXIMIZED


@dataclass(frozen=True)
class Tweak:
    about: str
    part: str
    content: Content


def _full_size(without: str) -> Content:
    return Content({"kwinrc": {"Windows": {"BorderlessMaximizedWindows": without}}})


def _menus(where: str) -> Content:
    return Content(personal=layout.value(where))


def _buttons(left: str, right: str) -> Content:
    return Content({"kwinrc": {"org.kde.kdecoration2": {"ButtonsOnLeft": left, "ButtonsOnRight": right}}})


NO_TITLE = "notitle"
#: in pairs, as each takes back what the other does
TWEAKS = {
    NO_TITLE: Tweak("maximized windows have no title bar", MAXIMIZED, _full_size("true")),
    "title": Tweak("maximized windows have a title bar", MAXIMIZED, _full_size("false")),
    "topmenu": Tweak("programs' menus are at the top of the screen", BAR, _menus(layout.GLOBAL)),
    "windowmenu": Tweak("programs' menus are in their windows", BAR, _menus(layout.WINDOW)),
    "leftbuttons": Tweak("close, minimize and maximize are on the left", "look.titlebars.buttons", _buttons("XIA", "M")),
    "rightbuttons": Tweak("close, minimize and maximize are on the right", "look.titlebars.buttons", _buttons("M", "IAX")),
}  # fmt: skip


def _made(name: str) -> Layer:
    t = TWEAKS[name]
    v = Layer(name, {t.part: deepcopy(t.content)}, source.BUILT_IN, family=f"retheme-{name}")
    v.hash = v.digest()
    v.parts[t.part].theme = str(v.ref)
    return v


def is_one(v: Layer) -> bool:
    """Whether a version is a tweak: one of retheme's, or the same saved by the user."""
    return v.name in TWEAKS and (v.origin == source.BUILT_IN or v.hash == _made(v.name).hash)


def get(name: str) -> Layer | None:
    """The tweak of that name as it is in this retheme, stored or not. None if there is none, or if another
    theme has the name."""
    here = store.newest(name) if name in TWEAKS else None
    if name not in TWEAKS or (here and not is_one(here)):
        return None
    v = _made(name)
    return store.get(v.ref) or v


def every() -> list[Layer]:
    return [v for name in TWEAKS if (v := get(name))]


def keep(v: Layer) -> None:
    """Store ``v``, or the tweak that it is a part of, if that is only here so far."""
    if v.origin == source.BUILT_IN and not v.folder:
        store.add(_made(v.name))
