"""Unit 4, consumer (1), the design read: the route's 31 "landless" capital barons against the adapter's arenas.

The 1.20 step's settling plan (transplant.settle_plan) gives a re-cut county a new count and leaves the capital's
baron landless at his court (E45: the 31 contracts the route drops). The settlement rule (the DWP of 2026-11-25
13-59-10, addenda G to L) says what should happen instead: a swap inside the county (a), the baron made count under
the winner (b), or raised to count under the nearest ruler above (c). This joins the two by county key and says, per
county, whether the settling plan's new count is the settlement's winner, and which step the settlement takes.

    python -I tests/one-offs/thinking/settlement-poc/consumer1_join.py

Reads the route's report (private/data/identity/out/tree/route.report.json, the pair's output) and the 1.8.1
original; writes nothing.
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
GAME_LT = Path("E:/SteamLibrary/steamapps/common/Crusader Kings III/game/common/landed_titles")
REPORT = ROOT / "private/data/identity/out/tree/route.report.json"


def settled_rows(rep):
    stack = [rep]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            if "settled" in x and isinstance(x["settled"], list):
                return x["settled"]
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)
    return []


def main() -> int:
    rows = [r for r in settled_rows(json.loads(REPORT.read_text(encoding="utf-8")))
            if "landless" in str(r.get("baron's fate"))]
    orig = read_save(ORIGINAL).gamestate
    new_lt = D.old_map(None, "1.20.1.2")[0] if "--map120" in sys.argv else GAME_LT   # the 1.20 step's own map
    print("new map:", new_lt)
    arenas = {a.id: a for a in A.arenas(orig, D.old_map(None, "1.8.1")[0], new_lt)}
    steps = collections.Counter()
    for r in sorted(rows, key=lambda r: r["new county"]):
        a = arenas.get(r["new county"])
        if a is None:
            print(f"{r['new county']}: NO ARENA (barony {r['barony']}, baron {r['baron']}, new count {r['new holder']})")
            steps["no arena"] += 1
            continue
        al = S.settle(a)
        steps[al.step] += 1
        same = "same" if al.winner == r["new holder"] else f"DIFFERS (settlement winner {al.winner})"
        print(f"{r['new county']}: step {al.step}; plan's count {r['new holder']} vs winner: {same}; baron {r['baron']} "
              f"on {r['barony']} -> holder {al.holder}, liege {al.liege}, exchanges {al.exchanges}")
    print(dict(steps), f"{len(rows)} landless rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
