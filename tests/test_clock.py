"""The clock in a panel, whose size Plasma takes by the screen's real density."""

import json
import subprocess

import pytest

from retheme import cli, clock, layout, paths, store, switch
from retheme.kconfig import KFile
from retheme.layers import Content, Layer
from retheme.parts import APPLETS

LOOKS = "Containments][7][Applets][8][Configuration][Appearance"
LAPTOP, DESK = 141.7, 96.0


def bars(size="12", pixels="16", screen="0", **more):
    keys = {"autoFontAndSize": "false", "fontSize": size} | ({clock.PIXELS: pixels} if pixels else {}) | more
    return {
        "Containments][7": {"lastScreen": screen, "location": "4", "plugin": layout.PANEL},
        "Containments][7][Applets][8": {"plugin": clock.PLUGIN}, LOOKS: keys,
        "Containments][7][General": {"AppletOrder": "8"},
    }  # fmt: skip


@pytest.fixture
def desktop(home, complete, monkeypatch):
    folder = home / ".config"
    folder.mkdir()
    (folder / APPLETS).write_text(
        "[Containments][2]\nlastScreen=0\nlocation=4\nplugin=org.kde.panel\n\n"
        "[Containments][2][Applets][3]\nplugin=org.kde.plasma.digitalclock\n\n"
        "[Containments][2][Applets][3][Configuration][Appearance]\nautoFontAndSize=false\nfontSize=11\n\n"
        "[Containments][2][General]\nAppletOrder=3\n")  # fmt: skip
    monkeypatch.setattr(clock, "densities", lambda: (LAPTOP,))
    store.add(Layer("retro", {"panels": Content(settings={APPLETS: bars()})}))
    return folder


def looks(group=LOOKS):
    return dict(KFile.read(paths.config() / APPLETS).items(group))


def choose(size):
    """In the clock's own settings."""
    file = KFile.read(paths.config() / APPLETS)
    file.set(LOOKS, clock.SIZE, size)
    (paths.config() / APPLETS).write_text(file.text())


@pytest.mark.parametrize(("pixels", "density", "points"), [
    (16, LAPTOP, 8), (14, LAPTOP, 7), (12, LAPTOP, 6), (16, 96, 12), (13, 96, 10), (16, 192, 6), (1, 300, 1),
    (13, LAPTOP, 7),  # 12 or 14 pixels
])  # fmt: skip
def test_points_for_a_size_in_pixels(pixels, density, points):
    assert clock.points(pixels, density) == points


def test_a_clock_is_as_large_as_the_theme_wants_it(desktop):
    before = (desktop / APPLETS).read_text()
    cli.main(["retro"])
    assert looks()["fontSize"] == "8", "16 pixels here"
    assert looks()[clock.PIXELS] == "16"
    assert switch.changed(store.newest("retro")) == {}
    cli.main(["undo"])
    assert (desktop / APPLETS).read_text() == before


def test_loading_again_does_not_change_the_size_again(desktop):
    cli.main(["retro"])
    first = looks()
    cli.main(["retro"])
    assert looks() == first


def test_a_saved_clock_is_the_themes_own(desktop):
    cli.main(["retro"])
    cli.main(["save", "mine:panels"])
    mine = store.newest("mine").parts["panels"]
    assert mine.pointer == str(store.newest("retro").ref)


def test_going_back_to_a_theme_with_such_a_clock(desktop):
    store.add(Layer("plain", {"panels": Content(settings={APPLETS: bars("20", "")})}))
    cli.main(["retro"])
    cli.main(["plain"])
    assert looks()["fontSize"] == "20", "a theme that says nothing keeps its points"
    assert clock.PIXELS not in looks() and clock.POINTS not in looks()
    cli.main(["undo"])
    assert looks()["fontSize"] == "8"


def test_a_size_chosen_in_plasma_is_the_users(desktop):
    cli.main(["retro"])
    choose("14")
    assert set(switch.changed(store.newest("retro"))) == {"panels"}
    cli.main(["save", "mine:panels"])
    keys = store.newest("mine").parts["panels"].settings[APPLETS][LOOKS]
    assert keys["fontSize"] == "14" and clock.PIXELS not in keys and clock.POINTS not in keys
    cli.main(["mine"])
    assert looks()["fontSize"] == "14"


def test_another_screen_is_not_a_change(desktop, monkeypatch):
    cli.main(["retro"])
    monkeypatch.setattr(clock, "densities", lambda: (DESK,))
    assert switch.changed(store.newest("retro")) == {}
    cli.main(["retro"])
    assert looks()["fontSize"] == "12", "loading it again fits it to this one"


def test_each_panel_goes_by_its_screen(monkeypatch):
    monkeypatch.setattr(clock, "densities", lambda: (LAPTOP, DESK))
    assert clock.fitted(bars(screen="1"))[LOOKS]["fontSize"] == "12"
    assert clock.fitted(bars(screen="0"))[LOOKS]["fontSize"] == "8"
    assert clock.fitted(bars(screen="5"))[LOOKS]["fontSize"] == "12", "one that is not there now"
    assert clock.fitted(bars(screen="-1"))[LOOKS]["fontSize"] == "8"


@pytest.mark.parametrize("pixels", ["", "many", "0", "-3", "99999"])
def test_nonsense_leaves_the_points(monkeypatch, pixels):
    monkeypatch.setattr(clock, "densities", lambda: (LAPTOP,))
    keys = bars() | {LOOKS: {"fontSize": "12", clock.PIXELS: pixels}}
    assert clock.fitted(keys)[LOOKS]["fontSize"] == "12"
    assert clock.themed(clock.fitted(keys)) == keys


@pytest.mark.parametrize(("font", "pixels"), [
    ("Noto Sans,10,-1,5,400,0,0,0,0,0", 13), ("Retheme Chicago,10.5,-1,5,400", 14), ("Topaz,12", 16), ("A,-1,18,5,400", 18),
    (None, 13), ("", 13), ("Noto Sans", 13), ("A,many,-1", 13), ("A,nan", 13), ("A,inf,-1,5,400", 13),
])  # fmt: skip
def test_how_high_a_font_is(font, pixels):
    assert clock.letters(font) == (pixels, "400")


@pytest.mark.parametrize(("weight", "means"), [("450", "450"), ("700", "700"), ("50", "400"), ("", "400"), ("bold", "400"), ("9999", "400")])
def test_how_bold_a_font_is(weight, means):
    assert clock.letters(f"Noto Sans,10,-1,5,{weight}").weight == means


def test_a_clock_like_the_text(monkeypatch):
    monkeypatch.setattr(clock, "densities", lambda: (DESK,))
    keys = bars("11", clock.TEXT)
    assert clock.follows(keys) and not clock.follows(bars())
    large, small = clock.Letters(20, "700"), clock.Letters(16, "450")
    fitted = clock.fitted(keys, small)
    assert fitted[LOOKS]["fontSize"] == "12" and fitted[LOOKS]["fontWeight"] == "450" and clock.themed(fitted) == keys
    assert clock.refitted(fitted, large) == clock.fitted(keys, large)
    assert clock.refitted(clock.fitted(bars()), large) == clock.fitted(bars()), "a number of pixels stays what it is"
    assert clock.kept(fitted[LOOKS], "11") and not clock.kept(fitted[LOOKS] | {"fontWeight": "700"}, "11")
    plain = clock.fitted(keys)
    del plain[LOOKS]["fontWeight"]  # as Plasma does with what is usual
    assert clock.themed(plain) == keys and clock.kept(plain[LOOKS], "11")


def test_how_bold_the_user_wants_it(monkeypatch):
    monkeypatch.setattr(clock, "densities", lambda: (DESK,))
    fitted = clock.fitted(bars("11", clock.TEXT), clock.Letters(16, "450"))
    fitted[LOOKS]["fontWeight"] = "700"
    saved = clock.themed(fitted)
    assert saved == bars("11", clock.TEXT, fontWeight="700")
    assert clock.fitted(saved, clock.Letters(20, "450"))[LOOKS]["fontWeight"] == "700"


def test_without_a_screen_the_points_stay(monkeypatch):
    monkeypatch.setattr(clock, "densities", tuple)
    assert clock.fitted(bars())[LOOKS]["fontSize"] == "12"
    assert clock.themed(clock.fitted(bars())) == bars()


def test_what_plasma_does_not_write_down(monkeypatch):
    """A size of 10 is its own default, and gone from the file once somebody changes another setting of the clock."""
    monkeypatch.setattr(clock, "densities", lambda: (115.2,))
    fitted = clock.fitted(bars())
    assert fitted[LOOKS].pop("fontSize") == "10"
    assert clock.themed(fitted) == bars()


# ------------------------------------------------------------------ the screens


def screens(monkeypatch, *outputs):
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-9")
    text = json.dumps({"outputs": list(outputs)})
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, text, ""))
    clock.densities.cache_clear()
    try:
        return [round(d, 1) for d in clock.densities()]
    finally:
        clock.densities.cache_clear()


def output(width, height, mm, *, scale=1, priority=1, enabled=True):
    size = {"width": width, "height": height}
    return {"enabled": enabled, "connected": True, "priority": priority, "scale": scale, "currentModeId": "2",
            "modes": [{"id": "1", "size": {"width": 640, "height": 480}}, {"id": "2", "size": size}],
            "size": {"width": height, "height": width}, "sizeMM": {"width": mm[0], "height": mm[1]}}  # fmt: skip


def test_densities_of_the_screens(monkeypatch):
    laptop, large = output(1920, 1080, (344, 194), priority=2), output(3840, 2160, (597, 336), scale=2)
    assert screens(monkeypatch, laptop, large) == [81.7, 141.7], "in Plasma's order, and as programs see them"
    for unknown in ((0, 0), (-1, -1), (0, 210)):  # the second is what KWin says of virtual screens
        assert screens(monkeypatch, output(1280, 800, unknown)) == [clock.UNKNOWN]
    assert screens(monkeypatch, laptop, output(800, 600, (1, 1), enabled=False)) == [141.7]
    assert screens(monkeypatch, {"enabled": True}) == []
    assert screens(monkeypatch) == []


def test_no_session_no_program(monkeypatch):
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("it would crash"))
    clock.densities.cache_clear()
    assert clock.densities() == ()
    clock.densities.cache_clear()
