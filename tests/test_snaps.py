"""Programs installed as snaps get the theme's icon."""

import packs
import pytest

from retheme import cli, paths, snaps, switch
from retheme.kconfig import KFile

FIREFOX = """[Desktop Entry]
X-SnapInstanceName=firefox
Version=1.0
X-SnapAppName=firefox
Exec=/snap/bin/firefox %u
Icon=/snap/firefox/current/default256.png
Name=Firefox
Name[it]=Firefox
MimeType=text/html;
StartupWMClass=firefox_firefox
Actions=new-window;

[Desktop Action new-window]
Name=New Window
X-SnapAppName=firefox
Exec=/snap/bin/firefox --new-window
"""
FILE = "firefox_firefox.desktop"


@pytest.fixture
def snapd(home, tmp_path, monkeypatch, complete):
    """A computer with snaps, and two icon themes of which one has Firefox."""
    folder = tmp_path / "var/lib/snapd/desktop"
    monkeypatch.setenv("XDG_DATA_DIRS", f"{tmp_path}/usr/share:{folder}")
    (folder / "applications").mkdir(parents=True)
    (folder / "applications" / FILE).write_text(FIREFOX)
    icons("Full", "firefox", "libreoffice-calc", "calc")
    icons("Child", parent="Full")
    icons("Bare", "konsole")
    (home / ".config").mkdir()
    (home / ".config/kdeglobals").write_text("[Icons]\nTheme=Bare\n")
    return folder / "applications"


def icons(theme: str, *names: str, parent: str = "hicolor"):
    folder = paths.data() / "icons" / theme
    (folder / "22/apps").mkdir(parents=True)
    (folder / "index.theme").write_text(f"[Icon Theme]\nName={theme}\nInherits={parent}\nDirectories=22/apps\n")
    for name in names:
        (folder / f"22/apps/{name}.svg").write_text("<svg/>")


def copy(file: str = FILE):
    return paths.data() / "applications" / file


def link():
    return paths.data() / "icons/hicolor/256x256/apps/firefox.png"


@pytest.mark.parametrize("theme", ["Full", "Child"])
def test_a_snap_gets_the_icon_of_a_theme_that_has_one(snapd, theme):
    snaps.follow(theme)
    entry = KFile.read(copy())
    assert entry.get("Desktop Entry", "Icon") == "firefox"
    assert entry.get("Desktop Entry", "TryExec") == "/snap/bin/firefox", "gone from the menus with the snap"
    entry.set("Desktop Entry", "TryExec", None)
    entry.set("Desktop Entry", "Icon", "/snap/firefox/current/default256.png")
    assert entry.text().partition("\n")[2] == FIREFOX, "nothing else is different"
    assert str(link().readlink()) == "/snap/firefox/current/default256.png", "for other icon themes"
    snaps.follow(None)
    assert not copy().exists() and not link().is_symlink()


def test_a_theme_without_an_icon_for_it_leaves_it_alone(snapd):
    snaps.follow("Bare")
    assert not copy().exists() and not link().is_symlink()
    snaps.follow("Full")
    snaps.follow("Bare")
    assert not copy().exists() and not link().is_symlink()


def test_menu_entries_of_ones_own_are_never_touched(snapd):
    copy().parent.mkdir(parents=True)
    copy().write_text("[Desktop Entry]\nName=Mine\n")
    snaps.follow("Full")
    snaps.follow(None)
    assert copy().read_text() == "[Desktop Entry]\nName=Mine\n"
    copy().unlink()
    snaps.follow("Full")
    changed = copy().read_text().replace("Name=Firefox", "Name=Browser")
    copy().write_text(changed)  # with an editor, or by KDE's menu editor, which drops the first line
    snaps.follow("Bare")
    snaps.follow(None)
    assert copy().read_text() == changed
    assert link().is_symlink(), "its icon still has to lead somewhere"


def test_a_copy_keeps_up_with_its_snap(snapd):
    snaps.follow("Full")
    (snapd / FILE).write_text(FIREFOX.replace("MimeType=text/html;", "MimeType=text/html;image/webp;"))
    snaps.follow("Full")
    assert KFile.read(copy()).get("Desktop Entry", "MimeType") == "text/html;image/webp;"
    (snapd / FILE).unlink()
    snaps.follow("Full")
    assert not copy().exists() and not link().is_symlink()


def test_the_picture_of_the_same_program_from_elsewhere_stays(snapd, tmp_path):
    other = tmp_path / "usr/share/icons/hicolor/48x48/apps/firefox.png"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"png")
    snaps.follow("Full")
    assert copy().exists() and not link().is_symlink()


@pytest.mark.parametrize("file, lines, name", [
    ("libreoffice_calc.desktop", ("X-SnapAppName=calc", "X-SnapInstanceName=libreoffice"), "libreoffice-calc"),
    ("office_calc.desktop", ("X-SnapAppName=calc", "X-SnapInstanceName=office"), None),  # a calculator's, maybe
    ("firefox+beta_firefox.desktop", ("X-SnapAppName=firefox", "X-SnapInstanceName=firefox_beta"), "firefox"),
    ("x_firefox.desktop", ("X-SnapAppName=y", "X-SnapInstanceName=x", "X-SnapCommonID=firefox"), "firefox"),
])  # fmt: skip
def test_which_icon_is_meant(snapd, file, lines, name):
    text = "\n".join(("[Desktop Entry]", *lines, "Exec=env A=/b /snap/bin/it %U", "Icon=/snap/it/current/it.svg", ""))
    (snapd / file).write_text(text)
    snaps.follow("Full")
    entry = KFile.read(copy(file))
    assert entry.get("Desktop Entry", "Icon") == name
    assert entry.get("Desktop Entry", "TryExec") == (name and "/snap/bin/it")


def test_entries_that_name_an_icon_are_left_alone(snapd):
    (snapd / FILE).write_text(FIREFOX.replace("/snap/firefox/current/default256.png", "snap.firefox.icon"))
    snaps.follow("Full")
    assert not copy().exists()


def test_it_comes_with_a_themes_icons_and_goes_with_undo(snapd):
    for name in ("win95", "amiga"):
        theme = packs.install(name)[0]
        folder = paths.data() / "icons" / str(theme.value("kdeglobals", "Icons", "Theme"))
        if not folder.exists():
            icons(folder.name)
        (folder / "22/apps").mkdir(parents=True, exist_ok=True)
        (folder / "22/apps/firefox.svg").write_text("<svg/>")
        (folder / "index.theme").write_text("[Icon Theme]\nDirectories=22/apps\n")
    cli.main(["win95:-look.icons"])
    assert not copy().exists(), "no icons from a theme"
    cli.main(["win95"])
    assert copy().exists()
    cli.main(["amiga:look.colors"])
    assert copy().exists()
    cli.main(["amiga"])
    switch.undo()
    assert copy().exists(), "back to the icons of win95"
    switch.undo()
    switch.undo()
    assert not copy().exists() and not link().is_symlink()
    assert KFile.read(paths.config() / "kdeglobals").get("Icons", "Theme") == "Bare"
