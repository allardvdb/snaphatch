"""Read and write KEY=value files the way snaphatch-config.sh reads them."""
import os
import re
import tempfile
from pathlib import Path

LINE = re.compile(r"^([A-Z_]+)=(.*)$")


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _quote(value: str) -> str:
    value = re.sub(r"[\r\n\0]+", " ", value)
    # One pair of quotes is stripped when reading, so protect a value's own
    return f'"{value}"' if _unquote(value) != value else value


class ConfFile:
    """Keeps comments, unknown lines and their order. As in the shell scripts,
    the first line with a key counts."""

    def __init__(self, path: Path):
        self.path = Path(path)
        try:
            text = self.path.read_text(encoding="utf-8", errors="surrogateescape")
        except OSError:
            text = ""
        self._lines = text.split("\n")
        if self._lines[-1] == "":
            self._lines.pop()

    @property
    def lines(self) -> tuple[str, ...]:
        return tuple(self._lines)

    def _find(self, key: str) -> int | None:
        for i, line in enumerate(self._lines):
            match = LINE.match(line)
            if match and match[1] == key:
                return i
        return None

    def get(self, key: str, default: str = "") -> str:
        i = self._find(key)
        return default if i is None else _unquote(LINE.match(self._lines[i])[2])

    def get_all(self, key: str) -> list[str]:
        return [_unquote(m[2]) for m in map(LINE.match, self._lines) if m and m[1] == key]

    def set(self, key: str, value: str) -> None:
        line = f"{key}={_quote(value)}"
        i = self._find(key)
        if i is None:
            self._lines.append(line)
        else:
            self._lines[i] = line

    def unset(self, key: str) -> None:
        while (i := self._find(key)) is not None:
            del self._lines[i]

    def save(self) -> None:
        """Replace the file in one step. A new one is private: the settings can
        hold the Paperless token."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # A link, e.g. into a dotfiles folder, stays a link
        target = self.path.resolve()
        mode = target.stat().st_mode & 0o777 if target.exists() else 0o600
        fd, temp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write("".join(line + "\n" for line in self._lines))
            os.chmod(temp, mode)
            os.replace(temp, target)
        except BaseException:
            os.unlink(temp)
            raise
