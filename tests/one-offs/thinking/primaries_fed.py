"""How many holdings have their needs met, at load and after play? (the lead's read 3, stocking)

For each save: holding primaries (castle_, city_, temple_, tribe_, church_, temple_citadel_, herder_camp_, nomad_camp_)
with any `fulfilled_trade_good_needs` item not `unmet_building_need`, their fulfilment instances (each worth
food_supply_add 25 on a food need, read 1), the other buildings likewise, the market totals (need, production), and
the save's date and size levels (how many provinces at each `province_size_level`).

Read-only. Usage: python -I tests/one-offs/thinking/primaries_fed.py label=save.ck3 [label=save.ck3 ...]
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

ITEM = re.compile(rb"fulfilled_trade_good_needs=(\w+)\s+trade_good_fullfilment_instances=(\d+)")
PRIM = re.compile(r"^(castle|city|temple|tribe|church|temple_citadel|herder_camp|nomad_camp)_\d+$")
DATE = re.compile(rb"\bdate=\"?([\d.]+)")


def main():
    print("save\tdate\tprimaries fed\tprimary instances\tother fed\tmarket need\tmarket production\tsize levels")
    for spec in sys.argv[1:]:
        label, _, path = spec.partition("=")
        s = read_save(path)
        g = s.gamestate
        d = DATE.search(s.meta or b"") or DATE.search(g, 0, 300000)
        c, inst = Counter(), Counter()
        for e in gs.iter_entries(g, *gs.locate(g, "buildings/database").body):
            b = g[e.open:e.close]
            t = re.search(rb"type=(\w+)", b)
            items = ITEM.findall(b)
            if not t or not items:
                continue
            kind = "primary" if PRIM.match(t.group(1).decode()) else "other"
            c[(kind, "n")] += 1
            c[(kind, "fed")] += any(st != b"unmet_building_need" for st, _ in items)
            inst[kind] += sum(int(n) for _, n in items)
        need = prod = 0
        for e in gs.iter_entries(g, *gs.locate(g, "trade_markets/database").body):
            b = g[e.open:e.close]
            need += sum(int(x) for x in re.findall(rb"\n\t+need=(\d+)", b))
            prod += sum(int(x) for x in re.findall(rb"\n\t+production=(\d+)", b))
        levels = Counter(int(x) for x in re.findall(rb"\n\t+province_size_level=(\d+)", g))
        print(f"{label}\t{d.group(1).decode() if d else '?'}\t{c[('primary', 'fed')]}/{c[('primary', 'n')]}"
              f"\t{inst['primary']}\t{c[('other', 'fed')]}/{c[('other', 'n')]}\t{need}\t{prod}\t"
              + " ".join(f"L{k}:{v}" for k, v in sorted(levels.items())))


if __name__ == "__main__":
    main()
