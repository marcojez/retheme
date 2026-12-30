"""The ``retheme`` command."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from retheme import __version__, choose, config, paths, source, store
from retheme.layers import Layer, Ref, plan, plan_files, plan_menu
from retheme.live import BusError
from retheme.parts import SAVED, expand, phrase

COMMANDS = ("list", "status", "show", "versions", "deps", "diff", "check", "load", "save", "undo",
            "remove", "clean", "export", "install", "import", "update", "config", "help")  # fmt: skip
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
    _show().themes(json_=args.json)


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
    print(f"Loaded {s.title} ({len(result.changes)} settings changed). Back: retheme undo")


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
    from retheme.switch import SwitchError, undo

    try:
        s, result = undo(restart=not args.keep_shell)
    except SwitchError as error:
        raise SystemExit(f"retheme: {error}") from None
    for w in result.warnings:
        print(f"warning: {w}", file=sys.stderr)
    print(f"Back to {s.title or 'the previous look'} ({len(result.changes)} settings changed)")


# ------------------------------------------------------------------ saving and moving


def _new_name(name: str) -> str:
    """Check the name for a theme of the user's."""
    if not choose.NAME.fullmatch(name) or name in COMMANDS or name in GONE:
        raise SystemExit(f"retheme: {name!r} cannot be a theme's name")
    here = store.newest(name)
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
        print(f"  from {ref.short}: {phrase(taken)}")


# ------------------------------------------------------------------ removing


def cmd_remove(args: argparse.Namespace) -> None:
    from retheme import compare

    default = [n for n in store.names() if (v := store.newest(n)) and source.is_default(v.origin)]
    names = [*args.names, *(default if args.builtin else ())]
    if not names:
        raise SystemExit("retheme: name the themes to remove, or use --builtin for all "
                         "default themes")  # fmt: skip
    refs: list[Ref] = []
    for text in names:
        name, version, parts = choose.split(text)
        if parts is not None:
            raise SystemExit(f"retheme: only whole themes can be removed; for a theme without "
                             f"some parts: retheme {name}:-{parts}, then save it")  # fmt: skip
        first = choose.find(name, version)
        refs += [first.ref] if version is not None else [v.ref for v in store.versions(name)]
    needed = {r: [w for w in who if w not in {x.short for x in refs}] for r, who in
              store.reasons(compare.always_refs(config.read())).items() if r in refs}  # fmt: skip
    blocked = {r: who for r, who in needed.items() if who}
    if blocked and not args.force:
        lines = [f"  {r.short} is needed by {', '.join(who)}" for r, who in blocked.items()]
        raise SystemExit("retheme: nothing was removed\n" + "\n".join(lines) +
                         "\nRemove them anyway with --force")  # fmt: skip
    store.remove(refs)
    for name in dict.fromkeys(r.name for r in refs):
        gone = [r.short for r in refs if r.name == name]
        print(f"Removed {name}" if not store.newest(name) else f"Removed {', '.join(gone)}")


def cmd_clean(args: argparse.Namespace) -> None:
    from retheme import compare, migrate

    idle = compare.unneeded(compare.always_refs(config.read()))
    old = migrate.kept()
    if not idle and not old.exists():
        print("There is nothing to clean up")
        return
    size = 0
    for v in idle:
        weight = _size(v.folder) if v.folder else 0
        size += weight
        print(f"  {v.ref.short}  {v.date[:10]}  {weight / 1e6:.1f} MB")
    if old.exists():
        size += _size(old)
        print(f"  {old}: your snapshots as retheme 0.1 kept them")
    print(f"Nothing needs these ({size / 1e6:.1f} MB).")
    if not args.yes:
        if not sys.stdin.isatty():
            raise SystemExit("retheme: to delete them, add --yes")
        if input("Delete them? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing was deleted")
            return
    store.remove([v.ref for v in idle])
    shutil.rmtree(old, ignore_errors=True)
    print(f"Deleted {store.count(len(idle), 'version')}")


def _size(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


# ------------------------------------------------------------------ moving


def cmd_export(args: argparse.Namespace) -> None:
    from retheme.archive import SUFFIX, ArchiveError, export

    names, target = list(args.names), args.file
    if target is None and len(names) > 1 and _is_target(names[-1]):
        target = names.pop()  # as in "export mine FOLDER"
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
        report = export(chosen, file)
    except ArchiveError as error:
        raise SystemExit(f"retheme: {error}") from None
    parts = list(dict.fromkeys(p for v in chosen for p in v.parts))
    _tell(f"Exported {', '.join(v.ref.short for v in chosen)} to {file} ({report.size / 1e6:.1f} MB)", (
        ("parts", [phrase(parts)]), ("with the themes it depends on", report.themes),
        ("packed", report.packed),
        ("not packed, from the system", report.elsewhere),
        ("not packed, not installed here either", report.missing),
    ))  # fmt: skip
    private = [p for p in parts if p.startswith(("apps.", "launchers.")) or p in ("extra", "widgets")]
    if private:
        print(f"Before you share it: it has settings of your own ({phrase(private)})")
    print("To add it on another computer: retheme install FILE, or retheme import FILE")


def _is_target(text: str) -> bool:
    return "/" in text or text.endswith((".tar.gz", ".tgz", ".retheme", ".zip")) or Path(text).is_dir()


# ------------------------------------------------------------------ getting themes


def cmd_install(args: argparse.Namespace) -> None:
    def work(fetcher) -> None:
        if args.name is not None and len(args.sources) != 1:
            raise SystemExit("retheme: --name is for a single theme")
        name = _free_name(args.name) if args.name is not None else None
        for wanted in args.sources:
            fetcher.get(wanted, name)
        for entry in () if args.sources else list(fetcher.index.values()):
            fetcher.from_index(entry)

    _fetch(args, work)


def cmd_update(args: argparse.Namespace) -> None:
    def work(fetcher) -> None:
        names = args.names or [n for n in store.names() if (v := store.newest(n))
                               and source.is_address(v.origin)]  # fmt: skip
        if not names:
            print("None of your themes came from the web. To get some: retheme install")
        fetcher.update(names)

    _fetch(args, work)


def _free_name(name: str) -> str:
    if not choose.NAME.fullmatch(name) or name in COMMANDS or name in GONE:
        raise SystemExit(f"retheme: {name!r} cannot be a theme's name")
    return name


def _fetch(args: argparse.Namespace, work) -> None:
    from retheme import state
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
    fetcher = Fetcher(settings, ask, lambda text: print(text, flush=True))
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
        if v and len(result.reports) == 1:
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
        if top and top.hash != ref.hash and any(r.name == ref.name for x in result.reports for r in x.main):
            print(f"The desktop still has {ref.short}; for the new version: retheme {ref.name}")
    if failed:
        raise SystemExit(f"retheme: {failed}")
    if result.refused:
        raise SystemExit(1)


def _tell(first: str, lists) -> None:
    print(first)
    for title, items in lists:
        if items:
            print(f"  {title}:")
            for item in items:
                print(f"    {item}")


# ------------------------------------------------------------------ the command line

ABOUT = {
    "list": "list all themes; * marks the one in use",
    "status": "show which part of the desktop came from which theme, and what changed since",
    "show": "show what is in a theme, and where it is from",
    "versions": "list the versions of a theme, and what changed in each",
    "deps": "show which other themes a theme depends on, or which depend on it",
    "diff": "show how two themes differ, or a theme and the desktop now",
    "check": "look for problems in themes and in the configuration, and say what to do",
    "load": "switch to a theme, or to several on top of each other",
    "save": "save the desktop as a theme, or as a new version of one",
    "undo": "go back to before the last load",
    "remove": "remove a theme, or one version of it, unless something needs it",
    "clean": "delete old versions that nothing needs",
    "export": "write themes to a file, with the icons and fonts they use; install reads it",
    "install": "get themes: by name from the default repository, from an address or from a file; all "
               "default ones if none is named",
    "import": "the same as install, to go with export",
    "update": "get newer versions of the themes you installed",
    "config": "check the configuration, and show what its rules do",
    "help": "explain parts, names, the configuration or a command",
}  # fmt: skip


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
    add("list", cmd_list).add_argument("--json", action="store_true", help=data)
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
    q = add("undo", cmd_undo)
    q.add_argument("--keep-shell", action="store_true", help=keep)
    q = add("remove", cmd_remove)
    q.add_argument("names", metavar="NAME[@VERSION]", nargs="*", help=f"{one}; all versions if none "
                   "is named")  # fmt: skip
    q.add_argument("--builtin", action="store_true", help="all default themes")
    q.add_argument("--force", action="store_true", help="even if something needs them")
    q = add("clean", cmd_clean)
    q.add_argument("-y", "--yes", action="store_true", help="do not ask")
    q = add("export", cmd_export)
    q.add_argument("names", metavar=some, nargs="+", help=parts)
    q.add_argument("--file", help="the file or folder to write to; NAME.retheme by default")
    q.add_argument("--force", action="store_true", help="replace a file of that name")
    for name in ("install", "import"):
        q = add(name, cmd_install)
        q.add_argument("sources", metavar="NAME[@VERSION]|ADDRESS|FILE", nargs="*" if name == "install" else "+",
                       help="a default theme, or a pack: https://example.org/cool.zip, ./cool.tar.gz")  # fmt: skip
        q.add_argument("--name", help="call it something else")
        q.add_argument("-y", "--yes", action="store_true", help="do not ask, even if it has programs")
    q = add("update", cmd_update)
    q.add_argument("names", metavar="NAME", nargs="*", help="only these themes")
    q.add_argument("-y", "--yes", action="store_true", help="do not ask, even if there are programs")
    add("config", cmd_config).add_argument("--default", action="store_true",
                                           help="print the file as it is written at first")  # fmt: skip
    add("help", cmd_help).add_argument("topic", nargs="*", help="parts, names, config or a command")
    return p


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    first = next((a for a in argv if not a.startswith("-")), None)
    if first in GONE and argv[0] == first:
        instead = " ".join([GONE[first], *argv[1:]] if argv[1:] else [GONE[first], "--builtin"])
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
