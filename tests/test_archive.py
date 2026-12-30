"""Exporting snapshots and importing them on another computer (another home)."""

import hashlib
import io
import json
import tarfile

import pytest

import packs
from retheme import archive, assets, cli, paths, store, switch
from retheme.layers import Content, Wallpaper, capture
from retheme.parts import PARTS, within


def write(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@pytest.fixture
def move(tmp_path, monkeypatch):
    """Go to another home; returns the archive's path in the first one."""

    def go(name="second"):
        monkeypatch.setenv("HOME", str(tmp_path / name))
        (tmp_path / name).mkdir(exist_ok=True)

    return go


@pytest.fixture
def look(tmp_path, monkeypatch, move):
    """A saved look whose themes, icons, font and picture are in the first home."""
    move("first")
    home = tmp_path / "first"
    data, config = paths.data(), paths.config()
    write(config / "kdeglobals", "[General]\nColorScheme=Mine\nfont=My Sans,10\n"
          "fixed=Hack,10\n[Icons]\nTheme=Mine-dark\n[KDE]\nwidgetStyle=kvantum\n"
          f"[Recent]\nplace=file://{home}/Work\nother={home}2/x\n")  # fmt: skip
    write(config / "Kvantum/kvantum.kvconfig", "[General]\ntheme=Glass\n\n[Applications]\nPlain=dolphin\n")
    write(config / "Kvantum/Glass/Glass.svg", "<svg/>")
    write(config / "Kvantum/Plain/Plain.svg", "<svg/>")
    write(config / "Kvantum/Unused/Unused.svg")
    write(data / "color-schemes/Mine.colors", "[General]\n")
    write(data / "icons/Mine-dark/index.theme", "[Icon Theme]\nInherits=Mine,elsewhere,hicolor\n")
    write(data / "icons/Mine/index.theme", "[Icon Theme]\nInherits=Mine-dark\n")
    write(data / "icons/Mine/16/a.svg", "a")
    (data / "icons/Mine/16/b.svg").symlink_to("a.svg")
    (data / "icons/Mine/16/gone.svg").symlink_to("nowhere.svg")
    (data / "icons/Mine/16/loop").symlink_to(".")
    (data / "icons/Mine-dark/16").symlink_to(data / "icons/Mine/16")
    write(home / "Pictures/outside.svg", "outside")
    (data / "icons/Mine/16/c.svg").symlink_to(home / "Pictures/outside.svg")
    write(data / "icons/Unused/index.theme")
    write(data / "icons/Linked/d.svg", "linked")
    (data / "icons/Mine/16/d.svg").symlink_to("../../Linked/d.svg")
    write(data / "fonts/m/MySans.ttf", "font")
    monkeypatch.setattr(assets, "font_files", lambda: {
        "My Sans": [assets.Face(f) for f in paths.data().glob("fonts/m/MySans.ttf")], "Hack": [assets.Face(home.parent / "usr/Hack.ttf")]})
    s = capture("mine", [p for p in PARTS if within(p, "look") or within(p, "apps")])
    s.parts["look.wallpaper"] = Content(wallpapers=[Wallpaper(0, "org.kde.image", {
        "Image": f"file://{write(home / 'Pictures/sea.jpg', 'sea')}"})])  # fmt: skip
    s.date = ""
    store.add(s)
    return s


def members(file):
    with tarfile.open(file) as tar:
        return {m.name: m for m in tar.getmembers()}


def test_only_what_the_look_uses_is_packed(look, tmp_path):
    report = archive.export(look, tmp_path / "x.retheme")
    inside = members(tmp_path / "x.retheme")
    assert "assets/data/icons/Mine-dark/index.theme" in inside
    assert "assets/data/icons/Mine/16/a.svg" in inside, "inherited icons"
    assert "assets/config/Kvantum/Glass/Glass.svg" in inside
    assert "assets/config/Kvantum/Plain/Plain.svg" in inside
    assert "assets/data/fonts/m/MySans.ttf" in inside
    assert f"themes/mine/{look.hash}/wallpaper-0.jpg" in inside
    assert not any("Unused" in name or "gone" in name for name in inside)
    assert all(not m.uname and not m.uid for m in inside.values())
    assert report.elsewhere == [], "Hack comes with every Plasma"
    assert not list(tmp_path.glob(".*.part"))


def test_only_the_weights_in_use_are_packed():
    faces = [assets.Face(f"{w}-{s}", w, s) for w in assets.WEIGHTS.values() for s in (0, 100, 110)]
    assert set(assets._faces(faces, set())) == {"80-0", "80-100", "200-0", "200-100"}
    assert "180-0" in assets._faces(faces, {600})
    assert assets._faces([assets.Face("v")], {400}) == ("v",), "a variable font"
    assert assets._faces([assets.Face("thin", 0)], {400}) == ("thin",), "better than none"


def test_links_stay_links_inside_and_become_files_otherwise(look, tmp_path):
    archive.export(look, tmp_path / "x.retheme")
    inside = members(tmp_path / "x.retheme")
    assert inside["assets/data/icons/Mine/16/b.svg"].linkname == "a.svg"
    assert inside["assets/data/icons/Mine-dark/16"].linkname == "../Mine/16"
    assert inside["assets/data/icons/Mine/16/c.svg"].isreg()
    assert inside["assets/data/icons/Mine/16/d.svg"].linkname == "../../Linked/d.svg"
    assert "assets/data/icons/Linked/d.svg" in inside
    assert "assets/data/icons/Mine/16/loop" not in inside


def test_the_home_folder_is_not_given_away(look, tmp_path):
    archive.export(look, tmp_path / "x.retheme")
    with tarfile.open(tmp_path / "x.retheme") as tar:
        text = tar.extractfile(f"themes/mine/{look.hash}/theme.json").read().decode()
    assert f"{tmp_path}/first/" not in text
    assert f"{tmp_path}/first2/x" in text or "Recent" not in text, "another folder, not the home"


def test_another_computer(look, tmp_path, move, capsys):
    cli.main(["export", "mine", str(tmp_path)])
    file = tmp_path / "mine.retheme"
    assert file.exists()
    move()
    cli.main(["import", str(file), "--name", "theirs", "--yes"])
    s = store.newest("theirs")
    assert s.hash == look.hash, "the same everywhere"
    assert s.name == "theirs" and s.origin == "file:mine.retheme" and s.value("kdeglobals", "Icons", "Theme") == "Mine-dark"
    assert (paths.data() / "icons/Mine-dark/16/b.svg").read_text() == "a"
    assert (paths.data() / "icons/Mine/16/c.svg").read_text() == "outside"
    assert (paths.config() / "Kvantum/Glass/Glass.svg").exists()
    assert (s.folder / s.wallpapers[0].copy).read_text() == "sea"
    assert s.wallpapers[0].config["Image"] == f"file://{tmp_path}/second/Pictures/sea.jpg"
    assert [p.name for p in paths.themes().iterdir()] == ["theirs"]
    assert not (paths.config() / "kdeglobals").exists(), "importing loads nothing"
    assert "Load it with: retheme theirs" in capsys.readouterr().out


def test_what_is_there_already_is_kept(look, tmp_path, move):
    archive.export(look, tmp_path / "x.retheme")
    move()
    own = write(paths.data() / "icons/Mine/index.theme", "their own")
    report = archive.restore(tmp_path / "x.retheme")
    assert own.read_text() == "their own" and not (own.parent / "16").exists()
    assert report.kept == ["data/icons/Mine"]
    again = archive.restore(tmp_path / "x.retheme")
    assert any("mine@" in x for x in again.kept) and len(store.versions("mine")) == 1


@pytest.fixture
def with_amiga(tmp_path, move, complete):
    """A theme that is mostly amiga, in the first home."""
    move("first")
    packs.install("amiga")
    cli.main(["amiga"])
    write(paths.config() / "breezerc", "[Common]\nOutlineIntensity=High\n")
    cli.main(["save", "mine:look"])
    return store.newest("mine")


def test_what_it_depends_on_comes_along(with_amiga, tmp_path, move):
    amiga = store.newest("amiga")
    report = archive.export(with_amiga, tmp_path / "x.retheme")
    assert report.themes == [amiga.ref.short]
    inside = members(tmp_path / "x.retheme")
    assert any(n.endswith("/LICENSE-OFL-1.1.txt") for n in inside), "fonts bring their licences"
    assert not any(n.startswith("assets/") for n in inside)
    move()
    report = archive.restore(tmp_path / "x.retheme")
    assert report.themes == [amiga.ref.short]
    assert store.names() == ["amiga", "mine"] and store.newest("amiga").origin == "file:x.retheme"
    assert (paths.data() / f"color-schemes/RethemeAmiga-{amiga.hash[:7]}.colors").exists()
    assert store.damage(store.newest("amiga")) == store.damage(store.newest("mine")) == []
    cli.main(["mine"])
    assert switch.current() == "mine"
    assert packs.install("amiga")[1] is False, "the same version as is built here"


def test_one_of_rethemes_own_themes_can_be_taken_along(with_amiga, tmp_path, move):
    amiga = store.newest("amiga")
    cli.main(["export", "amiga", str(tmp_path)])
    with pytest.raises(SystemExit, match="only be exported as a whole"):
        cli.main(["export", "amiga:look.colors", str(tmp_path / "y.retheme")])
    move()
    archive.restore(tmp_path / "amiga.retheme")
    assert store.newest("amiga").hash == amiga.hash and store.names() == ["amiga"]
    archive.restore(tmp_path / "amiga.retheme", "mine")
    assert store.newest("mine").hash == amiga.hash and store.damage(store.newest("mine")) == []
    cli.main(["remove", "amiga"])
    cli.main(["mine:all"])
    assert not store.missing(store.follow(store.newest("mine"))[0]), "its files are still there"


def test_only_some_parts_make_a_theme_of_their_own(with_amiga, tmp_path):
    cli.main(["export", "mine:look.breeze", str(tmp_path / "x.retheme")])
    assert not any("amiga" in n for n in members(tmp_path / "x.retheme"))
    with pytest.raises(archive.ArchiveError, match="another theme called mine"):
        archive.restore(tmp_path / "x.retheme")
    archive.restore(tmp_path / "x.retheme", "small")
    assert list(store.newest("small").parts) == ["look.breeze"]


def test_versions_of_the_same_theme_go_together(with_amiga, tmp_path, move):
    archive.export(with_amiga, tmp_path / "old.retheme")
    write(paths.config() / "breezerc", "[Common]\nOutlineIntensity=Low\n")
    cli.main(["save", "mine:look"])
    archive.export(store.newest("mine"), tmp_path / "new.retheme")
    move()
    for name in ("new", "old"):
        archive.restore(tmp_path / f"{name}.retheme")
    _, second = store.versions("mine")
    assert second.hash == with_amiga.hash, "in its place by date"


def test_another_theme_of_that_name_is_not_touched(with_amiga, tmp_path, move):
    archive.export(with_amiga, tmp_path / "x.retheme")
    move()
    cli.main(["save", "mine:look.icons"])
    own = store.newest("mine")
    with pytest.raises(SystemExit, match=r"another theme called mine \(saved here\); .* --name"):
        cli.main(["import", str(tmp_path / "x.retheme")])
    assert store.names() == ["mine"]
    cli.main(["import", str(tmp_path / "x.retheme"), "--name", "theirs", "--yes"])
    assert [v.hash for v in store.versions("mine")] == [own.hash]
    assert store.newest("theirs").hash == with_amiga.hash


def test_a_dependency_makes_way_for_another_theme_of_its_name(tmp_path, move, complete):
    move("first")
    write(paths.config() / "kdeglobals", "[Icons]\nTheme=theirs\n")
    cli.main(["save", "base:look.icons"])
    write(paths.config() / "breezerc", "[Common]\nOutlineIntensity=High\n")
    cli.main(["save", "mine:look.icons,look.breeze"])
    cli.main(["export", "mine", str(tmp_path)])
    move()
    write(paths.config() / "kdeglobals", "[Icons]\nTheme=ours\n")
    cli.main(["save", "base:look.icons"])
    report = archive.restore(tmp_path / "mine.retheme")
    assert report.notes == ["base is another theme here: added as base-for-mine"]
    mine = store.newest("mine")
    assert [r.name for r in store.links(mine)] == ["base-for-mine"]
    assert store.follow(mine)[0].value("kdeglobals", "Icons", "Theme") == "theirs"
    assert store.newest("base").value("kdeglobals", "Icons", "Theme") == "ours"


def tampered(file, change):
    """The archive with members changed."""
    with tarfile.open(file) as tar:
        content = [(m, tar.extractfile(m).read() if m.isreg() else b"") for m in tar.getmembers()]
    with tarfile.open(file, "w:gz") as tar:
        for m, data in content:
            data = change(m.name, data)
            m.size = len(data)
            tar.addfile(m, io.BytesIO(data))


def test_every_file_is_checked(with_amiga, tmp_path, move):
    archive.export(with_amiga, tmp_path / "x.retheme")
    tampered(tmp_path / "x.retheme",
             lambda name, data: data + b"//" if name.endswith("main.qml") else data)  # fmt: skip
    move()
    with pytest.raises(archive.ArchiveError, match=r"damaged: amiga@.*main\.qml"):
        archive.restore(tmp_path / "x.retheme")
    assert store.names() == []


def test_a_theme_can_only_bring_files_of_its_own(with_amiga, tmp_path, move):
    """Even if the hash is right, which anyone can work out."""
    for name in store.newest("amiga").assets:
        assert archive.OWN.fullmatch(name), name
    bad = "config/autostart/x.desktop"
    v = store.newest("mine")
    v.assets, v.date = {bad: hashlib.sha256(b"x").hexdigest()}, ""
    store.add(v, {bad: b"x"})
    archive.export(store.newest("mine"), tmp_path / "x.retheme")
    move()
    with pytest.raises(archive.ArchiveError, match="x.desktop, which is not for a theme to bring"):
        archive.restore(tmp_path / "x.retheme")
    assert store.names() == []


def test_files_made_by_0_1(tmp_path, move, complete):
    """They only name retheme's themes, whose files had no version in their names."""
    old = {
        "format": 1, "name": "mine", "kind": "snapshot", "title": "mine", "complete": True,
        "package": "org.retheme.amiga", "files": {}, "parts": {"look": {
            "kdeglobals": {"General": {"ColorScheme": "RethemeAmiga", "font": "Retheme Topaz,12"},
                           "KDE": {"LookAndFeelPackage": "org.retheme.amiga"}},
            "konsolerc": {"Desktop Entry": {"DefaultProfile": "Retheme-amiga.profile"}},
            "Kvantum/kvantum.kvconfig": {"General": {"theme": "Retheme-amiga"},
                                         "Applications": {"Retheme-amiga-dolphin": "dolphin"}},
            "kwinrc": {"org.kde.kdecoration2": {"library": "org.kde.kwin.aurorae.v2",
                                                "theme": "__aurorae__svg__Retheme-amiga"}}}},
        "wallpapers": [{"screen": 0, "plugin": "org.kde.image", "copy": None, "config": {
            "Image": "file://@HOME@/.local/share/wallpapers/Retheme-amiga/"}}],
    }  # fmt: skip
    about = {"format": 1, "name": "mine", "themes": ["amiga"], "assets": [], "elsewhere": []}
    with tarfile.open(tmp_path / "x.retheme", "w:gz") as tar:
        for name, data in (("retheme.json", about), ("snapshot/snapshot.json", old)):
            info = tarfile.TarInfo(name)
            info.size = len(json.dumps(data).encode())
            tar.addfile(info, io.BytesIO(json.dumps(data).encode()))
    move()
    with pytest.raises(archive.ArchiveError, match="retheme install amiga"):
        archive.restore(tmp_path / "x.retheme")
    packs.install("amiga")
    report = archive.restore(tmp_path / "x.retheme")
    v, tag = store.newest("mine"), store.newest("amiga").hash[:7]
    assert report.themes == [f"amiga@{tag}"] and v.origin == "file:x.retheme"
    assert v.value("kdeglobals", "General", "ColorScheme") == f"RethemeAmiga-{tag}"
    assert v.value("konsolerc", "Desktop Entry", "DefaultProfile") == "Retheme-amiga.profile"
    kvantum = v.parts["look.controls"].settings["Kvantum/kvantum.kvconfig"]
    assert kvantum["Applications"] == {f"Retheme-amiga-{tag}-dolphin": "dolphin"}
    title = v.parts["look.titlebars.style"].settings["kwinrc"]["org.kde.kdecoration2"]
    assert title == {"library": "org.kde.kwin.aurorae", "theme": f"Retheme-amiga-{tag}"}
    assert v.wallpapers[0].config["Image"].endswith(f"wallpapers/Retheme-amiga-{tag}/")
    assert v.parts["look.colors"].package == f"org.retheme.amiga-{tag}"
    assert [r.name for r in store.links(v)] == ["amiga"]
    with pytest.raises(archive.ArchiveError, match="another theme called mine"):
        archive.restore(tmp_path / "x.retheme")


def test_themes_and_other_files_are_no_archives(tmp_path, home):
    with pytest.raises(SystemExit, match="not a retheme pack"):
        cli.main(["import", str(write(tmp_path / "x.retheme"))])
    with tarfile.open(tmp_path / "y.retheme", "w:gz") as tar:
        tar.addfile(tarfile.TarInfo("etc/passwd"), io.BytesIO())
    with pytest.raises(SystemExit, match="not a retheme pack"):
        cli.main(["import", str(tmp_path / "y.retheme")])


@pytest.mark.parametrize("bad", ("config/autostart/x.desktop", "home/.bashrc", "data/icons/../../x",
                                 "home/.config/x", "data/icons", "other/x"))  # fmt: skip
def test_an_archive_cannot_write_elsewhere(look, tmp_path, move, bad):
    file = tmp_path / "x.retheme"
    about = {"format": 2, "name": "x", "themes": [], "elsewhere": [], "assets": [bad],
             "version": look.hash}
    with tarfile.open(file, "w:gz") as tar:
        for name, text in (("retheme.json", json.dumps(about)), ("theme/theme.json",
                           look.dump()), (f"assets/{bad.replace('..', '_')}", "x")):  # fmt: skip
            info = tarfile.TarInfo(name)
            info.size = len(text.encode())
            tar.addfile(info, io.BytesIO(text.encode()))
    move()
    with pytest.raises(archive.ArchiveError, match="no place for themes"):
        archive.restore(file)
    assert store.names() == []


def test_a_damaged_archive_leaves_nothing_behind(look, tmp_path, move):
    archive.export(look, tmp_path / "x.retheme")
    whole = (tmp_path / "x.retheme").read_bytes()
    (tmp_path / "x.retheme").write_bytes(whole[: len(whole) * 2 // 3])
    move()
    with pytest.raises(archive.ArchiveError):
        archive.restore(tmp_path / "x.retheme")
    assert not (paths.data() / "icons").exists() and not list(paths.themes().iterdir())


def test_title_bars_in_qml_come_along(look, tmp_path, move):
    write(paths.data() / "kwin/decorations/Boxed/contents/ui/main.qml", "Item {}")
    look.parts["look.titlebars.style"].settings["kwinrc"] = {
        "org.kde.kdecoration2": {"library": "org.kde.kwin.aurorae", "theme": "Boxed"}}  # fmt: skip
    look.date = ""
    store.add(look)
    archive.export(look, tmp_path / "x.retheme")
    move()
    archive.restore(tmp_path / "x.retheme")
    assert (paths.data() / "kwin/decorations/Boxed/contents/ui/main.qml").read_text() == "Item {}"
