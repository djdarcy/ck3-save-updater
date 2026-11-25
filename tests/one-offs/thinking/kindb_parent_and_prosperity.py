"""Kind (b), the director's two reads (2026-11-25): for each county the game created at load (its re-save of our R54
output against that output), the parent county (the county its capital barony sat in, in our output): (1) for the 19
with no campaign holding, is the game's pick the parent county's holder? (2) for all 69, the created county's
prosperity in the re-save against the parent's, and the total lost.

Run: python -I tests/one-offs/thinking/kindb_parent_and_prosperity.py <our output> <the game's re-save> <1.21 game>
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import deadtitles as D  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

TITLES = "landed_titles/landed_titles"


def titles(g):
    out = {}
    for i, e in T.entries(g, TITLES):
        k = T._depth0(g, e, T._KEY)
        if not k:
            continue
        b = g[e.open:e.close]
        h, dj = re.search(rb"\n\tholder=(\d+)", b), re.search(rb"\n\tde_jure_liege=(\d+)", b)
        out[k.decode()] = (i, int(h.group(1)) if h else None, int(dj.group(1)) if dj else None)
    return out


def counties(g):
    cm = gs.locate(g, "county_manager/counties")
    out = {}
    for m in re.finditer(rb"\n\t\t(c_\w+)=\{", g[cm.open:cm.close]):
        s = cm.open + m.end() - 1
        body = g[s:gs.match_brace(g, s)]
        f = lambda key: (lambda x: float(x.group(1)) if x else None)(re.search(rb"\n\t\t\t" + key + rb"=([\d.]+)", body))  # noqa: E731
        out[m.group(1).decode()] = (f(b"prosperity") if f(b"prosperity") is not None else f(b"development"),
                                    f(b"county_control"))
    return out


out_g, re_g = (read_save(p).gamestate for p in sys.argv[1:3])
parent, _ = D.title_tree(Path(sys.argv[3]) / "common" / "landed_titles")
first = {}
for k, p in parent.items():
    if k.startswith("b_") and p and p.startswith("c_") and p not in first:
        first[p] = k
ot, rt = titles(out_g), titles(re_g)
oid = {v[0]: k for k, v in ot.items()}
oc, rc = counties(out_g), counties(re_g)
land = Land(re_g)
created = sorted(k for k in rt if k.startswith("c_") and k not in ot)
picks, lost, rows = [], 0.0, []
for c in created:
    cap = first.get(c)
    par = oid.get(ot[cap][2]) if cap in ot and ot[cap][2] is not None else None
    campaign = any(ot.get(b, (0, None))[1] for b, p in parent.items() if p == c)
    par_h = ot[par][1] if par in ot else None
    new_h = rt[c][1]
    if not campaign:
        picks.append((c, par, par_h == new_h, land.who(str(new_h).encode()) if new_h else None,
                      land.who(str(par_h).encode()) if par_h else None))
    pp, cp = (oc.get(par) or (None, None))[0], (rc.get(c) or (None, None))[0]
    if pp and (cp or 0) < pp:
        lost += pp - (cp or 0)
        rows.append((c, par, pp, cp))
print(f"the 19 (no campaign holding): {len(picks)}; the game's pick is the parent county's holder in "
      f"{sum(1 for p in picks if p[2])}")
for p in picks:
    if not p[2]:
        print(f"   {p[0]} (parent {p[1]}): the game chose {p[3]}, the parent's holder is {p[4]}")
print(f"prosperity: {len(rows)} of {len(created)} created counties sit below their parent; total lost {lost:.0f}")
print("   e.g.", rows[:8])
