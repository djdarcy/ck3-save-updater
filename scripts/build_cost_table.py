"""Write game_data/costs/<build>/costs.json: each building's gold build cost in an old game build
(ck3_save_migrator.building_costs.build_cost_1_20), so lost_buildings can rank districts by what their old buildings
cost (district_rank=invested) for a player who no longer has the old game's files.

    python -I -X utf8 scripts/build_cost_table.py private/data/versions/1.20.1.2_public/game vanilla_1.20.1.2
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import building_costs    # noqa: E402

MANIFEST = """# What this build folder holds and where it came from; the rule is in game_data/README.md.
kind = "costs"
build = "{build}"
files = ["costs.json"]
obtained = "measured"
source = "the build's common/buildings and common/script_values: each building's gold cost, named values resolved"
script = "scripts/build_cost_table.py"
"""


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    game, build = Path(argv[0]), argv[1]
    costs = building_costs.build_cost_1_20(game)
    if not costs:
        print(f"no building costs under {game}")
        return 1
    out = ROOT / "ck3_save_migrator" / "game_data" / "costs" / build
    out.mkdir(parents=True, exist_ok=True)
    (out / "costs.json").write_text(json.dumps(dict(sorted(costs.items())), indent=0) + "\n", encoding="utf-8")
    (out / "manifest.toml").write_text(MANIFEST.format(build=build), encoding="utf-8")
    print(f"{out}: {len(costs)} buildings")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
