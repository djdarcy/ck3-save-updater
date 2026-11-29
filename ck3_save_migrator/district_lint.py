"""The legality lint for 1.21 districts: does each holding's regular districts sit in a state a 1.21 game could be in?

Why it exists (the built-state carry's review, 2026-11-19 13:35, and its final assessment 13:49): the game keeps
illegal district states silently (measured 2026-11-17: over the slot limit, a guild without its housing, error.log named
none of them), so "the re-save kept it" proves nothing. This lint reads the gates host_rules carries and reports every
breach, with the fresh 1.21 reference as its control: the reference must come out (nearly) clean.

Checks, per holding: the regular districts against the slot limit from province size; each district's enable
condition (its unlocked_by prerequisite is counted as not known: the game keeps such a district at load, E42);
villages and urban housing together (common/holdings/00_holdings.txt: "you
do not want to build both"); each building's legality in its district at its primary's level (host_rules.building_legal:
line, level, is_enabled, the county's trade-good potential); the building count against the primary's slots. Verdicts
host_rules cannot evaluate are counted as "unknown", never as breaches.
"""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import gamestate as gs
from .host_rules import HostRules, Place, culture_locked_only

EMPTY = b"4294967295"


@dataclass
class Facts:
    place: Place
    size_level: int


@dataclass
class LintResult:
    breaches: list = field(default_factory=list)      # (province, kind, detail)
    unknown: collections.Counter = field(default_factory=collections.Counter)   # why -> count
    kept: collections.Counter = field(default_factory=collections.Counter)      # family -> count: a building only a
    #                                                       cultural parameter its culture lacks refuses (kept under
    #                                                       lost_buildings=grow; not a breach: the game keeps it)
    holdings: int = 0
    districts: int = 0
    buildings: int = 0

    def by_kind(self) -> collections.Counter:
        return collections.Counter(k for _, k, _ in self.breaches)


def county_potential_goods(game_dir) -> dict[str, frozenset]:
    """county key -> the trade goods it has potential for, from the game's own list:
    common/trade/county_potential_trade_goods/*.txt, ``trade_good_X = { counties = { c_a c_b ... } }``. (First read as
    the county's resource districts, 13:5x; the fresh reference's control showed 1,926 false breaches: pastures built in
    a county whose only resource district was millet. The potential list is wider.)"""
    from .host_rules import _blocks, _list
    d = Path(game_dir) / "common" / "trade" / "county_potential_trade_goods"
    out = collections.defaultdict(set)
    for f in sorted(d.rglob("*.txt")) if d.is_dir() else []:
        for key, body, _ in _blocks(f):
            for c in _list(body, "counties"):
                out[c].add(key.removeprefix("trade_good_"))
    return {c: frozenset(v) for c, v in out.items()}


def county_capital_baronies(game_dir) -> set[str]:
    """The game's county capitals: each county's first-listed barony in common/landed_titles. On the fresh 1.21 game
    this matched the save's capital_barony=yes for all 3,549 counties (2026-11-19 15:3x). Phase one needs it: a 1.20 save
    holds 1.20's capitals, and the 1.21 map moved some (province 3204: walls written as a capital, disabled after the
    conversion)."""
    from .deadtitles import title_tree
    parent, _ = title_tree(Path(game_dir) / "common" / "landed_titles")
    first = {}
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_") and p not in first:
            first[p] = k
    return set(first.values())


def province_facts(g: bytes, game_dir, capitals: str = "save") -> dict[str, Facts]:
    """province id -> what the gates ask: county capital, holding type, the county's goods, the size level. The county
    capital is the barony title with capital_barony=yes (the save), placed by common/landed_titles; the county's goods
    come from the game's county potential list (county_potential_goods)."""
    from .carry_1_21 import barony_counties
    from .mapdata import barony_provinces
    bprov = barony_provinces(Path(game_dir))           # the install's game/ folder, as the rules get it
    bcounty = barony_counties(game_dir)
    capital_prov = set()
    if capitals == "game":                             # phase one: the target game's capitals, not the 1.20 save's
        capital_prov = {str(bprov[b]) for b in county_capital_baronies(game_dir) if b in bprov}
    else:
        for e in gs.iter_entries(g, *gs.locate(g, "landed_titles/landed_titles").body):
            b = g[e.open:e.close]
            if re.search(rb"(?<!\w)capital_barony=yes", b):   # not duchy_capital_barony
                k = re.search(rb'\bkey="?([^\s"]+)', b)       # 1.20 quotes title keys, 1.21 does not
                if k and k.group(1).decode() in bprov:
                    capital_prov.add(str(bprov[k.group(1).decode()]))
    prov_county = {str(p): bcounty.get(b) for b, p in bprov.items()}
    potential = county_potential_goods(game_dir)
    holding, size = {}, {}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if not (e.key and e.key.isdigit()):
            continue
        body = g[e.open:e.close]
        pid = e.key.decode()
        h = re.search(rb"\n\t\tholding=\{(.*?)\n\t\t\}", body, re.S)
        t = re.search(rb"\n\t\t\ttype=\"?(\w+)", h.group(1)) if h else None
        holding[pid] = t.group(1).decode() if t else None
        s = re.search(rb"\bprovince_size_level=(\d+)", body)
        size[pid] = int(s.group(1)) if s else 0
    water = water_facts(game_dir)
    from .mapdata import province_terrains
    terrain, default_terrain = province_terrains(Path(game_dir))
    out = {}
    for pid, ht in holding.items():
        if ht:
            county = prov_county.get(pid)
            cg = potential.get(county, frozenset()) if county else None     # a county off the list has none
            out[pid] = Facts(Place(pid in capital_prov, ht, cg, coastal=water(pid, "coastal"),
                                   riverside=water(pid, "riverside"),
                                   terrain=terrain.get(int(pid), default_terrain or None)), size[pid])
    return out


def water_facts(game_dir):
    """(province id, "coastal" | "riverside") -> True, False or None, from the map (mapdata.water_neighbours). None
    when the game's map is not known, for a province the map does not have, and for coastal beside a lake alone."""
    from .mapdata import water_neighbours
    w = water_neighbours(Path(game_dir))

    def answer(pid: str, what: str) -> bool | None:
        if w is None or not pid.isdigit() or int(pid) not in w["land"]:
            return None
        p = int(pid)
        if p in w[what]:
            return True
        return None if what == "coastal" and p in w["lake"] else False
    return answer


def government_flags(game_dir) -> dict[str, frozenset]:
    """government key -> its flags, from common/governments (``flags = { government_is_feudal ... }``)."""
    from .host_rules import _blocks, _list
    d = Path(game_dir) / "common" / "governments"
    return {k: frozenset(_list(body, "flags")) for f in sorted(d.glob("*.txt")) if d.is_dir() for k, body, _ in _blocks(f)}


def stage_two_facts(g: bytes, game_dir, facts: dict[str, Facts]) -> dict[str, Facts]:
    """``facts`` with each Place's stage-two fields filled from the save (goal 2026-11-19__22-43-27, S3): the county
    holder's government flags, the province culture's discovered innovations, the holding's main building and every
    building in the province's districts, and the duchy-capital answer -- the barony's ``duchy_capital_barony=yes``
    and the county's holder holding the province's de jure duchy, read through the save's own de_jure_liege chain (the
    stage-two review: the game files' tree is wrong where de jure drifted). A field the save cannot answer stays None."""
    from dataclasses import replace

    from .carry_1_21 import _cultures, gov_of_landed
    from .mapdata import barony_provinces
    titles, by_id = {}, {}
    for e in gs.iter_entries(g, *gs.locate(g, "landed_titles/landed_titles").body):
        b = g[e.open:e.close]
        k = re.search(rb'\bkey="?([^\s"]+)', b)
        if not (k and e.key):
            continue
        h = re.search(rb"\n\tholder=(\d+)", b)                 # the entry's own holder, one tab in
        dj = re.search(rb"\n\tde_jure_liege=(\d+)", b)
        rec = (h.group(1).decode() if h else None, dj.group(1).decode() if dj else None,
               bool(re.search(rb"\bduchy_capital_barony=yes", b)))
        titles[k.group(1).decode()] = rec
        by_id[e.key.decode()] = k.group(1).decode()
    prov_barony = {str(p): b for b, p in barony_provinces(Path(game_dir)).items()}
    living = {e.key.decode(): e for e in gs.iter_entries(g, *gs.locate(g, "living").body) if e.key}
    gflags = government_flags(game_dir)
    innov = {e.key.decode(): frozenset(i for i, p in inn.items() if (p or 0) >= 100) for e, _, _, inn, _ in _cultures(g)}
    # each culture's parameters: what its own traditions, pillars and discovered innovations give, read from the
    # save's lists (a hybrid or divergent culture carries its own), through the game's definitions
    from .host_rules import load as load_rules
    rules = load_rules(str(game_dir))
    params = {}
    for e in gs.iter_entries(g, *gs.locate(g, "culture_manager/cultures").body):
        if not e.key:
            continue
        b = g[e.open:e.close]
        tr = re.search(rb"\btraditions=\{([^}]*)\}", b)
        keys = [t.decode() for t in re.findall(rb'"?([\w\-]+)"?', tr.group(1))] if tr else []
        keys += [m.group(1).decode() for m in re.finditer(rb'\n\t+(?:ethos|heritage|language|martial_custom)="?([\w\-]+)', b)]
        params[e.key.decode()] = rules.parameters_of(keys + sorted(innov.get(e.key.decode(), ())))
    from .cultures import Cultures
    who_culture = Cultures(g)
    # the border-forts gate: the holder's top liege, his capital county, and the counties beside this one (the game
    # map's counties and their provinces' neighbours; tests/one-offs/thinking/asset-set/border_forts_known_answer.py:
    # 358 of a fresh game's 359 border-forts districts pass, against 18% of held provinces)
    from .carry_1_21 import barony_counties
    from .land import Land
    from .mapdata import province_neighbours
    land = Land(g)
    bcounty = barony_counties(game_dir)
    neighbours = province_neighbours(Path(game_dir))
    county_provs: dict[str, set[int]] = {}
    for b, p in barony_provinces(Path(game_dir)).items():
        if b in bcounty:
            county_provs.setdefault(bcounty[b], set()).add(p)
    prov_bkey = {p: b for b, p in barony_provinces(Path(game_dir)).items()}
    beside: dict[str, set[str]] = {}

    def border(county: str, top: bytes) -> bool | None:
        if neighbours is None or county not in county_provs:
            return None
        if county not in beside:
            beside[county] = {bcounty.get(prov_bkey.get(q)) for x in county_provs[county]
                              for q in neighbours.get(x, ())} - {county, None}
        return any((h := land.holder_of(n.encode())) is not None and land.top_liege(h) != top for n in beside[county])

    def top_capital(top: bytes | None) -> str | None:
        cap = land.capital.get(top) if top else None
        k = land.realms.key(cap) if cap else None
        return bcounty.get(k.decode()) if k else None
    # a 1.21 province has no culture of its own: the county does (county_manager/counties: c_x = { culture=176 })
    county_culture = {}
    for e in gs.iter_entries(g, *gs.locate(g, "county_manager/counties").body):
        c = re.search(rb"\n\t\t\tculture=(\d+)", g[e.open:e.close]) if e.key else None
        if c:
            county_culture[e.key.decode()] = c.group(1).decode()
    def db(path):    # a 1.20 save (phase one) has neither database: its buildings sit in the holding itself
        try:
            return {e.key.decode(): g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, path).body) if e.key}
        except gs.GamestateError:
            return {}
    D, B = db("districts/database"), db("buildings/database")

    def btypes(did):
        d = D.get(did, b"")
        bl = re.search(rb"buildings=\{([^}]*)\}", d)
        out = []
        for i in re.findall(rb"\d+", bl.group(1)) if bl else []:
            t = re.search(rb'type="?([a-z_0-9]+)', B.get(i.decode(), b""))
            if t:
                out.append(t.group(1).decode())
        return out

    out = {}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        pid = e.key.decode() if e.key else None
        if pid not in facts:
            continue
        body = g[e.open:e.close]
        hd = re.search(rb"\n\t\t\tholding_district=(\d+)", body)
        main = (btypes(hd.group(1).decode()) or [None])[0] if hd else None
        ids = [x.decode() for x in re.findall(rb"\n\t\t\t(?:holding_district|resource_district|special_district|"
                                             rb"duchy_capital_district)=(\d+)", body)]
        rd = re.search(rb"\n\t\t\tdistricts=\{([^}]*)\}", body)
        ids += [x.decode() for x in re.findall(rb"\d+", rd.group(1))] if rd else []
        built = frozenset(t for i in ids if i != EMPTY.decode() for t in btypes(i))
        # 1.20: holding={ buildings={ {type="castle_01"} {type=...} } duchy_capital_building={type=...} }. Decided per
        # province by the missing holding_district, not by a missing database: in the to_1_21 pack R33 and R41 write
        # districts (and the database) into the 1.20 save before R48 reads it, and the v20 1.8-route golden's R48 then
        # found no main building and wrote none of its 9 (2026-11-20)
        if hd is None:
            hb = re.search(rb"\n\t\tholding=\{(.*?)\n\t\t\}", body, re.S)
            old = [t.decode() for t in re.findall(rb'type="?([a-z_0-9]+)', hb.group(1))] if hb else []
            old = [t for t in old if not t.endswith("_holding")]
            main, built = (old or [None])[0], built | frozenset(old)
        barony = prov_barony.get(pid)
        bh, county_id, flag = titles.get(barony, (None, None, False))
        county = by_id.get(county_id)
        ch, duchy_id, _ = titles.get(county, (None, None, False))
        duchy = by_id.get(duchy_id)
        dh = titles.get(duchy, (None,))[0]
        # scope:holder in a district's or building's gate is the holding's own holder (the barony's), not the county's:
        # with the county holder, 63 tribal districts of the fresh game read as disabled (control, 2026-11-20 02:2x)
        who = bh if bh in living else ch
        gov = gov_of_landed(g, living[who]) if who in living else None
        pc = re.search(rb"\n\t\tculture=(\d+)", body)     # 1.20 keeps culture on the province; 1.21 on the county
        duchy_cap = None if barony not in titles else bool(flag and ch is not None and ch == dh)
        # can_have_duchy_capital_building_trigger has a republic branch (capital_county = this county, holding a duchy
        # or higher) this reader does not evaluate: a republic county holder leaves the answer unknown, never a guess
        if flag and ch in living and "government_is_republic" in gflags.get(gov_of_landed(g, living[ch]), ()):
            duchy_cap = None
        culture = county_culture.get(county) or (pc.group(1).decode() if pc else None)
        hc = who_culture.of(living[who])[0] if who in living else None
        gcounty = bcounty.get(barony) if barony else None
        top = land.top_liege(bh.encode()) if bh in living else None
        top_cap = top_capital(top)
        out[pid] = Facts(replace(facts[pid].place,
                                 government_flags=gflags.get(gov) if gov else None,
                                 main_building=main, buildings=built,
                                 innovations=innov.get(culture),
                                 duchy_capital=duchy_cap,
                                 culture_parameters=params.get(culture),
                                 holder_culture_parameters=params.get(hc.decode()) if hc else None,
                                 top_capital_county=(gcounty == top_cap) if gcounty and top_cap else None,
                                 realm_border=border(gcounty, top) if gcounty and top else None),
                         facts[pid].size_level)
    return {pid: out.get(pid, f) for pid, f in facts.items()}


def lint(g: bytes, host: HostRules, facts: dict[str, Facts]) -> LintResult:
    res = LintResult()
    dist = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "districts/database").body)}
    btype = {e.key: re.search(rb"type=(\S+)", g[e.open:e.close]).group(1).decode()
             for e in gs.iter_entries(g, *gs.locate(g, "buildings/database").body)}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        pid = e.key.decode() if e.key else ""
        f = facts.get(pid)
        if f is None:
            continue
        h = re.search(rb"\n\t\tholding=\{(.*?)\n\t\t\}", g[e.open:e.close], re.S)
        m = re.search(rb"\bdistricts=\{([^{}]*)\}", h.group(1)) if h else None
        ids = [i for i in (m.group(1).split() if m else []) if i != EMPTY and i in dist]
        # S6 (goal 2026-11-19__22-43-27): the resource and duchy-capital slots -- the district's own gate (a resource
        # district's county potential; a duchy-capital district's duchy_capital_barony + duchy holder, which needs
        # stage_two_facts) and each building in it (tiers, innovations, a minor building beside its own main line)
        for slot in (rb"resource_district", rb"duchy_capital_district"):
            s = re.search(rb"\n\t\t\t" + slot + rb"=(\d+)", h.group(1)) if h else None
            sd = s.group(1) if s else None
            if sd is None or sd not in dist:
                continue
            t = re.search(rb"\btype=([a-z_0-9]+)", dist[sd])
            dt = t.group(1).decode() if t else None
            if dt not in host.districts:
                continue
            v = host.district_enabled(dt, f.place)
            if v.ok is False:
                res.breaches.append((pid, "district disabled here", v.why))
            elif v.ok is None:
                res.unknown[f"district {dt}: enable not evaluated"] += 1
            bl = re.search(rb"buildings=\{([^}]*)\}", dist[sd])
            keys = [btype.get(b, "?") for b in (bl.group(1).split() if bl else []) if b != EMPTY]
            for k in keys:
                if k == "?":
                    continue
                v = host.building_legal(k, dt, keys[0], f.place)
                if v.ok is False:
                    res.breaches.append((pid, "building illegal here", f"{k} in {dt}: {v.why}"))
                elif v.ok is None:
                    res.unknown[f"building {re.sub(r'_[0-9]+$', '', k)}: not evaluated"] += 1
        if not ids:
            continue
        res.holdings += 1
        types = []
        limit = host.regular_slot_limit(f.size_level)
        if len(ids) > limit:
            res.breaches.append((pid, "over the slot limit", f"{len(ids)} districts, size level {f.size_level} gives {limit}"))
        for i in ids:
            body = dist[i]
            dt = re.search(rb"type=(\w+)", body).group(1).decode()
            types.append(dt)
            res.districts += 1
            v = host.district_enabled(dt, f.place)
            if v.ok is False:
                res.breaches.append((pid, "district disabled here", v.why))
            elif v.ok is None:
                res.unknown[f"district {dt}: enable not evaluated"] += 1
            bl = re.search(rb"buildings=\{([^{}]*)\}", body)
            bids = [b for b in (bl.group(1).split() if bl else []) if b != EMPTY]
            keys = [btype.get(b, "?") for b in bids]
            if not keys:
                continue
            primary, extra = keys[0], keys[1:]
            cap = host.building_slots(primary)
            if len(extra) > cap:
                res.unknown[f"{dt}: more buildings than the primary's base slots (culture/terrain may add)"] += 1
            for k in extra:
                res.buildings += 1
                v = host.building_legal(k, dt, primary, f.place)
                if v.ok is not True and culture_locked_only(host, k, dt, primary, f.place):
                    res.kept[re.sub(r"_[0-9]+$", "", k)] += 1
                elif v.ok is False:
                    res.breaches.append((pid, "building illegal here", f"{k} in {dt} ({primary}): {v.why}"))
                elif v.ok is None:
                    res.unknown[f"building {re.sub(r'_[0-9]+$', '', k)}: not evaluated"] += 1
        for dt in types:
            # unlocked_by gates building a district, not keeping one: the game kept a port without urban housing and a
            # manor without villages at load, active within the slots (E42, 2026-11-27). Whether such a district gives
            # all its effects was not read, so it is counted as not known, never as a breach
            need = host.districts[dt].unlocked_by if dt in host.districts else None
            if need and need not in types:
                res.unknown[f"{dt} without {need}: kept at load (E42); its effects not read"] += 1
        if "villages_district" in types and "urban_housing_district" in types:
            res.breaches.append((pid, "villages and urban housing together", "00_holdings.txt: do not build both"))
    return res
