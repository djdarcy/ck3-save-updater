"""/measure follow-up: why do Nimes (2016), Aix (2023) and Cammin (2826) hold a 1.20 common_tradeport but touch no sea
zone or river province on the 1.21 map? For each: what it touches (4- and 8-neighbourhood), and the nearest water
province by pixel distance. Run as coastal_from_the_map.py."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from coastal_from_the_map import GAME, classes, province_ids    # noqa: E402

cl = classes((GAME / "map_data/default.map").read_text(encoding="utf-8-sig", errors="replace"))
pid = province_ids(GAME)
kind = {p: k for k in ("sea_zones", "river_provinces", "lakes", "impassable_seas", "impassable_mountains")
        for p in cl.get(k, ())}
for p in (2016, 2023, 2826):
    ys, xs = np.nonzero(pid == p)
    y0, y1, x0, x1 = max(ys.min() - 60, 0), ys.max() + 61, max(xs.min() - 60, 0), xs.max() + 61
    win = pid[y0:y1, x0:x1]
    m = win == p
    n4, n8 = set(), set()
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
        sh = np.roll(np.roll(win, dy, 0), dx, 1)
        got = set(np.unique(sh[m]).tolist()) - {p}
        (n4 if dy == 0 or dx == 0 else n8).update(got)
    near = []
    wy, wx = np.nonzero(np.isin(win, list(kind)))
    if len(wy):
        d = np.sqrt(((wy[:, None] - (ys - y0)[None, :]) ** 2 + (wx[:, None] - (xs - x0)[None, :]) ** 2).min(1))
        for i in np.argsort(d)[:200]:
            q = int(win[wy[i], wx[i]])
            if q not in [a for a, _ in near]:
                near.append((q, round(float(d[i]), 1)))
    print(p, f"pixels {m.sum()}", "4-touch", sorted(n4), "diag-only", sorted(n8 - n4 - {0}),
          "water touched", sorted(q for q in n4 | n8 if q in kind),
          "nearest water", [(q, kind[q], dist) for q, dist in near[:4]])
