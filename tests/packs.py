"""Real themes for the tests, without their pictures. The packs are made by retheme-default-themes
(tools/test_packs.py)."""

import tarfile
from functools import cache
from pathlib import Path

from retheme import store
from retheme.layers import Layer

FOLDER = Path(__file__).parent / "packs"
NAMES = tuple(sorted(f.name.removesuffix(".tar.gz") for f in FOLDER.glob("*.tar.gz")))


@cache
def _read(name: str) -> tuple[str, dict[str, bytes]]:
    text, version, found = "", "", {}
    with tarfile.open(FOLDER / f"{name}.tar.gz") as tar:
        for member in tar:
            _, *inside = member.name.split("/")
            if inside[2:] == ["theme.json"]:
                version, text = inside[1], tar.extractfile(member).read().decode()
            elif inside[2:3] == ["kde"]:
                found["/".join(inside[3:])] = tar.extractfile(member).read()
    mark = f"-{version[:7]}"
    return text, {n.replace(mark, "-@VERSION@"): c.replace(mark.encode(), b"-@VERSION@")
                  for n, c in found.items()}  # fmt: skip


def theme(name: str) -> Layer:
    """Before it has a version, with a mark in its place."""
    layer = Layer.parse(_read(name)[0])
    layer.date = ""
    return layer


def files(name: str) -> dict[str, bytes]:
    return dict(_read(name)[1])


def install(name: str, changed: dict[str, bytes] | None = None) -> tuple[Layer, bool]:
    """``changed``: files that are different, for another version."""
    return store.put(theme(name), files(name) | (changed or {}))


NEW_PROFILE = {"data/konsole/Retheme-win95.profile": b"[Appearance]\nFont=New,9\n\n[General]\nName=New\n"}
