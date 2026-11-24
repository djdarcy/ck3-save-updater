"""The director's check before B5 (goal 2026-11-22__18-03-08, addendum 13:30): is Bickili (33575221), who gets
b_aqmescit at load, really outside the player's realm? Read-only.

A known-answer test of the realm reading on one game-written save: the game writes ``liege_tax`` and
``strength_for_liege`` in a ruler's ``landed_data`` only when he pays a liege. This compares, over every living
ruler, that game field with the land check's reading (a vassal contract naming a liege, or the primary title's de
facto liege held by someone else), and prints the two named rulers' rows. Then, from the 1.8 original, c_perekop's
holder and his de facto chain.

Usage: python -I tests/one-offs/thinking/b5_independent_known_answer.py <game-written save> <1.8 original>
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import land as L  # noqa: E402
from ck3_save_migrator import realms as R  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

_PAYS = re.compile(rb"\n\t\t(?:liege_tax|strength_for_liege)=")
NAMED = {b"33575221": "Bickili", b"54543": "Karacik"}


def main(resave: str, original: str) -> int:
    g = read_save(resave).gamestate
    land = L.Land(g)
    has_liege = set(land.lieges)
    for vr in land.realms.vassal_rulers():
        if vr.liege_holder and vr.liege_holder != vr.ruler:
            has_liege.add(vr.ruler)
    table = Counter()
    disagree = []
    for e in R._blocks(g, "living"):
        if not e.key or not e.key.isdigit() or not land.realms.domains.get(e.key):
            continue
        body = g[e.open:e.close]
        pays = bool(_PAYS.search(body))
        reads = e.key in has_liege
        table[(pays, reads)] += 1
        if pays != reads and len(disagree) < 10:
            disagree.append((e.key.decode(), land.who(e.key), pays, reads))
        if e.key in NAMED:
            print(f"{NAMED[e.key]}: the game says pays a liege = {pays}; the land check reads a liege = {reads}; "
                  f"in the player's realm = {e.key in land.realm()}")
    print("landed rulers, (game: pays a liege, land check: has a liege) -> count:")
    for k, n in sorted(table.items()):
        print(f"  {k}: {n}")
    for d in disagree:
        print("  disagree:", d)
    o = L.Land(read_save(original).gamestate)
    h = o.holder_of(b"c_perekop")
    chain, t = [], o.by_key.get(b"c_perekop")
    while t is not None and len(chain) < 6:
        f = o.realms.titles.get(t, {})
        chain.append(f"{(f.get(b'key') or b'?').decode()} held by {o.who(f.get(b'holder'))}")
        t = f.get(b"de_facto_liege")
    print(f"1.8: c_perekop held by {o.who(h)}; in the player's realm = {h in o.realm() if h else None}")
    print("  de facto chain:", " -> ".join(chain))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
