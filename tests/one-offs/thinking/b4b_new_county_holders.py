"""B4b's measurement, second part: who held the land of each county the game creates at the 1.21 conversion, who holds
the county after, and whether each is inside the player's realm before and after.

Run: python -I tests/one-offs/thinking/b4b_new_county_holders.py <pre-load output> <game re-save> <fresh 1.21 reference>

Before: the holders, in the pre-load output, of the new county's baronies that existed there, and of its parent county
(the county most of those baronies sat under). After: the new county's holder in the re-save. Realm: land.Land's
realm (the land check's, equal to the game's own listing by E18) in each save. Read-only.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from b4b_new_county_parents import liege_of  # noqa: E402


def main(out_p, resave_p, fresh_p):
    out, re_, fresh = liege_of(out_p), liege_of(resave_p), liege_of(fresh_p)
    lo, lr = Land(read_save(out_p).gamestate), Land(read_save(resave_p).gamestate)
    ro, rr = lo.realm(), lr.realm()
    print(f"player before {lo.who(lo.player)}, after {lr.who(lr.player)}; realm before {len(ro)}, after {len(rr)}")
    new = sorted(c for c in re_ if c.startswith("c_") and c not in out)
    tally = Counter()
    for c in new:
        baronies = [b for b, lg in fresh.items() if b.startswith("b_") and lg == c]
        held = [b for b in baronies if b in out]
        parents = Counter(out.get(b) for b in held)
        par = parents.most_common(1)[0][0] if parents else None
        bh = Counter(lo.holder_of(b.encode()) for b in held)
        par_h = lo.holder_of(par.encode()) if par else None
        after = lr.holder_of(c.encode())
        in_before = any(h in ro for h in bh if h) or (par_h in ro if par_h else False)
        in_after = after in rr if after else False
        same = after is not None and (after == par_h or after in bh)
        key = ("in" if in_before else "out") + "->" + ("in" if in_after else "out") + \
            ("; same holder" if same else ("; unheld" if after is None else "; new holder"))
        tally[key] += 1
        print(f"{c}: parent {par} held by {lo.who(par_h)}; baronies' holders "
              f"{', '.join(f'{lo.who(h)} x{n}' for h, n in bh.items()) or '-'}; after: {lr.who(after)}  [{key}]")
    print(f"\n{len(new)} counties; {dict(tally)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
