import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from retheme import cli, config, install, paths, store
from retheme.theme import themes


def everything(home):
    return {p for p in home.rglob("*") if p.is_file() and ".cache" not in p.parts
            and ".uuid" not in p.name}  # fmt: skip


def lacking(v):
    return [t.text for t in store.missing(v, {})]


def ours(v):
    return [m for m in lacking(v) if "etheme" in m and not m.startswith("font")]


def test_removing_leaves_nothing(home, quick_wallpapers):
    for name in themes():
        install.install(themes()[name])
    assert install.installed() == list(themes())
    cli.main(["remove", "win95"])
    # the other themes keep the fonts and the font rule they share
    assert (home / ".config/fontconfig/conf.d/99-retheme.conf").exists()
    assert not list((home / ".config/Kvantum").glob("Retheme-win95*"))
    cli.main(["remove", "--builtin"])
    assert everything(home) <= {paths.data() / "retheme/placed.json", config.file()}
    assert store.register() == {} and not list(paths.themes().iterdir())


def test_reinstall_repairs(home, quick_wallpapers):
    t = themes()["grid"]
    v, new = install.install(t)
    assert new
    before = everything(home)
    stale = home / f".config/Kvantum/Retheme-grid-{v.hash[:7]}/Retheme-grid-{v.hash[:7]}.svg"
    stale.write_text("old")
    assert install.install(t)[1] is False
    assert everything(home) == before
    assert stale.read_text() != "old"


def test_names_and_texts_mention_the_version(home, quick_wallpapers):
    for name in ("amiga", "apple2", "win95"):
        v, _ = install.install(themes()[name])
        assert store.damage(v) == []
        for path in (p for p in v.folder.rglob("*") if p.is_file() and p.name != "theme.json"):
            content = path.read_bytes()
            assert b"@VERSION@" not in content and "@VERSION@" not in str(path)
            if b"Retheme-" + name.encode() in content and "konsole" not in str(path):
                assert f"-{v.hash[:7]}".encode() in content, path
        assert lacking(store.follow(v)[0]) == [] or all(
            "font" in x or "icon" in x or "pointer" in x for x in lacking(v))  # fmt: skip


def test_an_update_goes_beside_the_version_in_use(home, quick_wallpapers, monkeypatch, complete):
    t = themes()["win95"]
    old, _ = install.install(t)
    cli.main(["win95"])
    profile = home / ".local/share/konsole/Retheme-win95.profile"
    before = profile.read_text()
    with monkeypatch.context() as later:
        later.setattr(install.konsole, "profile", lambda t: "[General]\nName=New\n")
        new, _ = install.install(t)
    schemes = lambda: {p.name for p in (home / ".local/share/color-schemes").iterdir()}  # noqa: E731
    both = {f"RethemeWin95-{v.hash[:7]}.colors" for v in (old, new)}
    assert schemes() == both and profile.read_text() == before, "the desktop still uses the old one"
    cli.main(["win95"])
    assert schemes() == {f"RethemeWin95-{new.hash[:7]}.colors"} and "New" in profile.read_text()
    cli.main([f"win95@{old.hash[:7]}"])
    assert schemes() == both and profile.read_text() == before
    cli.main(["undo"])
    assert schemes() == {f"RethemeWin95-{new.hash[:7]}.colors"} and "New" in profile.read_text()


def test_never_replaces_a_foreign_file(home, quick_wallpapers):
    theirs = home / ".local/share/konsole/Retheme-grid.profile"
    theirs.parent.mkdir(parents=True)
    theirs.write_text("mine")
    with pytest.raises(store.StoreError, match="not retheme's"):
        install.install(themes()["grid"])
    assert everything(home) == {theirs}
    assert theirs.read_text() == "mine"


def test_missing_parts_are_found(home, quick_wallpapers):
    v, _ = install.install(themes()["win95"])
    whole = store.follow(v)[0]
    assert not ours(whole)
    own = replace(whole, parts={p: replace(c, uses=[]) for p, c in whole.parts.items()})
    store.delete(paths.place(n) for n in store.register() if "aurorae" in n or "color-schemes" in n)
    assert not ours(whole), "retheme can put them back"
    name = f"RethemeWin95-{v.hash[:7]}"
    assert f"colour scheme “{name}” is not installed" in lacking(own)


def test_all_recorded_versions_are_hashes_of_known_themes():
    for name, versions in install.record().items():
        assert name in themes() and versions
        assert all(len(h) == 64 for h in versions)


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
        for path in map(Path, install.fonts(t)):
            if path.suffix == ".ttf":
                source = str(install.resources.files("retheme").joinpath("data/fonts", path.name))
                out = subprocess.run(["fc-scan", "-f", "%{family}\n", source], text=True,
                                     capture_output=True, check=True).stdout  # fmt: skip
                used = {f.family for f in (t.recipe.ui, t.recipe.title, t.recipe.mono)}
                assert out.strip() in used
