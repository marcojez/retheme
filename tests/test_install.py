import subprocess

import pytest

from retheme import assets, cli, install, paths
from retheme.snapshot import Snapshot
from retheme.theme import themes


def everything(home):
    return {p for p in home.rglob("*") if p.is_file() and ".cache" not in p.parts
            and ".uuid" not in p.name}  # fmt: skip


def test_uninstall_leaves_nothing(home, quick_wallpapers):
    for name in themes():
        install.install(themes()[name])
    assert install.installed() == sorted(themes())
    install.uninstall("win95")
    # the other themes keep the fonts and the font rule they share
    assert (home / ".config/fontconfig/conf.d/99-retheme.conf").exists()
    cli.main(["uninstall"])
    assert everything(home) == set()


def test_reinstall_is_an_update(home, quick_wallpapers):
    t = themes()["grid"]
    install.install(t)
    before = everything(home)
    stale = home / ".config/Kvantum/Retheme-grid/Retheme-grid.svg"
    stale.write_text("old")
    install.install(t)
    assert everything(home) == before
    assert stale.read_text() != "old"


def test_renamed_shared_files_leave_nothing_behind(home, quick_wallpapers, monkeypatch):
    both = [n for n in ("win95", "lcars") if themes()[n].recipe.fonts]
    with monkeypatch.context() as earlier:
        earlier.setattr(install.fontconfig, "FILE", "60-retheme.conf")
        for name in both:
            install.install(themes()[name])
    old = home / ".config/fontconfig/conf.d/60-retheme.conf"
    for name in both:
        assert old.exists()  # while another theme still counts on it
        install.install(themes()[name])
    assert not old.exists()
    assert old.with_name("99-retheme.conf").exists()


def test_never_replaces_a_foreign_file(home, quick_wallpapers):
    theirs = home / ".local/share/color-schemes/RethemeGrid.colors"
    theirs.parent.mkdir(parents=True)
    theirs.write_text("mine")
    with pytest.raises(install.InstallError, match="not retheme's"):
        install.install(themes()["grid"])
    assert everything(home) == {theirs}
    assert theirs.read_text() == "mine"


def test_missing_parts_are_found(home, quick_wallpapers):
    t = themes()["win95"]
    install.install(t)
    s = Snapshot.load(paths.installed() / "win95/snapshot.json")
    assert not any("Retheme-" in m or "org.retheme" in m for m in assets.missing(s, fonts=False))
    install._remove({str(home / ".local/share/aurorae/themes/Retheme-win95" / f)
                     for f in ("decoration.svg", *(f"{b}.svg" for b in ("close", "help")))})
    (home / ".local/share/color-schemes/RethemeWin95.colors").unlink()
    assert "colour scheme “RethemeWin95”" in assets.missing(s, fonts=False)


def test_looks_saved_with_the_old_title_bars_still_load(home, quick_wallpapers):
    """These had Aurorae's before their titles got a box."""
    for name in ("macintosh", "amiga", "atari_st"):
        t = themes()[name]
        install.install(t)
        s = Snapshot.load(paths.installed() / name / "snapshot.json")
        assert not any("title bar" in m for m in assets.missing(s, fonts=False))
        chosen = s.parts["look"]["kwinrc"]["org.kde.kdecoration2"]
        chosen |= {"library": "org.kde.kwin.aurorae.v2", "theme": f"__aurorae__svg__{t.asset}"}
        assert not any("title bar" in m for m in assets.missing(s, fonts=False))
        chosen |= {"library": "org.kde.kwin.aurorae", "theme": "Gone"}
        assert "title bar theme “Gone”" in assets.missing(s, fonts=False)


def test_wallpapers_are_pictures(home):
    from retheme.build import wallpaper

    files = wallpaper.build(themes()["lcars"])
    for size in ("3840x2160", "1920x1080"):
        assert files[f"contents/images/{size}.png"].startswith(b"\x89PNG")


def test_every_theme_has_previews():
    from retheme.build import preview

    for t in themes().values():
        assert set(preview.build(t)) == {
            "contents/previews/preview.png", "contents/previews/fullscreenpreview.jpg"
        }, t.id  # fmt: skip


def test_font_files_match_the_recipes(home, quick_wallpapers):
    for t in themes().values():
        for path in install.shared(t):
            if path.suffix == ".ttf":
                source = str(install.resources.files("retheme").joinpath("data/fonts", path.name))
                out = subprocess.run(["fc-scan", "-f", "%{family}\n", source], text=True,
                                     capture_output=True, check=True).stdout  # fmt: skip
                used = {f.family for f in (t.recipe.ui, t.recipe.title, t.recipe.mono)}
                assert out.strip() in used
