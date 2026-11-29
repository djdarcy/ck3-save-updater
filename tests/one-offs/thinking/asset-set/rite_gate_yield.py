"""/measure: what evaluating the rite (G4 of the asset-carry set) would change, before it is built.

village_hunter's gate (00_villages_district_buildings.txt): building_requirement_meat_allowed (no vegetarian culture
parameter; NOT rite = { rite_has_parameter = meat_forbidden }) AND one of four culture-parameter-and-terrain pairs.
The rite matters only where the rest passes. Counted over the route golden's hunting_grounds holdings with the
proposal's rows: the verdict on village_hunter_1 today (True / False / None), and how many are None only because of
the rite (legal if the rite part were answered "allowed").

PREDICTION: few or none, since the culture pairs fail first for most holdings (Irish has no village_hunter
parameter); hunting grounds then fall through to the manor as today.

Read-only. python -I -X utf8 tests/one-offs/thinking/asset-set/rite_gate_yield.py
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/one-offs/thinking/coast-poc"))
from carry_checks_before_after import GAME, GOLDEN, ref_sizes, six_slots   # noqa: E402

from ck3_save_migrator import carry_1_21 as C                         # noqa: E402
from ck3_save_migrator import host_rules as H                         # noqa: E402
from ck3_save_migrator.district_lint import Facts, province_facts, stage_two_facts   # noqa: E402
from ck3_save_migrator.savefile import read_save                      # noqa: E402

rules = H.load(str(GAME))
g0 = read_save(GOLDEN).gamestate
g = six_slots(g0)
sizes = ref_sizes()
base = province_facts(g, str(GAME), capitals="game")
facts = stage_two_facts(g, str(GAME), {k: Facts(v.place, sizes.get(k, 1)) for k, v in base.items()})
mains = C._witness_mains(g0)
hunting = [p for p, ks in mains.items() if any(k.startswith("hunting_grounds_") for k in ks) and p in facts]
verdict = collections.Counter()
rite_only = 0
gate = rules.b_potential["village_hunter_1"]
allowed = gate.replace("building_requirement_meat_allowed = yes",
                       "NOT = { culture = { has_cultural_parameter = vegetarianism_no_meat_buildings } }")
for p in hunting:
    v = rules.condition(gate, facts[p].place)
    verdict[v] += 1
    if v is None and rules.condition(allowed, facts[p].place) is True:
        rite_only += 1
print(f"hunting_grounds holdings: {len(hunting)}; village_hunter's gate today: {dict(verdict)}; "
      f"None only for the rite: {rite_only}")
