"""E47 against the settlement's arenas: which county's required part changes under the director's capital rule.

The rule (the director, 2026-11-26 04:3x, from djdarcy's standing words): a county keeps the campaign's capital
wherever that barony is still in the county after the re-cut; it takes the new map's capital only when the campaign's
capital barony is no longer in it. The adapter (settlement_ck3.arenas) takes the new map's file order instead. This
counts, on both paths, the arenas whose required part the rule would change, and lists them.

    python -I tests/one-offs/thinking/settlement-poc/e47_arena_capitals.py

Reads the 1.8.1 original and MIGRATE_TEST__v17.ck3; writes nothing.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import deadtitles as D            # noqa: E402
from ck3_save_migrator import settlement_ck3 as A        # noqa: E402
from ck3_save_migrator.savefile import read_save         # noqa: E402

ORIGINAL = ROOT / "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
V17 = Path.home() / "Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3"
GAME_LT = Path("E:/SteamLibrary/steamapps/common/Crusader Kings III/game/common/landed_titles")
_ENTRY = re.compile(rb"\n(\d+)=\{\n\tkey=(\w+)")


def campaign_capitals(g: bytes) -> dict[str, str]:
    """county key -> the barony the save flags as its capital (capital_barony=yes; its de jure county), read through
    the transplant's TitleView (X1), the reader settle_plan uses. (A first version matched entries by a line pattern
    and found no flag at all in the 1.8.1 original: its control failed, so its zero meant nothing.)"""
    from ck3_save_migrator import translate as T
    from ck3_save_migrator.transplant import TITLES, TitleView
    entries = dict(T.entries(g, TITLES))
    tv = TitleView(g, entries)
    key_of = {i: k for k, (i, _) in A._titles(g).items()}
    out = {}
    for i in entries:
        k = key_of.get(i, "")
        if k.startswith("b_") and tv.capital_barony(i) and (dj := tv.de_jure(i)) is not None and dj in key_of:
            out[key_of[dj]] = k
    return out


def run(label: str, before: bytes, old_lt: Path, earliest=None) -> None:
    caps = campaign_capitals(before)
    arenas = A.arenas(before, old_lt, GAME_LT, earliest=earliest)
    changed = []
    for a in arenas:
        req = next((p.id for p in a.parts if p.required), None)
        camp = caps.get(a.id)
        in_county = camp is not None and any(p.id == camp for p in a.parts)
        if in_county and camp != req:
            changed.append((a.id, req, camp))
    print(f"{label}: {len(arenas)} arenas; the campaign's capital still in the county and not the file's first: "
          f"{len(changed)}")
    for c, req, camp in changed:
        print(f"  {c}: file order {req} -> campaign {camp}")


def main() -> int:
    orig = read_save(ORIGINAL).gamestate
    run("route", orig, D.old_map(None, "1.8.1")[0])
    if V17.exists():
        run("1.20 path", read_save(V17).gamestate, D.old_map(None, "1.20.1.2")[0], earliest=orig)
    return 0


if __name__ == "__main__":
    sys.exit(main())
