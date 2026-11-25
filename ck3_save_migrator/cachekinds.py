"""What the tool keeps in its cache folder, kind by kind: the one list that `ck3update cache where` and `cache clear`
read.

Each kind is a subfolder of the cache folder (``""`` for the folder itself) and the name patterns of its files. The
list names files by pattern and imports nothing that writes them, so the command that shows and clears the cache
does not pull in the toolbox (2026-11-25: `cache where` counted only the block indexes, and `cache clear` left the
toolbox's files behind, because the command knew each kind only through its own module).

A kind added to the cache is added here, or `where` will not show it and `clear` will not remove it; a test holds
every file a kind's own module writes to this list.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .patches.blockindex import cache_dir


@dataclass(frozen=True)
class Kind:
    name: str              # what `cache clear <name>` takes
    label: str             # what `cache where` prints
    folder: str            # the subfolder of the cache folder ("" for the folder itself)
    patterns: tuple        # its files' name patterns
    note: str = ""


KINDS = (
    Kind("indexes", "save block maps", "", ("*.idx", "*.tmp"), "each large save's map of blocks, for the patches"),
    Kind("plans", "plan verdicts", "plans", ("*.json", "*.tmp"), "a plan's check verdicts, so update reuses status"),
    Kind("lint", "lint reference counts", "", ("coverage-*.json",), "a reference save's field counts, for lint"),
    Kind("toolbox", "toolbox save readings", "toolbox", ("holdings-*.json",), "the toolbox's readings of saves"),
)
NAMES = tuple(k.name for k in KINDS)


def files(kind: Kind) -> list[Path]:
    """The kind's files: regular files (never a link) directly in its folder whose names match its patterns."""
    base = cache_dir() / kind.folder
    if not base.is_dir():
        return []
    found = {p for pat in kind.patterns for p in base.glob(pat)}
    return sorted(p for p in found if p.is_file() and not p.is_symlink())


def sizes() -> list[tuple[Kind, int, int]]:
    """(kind, files, bytes) for every kind, in the list's order."""
    out = []
    for k in KINDS:
        fs = files(k)
        out.append((k, len(fs), sum(p.stat().st_size for p in fs)))
    return out


def clear(names: list[str] | None = None) -> list[tuple[Kind, int, int]]:
    """Remove the files of the kinds named (every kind when none is named): (kind, files, bytes) removed."""
    unknown = sorted(set(names or ()) - set(NAMES))
    if unknown:
        raise ValueError(f"no cache kind named {', '.join(unknown)} (the kinds: {', '.join(NAMES)})")
    out = []
    for k in KINDS:
        if names and k.name not in names:
            continue
        n = size = 0
        for p in files(k):
            size += p.stat().st_size
            p.unlink(missing_ok=True)
            n += 1
        out.append((k, n, size))
    return out


def human(size: int) -> str:
    return f"{size / 1e6:,.1f} MB" if size >= 1e6 else f"{size / 1e3:,.1f} KB"
