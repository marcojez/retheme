"""Loading themes: check, back up, write, tell the desktop, verify."""

from __future__ import annotations

import gettext
import os
import re
import shutil
import time
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from retheme import (
    assets, clock, config, favourites, gtk, konsole, live, paths, personal, shortcuts, snaps, state, store, zoom,
)  # fmt: skip
from retheme.kconfig import KFile, base_name, write_atomic
from retheme.layout import PANEL
from retheme.layers import (
    STEP, Change, Content, Layer, Ref, Wallpaper, capture, digest, image_file, personal_values, plan,
    plan_bar, plan_files, plan_menu,
)  # fmt: skip
from retheme.parts import APPLETS, BAR, DOLPHIN, LAYOUT, PARTS, within
from retheme.state import REDO, UNDO, current, loaded, set_loaded, undo_entries

__all__ = ["current", "load", "loaded", "redo", "save", "set_loaded", "take", "undo", "undo_entries"]

KEEP_UNDO = 10
ACCENT = ("General", "accentColorFromWallpaper")
SHORTCUTS = "kglobalshortcutsrc"
ICONS = "look.icons"


class SwitchError(RuntimeError):
    """Nothing was changed, or what was changed could not be confirmed."""


@dataclass
class Result:
    changes: list[Change]
    warnings: list[str] = field(default_factory=list)
    #: some of the theme's fonts were not there when the last one was loaded
    new_fonts: bool = False


def take(
    name: str,
    parts: Iterable[str],
    title: str = "",
    wallpapers: list[Wallpaper] | None = None,
) -> Layer:
    """These parts of the desktop as it is, wallpaper included."""
    parts = tuple(parts)
    s = capture(name, parts, title, extra=config.extra_paths() if "extra" in parts else ())
    if "look.wallpaper" in parts:
        if wallpapers is None and live.running(live.PLASMA[0]):
            wallpapers = live.wallpapers()
        if wallpapers:
            found = Content(wallpapers=[replace(w) for w in wallpapers], theme=name)
            s.parts = {p: found if p == "look.wallpaper" else s.parts[p]
                       for p in PARTS if p in s.parts or p == "look.wallpaper"}  # fmt: skip
    return s


# ------------------------------------------------------------------ undo and redo


def _keep(kind: str, target: Layer, wallpapers: list[Wallpaper]) -> None:
    """Keep what loading ``target`` is about to change, as a step of this kind."""
    parts = set(target.parts)
    if parts & {"panels", BAR}:  # one is in the other
        parts |= {"panels", BAR}
    s = take(STEP, parts, wallpapers=wallpapers)
    store.note_uses(s)
    for part, content in target.parts.items():
        if part not in s.parts and part != "look.wallpaper":
            s.parts[part] = Content(source=paths.roots())  # the user's own paths, if the configuration has none
        if within(part, "shortcuts"):
            # shortcuts are left alone if a theme lacks them: note those that are to go again
            for file, groups in content.settings.items():
                for group, keys in groups.items():
                    have = s.parts[part].settings.setdefault(file, {}).setdefault(group, {})
                    have.update({k: None for k in keys if k not in have})
        for name in content.files:  # the same for files, and the configuration may not know those that are there
            s.parts[part].files.setdefault(name, digest(paths.place(name)))
    s.title = " + ".join(dict.fromkeys(Ref.parse(r).name for r in loaded().values()))
    folder = state.folder(kind) / f"{time.time_ns():020d}"
    s.save(folder)
    state.write(folder, loaded())
    for old in state.entries(kind)[KEEP_UNDO:]:
        shutil.rmtree(old)


def undo(*, restart: bool = True) -> tuple[Layer, Result]:
    """Go back to before the last load. What is there now becomes a step of redo."""
    return _go(UNDO, REDO, restart)


def redo(*, restart: bool = True) -> tuple[Layer, Result]:
    """Take back the last undo, which can then be done again."""
    return _go(REDO, UNDO, restart)


def _go(kind: str, other: str, restart: bool) -> tuple[Layer, Result]:
    """To the newest step of this kind, which makes one of the other."""
    entries, before = state.entries(kind), state.entries(other)
    if not entries:
        raise SwitchError("nothing to undo" if kind == UNDO else "nothing to redo: that takes an undo, and no theme loaded since")
    step = Layer.load(entries[0])
    if older := zoom.noted(entries[0]):
        sizes, step.parts[DOLPHIN].silent = older
        if sizes:
            step.parts[DOLPHIN].settings[zoom.FILE] = sizes
    s, trouble = store.follow(step)
    try:
        result = load(s, step=other, force=True, restart=restart, trouble=trouble)
    except Exception:
        # the step is still there to try again, so what it got to is not one to come back to
        for new in set(state.entries(other)) - set(before):
            shutil.rmtree(new)
        raise
    origins = state.read(entries[0])
    # (the wallpaper is not in ``s`` if Plasma was not there to ask)
    set_loaded({p: origins.get(p) for p in (*s.parts, "look.wallpaper")})
    result.warnings += _name_snaps(s)
    shutil.rmtree(entries[0])
    store.tidy()
    return s, result


# ------------------------------------------------------------------ what was changed

_KEPT_BY_PLASMA = re.compile(
    r"ItemGeometries.*|activityId|immutability|lastScreen|shell|PreloadWeight|CurrentPreset"
    r"|(popup|Dialog)(Width|Height)|knownItems|UserBackgroundHints"
)
#: the tray's own widgets, and its list of them
_FILLED_IN = ("formfactor", "location", "wallpaperplugin", "actionsOrder")
_TRAYS = re.compile(r"\]\[Applets\]\[\d+\](\[Applets\]\[|\[General$)")


def changed(layer: Layer) -> dict[str, list[Change]]:
    """What is different on the desktop from these parts, except for what Plasma rearranges by
    itself."""
    out: dict[str, list[Change]] = {}
    now = KFile.read(paths.config() / "kdeglobals").get(*ACCENT)
    follows = now == layer.value("kdeglobals", *ACCENT) == "true"
    for change in (*plan(layer)[0], *plan_files(layer), *plan_menu(layer), *plan_bar(layer)):
        # (a menu bar changes the panels, whose part the theme may not have)
        if change.part in layer.parts and not _by_itself(change, follows, layer):
            out.setdefault(change.part, []).append(change)
    if layer.wallpapers and live.running(live.PLASMA[0]):
        folder = layer.parts["look.wallpaper"].folder
        want = {str(image_file(w)).rstrip("/") for w in layer.wallpapers}
        want |= {str(folder / w.copy) for w in layer.wallpapers if w.copy and folder}
        for w in live.wallpapers():
            if (at := str(image_file(w)).rstrip("/")) not in want:
                out.setdefault("look.wallpaper", []).append(
                    Change("wallpaper", "", f"screen {w.screen}", at, min(want), "look.wallpaper"))  # fmt: skip
    return out


def _by_itself(change: Change, follows: bool, layer: Layer) -> bool:
    """Whether Plasma may have changed this. (The wallpaper is a part of its own.) ``follows``:
    the accent colour is taken from the wallpaper, now and in the theme."""
    if change.part == KATE:
        return _by_kate(change, layer)
    if change.part == DOLPHIN and change.file == zoom.FILE:  # it notes a size that is the usual one
        return change.old == layer.value(change.file, change.group, change.key)
    if change.part == "look.colors":
        noted = change.key == "LastUsedCustomAccentColor" or {change.old, change.new} == {None, ""}
        return noted or (follows and change.file == "kdeglobals")
    if change.part == "desktop" and "][Applets][" not in change.group:
        return True
    if change.part not in ("panels", "desktop"):
        return False
    if change.file == APPLETS and change.key in (clock.SIZE, clock.POINTS, clock.WEIGHT) and clock.kept(
        dict(KFile.read(paths.config() / APPLETS).items(change.group)), layer.value(APPLETS, change.group, clock.SIZE)):
        return True  # as large as the theme wants it, on the screen it was loaded for
    if change.new is None and (_TRAYS.search(change.group) or change.key in _FILLED_IN):
        return True  # where the theme says nothing about it
    return bool(_KEPT_BY_PLASMA.fullmatch(change.key)) or {change.old, change.new} == {None, ""}


KATE = "look.apps.kate"


def _by_kate(change: Change, layer: Layer) -> bool:
    """Whether Kate means the same by both. It leaves out what is the default, and notes which
    colours it found by itself."""
    auto, own = "Auto Color Theme Selection", KFile.read(paths.config() / change.file)
    if change.key == auto:
        return (change.old or "true") == (change.new or "true")
    if change.key == "Color Theme":
        found = own.get(change.group, auto), layer.value(change.file, change.group, auto)
        return "false" not in found
    if change.key == "Text Font":
        usual = KFile.read(paths.config() / "kdeglobals").get("General", "fixed")
        old, new = (re.sub("[,0]*$", "", font or usual or "") for font in (change.old, change.new))
        return old == new
    return not (change.old or change.new)


def save(name: str, parts: Iterable[str]) -> tuple[Layer, bool]:
    """Keep these parts of the desktop as a theme: what is still as another theme left it by
    pointing there. Returns it, and whether that made a new version."""
    parts = tuple(parts)
    live.write_layout(finish=any(p in LAYOUT for p in parts))
    s = take(name, parts)
    if not s.parts:
        raise SwitchError("there is nothing to save")
    s.date = ""
    store.link(s, changed)
    store.note_uses(s)
    new = store.add(s)
    set_loaded(dict.fromkeys(s.parts, str(s.ref)))
    store.tidy()
    return s, new


# ------------------------------------------------------------------ loading


def load(
    s: Layer, *, step: str = "", force: bool = False, restart: bool = True,
    trouble: Iterable[store.Trouble] = (),
) -> Result:  # fmt: skip
    """Load every part in ``s`` (choose with ``Layer.only``, then ``store.follow``, which also
    finds the ``trouble``). Raises :class:`SwitchError` before changing anything if something it
    needs is missing (``force``: only warns). ``restart``: restart Plasma if fonts changed.
    ``step``: undo or redo is at work, and this is the kind of step that leads back."""
    trouble = [*trouble, *store.missing(s)]
    if any(t.kind == "error" for t in trouble) and not force:
        raise SwitchError("; ".join(t.text for t in trouble if t.kind == "error"))
    warnings = list(dict.fromkeys(t.text for t in trouble))
    store.provide(s)
    new_fonts = _new_fonts(s)
    plasma = live.running(live.PLASMA[0])
    live.write_layout(finish=any(p in s.parts for p in LAYOUT))
    # asked for now: a new panel layout brings its own wallpaper along
    present = live.wallpapers() if plasma else []
    changes, _ = plan(s)
    menu = plan_menu(s)
    rearrange = bool(menu) or any(c.part in LAYOUT for c in changes)
    ask_kwin = s.has("shortcuts") and live.running(live.KEYS[0])

    managed, menus = False, gtk.has_menus()
    if rearrange and plasma:
        # Plasma writes its layout when it stops, and only reads it when it starts
        managed = live.stop_plasma()
    try:
        _keep(step or UNDO, s, present)
        if not step:  # from here, there is another way on
            for old in state.entries(REDO):
                shutil.rmtree(old)
        if any(p in s.parts for p in LAYOUT):
            # for the next layout with a taskbar, if this one has none
            personal.remember(personal.together(personal.remembered(), personal_values(s)))
        changes, edited = plan(s)
        files = plan_files(s)
        if ask_kwin:
            edited.pop(SHORTCUTS, None)
        reread, refont = _share_profile(s, edited)
        follow = _write(s, edited, files)
        written = _written()
        try:
            for c in menu:
                favourites.write((c.new or "").split(",") if c.new else [])
        except (live.BusError, OSError) as error:
            warnings.append(f"the menu's favourites: {error}")
        left = [c for c in plan(s)[0] if c.part in LAYOUT]
    finally:
        if rearrange and plasma:
            live.start_plasma(managed)
        if menus:
            gtk.keep_menus()

    if rearrange and present and "look.wallpaper" not in s.parts:
        s = replace(s, parts={**s.parts, "look.wallpaper": Content(wallpapers=present)})
    warnings += _tell(s, changes, restart and not rearrange, reread, refont)
    if rearrange and plasma:
        warnings += _check_panels()
    if ask_kwin:
        warnings += _set_shortcuts([c for c in changes if within(c.part, "shortcuts")])
    kate = KATE in s.parts and live.editors()
    if kate:
        warnings += _kate(s, written, any(c.part == "look.colors" for c in changes))
    left += [c for c in plan(s)[0] + plan_files(s) if c.part not in LAYOUT  # by now
             and not (ask_kwin and within(c.part, "shortcuts"))  # just above
             and not (follow and (c.group, c.key) == ACCENT)
             and not (c.part == KATE and _by_kate(c, s))]  # fmt: skip
    if follow:
        _set_accent(True)
    if kate and any(c.part == KATE for c in left):  # it took longer
        left = [c for c in left if c.part != KATE]
        if _kate_again(s.only([KATE])) and KATE_FONT not in warnings:
            warnings.append(KATE_FONT)
    if left:
        # something still running wrote its own values back
        names = ", ".join(sorted({f"{c.file} [{c.group}] {c.key}" for c in left})[:5])
        raise SwitchError(f"{len(left)} settings did not stick: {names}")
    if not step:
        set_loaded({p: content.theme for p, content in s.parts.items() if content.theme})
        warnings += _name_snaps(s)
        store.tidy()
    return Result(changes + files + menu, warnings, new_fonts)


def _name_snaps(s: Layer) -> list[str]:
    """Snaps follow the icons, as long as these are from a theme. To be called once that is noted."""
    if ICONS not in s.parts:
        return []
    try:
        snaps.follow(s.value("kdeglobals", "Icons", "Theme") if ICONS in loaded() else None)
    except OSError as error:
        return [f"icons of snaps: {error}"]
    return []


def _new_fonts(s: Layer) -> bool:
    """Tell KWin about fonts that came after it was started. Returns whether they came after the last theme
    was loaded, so that open programs do not know them either."""
    if not (s.has("look.fonts") and live.running(live.KWIN)):
        return False
    try:
        start = live.since(live.KWIN)
        new = {f: at for f in assets.text_fonts(s) if (at := f.stat().st_ctime) > start}
        if new:
            live.teach_kwin(new)
    except (live.BusError, OSError):
        return False  # it has them after the next login
    file = paths.state() / state.LOADED
    last = file.stat().st_mtime if file.exists() else 0
    return any(at > last for at in new.values())


def _share_profile(s: Layer, edited: dict[str, KFile]) -> tuple[bool, bool]:
    """Give Konsole's profile for all themes what this one wants, and name it in the settings about to be
    written. Returns whether its content is another than before, and whether the font is."""
    font, changed = konsole.font(), store.share_profile(s)
    if changed is None:
        return False, False
    content = edited.get(konsole.FILE) or KFile.read(paths.config() / konsole.FILE)
    if content.get(*konsole.DEFAULT) != konsole.PROFILE:
        content.set(*konsole.DEFAULT, konsole.PROFILE)
        edited[konsole.FILE] = content
    return bool(changed), font is not None and font != konsole.font()


def _write(s: Layer, edited: dict[str, KFile], files: list[Change]) -> bool:
    """Write settings and files. Returns whether the accent colour is to follow the
    wallpaper again once everything is in place."""
    folder = paths.config()
    follow = False
    if "look.colors" in s.parts:
        # While Plasma takes the accent colour from the wallpaper, changing the wallpaper
        # makes it rewrite the colours. Off first; on again (if wanted) at the end.
        follow = s.value("kdeglobals", *ACCENT) == "true"
        _set_accent(False)
        if follow:
            edited.setdefault("kdeglobals", KFile.read(folder / "kdeglobals"))
            edited["kdeglobals"].set(*ACCENT, "false")
    for file, content in edited.items():
        content.write(folder / file)
    for c in files:
        target = paths.place(c.file)
        if c.new is None:
            target.unlink(missing_ok=True)
        else:
            write_atomic(target, paths.place(c.file, s.parts[c.part].source).read_bytes())
    if "look.colors" in s.parts:
        marker = folder / "kdedefaults" / "package"
        if s.parts["look.colors"].package:
            write_atomic(marker, s.parts["look.colors"].package.encode())
        else:
            marker.unlink(missing_ok=True)
    return follow


def _written() -> list[int]:
    """When Kate's and KWrite's settings were last written."""
    files = (paths.config() / name for name in PARTS[KATE].files)
    return [f.stat().st_mtime_ns if f.exists() else 0 for f in files]


def _kate(s: Layer, seen: list[int], recoloured: bool) -> list[str]:
    """An open Kate takes the new colours at once, and then writes down all it has, once or
    twice, the font of before included. Wait until it is done, and write the theme's again.
    ``seen``: when its files were written by us."""
    own, font = s.only([KATE]), False
    start = time.monotonic()
    end = start + (3 if recoloured else 1)
    while time.monotonic() < min(end, start + 5):
        time.sleep(0.1)
        if _written() != seen:
            font |= _kate_again(own)
            seen, end = _written(), time.monotonic() + 0.8
    return [KATE_FONT] if font else []


KATE_FONT = "Kate is open, and keeps its font until it is opened again"


def _kate_again(own: Layer) -> bool:
    """Write the theme's settings for Kate again. Returns whether it had put back a font."""
    changes, edited = plan(own)
    changes = [c for c in changes if not _by_kate(c, own)]
    if changes:
        for name, content in edited.items():
            content.write(paths.config() / name)
    return any(c.key == "Text Font" for c in changes)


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


def _check_panels() -> list[str]:
    content = KFile.read(paths.config() / APPLETS)
    want = sum(content.get(g, "plugin") == PANEL for g in content.groups())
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


def _tell(s: Layer, changes: list[Change], restart: bool, reread: bool, refont: bool) -> list[str]:
    """Have the running desktop pick up the changes; problems come back as warnings.
    ``reread``, ``refont``: see :func:`_share_profile`."""
    warnings: list[str] = []

    def attempt(what: str, action, *args):
        try:
            return action(*args)
        except live.BusError as error:
            warnings.append(f"{what}: {error}")

    if not live.running(live.KWIN):
        warnings.append("no running Plasma session found: log in again to see the changes")
        return warnings
    by_file: dict[str, list[Change]] = {}
    for c in changes:
        if c.part not in LAYOUT and not within(c.part, "shortcuts"):  # Plasma and KWin have these already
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
            menus = gtk.has_menus()
            attempt("Plasma", live.restart_plasma)
            if menus:
                gtk.keep_menus()
    if any(g == "Icons" for g, _ in keys):
        attempt("icons", live.refresh_icons)
    if ("KDE", "widgetStyle") in keys:
        attempt("widgets", live.notify_global, live.STYLE)
    elif "Kvantum/kvantum.kvconfig" in by_file:
        attempt("widgets", _reload_style)
    if "kcminputrc" in by_file:
        attempt("pointer", live.notify_global, live.CURSOR)
    attempt("KWin", live.reconfigure_kwin)
    if konsole.PART in s.parts and attempt("terminals", _terminals, changes, reread) and refont:
        warnings.append("open terminals keep the font they started with until they are opened again")
    return warnings


PROFILE = konsole.DEFAULT


def _profile_names(file: str | None, built_in: bool = False) -> list[str]:
    """What Konsole may call its default profile, given the user's setting for it, or the one
    that is built in."""
    if not file and not built_in:  # the distribution's choice
        folders = os.environ.get("XDG_CONFIG_DIRS", "/etc/xdg").split(":")
        found = (KFile.read(Path(d) / "konsolerc").get(*PROFILE) for d in folders if d)
        file = next(filter(None, found), None)
    if file:
        path = konsole.find(file)
        name = KFile.read(path).get("General", "Name") if path else None
        return [name or file.removesuffix(".profile")]
    # the built-in one, whose name is translated
    catalogues = (gettext.translation("konsole", folder, fallback=True)
                  for folder in ("/usr/share/locale", "/usr/share/locale-langpack"))  # fmt: skip
    names = (c.pgettext("Name of the built-in profile", "Built-in") for c in catalogues)
    return list(dict.fromkeys((*names, "Built-in")))


def _terminals(changes: list[Change], reread: bool = False) -> bool:
    """Give open terminals the new default profile, except those with one of the user's
    choice: neither the previous default nor a theme's. ``reread``: the one they have already has
    other colours now. Returns whether any has changed."""
    file = paths.config() / konsole.FILE
    new = KFile.read(file).get(*PROFILE)
    names = _profile_names(new)
    # (before 0.12, each theme had a profile with its title)
    ours = {konsole.NAME, *(v.title for v in store.every() if v.assets)}
    replaced = set(ours)
    for c in changes:
        if (c.file, c.group, c.key) == (konsole.FILE, *PROFILE):
            replaced |= set(_profile_names(c.old))
    failed, todo, again = set(), [], []
    for terminal in live.terminals():
        try:
            now = terminal.profile()
        except live.BusError:
            failed.add(terminal.service)  # closed just now, or busy
            continue
        if now in replaced and now not in names:
            todo.append(terminal)
        elif reread and now in names and now in ours and not terminal.window:
            again.append(terminal)
    # Konsole reads colours again once no tab has them any more: all of them take another profile first
    by_way = _profile_names(None, built_in=True) if again else []
    for wanted, which in ((by_way, again), (names, [*again, *todo])):
        for terminal in which:
            try:
                if not any(map(terminal.set_profile, wanted)):
                    failed.add(terminal.service)
            except live.BusError:
                failed.add(terminal.service)
    if new is None:
        content = KFile.read(file)
        if content.get(*PROFILE) is not None:  # windows save the default they are given
            content.set(*PROFILE, None)
            content.write(file)
    if failed:
        raise live.BusError(f"{len(failed)} open programs keep the old colours until reopened")
    return bool(todo or again)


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


def _wallpapers(s: Layer) -> None:
    """Set each screen's wallpaper; a theme's single one goes on every screen."""
    folder = s.parts["look.wallpaper"].folder
    for screen in live.screens():
        w = next((w for w in s.wallpapers if w.screen == screen), s.wallpapers[0])
        w = replace(w, screen=screen)
        picture = image_file(w)
        if picture and not picture.exists() and w.copy and folder:
            w.config = {**w.config, "Image": f"file://{folder / w.copy}"}
        live.set_wallpaper(w)
