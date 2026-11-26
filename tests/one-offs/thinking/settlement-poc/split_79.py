"""For djdarcy, through the director (addendum H, question 3): the re-cut counties where the settlement rule gives a
county to the campaign's earlier holder and today's output gives it to a reference character, split for a decision.

  - of those, how many are won by members of the player's realm (by the output's liege chain) and how many outside;
  - the largest gainers, by id, with their counts, and what today's output leaves each holding;
  - how many reference rulers would lose all their land by it;
  - the other differences by kind; the same for the 1.20 path.

    python -I tests/one-offs/thinking/settlement-poc/split_79.py
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import deadtitles as D, settlement as S, settlement_ck3 as A  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

DATA = ROOT / "private" / "data"
GAME_LT = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game\common\landed_titles")
ORIGINAL = DATA / "originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
V17 = Path("C:/Users/Extreme/Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3")
OUT = {"route": DATA / "identity/out/tree/route.ck3", "1.20": DATA / "identity/out/tree/v17.ck3"}
PLAYER = 50822


def main() -> None:
    orig, v17 = read_save(ORIGINAL).gamestate, read_save(V17).gamestate
    built = {"route": A.arenas(orig, D.old_map(None, "1.8.1")[0], GAME_LT),
             "1.20": A.arenas(v17, D.old_map(None, "1.20.1.2")[0], GAME_LT, earliest=orig)}
    for path, arenas in built.items():
        go = read_save(OUT[path]).gamestate
        today = A._titles(go)
        key_of = {i: k for k, (i, _) in today.items()}
        doms, _, lieges, _ = A._people(go, key_of)

        def in_realm(p):
            seen = set()
            while p is not None and p not in seen:
                if p == PLAYER:
                    return True
                seen.add(p)
                p = lieges.get(p)
            return False
        kinds, ref_win, lost_by = Counter(), [], defaultdict(set)
        for a in arenas:
            r = S.settle(a)
            if r.holder is None or r.step in ("one", "refusal"):
                continue
            now = today.get(a.id, (None, None))[1]
            if now == r.holder:
                continue
            if r.step == "won" and now is not None and now not in a.people:
                ref_win.append((a.id, r.holder, now))
                lost_by[now].add(a.id)
                kinds["won: today a reference character"] += 1
            else:
                kinds[f"{r.step}: today {'unheld' if now is None else 'another campaign person'}"] += 1
        print(f"=== {path}: {sum(kinds.values())} counties differ from today")
        for k, n in kinds.most_common():
            print(f"  {n:4}  {k}")
        if not ref_win:
            continue
        inside = sum(1 for _, w, _ in ref_win if in_realm(w))
        print(f"\n  the {len(ref_win)} won from a reference character: {inside} by members of the player's realm, "
              f"{len(ref_win) - inside} by rulers outside it")
        gain = Counter(w for _, w, _ in ref_win)
        print("  the largest gainers (id: counties; what today's output leaves him holding):")
        for w, n in gain.most_common(12):
            dom = doms.get(w, [])
            print(f"    {w}: {n} ({'in the realm' if in_realm(w) else 'outside'}); today holds {len(dom)} titles"
                  f"{', primary ' + dom[0] if dom else ' (landless)'}")
        landless = [r for r, lost in lost_by.items()
                    if not [t for t in doms.get(r, []) if t.startswith(("c_", "d_", "k_", "e_")) and t not in lost]]
        print(f"  reference rulers who would lose all their land: {len(landless)} of {len(lost_by)}")
        print(f"  examples: {', '.join(f'{c} (today {n}, rule {w})' for c, w, n in sorted(ref_win)[:10])}")


if __name__ == "__main__":
    main()
