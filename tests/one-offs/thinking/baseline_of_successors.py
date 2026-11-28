"""Do the 1.21 successors of carried 1.20 buildings add to the settlement-size baseline? (the lead's read 1a, 2026-11-28)

Reads the successor table (game_data/successors/vanilla_1.21.0/from_vanilla_1.20.1.2.toml) and the 11-25 proposal
note's "proposed successors" column, and for each successor building family prints its baseline adds per tier from
baseline_sources_1_21.py's TSV (block, value), separating the standing `province_modifier` adds from conditional ones
(a culture parameter, a county-capital add).

Read-only. Usage: python -I tests/one-offs/thinking/baseline_of_successors.py <baseline_sources_1_21.tsv>
"""
import csv
import re
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TABLE = ROOT / "ck3_save_migrator/game_data/successors/vanilla_1.21.0/from_vanilla_1.20.1.2.toml"
PROPOSAL = ROOT / ("private/claude/notes/testing/2026-11-25__22-51-12__claude_proposed-successors-for-the-61-open-"
                   "building-families.md")


def main():
    rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8"), delimiter="\t"))
    by_family: dict[str, dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        m = re.match(r"^(.*?)_(\d+)$", r["definition"])
        fam, tier = (m.group(1), int(m.group(2))) if m else (r["definition"], 0)
        by_family[fam][tier].append(f"{r['block'] or '(top)'}{'' if r['kind'] == 'province_size_baseline_add' else ' [capital]'}"
                                    f"={r['value']}")
    table = tomllib.loads(TABLE.read_text(encoding="utf-8"))["families"]
    chosen = {s["building"]: f for f, d in table.items() for s in d.get("successors", [])}
    proposed = {}
    for line in PROPOSAL.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 6 and cells[1] and cells[1] not in ("family", "---"):
            for b in re.findall(r'building\s*=\s*"([^"]+)"', cells[5]):
                proposed.setdefault(b, cells[1])
    print(f"successor families: {len(chosen)} in the table, {len(proposed)} proposed")
    for title, names in (("IN THE TABLE", chosen), ("PROPOSED 11-25", proposed)):
        print(f"\n== {title}")
        adds = 0
        for b in sorted(names):
            tiers = by_family.get(b)
            if not tiers:
                print(f"  {b:34} (from {names[b]}): no baseline add")
                continue
            adds += 1
            standing = {t: [x for x in v if x.startswith("province_modifier=")] for t, v in sorted(tiers.items())}
            other = sorted({x for v in tiers.values() for x in v if not x.startswith("province_modifier=")})
            print(f"  {b:34} (from {names[b]}): standing " +
                  ", ".join(f"t{t} {'/'.join(x.split('=')[1] for x in v) or '-'}" for t, v in standing.items()) +
                  (f"; conditional {other}" if other else ""))
        print(f"  -> {adds} of {len(names)} add to the baseline")


if __name__ == "__main__":
    main()
