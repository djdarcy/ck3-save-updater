"""E42, for the lead and the director (2026-11-25 22:4x): does R44 put back the holding levels the game's 1.21 load
reset? Compares a 1.21 save before and after the update's repair pass, with the 1.20 witness beside them.

For each 1.21 save: every holding's district buildings, read through the holding's `holding_district` id into
`districts/database` and `buildings/database` (1.21 keeps buildings there, by id); the main building is the
district's first. For the 1.20 witness: the holding's inline `buildings` list.

    python -I tests/one-offs/thinking/e42_holding_tiers_before_after.py <before.ck3> <after.ck3> <witness_1_20.ck3> [province ...]

Prints the named provinces' buildings in all three, and the main buildings by family and level before and after.
Read-only.

PREDICTION (written before the run): R44 reported 274 edited, so the castles and temples at level 1 before should
mostly be at the witness's level after: b_kildare's temple_01 back to temple_02. Its monastic_schools_03 stays gone,
because R44 restores the main building only, and R42 (the regular buildings) writes only into districts the
conversion left empty.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.carry_1_21 import _entries, _holdings, _witness_mains  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


def holdings_121(g: bytes) -> dict[str, tuple[str, list[str]]]:
    """province -> (holding type, [building keys of its holding district, the main first])."""
    dist = _entries(g, "districts/database")
    blds = _entries(g, "buildings/database")
    out = {}
    for e, _, hb in _holdings(g):
        t = re.search(rb"\btype=\"?(\w+)", hb)
        hd = re.search(rb"\bholding_district=(\d+)", hb)
        keys = []
        if hd and hd.group(1).decode() in dist:
            db = dist[hd.group(1).decode()]
            bl = re.search(rb"buildings=\{([^}]*)\}", g[db.open:db.close])
            for bid in (bl.group(1).split() if bl else []):
                bb = blds.get(bid.decode())
                if bb is not None:
                    m = re.search(rb"\btype=\"?([^\s\"}]+)", g[bb.open:bb.close])
                    keys.append(m.group(1).decode() if m else "?")
        out[e.key.decode()] = (t.group(1).decode() if t else "?", keys)
    return out


def level(key: str) -> tuple[str, int]:
    head, _, tail = key.rpartition("_")
    return (head, int(tail)) if tail.isdigit() else (key, 0)


def main(argv: list[str]) -> int:
    before, after, witness = (read_save(p).gamestate for p in argv[:3])
    provinces = argv[3:]
    hb, ha, hw = holdings_121(before), holdings_121(after), _witness_mains(witness)
    for p in provinces:
        print(f"province {p}:")
        print(f"  1.20 witness : {' '.join(hw.get(p, [])) or '(no holding)'}")
        print(f"  1.21 before  : {hb.get(p, ('?', []))[0]}: {' '.join(hb.get(p, ('', []))[1])}")
        print(f"  1.21 after   : {ha.get(p, ('?', []))[0]}: {' '.join(ha.get(p, ('', []))[1])}")
    for label, h in (("before", hb), ("after", ha)):
        c = Counter()
        for _, (t, keys) in h.items():
            if keys:
                fam, lv = level(keys[0])
                c[(fam, lv)] += 1
        print(f"\nmain buildings {label} (family, level: count), castles, temples, cities, tribes:")
        for fam in ("castle", "temple", "city", "tribe"):
            row = sorted((lv, n) for (f, lv), n in c.items() if f == fam)
            print(f"  {fam:7} " + "  ".join(f"L{lv}: {n}" for lv, n in row))
    changed = [p for p in hb if p in ha and hb[p][1][:1] != ha[p][1][:1]]
    print(f"\nholdings whose main building changed: {len(changed)}")
    raised_to_witness = sum(1 for p in changed if ha[p][1][:1] and ha[p][1][0] in hw.get(p, []))
    print(f"  of them now the witness's own key: {raised_to_witness}")
    other = [p for p in hb if p in ha and hb[p][1][1:] != ha[p][1][1:]]
    print(f"holdings whose other district buildings changed: {len(other)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
