"""/measure: the border-forts gate's reading, its known answer on the fresh 1.21 reference (the director's order,
2026-11-29: the four unevaluated gates, any_neighboring_county first).

The gate (common/districts/regular_districts.txt, border_forts_district, can_construct_potential):
    county = { this != scope:holder.top_liege.capital_county
               any_neighboring_county = { exists = holder  holder.top_liege != scope:holder.top_liege } }
READING TESTED: scope:holder is the barony's holder; top_liege the top of his chain (land.Land.top_liege: the contract
liege, else the primary title's de facto liege holder); capital_county the county of the top liege's realm capital;
a neighbouring county one with a province adjacent to one of this county's provinces (mapdata.province_neighbours:
the pixels of provinces.png and adjacencies.csv's crossings).

PREDICTION: every province holding a border_forts_district passes both parts (0 exceptions), while a clear share of
held provinces fails (the control: the gate is not always true).

Read-only. python -I -X utf8 tests/one-offs/thinking/asset-set/border_forts_known_answer.py
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import gamestate as gs                          # noqa: E402
from ck3_save_migrator.carry_1_21 import barony_counties               # noqa: E402
from ck3_save_migrator.district_lint import EMPTY                      # noqa: E402
from ck3_save_migrator.land import Land                                # noqa: E402
from ck3_save_migrator.mapdata import barony_provinces, province_neighbours   # noqa: E402
from ck3_save_migrator.savefile import read_save                       # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
REF = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"


def main() -> None:
    g = read_save(REF).gamestate
    land = Land(g)
    bprov = barony_provinces(GAME)
    prov_barony = {p: b for b, p in bprov.items()}
    bcounty = barony_counties(GAME)
    county_provs = collections.defaultdict(set)
    for b, p in bprov.items():
        if b in bcounty:
            county_provs[bcounty[b]].add(p)
    nb = province_neighbours(GAME)
    D = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "districts/database").body) if e.key}
    forts, held = set(), set()
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if not (e.key and e.key.isdigit()):
            continue
        m = re.search(rb"\n\t\t\tdistricts=\{([^}]*)\}", g[e.open:e.close])
        ids = [i for i in (m.group(1).split() if m else []) if i != EMPTY and i in D]
        if any(re.search(rb"\btype=border_forts_district\b", D[i]) for i in ids):
            forts.add(int(e.key))
        if b"holding={" in g[e.open:e.close] and int(e.key) in prov_barony:
            held.add(int(e.key))

    def parts(p: int) -> tuple[bool | None, bool | None, str]:
        b = prov_barony.get(p)
        c = bcounty.get(b)
        h = land.holder_of(b.encode()) if b else None
        if not (c and h):
            return None, None, "no barony, county or holder"
        top = land.top_liege(h)
        cap = land.capital.get(top)
        capk = land.realms.key(cap) if cap else None
        capc = bcounty.get(capk.decode()) if capk else None
        a = c != capc
        neigh = {bcounty.get(prov_barony.get(q)) for x in county_provs[c] for q in nb.get(x, ())} - {c, None}
        bb = any((hc := land.holder_of(n.encode())) is not None and land.top_liege(hc) != top for n in neigh)
        return a, bb, f"{c} top {land.who(top)} capital county {capc}"
    exceptions = []
    for p in sorted(forts):
        a, b, why = parts(p)
        if not (a and b):
            exceptions.append((p, a, b, why))
    both = sum(1 for p in held if all(parts(p)[:2]))
    print(f"border_forts_district provinces: {len(forts)}; failing the reading (exceptions): {len(exceptions)}")
    for x in exceptions[:12]:
        print("   ", x)
    print(f"control: held provinces {len(held)}; passing both parts {both} ({100 * both / max(len(held), 1):.0f}%)")


if __name__ == "__main__":
    main()
