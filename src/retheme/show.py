"""What the commands that only look at things print: lists, trees, and the help."""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable, Iterable

from rich.console import Console
from rich.markup import escape
from rich.style import Style
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from retheme import assets, choose, config, live, paths, personal
from retheme.kconfig import KFile
from retheme.layers import Change, Layer, image_file, plan, plan_files, plan_menu
from retheme.parts import APPLETS, GROUPS, MENU, PARTS, PERSONAL, about, phrase, resolve, tree, within

ERROR, WARNING = "✗", "!"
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
    return f"{number} {what}{'' if number == 1 else 's'}"


# ------------------------------------------------------------------ parts in words


def words(layer: Layer, part: str) -> str:
    """What a theme has for a part."""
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
        layout = content.settings.get(APPLETS, {})
        sides = {"3": "top", "4": "bottom", "5": "left", "6": "right"}
        where = [sides.get(k.get("location") or "", "floating") for k in layout.values()
                 if k.get("plugin") == "org.kde.panel"]  # fmt: skip
        return f"{_count(len(where), 'panel')}: {', '.join(where)}" if where else "no panels"

    special: dict[str, Callable[[], str]] = {
        "look.colors": lambda: value("kdeglobals", "General", "ColorScheme"),
        "look.controls": controls,
        "look.titlebars.style": lambda: value("kwinrc", "org.kde.kdecoration2", "theme").removeprefix(
            "__aurorae__svg__"),
        "look.titlebars.buttons": buttons,
        "look.panelstyle": lambda: value("plasmarc", "Theme", "name"),
        "look.icons": lambda: value("kdeglobals", "Icons", "Theme"),
        "look.pointer.theme": lambda: value("kcminputrc", "Mouse", "cursorTheme"),
        "look.pointer.size": lambda: value("kcminputrc", "Mouse", "cursorSize"),
        "look.fonts.interface": lambda: font("General", "font"),
        "look.fonts.fixed": lambda: font("General", "fixed"),
        "look.fonts.titles": lambda: font("WM", "activeFont"),
        "look.wallpaper": pictures,
        "look.splash": lambda: value("ksplashrc", "KSplash", "Theme"),
        "look.apps.konsole": lambda: value("konsolerc", "Desktop Entry", "DefaultProfile"
                                           ).removesuffix(".profile"),
        "panels": panels,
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


def problems(layer: Layer, have=None) -> dict[str, list[str]]:
    """What a theme needs and is not there, by part."""
    out: dict[str, list[str]] = {}
    for need in assets.needs(layer, have=have):
        if not need.found:
            out.setdefault(need.part, []).append(f"{need} is not installed")
    return out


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


def theme(chosen: choose.Chosen, *, whole: Layer, installed: bool, json_: bool) -> int:
    """One theme. Returns the number of problems."""
    wrong = problems(whole)
    count = sum(map(len, wrong.values()))
    if json_:
        as_json({
            "name": whole.name, "title": whole.title, "origin": whole.origin, "date": whole.date,
            "installed": installed, "parts": {p: words(whole, p) for p in whole.parts},
            "left_out": chosen.left_out, "problems": wrong,
        })  # fmt: skip
        return count
    out = console()
    head = Text(whole.name, "bold")
    if whole.title not in ("", whole.name):
        head.append(f"  {whole.title}", "not bold")
    facts = [{"builtin": "comes with retheme", "snapshot": "saved here",
              "imported": "imported"}.get(whole.origin, whole.origin)]  # fmt: skip
    facts += [whole.date.replace("T", " ")[:16]] if whole.date else []
    facts += [] if installed else [f"not installed: retheme install {whole.name}"]
    head.append("  " + " · ".join(facts), "dim not bold")
    out.print(head)
    if out.color_system and (colours := strip(whole)):
        out.print(colours)

    def label(name: str) -> Text | None:
        if name not in PARTS:
            return None
        text = Text(words(whole, name))
        for problem in wrong.get(name, ()) if installed else ():
            text.append(f"   {ERROR} {problem}", "red")
        if name in chosen.left_out:
            text.append("   left out by your configuration", "yellow")
        return text

    out.print(_draw("parts", [p for p in whole.parts], label))
    if installed and count:
        out.print(f"[red]{ERROR} {_count(count, 'problem')}[/]: loading stops, unless with --force")
    icons = _single_icons(whole)
    if icons:
        out.print(f"[yellow]{WARNING}[/] {_count(icons, 'icon')} of single programs on a panel: they "
                  "are part of the layout, not of launchers")  # fmt: skip
    return count


def _single_icons(layer: Layer) -> int:
    layout = layer.parts["panels"].settings.get(APPLETS, {}) if "panels" in layer.parts else {}
    return sum(k.get("plugin") == "org.kde.plasma.icon" for k in layout.values())


# ------------------------------------------------------------------ list


def themes(*, json_: bool) -> None:
    from retheme.install import installed, manifest
    from retheme.switch import current, loaded
    from retheme.theme import themes as builtin

    ready, have = set(installed()), assets.font_files()
    used: dict[str, list[str]] = {}
    for part, name in loaded().items():
        used.setdefault(name, []).append(part)
    rows: list[tuple[str, Layer, bool]] = [
        (f"{t.group} themes", choose.find(t.id) if t.id in ready else manifest(t), t.id in ready)
        for t in builtin().values()
    ]
    for name in choose.folders():
        if name not in builtin():
            layer = choose.find(name)
            rows.append(("Imported" if layer.origin == "imported" else "Saved by you", layer, True))
    wrong = {layer.name: problems(layer, have) if there else {} for _, layer, there in rows}
    if json_:
        as_json([{
            "name": x.name, "title": x.title, "origin": x.origin, "installed": there,
            "parts": list(x.parts), "in_use": used.get(x.name, []), "problems": wrong[x.name],
        } for _, x, there in rows])  # fmt: skip
        return
    out = console()
    for heading in dict.fromkeys(h for h, _, _ in rows):
        out.print(f"[bold]{escape(heading)}[/]")
        table = Table.grid(padding=(0, 2, 0, 0))
        for _, layer, there in (r for r in rows if r[0] == heading):
            mark = "*" if layer.name == current() else "+" if layer.name in used else " "
            note = Text("" if there else "not installed", "dim")
            if wrong[layer.name]:
                note = Text(f"{ERROR} {_count(sum(map(len, wrong[layer.name].values())), 'problem')}",
                            "red")  # fmt: skip
            more = layer.title if layer.origin == "builtin" else phrase(layer.parts)
            cells = [Text(f" {mark}", "green bold"), Text(layer.name, "bold" if mark != " " else ""),
                     Text(more), note]  # fmt: skip
            if out.color_system:
                cells.insert(1, strip(layer))
            table.add_row(*cells)
        out.print(table)
    if used:
        others = " · + parts of these are, too" if len(used) > 1 else ""
        out.print(f"[dim]* in use{others} · more: retheme status, retheme show NAME[/]")


# ------------------------------------------------------------------ status


def changed(layer: Layer) -> dict[str, list[Change]]:
    """What was changed on the desktop since these parts were loaded."""
    out: dict[str, list[Change]] = {}
    desktops = _desktops(layer)
    key = ("General", "accentColorFromWallpaper")
    now = KFile.read(paths.config() / "kdeglobals").get(*key)
    follows = now == layer.value("kdeglobals", *key) == "true"
    for change in (*plan(layer)[0], *plan_files(layer), *plan_menu(layer)):
        if change.part not in ("panels", "look.colors") or not _bookkeeping(change, desktops, follows):
            out.setdefault(change.part, []).append(change)
    if layer.wallpapers and live.running(live.PLASMA[0]):
        want = {str(image_file(w)).rstrip("/") for w in layer.wallpapers}
        want |= {str(paths.snapshots() / layer.name / w.copy) for w in layer.wallpapers if w.copy}
        for w in live.wallpapers():
            if (now := str(image_file(w)).rstrip("/")) not in want:
                out.setdefault("look.wallpaper", []).append(
                    Change("wallpaper", "", f"screen {w.screen}", now, min(want)))  # fmt: skip
    return out


_KEPT_BY_PLASMA = re.compile(
    r"ItemGeometries.*|activityId|immutability|lastScreen|shell|PreloadWeight|CurrentPreset"
    r"|(popup|Dialog)(Width|Height)|knownItems|UserBackgroundHints"
)


def _desktops(layer: Layer) -> set[str]:
    """The layout's groups for desktops, not panels, in the theme and now."""
    if "panels" not in layer.parts:
        return set()
    now = KFile.read(paths.config() / APPLETS)
    both = (layer.parts["panels"].settings.get(APPLETS, {}), {g: now.items(g) for g in now.groups()})
    return {g for groups in both for g, keys in groups.items() if g.count("][") == 1
            and keys.get("plugin") != "org.kde.panel" and "plugin" in keys}  # fmt: skip


def _bookkeeping(change: Change, desktops: set[str], follows: bool) -> bool:
    """Whether Plasma may have changed this by itself. (The wallpaper is a part of its own.)

    ``follows``: the accent colour is taken from the wallpaper, now and in the theme.
    """
    if change.part == "look.colors":
        return follows and change.file == "kdeglobals"
    if change.file == APPLETS and "][Applets][" not in change.group:
        top = "][".join(change.group.split("][")[:2])
        if top in desktops:
            return True
    return bool(_KEPT_BY_PLASMA.fullmatch(change.key)) or {change.old, change.new} == {None, ""}


def status(*, json_: bool) -> None:
    from retheme.switch import loaded, undo_entries

    source = loaded()
    edits: dict[str, list[Change]] = {}
    gone = set()
    for name in dict.fromkeys(source.values()):
        try:
            layer = choose.find(name)
        except choose.ChoiceError:
            gone.add(name)
            continue
        own = [p for p, n in source.items() if n == name and p in layer.parts]
        # the layout is compared as a whole: launchers someone pins are no change to a theme
        edits |= changed(layer.only(own))
    if json_:
        as_json({"parts": source, "gone": sorted(gone), "undo": len(undo_entries()), "changed": {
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
        text = Text(source.get(first, "not from a theme"), "" if first in source else "dim")
        if source.get(first) in gone:
            text.append(f"   {WARNING} there is no theme of that name any more", "yellow")
        if first in edits:
            text.append(f"   {WARNING} changed since", "yellow")
        return text

    out.print(_draw("the desktop now", PARTS, label, lambda name: not alike(name)))
    for part, cs in edits.items():
        out.print(f"[yellow]{WARNING}[/] [bold]{part}[/]: {_count(len(cs), 'change')} since "
                  f"{source.get(part) or 'loading'}")  # fmt: skip
        for c in cs[:4]:
            where = f"{c.file} [{c.group}] {c.key}" if c.group else f"{c.file} {c.key}".strip()
            short = [(v or "not set")[:60] for v in (c.new, c.old)]
            text = f"    {where}" + ("" if c.file.startswith(("config/", "data/", "home/"))
                                     else f": {short[0]} → {short[1]}")  # fmt: skip
            out.print(Text(text, "dim"))
        if len(cs) > 4:
            out.print(Text(f"    and {len(cs) - 4} more", "dim"))
    if edits:
        out.print("Keep the changes: retheme save NAME · go back: retheme undo")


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
    if any(within(p, full) for p in ("panels", *PERSONAL)):
        out.print("[dim]Pinned programs and personal settings are in the panels' file too, but are "
                  "kept apart from them.[/]")  # fmt: skip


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
        ("retheme win95:look.icons", "only the icons; everything else stays as it is"),
        ("retheme win95:icons,fonts", "short names are enough if no other part ends the same"),
        ("retheme mine:look,-look.fonts", "the look without the fonts"),
        ("retheme mine:-panels", "everything but the panels"),
        ("retheme mine:all", "everything, whatever the configuration says"),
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
        except choose.ChoiceError as error:
            out.print(f"[red]{ERROR} always: {escape(str(error))}[/]")
    for name in config.extra_paths():
        there = paths.place(name).exists()
        out.print(f"extra: {_readable(name)}" + ("" if there else f"  [yellow]{WARNING} not there[/]"))
    for action, verb in (("load", "Loading"), ("save", "Saving")):
        rules = getattr(settings, action)
        out.print(f"{verb}: " + ("no rules" if not rules else ""))
        for rule in rules:
            names = [n for n in choose.folders() if rule.matches(n, choose.find(n).origin)]
            hint = f"now: {', '.join(names)}" if names else "matches none of your themes now"
            out.print(f"  {escape(str(rule))}", Text(hint, "dim" if names else "yellow"))
    affected = [(n, c) for n in choose.folders() if (c := choose.choose(n, settings)).left_out]
    if affected:
        out.print("What is left out:")
        for name, chosen in affected:
            out.print(f"  [bold]{name}[/]  {phrase(chosen.left_out)}")
