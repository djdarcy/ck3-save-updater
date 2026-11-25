"""The director's read 1 and 2 (2026-11-24, kind (b)): is "a county's holder holds its capital barony" an invariant?
The capital barony is the first barony listed under the county in the landed_titles files (checked against the save's
own capital where it has one). For each save: held counties whose capital barony is held by someone else. Then, for
the five barons made counts, whether their barony is the carved county's capital.

Run: python -I tests/one-offs/thinking/kindb_capital_invariant.py <landed_titles folder> <label>=<save> [...]
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import deadtitles as D  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

parent, _ = D.title_tree(Path(sys.argv[1]))
first: dict[str, str] = {}
for k, p in parent.items():                     # insertion order is file order: the first barony under each county
    if k.startswith("b_") and p and p.startswith("c_") and p not in first:
        first[p] = k
FIVE = {"c_vianden": "Isabeau", "c_taranto": "Adiva", "c_guastalla": "Folco", "c_volterra": "Rumetruda",
        "c_castellane": "Pernelle"}
print("the five's capital barony by the files:", {c: first.get(c) for c in FIVE})
for arg in sys.argv[2:]:
    label, path = arg.split("=", 1)
    land = Land(read_save(path).gamestate)
    held = other = unheld = 0
    examples = []
    for c, b in first.items():
        hc, hb = land.holder_of(c.encode()), land.holder_of(b.encode())
        if not hc or b.encode() not in land.by_key:
            continue
        held += 1
        if hb is None:
            unheld += 1
        elif hb != hc:
            other += 1
            if len(examples) < 6:
                examples.append(f"{c}: {land.who(hc)}, capital {b}: {land.who(hb)}")
    print(f"== {label}: held counties {held}; capital barony held by another {other}; capital unheld {unheld}")
    for e in examples:
        print("   ", e)
