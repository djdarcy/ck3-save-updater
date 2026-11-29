"""Write game_data/map/<build>/water.json: which land provinces of a game's map touch a sea zone, a river province or a
lake (ck3_save_migrator.mapdata.compute_water), with the sha256 of the three map files it was read from, so the
package uses it only for that same map; and neighbours.json, each land province's land neighbours
(mapdata.compute_neighbours, with adjacencies.csv's crossings and its hash). Needs numpy and Pillow.

    python -I -X utf8 scripts/map_water_table.py "E:/SteamLibrary/steamapps/common/Crusader Kings III/game" vanilla_1.21.0
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import mapdata    # noqa: E402

MANIFEST = """# What this build folder holds and where it came from; the rule is in game_data/README.md.
kind = "map"
build = "{build}"
files = ["water.json", "neighbours.json"]
obtained = "measured"
source = "the game's map_data (provinces.png, definition.csv, default.map): land provinces touching water, ids only"
script = "scripts/map_water_table.py"
"""


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    game, build = Path(argv[0]), argv[1]
    hashes = mapdata.map_hashes(game)
    if hashes is None:
        print(f"no map under {game}")
        return 1
    data = {"sha256": hashes, **mapdata.compute_water(game)}
    out = ROOT / "ck3_save_migrator" / "game_data" / "map" / build
    out.mkdir(parents=True, exist_ok=True)
    (out / "water.json").write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    import hashlib
    nh = {f: hashlib.sha256((game / f).read_bytes()).hexdigest() for f in mapdata.NEIGHBOUR_FILES}
    nb = {"sha256": nh, "neighbours": mapdata.compute_neighbours(game)}
    (out / "neighbours.json").write_text(json.dumps(nb, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"neighbours: {len(nb['neighbours'])} land provinces with land neighbours")
    (out / "manifest.toml").write_text(MANIFEST.format(build=build), encoding="utf-8")
    print(f"{out}: coastal {len(data['coastal'])}, riverside {len(data['riverside'])}, lake {len(data['lake'])}, "
          f"land {len(data['land'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
