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
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from dazzle_filekit.operations import atomic_write_json
from dazzle_filekit.verification import calculate_file_hash

from .. import gamestate as gs
from .. import land as land_mod
from .. import realms as realms_mod
from ..patches.blockindex import cache_dir
from . import saves as S

TIERS = "bcdkeh"                     # barony, county, duchy, kingdom, empire, hegemony: a title key's first letter
FORMAT = 4                          # 2: the de jure lieges and capital flags (holders --dejure, --capitals);
                                    # 3: each living character's employer (holders --displaced);
                                    # 4: the provinces with a holding (holders --capitals: "no holding yet")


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
    dejure: dict[str, str] = field(default_factory=dict)         # title key -> its de jure liege's key ("" none)
    capital_flags: list[str] = field(default_factory=list)       # the baronies flagged capital_barony=yes
    employers: dict[str, str] = field(default_factory=dict)      # living character -> whose court he is at
    with_holding: list[str] = field(default_factory=list)        # provinces whose holding has a type (a holding)
    remembered: bool = False

    def capitals(self) -> dict[str, list[str]]:
        """held county -> the baronies under it flagged as its capital (an empty list: none flagged). Only a county
        with baronies under it: a noble family's title (``c_nf_doukas``) is keyed like a county and has none, so no
        capital (8 of them in a fresh 1.21 game)."""
        with_baronies = {self.dejure[b] for b in self.dejure if b.startswith("b_") and self.dejure[b]}
        out: dict[str, list[str]] = {k: [] for k, h in self.titles.items()
                                     if h and k.startswith("c_") and k in with_baronies}
        for b in self.capital_flags:
            county = self.dejure.get(b, "")
            if county in out:
                out[county].append(b)
        return out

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


def title_facts(g: bytes) -> tuple[dict[str, str], list[str]]:
    """(title key -> the key of its de jure liege title, "" when it has none; the keys of the titles flagged
    ``capital_barony=yes``), read by the grammar: a title's own ``key``, ``de_jure_liege`` and ``capital_barony``
    children, whether written on lines of their own (1.20) or on one line (1.21)."""
    try:
        home = gs.locate(g, "landed_titles/landed_titles")
    except gs.GamestateError:
        return {}, []
    key_of, liege_of, flagged = {}, {}, []
    for e in gs.iter_entries(g, *home.body):
        if not e.key:
            continue
        k = lg = None
        flag = False
        for c in gs.iter_children(g, *e.body):
            if c.block is not None:
                continue
            if c.key == b"key":
                k = g[c.value_start:c.value_end].strip(b'"').decode("utf-8", "replace")
            elif c.key == b"de_jure_liege":
                lg = g[c.value_start:c.value_end].decode("ascii", "replace")
            elif c.key == b"capital_barony":
                flag = g[c.value_start:c.value_end] == b"yes"
        if k:
            key_of[e.key.decode()] = k
            liege_of[k] = lg
            if flag:
                flagged.append(k)
    return {k: key_of.get(lg, "") if lg else "" for k, lg in liege_of.items()}, sorted(flagged)


_EMPLOYER = re.compile(rb"\n\t\temployer=(\d+)")


def employers(g: bytes) -> dict[str, str]:
    """living character -> the character whose court he is at (``court_data``'s ``employer``, read as lint reads
    it); a character with none is absent."""
    try:
        home = gs.locate(g, "living")
    except gs.GamestateError:
        return {}
    out = {}
    for e in gs.iter_entries(g, *home.body):
        if e.key and e.key.isdigit():
            m = _EMPLOYER.search(g, e.open, e.close)
            if m:
                out[e.key.decode()] = m.group(1).decode()
    return out


_HOLDING = re.compile(rb"holding=\{\s*type=")


def provinces_with_holding(g: bytes) -> list[str]:
    """The provinces whose holding block names a type: the ones with a holding. The test is R56's own
    (rules/to_1_21.capitals_without_holding): in a save the game writes, a barony is held exactly when its province
    has a holding (fresh 1.21: 6,732 / 4,758; the director's ruling (b), 2026-11-28, E53)."""
    try:
        home = gs.locate(g, "provinces")
    except gs.GamestateError:
        return []
    return [e.key.decode() for e in gs.iter_entries(g, *home.body)
            if e.key and e.key.isdigit() and _HOLDING.search(g, e.open, e.close)]


def dejure_lieges(g: bytes) -> dict[str, str]:
    """title key -> the key of its de jure liege title ("" when it has none); see ``title_facts``."""
    return title_facts(g)[0]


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
        sorted(s(c) for c in land.realm()),
        *title_facts(save.gamestate), employers=employers(save.gamestate),
        with_holding=provinces_with_holding(save.gamestate))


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
