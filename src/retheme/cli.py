"""The ``retheme`` command."""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

from retheme import __version__, paths
from retheme.live import BusError
from retheme.parts import PARTS, USUAL
from retheme.snapshot import Snapshot, plan, plan_files

COMMANDS = ("list", "load", "save", "undo", "delete", "export", "import",
            "install", "uninstall")  # fmt: skip


def _find(name: str) -> Snapshot:
    for folder in (paths.installed(), paths.snapshots()):
        file = folder / name / "snapshot.json"
        if file.exists():
            return Snapshot.load(file)
    from retheme.theme import themes

    if name in themes():
        raise SystemExit(f"retheme: {name} is not installed; run: retheme install {name}")
    raise SystemExit(f"retheme: no theme or snapshot called {name}; see: retheme list")


def _snapshots() -> list[str]:
    return sorted(p.parent.name for p in paths.snapshots().glob("*/snapshot.json"))


def cmd_list(args: argparse.Namespace) -> None:
    from retheme.install import installed
    from retheme.switch import current
    from retheme.theme import themes

    now, have = current(), installed()
    for group in dict.fromkeys(t.group for t in themes().values()):
        print(f"{group} themes")
        for t in themes().values():
            if t.group == group:
                mark = "*" if t.id == now else " "
                note = "" if t.id in have else "  (not installed)"
                print(f" {mark} {t.id:<16}{t.name}{note}")
    names = _snapshots()
    if names:
        print("Snapshots")
        for name in names:
            print(f" {'*' if name == now else ' '} {name:<16}{', '.join(_find(name).has())}")


def cmd_load(args: argparse.Namespace) -> None:
    from retheme.switch import SwitchError, load

    s = _choose(args)
    if args.dry_run:
        changes, files = plan(s)[0], plan_files(s)
        for c in changes:
            print(f"{c.file} [{c.group}] {c.key}: {c.old or '-'} -> {c.new or '-'}")
        for c in files:
            print(f"{c.file}: " + ("removed" if not c.new else "replaced" if c.old else "added"))
        print(f"{len(changes) + len(files)} settings would change")
        return
    try:
        result = load(s, force=args.force, restart=not args.keep_shell)
    except SwitchError as error:
        raise SystemExit(f"retheme: {error}") from None
    for w in result.warnings:
        print(f"warning: {w}", file=sys.stderr)
    print(f"Loaded {s.title} ({len(result.changes)} settings changed). Back: retheme undo")


def _choose(args: argparse.Namespace) -> Snapshot:
    """The snapshot to load, with the parts asked for."""
    s = _find(args.name)
    if args.only:
        s = _only(s, args.only)
    elif not args.all:
        s = s.only(USUAL)
    if args.panels:
        other = _find(args.panels)
        if "panels" not in other.has():
            raise SystemExit(f"retheme: {args.panels} has no panels")
        s = s.with_panels(other)
    return s


def _only(s: Snapshot, parts: str) -> Snapshot:
    wanted = [p.strip() for p in parts.split(",") if p.strip()]
    unknown = [p for p in wanted if p not in PARTS]
    if unknown:
        raise SystemExit(f"retheme: no part called {unknown[0]}; there are {', '.join(PARTS)}")
    lacking = [p for p in wanted if p not in s.has()]
    if lacking:
        raise SystemExit(f"retheme: {s.name} has no {lacking[0]}")
    return s.only(wanted)


def _new_name(name: str, force: bool) -> str:
    """Check a name for a new snapshot."""
    from retheme.theme import themes

    if not re.fullmatch(r"[\w][\w .+-]*", name) or name in COMMANDS:
        raise SystemExit(f"retheme: {name!r} cannot be a snapshot's name")
    if name in themes():
        raise SystemExit(f"retheme: {name} is a theme's name; pick another")
    if (paths.snapshots() / name).exists() and not force:
        raise SystemExit(f"retheme: {name} exists already; replace it with --force")
    return name


def cmd_save(args: argparse.Namespace) -> None:
    from retheme.switch import set_current, take

    _new_name(args.name, args.force)
    s = take(args.name, PARTS)
    s.save(paths.snapshots() / args.name)
    set_current(args.name)
    print(f"Saved the desktop as {args.name}")


def cmd_undo(args: argparse.Namespace) -> None:
    from retheme.switch import SwitchError, undo

    try:
        s, result = undo(restart=not args.keep_shell)
    except SwitchError as error:
        raise SystemExit(f"retheme: {error}") from None
    for w in result.warnings:
        print(f"warning: {w}", file=sys.stderr)
    print(f"Back to {s.title or 'the previous look'} ({len(result.changes)} settings changed)")


def cmd_export(args: argparse.Namespace) -> None:
    from retheme import archive

    s = _find(args.name)
    if s.kind == "theme":
        raise SystemExit(f"retheme: {args.name} is one of retheme's themes, which every retheme "
                         "has; export saves snapshots")  # fmt: skip
    if args.only:
        s = _only(s, args.only)
    file = Path(args.file or f"{args.name}{archive.SUFFIX}")
    if file.is_dir():
        file /= f"{args.name}{archive.SUFFIX}"
    if file.exists() and not args.force:
        raise SystemExit(f"retheme: {file} exists already; replace it with --force")
    try:
        r = archive.export(s, file)
    except archive.ArchiveError as error:
        raise SystemExit(f"retheme: {error}") from None
    print(f"Exported {args.name} to {file} ({r.size / 1e6:.1f} MB): {', '.join(s.has())}")
    _lines("packed", r.packed)
    _lines("retheme's own theme, installed on arrival", r.themes)
    _lines("not packed, as it belongs to the system", r.elsewhere)
    _lines("not packed, as it is not installed", r.missing)


def cmd_import(args: argparse.Namespace) -> None:
    from retheme import archive

    file = Path(args.file)
    try:
        name = _new_name(args.name or archive.describe(file)["name"], args.force)
        r = archive.restore(file, name, replace=args.force)
    except archive.ArchiveError as error:
        raise SystemExit(f"retheme: {error}") from None
    print(f"Imported {name}: {', '.join(_find(name).has())}")
    _lines("added", r.packed)
    _lines("installed retheme's theme", r.themes)
    _lines("kept what was there", r.kept)
    _lines("still needed", r.missing)
    print(f"To use it: retheme load {name}")


def _lines(what: str, items: list[str]) -> None:
    for item in items:
        print(f"  {what}: {item}")


def cmd_delete(args: argparse.Namespace) -> None:
    if args.name not in _snapshots():
        raise SystemExit(f"retheme: no snapshot called {args.name}")
    shutil.rmtree(paths.snapshots() / args.name)
    print(f"Deleted the snapshot {args.name}")


def cmd_install(args: argparse.Namespace) -> None:
    from retheme.install import InstallError, install, installed
    from retheme.switch import current
    from retheme.theme import themes

    known, had = themes(), installed()
    for name in args.names or known:
        if name not in known:
            raise SystemExit(f"retheme: no theme called {name}")
        try:
            print(f"Installed {name} ({install(known[name])} files)")
        except InstallError as error:
            raise SystemExit(f"retheme: {error}") from None
    if (now := current()) in had and now in (args.names or known):
        print(f"{now} is in use: to see what changed, load another theme and then {now} again")


def cmd_uninstall(args: argparse.Namespace) -> None:
    from retheme.install import InstallError, installed, uninstall
    from retheme.switch import current

    for name in args.names or installed():
        if name == current() and not args.force:
            raise SystemExit(f"retheme: {name} is in use; load another look first, or --force")
        try:
            print(f"Removed {name} ({uninstall(name)} files)")
        except InstallError as error:
            raise SystemExit(f"retheme: {error}") from None


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="retheme", description="Switch, save and restore KDE Plasma looks.",
        epilog="“retheme NAME” is short for “retheme load NAME”.",
    )  # fmt: skip
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    def add(name: str, run, text: str) -> argparse.ArgumentParser:
        q = sub.add_parser(name, help=text, description=text)
        q.set_defaults(run=run)
        return q

    add("list", cmd_list, "list themes and snapshots; * marks the one in use")
    q = add("load", cmd_load, "switch to a theme or snapshot")
    q.add_argument("name")
    q.add_argument("-n", "--dry-run", action="store_true", help="only show what would change")
    q.add_argument("--force", action="store_true", help="load even if parts of it are missing")
    which = q.add_mutually_exclusive_group()
    which.add_argument("--all", action="store_true",
                       help="also shortcuts, window behaviour, applications and extra paths")  # fmt: skip
    which.add_argument("--only", metavar="PARTS", help=f"any of {','.join(PARTS)}")
    q.add_argument("--panels", metavar="SNAPSHOT", help="with the panels of another snapshot")
    keep = "do not restart the panels when fonts change (their text keeps the old font)"
    q.add_argument("--keep-shell", action="store_true", help=keep)
    q = add("save", cmd_save, "save the desktop: look, panels, shortcuts, applications")
    q.add_argument("name")
    q.add_argument("--force", action="store_true", help="replace a snapshot of that name")
    q = add("undo", cmd_undo, "go back to the look before the last load")
    q.add_argument("--keep-shell", action="store_true", help=keep)
    q = add("export", cmd_export, "write a snapshot to a file, with the themes and fonts it uses")
    q.add_argument("name")
    q.add_argument("file", nargs="?", help="NAME.retheme by default")
    q.add_argument("--only", metavar="PARTS", help=f"any of {','.join(PARTS)}")
    q.add_argument("--force", action="store_true", help="replace a file of that name")
    q = add("import", cmd_import, "add a snapshot from an exported file (only from people you "
            "trust: themes and panel widgets can contain programs)")  # fmt: skip
    q.add_argument("file")
    q.add_argument("--name", help="call it something else")
    q.add_argument("--force", action="store_true", help="replace a snapshot of that name")
    q = add("delete", cmd_delete, "delete a snapshot")
    q.add_argument("name")
    q = add("install", cmd_install, "build and install themes (all by default)")
    q.add_argument("names", nargs="*")
    q = add("uninstall", cmd_uninstall, "remove installed themes (all by default)")
    q.add_argument("names", nargs="*")
    q.add_argument("--force", action="store_true", help="also remove the one in use")
    return p


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and not argv[0].startswith("-") and argv[0] not in COMMANDS:
        argv.insert(0, "load")
    args = parser().parse_args(argv or ["list"])
    try:
        args.run(args)
    except (OSError, ValueError, BusError) as error:
        raise SystemExit(f"retheme: {error}") from error
