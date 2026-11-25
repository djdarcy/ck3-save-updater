"""Kind (b), N.1's four pairs (the we-create design's addendum N, 2026-11-25): every fact held in two places, counted
for one-sided instances across a save's titles (the lint line's first form):
  1. a title's de_jure_vassals lists X, and X's de_jure_liege is not that title (or the reverse);
  2. (the parent county's half of 1, counted the same way: a barony that left a county still listed by it);
  3. a county's de_jure_liege (its duchy) lists it in its de_jure_vassals;
  4. a title's de_facto_liege is the liege title of the holder's contract (the vassal contract's liege holds it).
Run it on a new game's save for the baseline and on an output; it reads only.

Run: python -I tests/one-offs/thinking/kindb_two_sided_pairs.py <label>=<save> [...]
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

TITLES = "landed_titles/landed_titles"
for arg in sys.argv[1:]:
    label, path = arg.split("=", 1)
    g = read_save(path).gamestate
    key, lieg, vass, dfl, hold = {}, {}, {}, {}, {}
    for i, e in T.entries(g, TITLES):
        b = g[e.open:e.close]
        k = T._depth0(g, e, T._KEY)
        key[i] = k.decode() if k else "?"
        m = re.search(rb"\n\tde_jure_liege=(\d+)", b)
        lieg[i] = int(m.group(1)) if m else None
        m = re.search(rb"\n\tde_jure_vassals=\{([^}]*)\}", b)
        vass[i] = [int(x) for x in m.group(1).split()] if m else []
        m = re.search(rb"\n\tde_facto_liege=(\d+)", b)
        dfl[i] = int(m.group(1)) if m else None
        m = re.search(rb"\n\tholder=(\d+)", b)
        hold[i] = int(m.group(1)) if m else None
    bad, ex = Counter(), {}
    for t, vs in vass.items():
        for v in vs:
            if v in lieg and lieg[v] != t:
                kind = "listed by a title, its de_jure_liege elsewhere" + (" (a county)" if key[t].startswith("c_") else "")
                bad[kind] += 1
                ex.setdefault(kind, f"{key[t]} lists {key.get(v)} (liege {key.get(lieg[v])})")
    for v, lg in lieg.items():
        if lg is not None and lg in vass and v not in vass[lg]:
            kind = "de_jure_liege names a title that does not list it" + (" (a county in its duchy)" if key[v].startswith("c_") else "")
            bad[kind] += 1
            ex.setdefault(kind, f"{key[v]} -> {key.get(lg)}")
    land = Land(g)
    for t, lg in dfl.items():
        h = hold.get(t)
        if lg is None or h is None:
            continue
        lh = hold.get(lg)
        cl = land.lieges.get(str(h).encode()) or set()
        if lh is not None and cl and str(lh).encode() not in cl:
            bad["de_facto_liege's holder is not the holder's contract liege"] += 1
            ex.setdefault("de_facto_liege's holder is not the holder's contract liege", f"{key[t]}")
    print(f"== {label}: " + ("; ".join(f"{k}: {n}" for k, n in sorted(bad.items())) or "no one-sided pair"))
    for k, e in sorted(ex.items()):
        print(f"   e.g. {k}: {e}")
