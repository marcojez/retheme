"""Title bars of maximized windows: a part of its own, also in themes from before it was one. And GTK's module
for menus at the top, which must not be taken away from programs."""

import itertools

import pytest

from retheme import archive, cli, gtk, layout, live, maximized, paths, store, switch
from retheme.kconfig import KFile
from retheme.layers import Content, Layer
from retheme.parts import MAXIMIZED, SAVED, expand

AT = (maximized.GROUP, maximized.KEY)
STYLE = "look.titlebars.style"


def titles(value):
    return Content({"kwinrc": {"Windows": {maximized.KEY: value}}} if value else {})


@pytest.fixture
def desktop(home, complete):
    folder = home / ".config"
    folder.mkdir()
    (folder / "kwinrc").write_text(f"[Windows]\nFocusPolicy=FocusFollowsMouse\n{maximized.KEY}=true\n")
    store.add(Layer("shown", {MAXIMIZED: titles("false")}))
    store.add(Layer("older", {STYLE: Content({"kwinrc": {"org.kde.kdecoration2": {"theme": "x"}}})}))
    return folder


def now(desktop):
    return KFile.read(desktop / "kwinrc").get(*AT)


def test_a_theme_says_it_and_undo_brings_the_users_back(desktop):
    assert MAXIMIZED in expand(SAVED)
    cli.main(["shown"])
    assert now(desktop) == "false" and KFile.read(desktop / "kwinrc").get("Windows", "FocusPolicy")
    cli.main(["undo"])
    assert now(desktop) == "true"


@pytest.mark.parametrize("names", ["older", "shown:-look.titlebars.maximized"])
def test_it_stays_if_nothing_is_said_about_it(desktop, names):
    try:
        cli.main([names])
    except SystemExit:
        assert names != "older", "nothing is left of the other one"
    assert now(desktop) == "true"


def test_a_saved_theme_brings_it_back(desktop, tmp_path, capsys):
    cli.main(["save", "mine:look.titlebars"])
    cli.main(["shown"])
    cli.main(["mine"])
    assert now(desktop) == "true"
    cli.main(["show", "mine"])
    assert "without one" in capsys.readouterr().out
    cli.main(["export", "mine", str(tmp_path / "mine.retheme")])
    with archive.opened(tmp_path / "mine.retheme") as pack:
        assert pack.about["format"] == archive.TITLED and MAXIMIZED in pack.main[0].parts


OTHER = maximized.BEFORE
MORE = {"Windows": {"BorderSnapZone": "5"}, "Tiling": {"padding": "4"}}


def test_what_is_stored_stays_what_it_was():
    """For everything that older versions could have stored: so no theme gets another hash."""
    olds = [None, {}, {"from": "a@1"}, {"settings": {"kwinrc": MORE}},
            {"settings": {"kwinrc": {"Windows": {maximized.KEY: "true"}}}},
            {"settings": {"kwinrc": MORE | {"Windows": {maximized.KEY: "false", "x": "y"}}}, "uses": ["b@2"]}]  # fmt: skip
    for old, style in itertools.product(olds, [None, {}, {"from": "a@1"}]):
        before = {p: c for p, c in ((OTHER, old), (STYLE, style)) if c is not None}
        parts = maximized.apart(before)
        assert maximized.together(parts) == before
        assert (MAXIMIZED in parts) == (bool(old) and old != {"settings": {"kwinrc": MORE}})
        for own in ({}, {"from": "a@1"}, {"from": "c@3"}, titles("true").stored(), titles("false").stored()):
            whole = {p: c for p, c in parts.items() if p != MAXIMIZED} | {MAXIMIZED: own}
            assert maximized.apart(maximized.together(whole)) == whole


def test_all_of_windows_saved_before(desktop):
    old = Layer.parse('{"format": 2, "name": "all", "origin": "snapshot", "title": "", "date": "", "parts": '
                      '{"windows.other": {"settings": {"kwinrc": {"Windows": {"BorderlessMaximizedWindows": "true"}}}}}}')  # fmt: skip
    v, _ = store.add(old), cli.main(["shown"])
    assert v is not None and MAXIMIZED not in store.newest("all").body()["parts"]
    cli.main(["all:all"])
    assert now(desktop) == "true"
    for origin, there in (("all", True), ("older", False)):  # a theme that takes it from another one
        ref = str(store.newest(origin).ref)
        layer = Layer("points", {OTHER: Content(pointer=ref), MAXIMIZED: Content(pointer=ref)})
        found, trouble = store.follow(layer)
        assert (MAXIMIZED in found.parts) == there
        assert not [t for t in trouble if t.part == MAXIMIZED]


# ------------------------------------------------------------------ GTK


@pytest.mark.parametrize("before", ["a:b:appmenu-gtk-module", "a:b", None])
def test_programs_keep_the_module_for_menus(desktop, monkeypatch, before):
    """Plasma takes it out of the list when it stops; a program that lost it would crash later."""
    file = desktop / gtk.FILE
    file.parent.mkdir()
    file.write_text("[Settings]\ngtk-theme-name=Breeze\n" + (f"gtk-modules={before}\n" if before else ""))
    there = bool(before) and gtk.MODULE in before

    def stop():
        content = KFile.read(file)
        content.set(*gtk.AT, "a:b")
        content.write(file)
        return True

    monkeypatch.setattr(live, "running", lambda service: service == live.PLASMA[0])
    for name, act in {"stop_plasma": stop, "start_plasma": lambda managed: None, "write_layout": lambda **k: None,
                      "wallpapers": list, "panels": lambda: 0, "screens": list}.items():  # fmt: skip
        monkeypatch.setattr(live, name, act)
    switch.load(Layer("top", {"menubar": Content(personal=layout.value(layout.GLOBAL))}), force=True)
    assert KFile.read(file).get(*gtk.AT) == ("a:b:appmenu-gtk-module" if there else "a:b")
    assert KFile.read(file).get("Settings", "gtk-theme-name") == "Breeze" and paths.state()
