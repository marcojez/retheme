"""The tiny themes that are built into retheme, to put on top of others."""

import json
from dataclasses import replace

import pytest

import packs
from retheme import archive, choose, cli, clock, config, layout, panels, source, state, store, switch, tweaks
from retheme.kconfig import KFile
from retheme.layers import Content, Layer
from retheme.parts import APPLETS, BAR, INTERFACE, MAXIMIZED

PANEL = """[Containments][2]
lastScreen=0
location=4
plugin=org.kde.panel

[Containments][2][Applets][3]
plugin=org.kde.plasma.icontasks
"""


@pytest.fixture
def desktop(home, complete):
    folder = home / ".config"
    folder.mkdir()
    (folder / "kwinrc").write_text("[Desktops]\nNumber=1\n")
    (folder / APPLETS).write_text(PANEL)
    return folder


def out(capsys, *args):
    capsys.readouterr()
    cli.main(list(args))
    return capsys.readouterr().out


def refused(*args):
    with pytest.raises(SystemExit) as error:
        cli.main(list(args))
    return str(error.value)


def kwin(folder, group, key):
    return KFile.read(folder / "kwinrc").get(group, key)


def full_size(folder):
    return kwin(folder, "Windows", "BorderlessMaximizedWindows")


def configure(text):
    config.file().parent.mkdir(parents=True, exist_ok=True)
    config.file().write_text(text)


def own(name, value="maybe"):
    """A theme the user saved, which has the name of a tweak."""
    settings = {"kwinrc": {"Windows": {"BorderlessMaximizedWindows": value}}}
    store.add(Layer(name, {MAXIMIZED: Content(settings)}))
    return store.newest(name)


# ------------------------------------------------------------------ loading


def test_each_pair_takes_back_what_the_other_does():
    names = list(tweaks.TWEAKS)
    for one, other in zip(names[::2], names[1::2], strict=True):
        a, b = tweaks.get(one), tweaks.get(other)
        assert list(a.parts) == list(b.parts) and len(a.parts) == 1 and a.hash != b.hash
    assert not set(tweaks.ALL) & {*cli.COMMANDS, *cli.GONE}


@pytest.mark.parametrize("name", tweaks.ALL)
def test_saving_the_same_gives_the_same_version(desktop, name):
    """So one that somebody made before these came is known to be the tweak."""
    cli.main([name])
    parts = list(tweaks.get(name).parts)
    cli.main(["save", f"mine:{','.join(parts)}"])
    assert {c.pointer for c in store.newest("mine").parts.values()} == {str(tweaks.get(name).ref)}
    state.set_loaded(dict.fromkeys(parts))
    s, _ = switch.save("again", parts)
    assert s.hash == tweaks.get(name).hash


def test_on_top_of_a_theme_and_back(desktop, capsys):
    packs.install("win95")
    cli.main(["win95"])
    before = (desktop / "kwinrc").read_text().strip()
    cli.main(["win95", "topmenu", "notitle", "leftbuttons"])
    assert full_size(desktop) == "true"
    assert kwin(desktop, "org.kde.kdecoration2", "ButtonsOnLeft").startswith("XIA")
    text = (desktop / APPLETS).read_text()
    assert layout.MENUS in text
    assert switch.current() == "win95"
    shown = json.loads(out(capsys, "status", "--json"))
    assert shown["parts"][MAXIMIZED] == str(tweaks.get("notitle").ref) and not shown["changed"]
    cli.main(["undo"])
    assert (desktop / "kwinrc").read_text().strip() == before
    assert layout.MENUS not in (desktop / APPLETS).read_text()


def test_loading_stores_it_but_looking_does_not(desktop, capsys):
    for command in (["notitle", "-n"], ["show", "notitle"], ["versions", "notitle"], ["deps", "notitle"],
                    ["diff", "notitle", "title"], ["check", "notitle"], ["list"]):  # fmt: skip
        out(capsys, *command)
    assert store.names() == []
    cli.main(["notitle"])
    assert [(v.name, v.origin) for v in store.every()] == [("notitle", source.BUILT_IN)]
    cli.main(["notitle"])
    assert len(store.versions("notitle")) == 1


def test_notitle_says_what_replaces_the_buttons(desktop, capsys):
    assert "Meta+PgUp makes one smaller again, Alt+F4 closes it" in out(capsys, "notitle")
    (desktop / "kglobalshortcutsrc").write_text("[kwin]\nWindow Maximize=Meta+Up,Meta+PgUp,Maximize\n"
                                                "Window Close=none,Alt+F4,Close\n")  # fmt: skip
    text = out(capsys, "notitle")
    assert "Meta+Up makes one smaller again" in text and "closes it" not in text
    assert "buttons" not in out(capsys, "title")


def test_always(desktop, capsys):
    configure('always = ["notitle"]\n')
    packs.install("win95")
    assert "buttons" not in out(capsys, "win95"), "said when it is asked for, not each time"
    assert full_size(desktop) == "true"
    assert store.newest("notitle")
    cli.main(["win95", "title"])
    assert full_size(desktop) == "false"
    assert "always on top: notitle" in out(capsys, "config")


def test_rules_do_not_take_away_what_was_asked_for(desktop):
    configure('[[load]]\nexclude = ["look.titlebars", "menubar"]\n')
    cli.main(["notitle"])
    assert full_size(desktop) == "true"


# ------------------------------------------------------------------ panel layouts


def widgets(folder):
    """Which there are in each panel, in order."""
    groups = KFile.read(folder / APPLETS)
    return [[groups.get(f"{g}][Applets][{n}", "plugin").rpartition(".")[2] for n in groups.get(f"{g}][General", "AppletOrder").split(";")]
            for g in groups.groups() if groups.get(g, "plugin") == layout.PANEL]  # fmt: skip


def settings(folder):
    file = KFile.read(folder / APPLETS)
    return {g: dict(file.items(g)) for g in file.groups()}


def menus(folder):
    return layout.menus(settings(folder))


@pytest.mark.parametrize("name", tweaks.PANELS)
def test_a_panel_layout_goes_with_any_theme(name):
    """It needs nothing but Plasma, and has nothing that belongs to a user or to one theme."""
    v = tweaks.get(name)
    assert list(v.parts) == ["panels", BAR, MAXIMIZED]
    text = json.dumps(v.body())
    assert not any(x in text for x in ("/", "@", "Retheme", "launchers", "hiddenItems", "global\":"))
    groups = v.parts["panels"].settings[APPLETS]
    plugins = [k["plugin"] for k in groups.values() if "plugin" in k]
    assert all(p.startswith("org.kde.") for p in plugins)
    assert layout.menus(groups) == layout.stored(v.parts[BAR].personal), "no panel is added or taken away for the menus"
    for group, keys in groups.items():
        if keys.get("plugin") in ("org.kde.plasma.kickoff", "org.kde.plasma.kicker"):
            assert groups[f"{group}][Configuration][General"]["favoritesPortedToKAstats"] == "true"


def test_a_panel_layout_on_top_of_a_theme_and_back(desktop, capsys):
    packs.install("win95")
    cli.main(["win95"])
    before = settings(desktop)
    text = out(capsys, "win95", "dockpanel")
    assert "no title bar from the next time" in text
    assert widgets(desktop) == [["windowlist", "appmenu", "panelspacer", "systemtray", "digitalclock", "showdesktop"],
                                ["kickoff", "pager", "icontasks"]]  # fmt: skip
    assert full_size(desktop) == "true" and menus(desktop) == layout.GLOBAL
    shown = json.loads(out(capsys, "status", "--json"))
    assert switch.current() == "win95" and not shown["changed"]
    assert {shown["parts"][p] for p in ("panels", BAR, MAXIMIZED)} == {str(tweaks.get("dockpanel").ref)}
    assert "no title bar" not in out(capsys, "win95", "kdepanel")
    assert full_size(desktop) == "false" and menus(desktop) == layout.WINDOW and len(widgets(desktop)) == 1
    cli.main(["undo"])
    cli.main(["undo"])
    assert settings(desktop) == before


def test_tweaks_on_top_of_a_panel_layout(desktop, capsys):
    text = out(capsys, "dockpanel", "title", "windowmenu")
    assert full_size(desktop) == "false" and menus(desktop) == layout.WINDOW and "no title bar" not in text
    assert "appmenu" not in widgets(desktop)[0] and len(widgets(desktop)) == 2, "the bar at the top has more in it"


def test_pinned_programs_move_to_a_panel_layout(desktop):
    (desktop / APPLETS).write_text(PANEL + "\n[Containments][2][Applets][3][Configuration][General]\nlaunchers=applications:a.desktop\n")
    for name in tweaks.PANELS:
        cli.main([name])
        assert (desktop / APPLETS).read_text().count("launchers=applications:a.desktop") == 1


def test_what_goes_along_with_a_panel_layout_gives_way(desktop):
    """Its panels were asked for, but nobody said anything about title bars and menus."""
    configure('always = ["notitle"]\n\n[[load]]\nexclude = ["panels", "menubar"]\n')
    cli.main(["kdepanel"])
    assert widgets(desktop)[0][0] == "kickoff", "asked for, so the rule does not count"
    assert full_size(desktop) == "true" and state.loaded()[MAXIMIZED].startswith("notitle@")
    assert BAR not in state.loaded()
    cli.main(["kdepanel", "title"])
    assert full_size(desktop) == "false"
    cli.main(["kdepanel:all"])
    assert full_size(desktop) == "false" and BAR in state.loaded()


def test_a_panel_layout_with_every_theme(desktop):
    configure('always = ["kdepanel"]\n')
    packs.install("win95")
    cli.main(["win95", "notitle"])
    assert widgets(desktop)[0][0] == "kickoff" and full_size(desktop) == "true"
    cli.main(["win95", "classicpanel"])
    assert widgets(desktop)[0][0] == "kicker"


@pytest.fixture
def clocks(desktop, monkeypatch):
    """The size of the clock in points, which here are as many as the letters have elsewhere."""
    monkeypatch.setattr(clock, "densities", lambda: (96.0,))
    for name, points in (("small", 9), ("large", 12)):
        store.add(Layer(name, {INTERFACE: Content({"kdeglobals": {"General": {"font": f"Noto Sans,{points},-1,5,400"}}})}))
    group = next(g for g, k in panels.settings(panels.CLASSIC)[APPLETS].items() if clock.PIXELS in k)
    return lambda: clock_of(desktop, group)


def clock_of(folder, group):
    return KFile.read(folder / APPLETS).get(group, clock.SIZE)


def test_the_clock_is_as_large_as_the_text(clocks, capsys):
    cli.main(["classicpanel"])
    assert clocks() == "10", "Plasma's usual font"
    cli.main(["large", "classicpanel"])
    assert clocks() == "12"
    assert not json.loads(out(capsys, "status", "--json"))["changed"]
    cli.main(["undo"])
    assert clocks() == "10"


def test_the_clock_follows_another_font(clocks, desktop):
    """Loading one theme after the other ends the same as both at once."""
    cli.main(["classicpanel"])
    cli.main(["large"])
    after = (desktop / APPLETS).read_text()
    assert clocks() == "12"
    cli.main(["undo"])
    assert clocks() == "10"
    cli.main(["classicpanel", "large"])
    assert (desktop / APPLETS).read_text() == after
    file = KFile.read(desktop / APPLETS)
    group = next(g for g in file.groups() if file.get(g, clock.PIXELS))
    file.set(group, clock.SIZE, "20")  # in the clock's own settings
    (desktop / APPLETS).write_text(file.text())
    cli.main(["small"])
    assert clocks() == "20"


# ------------------------------------------------------------------ among the others


def test_they_are_listed_apart(desktop, capsys):
    packs.install("win95")
    own("mine")
    text = out(capsys, "list")
    lines = text.splitlines()
    at = next(i for i, x in enumerate(lines) if x.startswith("  Tweaks"))
    assert "on top of a full theme" in lines[at] and lines[at - 1] == "Built into retheme"
    assert [x.split()[0] for x in lines[at + 1 : at + 1 + len(tweaks.TWEAKS)]] == list(tweaks.TWEAKS)
    assert max(i for i, x in enumerate(lines) if x.strip() and x.split()[0] in ("win95", "mine")) < at
    below = at + 1 + len(tweaks.TWEAKS)
    assert not lines[below] and lines[below + 1].startswith("  Panel layouts: ")
    assert [x.split()[0] for x in lines[below + 2 : below + 2 + len(tweaks.PANELS)]] == list(tweaks.PANELS)
    data = {x["name"]: x for x in json.loads(out(capsys, "list", "--json"))}
    assert data["notitle"]["tweak"] and data["kdepanel"]["tweak"] and not data["win95"]["tweak"]
    assert data["kdepanel"]["category"] == "Panel layouts"
    first = out(capsys, "show", "notitle").splitlines()[0]
    assert "built into retheme" in first and "a tweak" in first
    assert "a panel layout" in out(capsys, "show", "kdepanel").splitlines()[0]


def test_they_are_not_themes_to_start_with(desktop, capsys):
    cli.main(["notitle"])
    text = out(capsys, "list")
    assert "There are no themes here yet" in text and "\n +  notitle " in text


def test_they_cannot_be_changed_removed_or_installed(desktop):
    for _ in range(2):  # before it is stored, and after
        assert "built into retheme" in refused("save", "notitle:look.titlebars")
        assert "cannot be removed" in refused("remove", "notitle")
        assert "nothing to install" in refused("install", "notitle@1234")
        assert "update --app" in refused("update", "notitle")
        assert "was installed" in refused("bake", "notitle")
        cli.main(["notitle"])


def test_ones_own_theme_of_that_name_wins(desktop, capsys):
    mine = own("notitle")
    assert choose.find("notitle").hash == mine.hash and tweaks.get("notitle") is None
    text = out(capsys, "list")
    assert text.index(" notitle ") < text.index("Tweaks") and text.count(" notitle ") == 1
    cli.main(["notitle"])
    assert full_size(desktop) == "maybe"
    cli.main(["save", "notitle:look.titlebars.maximized"])
    cli.main(["title"])
    cli.main(["remove", "notitle", "--force"])
    cli.main(["notitle"])
    assert full_size(desktop) == "true"


def test_the_same_one_saved_before_is_the_tweak(desktop, capsys):
    mine = own("notitle", "true")
    assert tweaks.get("notitle").hash == mine.hash
    text = out(capsys, "list")
    assert text.index("Saved by you") < text.index("Tweaks") < text.index(" notitle ") < text.index("Built into")
    cli.main(["notitle"])
    assert len(store.versions("notitle")) == 1
    cli.main(["undo"])
    cli.main(["remove", "notitle", "--force"])
    assert tweaks.get("notitle").origin == source.BUILT_IN


# ------------------------------------------------------------------ exported


def test_a_saved_theme_takes_it_along(desktop, tmp_path, home):
    cli.main(["notitle"])
    cli.main(["save", "mine:look.titlebars.maximized"])
    assert store.newest("mine").parts[MAXIMIZED].pointer
    cli.main(["export", "mine", "--file", str(tmp_path / "mine.retheme")])
    store.remove([v.ref for v in store.every()])
    archive.restore(tmp_path / "mine.retheme")
    assert {v.name: v.origin for v in store.every()} == {"mine": "file:mine.retheme", "notitle": source.BUILT_IN}
    assert not store.follow(store.newest("mine"))[1]


def test_a_saved_theme_takes_a_panel_layout_along(desktop, tmp_path):
    cli.main(["dockpanel"])
    cli.main(["save", "mine:panels,menubar"])
    cli.main(["export", "mine", "--file", str(tmp_path / "mine.retheme")])
    store.remove([v.ref for v in store.every()])
    archive.restore(tmp_path / "mine.retheme")
    assert {v.name: v.origin for v in store.every()} == {"mine": "file:mine.retheme", "dockpanel": source.BUILT_IN}


def test_one_can_be_exported_by_itself(desktop, tmp_path):
    cli.main(["export", "notitle", "--file", str(tmp_path / "x.retheme")])
    archive.restore(tmp_path / "x.retheme")
    assert [v.origin for v in store.every()] == [source.BUILT_IN]


def test_a_pack_cannot_take_the_name(desktop, tmp_path):
    """Whatever it says of itself: ``always`` may have the tweak, and trusts it."""
    false = replace(own("notitle"), origin=source.BUILT_IN, family=tweaks.get("title").family.replace("title", "notitle"))
    archive.export([false], tmp_path / "alone.retheme")
    user = Layer("other", {MAXIMIZED: Content(pointer=str(false.ref))})
    store.add(user)
    archive.export([store.newest("other")], tmp_path / "along.retheme")
    store.remove([v.ref for v in store.every()])
    with pytest.raises(archive.ArchiveError, match="another theme called notitle"):
        archive.restore(tmp_path / "alone.retheme")
    archive.restore(tmp_path / "along.retheme")
    assert set(store.names()) == {"other", "notitle-for-other"}
    assert tweaks.get("notitle").origin == source.BUILT_IN
