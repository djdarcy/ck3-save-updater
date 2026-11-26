"""Unit 3's acceptance (the director, 2026-11-25): the adapter (ck3_save_migrator.settlement_ck3) on both paths.

1. Its arenas for the 55 against tests/fixtures/settlement_arenas.json, part for part.
2. Over every re-cut county of both paths, with the settlement applied: the title, who the tool gives it to today
   (its output), who the rule gives it to, and each person whose holding would change.
3. The two paths' rule holders on every arena they share.

    python -I tests/one-offs/thinking/settlement-poc/adapter_table.py [--all]
"""
from __future__ import annotations

import json
import sys
from collections import Counter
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


def main(show_all: bool) -> None:
    orig = read_save(ORIGINAL).gamestate
    v17 = read_save(V17).gamestate
    lt18, _ = D.old_map(None, "1.8.1")
    lt120, _ = D.old_map(None, "1.20.1.2")
    built = {"route": A.arenas(orig, lt18, GAME_LT),
             "1.20": A.arenas(v17, lt120, GAME_LT, earliest=orig)}
    fixtures = json.loads((ROOT / "tests/fixtures/settlement_arenas.json").read_text(encoding="utf-8"))["arenas"]

    print("1. the adapter's arenas against the fixtures, part for part\n")
    by = {path: {a.id: a for a in arenas} for path, arenas in built.items()}
    same, diff = 0, []
    for row in fixtures:
        a = by[row["path"]].get(row["id"])
        want = sorted((p["id"], p["holder"], p["under"], p["required"]) for p in row["parts"])
        got = sorted((p.id, p.holder, p.under, p.required) for p in a.parts) if a else None
        if got == want:
            same += 1
        else:
            diff.append((row["path"], row["id"], want, got))
    print(f"  equal {same} of {len(fixtures)}; different {len(diff)}")
    for path, c, want, got in diff[:12]:
        if got is None:
            print(f"  [{path}] {c}: no arena built")
            continue
        w, g = dict((x[0], x[1:]) for x in want), dict((x[0], x[1:]) for x in got)
        print(f"  [{path}] {c}: " + "; ".join(f"{k} fixture {w.get(k)} adapter {g.get(k)}"
                                             for k in sorted(set(w) | set(g)) if w.get(k) != g.get(k)))

    print("\n2. every re-cut county, today against the rule\n")
    shared = {}
    for path, arenas in built.items():
        go = read_save(OUT[path]).gamestate
        today = A._titles(go)
        steps, changed = Counter(), []
        for a in arenas:
            r = S.settle(a)
            steps[r.step] += 1
            shared.setdefault(a.id, {})[path] = r.holder
            if r.step in ("one", "refusal") or r.holder is None:
                continue
            now = today.get(a.id, (None, None))[1]
            moves = [f"{pid}: {pt} {today.get(pt, (None, None))[1]} -> {pid2}"
                     for pt, pid2 in r.parts.items() for pid in [today.get(pt, (None, None))[1]]
                     if pid2 is not None and pid != pid2]
            if now != r.holder or moves:
                changed.append(f"  [{path}] {a.id}: today {now}, rule {r.holder} ({r.step}"
                               f"{', liege ' + str(r.liege) if r.liege else ''}); parts: {'; '.join(moves) or '-'}")
        print(f"  {path}: {len(arenas)} arenas; by step {dict(steps)}; differing from today {len(changed)}")
        for line in (changed if show_all else changed[:40]):
            print(line)
        if not show_all and len(changed) > 40:
            print(f"  ... {len(changed) - 40} more (--all)")

    print("\n3. arenas on both paths with different rule holders\n")
    both = {c: v for c, v in shared.items() if len(v) == 2 and v["route"] != v["1.20"]}
    print(f"  shared {sum(1 for v in shared.values() if len(v) == 2)}; differ {len(both)}")
    for c, v in sorted(both.items())[:30]:
        print(f"  {c}: route {v['route']} | 1.20 {v['1.20']}")


if __name__ == "__main__":
    main("--all" in sys.argv)
