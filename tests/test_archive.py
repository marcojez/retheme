"""Exporting snapshots and importing them on another computer (another home)."""

import io
import json
import tarfile

import pytest

from retheme import archive, assets, cli, paths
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
    font = write(data / "fonts/m/MySans.ttf", "font")
    monkeypatch.setattr(assets, "font_files", lambda: {
        "My Sans": [assets.Face(font)], "Hack": [assets.Face(home.parent / "usr/Hack.ttf")]})
    s = capture("mine", [p for p in PARTS if within(p, "look") or within(p, "apps")])
    s.parts["look.wallpaper"] = Content(wallpapers=[Wallpaper(0, "org.kde.image", {
        "Image": f"file://{write(home / 'Pictures/sea.jpg', 'sea')}"})])  # fmt: skip
    s.save(paths.snapshots() / "mine")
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
    assert "theme/wallpaper-0.jpg" in inside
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
        text = tar.extractfile("theme/theme.json").read().decode()
    assert f"{tmp_path}/first/" not in text
    assert f"{tmp_path}/first2/x" in text or "Recent" not in text, "another folder, not the home"


def test_another_computer(look, tmp_path, move, capsys):
    cli.main(["export", "mine", str(tmp_path)])
    file = tmp_path / "mine.retheme"
    assert file.exists()
    move()
    cli.main(["import", str(file), "--name", "theirs"])
    s = Layer.load(paths.snapshots() / "theirs")
    assert s.name == "theirs" and s.origin == "imported" and s.value("kdeglobals", "Icons", "Theme") == "Mine-dark"
    assert (paths.data() / "icons/Mine-dark/16/b.svg").read_text() == "a"
    assert (paths.data() / "icons/Mine/16/c.svg").read_text() == "outside"
    assert (paths.config() / "Kvantum/Glass/Glass.svg").exists()
    assert (paths.snapshots() / "theirs" / s.wallpapers[0].copy).read_text() == "sea"
    assert s.wallpapers[0].config["Image"] == f"file://{tmp_path}/second/Pictures/sea.jpg"
    assert not [p for p in paths.snapshots().iterdir() if p.name.startswith(".")]
    assert not (paths.config() / "kdeglobals").exists(), "importing loads nothing"
    assert "retheme load theirs" in capsys.readouterr().out


def test_what_is_there_already_is_kept(look, tmp_path, move):
    archive.export(look, tmp_path / "x.retheme")
    move()
    own = write(paths.data() / "icons/Mine/index.theme", "their own")
    report = archive.restore(tmp_path / "x.retheme", "mine")
    assert own.read_text() == "their own" and not (own.parent / "16").exists()
    assert report.kept == ["data/icons/Mine"]
    with pytest.raises(SystemExit, match="exists already"):
        cli.main(["import", str(tmp_path / "x.retheme")])
    cli.main(["import", str(tmp_path / "x.retheme"), "--force"])


def test_rethemes_own_themes_are_installed_not_packed(tmp_path, move, quick_wallpapers,
                                                      monkeypatch):  # fmt: skip
    from retheme.install import install, installed
    from retheme.switch import load
    from retheme.theme import themes

    move("first")
    monkeypatch.setattr(assets, "font_files", lambda: {"Selawik": [], "Hack": []})
    t = themes()["win95"]
    install(t)
    load(Layer.load(paths.installed() / "win95"), force=True)
    s = capture("mine", [p for p in PARTS if within(p, "look")])
    s.save(paths.snapshots() / "mine")
    report = archive.export(s, tmp_path / "x.retheme")
    assert report.themes == ["win95"]
    assert not any("Retheme" in name for name in members(tmp_path / "x.retheme"))
    move()
    assert archive.restore(tmp_path / "x.retheme", "mine").themes == ["win95"]
    assert installed() == ["win95"]


def test_themes_and_other_files_are_no_archives(tmp_path, home):
    with pytest.raises(SystemExit, match="not a retheme archive"):
        cli.main(["import", str(write(tmp_path / "x.retheme"))])
    with tarfile.open(tmp_path / "y.retheme", "w:gz") as tar:
        tar.addfile(tarfile.TarInfo("etc/passwd"), io.BytesIO())
    with pytest.raises(SystemExit, match="not a retheme archive"):
        cli.main(["import", str(tmp_path / "y.retheme")])


@pytest.mark.parametrize("bad", ("config/autostart/x.desktop", "home/.bashrc", "data/icons/../../x",
                                 "home/.config/x", "data/icons", "other/x"))  # fmt: skip
def test_an_archive_cannot_write_elsewhere(look, tmp_path, move, bad):
    file = tmp_path / "x.retheme"
    about = {"format": 2, "name": "x", "themes": [], "elsewhere": [], "assets": [bad]}
    with tarfile.open(file, "w:gz") as tar:
        for name, text in (("retheme.json", json.dumps(about)), ("theme/theme.json",
                           look.dump()), (f"assets/{bad.replace('..', '_')}", "x")):  # fmt: skip
            info = tarfile.TarInfo(name)
            info.size = len(text.encode())
            tar.addfile(info, io.BytesIO(text.encode()))
    move()
    with pytest.raises(archive.ArchiveError, match="no place for themes"):
        archive.restore(file, "x")
    assert not (paths.snapshots() / "x").exists()


def test_a_damaged_archive_leaves_nothing_behind(look, tmp_path, move):
    archive.export(look, tmp_path / "x.retheme")
    whole = (tmp_path / "x.retheme").read_bytes()
    (tmp_path / "x.retheme").write_bytes(whole[: len(whole) * 2 // 3])
    move()
    with pytest.raises(archive.ArchiveError):
        archive.restore(tmp_path / "x.retheme", "x")
    assert not (paths.data() / "icons").exists() and not list(paths.snapshots().iterdir())


def test_title_bars_in_qml_come_along(look, tmp_path, move):
    write(paths.data() / "kwin/decorations/Boxed/contents/ui/main.qml", "Item {}")
    look.parts["look.titlebars.style"].settings["kwinrc"] = {
        "org.kde.kdecoration2": {"library": "org.kde.kwin.aurorae", "theme": "Boxed"}}  # fmt: skip
    look.save(look.folder)
    archive.export(look, tmp_path / "x.retheme")
    move()
    archive.restore(tmp_path / "x.retheme", "x")
    assert (paths.data() / "kwin/decorations/Boxed/contents/ui/main.qml").read_text() == "Item {}"
