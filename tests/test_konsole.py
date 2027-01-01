"""One Konsole profile for all themes."""

import packs
import pytest

from retheme import archive, cli, konsole, live, migrate, paths, state, store, switch
from retheme.kconfig import KFile

OWN = "Retheme-{}.profile".format


def profiles() -> list[str]:
    return sorted(p.name for p in (paths.data() / "konsole").glob("*.profile"))


def shared(group: str = "Retheme", key: str = "Profile") -> str | None:
    return KFile.read(paths.place(konsole.SHARED[0])).get(group, key)


def default(value: str | None = "") -> str | None:
    """Konsole's setting; with a value, sets it."""
    file = paths.config() / konsole.FILE
    content = KFile.read(file)
    if value != "":
        content.set(*konsole.DEFAULT, value)
        content.write(file)
    return content.get(*konsole.DEFAULT)


@pytest.fixture
def desktop(home, complete):
    (home / ".config").mkdir()
    (home / ".config/kdeglobals").write_text("[General]\nColorScheme=Mine\n")


@pytest.fixture
def themes(desktop):
    return {name: packs.install(name)[0] for name in ("win95", "amiga")}


def test_konsole_lists_one_profile_whatever_is_installed(themes):
    assert profiles() == [], "installed, but not loaded"
    for name in ("win95", "amiga", "win95"):
        cli.main([name])
        assert profiles() == ["Retheme.profile"] and default() == "Retheme.profile"
        assert shared() == OWN(name) and shared("General", "Name") == "Retheme"
        theirs = KFile.read(themes[name].folder / f"kde/data/konsole/{OWN(name)}")
        assert shared("Appearance", "Font") == theirs.get("Appearance", "Font")
        # open terminals know the colours by their name only
        assert shared("Appearance", "ColorScheme") == "Retheme"
        colours = KFile.read(paths.place(konsole.SHARED[1]))
        scheme = theirs.get("Appearance", "ColorScheme")
        wanted = KFile.read(themes[name].folder / f"kde/data/konsole/{scheme}.colorscheme")
        assert colours.items("Background") == wanted.items("Background") != {}
        assert switch.changed(store.follow(themes[name])[0]) == {}
    assert (paths.data() / "konsole/Retheme-amiga.colorscheme").exists(), "for profiles of one's own"


def test_undo_brings_back_the_one_before(themes):
    house = paths.data() / "konsole/house.profile"
    house.parent.mkdir(parents=True, exist_ok=True)
    house.write_text("[General]\nName=House\n")
    default("house.profile")
    cli.main(["win95"])
    cli.main(["amiga"])
    cli.main(["undo"])
    assert shared() == OWN("win95") and default() == "Retheme.profile"
    cli.main(["undo"])
    assert default() == "house.profile" and house.exists()


def test_saved_themes_know_the_theme_and_not_the_shared_profile(themes):
    cli.main(["amiga"])
    cli.main(["save", "mine:look"])
    mine = store.newest("mine")
    assert mine.parts[konsole.PART].pointer == str(themes["amiga"].ref)
    # with another font it is its own, and still names the theme it is from
    layer = switch.take("other", [konsole.PART])
    store.note_uses(layer)
    assert layer.value(konsole.FILE, *konsole.DEFAULT) == OWN("amiga")
    assert layer.parts[konsole.PART].uses == [str(themes["amiga"].ref)]
    cli.main(["win95"])
    cli.main(["mine"])
    assert shared() == OWN("amiga")


def test_a_baked_theme_has_its_own(themes, home):
    cli.main(["amiga"])
    cli.main(["save", "mine:look"])
    cli.main(["bake", "mine"])
    cli.main(["win95"])
    cli.main(["mine"])
    assert shared().startswith("Retheme-amiga-") and profiles() == ["Retheme.profile"]
    archive.export(store.newest("mine"), home / "mine.tar.gz")
    with archive.opened(home / "mine.tar.gz") as pack:
        assert pack


def test_the_shared_profile_goes_with_the_last_theme_that_has_it(themes):
    cli.main(["amiga"])
    cli.main(["undo"])
    assert profiles() == ["Retheme.profile"], "windows opened from now on know it, for the next theme"
    store.remove([themes["win95"].ref])
    assert profiles() == ["Retheme.profile"]
    store.remove([themes["amiga"].ref])
    assert profiles() == []
    assert not any("konsole" in name for name in store.register())


def test_another_version_takes_over(desktop):
    old, _ = packs.install("win95")
    cli.main(["win95"])
    new, _ = packs.install("win95", packs.NEW_PROFILE)
    store.tidy()
    font = shared("Appearance", "Font")
    assert font != "New,9" and store.register()[konsole.SHARED[0]] == [str(old.ref)], "the desktop still uses the old one"
    store.remove([old.ref])
    assert store.register()[konsole.SHARED[0]] == [str(new.ref)]
    assert shared("Appearance", "Font") == "New,9"


def test_a_profile_of_that_name_is_not_replaced(themes):
    theirs = paths.place(konsole.SHARED[0])
    theirs.parent.mkdir(parents=True, exist_ok=True)
    theirs.write_text("[General]\nName=Retheme\n")
    before = (paths.config() / "kdeglobals").read_text()
    with pytest.raises(SystemExit, match="not retheme's"):
        cli.main(["amiga"])
    assert theirs.read_text() == "[General]\nName=Retheme\n" and state.loaded() == {}
    assert (paths.config() / "kdeglobals").read_text() == before


def test_programs_settings_do_not_touch_the_profile(themes):
    """``apps.konsole`` is in the same file."""
    cli.main(["amiga"])
    file = paths.config() / konsole.FILE
    content = KFile.read(file)
    content.set("MainWindow", "MenuBar", "Disabled")
    content.write(file)
    cli.main(["save", "behave:apps.konsole"])
    content.set("MainWindow", "MenuBar", None)
    content.write(file)
    cli.main(["behave"])
    assert KFile.read(file).get("MainWindow", "MenuBar") == "Disabled" and default() == "Retheme.profile"


# ------------------------------------------------------------------ open terminals


class Tab:
    """Konsole as of 26.08: it knows the profiles that were there when it started, and keeps the
    colours of one as long as any tab has it."""

    window = False
    cache: dict[str, str] = {}
    tabs: list = []

    def __init__(self, now, known=("Retheme", "Built-in", "Mine")):
        self.service, self.now, self.known, self.colours = "org.kde.konsole-1", now, known, "old"
        self.cache[now] = "old"
        self.tabs.append(self)

    def profile(self):
        return self.now

    def set_profile(self, name):
        if name in self.known and name != self.now:
            self.now = ""
            self.cache = Tab.cache = {k: v for k, v in Tab.cache.items() if any(t.now == k for t in self.tabs)}
            self.now, self.colours = name, Tab.cache.setdefault(name, "new")
        return self.now == name


@pytest.fixture
def tabs(monkeypatch):
    Tab.cache, Tab.tabs = {}, []
    monkeypatch.setenv("XDG_CONFIG_DIRS", "/nowhere")
    monkeypatch.setattr(live, "terminals", lambda: list(Tab.tabs))
    return Tab


def test_all_tabs_get_new_colours(themes, tabs):
    default("Retheme.profile")
    found = [tabs("Retheme"), tabs("Retheme"), tabs("Mine"), tabs("Retheme")]
    assert switch._terminals([], reread=True)
    assert [(t.now, t.colours) for t in found] == [
        ("Retheme", "new"), ("Retheme", "new"), ("Mine", "old"), ("Retheme", "new")]  # fmt: skip
    assert not switch._terminals([], reread=False), "nothing to do"


def test_windows_from_before_are_named(themes, tabs):
    """They know the themes' own profiles, but not the one for all."""
    default("Retheme.profile")
    tabs("Workbench 1.3-inspired", known=("Workbench 1.3-inspired", "Built-in"))
    with pytest.raises(live.BusError, match="1 open programs keep the old colours until reopened"):
        switch._terminals([])


# ------------------------------------------------------------------ from before 0.12


def as_before(themes, name):
    """Konsole's folder as 0.11 left it, with this theme loaded."""
    entries = store.register()
    for theme, v in themes.items():
        file = f"{konsole.FOLDER}{OWN(theme)}"
        entries[file] = [str(v.ref)]
        paths.place(file).write_bytes((v.folder / "kde" / file).read_bytes())
    store.delete(paths.place(n) for n in konsole.SHARED)
    store.set_register({n: o for n, o in entries.items() if n not in konsole.SHARED})
    default(OWN(name) if name else None)


def test_profiles_from_before_become_one(themes, capsys):
    cli.main(["amiga"])
    as_before(themes, "amiga")
    (paths.config() / "dolphinrc").write_text(f"[Desktop Entry]\nDefaultProfile={OWN('win95')}\n\n[General]\nx=1\n")
    capsys.readouterr()
    cli.main(["status"])
    assert "one profile for all themes now" in capsys.readouterr().err
    assert profiles() == ["Retheme.profile"] and shared() == OWN("amiga") and default() == "Retheme.profile"
    assert (paths.config() / "dolphinrc").read_text().strip() == "[General]\nx=1"
    assert not any(n.endswith(".profile") for n in store.register().keys() - set(konsole.SHARED))
    assert switch.changed(store.follow(themes["amiga"])[0]) == {}
    assert migrate.run() == [], "only once"
    cli.main(["undo"])
    assert default() is None


def test_profiles_of_the_users_stay(themes):
    as_before(themes, None)
    default("mine.profile")
    mine = paths.data() / "konsole/mine.profile"
    parent = paths.data() / "konsole" / OWN("win95")
    mine.write_text(f"[General]\nName=Mine\nParent={parent}\n")
    migrate.run()
    assert profiles() == [OWN("win95"), "mine.profile"], "it takes the rest from there"
    assert default() == "mine.profile"
    assert migrate.run() == []
