"""Loading a look: check, back up, write, tell the desktop, verify."""

from __future__ import annotations

import gettext
import os
import shutil
import time
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from retheme import assets, live, paths, shortcuts
from retheme.kconfig import KFile, base_name, write_atomic
from retheme.parts import APPLETS
from retheme.snapshot import (
    Change, Snapshot, Wallpaper, capture, image_file, plan, plan_files,
)  # fmt: skip
from retheme.theme import themes

KEEP_UNDO = 10
ACCENT = ("General", "accentColorFromWallpaper")
SHORTCUTS = "kglobalshortcutsrc"


class SwitchError(RuntimeError):
    """Nothing was changed, or what was changed could not be confirmed."""


@dataclass
class Result:
    changes: list[Change]
    warnings: list[str] = field(default_factory=list)


def take(
    name: str,
    parts: Iterable[str] = ("look",),
    title: str = "",
    wallpapers: list[Wallpaper] | None = None,
) -> Snapshot:
    """A snapshot of the desktop as it is, wallpaper included."""
    parts = tuple(parts)
    s = capture(name, parts, title)
    if wallpapers is not None:
        s.wallpapers = [replace(w) for w in wallpapers]
    elif "look" in parts and live.running(live.PLASMA[0]):
        s.wallpapers = live.wallpapers()
    return s


# ------------------------------------------------------------------ undo


def _undo_folder() -> Path:
    return paths.state() / "undo"


def undo_entries() -> list[Path]:
    """Saved states, newest first."""
    folder = _undo_folder()
    return sorted((p for p in folder.glob("[0-9]*") if p.is_dir()), reverse=True)


def _push_undo(target: Snapshot, before: str, wallpapers: list[Wallpaper]) -> None:
    """Keep what loading ``target`` is about to change."""
    s = take("undo", target.parts, wallpapers=wallpapers if "look" in target.parts else [])
    s.title = before
    for file, groups in target.parts.get("shortcuts", {}).items():
        # the same for shortcuts, which are otherwise left alone when a snapshot lacks them
        for group, keys in groups.items():
            have = s.parts["shortcuts"].setdefault(file, {}).setdefault(group, {})
            have.update({k: None for k in keys if k not in have})
    for part, names in target.files.items():
        have = s.files.setdefault(part, {})
        # files that are not there yet: undoing removes them
        have.update({n: None for n in names if n not in have and not paths.place(n).exists()})
    s.save(_undo_folder() / f"{time.time_ns():020d}")
    for old in undo_entries()[KEEP_UNDO:]:
        shutil.rmtree(old)


def undo(*, restart: bool = True) -> tuple[Snapshot, Result]:
    entries = undo_entries()
    if not entries:
        raise SwitchError("nothing to undo")
    s = Snapshot.load(entries[0] / "snapshot.json")
    result = load(s, backup=False, force=True, restart=restart)
    if "look" in s.parts:
        set_current("" if s.title == "the previous look" else s.title)
    shutil.rmtree(entries[0])
    return s, result


# ------------------------------------------------------------------ current look


def current() -> str:
    """Name of the look loaded last ("" if none)."""
    file = paths.state() / "current"
    return file.read_text().strip() if file.exists() else ""


def set_current(name: str) -> None:
    write_atomic(paths.state() / "current", f"{name}\n".encode())


# ------------------------------------------------------------------ loading


def load(
    s: Snapshot, *, backup: bool = True, force: bool = False, restart: bool = True
) -> Result:
    """Load every part in ``s`` (choose with ``Snapshot.only``). Raises
    :class:`SwitchError` before changing anything if something it needs is missing
    (``force``: only warns). ``restart``: restart Plasma if fonts changed."""
    lacking = assets.missing(s)
    if lacking and not force:
        raise SwitchError("not installed: " + "; ".join(lacking))
    warnings = [f"not installed: {x}" for x in lacking]
    plasma = live.running(live.PLASMA[0])
    # asked for now: a new panel layout brings its own wallpaper along
    present = live.wallpapers() if plasma else []
    changes, _ = plan(s)
    rearrange = any(c.part == "panels" for c in changes)
    ask_kwin = "shortcuts" in s.parts and live.running(live.KEYS[0])

    managed = False
    if rearrange and plasma:
        # Plasma writes its layout when it stops, and only reads it when it starts
        managed = live.stop_plasma()
    try:
        if backup:
            _push_undo(s, current(), present)
        changes, edited = plan(s)
        files = plan_files(s)
        if ask_kwin:
            edited.pop(SHORTCUTS, None)
        follow = _write(s, edited, files)
        left = [c for c in plan(s)[0] if c.part == "panels"]
    finally:
        if rearrange and plasma:
            live.start_plasma(managed)

    pictures = s.wallpapers if "look" in s.parts else present if rearrange else []
    warnings += _tell(replace(s, wallpapers=pictures), changes, restart and not rearrange)
    if rearrange and plasma:
        warnings += _check_panels(s)
    if ask_kwin:
        warnings += _set_shortcuts([c for c in changes if c.part == "shortcuts"])
    checked = ("panels", "shortcuts") if ask_kwin else ("panels",)  # by now, or just above
    left += [c for c in plan(s)[0] + plan_files(s) if c.part not in checked
             and not (follow and (c.group, c.key) == ACCENT)]  # fmt: skip
    if follow:
        _set_accent(True)
    if left:
        # something still running wrote its own values back
        names = ", ".join(sorted({f"{c.file} [{c.group}] {c.key}" for c in left})[:5])
        raise SwitchError(f"{len(left)} settings did not stick: {names}")
    if s.name != "undo" and "look" in s.parts:
        set_current(s.name)
    return Result(changes + files, warnings)


def _write(s: Snapshot, edited: dict[str, KFile], files: list[Change]) -> bool:
    """Write settings and files. Returns whether the accent colour is to follow the
    wallpaper again once everything is in place."""
    config = paths.config()
    follow = False
    if "look" in s.parts:
        # While Plasma takes the accent colour from the wallpaper, changing the wallpaper
        # makes it rewrite the colours. Off first; on again (if wanted) at the end.
        follow = s.value("kdeglobals", *ACCENT) == "true"
        _set_accent(False)
        if follow:
            edited.setdefault("kdeglobals", KFile.read(config / "kdeglobals"))
            edited["kdeglobals"].set(*ACCENT, "false")
    for file, content in edited.items():
        content.write(config / file)
    for c in files:
        target = paths.place(c.file)
        if c.new is None:
            target.unlink(missing_ok=True)
        else:
            write_atomic(target, paths.place(c.file, s.source).read_bytes())
    if "look" in s.parts:
        marker = config / "kdedefaults" / "package"
        if s.package:
            write_atomic(marker, s.package.encode())
        elif s.complete:
            marker.unlink(missing_ok=True)
    return follow


def _set_accent(on: bool) -> None:
    file = paths.config() / "kdeglobals"
    content, value = KFile.read(file), str(on).lower()
    if (content.get(*ACCENT) or "false") == value:
        return
    content.set(*ACCENT, value)
    content.write(file)
    try:
        live.notify_config("kdeglobals", [ACCENT])
        time.sleep(0.3)  # signals are not answered: let Plasma read the setting
    except live.BusError:
        pass  # no session: it is read at the next login


def _check_panels(s: Snapshot) -> list[str]:
    layout = s.parts["panels"].get(APPLETS, {})
    want = sum(keys.get("plugin") == "org.kde.panel" for keys in layout.values())
    end = time.monotonic() + 5
    while (have := live.panels()) != want:
        if time.monotonic() > end:
            return [f"the layout has {want} panels, Plasma shows {have}"]
        time.sleep(0.2)
    return []


def _set_shortcuts(changes: list[Change]) -> list[str]:
    """KWin keeps the shortcuts in memory: have it change them, and it writes the file."""
    warnings, todo, others = [], [], []
    try:
        known = live.shortcut_actions()
    except live.BusError as error:
        return [f"shortcuts: {error}"]
    for c in changes:
        action = shortcuts.action(c.group, c.key)
        if c.key.startswith("_k_") or tuple(action[:2]) not in known:
            others.append(c)  # their program is not running, or gone: for the next login
            continue
        try:
            todo.append((action, [shortcuts.code(k) for k in shortcuts.active(c.new)], c))
        except ValueError as error:
            warnings.append(f"shortcut “{c.key}”: {error}")
    try:
        for action, _, _ in todo:  # all free first: two actions may be swapping their keys
            live.set_shortcut(action, [])
        for action, codes, _ in todo:
            if codes:
                live.set_shortcut(action, codes)
    except live.BusError as error:
        warnings.append(f"shortcuts: {error}")
    file = paths.config() / SHORTCUTS
    end = time.monotonic() + 3
    while todo and time.monotonic() < end:  # KWin writes a moment later
        content = KFile.read(file)
        if all(shortcuts.same(c.group, c.key, content.get(c.group, c.key), c.new)
               for _, _, c in todo):  # fmt: skip
            break
        time.sleep(0.2)
    if others:
        content = KFile.read(file)
        for c in others:
            content.set(c.group, c.key, c.new)
            content.drop_empty(c.group) if c.new is None else None
        content.write(file)
    content = KFile.read(file)
    refused = [c.key for c in changes
               if not shortcuts.same(c.group, c.key, content.get(c.group, c.key), c.new)]  # fmt: skip
    if refused:
        warnings.append("KWin did not accept the keys for: " + ", ".join(refused))
    return warnings


def _tell(s: Snapshot, changes: list[Change], restart: bool) -> list[str]:
    """Have the running desktop pick up the changes; problems come back as warnings."""
    warnings: list[str] = []

    def attempt(what: str, action, *args) -> None:
        try:
            action(*args)
        except live.BusError as error:
            warnings.append(f"{what}: {error}")

    if not live.running("org.kde.KWin"):
        warnings.append("no running Plasma session found: log in again to see the changes")
        return warnings
    by_file: dict[str, list[Change]] = {}
    for c in changes:
        if c.part not in ("panels", "shortcuts"):  # Plasma and KWin have these already
            by_file.setdefault(c.file.removeprefix("kdedefaults/"), []).append(c)
    # wallpaper first: Plasma may take an accent colour from it, which the colours then replace
    if s.wallpapers:
        if live.running(live.PLASMA[0]):
            attempt("wallpaper", _wallpapers, s)
        else:
            warnings.append("Plasma is not running: the wallpaper was not changed")
    for file, items in by_file.items():
        if "/" not in file:
            attempt(file, live.notify_config, file, {(c.group, base_name(c.key)) for c in items})
    keys = {(c.group, base_name(c.key)) for c in by_file.get("kdeglobals", [])}
    if any(g.startswith("Color") or k == "ColorScheme" for g, k in keys):
        attempt("colours", live.notify_global, live.PALETTE)
    if any("font" in k.lower() or k == "fixed" for _, k in keys):
        attempt("fonts", live.notify_global, live.FONT)
        attempt("fonts", live.refresh_fonts)
        if restart and live.running(live.PLASMA[0]):
            attempt("Plasma", live.restart_plasma)
    if any(g == "Icons" for g, _ in keys):
        attempt("icons", live.refresh_icons)
    if ("KDE", "widgetStyle") in keys:
        attempt("widgets", live.notify_global, live.STYLE)
    elif "Kvantum/kvantum.kvconfig" in by_file:
        attempt("widgets", _reload_style)
    if "kcminputrc" in by_file:
        attempt("pointer", live.notify_global, live.CURSOR)
    attempt("KWin", live.reconfigure_kwin)
    if "look" in s.parts:
        attempt("terminals", _terminals, changes)
    return warnings


PROFILE = ("Desktop Entry", "DefaultProfile")


def _profile_names(file: str | None) -> list[str]:
    """What Konsole may call its default profile, given the user's setting for it."""
    if not file:  # the distribution's choice
        folders = os.environ.get("XDG_CONFIG_DIRS", "/etc/xdg").split(":")
        found = (KFile.read(Path(d) / "konsolerc").get(*PROFILE) for d in folders if d)
        file = next(filter(None, found), None)
    if file:
        path = paths.find_data(f"konsole/{file}")
        name = KFile.read(path).get("General", "Name") if path else None
        return [name or file.removesuffix(".profile")]
    # the built-in one, whose name is translated
    catalogues = (gettext.translation("konsole", folder, fallback=True)
                  for folder in ("/usr/share/locale", "/usr/share/locale-langpack"))  # fmt: skip
    names = (c.pgettext("Name of the built-in profile", "Built-in") for c in catalogues)
    return list(dict.fromkeys((*names, "Built-in")))


def _terminals(changes: list[Change]) -> None:
    """Give open terminals the new default profile, except those with one of the user's
    choice: neither the previous default nor a theme's."""
    file = paths.config() / "konsolerc"
    new = KFile.read(file).get(*PROFILE)
    names = _profile_names(new)
    replaced = {t.name for t in themes().values()}
    for c in changes:
        if (c.file, c.group, c.key) == ("konsolerc", *PROFILE):
            replaced |= set(_profile_names(c.old))
    failed = set()
    for terminal in live.terminals():
        try:
            now = terminal.profile()
            if now in replaced and now not in names and not any(map(terminal.set_profile, names)):
                failed.add(terminal.service)
        except live.BusError:
            failed.add(terminal.service)  # closed just now, or busy
    if new is None:
        content = KFile.read(file)
        if content.get(*PROFILE) is not None:  # windows save the default they are given
            content.set(*PROFILE, None)
            content.write(file)
    if failed:
        raise live.BusError(f"{len(failed)} open programs keep the old colours until reopened")


def _reload_style() -> None:
    """Running programs only load a widget style again if its name changes, and two Kvantum
    themes share one: show them another for a moment."""
    file = paths.config() / "kdeglobals"
    content = KFile.read(file)
    style = content.get("KDE", "widgetStyle")
    try:
        content.set("KDE", "widgetStyle", "Fusion")
        content.write(file)
        live.notify_config("kdeglobals", [("KDE", "widgetStyle")])
        live.notify_global(live.STYLE)
        time.sleep(0.5)
    finally:
        content = KFile.read(file)
        content.set("KDE", "widgetStyle", style)
        content.write(file)
    live.notify_config("kdeglobals", [("KDE", "widgetStyle")])
    live.notify_global(live.STYLE)


def _wallpapers(s: Snapshot) -> None:
    """Set each screen's wallpaper; a theme's single one goes on every screen."""
    present = live.screens()
    for screen in present:
        w = next((w for w in s.wallpapers if w.screen == screen), s.wallpapers[0])
        w = replace(w, screen=screen)
        picture = image_file(w)
        if picture and not picture.exists() and w.copy and s.folder:
            w.config = {**w.config, "Image": f"file://{s.folder / w.copy}"}
        live.set_wallpaper(w)
