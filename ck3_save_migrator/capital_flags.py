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


@dataclass
class Given:
    gamestate: bytes
    given: list = field(default_factory=list)       # "c_x: b_y to the count M, from N (who keeps K titles)"
    left: list = field(default_factory=list)        # the lines not given: the holder would be left with no land


def capitals_to_counts(g: bytes, lines: list[str]) -> Given:
    """A held county's flagged capital that someone other than the count holds goes to the count, as the game does at
    its first load (E51); written here so the output says it and the holder is named (unit 4, the reference rulers'
    capitals: the director, 2026-11-28, "a swap where one exists, else the capital to the count, the reference ruler
    named"; none of the founding campaign's nine has a barony of the count's to swap). Only where the holder keeps
    other land: one left with nothing is displacement, another unit's (c_slupsk: 117361 holds only b_stolp), and
    stays in ``left``. ``lines``: R56's "c_x: b_y held by N, the count is M". The barony's holder is rewritten and it
    moves from the holder's ``landed_data/domain`` to the count's."""
    from .transplant import _edit_landed_list, _set_employer, _set_landed_scalar
    out = Given(gamestate=g)
    contracts: dict[int, tuple[int, int | None, object]] = {}   # vassal -> (contract id, liege, entry)
    for path in ("vassal_contracts/database", "vassal_contracts/active"):
        try:
            for i, e in T.entries(g, path):
                body = g[e.open:e.close]
                v = re.search(rb"\n\t+vassal=(\d+)", body)
                lg = re.search(rb"\n\t+liege=(\d+)", body)
                if v:
                    contracts[int(v.group(1))] = (i, int(lg.group(1)) if lg else None, e)
        except T.TranslationError:
            continue
    ids: dict[str, int] = {}
    held: dict[int, int] = {}
    hold_of: dict[str, int | None] = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if not k:
            continue
        m = re.search(rb"\n\tholder=(\d+)", g[e.open:e.close])
        ids[k.decode()] = i
        hold_of[k.decode()] = int(m.group(1)) if m else None
        if m:
            held[int(m.group(1))] = held.get(int(m.group(1)), 0) + 1
    titles = dict(T.entries(g, "landed_titles/landed_titles"))
    chars = dict(T.entries(g, "living"))
    repl: list[tuple[int, int, bytes]] = []
    court: list[tuple[int, int, int, int]] = []     # (displaced, count, contract id, barony id)
    taken: dict[int, int] = {}
    dom: dict[int, tuple[list, set]] = {}
    for line in lines:
        m = re.match(r"(\S+): (\S+) held by (\d+), the count is (\d+)$", line)
        if m is None:
            out.left.append(line)
            continue
        county, barony, giver, count = m.group(1), m.group(2), int(m.group(3)), int(m.group(4))
        if barony not in ids or giver not in chars or count not in chars:
            out.left.append(line)
            continue
        landless = held.get(giver, 0) - taken.get(giver, 0) <= 1
        ct = contracts.get(giver)
        if landless and (ct is None or ct[1] != count):
            out.left.append(line)       # left with nothing and not the count's vassal: named, not guessed
            continue
        if landless:
            # the displaced baron is the count's own vassal (c_slupsk: 117361 holds only b_stolp, under 50341665):
            # he goes to the count's court, as the settling plan's "landless" fate does (the director, 2026-11-28:
            # an invented ruler gives way and joins the court of the one who took the county; the authored and
            # script-named go to a court in the default)
            cid, _lg, ce = ct
            a, b = gs.removal_span(g, ce.start, ce.end)
            repl.append((a, b, b""))
            court.append((giver, count, cid, ids[barony]))
        e = titles[ids[barony]]
        hm = re.search(rb"\n\tholder=(\d+)", g[e.open:e.close])
        repl.append((e.open + hm.start(1), e.open + hm.end(1), str(count).encode()))
        taken[giver] = taken.get(giver, 0) + 1
        dom.setdefault(giver, ([], set()))[1].add(ids[barony])
        dom.setdefault(count, ([], set()))[0].append(ids[barony])
        out.given.append(f"{county}: {barony} to the count {count}, from {giver} " + (
            "(who holds nothing else: now at the count's court)" if landless else
            f"(who keeps {held[giver] - taken[giver]} titles)"))
    gone = {g_: (c_, cid, b) for g_, c_, cid, b in court}
    lost_contract = {c_: set() for _g, c_, _cid, _b in court}
    for _g, c_, cid, _b in court:
        lost_contract[c_].add(cid)
    for c, (add, drop) in dom.items():
        e = chars[c]
        text = _edit_landed_list(g[e.start:e.end], b"domain", add=add, drop=drop)
        if c in lost_contract:
            text = _edit_landed_list(text, b"vassal_contracts", drop=lost_contract[c])
        if c in gone:
            rc = re.search(rb"\n\t\trealm_capital=(\d+)", text)
            if rc and int(rc.group(1)) == gone[c][2]:
                text = _set_landed_scalar(text, b"realm_capital", None)
            text = _set_employer(text, gone[c][0])
        repl.append((e.start, e.end, text))
    new = g
    for a, b, text in sorted(repl, reverse=True):
        new = new[:a] + text + new[b:]
    out.gamestate = new
    return out
