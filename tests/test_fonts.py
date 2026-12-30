"""Fonts that come while the desktop is running: Qt's programs look only once which there are."""

import os
import re
import time
from urllib.parse import unquote

import pytest

from retheme import assets, cli, live, paths, state, store, switch
from retheme.layers import Content, Layer


@pytest.fixture
def kwin(home, monkeypatch):
    """What KWin was asked, with the content of the scripts it was given."""
    seen = []

    def busctl(*args):
        if "GetConnectionUnixProcessID" in args:
            return f'{{"data": [{os.getpid()}]}}'
        if "NameHasOwner" in args:
            return '{"data": [%s]}' % str(args[-1] == live.KWIN).lower()
        if "org.kde.kwin.Scripting" in args:
            method, *rest = args[args.index("org.kde.kwin.Scripting") + 1 :]
            text = open(rest[1]).read() if method.startswith("load") else ""
            seen.append((method, [unquote(f) for f in re.findall(r'"file://(.*?)"', text)]))
        return '{"data": [false]}'

    fonts = home / ".local/share/fonts"
    fonts.mkdir(parents=True)
    for name in ("New Face.ttf", "Old.ttf"):
        (fonts / name).write_text(name)
    faces = {"New": [assets.Face(fonts / "New Face.ttf", 80)], "Old": [assets.Face(fonts / "Old.ttf", 80)]}
    monkeypatch.setattr(assets, "font_files", lambda: faces)
    monkeypatch.setattr(store, "missing", lambda layer, have=None: [])
    monkeypatch.setattr(live, "_busctl", busctl)
    started = (fonts / "New Face.ttf").stat().st_ctime - 5
    monkeypatch.setattr(live, "since", lambda service: started)
    for family in ("New", "Old"):
        store.add(Layer(family.lower(), {"look.fonts.titles": Content(
            {"kdeglobals": {"WM": {"activeFont": f"{family},12,-1,5,700,0,0,0,0,0,0,0,0,0,0,1"}}})}))  # fmt: skip
    return seen


def test_kwin_gets_new_fonts_before_the_settings(kwin, home, capsys, monkeypatch):
    write = switch._write
    monkeypatch.setattr(switch, "_write", lambda *args: kwin.append(("written", [])) or write(*args))
    cli.main(["new"])
    font = str(home / ".local/share/fonts/New Face.ttf")
    assert kwin == [("loadDeclarativeScript", [font]), ("start", []), ("unloadScript", []), ("written", [])]
    assert "until you open them again" in capsys.readouterr().out
    later = time.time() + 60
    os.utime(paths.state() / state.LOADED, (later, later))
    cli.main(["new"])  # KWin still has to be told, as it may be another file; programs were opened since
    assert "until you open them again" not in capsys.readouterr().out


def test_kwin_knows_those_from_before_it_started(kwin, capsys, monkeypatch):
    monkeypatch.setattr(live, "since", lambda service: time.time() + 60)
    cli.main(["old"])
    assert kwin == [] and "open them again" not in capsys.readouterr().out


def test_a_theme_loads_without_kwins_help(kwin, monkeypatch):
    def refuse(fonts):
        raise live.BusError("no scripts here")

    monkeypatch.setattr(live, "teach_kwin", refuse)
    cli.main(["new"])
    assert switch.loaded()["look.fonts.titles"].startswith("new@")


def test_when_a_program_was_started(kwin, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(live, "_busctl", lambda *args: f'{{"data": [{os.getpid()}]}}')
    assert 0 <= time.time() - live.since(live.KWIN) < 3600
