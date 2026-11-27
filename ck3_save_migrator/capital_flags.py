"""Exactly one capital flag per held county (E51; the settlement design's addendum N, the director, 2026-11-27).

A save the game wrote flags exactly one barony of every held county as its capital (``capital_barony=yes``) and the
count holds it: 3,549 of 3,549 in a fresh 1.21 game, 2,571 of 2,571 in the 1.8.1 original. At load the game keeps a
save's single flag (39 of 41 at the proof load) and fills a missing one from the map (134 of 134), giving the capital
to the count; whoever else held it loses it (b_avignon, b_vienne and b_gaeta there). An update left counties with no
flag (the carried ones), with two (the campaign's and the reference's), or with a stale one. This writes the one flag
the capital rule decides and clears every other, so the game finds its own invariant already true.

The capital of a county, in order: the settlement's choice for a re-cut county (``rule_capital``: the campaign's
capital followed by land, else the new map's; settlement_ck3.county_capital); else the county's single flag where it
has exactly one; else the first of its baronies in the target map's file order that the save has.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import gamestate as gs
from . import translate as T

TITLES = "landed_titles/landed_titles"
_FLAG = re.compile(rb"\n\tcapital_barony=yes")
_DATE = re.compile(rb"\n\tdate=[^\n]*")
_KEY = re.compile(rb"\n\tkey=[^\n]*")
_HOLDER = re.compile(rb"\n\tholder=(\d+)")
_DE_JURE = re.compile(rb"\n\tde_jure_liege=(\d+)")
WINDOW = 4096                # a title's own fields sit in its entry's first bytes (the transplant's planners' window)


@dataclass
class Flags:
    gamestate: bytes
    added: list = field(default_factory=list)        # "c_x: b_y" a county with no flag got one
    moved: list = field(default_factory=list)        # "c_x: b_old -> b_new" the one flag was on another barony
    cleared: list = field(default_factory=list)      # "c_x: b_y" a second flag removed
    not_counts: list = field(default_factory=list)   # "c_x: b_y held by N, the count is M" after the pass
    left: list = field(default_factory=list)         # "c_x: b_y" the capital is not under the county here: no flag
    counties: int = 0


def one_flag_per_county(g: bytes, file_order: dict[str, list[str]], rule_capital: dict[str, str] | None = None) -> Flags:
    """``file_order``: county key -> its baronies in the target map's file order. ``rule_capital``: county key -> the
    barony the settlement took for a re-cut county's capital. Only held counties are touched."""
    rule_capital = rule_capital or {}
    out = Flags(g)
    ents = dict(T.entries(g, TITLES))
    key_of, holder, dj, flagged = {}, {}, {}, set()
    for i, e in ents.items():
        k = T._depth0(g, e, T._KEY)
        if not k:
            continue
        key_of[i] = k.decode()
        b = g[e.open:min(e.close, e.open + WINDOW)]
        if (m := _HOLDER.search(b)):
            holder[i] = int(m.group(1))
        if (m := _DE_JURE.search(b)):
            dj[i] = int(m.group(1))
        if _FLAG.search(b):
            flagged.add(i)
    by_county: dict[int, list[int]] = {}
    for i, k in key_of.items():
        if k.startswith("b_") and dj.get(i) in key_of:
            by_county.setdefault(dj[i], []).append(i)
    ep = gs.EditPass()
    for c, bs in sorted(by_county.items()):
        ck = key_of[c]
        if not ck.startswith("c_") or c not in holder:
            continue
        out.counties += 1
        here = {key_of[b]: b for b in bs}
        f = [b for b in bs if b in flagged]
        want = rule_capital.get(ck)
        if want is None:
            want = key_of[f[0]] if len(f) == 1 else (file_order.get(ck) or [None])[0]
        if want not in here:
            # the capital is not under this county in this save (a barony the game makes at load, or one the save
            # still has under its old county: c_gaeta's b_gaeta, c_eutin's b_eutin). No other barony is flagged in
            # its place: the game fills a missing flag from the map and gives that barony to the count, taking it
            # from nobody when it is new or his (E51: 89 of the proof load's 134). A first version flagged the next
            # barony it found, another holder's, which the game would then have taken from him
            if want is not None:
                out.left.append(f"{ck}: {want}")
            continue
        target = here[want]
        for b in f:
            if b != target:
                e = ents[b]
                m = _FLAG.search(g, e.open, min(e.close, e.open + WINDOW))
                ep.add(gs.Edit(m.start(), m.end(), b"", "capital-flags", "a second capital flag"))
        if target not in flagged:
            e = ents[target]
            m = _DATE.search(g, e.open, min(e.close, e.open + WINDOW)) or _KEY.search(g, e.open, e.close)
            if m is None:
                continue
            ep.add(gs.Edit(m.end(), m.end(), b"\n\tcapital_barony=yes", "capital-flags", "the county's capital"))
            if not f:
                out.added.append(f"{ck}: {want}")
            else:
                out.moved.append(f"{ck}: {', '.join(key_of[b] for b in f)} -> {want}")
        elif len(f) > 1:
            out.cleared.append(f"{ck}: {', '.join(key_of[b] for b in f if b != target)}")
        if holder.get(target) != holder[c]:
            out.not_counts.append(f"{ck}: {want} held by {holder.get(target)}, the count is {holder[c]}")
    out.gamestate = ep.apply(g)
    return out
