"""The saves a toolbox command is given: ``label=path``, oldest first, each opened once.

A save is named on the command line as

    label=path/to/save.ck3      a label of your choosing (the column's heading)
    path/to/save.ck3            the label is the file's name, shortened
    @name   or   label=@name    a path looked up by name in a saves file

The saves file (``--saves FILE``, else ``$CK3_SAVES_FILE``) is TOML: a table ``[saves]`` of ``name = "path"``. A
relative path in it is taken from the file's own folder; ``~`` is the home folder. It exists so the long paths of a
campaign's saves are typed once.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from .. import savefile
from ..discover import save_versions
from ..patches.model import tomllib     # the shared reader: tomllib, or tomli on Python 3.10

_DATE = re.compile(rb"^\s*(?:meta_)?date=\"?([\d.]+)", re.M)


class SavesError(Exception):
    """A save named on the command line that cannot be found or read."""


@dataclass
class Save:
    label: str
    path: Path
    gamestate: bytes
    version: str | None
    date: str | None


def read_names(file: str | os.PathLike | None) -> dict[str, Path]:
    """``name -> path`` from a saves file; {} when there is none."""
    file = file or os.environ.get("CK3_SAVES_FILE")
    if not file:
        return {}
    p = Path(file)
    if not p.is_file():
        raise SavesError(f"the saves file does not exist: {p}")
    table = tomllib.loads(p.read_text(encoding="utf-8")).get("saves") or {}
    out = {}
    for name, text in table.items():
        q = Path(os.path.expanduser(str(text)))
        out[name] = q if q.is_absolute() else p.parent / q
    return out


def short(path: Path, width: int = 24) -> str:
    stem = path.stem
    return stem if len(stem) <= width else stem[:width - 1] + "~"


def parse(specs: list[str], names: dict[str, Path] | None = None) -> list[tuple[str, Path]]:
    """``[(label, path)]`` for the saves named, in the order given. A label is used once."""
    names = names or {}
    out, seen = [], set()
    for spec in specs:
        label, sep, rest = spec.partition("=")
        # "C:\x.ck3" and "a=b.ck3" both hold "=" or ":"; a label is a short word with no path separator
        if not sep or not re.fullmatch(r"[\w.+-]{1,32}", label):
            label, rest = "", spec
        if rest.startswith("@"):
            name = rest[1:]
            if name not in names:
                raise SavesError(f"no save named {name!r} in the saves file"
                                 + (f" (it has: {', '.join(sorted(names))})" if names else " (none was given: --saves)"))
            path, label = names[name], label or name
        else:
            path = Path(os.path.expanduser(rest))
        label = label or short(path)
        if label in seen:
            raise SavesError(f"the label {label!r} is used twice: give each save its own (label=path)")
        seen.add(label)
        out.append((label, path))
    return out


def open_save(label: str, path: Path) -> Save:
    """Read one save. Any game version: nothing here assumes a current save."""
    if not path.is_file():
        raise SavesError(f"{label}: no such save: {path}")
    try:
        s = savefile.read_save(path)
    except (savefile.SaveFormatError, OSError) as exc:
        raise SavesError(f"{label}: {path} cannot be read as a save: {exc}") from exc
    g = s.gamestate
    m = _DATE.search(s.meta or b"") or _DATE.search(g, 0, 200000)
    return Save(label, path, g, save_versions(s.meta or g[:20000]).get("version"), m.group(1).decode() if m else None)


def table(header: list[str], rows: list[list[str]], mark: list[bool] | None = None) -> str:
    """A plain text table: the first column left-aligned, a ``*`` before each marked row."""
    widths = [max(len(str(r[i])) for r in [header, *rows]) for i in range(len(header))]
    lines = []
    for n, r in enumerate([header, *rows]):
        flag = " " if n == 0 or not mark else ("*" if mark[n - 1] else " ")
        lines.append(flag + " " + "  ".join(str(c).ljust(widths[i]) for i, c in enumerate(r)).rstrip())
    return "\n".join(lines)
