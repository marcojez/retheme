"""The ``retheme`` command."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from retheme import __version__, choose, config, paths, store
from retheme.layers import Layer, Ref, plan, plan_files, plan_menu
from retheme.live import BusError
from retheme.parts import phrase

COMMANDS = ("list", "status", "show", "versions", "deps", "diff", "check", "load", "save", "undo",
            "remove", "clean", "export", "import", "config", "install", "help")  # fmt: skip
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
    from retheme.install import manifest
    from retheme.theme import themes

    show = _show()
    name, _, parts = choose.split(args.name)
    installed = store.newest(name) is not None
    left_out: list[str] = []
    if installed or name not in themes():
        v = _version(args.name)
        if parts is None:
            left_out = choose.choose(args.name, config.read()).left_out
    else:
        v = manifest(themes()[name])
        v = v.only(choose.only(name, parts, v.parts)) if parts is not None else v
    show.theme(v, left_out=left_out, installed=installed, json_=args.json)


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
            print(f"  left out: {phrase(c.left_out)}, by the configuration "
                  f"({'; '.join(map(str, c.rules))})")  # fmt: skip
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
    from retheme.theme import themes

    if not choose.NAME.fullmatch(name) or name in COMMANDS or name in GONE:
        raise SystemExit(f"retheme: {name!r} cannot be a theme's name")
    if name in themes():
        raise SystemExit(f"retheme: {name} comes with retheme and cannot be changed; pick another "
                         "name")  # fmt: skip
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
    from retheme.install import installed

    names = [*args.names, *(installed() if args.builtin else ())]
    if not names:
        raise SystemExit("retheme: name the themes to remove, or use --builtin for all of "
                         "retheme's own")  # fmt: skip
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

    v = _version(args.name)
    file = Path(args.file or f"{v.name}{SUFFIX}")
    if file.is_dir():
        file /= f"{v.name}{SUFFIX}"
    if file.exists() and not args.force:
        raise SystemExit(f"retheme: {file} exists already; replace it with --force")
    try:
        report = export(v, file)
    except ArchiveError as error:
        raise SystemExit(f"retheme: {error}") from None
    _tell(f"Exported {v.ref.short} to {file} ({report.size / 1e6:.1f} MB)", (
        ("parts", [phrase(v.parts)]), ("with the themes it depends on", report.themes),
        ("packed", report.packed),
        ("not packed, from the system", report.elsewhere),
        ("not packed, not installed here either", report.missing),
    ))  # fmt: skip
    private = [p for p in v.parts if p.startswith(("apps.", "launchers.")) or p in ("extra", "widgets")]
    if private:
        print(f"Before you share it: it has settings of your own ({phrase(private)})")


def cmd_import(args: argparse.Namespace) -> None:
    from retheme.archive import ArchiveError, restore

    try:
        report = restore(Path(args.file), _new_name(args.name) if args.name else None)
    except (ArchiveError, store.StoreError) as error:
        raise SystemExit(f"retheme: {error}") from None
    v = store.get(Ref.parse(report.version))
    if v is None:
        raise SystemExit(f"retheme: {args.file} could not be imported")
    _tell(f"Imported {v.ref.short}. Load it with: retheme {v.name}", (
        ("parts", [phrase(v.parts)]), ("themes it depends on", report.themes),
        ("added", report.packed), ("was here already", report.kept), ("note", report.notes),
        ("still missing", report.missing),
        ("came from its system's packages", report.elsewhere if report.missing else []),
    ))  # fmt: skip
    if store.newest(v.name) != v and (top := store.newest(v.name)) and top.hash != v.hash:
        print(f"A newer version is here already ({top.ref.short}); for this one: retheme {v.ref.short}")
    if any(not p.startswith("look.") for p in v.parts) and v.origin != "builtin":
        print(f"It changes more than the look; only that: retheme {v.name}:look")


def _tell(first: str, lists) -> None:
    print(first)
    for title, items in lists:
        if items:
            print(f"  {title}:")
            for item in items:
                print(f"    {item}")


# ------------------------------------------------------------------ retheme's own themes


def cmd_install(args: argparse.Namespace) -> None:
    from retheme import state
    from retheme.install import build, install
    from retheme.theme import themes

    _ensure_config()
    known = themes()
    for name in args.names:
        if name not in known:
            raise SystemExit(f"retheme: no theme called {name}")
    names = args.names or list(known)
    for name, content in build(names):
        try:
            v, new = install(known[name], content)
        except store.StoreError as error:
            raise SystemExit(f"retheme: {error}") from None
        print(f"Installed {v.ref.short}" if new else f"{v.ref.short} is up to date")
    store.tidy()
    for ref in {Ref.parse(r) for r in state.loaded().values()}:
        top = store.newest(ref.name)
        if ref.name in names and top and top.hash != ref.hash:
            print(f"The desktop still has {ref.short}; for the new version: retheme {ref.name}")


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
    "export": "write a theme to a file, with the icons and fonts it uses",
    "import": "add a theme from an exported file (only from people you trust: themes and panel "
              "widgets can contain programs)",
    "config": "check the configuration, and show what its rules do",
    "install": "build and install retheme's own themes (all by default)",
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
    q.add_argument("--builtin", action="store_true", help="all of retheme's own themes")
    q.add_argument("--force", action="store_true", help="even if something needs them")
    q = add("clean", cmd_clean)
    q.add_argument("-y", "--yes", action="store_true", help="do not ask")
    q = add("export", cmd_export)
    q.add_argument("name", metavar=some, help=parts)
    q.add_argument("file", nargs="?", help="NAME.retheme by default")
    q.add_argument("--force", action="store_true", help="replace a file of that name")
    q = add("import", cmd_import)
    q.add_argument("file")
    q.add_argument("--name", help="call it something else")
    add("config", cmd_config).add_argument("--default", action="store_true",
                                           help="print the file as it is written at first")  # fmt: skip
    add("install", cmd_install).add_argument("names", nargs="*")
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
