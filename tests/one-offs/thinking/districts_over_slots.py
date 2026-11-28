"""How many holdings would carry more regular districts than their slots? (the lead's read 2, 2026-11-28)

For each held holding of an update's output (1.20 layout: `provinces/N/holding/buildings`), the 1.20 buildings are
turned into 1.21 districts the way the carry would: each building's family (its key without the tier) through the
successor table (game_data/successors/vanilla_1.21.0/from_vanilla_1.20.1.2.toml) and, for families still open there,
the 11-25 proposal note, taking the first successor's district. One district per distinct district type. The slots are
what R40 would give the province: the 1.21 reference's `province_size_level` (a fresh game's history size), through
host_rules.regular_slot_limit ((level + 1) // 2 + 1). A holding is over when its districts outnumber its slots.

Prints the count, split into the player's realm and everyone else, with the size level each would need, and writes
one row per holding over the limit (TSV). Families with no successor in either source are counted apart: they place
no district.

PREDICTION: Galway (province 20) is over: four districts (port, walls, villages, manor houses), two slots at the
reference's level 1, needing level 5.
CONTROL: a province whose buildings all map to one district is never over.

Read-only. Usage: python -I tests/one-offs/thinking/districts_over_slots.py <output.ck3> <reference 1.21.ck3> <out.tsv>
"""
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.host_rules import HostRules  # noqa: E402
from ck3_save_migrator.mapdata import barony_provinces  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.toolbox.holdings import read as read_holdings  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
TABLE = ROOT / "ck3_save_migrator/game_data/successors/vanilla_1.21.0/from_vanilla_1.20.1.2.toml"
PROPOSAL = ROOT / ("private/claude/notes/testing/2026-11-25__22-51-12__claude_proposed-successors-for-the-61-open-"
                   "building-families.md")
TIER = re.compile(r"^(.*?)_(\d+)$")
TYPE = re.compile(rb'type="?([\w\-]+)"?')


def successors() -> tuple[dict[str, str], dict[str, str]]:
    """(family -> district, family -> where it came from: table or proposal)."""
    dist, src = {}, {}
    for fam, d in tomllib.loads(TABLE.read_text(encoding="utf-8"))["families"].items():
        if d.get("successors"):
            dist[fam], src[fam] = d["successors"][0]["district"], "table"
    for line in PROPOSAL.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 6 and cells[1] and cells[1] not in ("family", "---") and cells[1] not in dist:
            m = re.search(r'district\s*=\s*"([^"]+)"', cells[5])
            if m:
                dist[cells[1]], src[cells[1]] = m.group(1), "proposal"
    return dist, src


def ref_levels(g: bytes) -> dict[str, int]:
    out = {}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        m = re.search(rb"\n\t*province_size_level=(\d+)", g[e.open:e.close])
        if e.key and m:
            out[e.key.decode()] = int(m.group(1))
    return out


def needed_level(n: int) -> int:
    lvl = 0
    while HostRules.regular_slot_limit(lvl) < n:
        lvl += 1
    return lvl


def main():
    out_p, ref_p, tsv = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    dist, src = successors()
    levels = ref_levels(read_save(ref_p).gamestate)
    h = read_holdings("out", out_p)
    realm = set(h.realm)
    prov_barony = {str(p): b for b, p in barony_provinces(GAME).items()}
    g = read_save(out_p).gamestate
    over, counts, no_successor, held_n = [], Counter(), Counter(), 0
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if not e.key:
            continue
        pid = e.key.decode()
        at = g.find(b"buildings={", e.open, e.close)          # read by the grammar: the block's own closing brace
        if at < 0:
            continue
        op = at + len(b"buildings=")
        buildings = g[op + 1:gs.match_brace(g, op)]
        barony = prov_barony.get(pid)
        holder = h.titles.get(barony, "") if barony else ""
        if not holder:
            continue
        held_n += 1
        districts = {}
        for t in TYPE.findall(buildings):
            m = TIER.match(t.decode())
            fam = m.group(1) if m else t.decode()
            if fam in dist:
                districts.setdefault(dist[fam], []).append(t.decode())
            elif not re.match(r"^(castle|city|temple|tribe|nomad|herder|church|temple_citadel|.*_holding)", fam):
                no_successor[fam] += 1
        level = levels.get(pid, 1)
        slots = HostRules.regular_slot_limit(level)
        side = "realm" if holder in realm else "others"
        counts[(side, "held")] += 1
        if len(districts) > slots:
            counts[(side, "over")] += 1
            need = needed_level(len(districts))
            counts[(side, f"need level {need}")] += 1
            over.append((pid, barony or "?", h.who(holder), side, str(level), str(slots), str(len(districts)),
                         str(need), "; ".join(f"{d}: {', '.join(bs)}" for d, bs in sorted(districts.items()))))
    with tsv.open("w", encoding="utf-8", newline="\n") as f:
        f.write("province\tbarony\tholder\tside\tref level\tslots\tdistricts\tneeds level\tdistricts carried\n")
        for r in sorted(over, key=lambda r: (r[3], -int(r[6]), int(r[0]))):
            f.write("\t".join(r) + "\n")
    print(f"held holdings with buildings: {held_n}")
    for side in ("realm", "others"):
        print(f"  {side}: {counts[(side, 'held')]} held, {counts[(side, 'over')]} over their slots; "
              + ", ".join(f"{k[1]}: {n}" for k, n in sorted(counts.items()) if k[0] == side and k[1].startswith("need")))
    print(f"families with no successor in the table or the proposal (place no district): {len(no_successor)} kinds, "
          f"{sum(no_successor.values())} buildings; largest {no_successor.most_common(8)}")
    gal = [r for r in over if r[0] == "20"]
    print("control/prediction, Galway:", gal[0][4:] if gal else "not over")
    print(f"written {tsv}")


if __name__ == "__main__":
    main()
