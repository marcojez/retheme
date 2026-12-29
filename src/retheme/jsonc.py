"""Edit a settings file in JSON with comments, as VS Code has it, leaving the rest as it is.

It looks like a :class:`~retheme.kconfig.KFile` with one group without a name. Values are the
text of the file, comments included. Only the keys at the top are told apart.
"""

from __future__ import annotations

import json
import re
from json.decoder import scanstring
from pathlib import Path

from retheme.kconfig import KFile, write_atomic

_SPACE = re.compile(r"(?:\s+|//[^\n]*|/\*.*?\*/)*", re.S)
_VALUE = re.compile(r'"(?:[^"\\]|\\.)*"|//[^\n]*|/\*.*?\*/|[\[\]{},]|[^"/\[\]{},]+|/', re.S)


class JsonError(ValueError):
    pass


def _skip(text: str, at: int) -> int:
    return _SPACE.match(text, at).end()  # type: ignore[union-attr]


def _end(text: str, at: int) -> int:
    """Where the value that starts here ends."""
    depth, end = 0, at
    for m in _VALUE.finditer(text, at):
        piece = m[0]
        if depth == 0 and piece in (",", "}", "]"):
            return end
        depth += (piece in ("{", "[")) - (piece in ("}", "]"))
        if not piece.startswith(("//", "/*")) and piece.strip():
            end = m.end() - (len(piece) - len(piece.rstrip()))
    raise JsonError("it ends in the middle of a value")


def plain(text: str) -> str:
    """Without comments, and commas after the last one."""
    out = "".join("" if m[0].startswith(("//", "/*")) else m[0] for m in _VALUE.finditer(text))
    pieces = re.split(r'("(?:[^"\\]|\\.)*")', out)
    pieces[::2] = [re.sub(r",(\s*[\]}])", r"\1", p) for p in pieces[::2]]
    return "".join(pieces)


def short(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def read(path: Path) -> KFile | JsonFile | None:
    """A settings file of either kind; None if it is damaged, and better left alone."""
    try:
        return (JsonFile if path.suffix == ".json" else KFile).read(path)
    except (JsonError, UnicodeDecodeError):
        return None


class JsonFile:
    def __init__(self, text: str = "") -> None:
        self._text = text if text[_skip(text, 0):] else text + "{\n}\n"
        self._members()

    @classmethod
    def read(cls, path: Path) -> JsonFile:
        try:
            return cls(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()

    def _members(self) -> list[tuple[str, int, int, int]]:
        """(key, where it starts, where its value starts and ends)."""
        text, out = self._text, []
        at = _skip(text, 0)
        if text[at] != "{":
            raise JsonError("it is no list of settings")
        at = _skip(text, at + 1)
        while at < len(text) and text[at] != "}":
            start = at
            if text[at] != '"':
                raise JsonError(f"a name is expected at {text[at:at + 20]!r}")
            try:
                key, at = scanstring(text, at + 1)
                at = _skip(text, at)
                if text[at] != ":":
                    raise JsonError(f"“{key}” has no value")
                value = _skip(text, at + 1)
                end = _end(text, value)
                json.loads(plain(text[value:end]))
            except (ValueError, IndexError) as error:
                raise JsonError(str(error)) from error
            out.append((key, start, value, end))
            at = _skip(text, end)
            if text[at : at + 1] == ",":
                at = _skip(text, at + 1)
            elif text[at : at + 1] != "}":
                raise JsonError(f"a comma is missing after “{key}”")
        if at >= len(text):
            raise JsonError("it has no end")
        return out

    def groups(self) -> list[str]:
        return [""]

    def items(self, group: str) -> dict[str, str]:
        return {} if group else {k: self._text[a:b] for k, _, a, b in self._members()}

    def get(self, group: str, key: str) -> str | None:
        return self.items(group).get(key)

    def set(self, group: str, key: str, value: str | None) -> None:
        text, members = self._text, self._members()
        found = next((m for m in members if m[0] == key), None)
        first = members[0][1] if members else 0
        line = text[text.rfind("\n", 0, first) + 1 : first] if members else ""
        indent = line if line and not line.strip() else "    "
        if value is None:
            if found:
                self._remove(members, members.index(found))
            return
        new = value  # as it was written, or on one line
        if found:
            self._text = text[: found[2]] + new + text[found[3] :]
            return
        name = json.dumps(key, ensure_ascii=False)
        if members:
            at = members[-1][3]
            self._text = f"{text[:at]},\n{indent}{name}: {new}{text[at:]}"
            return
        at = text.index("{", _skip(text, 0)) + 1
        rest = text[at:] if text[at:].lstrip(" \t").startswith("\n") else "\n" + text[at:].lstrip()
        self._text = f"{text[:at]}\n{indent}{name}: {new}{rest}"

    def _remove(self, members: list[tuple[str, int, int, int]], n: int) -> None:
        text, (_, start, _, end) = self._text, members[n]
        after = _skip(text, end)
        if text[after] == ",":
            end = after + 1
        elif n:  # the last one: the comma before it goes
            before = members[n - 1][3]
            comma = text.index(",", _comments(text, before))
            text = text[:comma] + text[comma + 1 :]
            start, end = start - 1, end - 1
        line = text.rfind("\n", 0, start) + 1
        if not text[line:start].strip():  # its line, if nothing else is on it
            start = line
            if (rest := re.compile(r"[ \t]*\n").match(text, end)) is not None:
                end = rest.end()
            elif line and "//" not in text[text.rfind("\n", 0, line - 1) + 1 : line]:
                start = line - 1  # what follows it goes behind the one before
        self._text = text[:start] + text[end:]

    @staticmethod
    def same(one: str | None, other: str | None) -> bool:
        """Whether two values mean the same."""
        if one is None or other is None:
            return one is other
        return json.loads(plain(one)) == json.loads(plain(other))

    def drop_empty(self, group: str) -> None:
        pass

    def text(self) -> str:
        return self._text

    def write(self, path: Path) -> None:
        write_atomic(path, self._text.encode())


def _comments(text: str, at: int) -> int:
    """Past the comments between a value and its comma."""
    return _skip(text, at)
