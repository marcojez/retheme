"""The commands that only look."""

import json
import re

import pytest
from rich.console import Console

import packs
from retheme import assets, cli, config, show, source, store, tweaks
from retheme.kconfig import KFile
from retheme.layers import Content, Layer, capture
from retheme.parts import APPLETS, GROUPS, PARTS


@pytest.fixture
def desktop(home, monkeypatch):
    folder = home / ".config"
    folder.mkdir()
    (folder / "kdeglobals").write_text("[General]\nColorScheme=Mine\nfont=Gone Sans,10,-1\n")
    (folder / APPLETS).write_text("[Containments][2]\nlocation=4\nplugin=org.kde.panel\n\n"
                                  "[Containments][2][Applets][3]\nplugin=org.kde.plasma.icon\n")  # fmt: skip
    monkeypatch.setattr(assets, "font_files", dict)
    packs.install("win95")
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
    assert "1 panel: bottom" in text and "retheme check mine" in text
    assert "font “Gone Sans” is not installed" in text and "✗ " in text
    assert "\x1b" not in text, "no colours in a pipe"


def test_list(desktop, capsys):
    cli.main(["save", "mine"])
    cli.main(["load", "--force", "win95:colors"])
    capsys.readouterr()
    text = out(capsys, "list")
    assert "Saved by you" in text and "look without wallpaper, panels" in text
    line = next(x for x in text.splitlines() if " win95 " in x)
    assert "*" in line
    assert "+" in next(x for x in text.splitlines() if " mine " in x)
    data = [x for x in json.loads(out(capsys, "list", "--json")) if not x["tweak"]]
    assert len(data) == 2
    assert next(x for x in data if x["name"] == "win95")["in_use"] == ["look.colors"]


@pytest.mark.parametrize("width", [150, 80, None])
def test_list_has_the_same_columns_in_all_sections(desktop, capsys, monkeypatch, width):
    """In terminals, with the themes' colours, and in a pipe."""
    cli.main(["save", "mine:all"])
    cli.main(["save", "a_theme_with_a_long_name:icons"])
    cli.main(["save", "zz:icons"])  # comes after win95, which is in another section
    capsys.readouterr()
    if width:
        monkeypatch.setattr(show, "console", lambda: Console(
            highlight=False, force_terminal=True, color_system="truecolor", width=width))  # fmt: skip
    lines = re.sub(r"\x1b\[[0-9;]*m", "", out(capsys, "list")).splitlines()
    starts = set()
    for name, text in (("win95", "Windows 95-inspired"), ("mine", "look without"), ("notitle", "maximized windows"),
                       ("a_theme_with_a_long_name", "look.icons")):  # fmt: skip
        line = next(x for x in lines if re.search(rf" {name} .*{text}", x))
        starts.add((line.index(f" {name} "), line.index(text)))
    assert len(starts) == 1
    assert "errors" in next(x for x in lines if " win95 " in x) and "error" not in next(x for x in lines if " zz " in x)
    for heading in ("Saved by you", "Built into retheme"):
        assert not lines[next(i for i, x in enumerate(lines) if x.startswith(heading)) - 1].strip()
    assert lines[0].strip() and (not width or max(map(len, lines)) <= width)


INDEX = """{"format": 1, "address": "https://example.org/index.json", "themes": {
    "win95": {"title": "Windows 95", "group": "Retro", "packs": [%(pack)s]},
    "small": {"title": "Small", "group": "Tweaks", "packs": [%(pack)s]}}}"""  # fmt: skip


def headings(text):
    """Those of the list, and the themes below them."""
    return [x.lstrip("*+ ").partition(":")[0].split("  ")[0].strip() for x in text.splitlines()
            if x.strip() and not x.startswith("* in use")]  # fmt: skip


def test_list_is_grouped_by_origin_then_category(desktop, capsys):
    pack = json.dumps({"version": "a" * 64, "file": "x.tar.gz", "sha256": "b" * 64})
    (store.paths.themes().parent / "index.json").write_text(INDEX % {"pack": pack})
    for name, origin in (("small", source.standard("small")), ("cool", "https://example.org/cool.zip")):
        store.add(Layer(name, {"look.icons": Content({"kdeglobals": {"Icons": {"Theme": name}}})}, origin))
    cli.main(["save", "mine:icons"])
    capsys.readouterr()
    own, panels = list(tweaks.TWEAKS), list(tweaks.PANELS)
    assert headings(out(capsys, "list")) == [
        "Default themes", "Retro", "win95", "Tweaks", "small", "Installed from example.org", "cool", "Saved by you",
        "mine", "Built into retheme", "Tweaks", *own, "Panel layouts", *panels]  # fmt: skip
    assert headings(out(capsys, "list", "--by", "category,origin")) == [
        "Retro", "Default themes", "win95", "Other themes", "Installed from example.org", "cool", "Saved by you", "mine",
        "Tweaks", "Default themes", "small", "Built into retheme", *own, "Panel layouts", "Built into retheme", *panels]  # fmt: skip
    assert headings(out(capsys, "list", "--by", "category")) == [
        "Retro", "win95", "Other themes", "cool", "mine", "Tweaks", "small", *own, "Panel layouts", *panels]  # fmt: skip
    assert headings(out(capsys, "list", "--by", "origin"))[:3] == ["Default themes", "win95", "small"]
    assert headings(out(capsys, "list", "--by", "none")) == sorted(["win95", "small", "cool", "mine", *tweaks.ALL])
    data = {x["name"]: (x["category"], x["tweak"]) for x in json.loads(out(capsys, "list", "--json"))}
    assert [data[n] for n in ("win95", "small", "cool", "notitle")] == [
        ("Retro", False), ("Tweaks", True), ("", False), ("Tweaks", True)]  # fmt: skip
    for wrong in ("size", "origin,origin", ""):
        with pytest.raises(SystemExit):
            cli.main(["list", "--by", wrong])


def test_themes_to_install_have_the_same_columns_in_all_sections(home, capsys):
    def entry(name, title, group, size):
        return source.Entry(name, title, group, (source.Pack(name, "a" * 64, "x", "b" * 64, size),))

    some = [entry("a", "A", "Film", 1_000_000), entry("long_name", "With a long title", "Retro", 120_000_000),
            entry("b", "B", "", 0)]  # fmt: skip
    show.repository({e.name: e for e in some}, json_=False)
    lines = [x.rstrip() for x in capsys.readouterr().out.splitlines()]
    assert [x for x in lines if x and not x.startswith(" ")] == ["Film", "Retro", "Other themes", "3 themes, 121 MB"]
    a, long, b = (x for x in lines if x.startswith("  "))
    assert a.index("A") == long.index("With") == b.index("B") and len(a) == len(long) == len(b)
    assert all(not lines[lines.index(x) - 1] for x in ("Retro", "Other themes", "3 themes, 121 MB"))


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
    cli.main(["remove", "mine", "--force"])
    capsys.readouterr()
    assert "this version is gone" in out(capsys, "status")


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
    assert "matches none of your themes now" in text and "gone is not there" in text
    assert "mine  look.fonts" in text


def test_colours_only_in_a_terminal(desktop, monkeypatch):
    layer = packs.theme("amiga")
    assert show.strip(layer).plain == "██" * 6
    monkeypatch.setenv("NO_COLOR", "1")
    assert show.console(force_terminal=True).color_system is None or show.console(
        force_terminal=True).no_color  # fmt: skip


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
    assert store.names() == []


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
