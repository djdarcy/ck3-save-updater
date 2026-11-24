"""Which merchant and noble-family titles does each save hold, and does the game add them by itself?

Two questions (djdarcy, 2026-11-24):
  A. Does the game add the empty titles on demand, during load or play, in a migrated save?
  B. Does a new game's save always hold every such title the game's files define?

Method, read-only: for each save, read its text through the package's own reader and collect every title key
written as `key=<name>` (quoted or not). Class the keys: static family titles (c_/d_/k_/e_/h_ + merchant_ or
nf_), dynamic titles (x_...), others. Compare the sets:
  - the game's files (common/landed_titles) against a fresh game's save       -> question B
  - a migrated save before load, after the game's re-save, and after years    -> question A
Known-answer case: `k_france` must be found as a key in every save (the reader and the pattern work), and the
fresh 1.21 save must hold `c_nf_doukas` (lint lists it as held there).

Run: python -I -X utf8 <this file> <game dir>   (from the repository root)
"""
import os
import re
import sys

sys.path.insert(0, os.getcwd())
from ck3_save_migrator.savefile import read_save  # noqa: E402

game = sys.argv[1]
SG = r"C:\Users\Extreme\Documents\Paradox Interactive\Crusader Kings III\save games"
V = r"C:\Users\Extreme\AppData\Local\Temp\claude\7578d54a5330c463\0896a31b-0fa2-4c7a-9e13-611341c3124d\scratchpad\verify"
SAVES = [
    ("fresh 1.21 game, at 987", r"private\data\originals\reference-1.21\ref_1_21_987_10_27.ck3"),
    ("fresh 1.21 game, soaked on", r"private\data\runs\2026-11-20__21-06-46__soak5-ref\soak__autosave.ck3"),
    ("untouched 1.20 game, converted by 1.21", SG + r"\MIGRATE_TEST__ref_1_20_conv.ck3"),
    ("1.8 route: tool output, before load", V + r"\b4_route.ck3"),
    ("1.8 route: the game's re-save of an output", r"private\data\b4\b1_route_resave_input.ck3"),
    ("1.20 path: the 1.20 save (v17)", SG + r"\MIGRATE_TEST__v17.ck3"),
    ("1.20 path: the game's re-save after conversion", r"private\data\b4\b4_v17_resave_input.ck3"),
    ("1.20 path: converted by the game, soaked on", r"private\data\runs\2026-11-20__20-49-10__soak5-conv\soak__autosave.ck3"),
    ("1.20 path: tool output, soaked on", r"private\data\runs\2026-11-20__20-57-27__soak5-ours\soak__autosave.ck3"),
]
KEY = re.compile(rb'\bkey="?([A-Za-z0-9_\-]+)"?')
FAM = re.compile(r"^[cdkeh]_(?:merchant|nf)_")
DATE = re.compile(rb'\bdate="?(\d+\.\d+\.\d+)"?')

# the game's own definitions
defined = set()
for root, _d, files in os.walk(os.path.join(game, "common", "landed_titles")):
    for f in files:
        if f.endswith(".txt"):
            for line in open(os.path.join(root, f), encoding="utf-8-sig", errors="replace"):
                m = re.match(r"\s*([cdkeh]_(?:merchant|nf)_[A-Za-z0-9_]+)\s*=\s*\{", line)
                if m:
                    defined.add(m.group(1))
print(f"family titles the game's files define (common/landed_titles): {len(defined)} "
      f"(merchant {sum('merchant' in k for k in defined)}, noble {sum('_nf_' in k for k in defined)})")

sets = {}
for label, path in SAVES:
    if not os.path.exists(path):
        print(f"MISSING FILE  {label}: {path}")
        continue
    save = read_save(path)
    data = max((m.data for m in save.members), key=len)
    keys = {k.decode("latin-1") for k in KEY.findall(data)}
    fam = {k for k in keys if FAM.match(k)}
    dyn = {k for k in keys if k.startswith("x_")}
    d = DATE.search(data)
    sets[label] = fam
    print(f"\n{label}\n  date {d.group(1).decode() if d else '?'}; k_france found: {'k_france' in keys}; "
          f"family titles {len(fam)} (merchant {sum('merchant' in k for k in fam)}, noble {sum('_nf_' in k for k in fam)}); "
          f"dynamic x_ titles {len(dyn)}; of the files' {len(defined)}: holds {len(fam & defined)}, "
          f"lacks {len(defined - fam)}; holds {len(fam - defined)} the files do not define")


def cmp(a, b, what):
    if a in sets and b in sets:
        gained, lost = sets[b] - sets[a], sets[a] - sets[b]
        print(f"\n{what}\n  gained {len(gained)}, lost {len(lost)}"
              + (f"; gained e.g. {sorted(gained)[:6]}" if gained else "")
              + (f"; lost e.g. {sorted(lost)[:6]}" if lost else ""))


print("\n=== question B: does a new game hold everything the files define?")
f = "fresh 1.21 game, at 987"
if f in sets:
    print(f"  files define {len(defined)}; the fresh save holds {len(sets[f] & defined)}; "
          f"defined and absent from it: {len(defined - sets[f])} e.g. {sorted(defined - sets[f])[:8]}")
    print(f"  c_nf_doukas in the fresh save: {'c_nf_doukas' in sets[f]}")
cmp(f, "fresh 1.21 game, soaked on", "fresh game: at 987 -> after its soak")
print("\n=== question A: does the game add them by itself?")
cmp("1.8 route: tool output, before load", "1.8 route: the game's re-save of an output",
    "1.8 route: tool output -> the game's re-save (note: the two files come from different tool versions)")
cmp("1.20 path: the 1.20 save (v17)", "1.20 path: the game's re-save after conversion",
    "1.20 path: the 1.20 save -> the game's re-save after conversion")
cmp("1.20 path: the game's re-save after conversion", "1.20 path: converted by the game, soaked on",
    "1.20 path: after conversion -> after years of play")
cmp("fresh 1.21 game, at 987", "untouched 1.20 game, converted by 1.21",
    "fresh 1.21 game vs an untouched 1.20 game the 1.21 game converted (gained = only in the converted one)")
