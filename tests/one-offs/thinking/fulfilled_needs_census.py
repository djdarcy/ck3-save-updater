"""What do 1.21 saves record about buildings' trade-good needs being met, and how do the saves differ? (the lead's read 3)

A 1.21 building entry (`buildings/database`) carries `fulfilled_trade_good_needs = { { fulfilled_trade_good_needs=<state>
trade_good_fullfilment_instances=<n> } ... }`, one item per need of its definition. This counts, per save: buildings
with the block, items by state, items with instances > 0, and the same for Galway's own buildings (province 20's
holding and district buildings). It also sums each market's good_balances (need, production, surplus, import) so a
"deficit" can be read as need above what the market supplies.

Read-only. Usage: python -I tests/one-offs/thinking/fulfilled_needs_census.py label=save.ck3 [label=save.ck3 ...]
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

ITEM = re.compile(rb"fulfilled_trade_good_needs=(\w+)\s+trade_good_fullfilment_instances=(\d+)")
TYPE = re.compile(rb"type=(\w+)")


def section(g, path):
    try:
        return list(gs.iter_entries(g, *gs.locate(g, path).body))
    except gs.GamestateError:
        return []


def galway_buildings(g) -> set[str]:
    """building ids of province 20: its holding's district buildings (1.21 layout)."""
    ids = set()
    prov = next((e for e in section(g, "provinces") if e.key == b"20"), None)
    if prov is None:
        return ids
    body = g[prov.open:prov.close]
    dists = set(re.findall(rb"(?:holding_district|resource_district)=(\d+)", body))
    m = re.search(rb"districts=\{([^}]*)\}", body)
    if m:
        dists |= set(m.group(1).split())
    for e in section(g, "districts/database"):
        if e.key in dists:
            bm = re.search(rb"buildings=\{([^}]*)\}", g[e.open:e.close])
            if bm:
                ids |= {x.decode() for x in bm.group(1).split()}
    return ids


def main():
    for spec in sys.argv[1:]:
        label, _, path = spec.partition("=")
        g = read_save(path).gamestate
        bs = section(g, "buildings/database")
        with_block, states, positive = 0, Counter(), 0
        gal = galway_buildings(g)
        gal_rows = []
        for e in bs:
            body = g[e.open:e.close]
            items = ITEM.findall(body)
            if b"fulfilled_trade_good_needs" in body:
                with_block += 1
            for st, n in items:
                states[st.decode()] += 1
                positive += int(n) > 0
            if e.key and e.key.decode() in gal:
                t = TYPE.search(body)
                gal_rows.append((t.group(1).decode() if t else "?", Counter(s.decode() for s, _ in items),
                                 sum(int(n) for _, n in items)))
        mk = section(g, "trade_markets/database")
        tot = Counter()
        for e in mk:
            for k in ("need", "production", "surplus", "import"):
                tot[k] += sum(int(x) for x in re.findall(rb"\n\t+" + k.encode() + rb"=(\d+)", g[e.open:e.close]))
        print(f"\n== {label}: {len(bs):,} buildings, {with_block:,} with the block; items by state "
              f"{dict(states.most_common(6))}; items with instances > 0: {positive:,}")
        print(f"   markets {len(mk):,}: summed {dict(tot)}")
        print(f"   Galway (province 20): {len(gal_rows)} buildings")
        for t, st, n in gal_rows:
            print(f"      {t}: {dict(st)}; instances {n}")


if __name__ == "__main__":
    main()
