"""The tiny themes that are built into retheme, to put on top of others."""

import json
from dataclasses import replace

import pytest

import packs
from retheme import archive, choose, cli, config, layout, source, state, store, switch, tweaks
from retheme.kconfig import KFile
from retheme.layers import Content, Layer
from retheme.parts import APPLETS, MAXIMIZED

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
    assert not set(names) & {*cli.COMMANDS, *cli.GONE}


@pytest.mark.parametrize("name", tweaks.TWEAKS)
def test_saving_the_same_gives_the_same_version(desktop, name):
    """So one that somebody made before these came is known to be the tweak."""
    cli.main([name])
    part = next(iter(tweaks.get(name).parts))
    cli.main(["save", f"mine:{part}"])
    assert store.newest("mine").parts[part].pointer == str(tweaks.get(name).ref)
    state.set_loaded({part: None})
    s, _ = switch.save("again", [part])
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
    data = {x["name"]: x for x in json.loads(out(capsys, "list", "--json"))}
    assert data["notitle"]["tweak"] and not data["win95"]["tweak"]
    first = out(capsys, "show", "notitle").splitlines()[0]
    assert "built into retheme" in first and "a tweak" in first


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
