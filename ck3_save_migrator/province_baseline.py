"""The settlement-size baseline a 1.21 province trends to, with everything carried and fed: the report's "settles at".

S2 step 3 (grow, the building design's addendum B; the director, 2026-11-29). In 1.21 a province's size trends toward
its baseline: NProvince DEFAULT_PROVINCE_SIZE_BASELINE plus every standing ``province_size_baseline_add``. The level is
the size in hundreds (PROVINCE_SIZE_LEVEL_CUTOFFS), and the level's own modifier (``province_size_level_N``) gives
``district_slot_add``; the regular district slots are 1 plus that. A food shortfall lowers the baseline point for point
(``below_food_requirement_modifier``), so "fed" (every food need filled) is the figure the province settles at with
everything carried, and "unfed" is that less the food requirement of its level.

Method and known answer: the tools worker's read 1 (notes/testing/2026-11-28__00-50-00__claude_settlement-size-
baseline-what-adds-to-it-and-galway-at-full-carry.md): Galway (province 20) with its four districts written is 150 +
wetlands 20 + county capital 30 + coastal county capital 10 + independent realm capital 30 + capital duchy 20 +
castle_01 10 + the districts 130 = **400 fed, level 4, 3 regular slots**.

What counts, and who applies it:
- the base, from the defines (the game's code);
- the province's terrain, from common/province_terrain and the terrain's province_modifier (the game's code, by the
  terrain the map gives the province);
- county capital, coastal county capital, independent realm capital, high-tier vassal capital, capital duchy: their
  numbers are in common/modifiers/00_province_modifiers.txt, but **no script names them; the game's code applies
  them**. The rule for each is read from its name and its game concept, not from code: a county capital is the barony
  flagged capital_barony=yes; coastal is mapdata.water_neighbours' coastal set; a realm capital is the barony a living
  ruler's landed_data names as realm_capital, independent when he has no liege contract, a high-tier vassal when his
  primary title is a duchy or higher (an inference: the tier the code means is unread); capital duchy is a holding the
  same ruler holds in the de jure duchy of his realm capital (game_concept_capital_duchy_desc);
- the holding's own building (castle_01 ...), each district's primary and each building in it: the standing
  ``province_size_baseline_add`` of their 1.21 definitions (applied by the definitions).
Not counted, and listed apart: an add inside a trade_good_need block (it holds only while that need is filled), and an
add inside a block with a condition (province_culture_modifier, province_rite_modifier, a parameter or terrain test,
duchy_capital_county_modifier). The temporary +50 for a year after a level is gained (on_action) is not standing, and
province_size_level_N_baseline_penalty is used by no settled holding (read 1); neither is counted.

Reads one province of the save and the game's files; writes nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import gamestate as gs
from . import translate as T
from .gamediff import entries, tokens
from .script_values import script_values

BASELINE_KEYS = (b"province_size_baseline_add", b"county_capital_province_size_baseline_add")
CONDITION_KEYS = {b"parameter", b"not_parameter", b"terrain", b"trade_good", b"culture", b"faith", b"has_trait",
                  b"government_has_flag", b"is_coastal", b"is_riverside"}
HOLDING_LINES = re.compile(r"^(castle|city|temple|tribe|church|nomad|herder|admin|republic|mercenary|holy_order)_\d+$")
CODE_MODIFIERS = {
    "county capital": "county_capital_province_modifier",
    "coastal county capital": "coastal_land_county_capital_province_modifier",
    "independent realm capital": "independent_realm_capital_province_modifier",
    "high-tier vassal capital": "high_tier_vassal_capital_province_modifier",
    "capital duchy": "capital_duchy_province_modifier",
}


@dataclass
class Term:
    label: str
    add: float
    source: str          # the file (or save fact) the number comes from
    applied_by: str      # "the game's code" or "its definition"


@dataclass
class Baseline:
    province: int
    terms: list[Term] = field(default_factory=list)
    fed: float = 0.0
    level: int = 0
    slots: int = 0
    food_requirement: float = 0.0
    unfed: float = 0.0
    unfed_settles: str = ""   # where an unfed size comes to rest: "level L", or "hovers between levels L and L+1"
    unfed_level: int | None = None   # the level it rests at with no food (the lower one when it hovers); None: unknown
    unfed_slots: int = 0             # the regular district slots at that level
    not_counted: list[str] = field(default_factory=list)   # need- and condition-bound adds, named
    notes: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [f"province {self.province}: fed {self.fed:g} -> level {self.level}, {self.slots} regular slots; "
               f"unfed {self.unfed:g} at that level (its food requirement {self.food_requirement:g}), so unfed it "
               f"{self.unfed_settles}"]
        out += [f"  {t.add:+g}  {t.label}  ({t.applied_by}; {t.source})" for t in self.terms]
        out += [f"  not counted: {x}" for x in self.not_counted] + [f"  note: {x}" for x in self.notes]
        return out


# ---------------------------------------------------------------------------------------------- the game's files
@dataclass
class GameFacts:
    base: float
    cutoffs: list[int]
    modifier_add: dict[str, float]        # modifier -> its province_size_baseline_add
    slot_add: dict[int, int]              # size level -> its district_slot_add
    food: dict[int, float]                # size level -> its food requirement
    terrain_of: dict[int, str]
    default_terrain: str
    terrain_add: dict[str, float]
    standing: dict[str, float]            # building -> its standing baseline add (absent: none)
    bound: dict[str, list[str]]           # building -> its need- or condition-bound adds, described


def _blocks(path: Path):
    t = tokens(path.read_bytes())
    for key, v, j in entries(t):
        if t[v] == b"{":
            yield key.decode("utf-8", "replace"), t, v, j


@lru_cache(maxsize=4)
def game_facts(game_dir: Path) -> GameFacts:
    game_dir = Path(game_dir)
    sv = script_values(game_dir)

    def num(b: bytes) -> float | None:
        s = b.decode("utf-8", "replace")
        try:
            return float(s)
        except ValueError:
            return sv.get(s)

    defines = (game_dir / "common" / "defines" / "00_defines.txt").read_text(encoding="utf-8-sig", errors="replace")
    base = float(re.search(r"DEFAULT_PROVINCE_SIZE_BASELINE\s*=\s*([\d.]+)", defines).group(1))
    cut = re.search(r"PROVINCE_SIZE_LEVEL_CUTOFFS\s*=\s*\{([^}]*)\}", defines)
    cutoffs = [int(float(x)) for x in cut.group(1).split()] if cut else [100 * i for i in range(11)]

    modifier_add, slot_add = {}, {}
    for f in sorted((game_dir / "common" / "modifiers").glob("*.txt")):
        for name, t, v, j in _blocks(f):
            for k, vv, _ in entries(t, v + 1, j):
                if t[vv] == b"{":
                    continue
                if k == b"province_size_baseline_add":
                    n = num(t[vv])
                    if n is not None:
                        modifier_add[name] = n
                elif k == b"district_slot_add" and re.fullmatch(r"province_size_level_\d+", name):
                    slot_add[int(name.rsplit("_", 1)[1])] = int(float(t[vv].decode()))
    food = {lv: sv[f"province_size_level_{lv}_food_requirement"] for lv in range(len(cutoffs))
            if f"province_size_level_{lv}_food_requirement" in sv}

    from .mapdata import province_terrains                     # the one reader of common/province_terrain
    terrain_of, default_terrain = province_terrains(game_dir)
    terrain_add = {}
    for f in sorted((game_dir / "common" / "terrain_types").glob("*.txt")):
        for name, t, v, j in _blocks(f):
            for k, vv, jj in entries(t, v + 1, j):
                if k == b"province_modifier" and t[vv] == b"{":
                    for k2, v2, _ in entries(t, vv + 1, jj):
                        if k2 == b"province_size_baseline_add" and t[v2] != b"{":
                            n = num(t[v2])
                            if n is not None:
                                terrain_add[name] = n

    standing: dict[str, float] = {}
    bound: dict[str, list[str]] = {}
    for f in sorted((game_dir / "common" / "buildings").rglob("*.txt")):
        for name, t, v, j in _blocks(f):
            if name.startswith("@"):
                continue

            def walk(s, e, chain):
                kids = list(entries(t, s, e))
                conditional = any(k in CONDITION_KEYS for k, _, _ in kids)
                for k, vv, jj in kids:
                    if t[vv] == b"{":
                        walk(vv + 1, jj, chain + [k.decode("utf-8", "replace")])
                    elif k in BASELINE_KEYS:
                        n = num(t[vv])
                        where = "/".join(chain) or "(top)"
                        if chain == ["province_modifier"] and not conditional and k == b"province_size_baseline_add":
                            standing[name] = standing.get(name, 0.0) + (n or 0.0)
                        else:
                            why = ("while its need is filled" if "trade_good_need" in chain
                                   else "on a county capital" if k == b"county_capital_province_size_baseline_add"
                                   else "under a condition")
                            bound.setdefault(name, []).append(
                                f"{name} {'?' if n is None else f'{n:+g}'} in {where} ({why})")
            walk(v + 1, j, [])
    return GameFacts(base, cutoffs, modifier_add, slot_add, food, terrain_of, default_terrain, terrain_add,
                     standing, bound)


# --------------------------------------------------------------------------------------------- the save's facts
class SaveIndex:
    """What settles_at reads from a save, read once: the titles (de jure lieges, capital flags, keys, holders), the
    rulers' domains and lieges, who names each title as realm_capital, and the provinces and the two databases. One
    call costs about ten seconds of whole-save reading on the route (measured 2026-11-29: title_facts 3.8 s, Realms
    2.4 s, the rest the entry indexes), so a batch builds this once (settles_at_many)."""

    def __init__(self, g: bytes):
        from .realms import Realms, contracts_by_vassal
        from .toolbox.holdings import title_facts
        self.g = g
        self.dejure, flagged = title_facts(g)
        self.flagged = set(flagged)
        self.realms = Realms(g)
        self.by_key = {v.get(b"key", b"").decode(): k for k, v in self.realms.titles.items() if v.get(b"key")}
        self.lieges = contracts_by_vassal(g)
        # who names a title as realm_capital: every mention in an entry, the first living character in save order wins
        # (the per-call form's scan); and each character's own first realm_capital
        self.capital_of: dict[bytes, int] = {}
        self.own_capital: dict[int, bytes] = {}
        for cid, e in T.entries(g, "living"):
            found = re.findall(rb"realm_capital=(\d+)", g[e.open:e.close])
            if found:
                self.own_capital[cid] = found[0]
            for t in found:
                self.capital_of.setdefault(t, cid)
        self.provs = dict(T.entries(g, "provinces"))
        self._dd = self._bd = None

    def databases(self):
        if self._dd is None:
            self._dd = dict(T.entries(self.g, "districts/database"))
            self._bd = dict(T.entries(self.g, "buildings/database"))
        return self._dd, self._bd


def _province_buildings(g: bytes, province: int, ix: "SaveIndex | None" = None
                        ) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """(the holding's own buildings, [(district type, its buildings)] for each district on the holding)."""
    provs = ix.provs if ix is not None else dict(T.entries(g, "provinces"))
    e = provs[province]
    body = g[e.open:e.close]
    hold = re.search(rb"\n\t\tholding=\{", body)
    if not hold:
        return [], []
    hb = g[e.open + hold.end():gs.match_brace(g, e.open + hold.end() - 1)]
    own = []
    lst = re.search(rb"\n\t+buildings=\{", hb)
    if lst:
        own = [x.decode() for x in re.findall(rb'type="?(\w+)"?', hb[lst.end():gs.match_brace(hb, lst.end() - 1)])]
    ids = re.findall(rb"\d+", b" ".join(re.findall(rb"(?:holding_district|resource_district)=(\d+)", hb)
                                        + re.findall(rb"\bdistricts=\{([^}]*)\}", hb)))
    districts = []
    if ids:
        dd, bd = ix.databases() if ix is not None else (dict(T.entries(g, "districts/database")),
                                                        dict(T.entries(g, "buildings/database")))
        for d in ids:
            de = dd.get(int(d))
            if de is None:
                continue
            db = g[de.open:de.close]
            typ = re.search(rb'type="?(\w+)', db)
            bl = re.search(rb"buildings=\{([^}]*)\}", db)
            names = []
            for bi in re.findall(rb"\d+", bl.group(1) if bl else b""):
                be = bd.get(int(bi))
                if be is not None:
                    m = re.search(rb'type="?(\w+)', g[be.open:be.close])
                    if m:
                        names.append(m.group(1).decode())
            districts.append((typ.group(1).decode() if typ else "?", names))
    return own, districts


def settles_at(g: bytes, game_dir: Path, province: int, water: dict | None = None,
               baronies: dict | None = None) -> Baseline:
    """The baseline ``province`` trends to in the save ``g`` with everything carried and fed, term by term.
    ``water`` and ``baronies`` (mapdata.water_neighbours, mapdata.barony_provinces) may be given to save rereading.
    For more than one province, settles_at_many reads the save once."""
    return settles_at_many(g, game_dir, [province], water=water, baronies=baronies)[province]


def settles_at_many(g: bytes, game_dir: Path, provinces, water: dict | None = None, baronies: dict | None = None,
                    index: SaveIndex | None = None) -> dict[int, Baseline]:
    """``settles_at`` for every province given, with the save read once (``index``, built here when not given): the
    same Baseline for each as a call of its own (tests/one-offs/thinking/settles_at_many_equal.py compares the two
    over the route's grown holdings)."""
    from .mapdata import barony_provinces, water_neighbours
    gf = game_facts(Path(game_dir))
    baronies = baronies if baronies is not None else barony_provinces(Path(game_dir))
    water = water if water is not None else water_neighbours(Path(game_dir))
    first_barony: dict[int, str] = {}
    for b, p in baronies.items():
        first_barony.setdefault(p, b)                    # the first barony naming the province, as the scan took
    ix = index or SaveIndex(g)
    return {p: _settle(ix, gf, p, first_barony.get(p), water) for p in provinces}


def _settle(ix: SaveIndex, gf: GameFacts, province: int, barony: str | None, water: dict | None) -> Baseline:
    g, realms, dejure = ix.g, ix.realms, ix.dejure
    res = Baseline(province)
    res.terms.append(Term("the base", gf.base, "common/defines NProvince DEFAULT_PROVINCE_SIZE_BASELINE",
                          "the game's code"))
    terrain = gf.terrain_of.get(province, gf.default_terrain)
    if gf.terrain_add.get(terrain):
        res.terms.append(Term(f"terrain: {terrain}", gf.terrain_add[terrain],
                              "common/province_terrain; common/terrain_types", "the game's code"))
    coastal = water is not None and province in water.get("coastal", frozenset())
    if water is None:
        res.notes.append("no map water facts: coastal not evaluated")

    def code(label: str, why: str):
        name = CODE_MODIFIERS[label]
        if name in gf.modifier_add:
            res.terms.append(Term(label, gf.modifier_add[name], f"{name} (common/modifiers); {why}", "the game's code"))

    if barony:
        bid = ix.by_key.get(barony)
        holder = realms.holder(bid) if bid else None
        if barony in ix.flagged:
            code("county capital", f"{barony} is flagged capital_barony=yes")
            if coastal:
                code("coastal county capital", "and the province is coastal (mapdata.water_neighbours)")
        if bid:
            cid = ix.capital_of.get(bid)                  # the living character naming it as realm_capital
            if cid is not None:
                ruler = str(cid).encode()
                prim = (realms.domains.get(ruler) or [None])[0]
                tier = ((realms.key(prim) or b"x_")[:1]).decode() if prim else "x"
                if not ix.lieges.get(ruler):
                    code("independent realm capital", f"{barony} is the realm capital of {cid}, who has no liege")
                elif tier in "dke":
                    code("high-tier vassal capital", f"{barony} is the realm capital of {cid}, a vassal whose "
                                                     f"primary title is tier {tier} (duchy or higher: inferred)")
                else:
                    res.notes.append(f"{barony} is the realm capital of {cid}, a vassal whose primary title is "
                                     f"tier {tier}: no realm-capital term (independent and high-tier only)")
            # capital duchy: the holder's realm capital lies in this barony's de jure duchy
            duchy = dejure.get(dejure.get(barony, ""), "")
            if holder and duchy:
                own_cap = ix.own_capital.get(int(holder))
                cap = realms.key(own_cap).decode() if own_cap and realms.key(own_cap) else None
                if cap and dejure.get(dejure.get(cap, ""), "") == duchy:
                    code("capital duchy", f"its holder {holder.decode()}'s realm capital {cap} is in {duchy}")
    else:
        res.notes.append("no barony maps to this province: the capital terms are not evaluated")

    own, districts = _province_buildings(g, province, ix)
    for b in own:
        if HOLDING_LINES.match(b):
            if gf.standing.get(b):
                res.terms.append(Term(f"the holding: {b}", gf.standing[b], "its 1.21 definition", "its definition"))
            res.not_counted += gf.bound.get(b, [])
    for dtype, names in districts:
        for b in names:
            if gf.standing.get(b):
                res.terms.append(Term(f"{dtype}: {b}", gf.standing[b], "its 1.21 definition", "its definition"))
            res.not_counted += gf.bound.get(b, [])
    if not districts:
        res.notes.append("the holding has no districts in this save")

    res.fed = sum(t.add for t in res.terms)
    res.level = max((i for i, c in enumerate(gf.cutoffs) if res.fed >= c), default=0)
    res.slots = 1 + gf.slot_add.get(res.level, 0)
    res.food_requirement = gf.food.get(res.level, 0.0)
    res.unfed = res.fed - res.food_requirement
    res.unfed_settles = unfed_rest(res.fed, gf.cutoffs, gf.food)
    res.unfed_level = unfed_level(res.fed, gf.cutoffs, gf.food)
    if res.unfed_level is not None:
        res.unfed_slots = 1 + gf.slot_add.get(res.unfed_level, 0)
    return res


def unfed_level(fed: float, cutoffs: list[int], food: dict[int, float]) -> int | None:
    """The level ``unfed_rest`` names, as a number: the level an unfed size rests at, the lower of the two when it
    hovers (the districts that hold for good are those of the lower level), None when the rule gives no rest."""
    top = len(cutoffs) - 1
    for lv in range(top, -1, -1):
        b = fed - food.get(lv, 0.0)
        hi = cutoffs[lv + 1] if lv < top else float("inf")
        if cutoffs[lv] <= b < hi:
            return lv
    for lv in range(top, 0, -1):
        if fed - food.get(lv, 0.0) < cutoffs[lv] and fed - food.get(lv - 1, 0.0) >= cutoffs[lv]:
            return lv - 1
    return None


def unfed_rest(fed: float, cutoffs: list[int], food: dict[int, float]) -> str:
    """Where a province with no food supplied comes to rest. At level L its baseline is ``fed`` less L's food
    requirement; it rests at L when that baseline lies in L's own band (cutoff L up to cutoff L+1). When no level holds
    its own baseline, the size crosses a boundary each way: it hovers between the two levels around it (read 1:
    Galway unfed falls from 3 to 2, and rises from 2 to 3)."""
    top = len(cutoffs) - 1
    for lv in range(top, -1, -1):
        b = fed - food.get(lv, 0.0)
        hi = cutoffs[lv + 1] if lv < top else float("inf")
        if cutoffs[lv] <= b < hi:
            return f"rests at level {lv} (baseline {b:g})"
    for lv in range(top, 0, -1):
        if fed - food.get(lv, 0.0) < cutoffs[lv] and fed - food.get(lv - 1, 0.0) >= cutoffs[lv]:
            return f"hovers between levels {lv - 1} and {lv}"
    return "does not settle by this rule"
