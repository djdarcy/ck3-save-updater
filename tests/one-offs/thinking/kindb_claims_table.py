"""Kind (b), the director's addendum R table (2026-11-25): for each carved county whose capital barony a campaign
person holds (the 36), read in our R54 output against 1.21's files: the capital's holder (H), the old county's count
(O, the holder of the county the capital sat in), how many of the carved county's baronies each holds directly, their
highest tiers, and whether O holds another barony in the carved county or in the old county to give in an exchange.
Sorted: "no conflict" (H holds at least as many as O, or O holds none of it), "exchange possible" (O holds more and has
another barony to give), "neither".

Run: python -I tests/one-offs/thinking/kindb_claims_table.py <our output> <the game's re-save> <1.21 game folder>
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import deadtitles as D  # noqa: E402
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

RANK = {"b": 1, "c": 2, "d": 3, "k": 4, "e": 5, "h": 6}


def titles(g):
    out = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if not k:
            continue
        b = g[e.open:e.close]
        h, dj = re.search(rb"\n\tholder=(\d+)", b), re.search(rb"\n\tde_jure_liege=(\d+)", b)
        out[k.decode()] = (i, int(h.group(1)) if h else None, int(dj.group(1)) if dj else None)
    return out


og, rg = (read_save(p).gamestate for p in sys.argv[1:3])
parent, _ = D.title_tree(Path(sys.argv[3]) / "common" / "landed_titles")
bar = {}
for k, p in parent.items():
    if k.startswith("b_") and p and p.startswith("c_"):
        bar.setdefault(p, []).append(k)
ot, rt = titles(og), titles(rg)
oid = {v[0]: k for k, v in ot.items()}
land = Land(og)
top = {}
for k, (i, h, _) in ot.items():
    if h is not None:
        top[h] = max(top.get(h, 0), RANK.get(k[0], 0))
tier = lambda c: next((x for x, v in RANK.items() if v == top.get(c, 0)), "-")  # noqa: E731
who = lambda c: land.who(str(c).encode()) if c is not None else "-"  # noqa: E731
sorts, lines = Counter(), []
for c in sorted(k for k in rt if k.startswith("c_") and k not in ot):
    bs = bar.get(c, [])
    cap = bs[0] if bs else None
    H = ot.get(cap, (0, None, None))[1] if cap else None
    if H is None:
        continue
    oc = oid.get(ot[cap][2]) if ot[cap][2] is not None else None
    O = ot[oc][1] if oc in ot else None
    held = Counter(ot[b][1] for b in bs if b in ot and ot[b][1] is not None)
    h_n, o_n = held.get(H, 0), held.get(O, 0) if O is not None else 0
    give = [b for b in bs[1:] if b in ot and ot[b][1] == O and O != H]
    if not give and oc:
        give = [b for b, p in ((k, oid.get(v[2])) for k, v in ot.items() if k.startswith("b_")) if p == oc
                and ot[b][1] == O and b != cap]
    if O is None or O == H or h_n >= o_n:
        s = "no conflict"
    elif give:
        s = "exchange possible"
    else:
        s = "neither"
    sorts[s] += 1
    lines.append(f"  {c}: capital {cap} {who(H)} ({tier(H)}, {h_n}); old county {oc} count {who(O)} ({tier(O)}, {o_n}); "
                 f"others {dict((who(k), n) for k, n in held.items() if k not in (H, O))}; -> {s}"
                 + (f" (could give {give[:2]})" if s == "exchange possible" else ""))
print(f"carved counties with a campaign-held capital: {sum(sorts.values())}; " + "; ".join(f"{k} {n}" for k, n in sorts.items()))
print("\n".join(lines))
