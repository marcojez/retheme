"""The ``retheme`` command."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from retheme import __version__, choose, config, paths
from retheme.layers import Layer, plan, plan_files, plan_menu
from retheme.live import BusError
from retheme.parts import phrase

COMMANDS = ("list", "status", "show", "load", "save", "undo", "delete", "export", "import",
            "config", "install", "uninstall", "help")  # fmt: skip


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
    name, parts = choose.split(args.name)
    installed = name in choose.folders()
    if installed or name not in themes():
        chosen = choose.choose(args.name, config.read())
        whole = chosen.layer if parts is not None else choose.find(name)
    else:
        whole = manifest(themes()[name])
        whole = whole.only(choose.pick(parts, whole.parts)) if parts is not None else whole
        chosen = choose.Chosen(args.name, whole, parts is not None)
    show.theme(chosen, whole=whole, installed=installed, json_=args.json)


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
        result = load(s, force=args.force, restart=not args.keep_shell)
    except SwitchError as error:
        raise SystemExit(f"retheme: {error}") from None
    for w in result.warnings:
        print(f"warning: {w}", file=sys.stderr)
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


def _new_name(name: str, force: bool) -> str:
    """Check the name for a new theme."""
    from retheme.theme import themes

    if not choose.NAME.fullmatch(name) or name in COMMANDS:
        raise SystemExit(f"retheme: {name!r} cannot be a theme's name")
    if name in themes():
        raise SystemExit(f"retheme: {name} comes with retheme and cannot be changed; pick another "
                         "name")  # fmt: skip
    if (paths.snapshots() / name).exists() and not force:
        raise SystemExit(f"retheme: {name} exists already; replace it with --force")
    return name


def cmd_save(args: argparse.Namespace) -> None:
    from retheme.parts import PARTS
    from retheme.switch import set_loaded, take

    text, parts = choose.split(args.name)
    name = _new_name(text, args.force)
    _ensure_config()
    settings = config.read()
    wanted = (choose.pick(parts, PARTS) if parts is not None
              else settings.chosen("save", name, "snapshot", PARTS))  # fmt: skip
    s = take(name, wanted)
    if not s.parts:
        raise SystemExit("retheme: there is nothing to save")
    s.save(paths.snapshots() / name)
    set_loaded(dict.fromkeys(s.parts, name))
    print(f"Saved the desktop as {name}: {phrase(s.parts)}")


def cmd_delete(args: argparse.Namespace) -> None:
    folder = paths.snapshots() / args.name
    if args.name not in choose.folders() or not folder.is_dir():
        raise SystemExit(f"retheme: no saved or imported theme called {args.name}")
    if args.name in (choose.split(text)[0] for text in config.read().always):
        raise SystemExit(f"retheme: {args.name} is in “always” in {config.file()}; take it out first")
    shutil.rmtree(folder)
    print(f"Deleted {args.name}")


def cmd_export(args: argparse.Namespace) -> None:
    from retheme.archive import SUFFIX, ArchiveError, export

    name, parts = choose.split(args.name)
    s = choose.find(name)
    if s.origin == "builtin":
        raise SystemExit(f"retheme: {name} comes with retheme; save your desktop first, or run "
                         f"“retheme install {name}” on the other computer")  # fmt: skip
    if parts is not None:
        s = choose.choose(args.name, config.read()).layer
    file = Path(args.file or f"{name}{SUFFIX}")
    if file.is_dir():
        file /= f"{name}{SUFFIX}"
    if file.exists() and not args.force:
        raise SystemExit(f"retheme: {file} exists already; replace it with --force")
    try:
        report = export(s, file)
    except ArchiveError as error:
        raise SystemExit(f"retheme: {error}") from None
    _tell(f"Exported {name} to {file} ({report.size / 1e6:.1f} MB)", (
        ("parts", [phrase(s.parts)]), ("packed", report.packed),
        ("retheme's own, installed on arrival", report.themes),
        ("not packed, from the system", report.elsewhere),
        ("not packed, not installed here either", report.missing),
    ))  # fmt: skip
    private = [p for p in s.parts if p.startswith(("apps.", "launchers.")) or p in ("extra", "widgets")]
    if private:
        print(f"Before you share it: it has settings of your own ({phrase(private)})")


def cmd_import(args: argparse.Namespace) -> None:
    from retheme.archive import ArchiveError, describe, restore

    file = Path(args.file)
    try:
        name = _new_name(args.name or str(describe(file)["name"]), args.force)
        report = restore(file, name, replace=args.force)
    except ArchiveError as error:
        raise SystemExit(f"retheme: {error}") from None
    s = choose.find(name)
    _tell(f"Imported {name}. Load it with: retheme load {name}", (
        ("parts", [phrase(s.parts)]), ("added", report.packed), ("installed", report.themes),
        ("was here already", report.kept), ("still missing", report.missing),
        ("came from its system's packages", report.elsewhere if report.missing else []),
    ))  # fmt: skip
    more = [p for p in s.parts if not p.startswith("look.")]
    if more:
        print(f"It changes more than the look; only that: retheme {name}:look")


def _tell(first: str, lists) -> None:
    print(first)
    for title, items in lists:
        if items:
            print(f"  {title}:")
            for item in items:
                print(f"    {item}")


# ------------------------------------------------------------------ retheme's own themes


def cmd_install(args: argparse.Namespace) -> None:
    from retheme.install import InstallError, install, installed
    from retheme.switch import loaded
    from retheme.theme import themes

    _ensure_config()
    known, had = themes(), installed()
    for name in args.names or known:
        if name not in known:
            raise SystemExit(f"retheme: no theme called {name}")
        try:
            print(f"Installed {name} ({install(known[name])} files)")
        except InstallError as error:
            raise SystemExit(f"retheme: {error}") from None
    for now in dict.fromkeys(loaded().values()):
        if now in had and now in (args.names or known):
            print(f"{now} is in use: to see what changed, load another theme and then {now} again")


def cmd_uninstall(args: argparse.Namespace) -> None:
    from retheme.install import InstallError, installed, uninstall
    from retheme.switch import loaded

    for name in args.names or installed():
        if name in loaded().values() and not args.force:
            raise SystemExit(f"retheme: {name} is in use; load another look first, or --force")
        try:
            print(f"Removed {name} ({uninstall(name)} files)")
        except InstallError as error:
            raise SystemExit(f"retheme: {error}") from None


# ------------------------------------------------------------------ the command line

ABOUT = {
    "list": "list all themes; * marks the one in use",
    "status": "show which part of the desktop came from which theme, and what changed since",
    "show": "show what is in a theme, and what is wrong with it",
    "load": "switch to a theme, or to several on top of each other",
    "save": "save the desktop as a theme",
    "undo": "go back to before the last load",
    "delete": "delete a saved or imported theme",
    "export": "write a theme to a file, with the icons and fonts it uses",
    "import": "add a theme from an exported file (only from people you trust: themes and panel "
              "widgets can contain programs)",
    "config": "check the configuration, and show what its rules do",
    "install": "build and install retheme's own themes (all by default)",
    "uninstall": "remove retheme's own themes (all by default)",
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
    some = "NAME[:PARTS]"
    parts = "a theme, or some of its parts: win95:look.icons (see: retheme help names)"
    add("list", cmd_list).add_argument("--json", action="store_true", help=data)
    add("status", cmd_status).add_argument("--json", action="store_true", help=data)
    q = add("show", cmd_show)
    q.add_argument("name", metavar=some, help=parts)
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
    q.add_argument("name", metavar=some, help="its name, and the parts to save if not the usual "
                   "ones: backup:all")  # fmt: skip
    q.add_argument("--force", action="store_true", help="replace a theme of that name")
    q = add("undo", cmd_undo)
    q.add_argument("--keep-shell", action="store_true", help=keep)
    add("delete", cmd_delete).add_argument("name")
    q = add("export", cmd_export)
    q.add_argument("name", metavar=some, help=parts)
    q.add_argument("file", nargs="?", help="NAME.retheme by default")
    q.add_argument("--force", action="store_true", help="replace a file of that name")
    q = add("import", cmd_import)
    q.add_argument("file")
    q.add_argument("--name", help="call it something else")
    q.add_argument("--force", action="store_true", help="replace a theme of that name")
    add("config", cmd_config).add_argument("--default", action="store_true",
                                           help="print the file as it is written at first")  # fmt: skip
    add("install", cmd_install).add_argument("names", nargs="*")
    q = add("uninstall", cmd_uninstall)
    q.add_argument("names", nargs="*")
    q.add_argument("--force", action="store_true", help="also remove those in use")
    add("help", cmd_help).add_argument("topic", nargs="*", help="parts, names, config or a command")
    return p


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    first = next((a for a in argv if not a.startswith("-")), None)
    if first and first not in COMMANDS and not {"-h", "--help", "--version"} & set(argv[:1]):
        argv.insert(0, "load")
    args = parser().parse_args(argv or ["list"])
    try:
        args.run(args)
    except (OSError, ValueError, BusError) as error:
        raise SystemExit(f"retheme: {error}") from error
