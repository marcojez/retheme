"""Desktops, panels and menus, which share Plasma's layout file."""

import xml.etree.ElementTree as ET

import pytest

from retheme import cli, install, layout, paths, store, switch
from retheme.build import panels, start
from retheme.kconfig import KFile
from retheme.layers import Content, Layer
from retheme.parts import APPLETS
from retheme.theme import themes

THEMES = list(themes().values())
each = pytest.mark.parametrize("t", THEMES, ids=lambda t: t.id)

MINE = """\
[ActionPlugins][0]
RightButton;NoModifier=org.kde.contextmenu

[Containments][1]
lastScreen=0
plugin=org.kde.plasma.folder

[Containments][1][Applets][9]
plugin=org.kde.plasma.notes

[Containments][1][General]
positions={"1920x1080":[]}

[Containments][2]
lastScreen=0
location=4
plugin=org.kde.panel

[Containments][2][Applets][3]
plugin=org.kde.plasma.kickoff

[Containments][2][Applets][3][Shortcuts]
global=Alt+F2

[Containments][2][Applets][4]
plugin=org.kde.plasma.icontasks

[Containments][2][Applets][4][Configuration][General]
launchers=applications:one.desktop

[Containments][2][General]
AppletOrder=3;4

[Containments][5]
lastScreen=0
location=3
plugin=org.kde.panel

[Containments][5][Applets][6]
plugin=org.kde.plasma.windowlist

[Containments][5][Applets][7]
plugin=org.kde.plasma.appmenu

[Containments][5][Applets][8]
plugin=org.kde.plasma.panelspacer

[Containments][5][General]
AppletOrder=6;7;8
"""
SIZES = """\
[PlasmaViews][Panel 2]
floating=1

[PlasmaViews][Panel 2][Defaults]
thickness=50

[PlasmaViews][Panel 5][Defaults]
thickness=26

[Updates]
performed=a.js,b.js
"""


@pytest.fixture
def desktop(home, complete, quick_wallpapers):
    folder = home / ".config"
    folder.mkdir()
    (folder / APPLETS).write_text(MINE)
    (folder / layout.VIEWS).write_text(SIZES)
    return folder


def groups(text):
    content = KFile(text)
    return {g: dict(content.items(g)) for g in content.groups()}


def now():
    return groups((paths.config() / APPLETS).read_text())


def same(folder):
    return now() == groups(MINE) and groups((folder / layout.VIEWS).read_text()) == groups(SIZES)


def plugins(where, top):
    order = where[f"{top}][General"]["AppletOrder"].split(";")
    return [where[f"{top}][Applets][{n}"]["plugin"].rpartition(".")[2] for n in order]


# ------------------------------------------------------------------ built-in themes


def test_a_theme_brings_its_panels_and_leaves_the_desktop(desktop):
    install.install(themes()["win95"])
    cli.main(["win95"])
    have = now()
    assert layout.panels(have) == ["Containments][701"]
    assert plugins(have, "Containments][701") == [
        "kicker", "taskmanager", "systemtray", "digitalclock"]  # fmt: skip
    mine = {g: k for g, k in groups(MINE).items() if g.startswith(("Action", "Containments][1"))}
    assert {g: have[g] for g in mine} == mine, "the desktop is the user's"
    # so are the pinned programs, and the menu's key
    tasks = have["Containments][701][Applets][703][Configuration][General"]
    assert tasks == {"groupingStrategy": "0", "launchers": "applications:one.desktop"}
    assert have["Containments][701][Applets][702][Shortcuts"] == {"global": "Alt+F2"}
    sizes = groups((desktop / layout.VIEWS).read_text())
    assert sizes["Updates"] == {"performed": "a.js,b.js"}, "Plasma's own notes"
    assert set(sizes) == {"Updates", "PlasmaViews][Panel 701", "PlasmaViews][Panel 701][Defaults"}
    assert switch.changed(store.newest("win95")) == {}
    cli.main(["undo"])
    assert same(desktop)


def test_nothing_is_left_of_the_theme_before(desktop):
    for name in ("macintosh", "cde_grass", "win95"):
        install.install(themes()[name])
    cli.main(["win95"])
    clean = now()
    cli.main(["macintosh"])
    assert layout.menus(now()) == layout.GLOBAL
    cli.main(["cde_grass"])
    cli.main(["win95"])
    assert now() == clean, "the pins too, though macintosh has no place for them"


def test_own_panels_can_stay(desktop):
    install.install(themes()["win95"])
    cli.main(["win95:-panels,-menubar"])
    assert same(desktop)
    cli.main(["win95:-panels"])
    have = now()
    assert plugins(have, "Containments][5") == ["windowlist", "panelspacer"]
    assert plugins(have, "Containments][2") == ["kickoff", "icontasks"]
    cli.main(["undo"])
    assert same(desktop)


def test_panels_alone_leave_the_menus_where_they_are(desktop):
    install.install(themes()["win95"])
    cli.main(["win95:panels"])
    have = now()
    assert layout.menus(have) == layout.GLOBAL
    assert [have[p]["location"] for p in layout.panels(have)] == ["4", "3"]


def test_saving_points_to_the_theme_for_what_it_brought(desktop):
    v, _ = install.install(themes()["win95"])
    cli.main(["win95"])
    cli.main(["save", "mine"])
    mine = store.newest("mine")
    assert mine.parts["panels"].pointer == mine.parts["menubar"].pointer == str(v.ref)
    assert mine.parts["desktop"].settings[APPLETS]["Containments][1][Applets][9"]
    # another widget, another panel: the theme's own from now on
    text = (desktop / APPLETS).read_text().replace("AppletOrder=702;703", "AppletOrder=703;702")
    (desktop / APPLETS).write_text(text)
    cli.main(["save", "mine"])
    mine = store.newest("mine")
    assert not mine.parts["panels"].pointer and mine.parts["menubar"].pointer


@each
def test_built_in_panels(t):
    settings = panels.settings(t)
    have, views = settings[APPLETS], settings[layout.VIEWS]
    tops = layout.panels(have)
    assert tops and layout.menus(have) == panels.menus(t)
    numbers = [n for g in have for n in layout._NUMBER.findall(g)[-1:] if "plugin" in have[g]]
    assert len(set(numbers)) == len(numbers)
    kinds = [p for top in tops for p in plugins(have, top)]
    assert kinds.count("kicker") == kinds.count("systemtray") == 1
    assert {"digitalclock", "analogclock"} & set(kinds)
    assert {"taskmanager", "icontasks", "windowlist"} & set(kinds), "a way to every window"
    for top in tops:
        assert f"{layout.VIEW}][Panel {top.rpartition('[')[2]}" in views
    picture = panels.build(t)
    general = next(k for k in have.values() if "favoritesPortedToKAstats" in k)
    assert bool(picture) == ("customButtonImage" in general) != ("icon" in general)
    for name, text in picture.items():
        assert general["customButtonImage"].endswith(f"/{t.asset}/{name}")
        root = ET.fromstring(text)
        w, h = (int(root.get(k)) / 4 for k in ("width", "height"))
        assert root.get("viewBox") == f"0 0 {w:g} {h:g}" and max(w, h) <= 100
        for e in root.iter():  # nothing sticks out
            if e.tag.endswith("rect"):
                x, y, *size = (float(e.get(k)) for k in ("x", "y", "width", "height"))
                assert min(x, y) >= 0 and x + size[0] <= w and y + size[1] <= h, e.attrib


def test_text_in_pixels():
    assert start.pixels("]", "PRNumber3.ttf", 16) and all(
        set(row) <= {"#", "."} for row in start.pixels("Start", "Retheme-W95FA-Bold.ttf", 16))  # fmt: skip


# ------------------------------------------------------------------ menus


def bar(name, where):
    store.add(Layer(name, {"menubar": Content(personal=layout.value(where))}))


def test_menus_go_into_the_panel_at_the_top(desktop):
    bar("up", "global"), bar("down", "window")
    cli.main(["down"])
    have = now()
    assert plugins(have, "Containments][5") == ["windowlist", "panelspacer"]
    cli.main(["up"])
    have = now()
    assert plugins(have, "Containments][5") == ["windowlist", "appmenu", "panelspacer"]
    assert len(layout.panels(have)) == 2
    cli.main(["undo"]), cli.main(["undo"])
    assert same(desktop)


def test_a_thin_panel_for_the_menus_comes_and_goes(desktop):
    bar("up", "global"), bar("down", "window")
    alone = groups(MINE)
    alone = {g: k for g, k in alone.items() if not g.startswith("Containments][5")}
    text = "\n".join(f"[{g}]\n" + "".join(f"{k}={v}\n" for k, v in keys.items())
                     for g, keys in alone.items())  # fmt: skip
    (desktop / APPLETS).write_text(text)
    (desktop / layout.VIEWS).write_text(SIZES.replace(
        "[PlasmaViews][Panel 5][Defaults]\nthickness=26\n\n", ""))  # fmt: skip
    cli.main(["up"])
    have = now()
    new = next(p for p in layout.panels(have) if p != "Containments][2")
    assert have[new]["location"] == "3" and plugins(have, new) == ["appmenu"]
    assert switch.changed(store.newest("up")) == {}
    assert set(switch.changed(store.newest("down"))) == {"menubar"}
    cli.main(["down"])
    assert now() == alone
    assert "Panel 5" not in (desktop / layout.VIEWS).read_text()


def test_menus_and_a_saved_layout(desktop, capsys):
    cli.main(["save", "mine"])
    bar("down", "window")
    capsys.readouterr()
    cli.main(["show", "mine"])
    out = capsys.readouterr().out
    assert "at the top of the screen" in out and "2 panels: bottom, top" in out
    cli.main(["mine", "down"])
    assert layout.menus(now()) == layout.WINDOW and len(layout.panels(now())) == 2
    cli.main(["mine"])
    assert same(desktop)


# ------------------------------------------------------------------ numbers


def test_panels_get_other_numbers_if_theirs_are_taken():
    bars = {"Containments][5": {"plugin": layout.PANEL},
            "Containments][5][Applets][6": {"plugin": "x", "SystrayContainmentId": "7"},
            "Containments][5][General": {"AppletOrder": "6"},
            "Containments][7": {"plugin": layout.TRAY}}  # fmt: skip
    views = {"PlasmaViews][Panel 5][Defaults": {"thickness": "3"}}
    desktops = {"Containments][1": {"plugin": "d"}, "Containments][1][Applets][6": {"plugin": "n"}}
    full, sizes = layout.join(desktops, bars, views)
    assert full == {
        **desktops, "Containments][8": {"plugin": layout.PANEL},
        "Containments][8][Applets][9": {"plugin": "x", "SystrayContainmentId": "10"},
        "Containments][8][General": {"AppletOrder": "9"},
        "Containments][10": {"plugin": layout.TRAY},
    }  # fmt: skip
    assert sizes == {"PlasmaViews][Panel 8][Defaults": {"thickness": "3"}}
    assert layout.join({"Containments][1": {}}, bars, views) == ({"Containments][1": {}, **bars}, views)
    assert layout.split(full)[0] == desktops


def test_the_desktop_of_one_theme_and_the_panels_of_another(desktop):
    cli.main(["save", "first:desktop"])
    (desktop / APPLETS).write_text(
        "[Containments][1]\nlastScreen=0\nlocation=4\nplugin=org.kde.panel\n\n"
        "[Containments][1][Applets][2]\nplugin=org.kde.plasma.kicker\n\n"
        "[Containments][1][General]\nAppletOrder=2\n\n"
        "[Containments][3]\nlastScreen=0\nplugin=org.kde.plasma.folder\n")  # fmt: skip
    cli.main(["save", "second:panels"])
    cli.main(["second", "first"])
    have = now()
    assert have["Containments][1"]["plugin"] == "org.kde.plasma.folder"
    assert "Containments][3" not in have
    panel, = layout.panels(have)
    assert plugins(have, panel) == ["kicker"]


def test_changed_pins_are_not_a_change_of_the_panels(desktop):
    """Or saving would point to the pins of before."""
    cli.main(["save", "work:launchers.taskbar"])
    cli.main(["work"])
    work = store.newest("work")
    assert switch.changed(work) == {}
    text = (desktop / APPLETS).read_text()
    (desktop / APPLETS).write_text(text.replace("one.desktop", "two.desktop"))
    assert set(switch.changed(work)) == {"launchers.taskbar"}
    cli.main(["save", "new:launchers.taskbar,panels"])
    pins = store.newest("new").parts["launchers.taskbar"]
    assert not pins.pointer and "two.desktop" in str(pins.personal)
