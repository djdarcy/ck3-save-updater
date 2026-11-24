"""Which kinds of thing does a new game start with that a converted or migrated save lacks?

For each database in a save (the package's own field-baseline reader lists them with their entry counts), count
the entries in: a fresh game of the target version; an untouched older game the target game converted; and our
outputs. A database where the fresh game has far more entries than the converted one is a class the game
creates only at a new game's start. Read-only.

Known-answer: the family titles measured on 2026-11-24 (fresh 2,991, converted 1,138) must show as a gap in the
titles database; and `living` must be of the same order in all saves.

Run: python -X utf8 <this file> <fresh 1.20 reference or ->      (from the repository root)
"""
import os
import sys

sys.path.insert(0, os.getcwd())
from ck3_save_migrator.baselines import build_baseline  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

SG = r"C:\Users\Extreme\Documents\Paradox Interactive\Crusader Kings III\save games"
SAVES = [
    ("fresh121", r"private\data\originals\reference-1.21\ref_1_21_987_10_27.ck3"),
    ("conv121", SG + r"\MIGRATE_TEST__ref_1_20_conv.ck3"),
    ("route_rs", r"private\data\b4\b1_route_resave_input.ck3"),
    ("path_rs", r"private\data\b4\b4_v17_resave_input.ck3"),
    ("ours120", SG + r"\MIGRATE_TEST__v17.ck3"),
]
if len(sys.argv) > 1 and sys.argv[1] != "-":
    SAVES.append(("fresh120", sys.argv[1]))
ORIG = r"private\data\originals\save games\Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
SAVES.append(("orig18", ORIG))

counts, order = {}, []
for label, path in SAVES:
    if not os.path.exists(path):
        print("MISSING", label, path)
        continue
    data = max((m.data for m in read_save(path).members), key=len)
    try:
        b = build_baseline(data, min_entries=1)
    except Exception as e:  # a reader fault must not pass as a zero
        print("READER FAILED", label, type(e).__name__, e)
        continue
    counts[label] = {k: v["entries"] for k, v in b["databases"].items()}
    order.append(label)
    print(f"read {label}: {len(counts[label])} databases, game_version {b.get('game_version')}")

dbs = sorted({d for c in counts.values() for d in c})
print()
print(f"{'database':44}" + "".join(f"{l:>10}" for l in order) + "   fresh121/conv121")
for d in dbs:
    row = [counts[l].get(d) for l in order]
    f, c = counts.get("fresh121", {}).get(d), counts.get("conv121", {}).get(d)
    ratio = "" if not f or c is None else ("only fresh" if c == 0 else f"{f / c:8.2f}")
    if f and c is None:
        ratio = "absent in conv"
    print(f"{d:44}" + "".join(f"{'-' if v is None else v:>10}" for v in row) + f"   {ratio}")
