"""The size of icons in Dolphin: a theme's is a default, the user's own makes way for it."""

import pytest

from retheme import cli, config, live, store, switch, zoom
from retheme.kconfig import KFile
from retheme.layers import Content, Layer

OWN = "[General]\nVersion=202\n\n[IconsMode]\nPreviewSize=96\nTextWidthIndex=2\n\n[PlacesPanel]\nIconSize=48\n"


def theme(name, size=None, **parts):
    colours = {"kdeglobals": {"General": {"ColorScheme": name}}}
    if size:
        colours["kdedefaults/dolphinrc"] = {"IconsMode": {"PreviewSize": size}}
    have = {"look.colors": Content(colours), "look.icons": Content({"kdeglobals": {"Icons": {"Theme": name}}})}
    store.add(Layer(name, {p: c for p, c in have.items() if p not in parts.get("without", ())}))


@pytest.fixture
def desktop(home, monkeypatch):
    folder = home / ".config"
    folder.mkdir()
    (folder / "kdeglobals").write_text("[Icons]\nTheme=mine\n")
    (folder / "dolphinrc").write_text(OWN)
    monkeypatch.setattr(store, "missing", lambda layer, have=None: [])
    theme("small", "32")
    theme("plain")
    theme("colours", "32", without=["look.icons"])
    return folder


def switch_off(desktop):
    config.ensure()
    text = config.file().read_text()
    config.file().write_text(text.replace("#reset_zoom = true", "reset_zoom = false"))


def default(desktop):
    return KFile.read(desktop / "kdedefaults/dolphinrc").get("IconsMode", "PreviewSize")


def test_the_users_size_makes_way_and_comes_back(desktop, capsys):
    cli.main(["small"])
    assert "Dolphin has the theme's size of icons now" in capsys.readouterr().out
    left = (desktop / "dolphinrc").read_text()
    assert zoom.chosen() == {} and default(desktop) == "32"
    assert "Version=202" in left and "TextWidthIndex=2" in left, "only the sizes go"
    cli.main(["undo"])
    assert zoom.chosen() == {("IconsMode", "PreviewSize"): "96", ("PlacesPanel", "IconSize"): "48"}
    assert default(desktop) is None and "TextWidthIndex=2" in (desktop / "dolphinrc").read_text()


def test_nothing_is_said_if_there_was_no_size(desktop, capsys):
    (desktop / "dolphinrc").write_text("[General]\nVersion=202\n")
    cli.main(["small"])
    assert "Dolphin" not in capsys.readouterr().out
    (desktop / "dolphinrc").write_text("[IconsMode]\nPreviewSize=128\n")
    cli.main(["undo"])  # to when there was none
    assert zoom.chosen() == {}


@pytest.mark.parametrize("names", [["plain"], ["colours"], ["small:colors"], ["small:icons"]])
def test_it_stays_without_icons_or_sizes(desktop, names):
    cli.main(names)
    assert (desktop / "dolphinrc").read_text() == OWN
    cli.main(["undo"])
    assert (desktop / "dolphinrc").read_text() == OWN


def test_it_can_be_switched_off(desktop, capsys):
    switch_off(desktop)
    cli.main(["small"])
    assert (desktop / "dolphinrc").read_text() == OWN and default(desktop) == "32"
    assert "Dolphin" not in capsys.readouterr().out
    cli.main(["save", "mine"])
    assert (desktop / "dolphinrc").read_text() == OWN
    cli.main(["config"])
    assert "yours stays" in capsys.readouterr().out


def test_a_dry_run_only_names_it(desktop, capsys):
    cli.main(["small", "--dry-run"])
    assert "dolphinrc [IconsMode] PreviewSize: 96 -> -" in capsys.readouterr().out
    assert (desktop / "dolphinrc").read_text() == OWN


def test_a_saved_theme_brings_it_back(desktop):
    cli.main(["save", "mine"])
    assert zoom.chosen() == {} and default(desktop) == "96", "the same size, now the theme's"
    assert not switch.changed(store.find("mine"))
    cli.main(["small"])
    assert default(desktop) == "32"
    cli.main(["mine"])
    assert default(desktop) == "96"
    places = KFile.read(desktop / "kdedefaults/dolphinrc").get("PlacesPanel", "IconSize")
    assert places == "48"


def test_a_theme_with_all_of_dolphin_keeps_its_own(desktop):
    cli.main(["save", "all-of-it:all"])
    assert (desktop / "dolphinrc").read_text() == OWN
    cli.main(["small"])
    cli.main(["all-of-it"])
    assert zoom.chosen()["IconsMode", "PreviewSize"] == "96"


def test_an_open_dolphin_is_mentioned(desktop, capsys, monkeypatch):
    """It would save a size chosen in its window after the theme was loaded."""
    listed = ["org.kde.dolphin-4711 4711 dolphin", "org.kde.kate-4712 4712 kate"]
    monkeypatch.setattr(live, "_busctl", lambda *args: "\n".join(listed) if args[0] == "list" else '{"data": [false]}')
    assert live.dolphin() and live.editors()
    cli.main(["small"])
    assert "Dolphin is open" in capsys.readouterr().out
    cli.main(["plain"])  # says nothing about sizes
    assert "Dolphin is open" not in capsys.readouterr().out
    del listed[0]
    cli.main(["small"])
    assert "Dolphin is open" not in capsys.readouterr().out


def test_only_true_and_false(home):
    assert config.parse("reset_zoom = false").reset_zoom is False
    with pytest.raises(config.ConfigError, match="true or false"):
        config.parse('reset_zoom = "no"')
