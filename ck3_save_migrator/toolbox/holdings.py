"""Who holds what in one save, read once and remembered: the small facts the holdings tools ask of ``land.Land``.

Reading a campaign save and building ``Land`` takes from half a minute to a few minutes, and every probe of "who holds
what" paid it again for each save (the lead's account, 2026-11-24). ``load`` reads a save once and keeps the facts,
as JSON, in a ``toolbox`` folder inside the tool's cache folder (``ck3update cache where`` names that folder), under
a name made of the save file's sha256 and a fingerprint of the readers' own source: a changed save or a changed
reader is read again, nothing else is. The cache holds no gamestate, only ids, keys and first names.
``holders --forget`` removes it; ``ck3update cache clear`` does not reach it yet.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from dazzle_filekit.operations import atomic_write_json
from dazzle_filekit.verification import calculate_file_hash

from .. import land as land_mod
from .. import realms as realms_mod
from ..patches.blockindex import cache_dir
from . import saves as S

TIERS = "bcdkeh"                     # barony, county, duchy, kingdom, empire, hegemony: a title key's first letter
FORMAT = 1


@dataclass
class Holdings:
    label: str = ""
    path: str = ""
    version: str | None = None
    date: str | None = None
    player: str | None = None
    names: dict[str, str] = field(default_factory=dict)          # living character -> first name
    titles: dict[str, str] = field(default_factory=dict)         # title key -> holder ("" when unheld)
    lieges: dict[str, list[str]] = field(default_factory=dict)   # vassal -> the lieges his contracts name
    title_liege: dict[str, str] = field(default_factory=dict)    # ruler -> who holds his primary title's liege title
    realm: list[str] = field(default_factory=list)               # the player and everyone under him
    remembered: bool = False

    def who(self, c: str | None) -> str:
        if not c:
            return "nobody"
        return f"{self.names[c]} ({c})" if c in self.names else c

    def held_by(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for key, holder in self.titles.items():
            if holder:
                out.setdefault(holder, []).append(key)
        return out

    def liege_of(self, c: str) -> str:
        """His lieges by contract; when he has no contract, the holder of his primary title's liege title, marked."""
        by_contract = sorted(self.lieges.get(c) or ())
        if by_contract:
            return ", ".join(self.who(x) for x in by_contract)
        if self.title_liege.get(c):
            return f"{self.who(self.title_liege[c])} (by title, no contract)"
        return "none"


def tier(key: str) -> str:
    """A title key's tier letter (``k`` of ``k_vladimir``); ``x`` for a title outside the six land tiers."""
    head = key.split("_", 1)[0]
    return head if len(head) == 1 and head in TIERS else "x"


def top_tier(keys: list[str]) -> str:
    """The highest tier among ``keys``; ``-`` when none is a land title."""
    ranks = [TIERS.index(tier(k)) for k in keys if tier(k) in TIERS]
    return TIERS[max(ranks)] if ranks else "-"


def by_tier(keys: list[str]) -> str:
    """``e 1, k 3, d 12, c 40, b 98``: the count in each tier, highest first."""
    counts = {t: sum(1 for k in keys if tier(k) == t) for t in TIERS[::-1] + "x"}
    return ", ".join(f"{t} {n}" for t, n in counts.items() if n) or "-"


def _fingerprint() -> str:
    h = hashlib.sha256(str(FORMAT).encode())
    for mod in (land_mod, realms_mod):
        h.update(Path(mod.__file__).read_bytes())
    h.update(Path(__file__).read_bytes())
    return h.hexdigest()[:12]


def folder() -> Path:
    """Where the remembered holdings are kept: ``toolbox`` inside the tool's cache folder."""
    return cache_dir() / "toolbox"


def clear() -> tuple[int, int]:
    """Remove every remembered holdings file: (files removed, bytes freed). Only this module's own files, by their
    name, and only regular files directly in its folder (``holders --forget``; ``ck3update cache clear`` does not
    reach them yet)."""
    n = size = 0
    if folder().is_dir():
        for p in folder().glob("holdings-*.json"):
            if p.is_file() and not p.is_symlink():
                size += p.stat().st_size
                p.unlink()
                n += 1
    return n, size


def read(label: str, path: Path) -> Holdings:
    """Read the save now (no cache)."""
    save = S.open_save(label, path)
    land = land_mod.Land(save.gamestate)
    s = lambda b: b.decode("utf-8", "replace") if b else ""            # noqa: E731
    return Holdings(
        label, str(path), save.version, save.date, s(land.player) or None,
        {s(c): n for c, n in land.names.items()},
        {s(k): s(land.holder_of(k)) for k in land.by_key},
        {s(v): sorted(s(x) for x in ls) for v, ls in land.lieges.items()},
        {s(vr.ruler): s(vr.liege_holder) for vr in land.realms.vassal_rulers() if vr.liege_holder},
        sorted(s(c) for c in land.realm()))


def load(label: str, path: Path, fresh: bool = False) -> Holdings:
    """The save's holdings, from the cache when this save was read before by these readers."""
    if not path.is_file():
        raise S.SavesError(f"{label}: no such save: {path}")
    sha = calculate_file_hash(path, ["sha256"], buffer_size=1 << 20)["sha256"].lower()
    cached = folder() / f"holdings-{sha[:32]}-{_fingerprint()}.json"
    if cached.is_file() and not fresh:
        try:
            data = json.loads(cached.read_text(encoding="utf-8"))
            return Holdings(**{**data, "label": label, "path": str(path), "remembered": True})
        except (ValueError, TypeError):
            pass                                  # a torn or older file: read the save again and replace it
    h = read(label, path)
    cached.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(cached, {k: v for k, v in asdict(h).items() if k not in ("label", "path", "remembered")},
                      indent=None)
    return h
