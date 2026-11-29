"""E53 hypothesis 1: are the unheld flagged capitals the baronies the transplant carried from the reference?

For an update's output, `holders --capitals`'s faults (toolbox.holders.capital_faults): counties whose flagged capital
barony nobody holds, or another holds. A barony counts as *carried* when the 1.21 reference has it and the save the
update read (the 1.8.1 original for the route, v17 for the 1.20 path) does not: the transplant copied it, and the
hypothesis is that the reference's capital flag rode along without its holder.

Prints, per fault kind, carried and not, with three examples each.

Read-only. Usage: python -I tests/one-offs/thinking/e53_unheld_capitals_carried.py <output> <the save it read> <reference>
"""
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.toolbox.holders import capital_faults  # noqa: E402
from ck3_save_migrator.toolbox.holdings import load, title_facts  # noqa: E402


def main():
    out_p, before_p, ref_p = (Path(a) for a in sys.argv[1:4])
    before = set(title_facts(read_save(before_p).gamestate)[0])
    ref = set(title_facts(read_save(ref_p).gamestate)[0])
    n, faults = capital_faults(load("out", out_p))
    print(f"{out_p.name}: {n} held counties")
    for kind, rows in faults.items():
        split = defaultdict(list)
        for r in rows:
            county, _, rest = r.partition(": ")
            barony = rest.split()[0].rstrip(",") if rest else ""
            carried = barony in ref and barony not in before
            split["carried" if carried else "not carried"].append(r)
        print(f"  {kind}: {len(rows)}; " + ", ".join(f"{k} {len(v)}" for k, v in sorted(split.items())))
        for k, v in sorted(split.items()):
            for r in v[:3]:
                print(f"      [{k}] {r}")


if __name__ == "__main__":
    main()
