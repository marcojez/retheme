"""The commands that only look."""

import json

import pytest

from retheme import assets, cli, config, install, paths, show
from retheme.kconfig import KFile
from retheme.layers import capture
from retheme.parts import APPLETS, GROUPS, PARTS
from retheme.theme import themes


@pytest.fixture
def desktop(home, monkeypatch, quick_wallpapers):
    folder = home / ".config"
    folder.mkdir()
    (folder / "kdeglobals").write_text("[General]\nColorScheme=Mine\nfont=Gone Sans,10,-1\n")
    (folder / APPLETS).write_text("[Containments][2]\nlocation=4\nplugin=org.kde.panel\n\n"
                                  "[Containments][2][Applets][3]\nplugin=org.kde.plasma.icon\n")  # fmt: skip
    monkeypatch.setattr(assets, "font_files", dict)
    install.install(themes()["win95"])
    return folder


def out(capsys, *args):
    cli.main(list(args))
    return capsys.readouterr().out


def test_everything_can_be_shown(desktop, capsys):
    cli.main(["save", "mine:all"])
    capsys.readouterr()
    text = out(capsys, "show", "mine")
    for part in capture("x", PARTS).parts:
        assert part.rpartition(".")[2] in text
    assert "1 panel: bottom" in text and "1 icon of single programs" in text
    assert "font “Gone Sans” is not installed" in text and "✗ " in text
    assert "\x1b" not in text, "no colours in a pipe"


def test_themes_that_are_not_installed_can_be_shown(desktop, capsys):
    text = out(capsys, "show", "amiga")
    assert "not installed: retheme install amiga" in text and "✗" not in text
    with pytest.raises(SystemExit, match="no theme called nothing"):
        cli.main(["show", "nothing"])


def test_list(desktop, capsys):
    cli.main(["save", "mine"])
    cli.main(["load", "--force", "win95:colors"])
    capsys.readouterr()
    text = out(capsys, "list")
    assert "Saved by you" in text and "look without wallpaper, panels" in text
    line = next(x for x in text.splitlines() if " win95 " in x)
    assert "*" in line
    assert "+" in next(x for x in text.splitlines() if " mine " in x)
    data = json.loads(out(capsys, "list", "--json"))
    assert len(data) == len(themes()) + 1
    assert next(x for x in data if x["name"] == "win95")["in_use"] == ["look.colors"]


def test_status_names_what_was_changed(desktop, capsys):
    assert "No theme is loaded" in out(capsys, "status")
    cli.main(["save", "mine:look"])
    capsys.readouterr()
    assert "changed" not in out(capsys, "status")
    f = KFile.read(desktop / "kdeglobals")
    f.set("General", "fixed", "Mono,9")
    f.write(desktop / "kdeglobals")
    text = out(capsys, "status")
    assert "look.fonts.fixed: 1 change since mine" in text and "not set → Mono,9" in text
    data = json.loads(out(capsys, "status", "--json"))
    assert data["changed"]["look.fonts.fixed"][0]["now"] == "Mono,9"
    cli.main(["delete", "mine"])
    capsys.readouterr()
    assert "there is no theme of that name any more" in out(capsys, "status")


def test_help(home, capsys):
    text = out(capsys, "help", "parts")
    for name in (*PARTS, *GROUPS):
        assert name.rpartition(".")[2] in text
    assert "kdeglobals [Icons]" in out(capsys, "help", "parts", "icons")
    assert "[[load]]" in out(capsys, "help", "config")
    assert "retheme win95:look.icons" in out(capsys, "help", "names")
    text = out(capsys, "help")
    assert all(f"  {c} " in text for c in cli.COMMANDS)
    with pytest.raises(SystemExit) as stop:
        cli.main(["help", "load"])
    assert not stop.value.code and "--dry-run" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="no help on “x”"):
        cli.main(["help", "x"])


def test_every_command_is_described():
    assert set(cli.ABOUT) == set(cli.COMMANDS)


def test_config_shows_what_its_rules_do(desktop, capsys):
    cli.main(["save", "mine"])
    config.file().write_text('always = ["mine:icons"]\nextra = ["~/gone"]\n[[load]]\nthemes = "m.*"\n'
                             'exclude = ["fonts"]\n[[load]]\nthemes = "zz"\n')  # fmt: skip
    capsys.readouterr()
    text = out(capsys, "config")
    assert str(config.file()) in text.replace("\n", "")
    assert "always on top: mine:icons" in text and "now: mine" in text
    assert "matches none of your themes now" in text and "~/gone  ! not there" in text
    assert "mine  look.fonts" in text


def test_colours_only_in_a_terminal(desktop, monkeypatch):
    layer = install.manifest(themes()["amiga"])
    assert show.strip(layer).plain == "██" * 6
    monkeypatch.setenv("NO_COLOR", "1")
    assert show.console(force_terminal=True).color_system is None or show.console(
        force_terminal=True).no_color  # fmt: skip


def test_words_for_every_part_of_every_theme():
    for t in themes().values():
        layer = install.manifest(t)
        assert all(show.words(layer, p) for p in layer.parts), t.id
        assert "gap" not in show.words(layer, "look.titlebars.buttons"), t.id


def test_a_missing_library_is_explained(home, monkeypatch):
    import builtins

    real = builtins.__import__

    def without(name, *args, **kwargs):
        if name == "retheme" and args and "show" in (args[2] or ()):
            raise ModuleNotFoundError("No module named 'rich'", name="rich")
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without)
    with pytest.raises(SystemExit, match="pipx inject retheme rich"):
        cli.main(["list"])
    assert not paths.snapshots().exists()


def test_what_plasma_changes_by_itself_is_no_change(desktop, capsys):
    f = KFile.read(desktop / "kdeglobals")
    f.set("General", "accentColorFromWallpaper", "true")
    f.write(desktop / "kdeglobals")
    cli.main(["save", "mine"])
    f.set("Colors:Button", "DecorationFocus", "1,2,3")
    f.write(desktop / "kdeglobals")
    layout = KFile.read(desktop / APPLETS)
    layout.set("Containments][2", "lastScreen", "0")
    layout.set("Containments][58", "plugin", "org.kde.plasma.folder")
    layout.write(desktop / APPLETS)
    capsys.readouterr()
    assert "changed since" not in out(capsys, "status")
    layout.set("Containments][2", "location", "3")
    layout.write(desktop / APPLETS)
    f.set("General", "accentColorFromWallpaper", "false")
    f.write(desktop / "kdeglobals")
    data = json.loads(out(capsys, "status", "--json"))
    assert set(data["changed"]) == {"look.colors", "panels"}
