"""Edit KDE's configuration files key by key, leaving every other line as it is.

Groups are named by what stands between a header's outer brackets, so the nested
``[Colors:Header][Inactive]`` is ``Colors:Header][Inactive``. Keys may carry options
(``Image[$e]``) or a language (``Name[it]``): a key with options is the same key, a
translated one is not.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

_OPTIONS = re.compile(r"^(?P<name>.*?)(?P<options>(\[\$[a-zA-Z]+\])*)$")


def base_name(raw_key: str) -> str:
    """The key without its ``[$...]`` options."""
    match = _OPTIONS.match(raw_key)
    return match["name"] if match else raw_key


class KFile:
    def __init__(self, text: str = "") -> None:
        # each group: its header line (None for the lines before the first), then its lines
        self._groups: list[tuple[str | None, list[str]]] = [(None, [])]
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]") and "=" not in stripped:
                self._groups.append((stripped[1:-1], []))
            else:
                self._groups[-1][1].append(line)

    @classmethod
    def read(cls, path: Path) -> KFile:
        try:
            return cls(path.read_text(encoding="utf-8", errors="surrogateescape"))
        except FileNotFoundError:
            return cls()

    @staticmethod
    def _split(line: str) -> tuple[str, str] | None:
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            return None
        key, value = line.split("=", 1)
        return key.strip(), value.strip()

    def groups(self) -> list[str]:
        seen = dict.fromkeys(name for name, _ in self._groups if name is not None)
        return list(seen)

    def items(self, group: str) -> dict[str, str]:
        """Raw keys (options included) and values; empty for a missing group."""
        out: dict[str, str] = {}
        for name, lines in self._groups:
            if name == group:
                out.update(pair for pair in map(self._split, lines) if pair)
        return out

    def get(self, group: str, key: str) -> str | None:
        return next((v for k, v in self.items(group).items() if base_name(k) == base_name(key)),
                    None)  # fmt: skip

    def set(self, group: str, key: str, value: str | None) -> None:
        """Set a key (``key`` may carry options); None removes it."""
        wanted, done = base_name(key), False
        for name, lines in self._groups:
            if name != group:
                continue
            for i in reversed(range(len(lines))):
                pair = self._split(lines[i])
                if pair and base_name(pair[0]) == wanted:
                    if value is None or done:
                        del lines[i]
                    else:
                        lines[i], done = f"{key}={value}", True
        if value is None or done:
            return
        for name, lines in self._groups:
            if name == group:
                at = len(lines)
                while at and not lines[at - 1].strip():
                    at -= 1
                lines.insert(at, f"{key}={value}")
                return
        last = self._groups[-1][1]
        if (self._groups[-1][0] is not None or last) and (not last or last[-1].strip()):
            last.append("")
        self._groups.append((group, [f"{key}={value}"]))

    @staticmethod
    def same(one: str | None, other: str | None) -> bool:
        return one == other

    def drop_empty(self, group: str) -> None:
        """Remove the group's header if nothing is left in it."""
        self._groups = [
            (name, lines) for name, lines in self._groups
            if name != group or any(line.strip() for line in lines)
        ]  # fmt: skip

    def text(self) -> str:
        out: list[str] = []
        for name, lines in self._groups:
            if name is not None:
                out.append(f"[{name}]")
            out += lines
        return "\n".join(out) + "\n" if out else ""

    def write(self, path: Path) -> None:
        write_atomic(path, self.text().encode("utf-8", errors="surrogateescape"))


def write_atomic(path: Path, content: bytes) -> None:
    """Replace a file in one step, keeping its permissions and following a symlink."""
    target = path.resolve() if path.is_symlink() else path
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = target.stat().st_mode & 0o777 if target.exists() else 0o644
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
