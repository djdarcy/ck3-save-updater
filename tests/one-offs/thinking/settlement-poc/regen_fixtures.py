"""Regenerate tests/fixtures/settlement_arenas.json (the director's addendum H, ruling 1): the ARENAS come from the
adapter (ck3_save_migrator.settlement_ck3, "before" = each path's own earlier save); the EXPECTED outcomes come from
this file's own decider, written apart from ck3_save_migrator.settlement so the function is not tested against
itself. The 1.20 path's capital states left by an earlier update come from the adapter's second test (inherited).

    python -I tests/one-offs/thinking/settlement-poc/regen_fixtures.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import deadtitles as D, settlement_ck3 as A  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

DATA = ROOT / "private" / "data"
GAME_LT = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game\common\landed_titles")
ORIGINAL = DATA / "originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
V17 = Path("C:/Users/Extreme/Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3")
FIX = ROOT / "tests" / "fixtures" / "settlement_arenas.json"
HAND = {   # read by hand (addendum H): the two route arenas that changed when "before" became the 1.8.1 save
    ("route", "c_civitas_castelli"): "In 1.8.1 the capital's land (b_civitas_castelli) sat under Ben-Muman's (57420) "
    "own county, and b_gubbio is his; Alda (33599179) holds the capital. Ben-Muman wins on land and has b_gubbio to "
    "give: a swap. The old fixture had the capital's land under 108496, the reference count the 1.20 transplant put "
    "there, which is not the campaign's before.",
    ("route", "c_szczecinek"): "In 1.8.1 the capital's land sat under Dathal's (68471) county, and b_dramberg is his; "
    "Cian (16828812) holds the capital. Dathal wins and swaps b_dramberg for it. The old fixture's 117352 was the 1.20 "
    "transplant's reference count."}


def decide(a) -> dict:
    """The rule of addendum G, written apart from settlement.py: which step decides the arena, and who holds it."""
    ppl = a.people
    req = next((p for p in a.parts if p.required), None)
    if req and req.holder is not None and getattr(ppl.get(req.holder), "from_above", False):
        return {"step": "one", "holder": None}
    pts = {}
    for p in a.parts:
        if p.under is not None and not getattr(ppl.get(p.holder), "from_above", False):
            pts[p.under] = pts.get(p.under, 0) + 1
    if not pts:
        return {"step": "one", "holder": None}

    def k(pid):
        x = ppl.get(pid)
        return (pts[pid], x.side if x else 0, bool(x and x.holds_above), bool(req and req.under == pid))
    ranked = sorted(pts, key=k, reverse=True)
    if len(ranked) > 1 and k(ranked[0]) == k(ranked[1]):
        return {"step": "refusal", "holder": None}
    win = ranked[0]
    if req is None or req.holder in (None, win):
        return {"step": "won", "holder": win}
    if [p for p in a.parts if p.holder == win and not p.required]:
        return {"step": "a", "holder": win}
    w, h = ppl.get(win), ppl.get(req.holder)
    if w and w.tier > a.tier and h and h.liege is not None:
        return {"step": "b", "holder": req.holder}
    if h and h.in_earlier:
        return {"step": "c barred", "holder": win} if w and w.primary_is_arena else {"step": "c", "holder": req.holder}
    return {"step": "newcomer", "holder": win}


def row(path, a, kind):
    exp = decide(a)
    note = HAND.get((path, a.id))
    return {"path": path, "id": a.id, "tier": a.tier, "kind": kind,
            "parts": [{"id": p.id, "holder": p.holder, "under": p.under, "required": p.required} for p in a.parts],
            "people": {str(i): {"tier": p.tier, "liege": p.liege, "side": p.side, "holds_above": p.holds_above,
                                "primary_is_arena": p.primary_is_arena, "in_earlier": p.in_earlier,
                                "from_above": p.from_above, "nearby": list(p.nearby)} for i, p in a.people.items()},
            "expected": dict(exp, **({"read_by_hand": note} if note else {}))}


def main() -> None:
    old = json.loads(FIX.read_text(encoding="utf-8"))["arenas"]
    keys = {(r["path"], r["id"]) for r in old}
    orig, v17 = read_save(ORIGINAL).gamestate, read_save(V17).gamestate
    route = {a.id: a for a in A.arenas(orig, D.old_map(None, "1.8.1")[0], GAME_LT)}
    path = {a.id: a for a in A.arenas(v17, D.old_map(None, "1.20.1.2")[0], GAME_LT, earliest=orig)}
    inh = {a.id: a for a in A.arenas(v17, D.old_map(None, "1.20.1.2")[0], GAME_LT, earliest=orig, inherited=True)}
    rows, missing = [], []
    for p, c in sorted(keys):
        if p == "route" and c in route:
            rows.append(row(p, route[c], "re-cut"))
        elif p == "1.20" and c in path:
            rows.append(row(p, path[c], "re-cut"))
        elif p == "1.20" and c in inh:
            rows.append(row(p, inh[c], "inherited from an earlier update"))
        else:
            missing.append((p, c))
    data = {"note": "the 55 arenas of the settlement simulation. Arenas: built by ck3_save_migrator.settlement_ck3 "
                    "from each path's earlier save (the route: the 1.8.1 original through the 1.8.2 table; the 1.20 "
                    "path: its 1.20 input through the 1.20 table, with the 1.8.1 original as the earlier save), the "
                    "1.20 path's capital states left by an earlier update from its second test. Expected outcomes: "
                    "tests/one-offs/thinking/settlement-poc/regen_fixtures.py's own decider, not settlement.py. "
                    "Ids and title keys only.",
            "arenas": rows}
    FIX.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    from collections import Counter
    for p in ("route", "1.20"):
        print(p, dict(Counter(r["expected"]["step"] for r in rows if r["path"] == p)))
    print("missing:", missing)


if __name__ == "__main__":
    main()
