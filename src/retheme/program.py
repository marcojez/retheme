"""Updating retheme itself. Only pipx can do that, and only if it got retheme from its releases."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from urllib.parse import unquote, urlsplit

from retheme import __version__, source

RELEASES = "https://github.com/marcojez/retheme/releases/"
#: always the newest one
LATEST = f"{RELEASES}latest/download/retheme.tar.gz"


class ProgramError(RuntimeError):
    pass


@dataclass(frozen=True)
class Installed:
    """How this retheme came here."""

    #: pipx's name for it, if pipx can update it
    pipx: str = ""
    #: the folder it runs from, if it is somebody's checkout
    folder: str = ""


def installed() -> Installed:
    try:
        text = metadata.distribution("retheme").read_text("direct_url.json")
        origin = json.loads(text or "{}")
    except (metadata.PackageNotFoundError, ValueError):
        origin = {}
    where = str(origin.get("url", ""))
    if where.startswith("file:") and "dir_info" in origin:
        return Installed(folder=unquote(urlsplit(where).path))
    try:
        kept = json.loads((Path(sys.prefix) / "pipx_metadata.json").read_text(encoding="utf-8"))
        address = kept["main_package"]["package_or_url"]
    except (OSError, ValueError, KeyError, TypeError):
        return Installed()
    return Installed(pipx=Path(sys.prefix).name if address == LATEST else "")


def newest() -> str:
    """The number of the newest release."""
    address = source.leads_to(f"{RELEASES}latest")
    found = re.fullmatch(re.escape(RELEASES) + r"tag/v(\d+(?:\.\d+)*)", address)
    if not found:
        raise ProgramError(f"{RELEASES}latest does not say which version is the newest")
    return found[1]


def older(a: str, b: str) -> bool:
    return [int(n) for n in re.findall(r"\d+", a)] < [int(n) for n in re.findall(r"\d+", b)]


def notes(version: str) -> str:
    return f"{RELEASES}tag/v{version}"


def update() -> str:
    """Get the newest version of the program, and return its number. This process goes on being the
    old one."""
    version, here = newest(), installed()
    if not older(__version__, version):
        return __version__
    if here.folder:
        raise ProgramError(f"retheme {version} is out, but this one runs from {here.folder}: update it there")
    if not here.pipx or not shutil.which("pipx"):
        raise ProgramError(f"retheme {version} is out, but this one was not installed in the usual way; to "
                           f"get it: pipx install --force {LATEST}")  # fmt: skip
    out = subprocess.run(["pipx", "upgrade", here.pipx], capture_output=True, text=True, check=False)
    now = _run("--version").stdout.strip()
    if out.returncode or older(now, version):
        raise ProgramError(f"pipx could not update retheme to {version}: {(out.stderr or out.stdout).strip()}")
    return now


def _run(*args: str, **options) -> subprocess.CompletedProcess:
    """The program as it is installed now. -P: not a folder called retheme that happens to be here."""
    return subprocess.run([sys.executable, "-P", "-m", "retheme", *args], check=False,
                          **(options or {"capture_output": True, "text": True}))  # fmt: skip


def go_on(*args: str) -> int:
    """Have the new version do the rest, in this terminal."""
    sys.stdout.flush()
    return _run(*args, stdin=None).returncode
