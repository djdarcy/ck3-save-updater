"""set-house, step 1: which houses were founded in play by someone already alive (read only).

The experiment for the set-house measurement needs two game-written saves of one campaign between which a
character changed house. A cadet branch is the cleanest case: its founder was of the parent house the day before
the house's `found_date` and heads the new house the day after. This lists every house whose dynasty already had
an older house (so it is a cadet branch, not a new dynasty), whose `found_date` lies in a window, and whose first
head in `historical` was at least 16 on that date: the candidates for a bracketing pair of dated saves.

Prediction (2026-11-30, the generalist worker): the campaign's 1.8.1 save holds at least a handful of such
houses between 940 and 987, some inside the player's dynasty.

Usage: python -I -X utf8 tests/one-offs/thinking/set_house_cadets.py <save> [first_year last_year]
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

BIRTH = re.compile(rb'\n(\d+)=\{\r?\n\tfirst_name="([^"]*)"\r?\n\tbirth=(\d+\.\d+\.\d+)')


def day(s: str) -> int:
    y, m, d = map(int, s.split("."))
    return y * 372 + m * 31 + d


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    lo, hi = (int(argv[1]), int(argv[2])) if len(argv) > 2 else (940, 987)
    save = read_save(argv[0])
    g = save.gamestate
    print("save:", Path(argv[0]).name, "| date", re.search(rb"\ndate=(\S+)", g).group(1).decode())
    birth = {int(m.group(1)): (m.group(2).decode("utf-8", "replace"), m.group(3).decode()) for m in BIRTH.finditer(g)}
    db = gs.locate(g, "dynasties/dynasty_house")
    houses, by_dyn = [], defaultdict(list)
    for e in gs.iter_entries(g, db.open + 1, db.close):
        t = g[e.open:e.close]
        f = re.search(rb"found_date=(\d+\.\d+\.\d+)", t)
        dy = re.search(rb"\n\t*dynasty=(\d+)", t)
        if not f or not dy:
            continue
        h = re.search(rb"historical=\{ ([\d ]+)\}", t)
        n = re.search(rb'(?:localized_name|name)="([^"]*)"', t)
        key = e.key.decode() if isinstance(e.key, bytes) else e.key
        row = (f.group(1).decode(), key, n.group(1).decode("utf-8", "replace") if n else "?",
               int(h.group(1).split()[0]) if h else None, dy.group(1).decode())
        houses.append(row)
        by_dyn[row[4]].append(row)
    out = [r for r in houses if lo <= int(r[0].split(".")[0]) <= hi and r[3] in birth
           and day(r[0]) - day(birth[r[3]][1]) > 16 * 372 and any(day(o[0]) < day(r[0]) for o in by_dyn[r[4]])]
    out.sort(key=lambda r: day(r[0]))
    print(f"{len(houses)} houses; {len(out)} cadet houses founded {lo}-{hi} by someone aged 16 or more")
    print("found_date  house  name  first head (name, born)  dynasty  [the dynasty's older houses]")
    for r in out:
        older = [o[1] for o in by_dyn[r[4]] if day(o[0]) < day(r[0])]
        print(f"  {r[0]:<10} {r[1]:<8} {r[2]!r:<28} {r[3]} {birth[r[3]]}  dynasty {r[4]}  older {older[:4]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
