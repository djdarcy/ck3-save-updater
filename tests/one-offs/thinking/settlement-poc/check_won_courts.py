"""Unit 4 (4), the director's checks 1 and 3 on the route: for every county whose holder changed between two outputs
(before and after this unit), where did its old holder go? Prints one line per county (key, from, to, the old
holder's fate) and the totals: still landed, at a court, at no court. A court is good when its host is alive, holds
land, and is not himself one of the displaced. Also counts the displaced rulers' own vassal contracts before, and
whether each vassal has a liege after.

    python -I tests/one-offs/thinking/settlement-poc/check_won_courts.py BEFORE.ck3 AFTER.ck3

Read-only.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import settlement_ck3 as A       # noqa: E402
from ck3_save_migrator import translate as T            # noqa: E402
from ck3_save_migrator.savefile import read_save        # noqa: E402


def people(g: bytes) -> dict[int, dict]:
    out = {}
    for i, e in T.entries(g, "living"):
        b = g[e.start:e.end]
        dom = re.search(rb"\n\t\tdomain=\{([^}]*)\}", b)
        emp = re.search(rb"\n\t+employer=(\d+)", b)
        vc = re.search(rb"\n\t\tvassal_contracts=\{([^}]*)\}", b)
        out[i] = {"domain": dom.group(1).split() if dom else [], "employer": int(emp.group(1)) if emp else None,
                  "contracts": [int(x) for x in vc.group(1).split()] if vc else []}
    return out


def contracts(g: bytes) -> dict[int, tuple[int | None, int | None]]:
    out = {}
    # our outputs are written in 1.20's layout (active); a save the 1.21 game writes keeps them under database
    kind = "vassal_contracts/active" if b"\nvassal_contracts={\n\tactive={" in g else "vassal_contracts/database"
    for i, e in T.entries(g, kind):
        b = g[e.start:e.end]
        v = re.search(rb"\n\t+vassal=(\d+)", b)
        lg = re.search(rb"\n\t+liege=(\d+)", b)
        out[i] = (int(v.group(1)) if v else None, int(lg.group(1)) if lg else None)
    return out


def main(before: str, after: str) -> int:
    gb, ga = read_save(before).gamestate, read_save(after).gamestate
    tb, ta = A._titles(gb), A._titles(ga)
    moved = sorted(k for k in tb if k.startswith("c_") and k in ta and tb[k][1] != ta[k][1] and tb[k][1] is not None)
    pa, pb = people(ga), people(gb)
    ka, kb = contracts(ga), contracts(gb)
    displaced = {tb[k][1] for k in moved}
    fate = Counter()
    for k in moved:
        x, new = tb[k][1], ta[k][1]
        p = pa.get(x)
        if p is None:
            f = "not among the living"
        elif p["domain"]:
            f = f"still landed ({len(p['domain'])} titles)"
        elif p["employer"] is None:
            f = "AT NO COURT"
        else:
            h = pa.get(p["employer"])
            ok = h is not None and h["domain"] and p["employer"] not in displaced
            f = f"at {p['employer']}'s court" + ("" if ok else " (HOST BAD: dead, landless or displaced)")
        fate[f.split(" (")[0].split("'s")[0] if not f.startswith("at ") else ("court ok" if "HOST BAD" not in f
                                                                               else "court bad")] += 1
        print(f"{k}: {x} -> {new}; {f}")
    print("totals:", dict(fate))
    # the displaced rulers' own vassals: contracts with them as liege before, and the liege after
    vb = {i: v for i, (v, lg) in kb.items() if lg in displaced}
    still = Counter()
    for i, v in vb.items():
        lg = ka.get(i, (None, None))[1]
        still["contract gone" if i not in ka else "liege still displaced" if lg in displaced and not pa.get(lg, {})
              .get("domain") else "has a landed liege"] += 1
    print(f"vassal contracts of the displaced before: {len(vb)}; after: {dict(still)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
