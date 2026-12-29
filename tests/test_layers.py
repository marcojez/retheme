"""Themes on top of each other, and what stays the user's own."""

import json
import sqlite3

import pytest

from retheme import (
    assets, choose, cli, config, favourites, install, live, paths, personal, switch,
)  # fmt: skip
from retheme.kconfig import KFile
from retheme.layers import Content, Layer, capture, plan
from retheme.parts import APPLETS, PARTS, PERSONAL, UnknownPart, part_of, phrase, resolve, summary, within
from retheme.theme import themes

LAYOUT = """\
[Containments][1]
lastScreen=0
plugin=org.kde.plasma.folder

[Containments][2]
lastScreen=0
plugin=org.kde.panel

[Containments][2][Applets][3]
plugin=org.kde.plasma.icontasks

[Containments][2][Applets][3][Configuration][General]
groupingStrategy=0
launchers=applications:one.desktop,applications:two.desktop

[Containments][2][Applets][4]
plugin=org.kde.plasma.systemtray

[Containments][2][Applets][4][General]
extraItems=org.kde.plasma.battery
hiddenItems=org.kde.plasma.clipboard

[Containments][2][General]
AppletOrder=3;4
"""
TWO_SCREENS = """\
[Containments][20]
lastScreen=0
plugin=org.kde.panel

[Containments][20][Applets][21]
plugin=org.kde.plasma.taskmanager

[Containments][30]
lastScreen=1
plugin=org.kde.panel

[Containments][30][Applets][31]
plugin=org.kde.plasma.icontasks

[Containments][30][Applets][31][Configuration][General]
launchers=applications:theirs.desktop
"""
NO_TASKBAR = "[Containments][7]\nlastScreen=0\nplugin=org.kde.panel\n"


@pytest.fixture
def desktop(home, monkeypatch):
    folder = home / ".config"
    folder.mkdir()
    (folder / APPLETS).write_text(LAYOUT)
    (folder / "kdeglobals").write_text("[General]\nColorScheme=Mine\nfont=Mine,10\n\n"
                                       "[Icons]\nTheme=mine\n")  # fmt: skip
    (folder / "kwinrc").write_text("[Windows]\nFocusPolicy=ClickToFocus\n")
    monkeypatch.setattr(assets, "missing", lambda s, fonts=True: [])
    return folder


def theme(name, **parts):
    """A saved theme with settings for some parts: colors={"ColorScheme": "x"}."""
    where = {"colors": ("look.colors", "General"), "icons": ("look.icons", "Icons"),
             "font": ("look.fonts.interface", "General")}  # fmt: skip
    layer = Layer(name, {where[k][0]: Content({"kdeglobals": {where[k][1]: v}})
                         for k, v in parts.items()})  # fmt: skip
    layer.save(paths.snapshots() / name)
    return layer


def globals_(desktop):
    f = KFile.read(desktop / "kdeglobals")
    return f.get("General", "ColorScheme"), f.get("Icons", "Theme"), f.get("General", "font")


def pins(desktop):
    return {g: f.get(g, "launchers") for f in [KFile.read(desktop / APPLETS)] for g in f.groups()
            if f.get(g, "launchers")}  # fmt: skip


@pytest.fixture
def three(desktop):
    theme("a", colors={"ColorScheme": "A"}, icons={"Theme": "a"})
    theme("b", icons={"Theme": "b"}, font={"font": "B,10"})
    theme("c", colors={"ColorScheme": "C"}, icons={"Theme": "c"}, font={"font": "C,10"})
    return desktop


# ------------------------------------------------------------------ stacking


def test_the_last_theme_with_a_part_wins(three):
    cli.main(["a", "b"])
    assert globals_(three) == ("A", "b", "B,10")
    assert switch.loaded() == {"look.colors": "a", "look.icons": "b", "look.fonts.interface": "b"}
    cli.main(["undo"])
    assert globals_(three) == ("Mine", "mine", "Mine,10") and switch.loaded() == {}


def test_a_part_a_theme_lacks_stays(three):
    cli.main(["b"])
    assert globals_(three) == ("Mine", "b", "B,10")


@pytest.mark.parametrize("names", [["a", "b"], ["b", "a"], ["c", "b", "a:colors"],
                                   ["a", "c:look,-icons", "b:icons"]])  # fmt: skip
def test_together_is_the_same_as_one_after_another(three, names):
    before = {p.name: p.read_text() for p in three.iterdir() if p.is_file()}
    cli.main(names)
    together, came = globals_(three), switch.loaded()
    assert len(switch.undo_entries()) == 1
    cli.main(["undo"])
    assert {p.name: p.read_text() for p in three.iterdir() if p.is_file()} == before
    for name in names:
        cli.main([name])
    assert (globals_(three), switch.loaded()) == (together, came)


def test_leftovers_of_a_part_go(three):
    f = KFile.read(three / "kdeglobals")
    f.set("General", "AccentColor", "1,2,3")
    f.set("General", "Unrelated", "x")
    f.write(three / "kdeglobals")
    cli.main(["a"])
    f = KFile.read(three / "kdeglobals")
    assert f.get("General", "AccentColor") is None and f.get("General", "Unrelated") == "x"


def test_always_goes_on_top_but_below_what_is_named(three):
    config.file().parent.mkdir()
    config.file().write_text('always = ["b"]\n')
    cli.main(["a"])
    assert globals_(three) == ("A", "b", "B,10")
    cli.main(["a", "c:icons"])
    assert globals_(three) == ("A", "c", "B,10")
    with pytest.raises(SystemExit, match="is in “always”"):
        cli.main(["delete", "b"])
    config.file().write_text('always = ["gone"]\n')
    with pytest.raises(SystemExit, match="always: no theme called gone"):
        cli.main(["a"])


def test_dry_run_names_what_wins_and_what_is_left_out(three, capsys):
    config.file().parent.mkdir()
    config.file().write_text('[[load]]\nthemes = "c"\nexclude = ["fonts"]\n')
    cli.main(["-n", "a", "c"])
    out = capsys.readouterr().out
    assert "a: nothing, others are on top of it" in out
    assert "c: look.colors, look.icons" in out and "left out: look.fonts.interface" in out
    assert globals_(three)[0] == "Mine"


# ------------------------------------------------------------------ names of parts


def test_short_names():
    assert resolve("icons") == "look.icons" and resolve("look") == "look"
    assert resolve("apps") == "apps" and resolve("titlebars.style") == "look.titlebars.style"
    with pytest.raises(UnknownPart, match="could be look.apps.konsole or apps.konsole"):
        resolve("konsole")
    with pytest.raises(UnknownPart, match="no part called"):
        resolve("ico")


def test_choosing():
    have = ["look.colors", "look.fonts.fixed", "look.fonts.titles", "panels"]
    assert choose.pick("look,-look.fonts", have) == ["look.colors"]
    assert choose.pick("-panels", have) == have[:3]
    assert choose.pick("fonts,-titles,all", have) == [have[0], have[1], "panels"]
    for bad, why in (("", "no part is named"), ("icons", "has no icons"), ("x", "no part called")):
        with pytest.raises(choose.ChoiceError, match=why):
            choose.pick(bad, have)


def test_a_summary_names_whole_groups():
    look = [p for p in PARTS if within(p, "look")]
    assert summary(look) == ["look"]
    assert phrase([p for p in look if p != "look.fonts.fixed"]) == "look without fonts.fixed"
    assert phrase(["look.icons", "panels", "launchers.taskbar", "launchers.menu"]) == (
        "look.icons, panels, launchers")  # fmt: skip
    assert summary(["panels", "look.pointer.size", "look.pointer.theme"]) == ["look.pointer", "panels"]


def test_defaults_belong_to_the_part_they_are_the_default_for():
    assert part_of("kdedefaults/kwinrc", "org.kde.kdecoration2", "theme") == "look.titlebars.style"
    assert part_of("kdedefaults/kwinrc", "TabBox", "LayoutName") == "look.colors"
    assert part_of("kwinrc", "TabBox", "LayoutName") == "windows.switcher"
    for part in PARTS.values():
        assert part.about and (part.rules or part.trees or part.where), part.name


# ------------------------------------------------------------------ launchers and personal settings


def test_a_saved_layout_has_no_launchers(desktop):
    cli.main(["save", "mine"])
    text = (paths.snapshots() / "mine/theme.json").read_text()
    assert "one.desktop" not in text and "clipboard" not in text and "groupingStrategy" in text
    cli.main(["save", "work:launchers"])
    assert list(Layer.load(paths.snapshots() / "work").parts) == ["launchers.taskbar"]


def test_pinned_programs_stay_when_another_layout_comes(desktop):
    (desktop / APPLETS).write_text(TWO_SCREENS)
    cli.main(["save", "two:panels"])
    (desktop / APPLETS).write_text(LAYOUT)
    cli.main(["two"])
    mine = "applications:one.desktop,applications:two.desktop"
    assert pins(desktop) == {
        "Containments][20][Applets][21][Configuration][General": mine,
        "Containments][30][Applets][31][Configuration][General": mine,
    }
    # something pinned since then stays, too
    f = KFile.read(desktop / APPLETS)
    f.set("Containments][20][Applets][21][Configuration][General", "launchers", "applications:new.desktop")
    f.write(desktop / APPLETS)
    cli.main(["undo"])
    assert list(pins(desktop).values()) == ["applications:new.desktop"]
    tray = KFile.read(desktop / APPLETS).items("Containments][2][Applets][4][General")
    assert tray == {"extraItems": "org.kde.plasma.battery", "hiddenItems": "org.kde.plasma.clipboard"}


def test_launchers_come_back_after_a_layout_without_a_taskbar(desktop):
    cli.main(["save", "mine"])
    (desktop / APPLETS).write_text(NO_TASKBAR)
    cli.main(["save", "bare"])
    (desktop / APPLETS).write_text(LAYOUT)
    cli.main(["bare"])
    assert pins(desktop) == {}
    cli.main(["mine"])
    assert list(pins(desktop).values()) == ["applications:one.desktop,applications:two.desktop"]
    assert KFile.read(desktop / APPLETS).groups()[-1] == "Containments][2][General"


def test_a_taskbar_without_the_setting_keeps_plasmas_own_programs(desktop):
    (desktop / APPLETS).write_text(LAYOUT.replace("launchers=", "#launchers="))
    _, values = personal.split({g: f.items(g) for f in [KFile.read(desktop / APPLETS)]
                                for g in f.groups()})  # fmt: skip
    assert values["launchers.taskbar"] == {"tasks 0 0": {}}


def test_a_set_of_launchers(desktop):
    cli.main(["save", "home:launchers"])
    (desktop / APPLETS).write_text(LAYOUT.replace("one.desktop", "work.desktop"))
    cli.main(["home"])
    assert "one.desktop" in next(iter(pins(desktop).values()))
    cli.main(["undo"])
    assert "work.desktop" in next(iter(pins(desktop).values()))
    assert KFile.read(desktop / APPLETS).get("Containments][2][Applets][3][Configuration][General",
                                             "groupingStrategy") == "0"  # fmt: skip


# ------------------------------------------------------------------ what retheme 0.1 saved


def old_snapshot(folder, name, **over):
    data = {
        "format": 1, "name": name, "kind": "snapshot", "title": name, "complete": True,
        "package": "org.kde.breeze.desktop", "wallpapers": [], "files": {"apps": {}},
        "parts": {
            "look": {"kdeglobals": {"General": {"ColorScheme": "Old", "font": "Old,10"},
                                    "WM": {"activeFont": "Old,10", "activeBackground": "1,1,1"}},
                     "kwinrc": {"org.kde.kdecoration2": {"theme": "x", "ShowToolTips": "false"}}},
            "panels": {APPLETS: {g: dict(KFile(LAYOUT).items(g)) for g in KFile(LAYOUT).groups()}},
            "windows": {"kwinrc": {"Windows": {"FocusPolicy": "FocusUnderMouse"}}},
            "shortcuts": {}, "apps": {},
        },
    } | over  # fmt: skip
    (folder / name).mkdir(parents=True)
    (folder / name / "snapshot.json").write_text(json.dumps(data))


def test_an_old_snapshot_is_a_theme(desktop, capsys):
    old_snapshot(paths.snapshots(), "old")
    s = choose.find("old")
    assert s.origin == "snapshot" and s.parts["look.colors"].package == "org.kde.breeze.desktop"
    assert s.parts["look.fonts.titles"].settings == {"kdeglobals": {"WM": {"activeFont": "Old,10"}}}
    assert "look.icons" in s.parts, "it had none, and that is known"
    assert s.parts["windows.other"].settings == {
        "kwinrc": {"org.kde.kdecoration2": {"ShowToolTips": "false"}}}  # fmt: skip
    assert personal.programs(s.parts["launchers.taskbar"].personal)[0] == "applications:one.desktop"
    (desktop / APPLETS).write_text(LAYOUT.replace("one.desktop", "new.desktop"))
    cli.main(["old"])
    assert globals_(desktop) == ("Old", None, "Old,10")
    assert KFile.read(desktop / "kwinrc").get("Windows", "FocusPolicy") == "ClickToFocus"
    assert "new.desktop" in next(iter(pins(desktop).values()))
    assert 'themes = \'old\'\ninclude = ["look", "panels"]' in config.file().read_text()
    cli.main(["old:windows"])
    assert KFile.read(desktop / "kwinrc").get("Windows", "FocusPolicy") == "FocusUnderMouse"


def test_an_old_look_alone_leaves_the_rest(desktop):
    old_snapshot(paths.snapshots(), "old", parts={"look": {}})
    parts = choose.find("old").parts
    assert parts and all(within(p, "look") for p in parts)


def test_an_old_undo_step_works(desktop):
    old_snapshot(paths.state() / "undo", "00000000000000000001")
    (paths.state() / "current").write_text("win95\n")
    assert switch.current() == "win95"
    cli.main(["undo"])
    assert globals_(desktop)[0] == "Old" and switch.undo_entries() == []


def test_themes_installed_by_an_old_version(desktop, quick_wallpapers):
    t = themes()["win95"]
    install.install(t)
    new = choose.find("win95")
    file = paths.installed() / "win95/theme.json"
    settings = {}
    for content in new.parts.values():
        for f, groups in content.settings.items():
            for g, keys in groups.items():
                settings.setdefault(f, {}).setdefault(g, {}).update(keys)
    file.with_name("snapshot.json").write_text(json.dumps({
        "format": 1, "name": "win95", "kind": "theme", "title": t.name, "complete": False,
        "package": t.package, "parts": {"look": settings}, "files": {},
        "wallpapers": [vars(w) for w in new.wallpapers]}))  # fmt: skip
    file.unlink()
    old = choose.find("win95")
    assert old.origin == "builtin" and list(old.parts) == list(new.parts)
    assert plan(old)[0] == plan(new)[0]
    install.install(t)
    assert file.exists() and not file.with_name("snapshot.json").exists()


def test_saving_and_loading_changes_nothing(desktop):
    s = capture("x", PARTS)
    assert all(p in s.parts for p in PERSONAL)
    assert plan(s)[0] == [] and plan(Layer.parse(s.dump()))[0] == []


# ------------------------------------------------------------------ the menu's favourites


@pytest.fixture
def menu(desktop, home, monkeypatch):
    """KDE's database of favourites, and a stand-in for the service that changes it."""
    file = home / ".local/share/kactivitymanagerd/resources/database"
    file.parent.mkdir(parents=True)
    base = sqlite3.connect(file)
    base.execute("CREATE TABLE ResourceLink (usedActivity TEXT, initiatingAgent TEXT, "
                 "targettedResource TEXT)")  # fmt: skip

    def link(agent, resource, activity, wanted):
        base.execute(*(("INSERT INTO ResourceLink VALUES (?, ?, ?)", (activity, agent, resource))
                       if wanted else ("DELETE FROM ResourceLink WHERE usedActivity = ? AND "
                                       "initiatingAgent = ? AND targettedResource = ?",
                                       (activity, agent, resource))))  # fmt: skip
        base.commit()

    for name in ("applications:b.desktop", "preferred://browser", "applications:a.desktop"):
        link(favourites.AGENT, name, ":global", True)
    link("somebody.else", "applications:x.desktop", ":global", True)
    (desktop / favourites.ORDER).write_text(
        "[Favorites-org.kde.plasma.kickoff.favorites.instance-3-global]\n"
        "ordering=a.desktop,gone.desktop,preferred://browser\n")  # fmt: skip
    monkeypatch.setattr(live, "link_favourite", link)
    yield desktop
    base.close()


def test_the_menus_favourites_are_a_part(menu):
    mine = ["a.desktop", "preferred://browser", "b.desktop"]
    assert favourites.read() == mine
    cli.main(["save", "home:launchers.menu"])
    favourites.write(["c.desktop", "a.desktop"])
    assert favourites.read() == ["c.desktop", "a.desktop"]
    cli.main(["save", "plain"])
    cli.main(["plain"])
    assert favourites.read() == ["c.desktop", "a.desktop"], "a theme without them leaves them alone"
    cli.main(["home"])
    assert favourites.read() == mine
    cli.main(["undo"])
    assert favourites.read() == ["c.desktop", "a.desktop"]


def test_without_a_database_there_are_no_favourites_to_save(desktop):
    cli.main(["save", "x:all"])
    assert "launchers.menu" not in Layer.load(paths.snapshots() / "x").parts
