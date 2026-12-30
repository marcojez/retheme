"""Exporting snapshots and importing them on another computer (another home)."""

import hashlib
import io
import json
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

import packs
from retheme import archive, assets, cli, live, paths, state, store, switch
from retheme.kconfig import KFile
from retheme.layers import Content, Layer, Wallpaper, capture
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
def look(tmp_path, monkeypatch, move, system):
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


@pytest.fixture
def system(tmp_path, monkeypatch):
    """Something like /usr/share, which can go: another distribution."""
    share = tmp_path / "usr/share"
    share.mkdir(parents=True)
    write(tmp_path / "usr/Hack.ttf", "hack")
    monkeypatch.setenv("XDG_DATA_DIRS", str(share))
    monkeypatch.setattr(assets, "package", lambda path: "pack" if path.is_relative_to(share) else "")
    monkeypatch.setattr(assets, "licences", lambda name: [write(tmp_path / "doc/copyright", "GPL")] if name else [])
    return share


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
    assert "assets/data/fonts/Hack/Hack.ttf" in inside and report.elsewhere == [], "the system's fonts, too"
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
    assert report.kept == ["data/fonts/Hack", "data/icons/Mine"]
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


# ------------------------------------------------------------------ everything a theme uses


@pytest.fixture
def full(tmp_path, move, system, monkeypatch):
    """A saved desktop with every kind of thing from the system and from KDE's store."""
    move("first")
    home, data, config = tmp_path / "first", paths.data(), paths.config()
    write(system / "icons/Paper/index.theme", "[Icon Theme]\nInherits=breeze\n")
    write(system / "icons/Paper/16/a.svg", "a")
    (system / "icons/Paper/16/b.svg").symlink_to("../../Linked/b.svg")
    write(system / "icons/Linked/b.svg", "b")
    write(system / "icons/breeze/index.theme", "[Icon Theme]\n")
    write(system / "color-schemes/Paper.colors", "[General]\n")
    write(system / "Kvantum/Paper/Paper.svg", "<svg/>")
    write(system / "wallpapers/Hill/contents/images/9x9.png", "hill")
    write(system / "backgrounds/two.png", "two")
    write(tmp_path / "usr/lib/styles/libkvantum.so")
    for name in ("plasma/look-and-feel/Hello", "kwin/tabbox/Row", "kwin/effects/Wobble", "kwin/scripts/Tile",
                 "plasma/wallpapers/com.example.shader"):  # fmt: skip
        write(data / name / "metadata.json", "{}")
        write(data / name / "contents/ui/main.qml", "Item {}")
    write(system / "kwin/effects/cube/metadata.json", "{}")
    write(home / ".themes/Mint/gtk-3.0/gtk.css")
    write(home / "Pictures/lock.png", "lock")
    write(system / "fonts/One-Regular.ttf", "one"), write(system / "fonts/One-Bold.ttf", "bold")
    write(config / "kdeglobals", "[General]\nColorScheme=Paper\nfont=One,10\n[Icons]\nTheme=Paper\n"
          "[KDE]\nwidgetStyle=kvantum\n")  # fmt: skip
    write(config / "Kvantum/kvantum.kvconfig", "[General]\ntheme=Paper\n")
    write(config / "ksplashrc", "[KSplash]\nTheme=Hello\n")
    write(config / "kwinrc", "[TabBox]\nLayoutName=Row\n[Plugins]\nWobbleEnabled=true\nTileEnabled=true\n"
          "cubeEnabled=true\nblurEnabled=true\nGoneEnabled=false\n")  # fmt: skip
    write(config / "gtk-3.0/settings.ini", "[Settings]\ngtk-theme-name=Mint\n")
    write(config / "kscreenlockerrc", "[Greeter][Wallpaper][org.kde.image][General]\n"
          f"Image=file://{home}/Pictures/lock.png\nPreviewImage=file://{home}/Pictures/lock.png\n")  # fmt: skip
    monkeypatch.setattr(assets, "plugins", lambda: [tmp_path / "usr/lib"])
    monkeypatch.setattr(assets, "font_files", lambda: {
        "One": [assets.Face(f) for top in (system, paths.data()) for f in sorted(top.glob("fonts/**/One-*.ttf"))]})
    v = capture("mine", [p for p in PARTS if within(p, "look") or within(p, "windows")])
    v.parts["look.wallpaper"] = Content(wallpapers=[
        Wallpaper(0, "org.kde.image", {"Image": f"file://{system}/wallpapers/Hill/"}),
        Wallpaper(1, "org.kde.image", {"Image": f"file://{system}/backgrounds/two.png"}),
        Wallpaper(2, "com.example.shader", {}), Wallpaper(3, "org.kde.slideshow", {"SlidePaths": "/x"})])  # fmt: skip
    v.date = ""
    store.add(v)
    return v


def test_everything_it_uses_is_packed(full, tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "package", lambda p: "kwin-addons" if "cube" in str(p) else "pack")
    report = archive.export(full, tmp_path / "x.retheme")
    inside = members(tmp_path / "x.retheme")
    for name in ("icons/Paper/16/a.svg", "icons/Linked/b.svg", "color-schemes/Paper.colors",
                 "wallpapers/Hill/contents/images/9x9.png", "fonts/One/One-Regular.ttf", "fonts/One/One-Bold.ttf",
                 "plasma/look-and-feel/Hello/metadata.json", "kwin/tabbox/Row/contents/ui/main.qml",
                 "kwin/effects/Wobble/metadata.json", "kwin/scripts/Tile/metadata.json",
                 "plasma/wallpapers/com.example.shader/metadata.json",
                 "icons/Paper/LICENSE-pack", "fonts/One/LICENSE-pack", "wallpapers/Hill/LICENSE-pack"):  # fmt: skip
        assert f"assets/data/{name}" in inside, name
    assert "assets/config/Kvantum/Paper/Paper.svg" in inside and "assets/home/.themes/Mint/gtk-3.0/gtk.css" in inside
    assert any(re.fullmatch(r"assets/data/wallpapers/two-[0-9a-f]{8}\.png", n) for n in inside)
    assert f"themes/mine/{full.hash}/lockscreen.png" in inside
    assert inside["assets/data/icons/Paper/16/b.svg"].linkname == "../../Linked/b.svg"
    assert not any("breeze" in n or "cube" in n for n in inside), "every Plasma has these"
    assert all(m.isreg() for n, m in inside.items() if "/fonts/" in n)
    assert report.elsewhere == ["widget style “Kvantum” (package pack)"]
    assert len(report.left) == 1 and "slide show" in report.left[0] and report.missing == []
    assert "icon theme “Paper” (from the package pack)" in report.packed


def test_a_slim_export_leaves_out_what_the_system_has(full, tmp_path, capsys):
    cli.main(["export", "mine", str(tmp_path), "--slim"])
    inside = members(tmp_path / "mine.retheme")
    assert not any(x in n for n in inside for x in ("Paper", "Linked", "Hill", "two-", "fonts", "LICENSE"))
    assert "assets/data/kwin/tabbox/Row/metadata.json" in inside, "from the home folder"
    said = capsys.readouterr().out
    assert "not packed, from the system's packages:" in said and "wallpaper" in said and "font “One”" in said


def test_a_theme_works_on_another_distribution(full, tmp_path, move, system, capsys, monkeypatch):
    archive.export(full, tmp_path / "x.retheme")
    for folder in (*system.iterdir(), tmp_path / "usr/lib/styles", tmp_path / "first/Pictures"):
        shutil.rmtree(folder)
    write(system / "color-schemes/Paper.colors", "theirs")
    move()
    monkeypatch.setattr(live, "running", lambda name: False)
    cli.main(["import", str(tmp_path / "x.retheme"), "--yes"])
    said = capsys.readouterr().out
    assert "still missing:\n    widget style “Kvantum” is not installed\n" in said and "from its system's packages" in said
    v = store.newest("mine")
    assert v.hash == full.hash and store.damage(v) == []
    data = paths.data()
    assert not (data / "color-schemes").exists(), "the system has it"
    assert "color-schemes" not in str(store.brought()) and "data/kwin/effects/Wobble" in store.brought()
    whole, _ = store.follow(v)
    assert [t.kind for t in store.missing(whole)] == ["warning"]
    hill, two = (Path(w.config["Image"].removeprefix("file://")) for w in whole.wallpapers[:2])
    assert hill == data / "wallpapers/Hill" and two.read_text() == "two" and two.parent == data / "wallpapers"
    cli.main(["mine:all"])
    said = capsys.readouterr()
    assert "Kvantum” is not installed" in said.err and "Loaded" in said.out
    lock = KFile.read(paths.config() / "kscreenlockerrc")
    for key in ("Image", "PreviewImage"):
        picture = Path(lock.get("Greeter][Wallpaper][org.kde.image][General", key).removeprefix("file://"))
        assert picture == v.folder / "lockscreen.png" and picture.read_text() == "lock"
    assert "look.lockscreen" not in switch.changed(whole), "it is as the theme wants it"
    # and on from there
    cli.main(["save", "again:look,windows"])
    assert store.newest("again").parts["look.lockscreen"].pointer == str(v.ref)
    archive.export(v, tmp_path / "y.retheme")
    lost = set(members(tmp_path / "x.retheme")) - set(members(tmp_path / "y.retheme"))
    assert lost == {"assets/data/wallpapers/LICENSE-pack"}, "that of single files is only in the pack"
    cli.main(["check", "mine"])
    assert "install it from your system's packages" in capsys.readouterr().out
    # what a pack brought goes when nothing uses it
    write(paths.config() / "kwinrc", ""), write(paths.config() / "kdeglobals", ""), write(paths.config() / "ksplashrc", "")
    write(paths.config() / "gtk-3.0/settings.ini", "")
    state.set_loaded(dict.fromkeys(state.loaded()))
    for step in state.undo_entries():
        shutil.rmtree(step)
    cli.main(["remove", "again", "mine"])
    assert store.brought() == {} and not (data / "wallpapers/Hill").exists() and not (data / "kwin/tabbox/Row").exists()


def test_programs_in_new_places_are_named_too(full, tmp_path, move):
    archive.export(full, tmp_path / "x.retheme")
    move()
    with pytest.raises(SystemExit):
        cli.main(["import", str(tmp_path / "x.retheme")])
    with archive.opened(tmp_path / "x.retheme") as pack:
        pack.name()
        assert "data/kwin/effects/Wobble (1 file)" in pack.programs()


@pytest.mark.parametrize("parts, number", [("look.icons,look.colors", 2), ("look.switcher", 4)])
def test_older_versions_can_read_what_they_know(full, tmp_path, parts, number):
    """Only packs with something in a new place say that they need a newer retheme."""
    cli.main(["export", f"mine:{parts}", "--file", str(tmp_path / "x.tar.gz")])
    with tarfile.open(tmp_path / "x.tar.gz") as tar:
        assert json.load(tar.extractfile("retheme.json"))["format"] == number


def test_the_picture_of_the_locked_screen_stays(full, tmp_path):
    """Even if the user deletes it later."""
    (tmp_path / "first/Pictures/lock.png").unlink()
    whole, _ = store.follow(store.newest("mine"))
    group = whole.parts["look.lockscreen"].settings["kscreenlockerrc"]["Greeter][Wallpaper][org.kde.image][General"]
    assert Path(group["Image"].removeprefix("file://")).read_text() == "lock"
    assert archive.export(full, tmp_path / "x.retheme").missing == []


def test_a_theme_saved_before_that_says_so(full, tmp_path):
    v = store.newest("mine")
    v.parts["look.lockscreen"].pictures = {}
    (v.folder / "lockscreen.png").unlink()
    v.date, v.hash = "", v.digest()
    (v.folder / store.FILE).write_text(v.dump())
    v.folder.rename(v.folder.with_name(v.hash))
    report = archive.export(store.newest("mine"), tmp_path / "x.retheme")
    assert any("save the theme again" in x for x in report.left)


def test_a_kvantum_theme_inside_of_a_gtk_theme(look, tmp_path):
    """The folder it is in is packed."""
    write(tmp_path / "first/.themes/Deep/Kvantum/Deep.svg", "<svg/>")
    f = KFile.read(paths.config() / "Kvantum/kvantum.kvconfig")
    f.set("General", "theme", "Deep")
    f.write(paths.config() / "Kvantum/kvantum.kvconfig")
    cli.main(["save", "deep:look.controls"])
    archive.export(store.newest("deep"), tmp_path / "x.retheme")
    assert "assets/home/.themes/Deep/Kvantum/Deep.svg" in members(tmp_path / "x.retheme")


def test_where_pictures_are_on_another_computer():
    assert paths.picture(Path("/usr/share/wallpapers/Hill/contents/images/1.png")) == ("Hill", "contents/images/1.png")
    assert paths.picture(Path("/usr/share/wallpapers/Hill")) == ("Hill", "")
    one, two = (paths.picture(Path(f"/usr/share/{x}/a b.jpg"))[0] for x in "xy")
    assert one != two and one.startswith("a b-") and one.endswith(".jpg")
    assert paths.here("file:///nowhere/x.png") == "file:///nowhere/x.png" and paths.here("") == ""


@pytest.mark.parametrize("out, name", [
    ("fonts-x: /usr/share/x\n", "fonts-x"), ("a, b: /usr/share/x\n", ""), ("x\ny\n", ""),
    ("diversion by a from: /x\nb: /usr/share/x\n", "b"),
])  # fmt: skip
def test_which_package_something_is_from(monkeypatch, tmp_path, out, name):
    monkeypatch.setattr(assets, "_OWNERS", (("nothing-here",), ("owner",)))

    def run(args, **_):
        if args[0] != "owner":
            raise FileNotFoundError
        return subprocess.CompletedProcess(args, 0, out, "")

    monkeypatch.setattr(assets.subprocess, "run", run)
    assert assets.package(tmp_path / "x") == name


def test_plugins_that_are_not_there(monkeypatch, tmp_path):
    (tmp_path / "org.kde.kdecoration3").mkdir()
    write(tmp_path / "org.kde.kdecoration3/org.kde.kwin.aurorae.so"), write(tmp_path / "styles/klassy6.so")
    monkeypatch.setattr(assets, "plugins", lambda: [tmp_path])

    def lack(style, library):
        v = Layer("x", {"look.controls": Content({"kdeglobals": {"KDE": {"widgetStyle": style}}}),
                        "look.titlebars.style": Content({"kwinrc": {"org.kde.kdecoration2": {"library": library}}})})  # fmt: skip
        return [(n.name, assets.how_to_get(n)) for n in assets.compiled(v) if not n.found]

    assert lack("Klassy", "org.kde.kwin.aurorae") == lack("Fusion", "org.kde.kwin.aurorae") == []
    assert lack("Breeze", "org.kde.kwin.aurorae.v2") == [("org.kde.kwin.aurorae.v2", "it comes with Plasma 6.6 and newer")]
    assert [n for n, _ in lack("kvantum-dark", "org.kde.klassy")] == ["Kvantum", "org.kde.klassy"]
    monkeypatch.setattr(assets, "plugins", list)
    assert lack("kvantum", "org.kde.klassy") == [], "a system that keeps them elsewhere"
