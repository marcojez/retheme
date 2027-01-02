"""Talking to the running desktop over D-Bus (through ``busctl``)."""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import tempfile
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from retheme.layers import Wallpaper

PLASMA = ("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell")
UNIT = "plasma-plasmashell.service"
KWIN = "org.kde.KWin"
KEYS = ("org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel")
# KGlobalSettings::ChangeType
PALETTE, FONT, STYLE, SETTINGS, ICON, CURSOR = range(6)


class BusError(RuntimeError):
    pass


def _busctl(*args: str) -> str:
    try:
        run = subprocess.run(["busctl", "--user", *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BusError(str(error)) from error
    if run.returncode:
        raise BusError(run.stderr.strip() or f"busctl failed ({run.returncode})")
    return run.stdout


def running(service: str) -> bool:
    try:
        out = _busctl("--json=short", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus",
                      "org.freedesktop.DBus", "NameHasOwner", "s", service)  # fmt: skip
    except BusError:
        return False
    return bool(json.loads(out)["data"][0])


def _emit(path: str, interface: str, signal: str, *args: str) -> None:
    _busctl("emit", path, interface, signal, *args)


# ------------------------------------------------------------------ the layout on disk

#: Anything written to this file in a script makes Plasma write all it has for it.
_SIZES = ('const f = new ConfigFile("plasmashellrc"); f.group = "retheme"; '
          'f.writeEntry("now", "1"); f.deleteEntry("now");')  # fmt: skip


def write_layout(*, finish: bool = False) -> None:
    """Have Plasma write down the panels now: it does so up to ten seconds after a change, and
    until then only it knows them. ``finish``: leave its edit mode, if it is in it, which
    writes the widgets, too."""
    if not running(PLASMA[0]):
        return
    with contextlib.suppress(BusError):  # nobody else can say what is missing
        if finish:
            _busctl("set-property", *PLASMA, "editMode", "b", "false")
        _busctl("call", *PLASMA, "evaluateScript", "s", _SIZES)


# ------------------------------------------------------------------ wallpaper


def screens() -> list[int]:
    """Plasma's screen numbers."""
    script = "print(desktops().map(d => d.screen).filter(s => s >= 0).join(' '))"
    out = json.loads(_busctl("--json=short", "call", *PLASMA, "evaluateScript", "s", script))
    return sorted({int(s) for s in out["data"][0].split()})


def wallpapers() -> list[Wallpaper]:
    """The wallpaper of each screen."""
    found = []
    for screen in screens():
        reply = json.loads(_busctl("--json=short", "call", *PLASMA, "wallpaper", "u", str(screen)))
        config = {k: _setting(k, v["type"], v["data"]) for k, v in reply["data"][0].items()
                  if not k.endswith("Default")}  # fmt: skip
        plugin = str(config.pop("wallpaperPlugin", ""))
        if plugin:
            found.append(Wallpaper(screen, plugin, config))
    return found


def _setting(key: str, kind: str, value: object) -> object:
    """A wallpaper setting; colours, a number or text depending on who set them, marked."""
    if kind == "(u)":
        return {"color": _rgb(value[0])}  # type: ignore[index]
    if kind == "s" and key.endswith("Color"):
        return {"color": _rgb(int(value[1:].rjust(8, "f"), 16)) if _HEX.fullmatch(value) else value}  # type: ignore[index, arg-type]
    return value


_HEX = re.compile("#([0-9a-fA-F]{2}){3,4}")


def _hex(colour: str) -> str:
    """The same as ``#rrggbb``, or ``#aarrggbb``. Plasma understands that in its file and while it runs: there, it takes
    KConfig's text for no colour at all, which is black."""
    parts = colour.split(",")
    if len(parts) not in (3, 4) or not all(p.strip().isdecimal() and int(p) < 256 for p in parts):
        return colour
    return "#" + "".join(f"{int(p):02x}" for p in parts[3:] + parts[:3])


def _rgb(argb: int) -> str:
    """KConfig's text for a colour, from Qt's number."""
    parts = [argb >> 16 & 255, argb >> 8 & 255, argb & 255]
    if argb >> 24 != 255:
        parts.append(argb >> 24)
    return ",".join(map(str, parts))


def set_wallpaper(w: Wallpaper) -> None:
    colours = {k: v["color"] for k, v in w.config.items() if isinstance(v, dict) and "color" in v}
    args: list[str] = []
    count = 0
    for key, value in w.config.items():
        if isinstance(value, bool):
            args += [key, "b", str(value).lower()]
        elif isinstance(value, int):
            args += [key, "i", str(value)]
        elif isinstance(value, float):
            args += [key, "d", repr(value)]
        elif isinstance(value, list) and all(isinstance(v, str) for v in value):
            args += [key, "as", str(len(value)), *value]
        elif isinstance(value, str):
            args += [key, "s", value]
        else:  # geometry and the like: Plasma's own bookkeeping
            continue
        count += 1
    _busctl("call", *PLASMA, "setWallpaper", "sa{sv}u", w.plugin, str(count), *args, str(w.screen))
    if colours:  # which setWallpaper does not take in the form Plasma reports them
        group = json.dumps(["Wallpaper", w.plugin, "General"])
        writes = "".join(f"d.writeConfig({json.dumps(k)}, {json.dumps(_hex(v))});"
                         for k, v in colours.items())  # fmt: skip
        script = (f"for (const d of desktops()) if (d.screen == {w.screen}) "
                  f"{{ d.currentConfigGroup = {group}; {writes} }}")  # fmt: skip
        _busctl("call", *PLASMA, "evaluateScript", "s", script)


# ------------------------------------------------------------------ telling programs


# ------------------------------------------------------------------ terminals

#: Konsole, and programs that show its terminal in a panel
TERMINALS = ("org.kde.konsole", "org.kde.yakuake", "org.kde.dolphin", "org.kde.kate",
             "org.kde.kdevelop")  # fmt: skip


@dataclass(frozen=True)
class Terminal:
    """A terminal tab, or (``window``) a window, whose profile is the one for new tabs."""

    service: str
    path: str

    @property
    def window(self) -> bool:
        return self.path.startswith("/Windows/")

    def _call(self, tab: str, window: str, *args: str) -> str:
        kind, method = ("Window", window) if self.window else ("Session", tab)
        return _busctl("--json=short", "call", self.service, self.path,
                       f"org.kde.konsole.{kind}", method, *args)  # fmt: skip

    def profile(self) -> str:
        return json.loads(self._call("profile", "defaultProfile"))["data"][0]

    def set_profile(self, name: str) -> bool:
        """Whether it worked. A profile it does not know is ignored without an error; and it
        reports one although it worked, as other programs may not set the environment, which
        is also in a profile."""
        with contextlib.suppress(BusError):
            self._call("setProfile", "setDefaultProfile", "s", name)
        return self.profile() == name


def _open(*names: str) -> bool:
    """Whether one of these programs is, of which each window may be a process with a name of its own."""
    try:
        found = _busctl("list", "--no-legend", "--acquired")
    except BusError:
        return False
    return any(line.startswith(names) for line in found.splitlines())


def editors() -> bool:
    """Whether Kate or KWrite is open."""
    return _open("org.kde.kate-", "org.kde.kwrite-")


def dolphin() -> bool:
    return _open("org.kde.dolphin-")


def terminals() -> list[Terminal]:
    names = (x["name"] for x in json.loads(_busctl("--json=short", "list", "--acquired")))
    return [
        Terminal(name, path)
        for name in names if name.startswith(TERMINALS)
        for path in _busctl("tree", "--list", name).split()
        if re.fullmatch(r"/(Sessions|Windows)/\d+", path)
    ]  # fmt: skip


# ------------------------------------------------------------------ settings


def notify_config(file: str, keys: Iterable[tuple[str, str]]) -> None:
    """KConfig's own change signal: (group, key) pairs of ``file``."""
    groups: dict[str, list[str]] = {}
    for group, key in keys:
        groups.setdefault(group.replace("][", "\x1d"), []).append(key)
    args = [str(len(groups))]
    for group, names in groups.items():
        args += [group, str(len(names))]
        for name in names:
            raw = name.encode()
            args += [str(len(raw)), *(str(b) for b in raw)]
    _emit(f"/{file}", "org.kde.kconfig.notify", "ConfigChanged", "a{saay}", *args)


def notify_global(change: int, argument: int = 0) -> None:
    _emit("/KGlobalSettings", "org.kde.KGlobalSettings", "notifyChange", "ii", str(change),
          str(argument))  # fmt: skip


def refresh_fonts() -> None:
    _emit("/KDEPlatformTheme", "org.kde.KDEPlatformTheme", "refreshFonts")


def refresh_icons() -> None:
    for group in range(6):
        _emit("/KIconLoader", "org.kde.KIconLoader", "iconChanged", "i", str(group))


def _systemctl(*args: str) -> int:
    try:
        run = subprocess.run(["systemctl", "--user", *args], capture_output=True, timeout=50)
    except (OSError, subprocess.SubprocessError) as error:
        raise BusError(str(error)) from error
    return run.returncode


def _wait(present: bool, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while running(PLASMA[0]) != present:
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def stop_plasma() -> bool:
    """Stop the panels and desktop (windows stay). Returns whether systemd runs them, which
    :func:`start_plasma` needs to know."""
    managed = _systemctl("is-active", "--quiet", UNIT) == 0
    if managed:
        _systemctl("stop", UNIT)
    else:
        _busctl("call", PLASMA[0], "/MainApplication", "org.qtproject.Qt.QCoreApplication", "quit")
    if not _wait(False, 15):
        raise BusError("Plasma did not stop")
    return managed


def start_plasma(managed: bool) -> None:
    """Start them again; returns once they are back."""
    if managed:
        # systemd refuses a fourth start within a minute, unless its count is cleared
        _systemctl("reset-failed", UNIT)
        _systemctl("start", UNIT)
    else:
        try:
            subprocess.Popen(["plasmashell", "--no-respawn"], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)  # fmt: skip
        except OSError as error:
            raise BusError(str(error)) from error
    end = time.monotonic() + 20
    while time.monotonic() < end:
        try:
            if running(PLASMA[0]) and screens():
                return
        except BusError:
            pass  # on the bus, but not ready to answer
        time.sleep(0.1)
    raise BusError("Plasma did not come back; start it with: kstart plasmashell")


def restart_plasma() -> None:
    """Restart the panels: Plasma's own text keeps the fonts it started with."""
    start_plasma(stop_plasma())


def panels() -> int:
    """How many panels there are."""
    out = json.loads(_busctl("--json=short", "call", *PLASMA, "evaluateScript", "s",
                             "print(panels().length)"))  # fmt: skip
    return int(out["data"][0])


def since(service: str) -> float:
    """When the program with this D-Bus name was started, in seconds since 1970."""
    pid = json.loads(_busctl("--json=short", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus",
                             "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", service))["data"][0]  # fmt: skip
    try:
        ticks = int(Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19])
    except (OSError, ValueError, IndexError) as error:
        raise BusError(f"{service}: {error}") from None
    return time.time() - time.clock_gettime(time.CLOCK_BOOTTIME) + ticks / os.sysconf("SC_CLK_TCK")


def teach_kwin(fonts: Iterable[Path]) -> None:
    """Have KWin, which writes the windows' titles, load these font files: like all of Qt's programs it only
    looks once which fonts there are, and it runs until one logs out. Only text whose font is set after
    that gets them, so this comes before a theme's settings."""
    loaders = "".join(f"  FontLoader {{ source: {json.dumps(f.as_uri())} }}\n" for f in fonts)
    with tempfile.NamedTemporaryFile("w", suffix=".qml", prefix="retheme-fonts-") as file:
        file.write(f"import QtQuick\nItem {{\n{loaders}}}\n")
        file.flush()
        for method, *args in (("loadDeclarativeScript", "ss", file.name, "retheme-fonts"), ("start",),
                              ("unloadScript", "s", "retheme-fonts")):  # fmt: skip
            _busctl("call", KWIN, "/Scripting", "org.kde.kwin.Scripting", method, *args)


def reconfigure_kwin() -> None:
    _busctl("call", KWIN, "/KWin", "org.kde.KWin", "reconfigure")


def link_favourite(agent: str, resource: str, activity: str, wanted: bool) -> None:
    """Add a program to the application menu's favourites, or take it out."""
    _busctl("call", "org.kde.ActivityManager", "/ActivityManager/Resources/Linking",
            "org.kde.ActivityManager.ResourcesLinking", "LinkResourceToActivity" if wanted
            else "UnlinkResourceFromActivity", "sss", agent, resource, activity)  # fmt: skip


# ------------------------------------------------------------------ shortcuts


def shortcut_actions() -> set[tuple[str, str]]:
    """(component, action) of every shortcut KWin manages."""
    def ask(*args: str) -> list[list[str]]:
        return json.loads(_busctl("--json=short", "call", *KEYS, *args))["data"][0]

    found = set()
    for component in ask("allMainComponents"):
        for action in ask("allActionsForComponent", "as", str(len(component)), *component):
            found.add((action[0], action[1]))
    return found


def set_shortcut(action: list[str], codes: list[tuple[int, int, int, int]]) -> None:
    """Give an action these keys; the program it belongs to is told as well."""
    numbers = [str(n) for keys in codes for n in (4, *keys)]
    _busctl("call", *KEYS, "setForeignShortcutKeys", "asa(ai)", str(len(action)), *action,
            str(len(codes)), "--", *numbers)  # fmt: skip
