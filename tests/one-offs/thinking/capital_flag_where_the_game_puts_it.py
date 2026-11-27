"""E51, the director's two reads (2026-11-27): does the game decide a county's capital from the map, or keep the flag
a save carries?

1. In game-written saves, is the flagged barony always the map's capital? The map's capital is read here as the first
   barony listed under the county in that version's own common/landed_titles (no explicit capital key is read).
2. At the proof load (MIGRATE_TEST__kindb.ck3 -> MIGRATE_TEST__kindb_loaded.ck3): for each held county whose flag in
   our output was absent, doubled, or not on the map's capital, where the flag is after the load, and whether the
   flagged barony's holder changed.

    python -I tests/one-offs/thinking/capital_flag_where_the_game_puts_it.py

Read-only.
"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import capital_flags_per_county as C                     # noqa: E402
from ck3_save_migrator import deadtitles as D            # noqa: E402

GAME_LT = Path("E:/SteamLibrary/steamapps/common/Crusader Kings III/game/common/landed_titles")
DOCS = Path.home() / "Documents/Paradox Interactive/Crusader Kings III/save games"
ORIGINAL = ROOT / "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
REF121 = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"


def first_listed(lt: Path) -> dict[str, str]:
    parent, _ = D.title_tree(lt)
    out: dict[str, str] = {}
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_") and p not in out:
            out[p] = k
    return out


def read_one(label: str, save: Path, lt: Path) -> None:
    ti, flagged, baronies = C.read(save)
    first = first_listed(lt)
    held = [c for c in baronies if c.startswith("c_") and ti.get(c, (None, None))[1] is not None]
    n = collections.Counter()
    diff = []
    for c in held:
        f = flagged.get(c, [])
        if len(f) != 1:
            n["not exactly one flag"] += 1
        elif c not in first:
            n["county not on this map"] += 1
        elif f[0][0] == first[c]:
            n["equal"] += 1
        else:
            n["different"] += 1
            diff.append(f"{c}: flagged {f[0][0]}, map's first {first[c]}")
    print(f"1. {label}: {len(held)} held counties: {dict(n)}")
    for d in sorted(diff)[:5]:
        print("     ", d)


def read_two() -> None:
    before, after = C.read(DOCS / "MIGRATE_TEST__kindb.ck3"), C.read(DOCS / "MIGRATE_TEST__kindb_loaded.ck3")
    first = first_listed(GAME_LT)
    tb, fb, bb = before
    ta, fa, _ = after
    cases = collections.Counter()
    moved = collections.Counter()
    examples = collections.defaultdict(list)
    for c in bb:
        if not c.startswith("c_") or tb.get(c, (None, None))[1] is None or c not in ta:
            continue
        f = fb.get(c, [])
        kind = ("no flag" if not f else "two or more flags" if len(f) > 1
                else "one flag, on the map's capital" if f[0][0] == first.get(c)
                else "one flag, not the map's capital")
        if kind == "one flag, on the map's capital":
            continue
        g = fa.get(c, [])
        where = ("no single flag after" if len(g) != 1 else
                 "our flagged barony" if f and g[0][0] in [x[0] for x in f] and g[0][0] != first.get(c) else
                 "the map's capital" if g[0][0] == first.get(c) else "another barony")
        cases[(kind, where)] += 1
        if len(g) == 1:
            b = g[0][0]
            hb, ha = tb.get(b, (None, None))[1], ta.get(b, (None, None))[1]
            if hb != ha:
                moved[(kind, where)] += 1
                examples[(kind, where)].append(f"{c}: {b} {hb} -> {ha} (count {ta[c][1]})")
    print("2. the proof load, held counties whose flag in our output was absent, doubled or not on the map's capital:")
    for (kind, where), v in sorted(cases.items()):
        print(f"     {kind} -> after the load on {where}: {v}; the flagged barony changed holder in {moved[(kind, where)]}")
        for e in examples[(kind, where)][:4]:
            print("         ", e)


def main() -> int:
    read_one("the 1.21 reference against 1.21's map", REF121, GAME_LT)
    read_one("the 1.8.1 original against the built-in 1.8 map", ORIGINAL, D.old_map(None, "1.8.1")[0])
    read_one("the 1.8.1 original against 1.21's map (for scale)", ORIGINAL, GAME_LT)
    read_two()
    return 0


if __name__ == "__main__":
    sys.exit(main())
