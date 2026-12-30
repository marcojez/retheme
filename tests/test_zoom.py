"""The size of icons in Dolphin: a part of its own, also in themes and undo steps from before it was one."""

import itertools
import json

import pytest

from retheme import archive, choose, cli, config, live, paths, state, store, switch, zoom
from retheme.kconfig import KFile
from retheme.layers import Content, Layer
from retheme.parts import DOLPHIN

COLOURS, REST = "look.colors", "apps.dolphin"
AT = ("IconsMode", "PreviewSize")
OWN = "[General]\nVersion=202\n\n[IconsMode]\nPreviewSize=96\nTextWidthIndex=2\n\n[PlacesPanel]\nIconSize=48\n"


def theme(name, size=None, *more, **parts):
    """A theme as those from before 0.7 are stored: the sizes are with the colours."""
    colours = {"kdeglobals": {"General": {"ColorScheme": name}}}
    if size:
        colours[zoom.USUAL] = {"IconsMode": {"PreviewSize": size}}
    data = {COLOURS: {"settings": colours}, "look.icons": {"settings": {"kdeglobals": {"Icons": {"Theme": name}}}}}
    text = json.dumps({"format": 2, "name": name, "origin": "snapshot", "title": name, "date": "",
                       "parts": data | parts})  # fmt: skip
    layer = Layer.parse(text)
    store.add(layer)
    return layer


@pytest.fixture
def desktop(home, monkeypatch):
    folder = home / ".config"
    folder.mkdir()
    (folder / "kdeglobals").write_text("[Icons]\nTheme=mine\n")
    (folder / "dolphinrc").write_text(OWN)
    monkeypatch.setattr(store, "missing", lambda layer, have=None: [])
    theme("small", "32")
    theme("large", "64")
    theme("plain")
    return folder


def rule(text):
    config.ensure()
    config.file().write_text(f"{text}\n{config.file().read_text()}")


def own(desktop, *at):
    return KFile.read(desktop / "dolphinrc").get(*(at or AT))


def usual(desktop):
    return KFile.read(desktop / "kdedefaults/dolphinrc").get(*AT)


# ------------------------------------------------------------------ loading


def test_the_users_size_makes_way_and_comes_back(desktop, capsys):
    cli.main(["small"])
    assert "To keep yours: retheme undo, then retheme small:-look.apps.dolphin" in capsys.readouterr().out
    left = (desktop / "dolphinrc").read_text()
    assert (own(desktop), own(desktop, "PlacesPanel", "IconSize"), usual(desktop)) == (None, None, "32")
    assert "Version=202" in left and "TextWidthIndex=2" in left, "only the sizes go"
    assert state.loaded()[DOLPHIN].startswith("small@")
    cli.main(["undo"])
    assert (desktop / "dolphinrc").read_text().split() and own(desktop) == "96" and usual(desktop) is None
    assert own(desktop, "PlacesPanel", "IconSize") == "48" and own(desktop, "IconsMode", "TextWidthIndex") == "2"


def test_nothing_is_said_if_there_was_no_size_or_it_was_asked_for(desktop, capsys):
    cli.main(["small:look.apps.dolphin"])
    (desktop / "dolphinrc").write_text("[General]\nVersion=202\n")
    cli.main(["large"])
    assert "Dolphin" not in capsys.readouterr().out
    (desktop / "dolphinrc").write_text("[IconsMode]\nPreviewSize=128\n")
    cli.main(["undo"])  # to when there was none
    assert own(desktop) is None and usual(desktop) == "32"


@pytest.mark.parametrize("names", ["plain", "small:look.colors", "small:look.icons", "small:-look.apps.dolphin"])
def test_it_stays_if_the_theme_or_the_command_says_nothing_about_it(desktop, names):
    cli.main([names])
    assert (desktop / "dolphinrc").read_text() == OWN and usual(desktop) is None
    cli.main(["undo"])
    assert (desktop / "dolphinrc").read_text() == OWN


def test_a_theme_from_before_takes_the_last_ones_size_away(desktop):
    """As 0.5.2 had it: that was a default, and goes with its theme. What was chosen stays."""
    cli.main(["small"])
    (desktop / "dolphinrc").write_text(OWN)
    cli.main(["plain"])
    assert usual(desktop) is None and own(desktop) == "96"
    cli.main(["undo"])
    assert usual(desktop) == "32" and own(desktop) == "96"


@pytest.mark.parametrize("text", ['[[load]]\nexclude = ["look.apps.dolphin"]', "reset_zoom = false"])
def test_a_rule_keeps_it(desktop, capsys, text):
    """``reset_zoom`` is how 0.6 had it."""
    if text.startswith("[["):
        config.ensure()
        config.file().write_text(f"{config.file().read_text()}\n{text}\n")
    else:
        rule(text)
        config.file().write_text(f'{config.file().read_text()}\n[[load]]\ninclude = ["look"]\n')
    cli.main(["small"])
    assert (desktop / "dolphinrc").read_text() == OWN and usual(desktop) is None
    assert "Dolphin" not in capsys.readouterr().out
    cli.main(["small", "--dry-run"])
    assert "left out: look.apps.dolphin, by the configuration" in capsys.readouterr().out
    cli.main(["small:look"])  # what is named wins over rules
    assert own(desktop) is None and usual(desktop) == "32"


def test_a_size_of_ones_own_on_top_of_all_themes(desktop):
    cli.main(["save", "mysize:look.apps.dolphin"])
    assert list(store.newest("mysize").parts) == [DOLPHIN]
    rule('always = ["mysize"]')
    cli.main(["small"])
    assert own(desktop) == "96" and usual(desktop) is None
    assert state.loaded()[DOLPHIN].startswith("mysize@") and state.loaded()[COLOURS].startswith("small@")


def test_a_dry_run_only_names_it(desktop, capsys):
    cli.main(["small", "--dry-run"])
    assert "dolphinrc [IconsMode] PreviewSize: 96 -> -" in capsys.readouterr().out
    assert (desktop / "dolphinrc").read_text() == OWN


def test_an_open_dolphin_is_mentioned(desktop, capsys, monkeypatch):
    """It would save a size chosen in its window after the theme was loaded."""
    listed = ["org.kde.dolphin-4711 4711 dolphin", "org.kde.kate-4712 4712 kate"]
    monkeypatch.setattr(live, "_busctl", lambda *args: "\n".join(listed) if args[0] == "list" else '{"data": [false]}')
    assert live.dolphin() and live.editors()
    cli.main(["small"])
    assert "Dolphin is open" in capsys.readouterr().out
    for names in ("plain", "small:-look.apps.dolphin"):
        cli.main([names])
        assert "Dolphin is open" not in capsys.readouterr().out
    del listed[0]
    cli.main(["small"])
    assert "Dolphin is open" not in capsys.readouterr().out


# ------------------------------------------------------------------ saving and showing


def test_a_saved_theme_brings_it_back(desktop):
    cli.main(["save", "mine"])
    assert (desktop / "dolphinrc").read_text() == OWN, "saving changes nothing"
    assert not switch.changed(store.find("mine"))
    cli.main(["small"])
    cli.main(["mine"])
    assert own(desktop) == "96" and own(desktop, "PlacesPanel", "IconSize") == "48" and usual(desktop) is None


def test_a_theme_saved_without_any_size_says_so(desktop):
    (desktop / "dolphinrc").write_text("[General]\nVersion=202\n")
    cli.main(["save", "none"])
    (desktop / "dolphinrc").write_text(OWN)
    cli.main(["none"])
    assert own(desktop) is None


def test_the_same_size_as_the_themes_is_no_change(desktop):
    """Dolphin notes it as soon as somebody has moved the slider there and back."""
    cli.main(["small"])
    (desktop / "dolphinrc").write_text("[IconsMode]\nPreviewSize=32\n")
    small = store.follow(store.find("small"))[0]
    assert DOLPHIN not in switch.changed(small)
    cli.main(["save", "same"])
    assert store.newest("same").parts[DOLPHIN].pointer.startswith("small@")
    (desktop / "dolphinrc").write_text("[IconsMode]\nPreviewSize=33\n")
    assert [c.old for c in switch.changed(small)[DOLPHIN]] == ["33"]


def test_what_is_shown(desktop, capsys):
    cli.main(["show", "small"])
    assert "icons 32 px" in capsys.readouterr().out
    cli.main(["show", "plain"])
    assert "your own size stays" in capsys.readouterr().out
    cli.main(["diff", "small", "large"])
    assert DOLPHIN in capsys.readouterr().out
    cli.main(["small"])
    (desktop / "dolphinrc").write_text(OWN)
    capsys.readouterr()
    cli.main(["status"])
    assert "look.apps.dolphin: 2 changes since small" in capsys.readouterr().out


# ------------------------------------------------------------------ from before


SIZES = {"IconsMode": {"PreviewSize": "96"}}
BEFORE = {
    COLOURS: [
        None, {}, {"from": "a@1"}, {"settings": {zoom.USUAL: SIZES}},
        {"settings": {"kdeglobals": {"G": {"k": "v"}}}, "package": "p"},
        {"settings": {"kdeglobals": {"G": {"k": "v"}}, zoom.USUAL: {**SIZES, "General": {"x": "y"}}}, "uses": ["b@2"]},
    ],
    REST: [
        None, {}, {"from": "a@1"}, {"from": "c@3"}, {"settings": {zoom.FILE: SIZES}},
        {"settings": {zoom.FILE: {"IconsMode": {"TextWidthIndex": "2"}}}},
        {"settings": {zoom.FILE: {"IconsMode": {"TextWidthIndex": "2", "PreviewSize": "64"}}}},
    ],
    "look.icons": [None, {"from": "a@1"}],
}  # fmt: skip


def test_what_is_stored_stays_what_it_was():
    """For everything that older versions of retheme could have stored: so no theme gets another hash."""
    for contents in itertools.product(*BEFORE.values()):
        before = {p: c for p, c in zip(BEFORE, contents, strict=True) if c is not None}
        parts, silent = zoom.apart(before)
        assert (DOLPHIN in parts) == bool({COLOURS, REST} & set(before))
        assert zoom.together(parts, silent) == before
        # and for what is new: reading it again gives the same
        for own in ({}, {"from": "a@1"}, {"settings": {zoom.FILE: SIZES}}, {"settings": {zoom.USUAL: SIZES}},
                    {"settings": {zoom.FILE: SIZES, zoom.USUAL: SIZES}}):  # fmt: skip
            whole = {p: c for p, c in parts.items() if p != DOLPHIN} | {DOLPHIN: own}
            assert zoom.apart(zoom.together(whole)) == (whole, ())
        without = {p: Content.read(c, "", None) for p, c in parts.items() if p != DOLPHIN}
        lacking = Layer("x", without)
        assert DOLPHIN not in Layer.parse(lacking.dump()).parts
        assert Layer.parse(lacking.dump()).digest() == lacking.digest()
        if DOLPHIN in parts and "lacks" not in lacking.body():  # older versions read nearly the same
            assert "from" not in zoom.apart(lacking.body()["parts"])[0][DOLPHIN]


def test_a_theme_without_the_part_leaves_the_others_size(desktop, tmp_path):
    cli.main(["large"])
    (desktop / "dolphinrc").write_text("")
    cli.main(["save", "both:look"])
    cli.main(["save", "colours:look.colors"])
    cli.main(["save", "both:look,-look.apps.dolphin"])
    assert DOLPHIN not in store.newest("colours").parts and DOLPHIN not in store.newest("both").parts
    assert len(store.versions("both")) == 2, "the second is not the same, although all it has is"
    cli.main(["small", "colours"])
    assert usual(desktop) == "32" and state.loaded()[COLOURS].startswith("colours@")
    for name, number in (("small:look.colors", archive.SINGLE), ("both", archive.TITLED)):
        cli.main(["export", name, "--file", str(tmp_path / f"{number}.retheme")])
        with archive.opened(tmp_path / f"{number}.retheme") as pack:
            assert DOLPHIN not in pack.main[0].parts and pack.about["format"] == number


def test_all_of_dolphin_saved_before_brings_its_sizes_back(desktop):
    v = theme("backup", "32", **{REST: {"settings": {zoom.FILE: {"IconsMode": {"PreviewSize": "80", "x": "y"}}}}})
    assert v.digest() == v.hash and DOLPHIN not in v.body()["parts"]
    cli.main(["backup"])
    assert own(desktop) == "80" and own(desktop, "IconsMode", "x") == "y" and usual(desktop) == "32"


@pytest.mark.parametrize(("noted", "after"), [(True, "80"), (False, "96")])
def test_an_undo_step_from_before(desktop, noted, after):
    """0.6 noted the sizes in the step if they were about to go; else they stay as they are."""
    cli.main(["small"])
    (desktop / "dolphinrc").write_text(OWN)
    cli.main(["large"])
    file = state.undo_entries()[0] / "theme.json"
    data = json.loads(file.read_text())
    sizes = data["parts"].pop(DOLPHIN)["settings"]
    data["parts"][COLOURS]["settings"][zoom.USUAL] = sizes[zoom.USUAL]
    file.write_text(json.dumps(data))
    if noted:
        (file.parent / zoom.NOTE).write_text('[["IconsMode", "PreviewSize", "80"]]\n')
    else:
        (desktop / "dolphinrc").write_text(OWN)
    cli.main(["undo"])
    assert own(desktop) == after and usual(desktop) == "32"


# ------------------------------------------------------------------ packs


def test_packs_say_if_they_need_this_version(desktop, tmp_path, monkeypatch):
    cli.main(["save", "mine"])
    for name, number in (("small", archive.SINGLE), ("mine", archive.TITLED)):
        file = tmp_path / f"{name}.retheme"
        cli.main(["export", name, str(file)])
        with archive.opened(file) as pack:
            assert pack.about["format"] == number
            assert pack.main[0].digest() == pack.main[0].hash == store.newest(name).hash
            assert DOLPHIN in pack.main[0].parts


def test_the_short_name_has_two_meanings(desktop):
    with pytest.raises(choose.ChoiceError, match="look.apps.dolphin or apps.dolphin"):
        choose.choose("small:dolphin", config.read())


def test_only_true_and_false(home):
    assert config.parse("").load == ()
    assert config.parse("reset_zoom = false").load[0].exclude == (DOLPHIN,)
    assert "reset_zoom" not in config.default()
    with pytest.raises(config.ConfigError, match="true or false"):
        config.parse('reset_zoom = "no"')


def test_no_theme_from_here_is_stored_differently(home):
    layer = Layer("new", {COLOURS: Content({"kdeglobals": {"General": {"ColorScheme": "x"}}}),
                          DOLPHIN: Content({zoom.USUAL: SIZES})})  # fmt: skip
    assert layer.body()["parts"][COLOURS]["settings"][zoom.USUAL] == SIZES
    assert DOLPHIN not in layer.body()["parts"] and paths.state()
