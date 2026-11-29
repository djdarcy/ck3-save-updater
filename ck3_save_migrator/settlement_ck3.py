"""The CK3 adapter for settlement.py: arenas by land, built from a save and two maps (the settlement design's build
step 3; the director's contract of 2026-11-25). It builds and returns; it writes nothing, and no planner reads it yet.

An arena is a county of the map after whose land is not the land it had before: a county the new map carved from
existing ones, a successor of a removed county, or a county the 1.20 step settles. One code path covers all three,
because each is the same question asked of the land: for every barony of the county on the map after, which
barony was on that province before, which county it sat under, and who held each.

The facts about people come from the save before (``before``): rank (the tier of the primary title), liege (the
vassal contract), house, primary title, and what each holds. Whether someone was in the player's earlier save comes
from ``earliest`` (the 1.8.1 original for a 1.20 save that came from it), defaulting to ``before``.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from . import deadtitles as D
from . import translate as T
from .settlement import HOUSE, NONE, PLAYER, Arena, Part, Person

TIER = {"b": 1, "c": 2, "d": 3, "k": 4, "e": 5, "h": 6}
COUNTY = TIER["c"]


def _titles(g: bytes) -> dict[str, tuple[int, int | None]]:
    out = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if k:
            h = re.search(rb"\n\tholder=(\d+)", g[e.open:e.close])
            out[k.decode()] = (i, int(h.group(1)) if h else None)
    return out


def campaign_capitals(g: bytes, key_of: dict[int, str]) -> dict[str, str]:
    """county key -> the barony the save flags as its capital (``capital_barony=yes``, by its de jure county), read
    through the transplant's TitleView (X1), the reader settle_plan uses. A save carries a county's capital from the
    version it started in (c_provence: b_toulon, while 1.21's files list b_marseille first), and the game honours the
    flag at load (E47, the tools worker, 2026-11-26)."""
    from .transplant import TITLES, TitleView
    entries = dict(T.entries(g, TITLES))
    tv = TitleView(g, entries)
    out = {}
    for i in entries:
        k = key_of.get(i, "")
        if k.startswith("b_") and tv.capital_barony(i) and (dj := tv.de_jure(i)) in key_of:
            out[key_of[dj]] = k
    return out


def county_capital(c: str, baronies: list[str], campaign: dict[str, str], flagged_here: list[str] | None = None) -> str:
    """The capital a county has after the re-cut (the director's rulings E47, 2026-11-26, and E51 / addendum N,
    2026-11-27, from djdarcy's standing words "adhere to what the original had where possible").

    ``flagged_here``: the county's baronies whose land was a flagged capital in the campaign, followed by land (the
    barony that held the province on the old map), since an update renames a barony and its flag travels with it
    (c_jiuquan: the campaign's capital, renamed b_dongting, is the count's, while the new map lists b_jiuquan first).
    Exactly one: that barony. Two or more: the new map's capital if it is among them. Otherwise the campaign's
    capital of this county by key where that barony is still in it; else the new map's (its first barony in file
    order, which is what a fresh game flags). The game keeps a save's single flag at load and fills a missing one
    from the map (E51: 39 of 41, and 134 of 134, at the proof load)."""
    flagged_here = flagged_here or []
    if len(flagged_here) == 1:
        return flagged_here[0]
    if len(flagged_here) > 1 and baronies[0] in flagged_here:
        return baronies[0]
    mine = campaign.get(c)
    return mine if mine in baronies else baronies[0]


def rule_capitals(before: bytes, old_lt: Path, new_lt: Path) -> tuple[dict[str, str], dict[str, list[str]]]:
    """(county key -> its capital by the rule, county key -> its baronies in the new map's file order), for every
    county of the new map: what ``arenas`` takes as each county's required part, and what the one-flag pass writes
    (capital_flags.one_flag_per_county). The campaign's flags are followed by land (see ``county_capital``)."""
    _, old_prov = D.title_tree(old_lt)
    new_parent, new_prov = D.title_tree(new_lt)
    old_at = {p: b for b, p in old_prov.items()}
    new_bars: dict[str, list[str]] = defaultdict(list)
    for k, p in new_parent.items():
        if k.startswith("b_") and p and p.startswith("c_"):
            new_bars[p].append(k)
    key_of = {i: k for k, (i, _) in _titles(before).items()}
    campaign = campaign_capitals(before, key_of)
    was_capital = set(campaign.values())
    return ({c: county_capital(c, bs, campaign, [b for b in bs if old_at.get(new_prov.get(b)) in was_capital])
             for c, bs in new_bars.items()}, dict(new_bars))


def _people(g: bytes, key_of: dict[int, str]) -> tuple[dict, dict, dict, set]:
    """(domains: id -> [title keys, primary first], houses: id -> house, lieges: id -> liege, everyone's ids)."""
    doms, houses, everyone = {}, {}, set()
    for path in ("living", "dead_unprunable"):
        try:
            ents = T.entries(g, path)
        except T.TranslationError:
            continue
        for c, e in ents:
            everyone.add(c)
            if path != "living":
                continue
            b = g[e.open:e.close]
            d = re.search(rb"\n\t\tdomain=\{([^}]*)\}", b)
            if d:
                doms[c] = [key_of.get(int(x), "") for x in d.group(1).split()]
            h = re.search(rb"\n\tdynasty_house=(\d+)", b)
            if h:
                houses[c] = int(h.group(1))
    lieges = {}
    for path in ("vassal_contracts/active", "vassal_contracts/database"):
        try:
            for _, e in T.entries(g, path):
                b = g[e.open:e.close]
                v, lg = re.search(rb"\n\t+vassal=(\d+)", b), re.search(rb"\n\t+liege=(\d+)", b)
                if v and lg:
                    lieges.setdefault(int(v.group(1)), int(lg.group(1)))
        except T.TranslationError:
            continue
    return doms, houses, lieges, everyone


def played_character(g: bytes) -> int | None:
    m = re.search(rb"\n\t?character=(\d+)\n\t?player=", g) or re.search(rb"played_character=\{[^}]*?character=(\d+)", g)
    return int(m.group(1)) if m else None


def capitals_held_by_another(save: bytes, lt: Path) -> list[tuple[str, str, int | None, int | None]]:
    """Counties of ``save`` whose capital barony (the first under it in ``lt``) someone other than the county's holder
    holds: (county, capital, county holder, capital holder). The control for inherited arenas: a new game has none."""
    parent, _ = D.title_tree(lt)
    first: dict[str, str] = {}
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_"):
            first.setdefault(p, k)
    ti = _titles(save)
    out = []
    for c, cap in sorted(first.items()):
        ch, bh = ti.get(c, (None, None))[1], ti.get(cap, (None, None))[1]
        if ch is not None and bh is not None and ch != bh:
            out.append((c, cap, ch, bh))
    return out


def arenas(before: bytes, old_lt: Path, new_lt: Path, earliest: bytes | None = None,
           player: int | None = None, inherited: bool = False) -> list[Arena]:
    """Every county of the map after (``new_lt``) whose land differs from what that key held on the map before
    (``old_lt``), with the campaign's stakes in it read from ``before``. With ``inherited``, instead: every county
    whose land is unchanged but whose capital someone other than its holder holds in ``before`` (the director's
    addendum H: a state an earlier update left, settled by the same function and reported apart)."""
    old_parent, old_prov = D.title_tree(old_lt)
    new_parent, new_prov = D.title_tree(new_lt)
    old_at = {p: b for b, p in old_prov.items()}
    old_land, new_land, new_bars = defaultdict(set), defaultdict(set), defaultdict(list)
    for b, p in old_prov.items():
        if old_parent.get(b, "").startswith("c_"):
            old_land[old_parent[b]].add(p)
    for k, p in new_parent.items():                 # file order: the new map's capital is its first barony (E47:
        #                                             the county keeps the campaign's capital if still in it)
        if k.startswith("b_") and p and p.startswith("c_"):
            new_bars[p].append(k)
            if k in new_prov:
                new_land[p].add(new_prov[k])
    ti = _titles(before)
    key_of = {i: k for k, (i, _) in ti.items()}
    doms, houses, lieges, everyone = _people(before, key_of)
    earlier = _people(earliest, {})[3] if earliest is not None else everyone
    player = player if player is not None else played_character(before)
    campaign = campaign_capitals(before, key_of)
    was_capital = set(campaign.values())            # the campaign's flagged baronies, by their own (old) keys
    cap_of = {c: county_capital(c, bs, campaign, [b for b in bs if old_at.get(new_prov.get(b)) in was_capital])
              for c, bs in new_bars.items()}
    caps = set(cap_of.values())

    def holder(k):
        return ti.get(k, (None, None))[1] if k else None

    counties_under = defaultdict(list)              # the new map's duchy -> its counties
    for k, p in new_parent.items():
        if k.startswith("c_") and p:
            counties_under[p].append(k)

    def controls(pid, h):
        """Whether ``pid`` holds or is above ``h`` (``h`` himself, or his liege, and so on)."""
        seen = set()
        while h is not None and h not in seen:
            if h == pid:
                return True
            seen.add(h)
            h = lieges.get(h)
        return False

    out = []
    for c, bs in sorted(new_bars.items()):
        unchanged = old_land.get(c) == new_land[c]
        if unchanged != inherited:
            continue
        cap = cap_of[c]
        if inherited:
            ch, bh = holder(c), holder(cap)
            if ch is None or bh is None or ch == bh:
                continue
        parts, came = [], {}
        for b in bs:
            ob = old_at.get(new_prov.get(b))
            oc = old_parent.get(ob) if ob else None
            came[b] = oc
            parts.append(Part(b, holder(ob), holder(oc), required=(b == cap)))
        if not any(p.under for p in parts) and not any(p.holder for p in parts):
            continue                                 # land nobody held before: not the campaign's to settle
        unders = {p.under for p in parts if p.under}
        pids = {p.holder for p in parts if p.holder} | unders
        for _ in range(4):
            pids |= {lieges[x] for x in list(pids) if x in lieges}
        above = holder(new_parent.get(c))
        cap_came = came.get(cap)
        duchy = new_parent.get(c)
        # territory (djdarcy 2026-11-28, the rule's last tie step): the other counties under this county's duchy on
        # the new map, held in the save before, whose holder each person is or stands above
        held_near = [h for k in counties_under.get(duchy, []) if k != c and (h := holder(k)) is not None]
        people = {}
        for pid in sorted(pids):
            dom = doms.get(pid, [])
            tier = max((TIER.get(k[:1], 0) for k in dom), default=TIER["b"])
            mine = [k for k in dom if k.startswith("b_") and k not in caps and k in new_parent and k not in bs]
            near = [k for k in mine if cap_came and new_parent.get(k) == cap_came] or \
                   [k for k in mine if new_parent.get(new_parent.get(k, "")) == duchy]
            side = PLAYER if pid == player else (HOUSE if player is not None and houses.get(pid) is not None
                                                 and houses.get(pid) == houses.get(player) else NONE)
            people[pid] = Person(pid, tier, lieges.get(pid), side, pid == above, bool(dom) and dom[0] == c,
                                 pid in earlier, tier >= COUNTY + 2 and pid not in unders, tuple(near),
                                 territory=sum(1 for h in held_near if controls(pid, h)))
        out.append(Arena(c, COUNTY, tuple(parts), people))
    return out
