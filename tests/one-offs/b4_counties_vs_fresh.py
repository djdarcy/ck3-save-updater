"""B4's check (goal 2026-11-22__18-03-08; the S5 design's M2): how many counties in a save sit in a different de jure
duchy than a fresh game of the current version puts them in, by key. Read-only.

Counts every county present in both saves whose de jure liege's key differs, and lists them (the first 40). A county
the fresh game has and the save lacks, or one with no de jure liege in either, is not counted.

Usage: python -I tests/one-offs/b4_counties_vs_fresh.py <save> <fresh game's save>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import realms as R  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

_DJ = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"de_jure_liege=(\d+)")
_KEY = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"key=\"?([\w\-']+)\"?")


def county_duchies(path: str) -> dict[str, str]:
    g = read_save(path).gamestate
    keys, dj = {}, {}
    for e in R._blocks(g, "landed_titles/landed_titles"):
        if e.key and e.key.isdigit():
            b = g[e.open:min(e.close, e.open + 4096)]
            if k := _KEY.search(b):
                keys[e.key] = k.group(1).decode()
            if d := _DJ.search(b):
                dj[e.key] = d.group(1)
    return {k: keys.get(dj[i], "?") for i, k in keys.items() if k.startswith("c_") and i in dj}


def main(save: str, fresh: str) -> int:
    a, b = county_duchies(save), county_duchies(fresh)
    differ = sorted((c, a[c], b[c]) for c in a if c in b and a[c] != b[c])
    print(f"counties in both: {sum(c in b for c in a)}; in a different duchy than the fresh game: {len(differ)}")
    for c, x, y in differ[:40]:
        print(f"  {c}: {x} (fresh: {y})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
