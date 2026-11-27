"""E51, reading B, counted before anything is built: a re-cut county's capital is the campaign-flagged barony inside
it, whatever county that barony was the capital of before (when there is exactly one such barony among its parts).

The adapter today (E47): the campaign's capital OF THAT COUNTY when still in it, else the new map's first barony. A
barony that was its old county's capital and moved into a new county carries its flag with it in our output, and the
game keeps a save's single flag at load (E51's two reads). This lists, on both paths, the arenas whose required part
reading B changes, with the settlement's step before and after.

    python -I tests/one-offs/thinking/settlement-poc/e51_reading_b.py

Read-only.
"""
from __future__ import annotations

import collections
import dataclasses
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


def run(label: str, before: bytes, old_lt: Path, earliest=None) -> None:
    key_of = {i: k for k, (i, _) in A._titles(before).items()}
    flagged = set(A.campaign_capitals(before, key_of).values())     # every barony the save flags, by its OWN key
    # by land, not by key: a part's old barony is the one that held its province on the old map (R15 renames the
    # campaign's barony to the new key, so b_dongting's flag is an old key's; the first count matched new keys and
    # missed c_jiuquan)
    _, old_prov = D.title_tree(old_lt)
    _, new_prov = D.title_tree(GAME_LT)
    old_at = {p: b for b, p in old_prov.items()}
    n = collections.Counter()
    for a in A.arenas(before, old_lt, GAME_LT, earliest=earliest):
        req = next((p.id for p in a.parts if p.required), None)
        mine = [p.id for p in a.parts if old_at.get(new_prov.get(p.id)) in flagged]
        n[f"{len(mine) if len(mine) < 2 else '2+'} campaign-flagged parts"] += 1
        if len(mine) != 1 or mine[0] == req:
            continue
        b = dataclasses.replace(a, parts=tuple(dataclasses.replace(p, required=(p.id == mine[0])) for p in a.parts))
        was, now = S.settle(a), S.settle(b)
        print(f"  {a.id}: capital {req} -> {mine[0]}; step {was.step} (holder {was.holder}, exchanges {was.exchanges}) "
              f"-> {now.step} (holder {now.holder}, exchanges {now.exchanges})")
        n["changed"] += 1
    print(f"{label}: {dict(n)}")


def main() -> int:
    orig = read_save(ORIGINAL).gamestate
    run("route", orig, D.old_map(None, "1.8.1")[0])
    if V17.exists():
        run("1.20 path", read_save(V17).gamestate, D.old_map(None, "1.20.1.2")[0], earliest=orig)
    return 0


if __name__ == "__main__":
    sys.exit(main())
