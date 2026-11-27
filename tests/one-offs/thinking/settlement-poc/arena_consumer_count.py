"""Unit 4, (i), the design read: the general arena consumer's population.

For every arena on both paths (re-cut counties, and on the 1.20 path the inherited ones), the settlement's allocation
against the update's output at this commit: who holds the county, and who holds its capital by the rule. Counts the
arenas where the output already agrees, and lists the ones where it does not, by the step the rule takes. The known
answers (the director, 2026-11-27): c_venaissin (b), c_viennois (c barred), c_lxj_fengzhou on the 1.20 path (b).

    python -I tests/one-offs/thinking/settlement-poc/arena_consumer_count.py

Reads the pair's outputs (private/data/identity/out/tree/), the 1.8.1 original and v17; writes nothing.
"""
from __future__ import annotations

import collections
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


def run(label: str, arm: str, before: bytes, old: str, earliest=None, inherited=False) -> None:
    lt = D.old_map(None, old)[0]
    arenas = A.arenas(before, lt, GAME_LT, earliest=earliest)
    if inherited:
        arenas += A.arenas(before, lt, GAME_LT, earliest=earliest, inherited=True)
    out = {k: h for k, (_, h) in A._titles(read_save(OUT / f"{arm}.ck3").gamestate).items()}
    n, rows = collections.Counter(), []
    for a in arenas:
        al = S.settle(a)
        cap = next((p.id for p in a.parts if p.required), None)
        if al.holder is None:
            n[f"no allocation ({al.step or 'refusal'})"] += 1
            continue
        county_ok = out.get(a.id) == al.holder
        cap_ok = cap is None or out.get(cap) in (al.holder, None)
        if county_ok and cap_ok:
            n["output agrees"] += 1
            continue
        n[f"differs, step {al.step}"] += 1
        rows.append(f"  {a.id} [{al.step}]: rule holder {al.holder} (liege {al.liege}), capital {cap}; output county "
                    f"{out.get(a.id)}, capital {out.get(cap)}; exchanges {al.exchanges}")
    print(f"{label}: {len(arenas)} arenas: {dict(n)}")
    for r in sorted(rows)[:40]:
        print(r)


def main() -> int:
    orig = read_save(ORIGINAL).gamestate
    run("route", "route", orig, "1.8.1")
    run("1.20 path", "v17", read_save(V17).gamestate, "1.20.1.2", earliest=orig, inherited=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
