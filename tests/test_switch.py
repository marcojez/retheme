import json

import pytest

import packs
from retheme import cli, live, paths, store, switch
from retheme.kconfig import KFile
from retheme.layers import Change, Content, Layer, Wallpaper, capture, plan
from retheme.parts import PARTS

KDEGLOBALS = """\
[Colors:View]
BackgroundNormal=255,255,255
Stale=1

[DirSelect Dialog]
History Items[$e]=file:$HOME/src

[General]
AccentColor=1,2,3
accentColorFromWallpaper=true
font=Noto Sans,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1

[KDE]
LookAndFeelPackage=org.kde.breeze.desktop
SingleClick=false
"""


def short(name):
    return store.newest(name).hash[:7]


@pytest.fixture
def desktop(home, monkeypatch):
    """A configured home; everything the themes need counts as installed."""
    config = home / ".config"
    (config / "kdedefaults").mkdir(parents=True)
    (config / "kdeglobals").write_text(KDEGLOBALS)
    (config / "kwinrc").write_text("[Tiling][abc]\npadding=4\n\n[Desktops]\nNumber=1\n")
    (config / "breezerc").write_text("[Common]\nOutlineIntensity=Off\n")
    (config / "kdedefaults/package").write_text("org.kde.breeze.desktop")
    monkeypatch.setattr(store, "missing", lambda layer, have=None: [])
    return home


def state(home):
    return {str(p.relative_to(home)): p.read_text() for p in (home / ".config").rglob("*")
            if p.is_file() and not any(x in str(p) for x in ("Kvantum/Retheme", "conf.d", "/retheme/"))}


def test_theme_keeps_everything_else(desktop):
    packs.install("win95")
    cli.main(["win95"])
    f = KFile.read(desktop / ".config/kdeglobals")
    assert f.get("KDE", "SingleClick") == "false"
    assert f.items("DirSelect Dialog") == {"History Items[$e]": "file:$HOME/src"}
    assert f.get("General", "AccentColor") is None
    assert f.get("General", "accentColorFromWallpaper") == "false"
    assert f.get("Colors:View", "BackgroundNormal") == "255,255,255"
    kwin = KFile.read(desktop / ".config/kwinrc")
    assert kwin.get("Tiling][abc", "padding") == "4"
    assert kwin.get("org.kde.kdecoration2", "theme") == f"__aurorae__svg__Retheme-win95-{short('win95')}"
    assert (desktop / ".config/kdedefaults/package").read_text() == f"org.retheme.win95-{short('win95')}"
    assert switch.current() == "win95"


def test_undo_restores_the_files(desktop):
    before = {k: KFile(v) for k, v in state(desktop).items()}
    for name in ("win95", "grid"):
        packs.install(name)
        cli.main([name])
    cli.main(["undo"])
    assert switch.current() == "win95"
    cli.main(["undo"])
    assert switch.current() == ""
    after = {k: KFile(v) for k, v in state(desktop).items()}
    for name, old in before.items():
        assert {g: old.items(g) for g in old.groups()} == {
            g: after[name].items(g) for g in after[name].groups()
        }, name
    for name in set(after) - set(before):  # files a theme created are left empty
        assert not after[name].groups(), name
    with pytest.raises(SystemExit, match="nothing to undo"):
        cli.main(["undo"])


def settings(home):
    """All there is, by file and group. A file without any is as good as none."""
    files = {k: KFile(v) for k, v in state(home).items()}
    return {k: {g: dict(f.items(g)) for g in f.groups()} for k, f in files.items() if f.groups()}


def redo_entries():
    return switch.state.entries("redo")


def test_redo_goes_forward_again(desktop, capsys):
    """Through several steps, there and back, each time to just what it was."""
    seen = [(settings(desktop), "")]
    for name in ("win95", "grid", "amiga"):
        packs.install(name)
        cli.main([name])
        seen.append((settings(desktop), name))
    for _ in range(2):
        for command, way in (("undo", seen[-2::-1]), ("redo", seen[1:])):
            for expected, name in way:
                cli.main([command])
                assert (settings(desktop), switch.current()) == (expected, name), command
            assert len(switch.undo_entries()) + len(redo_entries()) == 3
            with pytest.raises(SystemExit, match=f"nothing to {command}"):
                cli.main([command])
            assert (settings(desktop), switch.current()) == way[-1]
    capsys.readouterr()
    cli.main(["undo"])
    cli.main(["redo"])
    back, forward = capsys.readouterr().out.splitlines()
    assert back.startswith("Back to grid (") and back.endswith("Forward again: retheme redo")
    assert forward.startswith("Forward to amiga (") and forward.endswith("Back: retheme undo")


def test_redo_ends_with_the_next_theme(desktop, monkeypatch):
    for name in ("win95", "grid"):
        packs.install(name)
    cli.main(["win95"])
    cli.main(["undo"])
    cli.main(["grid", "-n"])
    cli.main(["save", "mine"])
    with monkeypatch.context() as m:
        m.setattr(store, "missing", lambda layer, have=None: [store.Trouble("error", "look.icons", "not there")])
        with pytest.raises(SystemExit, match="not there"):
            cli.main(["grid"])
    assert len(redo_entries()) == 1, "none of these has changed the desktop"
    cli.main(["grid"])
    with pytest.raises(SystemExit, match="nothing to redo: that takes an undo, and no theme loaded since"):
        cli.main(["redo"])
    assert switch.current() == "grid"


def test_changes_made_by_hand_after_undo_are_kept_by_redo(desktop):
    """Redo goes over them, as loading the theme would, and undo brings them back."""
    packs.install("win95")
    cli.main(["win95"])
    cli.main(["undo"])
    f = KFile.read(desktop / ".config/kdeglobals")
    f.set("General", "AccentColor", "9,9,9")
    f.write(desktop / ".config/kdeglobals")
    cli.main(["redo"])
    assert KFile.read(desktop / ".config/kdeglobals").get("General", "AccentColor") is None
    cli.main(["undo"])
    assert KFile.read(desktop / ".config/kdeglobals").get("General", "AccentColor") == "9,9,9"


def test_an_undo_that_failed_can_be_tried_again(desktop, monkeypatch):
    packs.install("win95")
    cli.main(["win95"])
    themed = settings(desktop)

    def meddle(s, changes, restart, *profile):
        (desktop / ".config/plasmarc").write_text("[Theme]\nname=other\n")
        return []

    with monkeypatch.context() as m:
        m.setattr(switch, "_tell", meddle)
        with pytest.raises(SystemExit, match="did not stick: plasmarc"):
            cli.main(["undo"])
    assert len(switch.undo_entries()) == 1 and redo_entries() == []
    (desktop / ".config/plasmarc").write_text("")
    cli.main(["undo"])
    assert switch.current() == "" and len(redo_entries()) == 1 and settings(desktop) != themed


def test_undo_without_a_global_theme_marker(desktop):
    marker = desktop / ".config/kdedefaults/package"
    marker.unlink()
    packs.install("win95")
    cli.main(["win95"])
    assert marker.exists()
    cli.main(["undo"])
    assert not marker.exists()


def test_snapshot_removes_leftovers(desktop):
    cli.main(["save", "mine"])
    (desktop / ".config/breezerc").write_text("[Common]\nOutlineIntensity=High\nShadowSize=1\n")
    f = KFile.read(desktop / ".config/kdeglobals")
    f.set("WM", "activeFont", "Comic Sans")
    f.write(desktop / ".config/kdeglobals")
    cli.main(["load", "mine"])
    assert KFile.read(desktop / ".config/breezerc").items("Common") == {"OutlineIntensity": "Off"}
    assert KFile.read(desktop / ".config/kdeglobals").get("WM", "activeFont") is None


def test_dry_run_changes_nothing(desktop, capsys):
    packs.install("win95")
    before = state(desktop)
    cli.main(["load", "--dry-run", "win95"])
    assert "settings would change" in capsys.readouterr().out
    assert state(desktop) == before
    assert switch.undo_entries() == []


def test_missing_parts_stop_the_load(desktop, monkeypatch):
    packs.install("win95")
    monkeypatch.setattr(store, "missing", lambda layer, have=None: [
        store.Trouble("error", "look.icons", "icon theme “We10X” is not installed")])  # fmt: skip
    before = state(desktop)
    with pytest.raises(SystemExit, match="We10X"):
        cli.main(["win95"])
    assert state(desktop) == before
    assert switch.undo_entries() == []


def test_a_setting_that_does_not_stick_is_an_error(desktop, monkeypatch):
    packs.install("win95")

    def meddle(s, changes, restart, *profile):
        (desktop / ".config/plasmarc").write_text("[Theme]\nname=default\n")
        return []

    monkeypatch.setattr(switch, "_tell", meddle)
    with pytest.raises(SystemExit, match="did not stick: plasmarc"):
        cli.main(["win95"])
    assert len(switch.undo_entries()) == 1  # still possible to go back


def test_accent_from_wallpaper_is_off_while_switching(desktop, monkeypatch):
    """Plasma would recolour the look from whichever wallpaper is up at that moment."""
    packs.install("win95")
    seen = []
    globals_ = desktop / ".config/kdeglobals"

    def watch(s, changes, restart, *profile):
        seen.append(KFile.read(globals_).get("General", "accentColorFromWallpaper"))
        return []

    monkeypatch.setattr(switch, "_tell", watch)
    cli.main(["win95"])
    assert KFile.read(globals_).get("General", "accentColorFromWallpaper") == "false"
    cli.main(["undo"])
    assert seen == ["false", "false"]
    assert KFile.read(globals_).get("General", "accentColorFromWallpaper") == "true"


def test_old_undo_states_are_dropped(desktop):
    packs.install("win95")
    for _ in range(switch.KEEP_UNDO + 3):
        cli.main(["win95"])
    assert len(switch.undo_entries()) == switch.KEEP_UNDO


def test_snapshot_file_round_trip(desktop):
    s = capture("x", PARTS)
    s.parts["look.wallpaper"] = Content(
        wallpapers=[Wallpaper(0, "org.kde.image", {"Image": "file:///a.png", "FillMode": 2})])  # fmt: skip
    again = Layer.parse(s.dump())
    assert again.dump() == s.dump()
    assert plan(again)[0] == []
    assert json.loads(s.dump())["format"] == 2


def test_wallpaper_pictures_are_copied(desktop):
    picture = desktop / "Downloads/sea.png"
    picture.parent.mkdir()
    picture.write_bytes(b"png")
    s = capture("x", ["look.colors"])
    s.parts["look.wallpaper"] = Content(
        wallpapers=[Wallpaper(0, "org.kde.image", {"Image": f"file://{picture}"})])  # fmt: skip
    store.add(s)
    v = store.newest("x")
    assert (v.folder / "wallpaper-0.png").read_bytes() == b"png"
    picture.write_bytes(b"another")
    store.add(s)
    assert store.newest("x").hash != v.hash, "a picture is part of the version"


@pytest.mark.parametrize("name", ["../x", "undo", ".hidden", "", "a@b"])
def test_bad_snapshot_names(desktop, name):
    with pytest.raises(SystemExit):
        cli.main(["save", name])


def test_saving_again_makes_a_version_only_if_something_changed(desktop, capsys):
    cli.main(["save", "mine"])
    first = store.newest("mine")
    cli.main(["save", "mine", "--force"])
    assert "nothing to save" in capsys.readouterr().out
    file = desktop / ".config/breezerc"
    old = file.read_text()
    file.write_text("[Common]\nOutlineIntensity=High\n")
    cli.main(["save", "mine"])
    assert [v.hash == first.hash for v in store.versions("mine")] == [False, True]
    file.write_text(old)
    cli.main(["save", "mine"])
    assert [v.hash == first.hash for v in store.versions("mine")] == [True, False], "newest again"


def test_only_the_current_theme_has_a_variant_for_dolphin(desktop):
    file = desktop / ".config/Kvantum/kvantum.kvconfig"
    before = file.read_text() if file.exists() else None
    for name in ("win95", "apple2"):
        packs.install(name)
        cli.main([name])
        assert KFile.read(file).items("Applications") == {
            f"Retheme-{name}-{short(name)}-dolphin": "dolphin"}  # fmt: skip
        variant = f"Retheme-{name}-{short(name)}-dolphin"
        assert (file.parent / variant / f"{variant}.svg").exists()
    cli.main(["undo"])
    cli.main(["undo"])
    assert (file.read_text() if file.exists() else None) in (before, "")


class FakeTerminal:
    def __init__(self, profile, known=("Retheme", "Windows 95-inspired", "House", "Mine")):
        self.service, self.now, self.known, self.window = "org.kde.konsole-1", profile, known, False

    def profile(self):
        return self.now

    def set_profile(self, name):
        if name in self.known:
            self.now = name
        return self.now == name


def test_open_terminals_follow_unless_the_user_chose_their_profile(desktop, monkeypatch, tmp_path):
    (tmp_path / "konsolerc").write_text("[Desktop Entry]\nDefaultProfile=house.profile\n")
    monkeypatch.setenv("XDG_CONFIG_DIRS", f"/nowhere:{tmp_path}")
    house = desktop / ".local/share/konsole/house.profile"
    house.parent.mkdir(parents=True, exist_ok=True)
    house.write_text("[General]\nName=House\n")
    tabs = [FakeTerminal("House"), FakeTerminal("Mine"), FakeTerminal("Windows 95-inspired")]
    monkeypatch.setattr(live, "terminals", lambda: tabs)
    for name in ("win95", "apple2"):
        v, _ = packs.install(name)
    store.use_profile(v.ref, "Retheme-apple2.profile")
    file = desktop / ".config/konsolerc"

    def change(old, new):
        content = KFile.read(file)
        content.set(*switch.PROFILE, new)
        content.write(file)
        switch._terminals([Change("konsolerc", *switch.PROFILE, old, new, "look.apps.konsole")])
        return [t.now for t in tabs]

    # (the last one is from before all themes had the same profile)
    assert change(None, "Retheme.profile") == ["Retheme", "Mine", "Retheme"]
    assert change("Retheme-apple2.profile", None) == ["House", "Mine", "House"]
    assert KFile.read(file).get(*switch.PROFILE) is None
    # the profile has other colours now: only a detour makes an open terminal read them
    change(None, "Retheme.profile")
    way = []
    with monkeypatch.context() as patch:
        patch.setattr(FakeTerminal, "set_profile",
                      lambda t, n: way.append((t.now, n)) or n != "Integriert")  # fmt: skip
        patch.setattr(switch, "_profile_names", lambda file, built_in=False: (
            ["Integriert", "Built-in"] if built_in else ["Retheme"]))  # fmt: skip
        switch._terminals([], reread=True)
    assert [n for _, n in way] == ["Integriert", "Built-in"] * 2 + ["Retheme"] * 2, "all let go of it first"
    tabs[:] = [FakeTerminal("House", known=("House",))]  # opened before a theme was ever loaded
    with pytest.raises(live.BusError, match="until reopened"):
        change(None, "Retheme.profile")


def test_name_of_konsoles_built_in_profile(monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_DIRS", "/nowhere")
    assert switch._profile_names(None)[-1] == "Built-in"


def test_konsole_reports_an_error_for_a_profile_it_did_set(monkeypatch):
    now = "Windows 95-inspired"

    def busctl(*args):
        nonlocal now
        if "setProfile" in args:
            now = args[-1] if args[-1] == "Apple II-inspired" else now
            raise live.BusError("Call failed: Access denied")
        return json.dumps({"type": "s", "data": [now]})

    monkeypatch.setattr(live, "_busctl", busctl)
    tab = live.Terminal("org.kde.konsole-1", "/Sessions/1")
    assert tab.set_profile("Apple II-inspired")
    assert not tab.set_profile("Unknown")


def test_the_last_accent_colour_is_only_a_note(desktop):
    packs.install("win95")
    cli.main(["win95"])
    v = store.newest("win95")
    f = KFile.read(paths.config() / "kdeglobals")
    f.set("General", "LastUsedCustomAccentColor", "1,2,3")
    f.write(paths.config() / "kdeglobals")
    assert switch.changed(v) == {}
    f.set("General", "ColorScheme", "Other")
    f.write(paths.config() / "kdeglobals")
    assert [c.key for c in switch.changed(v)["look.colors"]] == ["ColorScheme"]
