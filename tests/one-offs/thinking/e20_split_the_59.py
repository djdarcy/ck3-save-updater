"""E20: account for every character the player's realm loses across the game's 1.21 conversion (the director, 19:2x).

Run: python -I tests/one-offs/thinking/e20_split_the_59.py <pre-load output> <game re-save>

The realm is land.Land's (the land check's). For each character in the realm before and not after: gone from the
living (died or removed at conversion), or alive and out; landed or not (a non-empty domain); and whom he follows out
(the first ruler up his liege chain in the re-save, which is one of the rulers who left, or nobody). Characters who
joined the realm are listed the same way. Read-only.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


def top_of(L, c, seen=None):
    """The top of c's liege chain in L (contracts first, then the primary title's de facto liege holder)."""
    seen = seen or set()
    while c not in seen:
        seen.add(c)
        lg = next(iter(L.lieges.get(c, ())), None)
        if lg is None:
            ts = L.realms.domains.get(c) or []
            if ts and L.realms.holder(ts[0]) == c:
                t = L.realms.titles[ts[0]][b"de_facto_liege"]
                lg = L.realms.holder(t) if t else None
        if lg is None or lg == c:
            return c
        c = lg
    return c


def main(out_p, resave_p):
    lo, lr = Land(read_save(out_p).gamestate), Land(read_save(resave_p).gamestate)
    ro, rr = lo.realm(), lr.realm()
    left, joined = ro - rr, rr - ro
    print(f"realm before {len(ro)}, after {len(rr)}; left {len(left)}, joined {len(joined)}")
    kinds, tops = Counter(), Counter()
    for c in sorted(left):
        if c not in lr.realms.domains:
            k = "gone from the living"
        else:
            landed = bool(lr.realms.domains.get(c))
            k = "alive, out, " + ("landed" if landed else "unlanded")
            t = top_of(lr, c)
            tops[lr.who(t)] += 1
        kinds[k] += 1
        dom = lr.realms.domains.get(c) or lo.realms.domains.get(c) or []
        print(f"  {lo.who(c)}: {k}; domain before {len(lo.realms.domains.get(c) or [])} titles; "
              f"top after: {lr.who(top_of(lr, c)) if c in lr.realms.domains else '-'}")
    print(f"\nleft: {dict(kinds)}")
    print(f"whom they follow out (top of the chain after): {tops.most_common(15)}")
    jk = Counter("landed" if lr.realms.domains.get(c) else "unlanded" for c in joined)
    print(f"joined: {len(joined)} {dict(jk)}: {[lr.who(c) for c in sorted(joined)][:12]}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
