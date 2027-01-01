import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

import packs
from retheme import cli, config, paths, store


def everything(home):
    return {p for p in home.rglob("*") if p.is_file() and ".cache" not in p.parts
            and ".uuid" not in p.name}  # fmt: skip


def lacking(v):
    return [t.text for t in store.missing(v, {})]


def ours(v):
    return [m for m in lacking(v) if "etheme" in m and not m.startswith("font")]


def test_removing_leaves_nothing(home):
    for name in packs.NAMES:
        packs.install(name)
    assert store.names() == list(packs.NAMES)
    cli.main(["remove", "win95"])
    # the other themes keep the fonts and the font rule they share
    assert (home / ".config/fontconfig/conf.d/99-retheme.conf").exists()
    assert not list((home / ".config/Kvantum").glob("Retheme-win95*"))
    assert cli.parser().parse_args(["remove", "--builtin"]).default, "what it was called until 0.10"
    cli.main(["remove", "--default"])
    assert everything(home) <= {paths.data() / "retheme/placed.json", config.file()}
    assert store.register() == {} and not list(paths.themes().iterdir())


def test_reinstall_repairs(home):
    v, new = packs.install("grid")
    assert new
    before = everything(home)
    stale = home / f".config/Kvantum/Retheme-grid-{v.hash[:7]}/Retheme-grid-{v.hash[:7]}.svg"
    stale.write_text("old")
    assert packs.install("grid")[1] is False
    assert everything(home) == before
    assert stale.read_text() != "old"


def test_names_and_texts_mention_the_version(home):
    for name in ("amiga", "apple2", "win95"):
        v, _ = packs.install(name)
        assert store.damage(v) == []
        for path in (p for p in v.folder.rglob("*") if p.is_file() and p.name != "theme.json"):
            content = path.read_bytes()
            assert b"@VERSION@" not in content and "@VERSION@" not in str(path)
            if b"Retheme-" + name.encode() in content and "konsole" not in str(path):
                assert f"-{v.hash[:7]}".encode() in content, path
        assert lacking(store.follow(v)[0]) == [] or all(
            "font" in x or "icon" in x or "pointer" in x for x in lacking(store.follow(v)[0]))  # fmt: skip


def test_an_update_goes_beside_the_version_in_use(home, monkeypatch, complete):
    old, _ = packs.install("win95")
    cli.main(["win95"])
    profile = home / ".local/share/konsole/Retheme.profile"
    before = profile.read_text()
    new, _ = packs.install("win95", packs.NEW_PROFILE)
    schemes = lambda: {p.name for p in (home / ".local/share/color-schemes").iterdir()}  # noqa: E731
    both = {f"RethemeWin95-{v.hash[:7]}.colors" for v in (old, new)}
    assert schemes() == both and profile.read_text() == before, "the desktop still uses the old one"
    cli.main(["win95"])
    assert schemes() == {f"RethemeWin95-{new.hash[:7]}.colors"} and "New" in profile.read_text()
    cli.main([f"win95@{old.hash[:7]}"])
    assert schemes() == both and profile.read_text() == before
    cli.main(["undo"])
    assert schemes() == {f"RethemeWin95-{new.hash[:7]}.colors"} and "New" in profile.read_text()


def test_never_replaces_a_foreign_file(home):
    theirs = home / ".local/share/konsole/Retheme-grid.colorscheme"
    theirs.parent.mkdir(parents=True)
    theirs.write_text("mine")
    with pytest.raises(store.StoreError, match="not retheme's"):
        packs.install("grid")
    assert everything(home) == {theirs}
    assert theirs.read_text() == "mine"


def test_missing_parts_are_found(home):
    v, _ = packs.install("win95")
    whole = store.follow(v)[0]
    assert not ours(whole)
    own = replace(whole, parts={p: replace(c, uses=[]) for p, c in whole.parts.items()})
    store.delete(paths.place(n) for n in store.register() if "aurorae" in n or "color-schemes" in n)
    assert not ours(whole), "retheme can put them back"
    name = f"RethemeWin95-{v.hash[:7]}"
    assert f"colour scheme “{name}” is not installed" in lacking(own)
