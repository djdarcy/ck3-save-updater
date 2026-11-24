"""E20, in every realm: rulers who had a liege before the 1.21 conversion and, after it, hold a county the game created,
with no liege. Run on the control (an untouched 1.20 save) and on our output, the same way.

Run: python -I tests/one-offs/thinking/e20_made_independent.py <before (1.20)> <after (the game's 1.21 re-save)>

A liege is a vassal contract naming one, or the primary title's de facto liege held by someone else (land.Land's
reading, the land check's). Read-only.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


def liege(L, c):
    lg = next(iter(L.lieges.get(c, ())), None)
    if lg:
        return lg
    ts = L.realms.domains.get(c) or []
    if ts and L.realms.holder(ts[0]) == c:
        t = L.realms.titles[ts[0]][b"de_facto_liege"]
        h = L.realms.holder(t) if t else None
        return h if h != c else None
    return None


def main(before_p, after_p):
    lb, la = Land(read_save(before_p).gamestate), Land(read_save(after_p).gamestate)
    keys_before = set(lb.by_key)
    new_counties = {k for k in la.by_key if k.startswith(b"c_") and k not in keys_before}
    made, kept = [], 0
    for c, ts in la.realms.domains.items():
        if not ts or la.realms.holder(ts[0]) != c:
            continue
        prim = la.realms.titles[ts[0]][b"key"]
        if prim not in new_counties or c not in lb.realms.domains:
            continue
        had = liege(lb, c)
        if had is None:
            continue
        now = liege(la, c)
        if now is None:
            made.append((lb.who(c), prim.decode(), lb.who(had)))
        else:
            kept += 1
    print(f"counties the game created: {len(new_counties)}; rulers whose primary is one, who had a liege before: "
          f"{len(made) + kept}; made independent: {len(made)}; kept a liege: {kept}")
    for who, prim, had in made:
        print(f"  {who}: now primary {prim}, no liege; before, liege {had}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
