"""Versions of themes, and themes that depend on others."""

import json

import pytest

import packs
from retheme import choose, cli, compare, config, paths, state, store, switch
from retheme.kconfig import KFile
from retheme.layers import Content, Layer, Ref


@pytest.fixture
def desktop(home, complete):
    folder = home / ".config"
    folder.mkdir()
    (folder / "kdeglobals").write_text("[Icons]\nTheme=mine\n\n[General]\nfont=Mine,10\n")
    return folder


def theme(name, icons=None, font=None):
    parts = {}
    if icons:
        parts["look.icons"] = Content({"kdeglobals": {"Icons": {"Theme": icons}}})
    if font:
        parts["look.fonts.interface"] = Content({"kdeglobals": {"General": {"font": font}}})
    store.add(Layer(name, parts))
    return store.newest(name)


def icons():
    return KFile.read(paths.config() / "kdeglobals").get("Icons", "Theme")


# ------------------------------------------------------------------ versions


def test_the_same_content_has_the_same_hash(home, monkeypatch):
    here = theme("a", icons=f"{home}/x")
    monkeypatch.setenv("HOME", str(home / "other"))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / "elsewhere"))
    there = theme("b", icons=f"{home}/other/x")
    assert here.hash == there.hash
    assert there.value("kdeglobals", "Icons", "Theme") == f"{home}/other/x"
    assert here.family != there.family and len(here.family) == 16


def test_a_version_can_be_named(desktop):
    first, second, third = (theme("a", icons=x) for x in "123")
    assert store.find("a").hash == third.hash
    assert store.find("a", "-1").hash == second.hash and store.find("a", "-2").hash == first.hash
    assert store.find("a", first.hash[:4]).hash == first.hash
    for bad, why in (("-3", "only 3 versions"), ("abc", "at least 4"), ("ffff", "has no version ffff")):
        with pytest.raises(store.StoreError, match=why):
            store.find("a", bad)
    cli.main(["a@-1"])
    assert icons() == "2" and switch.loaded()["look.icons"] == str(second.ref)
    cli.main([f"a@{first.hash[:8]}:icons"])
    assert icons() == "1"
    with pytest.raises(SystemExit, match="see: retheme versions a"):
        cli.main(["a@ffff"])
    with pytest.raises(SystemExit, match="leave out the @"):
        cli.main(["save", "a@1234"])


def test_two_versions_that_begin_the_same(desktop, monkeypatch):
    made = iter(["abcd1" + "0" * 59, "abcd2" + "0" * 59])
    monkeypatch.setattr(Layer, "digest", lambda self: next(made))
    theme("a", icons="1"), theme("a", icons="2")
    with pytest.raises(store.StoreError, match="abcd could be a@abcd200 or a@abcd100"):
        store.find("a", "abcd")
    assert store.find("a", "abcd1").value("kdeglobals", "Icons", "Theme") == "1"


def test_a_version_can_go_on_top_always(desktop):
    old = theme("a", icons="1")
    theme("a", icons="2"), theme("b", icons="3")
    config.file().parent.mkdir()
    config.file().write_text(f'always = ["a@{old.hash[:6]}"]\n')
    cli.main(["b"])
    assert icons() == "1"
    assert compare.unneeded(compare.always_refs(config.read())) == []
    assert [v.hash for v in compare.unneeded([])] == []


def test_damage_is_found(desktop, capsys):
    v, _ = packs.install("grid")
    assert store.damage(v) == []
    scheme = next((v.folder / "kde/data/color-schemes").iterdir())
    scheme.write_text("x")
    assert store.damage(v) == [f"data/color-schemes/{scheme.name}"]
    a = theme("a", icons="1")
    text = (a.folder / "theme.json").read_text()
    (a.folder / "theme.json").write_text(text.replace('"1"', '"2"'))
    with pytest.raises(SystemExit) as stop:
        cli.main(["check"])
    out = capsys.readouterr().out
    assert stop.value.code == 1 and out.count("damaged") == 2 and "2 errors" in out


# ------------------------------------------------------------------ dependencies


@pytest.fixture
def mine(desktop):
    """A theme with its own font and the icons of another."""
    base = theme("base", icons="base")
    cli.main(["base"])
    cli.main(["save", "mine:icons,fonts.interface"])
    return base, store.newest("mine")


def test_what_a_theme_left_is_stored_as_a_pointer(mine):
    base, v = mine
    assert v.parts["look.icons"].pointer == str(base.ref)
    assert v.parts["look.fonts.interface"].settings and not v.parts["look.fonts.interface"].pointer
    assert store.links(v) == {base.ref: ["look.icons"]}
    whole, trouble = store.follow(v)
    assert whole.value("kdeglobals", "Icons", "Theme") == "base" and not trouble
    cli.main(["save", "mine:icons,fonts.interface"])
    assert len(store.versions("mine")) == 1, "loaded and saved again it is the same"


def test_what_was_changed_since_is_stored_as_it_is(mine):
    f = KFile.read(paths.config() / "kdeglobals")
    f.set("Icons", "Theme", "other")
    f.write(paths.config() / "kdeglobals")
    cli.main(["save", "mine:icons,fonts.interface"])
    v = store.newest("mine")
    assert not store.links(v) and v.value("kdeglobals", "Icons", "Theme") == "other"


def test_a_new_version_does_not_need_the_old_one(mine):
    cli.main(["mine"])
    f = KFile.read(paths.config() / "kdeglobals")
    f.set("Icons", "Theme", "other")
    f.write(paths.config() / "kdeglobals")
    cli.main(["save", "mine:icons,fonts.interface"])
    assert not store.links(store.newest("mine")), "its own font is stored, not pointed to"
    base = mine[0]
    cli.main(["base"])
    cli.main(["mine@-1"])
    cli.main(["save", "third:icons,fonts.interface"])
    third = store.links(store.newest("third"))
    assert third == {base.ref: ["look.icons"], mine[1].ref: ["look.fonts.interface"]}


def test_removing_what_is_needed(mine, capsys):
    base, v = mine
    with pytest.raises(SystemExit, match=f"{base.ref.short} is needed by .*{v.ref.short}"):
        cli.main(["remove", "base"])
    assert store.newest("base")
    cli.main(["remove", "base", "--force"])
    assert not store.newest("base")
    with pytest.raises(SystemExit, match=f"{base.ref.short} is gone"):
        cli.main(["mine"])
    cli.main(["mine", "--force"])
    capsys.readouterr()
    with pytest.raises(SystemExit):
        cli.main(["check", "mine"])
    assert "install it again, or remove what needs it" in capsys.readouterr().out
    cli.main(["remove", "mine", "--force"])
    assert store.names() == []


def test_a_theme_and_what_needs_it_go_together(mine):
    switch.set_loaded(dict.fromkeys(switch.loaded()))
    cli.main(["remove", "base", "mine"])
    assert store.names() == []


def test_a_newer_version_stands_in(mine, capsys):
    base, v = mine
    new = theme("base", icons="new")
    cli.main(["remove", base.ref.short, "--force"])
    capsys.readouterr()
    cli.main(["mine"])
    said = capsys.readouterr()
    assert f"{base.ref.short} is gone, {new.ref.short} is used" in said.err
    assert "retheme save mine" in said.out and icons() == "new"
    cli.main(["save", "mine:icons,fonts.interface"])
    assert store.links(store.newest("mine")) == {new.ref: ["look.icons"]}
    assert len(store.versions("mine")) == 2


def test_undo_steps_need_their_versions(desktop, home):
    old, _ = packs.install("win95")
    cli.main(["win95"])
    theme("a", icons="1", font="A,10")
    cli.main(["a"])
    assert "undo step 1" in store.reasons()[old.ref]
    switch.set_loaded(dict.fromkeys(switch.loaded()))
    store.add(Layer("win95", old.parts, "builtin", "x", assets={}, family=old.family))
    store.tidy()
    assert not list((home / ".local/share/aurorae/themes").glob("*"))
    assert compare.unneeded([]) == []
    cli.main(["undo"])
    assert (home / f".local/share/aurorae/themes/Retheme-win95-{old.hash[:7]}").exists()


def test_redo_steps_need_their_versions(desktop, home, capsys):
    old, _ = packs.install("win95")
    cli.main(["win95"])
    cli.main(["undo"])
    assert store.reasons()[old.ref] == ["redo step 1"]
    store.add(Layer("win95", old.parts, "builtin", "x", assets={}, family=old.family))
    assert compare.unneeded([]) == [] and [v.ref for v in compare.unneeded([], undo=False)] == [old.ref]
    with pytest.raises(SystemExit, match="redo step 1"):
        cli.main(["remove", old.ref.short])
    store.tidy()
    cli.main(["redo"])
    assert (home / f".local/share/aurorae/themes/Retheme-win95-{old.hash[:7]}").exists()
    cli.main(["undo"])
    capsys.readouterr()
    cli.main(["clean", "--undo", "--yes"])
    said = capsys.readouterr().out
    assert "redo step 1" in said and "Deleted 1 version and 1 step of undo and redo" in said
    assert state.steps() == [] and not store.get(old.ref)


def test_cleaning_up(desktop, capsys, monkeypatch):
    for x in "123":
        theme("a", icons=x)
    base = theme("base", icons="old")
    cli.main(["base"])
    cli.main(["save", "mine:icons"])
    theme("base", icons="new")
    switch.set_loaded(dict.fromkeys(switch.loaded()))
    capsys.readouterr()
    with pytest.raises(SystemExit, match="add --yes"):
        monkeypatch.setattr("sys.stdin", open("/dev/null"))
        cli.main(["clean"])
    assert len(store.versions("a")) == 3
    cli.main(["clean", "--yes"])
    assert "Deleted 2 versions" in capsys.readouterr().out
    assert [v.value("kdeglobals", "Icons", "Theme") for v in store.versions("a")] == ["3"]
    assert store.get(base.ref), "mine needs it"
    cli.main(["clean"])
    assert "nothing to clean up" in capsys.readouterr().out


def test_cleaning_up_the_undo_steps(desktop, capsys, monkeypatch):
    old = theme("a", icons="1")
    cli.main(["a"])
    theme("a", icons="2")
    cli.main(["a"])
    undo = state.undo_folder()
    step = max(undo.iterdir())  # the desktop as the older version left it, with a change of the user's
    content = Layer.load(step)
    content.parts["look.icons"].uses = [str(old.ref)]
    content.save(step)
    capsys.readouterr()
    cli.main(["clean"])
    said = capsys.readouterr().out
    assert "1 more version only needed by undo and redo steps: retheme clean --undo" in said and store.get(old.ref)
    with pytest.raises(SystemExit, match="add --yes"):
        monkeypatch.setattr("sys.stdin", open("/dev/null"))
        cli.main(["clean", "--undo"])
    said = capsys.readouterr().out
    assert "undo step 1" in said and "undo step 2" in said and "only copy" in said and old.ref.short in said
    assert len(state.undo_entries()) == 2 and store.get(old.ref)
    cli.main(["clean", "--undo", "--yes"])
    assert "Deleted 1 version and 2 steps of undo and redo" in capsys.readouterr().out
    assert state.undo_entries() == [] and [v.value("kdeglobals", "Icons", "Theme") for v in store.every()] == ["2"]
    cli.main(["clean", "--undo"])
    assert "nothing to clean up" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="nothing to undo"):
        cli.main(["undo"])


def test_fonts_and_pictures_are_a_dependency_wherever_they_are_named(desktop):
    """The clock's font, and the picture of the menu's button."""
    win95, _ = packs.install("win95")
    (desktop / "Code/User").mkdir(parents=True)
    (desktop / "Code/User/settings.json").write_text("""{"editor.fontFamily": "'Retheme W95FA', monospace"}""")
    picture = next(paths.place(n) for n in store.register() if n.endswith("start.svg"))
    (desktop / "plasma-org.kde.plasma.desktop-appletsrc").write_text(
        f"[Containments][1]\nplugin=org.kde.panel\n\n[Containments][1][Applets][2][Configuration][General]\nicon={picture}\n")
    cli.main(["save", "mine:vscode,panels,icons"])
    assert {p: c.uses for p, c in store.newest("mine").parts.items()} == {
        "look.apps.vscode": [str(win95.ref)], "panels": [str(win95.ref)], "look.icons": []}


def test_files_a_setting_names_are_a_dependency(desktop):
    """Not only whole parts: the user's own font settings with a font of a retheme theme."""
    amiga, _ = packs.install("amiga")
    cli.main(["amiga"])
    f = KFile.read(paths.config() / "kvantum.kvconfig")
    f = KFile.read(paths.config() / "kdeglobals")
    f.set("General", "AccentColor", "1,2,3")
    f.write(paths.config() / "kdeglobals")
    cli.main(["save", "mine:look.colors"])
    v = store.newest("mine")
    assert not v.parts["look.colors"].pointer and v.parts["look.colors"].uses == [str(amiga.ref)]
    newer = Layer("amiga", amiga.parts, "builtin", "x", assets=dict(list(amiga.assets.items())[:-1]))
    names = {"data/color-schemes/RethemeAmiga-@VERSION@.colors": "",
             "data/plasma/look-and-feel/org.retheme.amiga-@VERSION@/metadata.json": ""}  # fmt: skip
    whole = store.renamed(v.parts["look.colors"], Layer("amiga", {}, assets=names, hash="f" * 64))
    assert whole.settings["kdeglobals"]["General"]["ColorScheme"] == "RethemeAmiga-fffffff"
    assert whole.package == "org.retheme.amiga-fffffff" and newer.assets


def test_names_of_themes_that_begin_the_same():
    names = ("Retheme-apple2", "RethemeApple2", "org.retheme.apple2")
    new = Layer("apple2", {}, assets={f"data/x/{n}-@VERSION@": "" for n in names}, hash="f" * 64)
    old = Content({"x": {"y": {"a": "Retheme-apple2_amber", "b": "Retheme-apple2-1234567-dolphin",
                               "c": "RethemeApple2Amber", "d": "Retheme-apple2.profile"}}})  # fmt: skip
    assert store.renamed(old, new).settings["x"]["y"] == {
        "a": "Retheme-apple2_amber", "b": "Retheme-apple2-fffffff-dolphin",
        "c": "RethemeApple2Amber", "d": "Retheme-apple2.profile"}  # fmt: skip


# ------------------------------------------------------------------ looking


def out(capsys, *args):
    capsys.readouterr()
    cli.main(list(args))
    return capsys.readouterr().out


def test_versions_deps_and_diff(mine, capsys):
    base, v = mine
    new = theme("base", icons="new")
    text = out(capsys, "versions", "base")
    assert "changed: look.icons" in text and f"needed by {v.ref.short}" in text
    assert text.index(new.ref.short) < text.index(base.ref.short)
    text = out(capsys, "deps", "mine")
    assert f"{base.ref.short}   look.icons" in text
    assert v.ref.short in out(capsys, "deps", base.ref.short, "--reverse")
    assert "no other theme" in out(capsys, "deps", "base")
    assert "[Icons] Theme: base → new" in out(capsys, "diff", "base@-1", "base")
    assert "are the same" in out(capsys, "diff", "base", new.ref.short)
    assert "[Icons] Theme: new → base" in out(capsys, "diff", "base"), "the desktop now"
    assert "look.fonts.interface: only" in out(capsys, "diff", "base", "mine")
    assert f"from {base.ref.short}" in out(capsys, "show", "mine")
    text = out(capsys, "check", "mine")
    assert f"{base.ref.short} is not the newest base" in text and "1 note" in text
    data = json.loads(out(capsys, "deps", "mine", "--json"))
    assert data["below"] == [{"name": base.ref.short, "below": []}]
    assert json.loads(out(capsys, "versions", "base", "--json"))[1]["needed_by"]
    assert json.loads(out(capsys, "check", "--json"))


def test_a_new_build_differs_only_in_what_changed(desktop, monkeypatch):
    old, _ = packs.install("win95")
    new, _ = packs.install("win95", packs.NEW_PROFILE)
    found = compare.differences(store.follow(old)[0], store.follow(new)[0])
    assert {p: [c.key for c in cs] for p, cs in found.items()} == {
        "look.apps.konsole": ["data/konsole/Retheme-win95.profile"]}  # fmt: skip


def test_problems_in_the_configuration(desktop, capsys):
    config.file().parent.mkdir()
    config.file().write_text('always = ["gone"]\n[[load]]\nthemes = "nobody"\nexclude = ["fonts"]\n')
    with pytest.raises(SystemExit):
        cli.main(["check"])
    text = capsys.readouterr().out
    assert "always: no theme called gone" in text and "matches none of your themes" in text
    config.file().write_text("always = 1")
    with pytest.raises(SystemExit):
        cli.main(["check"])
    assert "must be a list" in capsys.readouterr().out


def test_old_commands_say_what_to_use():
    for old, new in ((["delete", "x"], "remove x"), (["uninstall"], "remove --default")):
        with pytest.raises(SystemExit, match=f"retheme {new}$"):
            cli.main(old)
    assert choose.split("a@-1:look") == ("a", "-1", "look") and Ref.parse("a").hash == ""


def test_a_wallpaper_of_a_version_that_is_not_in_place_is_not_missing(home):
    from retheme.layers import Wallpaper

    packs.install("amiga")
    v = store.newest("amiga")
    picture = paths.data() / "wallpapers" / f"Retheme-amiga-{v.hash[:7]}"
    step = Layer("undo", {"look.wallpaper": Content(wallpapers=[
        Wallpaper(0, "org.kde.image", {"Image": f"file://{picture}/"})])})  # fmt: skip
    store.note_uses(step)
    assert step.parts["look.wallpaper"].uses == [str(v.ref)]
    store._unplace(v.ref)
    assert not picture.exists() and store.missing(step) == []
    store.provide(step)
    assert picture.exists()
    step.parts["look.wallpaper"].uses = []
    store._unplace(v.ref)
    assert [t.part for t in store.missing(step)] == ["look.wallpaper"]
