"""Themes that no longer depend on others."""

import json

import pytest

import packs
from retheme import archive, cli, compare, paths, source, state, store
from retheme.kconfig import KFile
from retheme.layers import Content, Layer, Ref


@pytest.fixture
def mine(home, complete, capsys):
    """win95 with the colours of amiga and icons of the user's own, saved."""
    packs.install("win95"), packs.install("amiga")
    (home / ".config").mkdir(exist_ok=True)
    cli.main(["win95", "amiga:colors"])
    f = KFile.read(paths.config() / "kdeglobals")
    f.set("Icons", "Theme", "Own")
    f.write(paths.config() / "kdeglobals")
    cli.main(["save", "mine:look"])
    capsys.readouterr()
    return store.newest("mine")


def files(home):
    return {str(p.relative_to(home)) for top in (".local/share", ".config") for p in (home / top).rglob("*")
            if p.is_file() and "/retheme/themes/" not in str(p)}  # fmt: skip


def problems(v):
    """What is missing with nothing but this version's own files."""
    whole, trouble = store.follow(v)
    with store.visible(whole):
        needs = [n for n in store.assets.needs(whole) if not n.found and "etheme" in n.name]
    return [str(t.text) for t in trouble] + [str(n) for n in needs if n.what != "font"]


def test_a_baked_theme_stands_alone(mine, home, capsys):
    win95, amiga = store.newest("win95"), store.newest("amiga")
    assert set(store.links(mine)) == {win95.ref, amiga.ref}
    cli.main(["bake", "mine"])
    said = capsys.readouterr().out
    v = store.newest("mine")
    assert f"Baked {mine.ref.short} as {v.ref.short}" in said and f"from {amiga.ref.short}: look.colors\n" in said
    assert store.links(v) == {} and store.damage(v) == [] and v.family == mine.family
    assert v.baked["look.colors"] == str(amiga.ref) and v.baked["look.fonts.titles"] == str(win95.ref)
    assert "look.icons" not in v.baked and v.origin == source.SNAPSHOT
    # the same look, but for the names
    a, b = store.follow(mine)[0], store.follow(v)[0]
    changed = compare.differences(a, b)
    assert set(changed) <= {"look.apps.konsole"}, changed
    # what it says is in the way
    line = next(x for x in said.splitlines() if x.startswith(f"{win95.ref.short} is still needed by"))
    assert mine.ref.short in line and "the desktop now" in line and "go with: retheme clean\n" in said
    cli.main(["mine"])
    with pytest.raises(SystemExit, match=r"needed by the desktop now \(look.wallpaper, .*menubar\), undo step 1"):
        cli.main(["remove", "win95"])
    state.set_loaded({p: None for p, text in state.loaded().items() if "mine" not in text})
    cli.main(["clean", "--undo", "--yes"]), cli.main(["remove", "win95", "amiga"])
    assert store.names() == ["mine"] and problems(v) == []
    kept = files(home)
    assert any(f.endswith("Retheme-W95FA.ttf") for f in kept) and any("LICENSE-OFL" in f for f in kept)
    assert f".local/share/color-schemes/RethemeAmiga-{v.hash[:7]}.colors" in kept
    assert not any("RethemeWin95" in f or "Topaz" in f for f in kept), "only what it uses"
    capsys.readouterr()
    cli.main(["status"])
    assert "changed" not in capsys.readouterr().out
    cli.main(["remove", "mine", "--force"])
    assert store.register() == {}


def test_only_some_parts(mine):
    win95, amiga = store.newest("win95"), store.newest("amiga")
    cli.main(["bake", "mine:colors"])
    v = store.newest("mine")
    assert list(v.parts) == list(mine.parts) and set(store.links(v)) == {win95.ref}
    assert {n.split("/")[1] for n in v.assets} == {"color-schemes", "plasma"}
    assert v.parts["look.colors"].pointer == "" and v.parts["look.fonts.fixed"].pointer == str(win95.ref)
    # the rest later; what it has of its own by then stays
    cli.main(["bake", "mine:fonts"])
    w = store.newest("mine")
    assert set(v.assets.items()) < set(w.assets.items()) and "data/fonts/retheme/Retheme-W95FA.ttf" in w.assets
    assert store.links(w)[win95.ref] and "look.fonts.fixed" not in store.links(w)[win95.ref]
    cli.main(["bake", "mine"])
    assert store.links(store.newest("mine")) == {}


def test_nothing_to_do(mine, capsys):
    cli.main(["bake", "mine:icons"])
    assert f"look.icons of {mine.ref.short} depends on no other theme" in capsys.readouterr().out
    cli.main(["bake", "mine"])
    cli.main(["bake", "mine"])
    assert "there is nothing to bake" in capsys.readouterr().out and len(store.versions("mine")) == 2


def test_baking_twice_gives_the_same(mine):
    cli.main(["bake", "mine"])
    first = store.newest("mine")
    store.remove([first.ref])
    cli.main(["bake", "mine"])
    assert store.newest("mine").hash == first.hash


def test_saving_over_a_baked_theme(mine, home, capsys):
    cli.main(["bake", "mine"]), cli.main(["mine"])
    baked = store.newest("mine")
    cli.main(["save", "mine:look"])
    f = KFile.read(paths.config() / "kdeglobals")
    f.set("Icons", "Theme", "Other")
    f.write(paths.config() / "kdeglobals")
    cli.main(["save", "mine:look"])
    v = store.newest("mine")
    assert v.hash != baked.hash and set(store.links(v)) == {baked.ref}
    capsys.readouterr()
    cli.main(["status"])
    assert "changed" not in capsys.readouterr().out
    cli.main(["clean", "--undo", "--yes"])
    assert store.get(baked.ref) and problems(v) == [], "its files are in the older version"
    assert f".local/share/color-schemes/RethemeAmiga-{baked.hash[:7]}.colors" in files(home)
    cli.main(["check", "mine"])
    assert "not the newest" not in capsys.readouterr().out
    # baked again, it needs no older one
    cli.main(["bake", "mine"]), cli.main(["mine"]), cli.main(["clean", "--undo", "--yes"])
    assert [x.ref for x in store.versions("mine")] == [store.newest("mine").ref] and problems(store.newest("mine")) == []
    assert store.newest("mine").assets == baked.assets


def test_a_name_of_its_own(mine, capsys):
    for args, why in (
        (["win95"], "win95 was installed .* --name"), (["mine", "win95", "--name", "x"], "single theme"),
        (["mine", "--name", "win95"], "cannot be changed"), (["mine", "--name", "mine"], "already"),
        (["mine", "mine:icons"], "only once"), (["nope"], "no theme called nope"), (["mine:panels"], "has no panels"),
    ):  # fmt: skip
        with pytest.raises(SystemExit, match=why):
            cli.main(["bake", *args])
    assert store.names() == ["amiga", "mine", "win95"] and len(store.versions("mine")) == 1
    cli.main(["bake", "mine", "--name", "alone"])
    v = store.newest("alone")
    assert store.links(v) == {} and v.family != mine.family and v.title == "alone"
    assert len(store.versions("mine")) == 1
    profile = next(v.folder / "kde" / n for n in v.assets if n.endswith(".profile"))
    assert v.family[:8] in profile.name and "(alone)" in profile.read_text()
    assert v.parts["look.apps.konsole"].settings["konsolerc"]["Desktop Entry"]["DefaultProfile"] == profile.name
    scheme = KFile.read(profile).get("Appearance", "ColorScheme")
    assert (profile.parent / f"{scheme}.colorscheme").exists()
    # an older version would become the newest
    cli.main(["bake", "mine"])
    with pytest.raises(SystemExit, match="not the newest version"):
        cli.main(["bake", f"mine@{mine.hash[:7]}"])
    # and one of a baked one: only the new name is left
    cli.main(["save", "third:look"])
    store.add(Layer("third", {p: Content(pointer=str(v.ref)) for p in v.parts}))
    cli.main(["bake", "third"])
    third = store.newest("third")
    profile = next(third.folder / "kde" / n for n in third.assets if n.endswith(".profile"))
    assert "(third)" in profile.read_text() and "(alone)" not in profile.read_text()
    assert third.family[:8] in profile.name and v.family[:8] not in profile.name


def test_two_versions_of_the_same_theme(home, complete):
    """The wallpaper of one and the lock screen of another: files with the same names."""
    old, _ = packs.install("win95")
    picture = "data/wallpapers/Retheme-win95-@VERSION@/metadata.json"
    new, _ = packs.install("win95", {picture: b'{"new": "-@VERSION@"}'})
    store.add(Layer("mine", {"look.wallpaper": Content(pointer=str(old.ref)),
                             "look.lockscreen": Content(pointer=str(new.ref))}))  # fmt: skip
    cli.main(["bake", "mine"])
    v = store.newest("mine")
    assert store.damage(v) == [] and problems(v) == []
    wall = v.parts["look.wallpaper"].wallpapers[0].config["Image"]
    lock = str(v.parts["look.lockscreen"].settings)
    assert f"Retheme-win95_b-{v.hash[:7]}/" in wall and f"Retheme-win95-{v.hash[:7]}/" in lock
    data = paths.data() / "wallpapers"
    assert json.loads((data / f"Retheme-win95-{v.hash[:7]}/metadata.json").read_text())["new"] == f"-{v.hash[:7]}"
    assert "new" not in (data / f"Retheme-win95_b-{v.hash[:7]}/metadata.json").read_text()


def test_a_lost_theme_cannot_be_baked(home, complete):
    store.add(Layer("mine", {"look.icons": Content(pointer=f"gone@{'a' * 64}")}))
    with pytest.raises(SystemExit, match="mine@.* is not complete: gone@aaaaaaa is gone"):
        cli.main(["bake", "mine"])
    assert len(store.versions("mine")) == 1


def test_removing_says_how_to_do_without(mine):
    with pytest.raises(SystemExit) as error:
        cli.main(["remove", "win95"])
    assert "To make mine independent: retheme bake mine" in str(error.value)
    assert "clean --undo" not in str(error.value)
    cli.main(["win95"])
    cli.main(["bake", "mine"])
    state.set_loaded(dict.fromkeys(state.loaded()))
    with pytest.raises(SystemExit) as error:
        cli.main(["remove", "win95"])
    said = str(error.value)
    assert "retheme bake" not in said and "go with: retheme clean\n" in said


def test_a_baked_theme_on_another_computer(mine, tmp_path, monkeypatch, capsys):
    cli.main(["bake", "mine"])
    v = store.newest("mine")
    for what, name in (("mine", "all"), ("mine:colors", "some")):
        cli.main(["export", what, "--file", str(tmp_path / f"{name}.retheme")])
    assert "depends on" not in capsys.readouterr().out
    monkeypatch.setenv("HOME", str(tmp_path / "second"))
    cli.main(["import", str(tmp_path / "all.retheme")])
    there = store.newest("mine")
    assert there.hash == v.hash and there.baked == v.baked and store.damage(there) == [] and problems(there) == []
    monkeypatch.setenv("HOME", str(tmp_path / "third"))
    cli.main(["import", str(tmp_path / "some.retheme")])
    there = store.newest("mine")
    assert list(there.parts) == ["look.colors"] and store.damage(there) == [] and problems(there) == []
    assert {n.split("/")[1] for n in there.assets} == {"color-schemes", "plasma"}


def test_what_it_still_needs_can_have_another_name_there(mine, tmp_path, monkeypatch):
    base = Layer("base", {"look.icons": Content({"kdeglobals": {"Icons": {"Theme": "X"}}})})
    store.add(base)
    win95 = store.newest("win95")
    store.add(Layer("both", {"look.icons": Content(pointer=str(base.ref)), "look.colors": Content(pointer=str(win95.ref))}))
    cli.main(["bake", "both:colors"])
    v = store.newest("both")
    assert v.assets and set(store.links(v)) == {base.ref}
    archive.export(v, tmp_path / "both.retheme")
    monkeypatch.setenv("HOME", str(tmp_path / "second"))
    store.add(Layer("base", {"look.icons": Content({"kdeglobals": {"Icons": {"Theme": "Y"}}})}))
    cli.main(["import", str(tmp_path / "both.retheme")])
    there = store.newest("both")
    assert [r.name for r in store.links(there)] == ["base-for-both"]
    assert store.damage(there) == [] and problems(there) == [] and there.hash != v.hash
    assert store.follow(there)[0].value("kdeglobals", "Icons", "Theme") == "X"


def test_an_installed_theme_under_a_name_of_its_own(home, complete):
    """One that depends on another, from elsewhere."""
    win95, _ = packs.install("win95")
    v = Layer("cool", {"look.colors": Content(pointer=str(win95.ref)),
                       "look.icons": Content({"kdeglobals": {"Icons": {"Theme": "X"}}})}, "https://example.org/c.zip")  # fmt: skip
    store.add(v)
    cli.main(["bake", "cool", "--name", "mycool"])
    new = store.newest("mycool")
    assert new.origin == source.SNAPSHOT and store.links(new) == {}
    assert new.baked == {"look.colors": str(win95.ref), "look.icons": str(Ref("cool", v.hash))}
