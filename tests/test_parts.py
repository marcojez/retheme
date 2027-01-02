"""Panels, shortcuts, files: everything beyond the look, without a running desktop."""

import pytest

from retheme import cli, live, paths, shortcuts, store, switch
from retheme.kconfig import KFile
from retheme.layers import Layer, capture, plan, plan_files, Wallpaper
from retheme.parts import MAYBE, APPLETS, PARTS

LAYOUT = """\
[Containments][1]
activityId=abc
formfactor=0
lastScreen=0
plugin=org.kde.plasma.folder
wallpaperplugin=org.kde.image

[Containments][1][Wallpaper][org.kde.image][General]
FillMode=2
Image=file:///usr/share/wallpapers/Next/

[Containments][2]
formfactor=2
lastScreen=0
plugin=org.kde.panel
wallpaperplugin=org.kde.image

[Containments][2][Applets][3]
plugin=org.kde.plasma.kickoff
"""
KEYS = """\
[kwin]
Overview=Meta+W,Meta+W,Toggle Overview
Window Close=Alt+F4\\tMeta+Q,Alt+F4,Close Window
_k_friendly_name=KWin

[services][org.kde.konsole.desktop]
_launch=Ctrl+Alt+T
"""


def loaded(part):
    return switch.loaded().get(part, "").partition("@")[0]


@pytest.fixture
def desktop(home, monkeypatch):
    config = home / ".config"
    (config / "kate/lspclient").mkdir(parents=True)
    (config / "kate/lspclient/settings.json").write_text("{}")
    (config / "plasma-org.kde.plasma.desktop-appletsrc").write_text(LAYOUT)
    (config / "plasmashellrc").write_text("[PlasmaViews][Panel 2]\nfloating=1\n")
    (config / "kglobalshortcutsrc").write_text(KEYS)
    (config / "kwinrc").write_text(
        "[Windows]\nFocusPolicy=ClickToFocus\n\n[org.kde.kdecoration2]\ntheme=Breeze\n"
    )
    (config / "kdeglobals").write_text("[KDE]\nSingleClick=false\nwidgetStyle=Breeze\n")
    monkeypatch.setattr(store, "missing", lambda layer, have=None: [])
    return config


def test_every_setting_is_in_one_part(desktop):
    s = capture("x", PARTS)
    assert set(PARTS) - set(s.parts) == {"look.wallpaper", "extra", "launchers.menu", *MAYBE}
    assert s.parts["windows.focus"].settings["kwinrc"] == {"Windows": {"FocusPolicy": "ClickToFocus"}}
    assert s.parts["apps.common"].settings["kdeglobals"] == {"KDE": {"SingleClick": "false"}}
    assert s.parts["look.titlebars.style"].settings["kwinrc"].keys() == {"org.kde.kdecoration2"}
    seen = set()
    for content in s.parts.values():
        for file, groups in content.settings.items():
            for group, keys in groups.items():
                for key in keys:
                    assert (file, group, key) not in seen
                    seen.add((file, group, key))
    files = {file for file, _, _ in seen}
    assert files == {"kwinrc", "kdeglobals", "kglobalshortcutsrc", "plasmashellrc", APPLETS}
    for file in files:
        there = KFile.read(desktop / file)
        assert {(file, g, k) for g in there.groups() for k in there.items(g)} <= seen


def test_parts_choose_what_is_loaded(desktop):
    cli.main(["save", "mine:all"])
    layout = desktop / "plasma-org.kde.plasma.desktop-appletsrc"
    layout.write_text(LAYOUT + "\n[Containments][9]\nplugin=org.kde.panel\n")
    (desktop / "kwinrc").write_text("[Windows]\nFocusPolicy=FocusFollowsMouse\n")
    (desktop / "kate/lspclient/settings.json").write_text('{"a": 1}')
    cli.main(["load", "mine:look,panels"])
    assert KFile.read(layout).groups() == KFile(LAYOUT).groups()
    kwin = KFile.read(desktop / "kwinrc")
    assert kwin.get("Windows", "FocusPolicy") == "FocusFollowsMouse"
    assert kwin.get("org.kde.kdecoration2", "theme") == "Breeze"
    assert (desktop / "kate/lspclient/settings.json").read_text() == '{"a": 1}'
    cli.main(["load", "mine"])
    assert KFile.read(desktop / "kwinrc").get("Windows", "FocusPolicy") == "ClickToFocus"
    assert (desktop / "kate/lspclient/settings.json").read_text() == "{}"


def test_panels_of_another(desktop):
    cli.main(["save", "a"])
    (desktop / "plasmashellrc").write_text("[PlasmaViews][Panel 2]\nfloating=0\n")
    (desktop / "kdeglobals").write_text("[KDE]\nwidgetStyle=Fusion\n")
    cli.main(["save", "b"])
    cli.main(["b", "a:panels"])
    assert "floating=1" in (desktop / "plasmashellrc").read_text()
    assert "Fusion" in (desktop / "kdeglobals").read_text()
    assert switch.current() == "b"
    assert loaded("panels") == "a"
    cli.main(["b:panels"])
    assert loaded("panels") == "b"
    cli.main(["undo"])
    assert loaded("panels") == "a"
    assert "floating=1" in (desktop / "plasmashellrc").read_text()
    assert switch.current() == "b"


def test_wrong_parts(desktop):
    cli.main(["save", "a"])
    with pytest.raises(SystemExit, match="no part called “panel”"):
        cli.main(["a:panel"])
    with pytest.raises(SystemExit, match="a has no extra"):
        cli.main(["a:extra"])
    with pytest.raises(SystemExit, match="could be look.apps.konsole or apps.konsole"):
        cli.main(["a:konsole"])
    with pytest.raises(SystemExit, match="written differently now: retheme a:panels"):
        cli.main(["load", "a", "--only", "panels"])


def test_files_that_were_added_go_again_on_undo(desktop):
    cli.main(["save", "a:all"])
    file = desktop / "kate/lspclient/settings.json"
    file.unlink()
    (desktop / "kate/other").write_text("keep")
    cli.main(["load", "a"])
    assert file.read_text() == "{}"
    assert (desktop / "kate/other").read_text() == "keep"
    cli.main(["undo"])
    assert not file.exists()
    assert (desktop / "kate/other").read_text() == "keep"


def test_extra_paths(desktop, home):
    (home / ".vimrc").write_text("one")
    (desktop / "retheme").mkdir()
    (desktop / "retheme/extra-paths").write_text("# mine\n~/.vimrc\n~/.config/nothing-there\n")
    cli.main(["save", "a:all"])
    assert store.newest("a").parts["extra"].files.keys() == {"home/.vimrc"}
    (home / ".vimrc").write_text("two")
    cli.main(["load", "a:extra"])
    assert (home / ".vimrc").read_text() == "one"


@pytest.mark.parametrize("there", [True, False])
def test_files_the_configuration_does_not_name_come_back(desktop, home, there):
    """A theme from elsewhere can have files that are not among one's own extra paths."""
    (desktop / "retheme").mkdir()
    (desktop / "retheme/extra-paths").write_text("~/.vimrc\n")
    (home / ".vimrc").write_text("theirs")
    cli.main(["save", "a:extra"])
    (desktop / "retheme/extra-paths").unlink()
    (home / ".vimrc").write_text("mine") if there else (home / ".vimrc").unlink()
    cli.main(["a:extra"])
    for command, text in (("undo", "mine" if there else None), ("redo", "theirs"), ("undo", "mine" if there else None)):
        cli.main([command])
        assert ((home / ".vimrc").read_text() if (home / ".vimrc").exists() else None) == text


@pytest.mark.parametrize("bad", ["config/../../etc/passwd", "root/x", "config/", "home//etc/x"])
def test_a_snapshot_cannot_write_outside_the_home(desktop, bad):
    with pytest.raises(ValueError):
        paths.place(bad)


def test_extra_paths_stay_in_the_home(desktop):
    (desktop / "retheme").mkdir()
    (desktop / "retheme/extra-paths").write_text("/etc/passwd\n")
    with pytest.raises(SystemExit, match="not inside the home"):
        cli.main(["save", "a:all"])


# ------------------------------------------------------------------ shortcuts


def test_shortcut_text():
    assert shortcuts.active("Alt+F4\\tMeta+Q,Alt+F4,Close, really") == ["Alt+F4", "Meta+Q"]
    assert shortcuts.active("none,Meta+X,Name") == []
    assert shortcuts.active("Meta+\\,,none,Comma") == ["Meta+,"]
    assert shortcuts.active("Ctrl+Alt+T") == ["Ctrl+Alt+T"]
    assert shortcuts.same("kwin", "X", "A\\tB,A,x", "B\\tA,A,y")


def test_no_entry_means_no_keys_except_for_programs():
    assert shortcuts.same("kwin", "X", None, "none,Meta+X,Name")
    assert not shortcuts.same("kwin", "X", None, "Meta+X,none,Name")
    assert not shortcuts.same("services][a.desktop", "_launch", None, "none")


def test_shortcut_codes():
    assert shortcuts.code("Meta+W") == (0x10000057, 0, 0, 0)
    assert shortcuts.code("Ctrl++") == (0x0400002B, 0, 0, 0)
    assert shortcuts.code("Ctrl+X, Ctrl+C") == (0x04000058, 0x04000043, 0, 0)
    assert shortcuts.code("Volume Up") == (0x01000072, 0, 0, 0)
    with pytest.raises(ValueError):
        shortcuts.code("Meta+Nonsense")


def test_a_translated_description_is_no_change(desktop):
    s = capture("x", ["shortcuts.windows", "shortcuts.programs"])
    text = KEYS.replace("Toggle Overview", "Panoramica").replace("=KWin", "=Finestre")
    (desktop / "kglobalshortcutsrc").write_text(text)
    assert plan(s)[0] == []


def test_shortcuts_go_through_kwin(desktop, monkeypatch):
    """KWin is told, in an order that lets two actions swap keys, and writes the file."""
    cli.main(["save", "a:all"])
    file = desktop / "kglobalshortcutsrc"
    file.write_text(
        KEYS.replace("Overview=Meta+W", "Overview=Meta+Q").replace("\\tMeta+Q", "\\tMeta+W")
    )
    calls = []

    def kwin(action, codes):
        calls.append((action[1], codes))
        if len(calls) == 4:
            file.write_text(KEYS)

    monkeypatch.setattr(live, "running", lambda name: name == live.KEYS[0])
    monkeypatch.setattr(live, "shortcut_actions", lambda: {("kwin", "Overview"),
                                                           ("kwin", "Window Close")})  # fmt: skip
    monkeypatch.setattr(live, "set_shortcut", kwin)
    cli.main(["load", "a:shortcuts"])
    assert [codes for _, codes in calls[:2]] == [[], []]
    assert ("Overview", [(0x10000057, 0, 0, 0)]) in calls[2:]


def test_refused_keys_are_a_warning(desktop, monkeypatch, capsys):
    cli.main(["save", "a:all"])
    (desktop / "kglobalshortcutsrc").write_text(KEYS.replace("Overview=Meta+W", "Overview=Meta+Q"))
    monkeypatch.setattr(live, "running", lambda name: name == live.KEYS[0])
    monkeypatch.setattr(live, "shortcut_actions", lambda: {("kwin", "Overview")})
    monkeypatch.setattr(live, "set_shortcut", lambda *args: None)
    monkeypatch.setattr(switch.time, "sleep", lambda s: None)
    now = iter(range(100))
    monkeypatch.setattr(switch.time, "monotonic", lambda: next(now))
    cli.main(["load", "a:shortcuts"])
    assert "did not accept the keys for: Overview" in capsys.readouterr().err


def test_colours_as_kconfig_writes_them():
    assert live._rgb(0xFFC81E3C) == "200,30,60"
    assert live._rgb(0x80000001) == "0,0,1,128"
    assert live._setting("Color", "(u)", [0xFFC81E3C]) == {"color": "200,30,60"}
    assert live._setting("Color", "s", "1,2,3") == {"color": "1,2,3"}
    assert live._setting("Image", "s", "1,2,3") == "1,2,3"
    assert live._setting("Image", "s", "#3c5a78") == "#3c5a78"


@pytest.mark.parametrize(("text", "code"), [("60,90,120", "#3c5a78"), ("0,0,1,128", "#80000001"), ("0,0,0,0", "#00000000")])
def test_colours_in_the_form_plasma_draws(monkeypatch, text, code):
    """Given KConfig's text while it runs, it draws black. Themes still have that, whoever set the colour."""
    calls = []
    monkeypatch.setattr(live, "_busctl", lambda *args: calls.append(args) or "")
    live.set_wallpaper(Wallpaper(0, "org.kde.color", {"Color": {"color": text}}))
    assert f'writeConfig("Color", "{code}")' in calls[-1][-1]
    assert live._setting("Color", "s", code) == {"color": text}


def test_a_colour_that_is_none_stays_as_it_is():
    for text in ("", "red", "1,2", "1,2,300", "a,b,c"):
        assert live._hex(text) == text and live._setting("Color", "s", text) == {"color": text}


# ------------------------------------------------------------------ Plasma


@pytest.fixture
def systemctl(home, monkeypatch):
    """A stand-in for systemctl that notes what it is asked."""
    log, folder = home / "calls", home / "bin"
    folder.mkdir()
    (folder / "systemctl").write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
    (folder / "systemctl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    return lambda: [c.removeprefix("--user ") for c in log.read_text().splitlines()]


def test_plasma_is_stopped_while_its_layout_is_written(desktop, systemctl, monkeypatch):
    cli.main(["save", "a"])
    layout = desktop / "plasma-org.kde.plasma.desktop-appletsrc"
    layout.write_text("")
    # a stand-in for the name on the bus: gone after "stop", back after "start"
    monkeypatch.setattr(live, "running", lambda name: name == live.PLASMA[0] and not (
        (calls := systemctl() if (desktop.parent / "calls").exists() else [])
        and "stop" in calls[-1]))  # fmt: skip
    monkeypatch.setattr(live, "wallpapers", lambda: [])
    monkeypatch.setattr(live, "screens", lambda: [0])
    monkeypatch.setattr(live, "panels", lambda: 1)
    seen = []
    write = switch._write
    monkeypatch.setattr(switch, "_write", lambda *a: seen.append(systemctl()) or write(*a))
    cli.main(["load", "a"])
    unit = live.UNIT
    assert seen == [[f"is-active --quiet {unit}", f"stop {unit}"]]
    assert systemctl()[2:] == [f"reset-failed {unit}", f"start {unit}"]
    assert KFile.read(layout).groups() == KFile(LAYOUT).groups()


def test_plasma_comes_back_even_if_writing_fails(desktop, systemctl, monkeypatch):
    cli.main(["save", "a"])
    (desktop / "plasmashellrc").write_text("")
    started = []
    monkeypatch.setattr(live, "running", lambda name: name == live.PLASMA[0])
    monkeypatch.setattr(live, "wallpapers", lambda: [])
    monkeypatch.setattr(live, "stop_plasma", lambda: True)
    monkeypatch.setattr(live, "start_plasma", started.append)

    def full(*args):
        raise OSError("disk full")

    monkeypatch.setattr(switch, "_write", full)
    with pytest.raises((OSError, SystemExit), match="disk full"):
        cli.main(["load", "a"])
    assert started == [True]
