"""How many holdings would carry more regular districts than their slots, choosing districts as the carry does?

The lead's read 2 (2026-11-28), second form. districts_over_slots.py took each family's FIRST listed successor; the
carry (carry_1_21.carry_districts) takes the first whose district host_rules finds enabled on the holding, checks each
building's legality at the district's primary, drops a district whose prerequisite is absent, and never keeps villages
with urban housing. Galway shows the difference: hunting_grounds' first successor, village_hunter (villages), is not
the one the carry takes there. This repeats the carry's choice with the same package calls, up to but not including
its slot cut, and counts the districts it would keep against the slots R40 gives (the 1.21 reference's
province_size_level, through host_rules.regular_slot_limit).

The successor table plus the 11-25 proposal's rows (for families still open in the table), read as the table would
read them once accepted.

PREDICTION: Galway is over: port, walls, villages (turbary), manor houses (hunting grounds) = 4 against 2 slots.
CONTROL: Galway's four, and a count no smaller than the first-listed form's minus refusals.

Read-only. Usage: python -I tests/one-offs/thinking/districts_over_slots_by_the_carry.py <output.ck3> <reference.ck3> <out.tsv>
"""
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import carry_1_21 as C  # noqa: E402
from ck3_save_migrator.district_lint import Facts, province_facts  # noqa: E402
from ck3_save_migrator.host_rules import HostRules, load  # noqa: E402
from ck3_save_migrator.mapdata import barony_provinces  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.toolbox.holdings import read as read_holdings  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
PROPOSAL = ROOT / ("private/claude/notes/testing/2026-11-25__22-51-12__claude_proposed-successors-for-the-61-open-"
                   "building-families.md")
# --assume-enabled: a gate host_rules cannot evaluate (port_district_trigger, for one) counts as open, not refused:
# the upper bound. Without it the count is the carry's own (it refuses what it cannot evaluate).
ASSUME = "--assume-enabled" in sys.argv
DEBUG = {a.split("=", 1)[1] for a in sys.argv if a.startswith("--debug=")}     # province ids to trace
sys.argv = [a for a in sys.argv if a != "--assume-enabled" and not a.startswith("--debug=")]


def table_with_proposal() -> tuple[dict, set]:
    table = C.load_successors()
    added = set()
    for line in PROPOSAL.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 6 and cells[1] and cells[1] not in ("family", "---"):
            fam, cell = cells[1], cells[5].strip("`")
            if fam in table and table[fam].get("successors"):
                continue
            try:
                succ = tomllib.loads("s = " + cell)["s"]
            except tomllib.TOMLDecodeError:
                continue
            if succ:
                table[fam] = {"successors": succ}
                added.add(fam)
    return table, added


def ref_levels(path: Path) -> dict[str, int]:
    from ck3_save_migrator import gamestate as gs
    g = read_save(path).gamestate
    out = {}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        m = re.search(rb"\n\t*province_size_level=(\d+)", g[e.open:e.close])
        if e.key and m:
            out[e.key.decode()] = int(m.group(1))
    return out


def main():
    out_p, ref_p, tsv = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    host = load(str(GAME))
    table, added = table_with_proposal()
    levels = ref_levels(ref_p)
    g = read_save(out_p).gamestate
    facts = province_facts(g, str(GAME), capitals="game")
    mains = C._witness_mains(g)
    holding_lines = {re.sub(r"_\d+$", "", d.primary) for d in host.districts.values() if d.kind == "holding" and d.primary}
    h = read_holdings("out", out_p)
    realm = set(h.realm)
    barony_of = {str(p): b for b, p in barony_provinces(GAME).items()}
    counts, rows, open_fams, refused = Counter(), [], Counter(), Counter()
    for pid, olds in mains.items():
        barony = barony_of.get(pid)
        holder = h.titles.get(barony, "") if barony else ""
        f = facts.get(pid)
        if not holder or f is None:
            continue
        place = f.place
        plan: dict[str, list[tuple[str, str]]] = {}
        for old in olds:
            fam = re.sub(r"_\d+$", "", old)
            if fam in holding_lines or host.wonder_district(old)[0]:
                continue
            row = table.get(fam)
            if row is None or not row.get("successors"):
                open_fams[fam] += 1
                continue
            for s in row["successors"]:
                ok = host.district_enabled(s["district"], place).ok
                if ok is not True and not (ASSUME and ok is None):
                    continue
                chain = C._chain(host, s["building"])
                if not chain:
                    continue
                want = min(C._lvl(old), C._lvl(chain[-1]))
                plan.setdefault(s["district"], []).append((old, next(k for k in chain if C._lvl(k) >= want)))
                break
            else:
                refused[fam] += 1
        for d in list(plan):                                 # the carry's prerequisite and villages/urban rules
            need = host.districts[d].unlocked_by
            if need and need not in plan:
                plan.pop(d)
        if "villages_district" in plan and "urban_housing_district" in plan:
            lose = min(("villages_district", "urban_housing_district"),
                       key=lambda d: (sum(C._lvl(o) for o, _ in plan[d]), len(plan[d])))
            plan.pop(lose)
        kept = {}
        for d, pairs in plan.items():                        # each building's legality at the district's primary
            line = C._chain(host, re.sub(r"_\d+$", "", host.districts[d].primary))
            need = max(host.level_req.get(k, 1) for _, k in pairs)
            primary = next((k for k in line if host.level(k) >= need), line[-1])
            ok = [k for _, k in pairs if host.building_legal(k, d, primary, place).ok is True
                  or (ASSUME and host.building_legal(k, d, primary, place).ok is None)]
            if ok:
                kept[d] = ok
        level = levels.get(pid, 1)
        slots = HostRules.regular_slot_limit(level)
        if pid in DEBUG:
            print(f"DEBUG {pid}: plan {plan}; kept {kept}; level {level}, slots {slots}")
        side = "realm" if holder in realm else "others"
        counts[(side, "held")] += 1
        counts[(side, "with districts")] += bool(kept)
        if len(kept) > slots:
            need_lvl = 0
            while HostRules.regular_slot_limit(need_lvl) < len(kept):
                need_lvl += 1
            counts[(side, "over")] += 1
            counts[(side, f"needs level {need_lvl} (size {need_lvl * 100})")] += 1
            counts[(side, "districts lost")] += len(kept) - slots
            rows.append((pid, barony, h.who(holder), side, str(level), str(slots), str(len(kept)), str(need_lvl),
                         "; ".join(f"{d}: {', '.join(v)}" for d, v in sorted(kept.items()))))
    with tsv.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("province\tbarony\tholder\tside\tref level\tslots\tdistricts\tneeds level\tdistricts kept\n")
        for r in sorted(rows, key=lambda r: (r[3], -int(r[6]), int(r[0]))):
            fh.write("\t".join(r) + "\n")
    print(f"proposal rows added to the table: {len(added)}")
    for side in ("realm", "others"):
        print(f"{side}: {counts[(side, 'held')]} held holdings, {counts[(side, 'with districts')]} would get districts, "
              f"{counts[(side, 'over')]} over their slots, {counts[(side, 'districts lost')]} districts beyond the slots")
        for k, n in sorted(counts.items()):
            if k[0] == side and k[1].startswith("needs"):
                print(f"    {k[1]}: {n}")
    print(f"families still with no successor: {len(open_fams)} kinds, {sum(open_fams.values())} buildings: "
          f"{open_fams.most_common(8)}")
    print(f"families whose every successor district is disabled on its holding: {refused.most_common(6)}")
    gal = [r for r in rows if r[0] == "20"]
    print("Galway:", gal[0][4:] if gal else "not over")
    print(f"written {tsv}")


if __name__ == "__main__":
    main()
