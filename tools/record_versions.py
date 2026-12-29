#!/usr/bin/env python3
"""Write down which versions of the built-in themes there have been (data/versions.json).

    tools/record_versions.py              add the themes as they are built now, as "next"
    tools/record_versions.py --release    "next" becomes the version in __init__.py
    tools/record_versions.py --show       only print the themes' hashes

A version from between two releases is dropped again when the theme changes before the release:
nobody has it. Those of releases stay for good. With them, an imported file that says it is a
built-in theme can be told from one that only says so.
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retheme import __version__, install  # noqa: E402
from retheme.theme import themes  # noqa: E402

FILE = ROOT / "src/retheme/data/versions.json"
NEXT = "next"


def built(name: str) -> str:
    t = themes()[name]
    return install.version(t, install.files(t)).digest()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    p.add_argument("--release", action="store_true")
    p.add_argument("--show", action="store_true")
    args = p.parse_args()
    with ProcessPoolExecutor() as pool:
        now = dict(zip(themes(), pool.map(built, themes()), strict=True))
    if args.show:
        print("\n".join(f"{name} {digest}" for name, digest in now.items()))
        return
    record, new = install.record(), 0
    for name, digest in now.items():
        past = {h: r for h, r in record.get(name, {}).items() if r != NEXT or h == digest}
        if digest in past and list(past)[-1] != digest:  # an older one is back
            past[digest] = past.pop(digest)
        new += digest not in past
        past.setdefault(digest, NEXT)
        if args.release:
            past = {h: __version__ if r == NEXT else r for h, r in past.items()}
        record[name] = past
    FILE.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    waiting = sum(NEXT in past.values() for past in record.values())
    print(f"{new} new versions; {waiting} themes changed since the last release")


if __name__ == "__main__":
    main()
