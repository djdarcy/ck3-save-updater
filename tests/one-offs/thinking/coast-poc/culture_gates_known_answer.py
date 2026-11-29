"""/measure: the cultural-parameter reading's known answers (the director's contract, 2026-11-29).

READING TESTED: a culture's parameters are the union of the ``parameters = { }`` of its traditions (the save's own
``traditions={ }``, so a hybrid or divergent culture reads its own list), its pillars (ethos, heritage, language,
martial_custom) and its discovered innovations, as the installed game's common/culture defines them; ``culture = { }``
in a building's gate is the province's (in 1.21 the county's) culture, ``scope:holder.culture`` and
``county.holder.culture`` the holder's.

(1) Every building standing in the fresh 1.21 reference whose verdict changes when every cultural parameter is
granted must be legal under the culture the save gives it: 0 exceptions, or the reading is wrong. The arms: the real
facts, and the same facts with every parameter granted (host_rules.ALL_PARAMETERS); a building legal only in the
second is an exception.
(2) Galway (province 20) in the route golden: does its county's culture have wetlanders_turbary_common? Said either way.

PREDICTION, before the run: (1) 0 exceptions among the culture-gated buildings present (some hundreds); (2) not known
beforehand; the oracle's 22:52 note said Irish, and an earlier read gave "bavarian" and was not trusted.

Read-only. python -I -X utf8 tests/one-offs/thinking/coast-poc/culture_gates_known_answer.py
"""
from __future__ import annotations

import collections
import re
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import gamestate as gs                                  # noqa: E402
from ck3_save_migrator import host_rules as H                                  # noqa: E402
from ck3_save_migrator.district_lint import EMPTY, province_facts, stage_two_facts   # noqa: E402
from ck3_save_migrator.savefile import read_save                               # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
REF = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
GOLDEN = ROOT / "private/data/tools-worker/stocking/golden121_route.ck3"


def standing(g: bytes):
    """(province, district type, primary, building) for every building in a regular, resource or duchy-capital
    district of the save."""
    D = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "districts/database").body) if e.key}
    B = {e.key: re.search(rb"type=(\S+)", g[e.open:e.close]).group(1).decode()
         for e in gs.iter_entries(g, *gs.locate(g, "buildings/database").body) if e.key}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if not (e.key and e.key.isdigit()):
            continue
        body = g[e.open:e.close]
        ids = re.findall(rb"\n\t\t\t(?:resource_district|duchy_capital_district)=(\d+)", body)
        rd = re.search(rb"\n\t\t\tdistricts=\{([^}]*)\}", body)
        ids += rd.group(1).split() if rd else []
        for i in ids:
            if i == EMPTY or i not in D:
                continue
            t = re.search(rb"\btype=(\w+)", D[i]).group(1).decode()
            bl = re.search(rb"buildings=\{([^}]*)\}", D[i])
            keys = [B.get(b, "?") for b in (bl.group(1).split() if bl else []) if b != EMPTY]
            for k in keys[1:]:
                yield e.key.decode(), t, keys[0], k


def main() -> None:
    host = H.load(str(GAME))
    g = read_save(REF).gamestate
    facts = stage_two_facts(g, str(GAME), province_facts(g, str(GAME)))
    gated, exceptions, by_building = 0, [], collections.Counter()
    for pid, d, primary, k in standing(g):
        f = facts.get(pid)
        if f is None or d not in host.districts:
            continue
        real = host.building_legal(k, d, primary, f.place)
        free = host.building_legal(k, d, primary, replace(f.place, culture_parameters=H.ALL_PARAMETERS,
                                                          holder_culture_parameters=H.ALL_PARAMETERS))
        if real.ok == free.ok:
            continue
        gated += 1
        by_building[re.sub(r"_\d+$", "", k)] += 1
        if free.ok is True and real.ok is not True:
            exceptions.append((pid, k, real.why))
    print(f"(1) buildings whose verdict a cultural parameter changes: {gated}; legal only with every parameter "
          f"granted (exceptions): {len(exceptions)}")
    print("    by family:", by_building.most_common(12))
    for x in exceptions[:15]:
        print("    exception:", x)
    gg = read_save(GOLDEN).gamestate
    ff = stage_two_facts(gg, str(GAME), province_facts(gg, str(GAME), capitals="game"))
    p = ff["20"].place
    print("(2) Galway: wetlanders_turbary_common in its county culture's parameters:",
          None if p.culture_parameters is None else "wetlanders_turbary_common" in p.culture_parameters,
          "| terrain", p.terrain, "| holder's culture has it:",
          None if p.holder_culture_parameters is None else "wetlanders_turbary_common" in p.holder_culture_parameters)


if __name__ == "__main__":
    main()
