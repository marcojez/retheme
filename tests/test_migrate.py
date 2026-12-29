"""Taking over what retheme 0.1 left."""

import json

import pytest

from retheme import cli, config, install, migrate, paths, personal, store, switch
from retheme.kconfig import KFile
from retheme.parts import APPLETS, within
from retheme.theme import themes

LAYOUT = """\
[Containments][2]
plugin=org.kde.panel

[Containments][2][Applets][3]
plugin=org.kde.plasma.icontasks

[Containments][2][Applets][3][Configuration][General]
launchers=applications:one.desktop
"""


@pytest.fixture
def desktop(home, complete, quick_wallpapers):
    folder = home / ".config"
    folder.mkdir()
    (folder / APPLETS).write_text(LAYOUT)
    (folder / "kwinrc").write_text("[Windows]\nFocusPolicy=ClickToFocus\n")
    return folder


def snapshot(folder, name, **over):
    layout = KFile(LAYOUT)
    data = {
        "format": 1, "name": name, "kind": "snapshot", "title": name, "complete": True,
        "package": "org.kde.breeze.desktop", "wallpapers": [], "files": {"apps": {}},
        "parts": {
            "look": {"kdeglobals": {"General": {"ColorScheme": "Old", "font": "Old,10"},
                                    "WM": {"activeFont": "Old,10", "activeBackground": "1,1,1"}},
                     "kwinrc": {"org.kde.kdecoration2": {"theme": "x", "ShowToolTips": "false"}}},
            "panels": {APPLETS: {g: dict(layout.items(g)) for g in layout.groups()}},
            "windows": {"kwinrc": {"Windows": {"FocusPolicy": "FocusUnderMouse"}}},
            "shortcuts": {}, "apps": {},
        },
    } | over  # fmt: skip
    (folder / name).mkdir(parents=True)
    (folder / name / "snapshot.json").write_text(json.dumps(data))
    return folder / name


def built_in(name):
    """A theme as 0.1 installed it: no version in the names."""
    t = themes()[name]
    files = {paths.place(n.replace("-@VERSION@", "")): c.replace(b"-@VERSION@", b"")
             for n, c in install.files(t).items()}  # fmt: skip
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    settings = {}
    for content in install.manifest(t).parts.values():
        for f, groups in content.settings.items():
            for g, keys in groups.items():
                settings.setdefault(f, {}).setdefault(g, {}).update(keys)
    plain = json.loads(json.dumps({
        "format": 1, "name": name, "kind": "theme", "title": t.name, "complete": False,
        "package": t.package, "parts": {"look": settings}, "files": {}, "wallpapers": [
            {"screen": 0, "plugin": "org.kde.image", "copy": None,
             "config": {"Image": f"file://{paths.data()}/wallpapers/{t.asset}/"}}],
    }).replace("-@VERSION@", ""))  # fmt: skip
    folder = paths.themes() / name
    folder.mkdir(parents=True)
    (folder / "snapshot.json").write_text(json.dumps(plain))
    (folder / "files.json").write_text(json.dumps({"files": [str(p) for p in files], "shared": []}))
    return plain


OLD = ("retheme", "snapshots")


def test_a_snapshot_becomes_a_theme(desktop, capsys):
    folder = snapshot(paths.data().joinpath(*OLD), "old")
    cli.main(["list"])
    said = capsys.readouterr()
    assert "Your snapshots are themes now: old" in said.err and "old" in said.out
    s = store.newest("old")
    assert s.origin == "snapshot" and s.parts["look.colors"].package == "org.kde.breeze.desktop"
    assert s.parts["look.fonts.titles"].settings == {"kdeglobals": {"WM": {"activeFont": "Old,10"}}}
    assert "look.icons" in s.parts, "it had none, and that is known"
    assert s.parts["windows.other"].settings == {
        "kwinrc": {"org.kde.kdecoration2": {"ShowToolTips": "false"}}}  # fmt: skip
    assert personal.programs(s.parts["launchers.taskbar"].personal) == ["applications:one.desktop"]
    assert not folder.exists() and (migrate.kept() / "old/snapshot.json").exists()
    (desktop / APPLETS).write_text(LAYOUT.replace("one.desktop", "new.desktop"))
    cli.main(["old"])
    assert KFile.read(desktop / "kdeglobals").get("General", "ColorScheme") == "Old"
    assert KFile.read(desktop / "kwinrc").get("Windows", "FocusPolicy") == "ClickToFocus"
    assert "new.desktop" in (desktop / APPLETS).read_text()
    assert 'themes = \'old\'\ninclude = ["look", "panels", "menubar", "desktop"]' in config.file().read_text()
    cli.main(["old:windows"])
    assert KFile.read(desktop / "kwinrc").get("Windows", "FocusPolicy") == "FocusUnderMouse"
    capsys.readouterr()
    cli.main(["list"])
    assert capsys.readouterr().err == "", "only once"
    cli.main(["clean", "--yes"])
    assert not migrate.kept().exists() and store.newest("old")


def test_programs_that_01_left_alone_get_their_look_back(desktop):
    kate = "KTextEditor Renderer"
    (desktop / "katerc").write_text(f"[{kate}]\nText Font=Mine,12\n")
    (desktop / "Code/User").mkdir(parents=True)
    (desktop / "Code/User/settings.json").write_text('{\n    "workbench.colorTheme": "Mine"\n}\n')
    KFile("[TabBox]\nLayoutName=mine\n").write(desktop / "kwinrc")
    snapshot(paths.data().joinpath(*OLD), "old")
    install.install(themes()["amiga"])
    cli.main(["amiga"])

    def now():
        return (KFile.read(desktop / "katerc").get(kate, "Text Font"),
                "Mine" in (desktop / "Code/User/settings.json").read_text(),
                KFile.read(desktop / "kwinrc").get("TabBox", "LayoutName"))  # fmt: skip

    assert now() == (None, False, "compact")
    cli.main(["old"])
    assert now() == ("Mine,12", True, "mine")
    assert switch.changed(store.newest("old").only(["look.apps", "look.switcher"])) == {}


def test_a_look_alone_leaves_the_rest(desktop):
    snapshot(paths.data().joinpath(*OLD), "old", parts={"look": {}})
    migrate.run()
    parts = store.newest("old").parts
    assert parts and all(within(p, "look") for p in parts)


def test_an_undo_step_works(desktop):
    snapshot(paths.state() / "undo", "00000000000000000001", title="")
    cli.main(["undo"])
    assert KFile.read(desktop / "kdeglobals").get("General", "ColorScheme") == "Old"
    assert switch.undo_entries() == []


def test_installed_themes_and_what_uses_them(desktop, home):
    plain = built_in("amiga")
    snapshot(paths.data().joinpath(*OLD), "mine", parts=plain["parts"], wallpapers=plain["wallpapers"],
             package=plain["package"])  # fmt: skip
    snapshot(paths.state() / "undo", "00000000000000000001", parts=plain["parts"], title="amiga")
    paths.state().joinpath("current").write_text("amiga\n")
    migrate.run()
    old = store.newest("amiga")
    assert old.origin == "builtin" and store.damage(old) == [] and switch.current() == "amiga"
    assert old.ref in store.links(store.newest("mine"))
    assert store.follow(store.newest("mine"))[1] == []
    new, made = install.install(themes()["amiga"])
    store.tidy()
    assert made and store.newest("amiga").hash == new.hash
    scheme = home / ".local/share/color-schemes/RethemeAmiga.colors"
    assert scheme.exists(), "the desktop still uses it"
    cli.main(["amiga"])
    assert not scheme.exists()
    assert (home / f".local/share/color-schemes/RethemeAmiga-{new.hash[:7]}.colors").exists()
    cli.main(["mine"])
    assert scheme.exists() and switch.loaded()["look.colors"].startswith("mine@")
    for _ in range(3):
        cli.main(["undo"])
    assert switch.undo_entries() == [] and scheme.exists()
    assert "undo" not in str(store.reasons())


def test_a_home_folder_that_has_moved(desktop, tmp_path_factory):
    built_in("amiga")
    listing = paths.themes() / "amiga/files.json"
    files = json.loads(listing.read_text())
    old = tmp_path_factory.mktemp("before") / "old"
    old.write_text("x")
    listing.write_text(json.dumps(files | {"shared": [str(old)]}))
    migrate.run()
    v = store.newest("amiga")
    assert store.damage(v) == [] and not any("old" in name for name in v.assets)
