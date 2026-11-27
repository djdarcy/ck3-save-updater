"""Unit 4, consumer (2), the design read: the removed titles' successors on the 1.20 path, plan against rule.

R54 (the dead-title rule for 1.21) removes a held title 1.21 split or redrew, and the transplant's holdings_plan gives
each successor to the removed title's campaign holder (djdarcy 2026-10-27: "the correct holder still has their
title"). The settlement rule (the DWP of 2026-11-25 13-59-10, addendum G; c_gaeta ruled in addendum G) settles each
successor county by land instead. This lists, per successor county with an arena, the plan's holder (the row's), the
holder in the 1.20 path's output, and the rule's allocation.

    python -I tests/one-offs/thinking/settlement-poc/consumer2_join.py

Reads the 1.20 path's report and output (private/data/identity/out/tree/v17.*), v17 and the 1.8.1 original; writes
nothing.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import deadtitles as D            # noqa: E402
from ck3_save_migrator import settlement as S            # noqa: E402
from ck3_save_migrator import settlement_ck3 as A        # noqa: E402
from ck3_save_migrator.savefile import read_save         # noqa: E402

ORIGINAL = ROOT / "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
V17 = Path.home() / "Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3"
GAME_LT = Path("E:/SteamLibrary/steamapps/common/Crusader Kings III/game/common/landed_titles")
OUT = ROOT / "private/data/identity/out/tree"


def main() -> int:
    route = "--route" in sys.argv                    # the route: R15's rows, before = the 1.8.1 original
    arm, rid = ("route", "R15") if route else ("v17", "R54")
    rep = json.loads((OUT / f"{arm}.report.json").read_text(encoding="utf-8"))
    table = next(r["extra"]["table"] for r in rep["rules"] if r.get("id") == rid)
    rows = [r for r in table if r.get("holder") is not None and r.get("class") in ("unclean", "by_key")
            and r.get("successors")]
    orig = read_save(ORIGINAL).gamestate
    out_holder = {k: h for k, (_, h) in A._titles(read_save(OUT / f"{arm}.ck3").gamestate).items()}
    if route:
        arenas = {a.id: a for a in A.arenas(orig, D.old_map(None, "1.8.1")[0], GAME_LT)}
    else:
        arenas = {a.id: a for a in A.arenas(read_save(V17).gamestate, D.old_map(None, "1.20.1.2")[0], GAME_LT,
                                            earliest=orig)}
    steps = collections.Counter()
    for r in rows:
        for s in r["successors"]:
            if not s.startswith("c_"):
                continue
            a = arenas.get(s)
            if a is None:
                steps["no arena"] += 1
                continue
            al = S.settle(a)
            steps[al.step] += 1
            agree = "agrees" if al.holder == r["holder"] else "DIFFERS"
            print(f"{r['key']} -> {s}: plan {r['holder']}, output {out_holder.get(s)}; rule step {al.step}, holder "
                  f"{al.holder}, liege {al.liege}, winner {al.winner}, exchanges {al.exchanges} [{agree}]")
    print(dict(steps), f"from {len(rows)} held removed titles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
