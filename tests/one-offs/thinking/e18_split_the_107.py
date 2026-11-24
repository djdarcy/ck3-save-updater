"""E18 (EMERGING-TRACK): the rulers the land check reads with a liege while the game writes no payment to one (107 on
B1's route re-save). Split them by kind and answer the director's question: does any sit inside the player's realm by
the land check and outside it by the game? Read-only.

For each such ruler: how the land check found a liege (a vassal contract, or the primary title's de facto liege held
by someone else), that liege, the contract's own text (its type and obligations, when there is one), whether the liege
title is the ruler's own family's, and whether the land check puts the ruler in the player's realm.

Usage: python -I tests/one-offs/thinking/e18_split_the_107.py <game-written save>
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
_HOUSE = re.compile(rb"\n\tdynasty_house=(\d+)")
_TYPE = re.compile(rb"[\n\t ]type=\"?([\w]+)\"?")


def main(path: str) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    g = read_save(path).gamestate
    land = L.Land(g)
    realm = land.realm()
    house, pays = {}, set()
    for e in R._blocks(g, "living"):
        if e.key and e.key.isdigit():
            body = g[e.open:e.close]
            if m := _HOUSE.search(body):
                house[e.key] = m.group(1)
            if _PAYS.search(body):
                pays.add(e.key)
    contract_text = {}
    for sec in R.CONTRACT_SECTIONS:
        for e in R._blocks(g, sec):
            body = g[e.open:e.close]
            if v := R._VASSAL.search(body):
                contract_text.setdefault(v.group(1), []).append(body[:400])
    via_vr = {vr.ruler: vr for vr in land.realms.vassal_rulers() if vr.liege_holder and vr.liege_holder != vr.ruler}
    rows = []
    for c, ts in land.realms.domains.items():
        if not ts or c in pays:
            continue
        by_contract = land.lieges.get(c)
        vr = via_vr.get(c)
        if not by_contract and not vr:
            continue
        kind = []
        if by_contract:
            types = sorted({(m.group(1).decode() if (m := _TYPE.search(b)) else "?") for b in contract_text.get(c, [])})
            kind.append("contract(" + ",".join(types) + ")")
        if vr:
            same_house = house.get(c) is not None and house.get(c) == house.get(vr.liege_holder)
            kind.append("primary title's liege" + (" (same house)" if same_house else ""))
        rows.append((c, " + ".join(kind), c in realm, by_contract, vr))
    print(f"rulers read with a liege, paying none: {len(rows)}")
    for k, n in Counter(r[1] for r in rows).most_common():
        print(f"  {n:4}  {k}")
    inside = [r for r in rows if r[2]]
    print(f"of these, inside the player's realm by the land check: {len(inside)}")
    for c, kind, _, bc, vr in inside[:25]:
        lg = ", ".join(land.who(x) for x in sorted(bc)) if bc else land.who(vr.liege_holder)
        print(f"  {land.who(c)}: {kind}; liege {lg}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
