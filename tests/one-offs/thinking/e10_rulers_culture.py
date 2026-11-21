"""E10, S2, A1 (goal 2026-11-21__15-06-39): living rulers (holders of a landed title) without a usable culture.

minor_court_position_salary tests `culture = {...}` inside `scope:liege`: a bare "culture trigger [ Failed context
switch ]" there means the court owner's culture cannot be read. Prediction (written first): carried saves have living
title holders without `culture=` (or with one the culture database lacks); the fresh game has none.

Usage: python -I tests/one-offs/thinking/e10_rulers_culture.py <save.ck3> [...]
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

for p in sys.argv[1:]:
    g = read_save(p).gamestate
    cultures = {e.key for e in gs.iter_entries(g, *gs.locate(g, "culture_manager/cultures").body) if e.key}
    holders = set()
    for e in gs.iter_entries(g, *gs.locate(g, "landed_titles/landed_titles").body):
        for m in re.findall(rb"\n\tholder=(\d+)", g[e.open:e.close]):
            holders.add(m)
    living = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "living").body) if e.key}
    rulers = [k for k in holders if k in living]
    none = [k for k in rulers if not re.search(rb"\n\tculture=\d+", living[k])]
    bad = [k for k in rulers if (m := re.search(rb"\n\tculture=(\d+)", living[k])) and m.group(1) not in cultures]
    print(f"{Path(p).name[:60]}: living rulers {len(rulers)}; without culture= {len(none)}; culture not in the "
          f"database {len(bad)}; examples without: {[k.decode() for k in none[:6]]}")
