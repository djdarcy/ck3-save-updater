"""Unit (a)'s design step (the director, 2026-11-25): the capital barons the 1.20 step's settling rule leaves landless,
by name, and what each of djdarcy's three ways would give each of them.

djdarcy's order (booked in the we-create design, addendum R, and the director's 08:0x message): who is count goes by
the larger claim (who holds more of the new county's baronies); where the count is not the capital's holder, (1) the
swap inside the county: the count takes the capital, the baron gets one of the count's other baronies there; else
(2) the baron as count under the winner, where the winner outranks a count; else (3) the capital's baron as count.

Reads the route's report (R17's ``settled`` rows whose baron's fate is "landless") and the route's output (holders,
domains, names). For the 1.20 path's capitals held by another, see e39_split_successors.py, section 4.

    python -I tests/one-offs/thinking/unita_31_landless.py <route report.json> <route output .ck3>
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import deadtitles as D, translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
RANK = {"b": 1, "c": 2, "d": 3, "k": 4, "e": 5, "h": 6}


def main(report: str, out: str) -> None:
    rep = json.load(open(report, encoding="utf-8"))
    rows = [s for r in rep["rules"] for s in (r.get("extra") or {}).get("settled", []) if isinstance(s, dict)
            and str(s.get("baron's fate", "")).startswith("landless")]
    g = read_save(out).gamestate
    ent = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if k:
            h = re.search(rb"\n\tholder=(\d+)", g[e.open:e.close])
            ent[k.decode()] = (i, int(h.group(1)) if h else None)
    key_of = {i: k for k, (i, _) in ent.items()}
    chars = dict(T.entries(g, "living"))

    def name(c):
        e = chars.get(c)
        m = re.search(rb'\n\tfirst_name="([^"]*)"', g[e.open:e.close]) if e else None
        return f"{m.group(1).decode()} ({c})" if m else str(c)

    def primary(c):
        e = chars.get(c)
        d = re.search(rb"\n\t\tdomain=\{\s*(\d+)", g[e.open:e.close]) if e else None
        return key_of.get(int(d.group(1)), "?") if d else "-"

    parent, _ = D.title_tree(GAME / "common" / "landed_titles")
    bar = defaultdict(list)
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_"):
            bar[p].append(k)
    ways = Counter()
    print(f"{len(rows)} capital barons left landless on the route\n")
    print("| county | capital | baron | count now (primary) | count's other baronies there | larger claim | way |")
    print("|---|---|---|---|---|---|---|")
    for s in sorted(rows, key=lambda s: s["new county"]):
        c, cap, baron, holder = s["new county"], s["barony"], s["baron"], s["new holder"]
        others = [b for b in bar.get(c, []) if b != cap and ent.get(b, (0, None))[1] == holder]
        # claims before the settling: the baron held the capital (and nothing else in the county, being landless
        # now); the count holds the capital now plus his other baronies there
        claim = "count" if len(others) >= 1 else "tie (1 each)" if not others else "baron"
        claim = "count" if len(others) > 1 else "tie" if len(others) == 1 else "baron"
        prim = primary(holder)
        if others:
            way = f"1 swap: {cap} to the count, {others[0]} to the baron"
        elif RANK.get(prim[:1], 0) > RANK["c"]:
            way = f"2 baron count of {c} under {prim}"
        else:
            way = f"3 baron count of {c} (the count's primary is {prim})"
        ways[way.split()[0]] += 1
        print(f"| {c} | {cap} | {name(baron)} | {name(holder)} ({prim}) | {', '.join(others) or '-'} | {claim} "
              f"| {way} |")
    print(f"\nby way: {dict(ways)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
