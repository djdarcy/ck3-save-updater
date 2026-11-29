"""/measure: step 3's report lines (rules/to_1_21._grown_report) on the route golden, with the 2026-11-25 proposal's
rows read as accepted (the shipped table grows no holding yet). Known answer (the director's acceptance, 2026-11-29):
Galway (20) 4 districts, level 1 -> 5, written 550, settles at 400 fed (level 4, 3 slots), 3 of 4 hold. Prints
Galway, the first inland (not coastal, not riverside) grown holding as the contrast, the realm / elsewhere split, and
the time for every grown holding's line.

Read-only. python -I -X utf8 tests/one-offs/thinking/asset-set/grow_report_lines.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/one-offs/thinking"))
sys.path.insert(0, str(ROOT / "tests/one-offs/thinking/coast-poc"))
from carry_checks_before_after import GAME, GOLDEN, ref_sizes, six_slots   # noqa: E402
from districts_over_slots_by_the_carry import table_with_proposal          # noqa: E402

from ck3_save_migrator import carry_1_21 as C                         # noqa: E402
from ck3_save_migrator.district_lint import Facts, province_facts, stage_two_facts   # noqa: E402
from ck3_save_migrator.host_rules import load                         # noqa: E402
from ck3_save_migrator.rules.to_1_21 import _grown_report             # noqa: E402
from ck3_save_migrator.savefile import read_save                      # noqa: E402

host = load(str(GAME))
table, _ = table_with_proposal()
g0 = read_save(GOLDEN).gamestate
g = six_slots(g0)
sizes = ref_sizes()
base = province_facts(g, str(GAME), capitals="game")
facts = stage_two_facts(g, str(GAME), {k: Facts(v.place, sizes.get(k, 1)) for k, v in base.items()})
r = C.carry_districts(g, host, g0, facts, table, tier_policy="raise")
t = time.time()
rep = _grown_report(r.gamestate, str(GAME), r.grown)
print(f"lines for {rep['grown']} grown holdings in {time.time() - t:.0f}s; realm {rep['grown_in_realm']} "
      f"(+{rep['levels_raised_in_realm']} levels), elsewhere {rep['grown_elsewhere']} "
      f"(+{rep['levels_raised_elsewhere']})")
galway = [x for x in rep["grown_holdings"] if "(20," in x]
print("Galway:", galway)
inland = next((x for (pid, *_), x in zip(r.grown, rep["grown_holdings"])
               if facts[pid].place.coastal is False and facts[pid].place.riverside is False), None)
print("inland contrast:", inland)
errs = [x for x in rep["grown_holdings"] if "not computed" in x]
print("lines without a settle point:", len(errs), errs[:3])
