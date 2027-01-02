"""The ``retheme`` command."""

from __future__ import annotations

import argparse
import shutil
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

from retheme import __version__, choose, config, live, paths, shortcuts, source, state, store, tweaks, zoom
from retheme.layers import Layer, Ref, plan, plan_files, plan_menu
from retheme.live import BusError
from retheme.kconfig import KFile
from retheme.parts import DOLPHIN, MAXIMIZED, SAVED, expand, phrase

COMMANDS = ("list", "status", "show", "versions", "deps", "diff", "check", "load", "save", "undo", "redo",
            "bake", "remove", "clean", "export", "install", "import", "update", "config", "help")  # fmt: skip
#: commands of retheme 0.1 -> what to use now
GONE = {"delete": "remove", "uninstall": "remove"}


def _show():
    """The screens are drawn with rich, which switching themes does without."""
    try:
        from retheme import show
    except ModuleNotFoundError as error:
        if error.name != "rich":
            raise
        raise SystemExit(
            "retheme: this command needs the Python library “rich”; installing retheme again "
            "with pipx brings it along (or: pipx inject retheme rich)"
        ) from None
    return show


# ------------------------------------------------------------------ looking


def cmd_list(args: argparse.Namespace) -> None:
    _show().themes(by=args.by, json_=args.json)


def cmd_status(args: argparse.Namespace) -> None:
    _show().status(json_=args.json)


def cmd_show(args: argparse.Namespace) -> None:
    show = _show()
    v = _version(args.name)
    whole = choose.split(args.name)[2] is None
    left_out = choose.choose(args.name, config.read()).left_out if whole else []
    show.theme(v, left_out=left_out, json_=args.json)


def _version(text: str) -> Layer:
    """The stored version that ``NAME@VERSION:PARTS`` means, with pointers."""
    name, version, parts = choose.split(text)
    v = choose.find(name, version)
    return v.only(choose.only(name, parts, v.parts)) if parts is not None else v


def cmd_versions(args: argparse.Namespace) -> None:
    show = _show()
    show.versions(choose.find(args.name).name, json_=args.json)


def cmd_deps(args: argparse.Namespace) -> None:
    show = _show()
    show.dependencies(_version(args.name), reverse=args.reverse, json_=args.json)


def cmd_diff(args: argparse.Namespace) -> None:
    show = _show()
    show.differ(_version(args.old), _version(args.new) if args.new else None, json_=args.json)


def cmd_check(args: argparse.Namespace) -> None:
    show = _show()
    if show.check([_version(n) for n in args.names], json_=args.json):
        raise SystemExit(1)


def cmd_config(args: argparse.Namespace) -> None:
    if args.default:
        print(config.default(), end="")
    else:
        _show().configuration()


def cmd_help(args: argparse.Namespace) -> None:
    show = _show()
    topic, *more = args.topic or [""]
    if topic == "parts":
        show.help_parts(more[0] if more else None)
    elif topic == "names":
        show.help_names()
    elif topic == "config":
        print(config.default(), end="")
    elif topic in COMMANDS:
        parser().parse_args([topic, "--help"])
    elif topic:
        raise SystemExit(f"retheme: no help on “{topic}”; see: retheme help")
    else:
        show.topics(ABOUT.items())


# ------------------------------------------------------------------ loading


def cmd_load(args: argparse.Namespace) -> None:
    from retheme.switch import SwitchError, load

    _gone(args)
    if not args.dry_run:
        _ensure_config()
    s, chosen = choose.merge(args.names, config.read())
    if args.dry_run:
        _dry_run(s, chosen)
        return
    for c in chosen:
        tweaks.keep(c.layer)
    try:
        result = load(s, force=args.force, restart=not args.keep_shell,
                      trouble=[t for c in chosen for t in c.trouble])  # fmt: skip
    except SwitchError as error:
        raise SystemExit(f"retheme: {error}") from None
    for w in result.warnings:
        print(f"warning: {w}", file=sys.stderr)
    for c in chosen:
        if c.foreign and c.left_out and not c.rules:
            print(f"{c.text} is from elsewhere, so this was left out: {phrase(c.left_out)}. With it: "
                  f"retheme {c.text}:all")  # fmt: skip
        if any(t.kind == "warning" and " is used" in t.text for t in c.trouble):
            print(f"To keep {c.layer.name} with what was used instead: retheme save {c.layer.name}")
    sized = next((c.text for c in reversed(chosen[:len(args.names)]) if DOLPHIN in c.layer.parts), "")
    if sized and "dolphin" not in sized and any(
        (c.part, c.file, c.new) == (DOLPHIN, zoom.FILE, None) for c in result.changes
    ):
        print("Dolphin has the theme's size of icons now, not the one you chose there. To keep yours: retheme undo, "
              f"then retheme {sized}{',' if ':' in sized else ':'}-{DOLPHIN}, or exclude that part for good in "
              f"{config.file()}")  # fmt: skip
    if DOLPHIN in s.parts and zoom.FILE not in s.parts[DOLPHIN].silent and live.dolphin():
        # it saves a size chosen in a window only when that is closed
        print("Dolphin is open: close it to see the theme's size of icons. If you changed the size in that "
              "window, load the theme again afterwards.")  # fmt: skip
    if result.new_fonts:
        print("Its fonts are new here: programs that are open show other ones until you open them again.")
    if any(tweaks.takes_titles(c.layer) and c.layer.parts[MAXIMIZED] is s.parts[MAXIMIZED]
           for c in chosen[:len(args.names)]):  # fmt: skip
        print(f"Windows have no title bar from the next time you maximize them, so no buttons either{_keys()}")
    print(f"Loaded {s.title} ({len(result.changes)} settings changed). Back: retheme undo")


def _keys() -> str:
    """What does the work of a maximized window's buttons."""
    file = KFile.read(paths.config() / "kglobalshortcutsrc")
    keys = []
    for action, usual, does in (("Window Maximize", "Meta+PgUp", "makes one smaller again"),
                                ("Window Close", "Alt+F4", "closes it")):  # fmt: skip
        own = shortcuts.active(file.get("kwin", action) or f"{usual},{usual},")
        keys += [f"{own[0]} {does}"] if own else []
    return f": {', '.join(keys)}" if keys else ""


def _gone(args: argparse.Namespace) -> None:
    """Options of retheme 0.1."""
    name = args.names[0]
    for used, instead in ((args.only, f"{name}:{args.only}"), (args.all, f"{name}:all"),
                          (args.panels, f"{name} {args.panels}:panels")):  # fmt: skip
        if used:
            raise SystemExit(f"retheme: this is written differently now: retheme {instead}")


def _ensure_config() -> None:
    if config.ensure():
        print(f"Wrote {config.file()}, with everything you can set explained in it")


def _dry_run(s: Layer, chosen: list[choose.Chosen]) -> None:
    live.write_layout()
    changes, files = plan(s)[0] + plan_menu(s), plan_files(s)
    for c in changes:
        print(f"{c.file} [{c.group}] {c.key}: {c.old or '-'} -> {c.new or '-'}")
    for c in files:
        print(f"{c.file}: " + ("removed" if not c.new else "replaced" if c.old else "added"))
    for c in chosen:
        won = [p for p, content in s.parts.items() if c.layer.parts.get(p) is content]
        print(f"{c.text}: {phrase(won) or 'nothing, others are on top of it'}")
        if c.left_out:
            why = f"by the configuration ({'; '.join(map(str, c.rules))})" if c.rules else "as it is from elsewhere"
            print(f"  left out: {phrase(c.left_out)}, {why}")
    print(f"{len(changes) + len(files)} settings would change")


def cmd_undo(args: argparse.Namespace) -> None:
    from retheme.switch import SwitchError, redo, undo

    back = args.command == "undo"
    try:
        s, result = (undo if back else redo)(restart=not args.keep_shell)
    except SwitchError as error:
        raise SystemExit(f"retheme: {error}") from None
    for w in result.warnings:
        print(f"warning: {w}", file=sys.stderr)
    where = f"{'Back' if back else 'Forward'} to {s.title or ('the previous look' if back else 'the look after it')}"
    print(f"{where} ({len(result.changes)} settings changed). "
          + ("Forward again: retheme redo" if back else "Back: retheme undo"))  # fmt: skip


# ------------------------------------------------------------------ saving and moving


def _new_name(name: str) -> str:
    """Check the name for a theme of the user's."""
    if not choose.NAME.fullmatch(name) or name in COMMANDS or name in GONE:
        raise SystemExit(f"retheme: {name!r} cannot be a theme's name")
    here = store.newest(name)
    if tweaks.get(name) and not (here and here.origin == source.SNAPSHOT):
        raise SystemExit(f"retheme: {name} is built into retheme and cannot be changed; pick another name")
    if (here and here.origin != source.SNAPSHOT) or (not here and name in source.known()):
        what = f"was installed ({source.words(here.origin)})" if here else "is a default theme"
        raise SystemExit(f"retheme: {name} {what} and cannot be changed; pick another name")
    return name


def cmd_save(args: argparse.Namespace) -> None:
    from retheme.parts import PARTS
    from retheme.switch import SwitchError, save

    text, version, parts = choose.split(args.name)
    if version is not None:
        raise SystemExit("retheme: saving makes a new version; leave out the @")
    name = _new_name(text)
    _ensure_config()
    settings = config.read()
    wanted = (choose.pick(parts, PARTS) if parts is not None
              else settings.chosen("save", name, "snapshot", PARTS))  # fmt: skip
    try:
        s, new = save(name, wanted)
    except SwitchError as error:
        raise SystemExit(f"retheme: {error}") from None
    if not new:
        print(f"{s.ref.short} is just like the desktop: nothing to save")
        return
    print(f"Saved the desktop as {s.ref.short}: {phrase(s.parts)}")
    for ref, taken in store.links(s).items():
        same = [p for p in taken if s.parts[p].pointer]
        if same:
            print(f"  from {ref.short}: {phrase(same)}")
        if own := [p for p in taken if p not in same]:
            print(f"  uses files of {ref.short}: {phrase(own)}")


# ------------------------------------------------------------------ removing


def cmd_remove(args: argparse.Namespace) -> None:
    from retheme import compare

    default = [n for n in store.names() if (v := store.newest(n)) and source.is_default(v.origin)]
    names = [*args.names, *(default if args.default else ())]
    if not names:
        raise SystemExit("retheme: name the themes to remove, or use --default for all "
                         "default themes")  # fmt: skip
    refs: list[Ref] = []
    for text in names:
        name, version, parts = choose.split(text)
        if parts is not None:
            raise SystemExit(f"retheme: only whole themes can be removed; for a theme without "
                             f"some parts: retheme {name}:-{parts}, then save it")  # fmt: skip
        first = choose.find(name, version)
        if first.origin == source.BUILT_IN:
            raise SystemExit(f"retheme: {name} is built into retheme and cannot be removed")
        refs += [first.ref] if version is not None else [v.ref for v in store.versions(name)]
    needed = {r: [w for w in who if w not in {x.short for x in refs}] for r, who in
              store.reasons(compare.always_refs(config.read())).items() if r in refs}  # fmt: skip
    blocked = {r: who for r, who in needed.items() if who}
    if blocked and not args.force:
        lines = [f"  {r.short} is needed by {', '.join(who)}" for r, who in blocked.items()]
        raise SystemExit("\n".join(("retheme: nothing was removed", *lines, *_ways_out(blocked.values()),
                                    "Remove them anyway with --force")))  # fmt: skip
    store.remove(refs)
    for name in dict.fromkeys(r.name for r in refs):
        gone = [r.short for r in refs if r.name == name]
        print(f"Removed {name}" if not store.newest(name) else f"Removed {', '.join(gone)}")


def _ways_out(users: Iterable[Iterable[str]]) -> list[str]:
    """How to do without what these need, as ``store.reasons`` names them."""
    names = list(dict.fromkeys(name for who in users for name in who))
    here = {v.ref.short: v for v in store.every()}
    top = {n for n in names if n in here and store.newest(here[n].name).hash == here[n].hash}
    own = [here[n].name for n in names if n in top and here[n].origin == source.SNAPSHOT]
    out = [f"To make {_and(own)} independent: retheme bake {' '.join(own)}"] if own else []
    if any(n in here and n not in top for n in names):
        out.append("Old versions that nothing needs go with: retheme clean")
    if any(n.startswith(("undo step", "redo step")) for n in names):
        out.append("Undo and redo steps go with: retheme clean --undo")
    return out


def _and(names: Sequence[str]) -> str:
    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1])))


def cmd_bake(args: argparse.Namespace) -> None:
    from retheme import bake, compare

    if args.name is not None and len(args.names) != 1:
        raise SystemExit("retheme: --name is for a single theme")
    if len({choose.split(text)[0] for text in args.names}) < len(args.names):
        raise SystemExit("retheme: name each theme only once, with all parts: mine:look.icons,look.fonts")
    todo = []
    for text in args.names:
        name, version, parts = choose.split(text)
        v = choose.find(name, version)
        if args.name is not None:
            if store.newest(_new_name(args.name)):
                raise SystemExit(f"retheme: there is a theme called {args.name} already")
        elif v.origin != source.SNAPSHOT:
            raise SystemExit(f"retheme: {name} was installed and cannot be changed; give the result a name of "
                             f"its own: retheme bake {text} --name NAME")  # fmt: skip
        elif store.newest(name).hash != v.hash:
            raise SystemExit(f"retheme: {v.ref.short} is not the newest version, and the result would become "
                             "that; give it a name of its own with --name")  # fmt: skip
        todo.append((v, choose.only(name, parts, v.parts) if parts is not None else list(v.parts)))
    taken: set[Ref] = set()
    for v, parts in todo:
        try:
            report = bake.bake(v, parts, args.name or "")
        except bake.BakeError as error:
            raise SystemExit(f"retheme: {error}") from None
        if not report.version:
            what = v.ref.short if len(parts) == len(v.parts) else f"{phrase(parts)} of {v.ref.short}"
            print(f"{what} depends on no other theme: there is nothing to bake")
            continue
        taken |= set(report.taken)
        print(f"Baked {v.ref.short} as {report.version.ref.short}. Now its own:")
        for ref, its in report.taken.items():
            print(f"  from {ref.short}: {phrase(its)}")
        if report.shared:
            print(f"Still shared, and kept as long as a theme uses them: {', '.join(report.shared)}")
        if str(v.ref) in state.loaded().values() and not args.name:
            print(f"The desktop still has {v.ref.short}; for the new version: retheme {v.name}")
    store.tidy()
    why = store.reasons(compare.always_refs(config.read()))
    needed = {ref: why[ref] for ref in sorted(taken) if ref in why}
    for ref, who in needed.items():
        print(f"{ref.short} is still needed by {', '.join(who)}")
    for line in _ways_out(needed.values()):
        print(line)


def cmd_clean(args: argparse.Namespace) -> None:
    from retheme import compare, migrate

    always, steps = compare.always_refs(config.read()), state.steps()
    idle, old = compare.unneeded(always), migrate.kept()
    without = compare.unneeded(always, undo=False) if steps else idle
    more = f"{store.count(len(without) - len(idle), 'more version')} only needed by undo and redo steps: retheme clean --undo"
    if args.undo:
        idle = without
    if not idle and not old.exists() and not (args.undo and steps):
        print("There is nothing to clean up" + (f", but {more}" if len(without) > len(idle) else ""))
        return
    size = 0
    if args.undo and steps:
        for name, folder in steps:
            step = Layer.load(folder)
            size += _size(folder)
            print(f"  {name}  {step.date[:16].replace('T', ' ')}  {step.title or 'no theme'}")
        print("A step can be the only copy of a desktop you never saved. To keep one, go to it first "
              "(retheme undo, or redo) and save it.")  # fmt: skip
    for v in idle:
        weight = _size(v.folder) if v.folder else 0
        size += weight
        print(f"  {v.ref.short}  {v.date[:10]}  {weight / 1e6:.1f} MB")
    if old.exists():
        size += _size(old)
        print(f"  {old}: your snapshots as retheme 0.1 kept them")
    print(f"Nothing {'else ' if args.undo else ''}needs these ({size / 1e6:.1f} MB).")
    if not args.yes:
        if not sys.stdin.isatty():
            raise SystemExit("retheme: to delete them, add --yes")
        if input("Delete them? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing was deleted")
            return
    print("Deleting… icons are many small files, so this can take a moment", flush=True)
    for _, folder in steps if args.undo else ():
        shutil.rmtree(folder)
    store.remove([v.ref for v in idle])
    store.tidy()
    shutil.rmtree(old, ignore_errors=True)
    print(f"Deleted {store.count(len(idle), 'version')}"
          + (f" and {store.count(len(steps), 'step')} of undo and redo" if args.undo and steps else ""))  # fmt: skip
    if len(without) > len(idle):
        print(f"There are {more}")


def _size(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


# ------------------------------------------------------------------ moving


def cmd_export(args: argparse.Namespace) -> None:
    from retheme.archive import SUFFIX, ArchiveError, export

    names, target = list(args.names), args.file
    if target is None and len(names) > 1 and _is_target(names[-1]):
        target = names.pop()  # as in "export mine FOLDER"
    for text in names:
        tweaks.keep(_version(text))
    chosen = [_version(n) for n in names]
    if len(chosen) > 1 and (target is None or Path(target).is_dir()):
        raise SystemExit("retheme: name the file for these themes: --file PACK.tar.gz")
    file = Path(target or f"{chosen[0].name}{SUFFIX}")
    if file.is_dir():
        file /= f"{chosen[0].name}{SUFFIX}"
    if file.exists() and not args.force:
        raise SystemExit(f"retheme: {file} exists already; replace it with --force")
    if file.suffix == ".zip":
        raise SystemExit("retheme: packs are written as .tar.gz, which keeps the links in icon themes")
    try:
        report = export(chosen, file, slim=args.slim)
    except ArchiveError as error:
        raise SystemExit(f"retheme: {error}") from None
    parts = list(dict.fromkeys(p for v in chosen for p in v.parts))
    _tell(f"Exported {', '.join(v.ref.short for v in chosen)} to {file} ({report.size / 1e6:.1f} MB)", (
        ("parts", [phrase(parts)]), ("with the themes it depends on", report.themes),
        ("packed", report.packed),
        ("not packed, from the system's packages" if args.slim else
         "not packed, as it is made for this system: install it there", report.elsewhere),
        ("not packed", report.left), ("not packed, not installed here either", report.missing),
    ))  # fmt: skip
    private = [p for p in parts if p.startswith(("apps.", "launchers.")) or p in ("extra", "widgets")]
    if private:
        print(f"Before you share it: it has settings of your own ({phrase(private)})")
    if report.unlicensed:
        print(f"Before you share it: nothing says what the licences allow for {', '.join(report.unlicensed)}")
    print("To add it on another computer: retheme install FILE, or retheme import FILE")


def _is_target(text: str) -> bool:
    return "/" in text or text.endswith((".tar.gz", ".tgz", ".retheme", ".zip")) or Path(text).is_dir()


# ------------------------------------------------------------------ getting themes


def cmd_install(args: argparse.Namespace) -> None:
    everything, listing = getattr(args, "all", False), getattr(args, "list", False)
    if args.sources and (everything or listing):
        raise SystemExit(f"retheme: {'--all' if everything else '--list'} goes without names")
    if everything and listing:
        raise SystemExit("retheme: either --all or --list")
    if args.load and not args.sources:
        raise SystemExit("retheme: name what to install and load: retheme install --load NAME")
    if getattr(args, "json", False) and not listing:
        raise SystemExit("retheme: --json goes with --list")
    if args.name is not None and len(args.sources) != 1:
        raise SystemExit("retheme: --name is for a single theme")
    name = _free_name(args.name) if args.name is not None else None
    if not args.sources and not everything:
        try:
            _show().repository(source.index(config.read().repository), json_=args.json)
        except source.SourceError as error:
            raise SystemExit(f"retheme: {error}") from None
        if not listing:
            print("Nothing was installed. For some of them: retheme install NAME; for all: retheme install --all")
            raise SystemExit(2)
        return

    for wanted in args.sources:
        if _built_in(name_ := wanted.partition("@")[0]):
            raise SystemExit(f"retheme: {name_} is built into retheme, there is nothing to install: retheme {name_}")

    def work(fetcher) -> None:
        for wanted in args.sources:
            fetcher.get(wanted, name)
        for entry in list(fetcher.index.values()) if everything else ():
            fetcher.from_index(entry)

    found = _fetch(args, work, load=args.load)
    if args.load:
        main(["load", *(_plain_name(ref) for ref in dict.fromkeys(found))])


def _built_in(name: str) -> bool:
    """Whether that is part of retheme, and nothing the user saved."""
    v = tweaks.get(name)
    return v is not None and v.origin == source.BUILT_IN


def _plain_name(ref: Ref) -> str:
    """How to name this version when loading it."""
    top = store.newest(ref.name)
    return ref.name if top and top.hash == ref.hash else ref.short


def cmd_update(args: argparse.Namespace) -> None:
    if args.app and args.themes:
        raise SystemExit("retheme: --app and --themes are one or the other; without them it is both")
    if args.app and args.names:
        raise SystemExit("retheme: --app goes without names")
    failed = False
    if not args.names and not args.themes:
        from retheme import program

        try:
            now = program.update()
            if now != __version__:
                print(f"retheme {__version__} is now {now}. What is new: {program.notes(now)}")
                if not args.app:  # new themes may need it
                    raise SystemExit(program.go_on("update", "--themes", *(["--yes"] if args.yes else [])))
            else:
                print(f"Up to date: retheme {now}")
        except (program.ProgramError, source.SourceError) as error:
            print(f"retheme: {error}", file=sys.stderr)
            failed = True
    if not args.app:
        _update_themes(args)
    if failed:
        raise SystemExit(1)


def _update_themes(args: argparse.Namespace) -> None:
    for name in args.names:
        if _built_in(name):
            raise SystemExit(f"retheme: {name} is built into retheme and gets newer with it: retheme update --app")

    def work(fetcher) -> None:
        names = args.names or [n for n in store.names() if (v := store.newest(n))
                               and source.is_address(v.origin)]  # fmt: skip
        if not names:
            print("None of your themes came from the web. To get some: retheme install --list")
        fetcher.update(names)

    _fetch(args, work)


def _free_name(name: str) -> str:
    if not choose.NAME.fullmatch(name) or name in COMMANDS or name in GONE or tweaks.get(name):
        raise SystemExit(f"retheme: {name!r} cannot be a theme's name")
    return name


def _fetch(args: argparse.Namespace, work, load: bool = False) -> list[Ref]:
    """Get themes, and return which. ``load``: they are to be loaded next."""
    from retheme.archive import ArchiveError
    from retheme.fetch import Fetcher

    def ask(called: str, programs: list[str], parts: list[str]) -> bool:
        print(f"{called} is not from the default repository, and has more than colours and pictures:")
        for p in programs:
            print(f"  program: {p}")
        if parts:
            print(f"  parts that change more than the look: {phrase(parts)}")
        if args.yes:
            return True
        if not sys.stdin.isatty():
            print("Nothing of it was installed. If you trust whoever made it, add --yes")
            return False
        return input("Install it? Only do so if you trust whoever made it. [y/N] ").strip().lower() in ("y", "yes")

    _ensure_config()
    settings = config.read()
    fetcher = Fetcher(settings, ask, lambda text: print(text, flush=True), single=load)
    failed = None
    try:
        work(fetcher)
    except (ArchiveError, source.SourceError, store.StoreError) as error:
        failed = error
    result = fetcher.result
    for report in result.reports:
        v = store.get(report.main[0])
        _tell(f"Installed {', '.join(r.short for r in report.main)}", (
            ("themes it depends on", report.themes), ("added", report.packed),
            ("was here already", [k for k in report.kept if "@" not in k]), ("note", report.notes),
            ("still missing", report.missing),
            ("came from its system's packages", report.elsewhere if report.missing else []),
        ))  # fmt: skip
        if v and len(result.reports) == 1 and not load:
            top = store.newest(v.name)
            print(f"Load it with: retheme {v.name}" if top and top.hash == v.hash else
                  f"A newer version is here already; for this one: retheme {v.ref.short}")  # fmt: skip
            more = [] if settings.trusts(v.origin) else [p for p in v.parts if p not in expand(SAVED)]
            if more:
                print(f"That leaves out {phrase(more)}; with them: retheme {v.name}:all")
    if result.current:
        some = result.current
        print(f"Up to date: {', '.join(some) if len(some) < 8 else f'{len(some)} themes'}")
    store.tidy()
    for ref in {Ref.parse(r) for r in state.loaded().values()}:
        top = store.newest(ref.name)
        if not load and top and top.hash != ref.hash and any(r.name == ref.name for x in result.reports for r in x.main):
            print(f"The desktop still has {ref.short}; for the new version: retheme {ref.name}")
    if failed:
        raise SystemExit(f"retheme: {failed}")
    if result.refused:
        raise SystemExit(1)
    return result.themes


def _tell(first: str, lists) -> None:
    print(first)
    for title, items in lists:
        if items:
            print(f"  {title}:")
            for item in items:
                print(f"    {item}")


# ------------------------------------------------------------------ the command line

ABOUT = {
    "list": "list all themes and tweaks by where they are from; * marks the theme in use",
    "status": "show which part of the desktop came from which theme, and what changed since",
    "show": "show what is in a theme, and where it is from",
    "versions": "list the versions of a theme, and what changed in each",
    "deps": "show which other themes a theme depends on, or which depend on it",
    "diff": "show how two themes differ, or a theme and the desktop now",
    "check": "look for problems in themes and in the configuration, and say what to do",
    "load": "switch to a theme, or to several on top of each other",
    "save": "save the desktop as a theme, or as a new version of one",
    "undo": "go back to before the last load",
    "redo": "go forward again after undo, until you load another theme",
    "remove": "remove a theme, or one version of it, unless something needs it",
    "bake": "make a theme independent of others, by giving it copies of what it takes from them",
    "clean": "delete old versions that nothing needs, and the steps of undo and redo if you want",
    "export": "write themes to a file, with all the icons, fonts and so on they use; install reads it",
    "install": "get themes: by name from the default repository, from an address or from a file",
    "import": "the same as install, to go with export",
    "update": "get newer versions of retheme and of the themes you installed",
    "config": "check the configuration, and show what its rules do",
    "help": "explain parts, names, the configuration or a command",
}  # fmt: skip


def _levels(text: str) -> tuple[str, ...]:
    """What ``list --by`` groups by, the outer one first."""
    levels = tuple(w.strip() for w in text.split(",")) if text != "none" else ()
    if set(levels) - {"origin", "category"} or len(set(levels)) < len(levels):
        raise argparse.ArgumentTypeError(f"{text!r} is not origin, category, both with a comma, or none")
    return levels


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="retheme", description="Switch, save and restore KDE Plasma looks.",
        epilog="“retheme NAME” is short for “retheme load NAME”. More: retheme help",
    )  # fmt: skip
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    def add(name: str, run) -> argparse.ArgumentParser:
        q = sub.add_parser(name, help=ABOUT[name], description=ABOUT[name])
        q.set_defaults(run=run)
        return q

    data = "as JSON, for scripts"
    some = "NAME[@VERSION][:PARTS]"
    parts = "a theme, or some of its parts: win95:look.icons (see: retheme help names)"
    one = "a theme, or a version of it: mine@9c41"
    q = add("list", cmd_list)
    q.add_argument("--by", type=_levels, default=("origin", "category"), metavar="GROUPS", help="how to group them: "
                   "origin,category (if not given), category,origin, only one of the two, or none")  # fmt: skip
    q.add_argument("--json", action="store_true", help=data)
    add("status", cmd_status).add_argument("--json", action="store_true", help=data)
    q = add("show", cmd_show)
    q.add_argument("name", metavar=some, help=parts)
    q.add_argument("--json", action="store_true", help=data)
    q = add("versions", cmd_versions)
    q.add_argument("name")
    q.add_argument("--json", action="store_true", help=data)
    q = add("deps", cmd_deps)
    q.add_argument("name", metavar=some, help=parts)
    q.add_argument("-r", "--reverse", action="store_true", help="what depends on it")
    q.add_argument("--json", action="store_true", help=data)
    q = add("diff", cmd_diff)
    q.add_argument("old", metavar=some, help=parts)
    q.add_argument("new", metavar=some, nargs="?", help="another; the desktop if left out")
    q.add_argument("--json", action="store_true", help=data)
    q = add("check", cmd_check)
    q.add_argument("names", metavar="NAME[@VERSION]", nargs="*", help="only these themes")
    q.add_argument("--json", action="store_true", help=data)
    q = add("load", cmd_load)
    q.add_argument("names", nargs="+", metavar=some, help=parts)
    q.add_argument("-n", "--dry-run", action="store_true", help="only show what would change")
    q.add_argument("--force", action="store_true", help="load even if something is missing")
    keep = "do not restart the panels when fonts change (their text keeps the old font)"
    q.add_argument("--keep-shell", action="store_true", help=keep)
    for old in ("--only", "--panels"):
        q.add_argument(old, help=argparse.SUPPRESS)
    q.add_argument("--all", action="store_true", help=argparse.SUPPRESS)
    q = add("save", cmd_save)
    q.add_argument("name", metavar="NAME[:PARTS]", help="its name, and the parts to save if not the usual "
                   "ones: backup:all")  # fmt: skip
    q.add_argument("--force", action="store_true", help=argparse.SUPPRESS)  # until 0.1
    for name in ("undo", "redo"):
        add(name, cmd_undo).add_argument("--keep-shell", action="store_true", help=keep)
    q = add("bake", cmd_bake)
    q.add_argument("names", metavar=some, nargs="+", help=f"{parts}; only those are baked then, the others "
                   "stay as they are")  # fmt: skip
    q.add_argument("--name", help="make a theme of that name, instead of a new version")
    q = add("remove", cmd_remove)
    q.add_argument("names", metavar="NAME[@VERSION]", nargs="*", help=f"{one}; all versions if none "
                   "is named")  # fmt: skip
    q.add_argument("--default", action="store_true", help="all default themes")
    q.add_argument("--builtin", dest="default", action="store_true", help=argparse.SUPPRESS)  # until 0.10
    q.add_argument("--force", action="store_true", help="even if something needs them")
    q = add("clean", cmd_clean)
    q.add_argument("--undo", action="store_true", help="delete all steps of undo and redo, too, and what only they needed")
    q.add_argument("-y", "--yes", action="store_true", help="do not ask")
    q = add("export", cmd_export)
    q.add_argument("names", metavar=some, nargs="+", help=parts)
    q.add_argument("--file", help="the file or folder to write to; NAME.retheme by default")
    q.add_argument("--slim", action="store_true", help="a smaller file, without the icons, fonts and so on that "
                   "come from the system's packages")  # fmt: skip
    q.add_argument("--force", action="store_true", help="replace a file of that name")
    for name in ("install", "import"):
        q = add(name, cmd_install)
        q.add_argument("sources", metavar="NAME[@VERSION]|ADDRESS|FILE", nargs="*" if name == "install" else "+",
                       help="a default theme, or a pack: https://example.org/cool.zip, ./cool.tar.gz")  # fmt: skip
        if name == "install":
            q.add_argument("--all", action="store_true", help="all default themes")
            q.add_argument("--list", action="store_true", help="only show the default themes there are")
            q.add_argument("--json", action="store_true", help="the list as JSON, for scripts")
        q.add_argument("--load", action="store_true", help="switch to it afterwards; several go on top of "
                       "each other")  # fmt: skip
        q.add_argument("--name", help="call it something else")
        q.add_argument("-y", "--yes", action="store_true", help="do not ask, even if it has programs")
    q = add("update", cmd_update)
    q.add_argument("names", metavar="NAME", nargs="*", help="only these themes")
    q.add_argument("--app", action="store_true", help="only retheme itself")
    q.add_argument("--themes", action="store_true", help="only the themes")
    q.add_argument("-y", "--yes", action="store_true", help="do not ask, even if there are programs")
    add("config", cmd_config).add_argument("--default", action="store_true",
                                           help="print the file as it is written at first")  # fmt: skip
    add("help", cmd_help).add_argument("topic", nargs="*", help="parts, names, config or a command")
    return p


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    first = next((a for a in argv if not a.startswith("-")), None)
    if first in GONE and argv[0] == first:
        instead = " ".join([GONE[first], *argv[1:]] if argv[1:] else [GONE[first], "--default"])
        raise SystemExit(f"retheme: this is written differently now: retheme {instead}")
    if first and first not in COMMANDS and not {"-h", "--help", "--version"} & set(argv[:1]):
        argv.insert(0, "load")
    args = parser().parse_args(argv or ["list"])
    try:
        if args.command != "help":
            from retheme import migrate

            for line in migrate.run():
                print(line, file=sys.stderr)
        args.run(args)
    except (OSError, ValueError, BusError, store.StoreError) as error:
        raise SystemExit(f"retheme: {error}") from error
