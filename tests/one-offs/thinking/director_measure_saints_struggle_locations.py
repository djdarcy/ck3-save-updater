"""Saints, the struggle and important locations: what each save holds, shown raw.

For each save, find every occurrence of the keys `saints=`, `struggle_manager=`, `important_locations=` (at any
depth), report how many there are and print the first 500 bytes of the first one, so a reader sees the real
shape and whether the block is empty. Read-only.

Known-answer: the fresh 1.21 save must show 57 saints and 60 important locations (baselines.build_baseline's
counts), and 1 struggle.

Run: python -X utf8 <this file>     (from the repository root)
"""
import os
import re
import sys

sys.path.insert(0, os.getcwd())
from ck3_save_migrator.savefile import read_save  # noqa: E402

SG = r"C:\Users\Extreme\Documents\Paradox Interactive\Crusader Kings III\save games"
R = r"private\data\runs"
SAVES = [
    ("fresh 1.20", r"private\data\originals\reference-1.20\ref_1_20_987_10_27.ck3"),
    ("fresh 1.21", r"private\data\originals\reference-1.21\ref_1_21_987_10_27.ck3"),
    ("1.8.1 original", r"private\data\originals\save games\Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"),
    ("our 1.20 output (v17)", SG + r"\MIGRATE_TEST__v17.ck3"),
    ("untouched 1.20 converted by 1.21", SG + r"\MIGRATE_TEST__ref_1_20_conv.ck3"),
    ("route output, the game's re-save", r"private\data\b4\b1_route_resave_input.ck3"),
    ("migrated, soaked to 992", R + r"\2026-11-20__20-57-27__soak5-ours\soak__autosave.ck3"),
    ("fresh 1.21 soaked to 1002", R + r"\2026-11-20__21-06-46__soak5-ref\soak__autosave.ck3"),
]
KEYS = [b"saints", b"struggle_manager", b"important_locations", b"struggle"]


def block(data, start):
    """The brace block opening at or after `start`: (text, end)."""
    i = data.find(b"{", start)
    depth, j = 0, i
    while j < len(data):
        c = data[j:j + 1]
        if c == b"{":
            depth += 1
        elif c == b"}":
            depth -= 1
            if depth == 0:
                return data[i:j + 1]
        j += 1
    return data[i:]


for label, path in SAVES:
    if not os.path.exists(path):
        print("MISSING", label)
        continue
    data = max((m.data for m in read_save(path).members), key=len)
    print(f"\n=================== {label}")
    for key in KEYS:
        hits = [m.start() for m in re.finditer(rb"(?m)^\s*" + key + rb"\s*=\s*\{", data)]
        if not hits:
            print(f"  {key.decode()}=: not found")
            continue
        b = block(data, hits[0])
        top = len(re.findall(rb"(?m)^\t{0,3}\d+\s*=\s*\{", b))
        inner = b[1:-1].strip()
        print(f"  {key.decode()}=: {len(hits)} occurrence(s); first block {len(b):,} bytes, "
              f"{'EMPTY' if not inner else str(top) + ' numbered entries near the top'}")
        if inner and key != b"struggle":
            print("     " + b[:520].decode("utf-8", "replace").replace("\n", "\n     "))
