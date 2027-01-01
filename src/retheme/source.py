"""Where themes come from: their origins, the default repository's index, and downloads.

An origin is ``snapshot`` (saved here), the address a theme was installed from, ``file:NAME``, or
``retheme`` for what is built into it. The rules are in ``docs/packs.md``.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from retheme import __version__, paths
from retheme.kconfig import write_atomic

SNAPSHOT = "snapshot"
BUILT_IN = "retheme"  # part of it: so far only tweaks are, see :mod:`retheme.tweaks`
FILE = "file:"
#: The default themes: what is below this address. No more of the repository than its releases:
#: next to them GitHub has files that anyone can add, from forks and in issues.
HOME = "https://github.com/marcojez/retheme-default-themes/releases/"
REPOSITORY = f"{HOME}latest/download/"
INDEX = "index.json"
SUFFIX = ".tar.gz"
#: the newest form of ``index.json`` this retheme can read
FORMAT = 1
LARGEST = 1 << 30  # bytes, for one pack
PATIENCE = 30  # seconds without an answer


class SourceError(RuntimeError):
    pass


# ------------------------------------------------------------------ origins


def is_address(text: str) -> bool:
    return bool(re.match(r"https?://", text, re.IGNORECASE))


def is_default(origin: str) -> bool:
    """Whether a theme is one of the default themes."""
    return origin.startswith(HOME)


def standard(name: str) -> str:
    """The origin of a default theme."""
    return f"{REPOSITORY}{name}{SUFFIX}"


def modern(origin: str, name: str) -> str:
    """An origin as retheme 0.2 wrote it, in today's form."""
    return {"builtin": standard(name), "imported": FILE}.get(origin, origin)


def of_file(file: Path) -> str:
    """Without the folder, which may contain the user's name."""
    return f"{FILE}{file.name}"


def words(origin: str) -> str:
    if origin == SNAPSHOT:
        return "saved here"
    if origin == BUILT_IN:
        return "built into retheme"
    if is_default(origin):
        return "default theme"
    if is_address(origin):
        return f"from {urlsplit(origin).hostname}"
    name = origin.removeprefix(FILE)
    return f"from the file {name}" if name else "from a file"


# ------------------------------------------------------------------ downloading


class _Careful(urllib.request.HTTPRedirectHandler):
    """Follows redirections, but not from an encrypted address to one that is not."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.full_url.startswith("https:") and not newurl.startswith("https:"):
            raise SourceError(f"{req.full_url} leads to {newurl}, which is not encrypted")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(address: str):
    where = urlsplit(address)
    if where.scheme.lower() not in ("http", "https") or not where.hostname:
        raise SourceError(f"{address} is no address retheme can use")
    if ".." in unquote(where.path).split("/"):
        raise SourceError(f"{address}: an address with .. in it could lead anywhere")
    request = urllib.request.Request(address, headers={"User-Agent": f"retheme/{__version__}"})
    try:
        return urllib.request.build_opener(_Careful).open(request, timeout=PATIENCE)
    except urllib.error.HTTPError as error:
        reason = "there is nothing at that address" if error.code == 404 else f"error {error.code}"
        raise SourceError(f"{address}: {reason}") from None
    except (OSError, ValueError) as error:
        raise SourceError(f"{address}: {getattr(error, 'reason', error)}") from None


def leads_to(address: str) -> str:
    """Where an address redirects to in the end."""
    with _open(address) as reply:
        return reply.url


def download(address: str, target: Path, sha256: str | None = None) -> int:
    """Fetch a pack to ``target`` and return its size. Nothing is left there if it fails."""
    done, check = 0, hashlib.sha256()
    try:
        with _open(address) as reply, target.open("wb") as out:
            while chunk := reply.read(1 << 16):
                done += len(chunk)
                if done > LARGEST:
                    raise SourceError(f"{address} is larger than {LARGEST >> 20} MB")
                check.update(chunk)
                out.write(chunk)
            if (length := reply.headers.get("Content-Length")) and int(length) != done:
                raise SourceError(f"{address}: the connection broke off")
        if sha256 and check.hexdigest() != sha256:
            raise SourceError(f"{address} is not the file that the index describes")
    except BaseException as error:
        target.unlink(missing_ok=True)
        if isinstance(error, OSError):
            raise SourceError(f"{address}: {error}") from None
        raise
    return done


# ------------------------------------------------------------------ the index


@dataclass(frozen=True)
class Pack:
    """One version of a theme in the repository."""

    name: str
    version: str
    address: str
    sha256: str
    size: int = 0
    #: icons and fonts in it, by portable name. They are not part of the version
    assets: tuple[str, ...] = ()


@dataclass(frozen=True)
class Entry:
    """A theme in the repository, with its newest version first."""

    name: str
    title: str
    group: str
    packs: tuple[Pack, ...] = field(default=())

    def find(self, version: str | None) -> Pack:
        if not version:
            return self.packs[0]
        fits = [p for p in self.packs if p.version.startswith(version.lower())]
        if len(version) < 4 or len(fits) != 1:
            raise SourceError(f"{self.name}: " + (
                "a version needs at least 4 characters" if len(version) < 4 else
                f"{version} fits several versions" if fits else f"there is no version {version}"))  # fmt: skip
        return fits[0]


def index(repository: str) -> dict[str, Entry]:
    """What the repository has, by name."""
    address = urljoin(repository, INDEX)
    with _open(address) as reply:
        text = reply.read(LARGEST >> 6)
    try:
        data = json.loads(text)
        found = parse(data, address)
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise SourceError(f"{address} is not an index of themes ({error})") from None
    write_atomic(_kept(), json.dumps(data | {"address": address}, ensure_ascii=False).encode())
    return found


def _kept() -> Path:
    return paths.data() / "retheme" / INDEX


def known() -> dict[str, Entry]:
    """The repository's themes, as of the last time anyone looked."""
    try:
        data = json.loads(_kept().read_text(encoding="utf-8"))
        return parse(data, data["address"])
    except (OSError, SourceError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def parse(data: Mapping, address: str) -> dict[str, Entry]:
    if data["format"] > FORMAT:
        raise SourceError(f"{address} needs a newer retheme")
    out = {}
    for name, about in data["themes"].items():
        packs = tuple(
            Pack(name, _hash(p["version"]), urljoin(address, p["file"]), _hash(p["sha256"]),
                 int(p.get("size", 0)), tuple(map(str, p.get("assets", ())))) for p in about["packs"]
        )  # fmt: skip
        if not packs:
            raise ValueError(f"{name} has no pack")
        out[name] = Entry(name, str(about.get("title", name)), str(about.get("group", "")), packs)
    return out


def _hash(text: str) -> str:
    if not re.fullmatch("[0-9a-f]{64}", text):
        raise ValueError(f"{text!r} is no SHA-256")
    return text
