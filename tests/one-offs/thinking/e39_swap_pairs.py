"""E39 / Gaeta (2026-11-25): what a swap inside a county touches, read on an output before the build.

For each kind (a) successor whose capital barony a campaign baron holds while the county's holder has a non-capital
barony in the same county: the two baronies' entries (holder, de_facto_liege, history tail), the two characters'
domain and realm_capital, and the baron's vassal contract (liege).

    python -I tests/one-offs/thinking/e39_swap_pairs.py <output save> c_gaeta:b_gaeta:b_fondi [...]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


def main(path: str, pairs: list[str]) -> None:
    g = read_save(path).gamestate
    ent = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if k:
            ent[k.decode()] = (i, g[e.open:e.close])
    chars = dict(T.entries(g, "living"))
    contracts = {}
    for p in ("vassal_contracts/active", "vassal_contracts/database"):
        try:
            for i, e in T.entries(g, p):
                b = g[e.open:e.close]
                v, lg = re.search(rb"\n\t+vassal=(\d+)", b), re.search(rb"\n\t+liege=(\d+)", b)
                if v and lg:
                    contracts.setdefault(int(v.group(1)), (p, i, int(lg.group(1))))
        except T.TranslationError:
            pass
    key_of = {i: k for k, (i, _) in ent.items()}
    for spec in pairs:
        c, cap, other = spec.split(":")
        print(f"\n== {c}: capital {cap}, the count's {other}")
        for k in (c, cap, other):
            i, b = ent[k]
            h = re.search(rb"\n\tholder=(\d+)", b)
            df = re.search(rb"\n\tde_facto_liege=(\d+)", b)
            hist = re.search(rb"\n\thistory=\{([^}]*)\}", b)
            print(f"  {k} (id {i}): holder {h.group(1).decode() if h else '-'}, de facto "
                  f"{key_of.get(int(df.group(1))) if df else '-'}, history tail "
                  f"{hist.group(1).decode().split()[-2:] if hist else '-'}")
        for who in {int(re.search(rb'\n\tholder=(\d+)', ent[k][1]).group(1)) for k in (cap, other)}:
            e = chars.get(who)
            b = g[e.open:e.close] if e else b""
            dom = re.search(rb"\n\t\tdomain=\{([^}]*)\}", b)
            rc = re.search(rb"\n\t\trealm_capital=(\d+)", b)
            ids = [int(x) for x in dom.group(1).split()] if dom else []
            print(f"  char {who}: domain {[key_of.get(x, x) for x in ids]}, realm_capital "
                  f"{key_of.get(int(rc.group(1))) if rc else '-'}, contract {contracts.get(who, '-')}"
                  f" (liege's domain head: {liege_head(g, chars, contracts.get(who), key_of)})")


def liege_head(g, chars, ct, key_of):
    if not ct:
        return "-"
    e = chars.get(ct[2])
    if not e:
        return "?"
    dom = re.search(rb"\n\t\tdomain=\{\s*(\d+)", g[e.open:e.close])
    return key_of.get(int(dom.group(1))) if dom else "-"


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
