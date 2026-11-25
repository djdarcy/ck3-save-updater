"""For the director's question (2026-11-24, kind (b)): a baron made count of a carved county had a count as liege. Does
the game ever leave a count under a count? For each save: characters whose highest title is a county, by the highest
tier of their liege. Then the five barons' former lieges: their highest title, and their own liege.

Run: python -I tests/one-offs/thinking/kindb_count_under_count.py <label>=<save> [...]
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

RANK = {"b": 1, "c": 2, "d": 3, "k": 4, "e": 5, "h": 6}
FORMER = [b"33596804", b"33585306", b"50354748", b"16823831", b"67126799"]   # the five barons' lieges before

for arg in sys.argv[1:]:
    label, path = arg.split("=", 1)
    land = Land(read_save(path).gamestate)
    top: dict[bytes, int] = {}
    for k, t in land.by_key.items():
        h = land.holder_of(k)
        r = RANK.get(chr(k[0]))
        if h and r:
            top[h] = max(top.get(h, 0), r)
    counts = Counter()
    for c, r in top.items():
        if r != 2:
            continue
        lg = sorted(land.lieges.get(c) or ())
        counts["no liege" if not lg else "liege's top " + "".join(x for x, v in RANK.items() if v == top.get(lg[0], 0))] += 1
    print(f"== {label}: characters whose highest title is a county, by their liege's highest tier: {dict(counts)}")
    for f in FORMER:
        lg = sorted(land.lieges.get(f) or ())
        print(f"   former liege {land.who(f)}: top {''.join(x for x, v in RANK.items() if v == top.get(f, 0))}; "
              f"his liege {', '.join(land.who(x) for x in lg) or 'none'}")
