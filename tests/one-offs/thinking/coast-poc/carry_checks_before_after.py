"""/measure: S2 step 1's acceptance check -- what the carry's four checks change, each step apart, on the route golden.

The director's check (building design addendum B, 2026-11-29): ports carried (the 300 tradeports no longer refused);
the count of holdings over their slots re-run (the true number behind the floor of 154, the tools worker's
2026-11-28 over-slots note).

Three arms, the carry run as R41 runs it (phase one, the golden stamped 1.20, with the table plus the 2026-11-25
proposal's rows read as accepted, as the over-slots probe read them):
  A  the carry at HEAD (git show HEAD:...carry_1_21.py), the facts R41 passed at HEAD (no water, no stage two)
  B  the carry at HEAD, the new facts (water from the map, stage_two_facts)
  C  the carry in the tree (fall through on refusal, no prerequisite drop), the new facts
So A->B is the facts and B->C the carry's two rule changes.

Slots: every holding is given six empty slots, so the carry's own slot cut runs at the slots R40 would give (the 1.21
reference's province_size_level through host_rules.regular_slot_limit) rather than the conversion's two; a holding is
over when the carry drops a district for the slot limit.

PREDICTION, before running: common_tradeport refused falls from ~300 to near 0 in B (the trigger now evaluated) but the
port is still dropped for want of urban housing in B; in C the ports stand. Tribal rows (palisades, war_camps,
longhouses) are written in B where the holder is tribal (a few hundred at most: most are refused because the holding is
not tribal). Over-slot holdings rise from A to C (more districts survive).

Read-only (writes nothing but its stdout). python -I -X utf8 tests/one-offs/thinking/coast-poc/carry_checks_before_after.py
"""
from __future__ import annotations

import collections
import importlib.util
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/one-offs/thinking"))
from ck3_save_migrator import carry_1_21 as NEW                       # noqa: E402
from ck3_save_migrator import gamestate as gs                         # noqa: E402
from ck3_save_migrator.district_lint import EMPTY, Facts, province_facts, stage_two_facts   # noqa: E402
from ck3_save_migrator.host_rules import load                         # noqa: E402
from ck3_save_migrator.savefile import read_save                      # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
GOLDEN = ROOT / "private/data/tools-worker/stocking/golden121_route.ck3"
REF = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
SCRATCH = Path(r"C:\Users\Extreme\AppData\Local\Temp\claude\7578d54a5330c463\432b5fd1-2af8-4008-baf1-c8e33f495795"
               r"\scratchpad")


def old_carry():
    src = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:ck3_save_migrator/carry_1_21.py"],
                         capture_output=True, check=True).stdout
    f = SCRATCH / "carry_1_21_head.py"
    f.write_bytes(src)
    spec = importlib.util.spec_from_file_location("ck3_save_migrator.carry_1_21_head", f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def six_slots(g: bytes) -> bytes:
    """Each held holding with a ``districts={ E x6 }`` line after its type, so the carry fills slots, not inserts."""
    line = b"\n\t\t\tdistricts={ " + b" ".join([EMPTY] * 6) + b" }"
    return re.sub(rb'(\n\t\tholding=\{\n\t\t\ttype="?\w+_holding"?)', lambda m: m.group(1) + line, g)


def ref_sizes() -> dict[str, int]:
    g = read_save(REF).gamestate
    out = {}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if e.key and e.key.isdigit():
            s = re.search(rb"\bprovince_size_level=(\d+)", g[e.open:e.close])
            out[e.key.decode()] = int(s.group(1)) if s else 1
    return out


def main() -> None:
    from districts_over_slots_by_the_carry import table_with_proposal
    t0 = time.time()
    host = load(str(GAME))
    table, added = table_with_proposal()
    if "--table-only" in sys.argv:                 # the shipped table alone, without the proposal's rows
        table, added = NEW.load_successors(), set()
    g0 = read_save(GOLDEN).gamestate
    g = six_slots(g0)
    sizes = ref_sizes()
    base = province_facts(g, str(GAME), capitals="game")
    plain = {k: Facts(type(v.place)(v.place.county_capital, v.place.holding, v.place.county_goods),
                      sizes.get(k, 1)) for k, v in base.items()}
    rich = stage_two_facts(g, str(GAME), {k: Facts(v.place, sizes.get(k, 1)) for k, v in base.items()})
    print(f"read in {time.time() - t0:.0f}s; table families with successors {sum(1 for r in table.values() if r.get('successors'))}"
          f" (proposal rows added {len(added)}); holdings {len(base)}")
    old = old_carry()
    fam = lambda k: re.sub(r"_\d+$", "", k)   # noqa: E731
    for name, mod, facts in (("A", old, plain), ("B", old, rich), ("C", NEW, rich)):
        t = time.time()
        r = mod.carry_districts(g, host, g0, facts, table, tier_policy="raise")
        over = {p for p, _, w in r.dropped if w.startswith("over the")}
        written_b = collections.Counter(fam(o) for p, d, keys, _ in r.written for o in keys)
        refused = collections.Counter(fam(o) for _, o, _ in r.refused)
        dropped = collections.Counter(w.split(" (")[0] if not w.startswith("over") else "over the slots"
                                      for _, _, w in r.dropped)
        dtypes = collections.Counter(d for _, d, _, _ in r.written)
        print(f"\n== {name} ({time.time() - t:.0f}s): districts {len(r.written)}, buildings "
              f"{sum(len(k) for *_, k, _ in r.written)}; holdings over their slots {len(over)} "
              f"(districts beyond {sum(1 for _, _, w in r.dropped if w.startswith('over'))} buildings)")
        print("   refused, top:", refused.most_common(12))
        print("   dropped:", dropped.most_common(8))
        print("   port districts written:", dtypes.get("port_district", 0), "| tribal military:",
              dtypes.get("tribal_military_district", 0), "| tribal economy:",
              dtypes.get("tribal_economy_prestige_district", 0), "| military:", dtypes.get("military_district", 0))
        print("   common_tradeport: refused", refused.get("common_tradeport", 0), "dropped",
              sum(1 for _, o, _ in r.dropped if fam(o) == "common_tradeport"))
        why = collections.Counter(w.split(":", 1)[-1].strip()[:90] for _, o, w in r.refused if fam(o) == "common_tradeport")
        print("   common_tradeport refusal reasons:", why.most_common(4))
        if name == "C":
            tw = collections.Counter(w[:100] for _, o, w in r.refused if fam(o) in ("palisades", "war_camps", "longhouses"))
            print("   tribal refusals:", tw.most_common(4))
            pl = [facts[p].place for p, o, _ in r.refused if fam(o) == "common_tradeport"]
            print("   tradeports refused, by cause:", collections.Counter(
                ("capital" if x.county_capital else "not a county capital",
                 "coast" if x.coastal else "lake only" if x.coastal is None else "no coast",
                 "river" if x.riverside else "no river") for x in pl).most_common())
            print("   over-slot holdings by slots and districts wanted:", collections.Counter(
                (NEW.HostRules.regular_slot_limit(facts[p].size_level),) for p in over).most_common(5))
            # lost_buildings=grow (the default since S2 step 3): the holdings grown and the levels raised
            print(f"   grow: holdings grown {len(r.grown)}, levels raised {sum(b - a for _, _, a, b, _ in r.grown)}; "
                  "by (districts, level before -> after):",
                  collections.Counter((n, a, b) for _, n, a, b, _ in r.grown).most_common(6))
            print("   Galway (20):", [x for x in r.grown if x[0] == "20"], [(d, k) for p, d, k, _ in r.written if p == "20"])
            print(f"   kept though culture-locked: {len(r.kept_locked)}, by family:",
                  collections.Counter(fam(o) for _, o, _ in r.kept_locked).most_common(8))
            rs = NEW.carry_districts(g, host, g0, facts, table, tier_policy="raise", lost_buildings="strict")
            print(f"   strict: districts {len(rs.written)}, buildings {sum(len(k) for *_, k, _ in rs.written)}, grown "
                  f"{len(rs.grown)}, holdings with districts past the slots "
                  f"{len({p for p, _, w in rs.dropped if w.startswith('over the')})}")


if __name__ == "__main__":
    main()
