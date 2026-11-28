"""For the director, through the lead (2026-11-25 22:4x): the reference rulers the settlement rule would displace on
the route (today's holders of the "won from a reference character" counties, `split_79.py`'s selection), by history.

For each displaced ruler, in the route's output: his history id (the output's character_lookup, read with
translate.character_lookup), whether the game's scripts name him (`character:<id>` in the game's common/ and events/,
any id: lettered AND numeric, since the people design's 134 counted lettered ids only, E43), and whether he is alive.

    python -I tests/one-offs/thinking/settlement-poc/displaced_rulers_history.py

Read-only. Reads private/data/identity/out/tree/route.ck3 (the byte-identity pair's route output): run it when no pair
is running.

PREDICTION (written before the first run): most of the displaced rulers are authored in history (they are the 1.21
game's own rulers of re-cut land, placed by its history files), so most have a history id; few are named by scripts
(a handful of famous rulers), under 10.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import deadtitles as D, settlement as S, settlement_ck3 as A, translate as T  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

DATA = ROOT / "private" / "data"
GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
ORIGINAL = DATA / "originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
ROUTE_OUT = DATA / "identity/out/tree/route.ck3"
NAMED = re.compile(r"character:([A-Za-z0-9_]+)")


def script_named() -> set[str]:
    out: set[str] = set()
    for top in ("common", "events"):
        for f in (GAME / top).rglob("*.txt"):
            out |= set(NAMED.findall(f.read_text(encoding="utf-8-sig", errors="replace")))
    return out


def main() -> None:
    orig = read_save(ORIGINAL).gamestate
    arenas = A.arenas(orig, D.old_map(None, "1.8.1")[0], GAME / "common" / "landed_titles")
    go = read_save(ROUTE_OUT).gamestate
    today = A._titles(go)
    displaced: Counter = Counter()
    for a in arenas:
        r = S.settle(a)
        if r.holder is None or r.step in ("one", "refusal"):
            continue
        now = today.get(a.id, (None, None))[1]
        if now != r.holder and r.step == "won" and now is not None and now not in a.people:
            displaced[now] += 1
    hist_of = {cid: h for h, cid in T.character_lookup(go).items()}
    living = {int(e.key) for e in gs.iter_entries(go, *gs.find_section(go, "living").body) if e.key and e.key.isdigit()}
    named = script_named()
    rows = []
    for cid, n in displaced.items():
        h = hist_of.get(int(cid))
        rows.append((cid, n, h, h is not None and h in named, int(cid) in living))
    print(f"route: {sum(displaced.values())} counties won from a reference character; {len(displaced)} distinct "
          f"reference rulers displaced")
    print(f"  with a history id (authored in history): {sum(1 for r in rows if r[2] is not None)}")
    print(f"    of them lettered ids: {sum(1 for r in rows if r[2] and not r[2][0].isdigit())}, "
          f"numeric: {sum(1 for r in rows if r[2] and r[2][0].isdigit())}")
    print(f"  named by the game's scripts (any id): {sum(1 for r in rows if r[3])}")
    print(f"  named, counting lettered ids only (the people design's 134 rule): "
          f"{sum(1 for r in rows if r[3] and not r[2][0].isdigit())}")
    print(f"  alive in the output: {sum(1 for r in rows if r[4])}")
    print(f"  without a history id (made by the game, not authored): {sum(1 for r in rows if r[2] is None)}")
    for cid, n, h, nm, alive in sorted(rows, key=lambda r: (not r[3], -r[1], str(r[0]))):
        if nm:
            print(f"    named: {cid} history id {h}, {n} county(ies), {'alive' if alive else 'dead'}")


if __name__ == "__main__":
    main()
