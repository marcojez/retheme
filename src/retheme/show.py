"""What the commands that only look at things print: lists, trees, and the help."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from rich.console import Console
from rich.markup import escape
from rich.style import Style
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from retheme import (
    assets, choose, compare, config, jsonc, layout, live, paths, personal, source, state, store, switch, tweaks, zoom,
)  # fmt: skip
from retheme.layers import Change, Layer, Ref, image_file
from retheme.parts import (
    APPLETS, BAR, DOLPHIN, GROUPS, LAYOUT, MAXIMIZED, MENU, PARTS, about, phrase, resolve, tree, within,
)  # fmt: skip
from retheme.store import Trouble

#: how each kind of trouble is shown
SIGNS = {"error": ("✗", "red"), "warning": ("!", "yellow"), "note": ("·", "cyan")}
_COLOURS = (("Colors:Window", "BackgroundNormal"), ("Colors:View", "BackgroundNormal"),
            ("Colors:View", "ForegroundNormal"), ("Colors:Button", "BackgroundNormal"),
            ("Colors:Selection", "BackgroundNormal"), ("WM", "activeBackground"))  # fmt: skip
_BUTTONS = {"M": "menu", "N": "application menu", "S": "all desktops", "H": "help",
            "I": "minimise", "A": "maximise", "X": "close", "F": "keep above", "B": "keep below",
            "L": "roll up", "E": "hide from recordings"}  # fmt: skip


def console(**options) -> Console:
    """Plain text of any length if nobody is looking at it."""
    width = None if sys.stdout.isatty() else int(os.environ.get("COLUMNS", 160))
    return Console(highlight=False, width=width, **options)


def as_json(data: object) -> None:
    print(json.dumps(data, indent=1, ensure_ascii=False))


def strip(layer: Layer) -> Text:
    """The theme's own colours."""
    out = Text()
    for group, key in _COLOURS:
        value = layer.value("kdeglobals", group, key) or ""
        rgb = value.split(",")[:3]
        if len(rgb) == 3 and all(x.isdigit() for x in rgb):
            out.append("██", Style(color=f"rgb({','.join(rgb)})"))
    return out


def _count(number: int, what: str) -> str:
    return store.count(number, what)


def when(date: str) -> str:
    try:
        at = datetime.fromisoformat(date)
    except ValueError:
        return ""
    return f"{at.day} {at:%b %Y, %H:%M}"


def _sign(kind: str) -> str:
    sign, colour = SIGNS[kind]
    return f"[{colour}]{sign}[/]"


def _tell(out: Console, troubles: Iterable[Trouble], indent: str = "") -> None:
    """Problems, each with what to do about it."""
    for t in troubles:
        where = f"[bold]{t.part}[/]: " if t.part else ""
        out.print(f"{indent}{_sign(t.kind)} {where}{escape(t.text)}")
        if t.advice:
            out.print(Text(f"{indent}    {t.advice}", "dim"))


def _sum(troubles: Iterable[Trouble]) -> str:
    """"1 error, 2 warnings"."""
    kinds = [t.kind for t in troubles]
    return ", ".join(_count(kinds.count(k), k) for k in SIGNS if k in kinds)


# ------------------------------------------------------------------ parts in words


def words(layer: Layer, part: str) -> str:
    """What a theme (followed) has for a part."""
    return compare.unversioned(_words(layer, part))


def _words(layer: Layer, part: str) -> str:
    content = layer.parts[part]

    def value(file: str, group: str, key: str) -> str:
        return layer.only([part]).value(file, group, key) or ""

    def font(group: str, key: str) -> str:
        family, _, rest = value("kdeglobals", group, key).partition(",")
        return f"{family} {rest.split(',')[0]}".strip()

    def buttons() -> str:
        sides = [value("kwinrc", "org.kde.kdecoration2", f"ButtonsOn{s}") for s in ("Left", "Right")]
        named = [", ".join(_BUTTONS.get(b, "gap") for b in side) for side in sides]
        return " | ".join(n or "none" for n in named) if any(sides) else ""

    def controls() -> str:
        style = value("kdeglobals", "KDE", "widgetStyle")
        kvantum = value("Kvantum/kvantum.kvconfig", "General", "theme")
        return f"Kvantum, {kvantum}" if style.startswith("kvantum") and kvantum else style

    def pictures() -> str:
        names = [str(image_file(w) or w.plugin).rstrip("/") for w in content.wallpapers]
        return ", ".join(dict.fromkeys(n.rpartition("/")[2] for n in names))

    def panels() -> str:
        groups = content.settings.get(APPLETS, {})
        sides = {"3": "top", "4": "bottom", "5": "left", "6": "right"}
        where = [sides.get(k.get("location") or "", "floating") for k in groups.values()
                 if k.get("plugin") == "org.kde.panel"]  # fmt: skip
        return f"{_count(len(where), 'panel')}: {', '.join(where)}" if where else "no panels"

    def sizes() -> str:
        """In Dolphin: of the icons, and in its two kinds of lists."""
        found = {name: value(zoom.FILE, view, "PreviewSize") or value(zoom.FILE, view, "IconSize")
                 for name, view in (("icons", "IconsMode"), ("compact", "CompactMode"), ("details", "DetailsMode"))}
        same = found["compact"] == found["details"]
        found = {"icons": found["icons"], "lists": found["details"]} if same else found
        said = ", ".join(f"{name} {size} px" for name, size in found.items() if size)
        return said or ("nothing said: your own size stays" if content.silent else "")

    special: dict[str, Callable[[], str]] = {
        "look.colors": lambda: value("kdeglobals", "General", "ColorScheme"),
        "look.controls": controls,
        "look.titlebars.style": lambda: value("kwinrc", "org.kde.kdecoration2", "theme").removeprefix(
            "__aurorae__svg__"),
        "look.titlebars.buttons": buttons,
        MAXIMIZED: lambda: "without one" if value("kwinrc", "Windows", "BorderlessMaximizedWindows") == "true" else "with one",
        "look.panelstyle": lambda: value("plasmarc", "Theme", "name"),
        "look.icons": lambda: value("kdeglobals", "Icons", "Theme"),
        "look.pointer.theme": lambda: value("kcminputrc", "Mouse", "cursorTheme"),
        "look.pointer.size": lambda: value("kcminputrc", "Mouse", "cursorSize"),
        "look.fonts.interface": lambda: font("General", "font"),
        "look.fonts.fixed": lambda: font("General", "fixed"),
        "look.fonts.titles": lambda: font("WM", "activeFont"),
        "look.wallpaper": pictures,
        "look.splash": lambda: value("ksplashrc", "KSplash", "Theme"),
        DOLPHIN: sizes,
        "look.apps.konsole": lambda: value("konsolerc", "Desktop Entry", "DefaultProfile"
                                           ).removesuffix(".profile"),
        "look.apps.kate": lambda: value("katerc", "KTextEditor Renderer", "Color Theme"),
        "look.apps.vscode": lambda: next((json.loads(jsonc.plain(v)) for groups in
                                          content.settings.values() for v in (
            groups.get("", {}).get("workbench.colorTheme"),) if v), ""),
        "panels": panels,
        BAR: lambda: {"global": "at the top of the screen", "window": "in each window"}[
            layout.stored(content.personal)] if content.personal else "",
        "launchers.taskbar": lambda: _count(len(personal.programs(content.personal)), "program"),
        MENU: lambda: _count(len(personal.programs(content.personal)), "program"),
        "widgets": lambda: ", ".join(dict.fromkeys(n.split()[0] for n in content.personal)),
    }  # fmt: skip
    found = special[part]() if part in special else ""
    if found:
        return found
    settings = sum(len(keys) for groups in content.settings.values() for keys in groups.values())
    files = sum(1 for digest in content.files.values() if digest)
    counts = [_count(settings, "setting")] if settings else []
    counts += [_count(files, "file")] if files else []
    return ", ".join(counts) or "nothing set: as it comes with Plasma"


# ------------------------------------------------------------------ trees


def _draw(top: str | Text, names: Iterable[str], label: Callable[[str], Text | None],
          open_: Callable[[str], bool] = lambda name: True) -> Tree:  # fmt: skip
    """The tree of these parts. ``open_``: whether to go below a group."""
    root = Tree(top, guide_style="dim")
    at: dict[str, Tree] = {"": root}
    closed: list[str] = []
    for depth, name in tree(names):
        if any(within(name, c) for c in closed):
            continue
        line = Text(name.rpartition(".")[2], "bold" if name in GROUPS else "")
        more = label(name)
        if more is not None:
            line.append(" " * max(24 - 4 * depth - len(line), 1))
            line.append_text(more)
        at[name] = at[name.rpartition(".")[0]].add(line)
        if name in GROUPS and not open_(name):
            closed.append(name)
    return root


def theme(v: Layer, *, left_out: Iterable[str], json_: bool) -> None:
    """One theme. ``left_out``: the parts that the configuration does not load."""
    whole, _ = store.follow(v)
    trouble = compare.troubles(v)
    left_out = list(left_out)
    if json_:
        as_json({
            "name": v.name, "version": v.hash, "title": v.title, "origin": v.origin,
            "date": v.date, "parts": {
                p: {"value": words(whole, p), "from": c.pointer or None,
                    "uses": [u for u in c.uses if u != str(v.ref)], "baked": v.baked.get(p)}
                for p, c in whole.parts.items()},
            "left_out": left_out, "problems": [vars(t) for t in trouble],
        })  # fmt: skip
        return
    out = console()
    head = Text(v.name, "bold")
    if v.hash:
        head.append(f" @{v.ref.short.partition('@')[2]}", "dim not bold")
    if v.title not in ("", v.name):
        head.append(f"  {v.title}", "not bold")
    small = ("a panel layout" if v.name in tweaks.PANELS else "a tweak") if tweaks.is_one(v) else ""
    facts = [source.words(v.origin), small, when(v.date)]
    have = [x.hash for x in store.versions(v.name)] or [v.hash]
    place = have.index(v.hash) if v.hash in have else 0
    facts.append("the only version" if len(have) == 1 else f"newest of {len(have)} versions"
                 if not place else f"{_count(place, 'version')} before the newest")  # fmt: skip
    head.append("  " + " · ".join(f for f in facts if f), "dim not bold")
    out.print(head)
    if out.color_system and (colours := strip(whole)):
        out.print(colours)

    def label(name: str) -> Text | None:
        if name not in PARTS:
            return None
        if name not in whole.parts:
            return Text("lost", "red")
        content = whole.parts[name]
        text = Text(words(whole, name))
        if content.pointer:
            text.append(f"   from {Ref.parse(content.pointer).short}", "cyan")
        elif name in v.baked:
            text.append(f"   baked from {Ref.parse(v.baked[name]).short}", "dim")
        elif others := [Ref.parse(u).short for u in content.uses if u != str(v.ref)]:
            text.append(f"   with files of {', '.join(others)}", "cyan")
        for t in trouble:
            if t.part == name and t.kind != "note":
                text.append(f"   {SIGNS[t.kind][0]} {t.text}", SIGNS[t.kind][1])
        if name in left_out:
            text.append("   left out by your configuration", "yellow")
        return text

    out.print(_draw("parts", list(v.parts), label))
    if trouble:
        out.print(f"{_sum(trouble)}: retheme check {v.name}")


# ------------------------------------------------------------------ list


TWEAKS, PANELS = "Tweaks", "Panel layouts"
#: what is to be said of a category, after its name
ABOUT = {
    TWEAKS: ": one change each, to put on top of a full theme: retheme THEME notitle",
    PANELS: ": other panels for any theme, with menus and title bars to suit: retheme THEME kdepanel",
}


@dataclass(frozen=True)
class _Row:
    """A theme in the list."""

    v: Layer
    number: int  # of versions
    category: str  # "" if nothing says what it is
    place: int  # of the category among the others
    about: str = ""  # instead of its title

    @property
    def origin(self) -> tuple[int, str]:
        """Where it is from, in order."""
        if source.is_default(self.v.origin):
            return 0, "Default themes"
        words = source.words(self.v.origin)
        return {source.SNAPSHOT: (2, "Saved by you"), source.BUILT_IN: (3, words.capitalize())}.get(
            self.v.origin, (1, f"Installed {words}"))  # fmt: skip

    def title(self, level: str, outer: bool) -> tuple[int, str]:
        """The section it is in, in order. Without a category it comes first in the section around it."""
        if level == "origin":
            return self.origin
        return (self.place, self.category or "Other themes") if outer or self.category else (-1, "")


def _rows() -> list[_Row]:
    """Everything that can be loaded."""
    try:
        repository = config.read().repository
    except config.ConfigError:  # for ``check``
        repository = source.REPOSITORY
    known, here = source.known(), {n: store.versions(n) for n in store.names()}
    groups = [*dict.fromkeys(about.group for about in known.values())]
    small = {v.name: v for v in tweaks.every()}
    out = []
    for name in dict.fromkeys((*known, *here, *small)):
        if name not in here and name not in small:
            continue
        v = small.get(name) or here[name][0]
        group = known[name].group if name in known and (
            source.is_default(v.origin) or v.origin.startswith(repository)) else ""  # fmt: skip
        category = group if name not in small else PANELS if name in tweaks.PANELS else TWEAKS
        place = (len(groups) + 1 + [*ABOUT].index(category) if category in ABOUT else
                 groups.index(group) if group else len(groups))  # fmt: skip
        about = tweaks.ALL[name].about if name in small else ""
        out.append(_Row(v, len(here.get(name, [v])), category, place, about))
    return out


def themes(*, by: Sequence[str] = ("origin", "category"), json_: bool) -> None:
    """``by``: what to group them by, the outer one first."""
    have = assets.font_files()
    used: dict[str, list[str]] = {}
    for part, text in state.loaded().items():
        used.setdefault(Ref.parse(text).name, []).append(part)
    rows = sorted(_rows(), key=lambda r: [r.title(level, not i) for i, level in enumerate(by)] or r.v.name)
    wrong = {r.v.name: [t for t in _quick(r.v, have) if t.kind != "note"] for r in rows}
    if json_:
        as_json([{
            "name": r.v.name, "version": r.v.hash, "title": r.v.title, "origin": r.v.origin, "category": r.category,
            "versions": r.number, "parts": list(r.v.parts), "in_use": used.get(r.v.name, []),
            "problems": [vars(t) for t in wrong[r.v.name]], "tweak": r.category in ABOUT,
        } for r in rows])  # fmt: skip
        return
    out = console()
    empty = all(r.about for r in rows)
    if empty:
        out.print("There are no themes here yet. To see what there is: retheme install --list")
    sections: dict[tuple[str, ...], list[tuple[Text, ...]]] = {}
    for r in rows:
        v = r.v
        mark = "*" if v.name == state.current() else "+" if v.name in used else " "
        note = Text(_count(r.number, "version") if r.number > 1 else "", "dim")
        if wrong[v.name]:
            kind = min(wrong[v.name], key=lambda t: list(SIGNS).index(t.kind)).kind
            note = Text(f"{SIGNS[kind][0]} {_sum(wrong[v.name])}", SIGNS[kind][1])
        more = r.about or (v.title if source.is_default(v.origin) else phrase(v.parts))
        colours = strip(store.follow(v)[0]) if out.color_system else Text()
        sections.setdefault(tuple(r.title(level, not i)[1] for i, level in enumerate(by)), []).append(
            (Text(f" {mark}", "green bold"), colours, Text(v.name, "bold" if mark != " " else ""), Text(more), note))
    # the same columns in all sections; the colours have none where there are no colours
    lines = [line for section in sections.values() for line in section]
    widths = [w for i in range(3) if (w := max((line[i].cell_len for line in lines), default=0))]
    room = out.width - sum(w + 2 for w in widths)
    # the notes are below each other, next to the themes' titles: only a longer text moves one to the right
    titles = max((Text(r.v.title).cell_len for r in rows if source.is_default(r.v.origin)), default=0)
    at = max(min(titles, room - 2 - max((line[4].cell_len for line in lines), default=0)), 0)
    for *_, more, note in lines:
        if note:
            more.pad_right(max(at - more.cell_len, 0) + 2)
            more.append_text(note)
    before: tuple[str, ...] = ()
    gap = empty  # whether the next title needs an empty line above it
    for names, section in sections.items():
        same = next((i for i, (a, b) in enumerate(zip(names, before, strict=False)) if a != b), len(before))
        for depth, name in enumerate(names):
            if depth < same or not name:
                continue
            if gap:
                out.print()
            gap = False  # not between a title and the one below it
            out.print("  " * depth + f"[{'cyan' if depth else 'bold'}]{escape(name)}[/]"
                      + (f"[dim]{ABOUT[name]}[/]" if name in ABOUT else ""))  # fmt: skip
        before, gap = names, True
        table = Table.grid(padding=(0, 2, 0, 0))
        for width in (*widths, None):
            table.add_column(width=width if room >= 20 else None)  # a narrow window needs every column smaller
        for mark, colours, name, more, _ in section:
            table.add_row(*((mark, colours, name, more) if len(widths) == 3 else (mark, name, more)))
        out.print(table)
    if used:
        others = " · + parts of these are, too" if set(used) - {state.current()} else ""
        out.print(f"\n[dim]* in use{others} · more: retheme status, retheme show NAME[/]")


def repository(entries: Mapping[str, source.Entry], *, json_: bool) -> None:
    """The themes there are to install."""
    rows = []
    for name, entry in entries.items():
        have, pack = [v.hash for v in store.versions(name)], entry.packs[0]
        note = "" if not have else "installed" if pack.version in have else "newer than yours"
        rows.append((entry, pack, note))
    if json_:
        as_json([{"name": e.name, "title": e.title, "group": e.group, "version": p.version, "size": p.size,
                  "installed": note == "installed", "update": note == "newer than yours"}
                 for e, p, note in rows])  # fmt: skip
        return
    out = console()
    sections: dict[str, list[tuple[Text, ...]]] = {}
    for e, p, note in rows:
        sections.setdefault(e.group or "Other themes", []).append((
            Text(f"  {e.name}", "bold"), Text(e.title), Text(f"{p.size / 1e6:.1f} MB", "dim"),
            Text(note, "yellow" if note.startswith("newer") else "green")))  # fmt: skip
    # the same columns in all sections, as in the list of those that are here
    widths = [max((line[i].cell_len for section in sections.values() for line in section), default=0) for i in range(4)]
    wide = sum(w + 2 for w in widths) <= out.width
    for heading, section in sections.items():
        out.print(f"[bold]{escape(heading)}[/]")
        table = Table.grid(padding=(0, 2, 0, 0))
        for i, width in enumerate(widths):
            table.add_column(width=width if wide and width else None, justify="right" if i == 2 else "left")
        for line in section:
            table.add_row(*line)
        out.print(table)
        out.print()
    out.print(f"[dim]{_count(len(rows), 'theme')}, {sum(p.size for _, p, _ in rows) / 1e6:.0f} MB[/]")


def _quick(v: Layer, have: dict) -> list[Trouble]:
    """Without reading every file of it."""
    whole, trouble = store.follow(v)
    return trouble + store.missing(whole, have)


# ------------------------------------------------------------------ status


def status(*, json_: bool) -> None:
    source = state.loaded()
    live.write_layout()
    edits: dict[str, list[Change]] = {}
    notes: dict[str, Text] = {}
    for text in dict.fromkeys(source.values()):
        ref = Ref.parse(text)
        own = [p for p, r in source.items() if r == text]
        layer = store.get(ref)
        if not layer:
            notes[text] = Text(f"   {SIGNS['warning'][0]} this version is gone", "yellow")
            continue
        whole, _ = store.follow(layer.only(own))
        edits |= switch.changed(whole)
        top = store.newest(ref.name)
        if top and top.hash != ref.hash:
            notes[text] = Text(f"   {SIGNS['note'][0]} newest: {top.ref.short}", "cyan")
    if json_:
        as_json({"parts": source, "undo": len(state.undo_entries()),
                 "redo": len(state.entries(state.REDO)), "changed": {
            p: [{"file": c.file, "group": c.group, "key": c.key, "theme": c.new, "now": c.old}
                for c in cs] for p, cs in edits.items()}})  # fmt: skip
        return
    out = console()
    if not source:
        out.print("No theme is loaded. See: retheme list")
        return

    def alike(name: str) -> bool:
        inside = [p for p in PARTS if within(p, name)]
        return len({source.get(p) for p in inside}) == 1 and not any(p in edits for p in inside)

    def label(name: str) -> Text | None:
        if name in GROUPS and not alike(name):
            return None
        first = next(p for p in PARTS if within(p, name))
        if first not in source:
            return Text("not from a theme", "dim")
        ref = Ref.parse(source[first])
        text = Text(ref.name)
        text.append(f" @{ref.short.partition('@')[2]}", "dim")
        text.append_text(notes.get(source[first], Text()))
        if first in edits:
            text.append(f"   {SIGNS['warning'][0]} changed since", "yellow")
        return text

    out.print(_draw("the desktop now", PARTS, label, lambda name: not alike(name)))
    for part, cs in edits.items():
        name = Ref.parse(source.get(part, "")).name or "loading"
        out.print(f"{_sign('warning')} [bold]{part}[/]: {_count(len(cs), 'change')} since {name}")
        _changes(out, [Change(c.file, c.group, c.key, c.new, c.old) for c in cs])
    if edits:
        out.print("Keep the changes: retheme save NAME · go back: retheme undo")


def _changes(out: Console, changes: list[Change], most: int = 4) -> None:
    for c in changes[:most]:
        where = f"{c.file} [{c.group}] {c.key}" if c.group else f"{c.file} {c.key}".strip()
        text = f"    {where}"
        if c.file in ("file", "picture") or c.file.startswith(("config/", "data/", "home/")):
            text += ": " + ("added" if not c.old else "removed" if not c.new else "different")
        else:
            text += ": {} → {}".format(*((x or "not set")[:60] for x in (c.old, c.new)))
        out.print(Text(text, "dim"))
    if len(changes) > most:
        out.print(Text(f"    and {len(changes) - most} more", "dim"))


# ------------------------------------------------------------------ versions and dependencies


def versions(name: str, *, json_: bool) -> None:
    have = store.versions(name) or [choose.find(name)]
    used = {Ref.parse(r) for r in state.loaded().values()}
    why = store.reasons()
    news = []
    for v, before in zip(have, [*have[1:], None], strict=True):
        news.append(compare.differences(store.follow(before)[0], store.follow(v)[0])
                    if before else {})  # fmt: skip
    if json_:
        as_json([{"version": v.hash, "date": v.date, "origin": v.origin, "in_use": v.ref in used,
                  "needed_by": why.get(v.ref, []), "changed": list(new)}
                 for v, new in zip(have, news, strict=True)])  # fmt: skip
        return
    out = console()
    table = Table.grid(padding=(0, 2, 0, 0))
    for v, new, last in zip(have, news, [False] * (len(have) - 1) + [True], strict=True):
        notes = Text("the first" if last else f"changed: {phrase(new)}" if new else
                     "the same content in other words")  # fmt: skip
        if who := why.get(v.ref):
            notes.append(f"   needed by {', '.join(who)}", "cyan")
        mark = "*" if v.ref in used else " "
        table.add_row(Text(f" {mark}", "green bold"), f"[bold]{v.ref.short}[/]", when(v.date), notes)
    out.print(table)
    if any(v.ref in used for v in have):
        out.print("[dim]* in use[/]")


def dependencies(v: Layer, *, reverse: bool, json_: bool) -> None:
    """What a version depends on as a tree, or what depends on it."""
    if reverse:
        why = store.reasons()
        by_name = {x.ref.short: x.ref for x in store.every()}

        def below(ref: Ref) -> list[tuple[str, Ref | None, Text]]:
            return [(w, by_name.get(w), Text()) for w in why.get(ref, [])]
    else:

        def below(ref: Ref) -> list[tuple[str, Ref | None, Text]]:
            found = store.get(ref)
            rows = []
            for r, parts in store.links(found).items() if found else ():
                text = Text(f"   {phrase(parts)}", "dim")
                here = store.get(r) or store.newest(r.name)
                if not here:
                    text.append(f"   {SIGNS['error'][0]} gone", "red")
                elif here.hash != r.hash:
                    text.append(f"   {SIGNS['warning'][0]} gone, {here.ref.short} is used", "yellow")
                rows.append((r.short, here.ref if here else None, text))
            return rows

    def facts(ref: Ref) -> list:
        return [{"name": n, "below": facts(r) if r else []} for n, r, _ in below(ref)]

    if json_:
        as_json({"name": v.ref.short, "below": facts(v.ref)})
        return
    root = Tree(Text(v.ref.short, "bold"), guide_style="dim")

    def grow(branch: Tree, ref: Ref) -> None:
        for name, r, text in below(ref):
            twig = branch.add(Text(name).append_text(text))
            if r:
                grow(twig, r)

    grow(root, v.ref)
    out = console()
    out.print(root)
    if not root.children:
        out.print("Nothing needs it." if reverse else "It depends on no other theme.")


def differ(old: Layer, new: Layer | None, *, json_: bool) -> bool:
    """How two themes differ, or one and the desktop now. Returns whether they do."""
    a = store.follow(old)[0]
    if new:
        found = compare.differences(a, store.follow(new)[0])
        names = old.ref.short, new.ref.short
    else:
        live.write_layout()
        found = {p: [Change(c.file, c.group, c.key, c.new, c.old) for c in cs]
                 for p, cs in switch.changed(a).items()}  # fmt: skip
        names = old.ref.short, "the desktop now"
    if json_:
        as_json({p: [{"file": c.file, "group": c.group, "key": c.key, "old": c.old, "new": c.new}
                     for c in cs] for p, cs in found.items()})  # fmt: skip
        return bool(found)
    out = console()
    if not found:
        out.print(f"{names[0]} and {names[1]} are the same")
        return False
    out.print(Text(f"{names[0]} → {names[1]}", "bold"))
    for part, changes in found.items():
        if not changes:
            has = names[0] if part in a.parts else names[1]
            out.print(f"  [bold]{part}[/]: only {has} has it")
            continue
        out.print(f"  [bold]{part}[/]: {_count(len(changes), 'difference')}")
        _changes(out, changes, 8)
    return True


def check(chosen: list[Layer], *, json_: bool) -> bool:
    """The problems of these themes, or of all and of the configuration. Returns whether there
    are errors."""
    have = assets.font_files()
    everything = not chosen
    top = [v for name in store.names() if (v := store.newest(name))]
    found = {v.ref.short: compare.troubles(v, have) for v in chosen or top}
    if everything:
        found["configuration"] = list(compare.configuration())
        idle = compare.unneeded(_always())
        if idle:
            found["old versions"] = [Trouble("note", "", f"{_count(len(idle), 'version')} that "
                                             "nothing needs", "retheme clean")]  # fmt: skip
    errors = any(t.kind == "error" for ts in found.values() for t in ts)
    if json_:
        as_json({name: [vars(t) for t in ts] for name, ts in found.items() if ts})
        return errors
    out = console()
    for name, ts in found.items():
        if ts:
            out.print(f"[bold]{name}[/]")
            _tell(out, sorted(ts, key=lambda t: list(SIGNS).index(t.kind)), "  ")
    total = [t for ts in found.values() for t in ts]
    out.print(_sum(total) if total else "No problems.")
    return errors


def _always() -> list[Ref]:
    try:
        return compare.always_refs(config.read())
    except config.ConfigError:
        return []


# ------------------------------------------------------------------ help


def topics(commands: Iterable[tuple[str, str]]) -> None:
    out = console()
    for heading, rows in (
        ("retheme help TOPIC", (("parts", "what a theme is made of; also: retheme help parts look.fonts"),
                                ("names", "how to write themes and parts"),
                                ("config", "the configuration file"))),
        ("retheme help COMMAND", tuple(commands)),
    ):  # fmt: skip
        out.print(f"[bold]{heading}[/]")
        table = Table.grid(padding=(0, 2, 0, 0))
        for name, text in rows:
            table.add_row("", f"[cyan]{name}[/]", Text(text))
        out.print(table)


def help_parts(name: str | None) -> None:
    out = console()
    if not name:
        out.print(_draw("all", PARTS, lambda n: Text(about(n), "dim" if n in GROUPS else "")))
        out.print("[dim]The settings behind one: retheme help parts look.fonts · how to use them: "
                  "retheme help names[/]")  # fmt: skip
        return
    full = resolve(name)
    out.print(f"[bold]{full}[/]  {about(full)}")
    for part in (p for p in PARTS if within(p, full)):
        if part != full:
            out.print(f"\n[bold]{part}[/]  {PARTS[part].about}")
        for rule in PARTS[part].rules:
            group = "" if rule.group == "*" else f" [{rule.group}]"
            keys = "" if rule.keys == ("*",) else " " + ", ".join(rule.keys)
            out.print(Text(f"    ~/.config/{rule.file}{group}{keys}", "dim"))
        for where in PARTS[part].trees:
            out.print(Text(f"    {_readable(where)}", "dim"))
        if PARTS[part].where:
            out.print(Text(f"    {PARTS[part].where}", "dim"))
    if any(within(p, full) for p in LAYOUT):
        out.print("[dim]Panels, desktop, menu bar, pinned programs and the widgets' personal settings "
                  "are all in that file, but each can be saved and loaded without the others.[/]")  # fmt: skip


def _readable(tree_: str) -> str:
    root, _, rest = tree_.partition("/")
    return {"config": "~/.config/", "data": "~/.local/share/", "home": "~/"}[root] + rest


def help_names() -> None:
    out = console()
    out.print("[bold]THEME[/] or [bold]THEME:PARTS[/], one or several:\n")
    table = Table.grid(padding=(0, 3, 0, 1))
    for example, text in (
        ("retheme macintosh", "the theme, with the parts your configuration allows (usually all)"),
        ("retheme macintosh mine", "mine on top: for each part, the last theme that has it wins"),
        ("retheme mine@9c41", "a version of it: the beginning of its hash (retheme versions mine)"),
        ("retheme mine@-1", "the version before the newest"),
        ("retheme win95:look.icons", "only the icons; everything else stays as it is"),
        ("retheme win95:icons,fonts", "short names are enough if no other part ends the same"),
        ("retheme mine:look,-look.fonts", "the look without the fonts"),
        ("retheme mine:-panels", "everything but the panels"),
        ("retheme mine:all", "everything, whatever the configuration says"),
        ("retheme win95 notitle", "a tweak on top, a theme with only one small change (retheme list shows them)"),
        ("retheme win95 kdepanel", "with other panels: a layout that comes with retheme"),
        ("retheme save small:look.fonts", "a theme with only fonts, to put on top of others"),
        ("retheme save backup:all", "the whole desktop"),
        ("retheme export mine:look", "only the look goes into the file"),
    ):
        table.add_row(f"[cyan]{example}[/]", text)
    out.print(table)
    out.print("\nAll parts: retheme help parts. What to load without naming parts, and themes that "
              "always go on top: retheme help config.")  # fmt: skip


def configuration() -> None:
    """Where the file is, and what its rules do."""
    settings = config.read()
    out = console()
    out.print(f"[bold]{config.file()}[/]" + ("" if config.file().exists() else
              "  not written yet: loading or saving a theme does it"))  # fmt: skip
    for text in settings.always:
        try:
            found = choose.choose(text, settings)
            out.print(f"always on top: [bold]{escape(text)}[/]  {phrase(found.layer.parts)}")
        except choose.ChoiceError:
            pass  # reported below
    for name in config.extra_paths():
        out.print(f"extra: {_readable(name)}")
    names = store.names()
    top = {n: v for n in names if (v := store.newest(n)) and not tweaks.is_one(v)}
    for action, verb in (("load", "Loading"), ("save", "Saving")):
        rules = getattr(settings, action)
        out.print(f"{verb}: " + ("no rules" if not rules else ""))
        for rule in rules:
            fits = [n for n, v in top.items() if rule.matches(n, v.origin)]
            hint = f"now: {', '.join(fits)}" if fits else "matches none of your themes now"
            out.print(f"  {escape(str(rule))}", Text(hint, "dim" if fits else "yellow"))
    affected = {n: c.left_out for n in names if (c := choose.choose(n, settings)).left_out}
    if affected:
        out.print("What is left out:")
        for name, left_out in affected.items():
            out.print(f"  [bold]{name}[/]  {phrase(left_out)}")
    _tell(out, compare.configuration())
