"""/measure: can "is_coastal" and "is_riverside_province" be read from the target game's map? (S2 step 1, 2026-11-29)

The 1.21 port district's trigger (common/scripted_triggers/district_triggers.txt:63, port_district_trigger) and 1.20's
tradeport terrain trigger (00_building_requirement_triggers.txt:194) are both ``OR = { is_coastal = yes
is_riverside_province = yes }``. host_rules evaluates neither, so the carry refuses every port (300 tradeports on the
route golden, the 2026-11-28 over-slots note).

READING TESTED: a land province is coastal when a pixel of it in map_data/provinces.png touches (4-neighbourhood) a pixel
of a province default.map lists under ``sea_zones``; riverside when it touches one listed under ``river_provinces``.
Lakes (``lakes``) are counted separately, since whether the game counts them is not known.

PREDICTION, written before the run: (1) every province holding a port district in the fresh 1.21 reference is in
coastal | riverside; (2) every province of the 1.20 v17 save holding a common_tradeport is too, unless the map moved;
(3) a minority of land provinces (well under half) is coastal | riverside. A port province in neither set falsifies
the reading (or shows lakes count).

Run: python -I -X utf8 tests/one-offs/thinking/coast-poc/coastal_from_the_map.py
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import gamestate as gs            # noqa: E402
from ck3_save_migrator.savefile import read_save          # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
REF = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
V17 = Path.home() / "Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3"


def classes(text: str) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for kind, form, body in re.findall(r"(?m)^\s*(\w+)\s*=\s*(LIST|RANGE)\s*\{([^}]*)\}", re.sub(r"#[^\n]*", "", text)):
        nums = [int(x) for x in body.split()]
        s = out.setdefault(kind, set())
        s.update(nums if form == "LIST" else range(nums[0], nums[1] + 1))
    return out


def province_ids(game: Path) -> np.ndarray:
    """provinces.png as an array of province ids (definition.csv: id;r;g;b;...)."""
    im = np.asarray(Image.open(game / "map_data/provinces.png").convert("RGB"), dtype=np.uint32)
    key = (im[..., 0] << 16) | (im[..., 1] << 8) | im[..., 2]
    lut = {}
    for line in (game / "map_data/definition.csv").read_text(encoding="utf-8-sig", errors="replace").splitlines():
        p = line.split(";")
        if len(p) >= 4 and p[0].isdigit() and all(x.strip().lstrip("-").isdigit() for x in p[1:4]):
            lut[(int(p[1]) << 16) | (int(p[2]) << 8) | int(p[3])] = int(p[0])
    keys, inv = np.unique(key, return_inverse=True)
    ids = np.array([lut.get(int(k), 0) for k in keys], dtype=np.int32)
    return ids[inv].reshape(key.shape)


def touching(pid: np.ndarray, targets: set[int]) -> set[int]:
    """Provinces with a pixel 4-adjacent to a pixel of a province in ``targets``."""
    t = np.isin(pid, np.fromiter(targets, dtype=np.int32))
    hit = set()
    for a, b, ta, tb in ((pid[:, :-1], pid[:, 1:], t[:, :-1], t[:, 1:]), (pid[:-1, :], pid[1:, :], t[:-1, :], t[1:, :])):
        hit.update(np.unique(a[tb & ~ta]).tolist())
        hit.update(np.unique(b[ta & ~tb]).tolist())
    return hit - targets - {0}


def ports_in_reference(g: bytes) -> set[int]:
    d = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "districts/database").body) if e.key}
    port = {k for k, b in d.items() if re.search(rb"\btype=port_district\b", b)}
    out = set()
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if e.key and e.key.isdigit():
            m = re.search(rb"\bdistricts=\{([^}]*)\}", g[e.open:e.close])
            if m and port & set(m.group(1).split()):
                out.add(int(e.key))
    return out


def tradeports_in_120(g: bytes) -> set[int]:
    out = set()
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if e.key and e.key.isdigit() and re.search(rb'type="?common_tradeport_\d', g[e.open:e.close]):
            out.add(int(e.key))
    return out


def main() -> None:
    t0 = time.time()
    cl = classes((GAME / "map_data/default.map").read_text(encoding="utf-8-sig", errors="replace"))
    pid = province_ids(GAME)
    water = cl["sea_zones"] | cl.get("lakes", set()) | cl["river_provinces"] | cl.get("impassable_seas", set())
    coastal, riverside = touching(pid, cl["sea_zones"]), touching(pid, cl["river_provinces"])
    lake = touching(pid, cl.get("lakes", set()))
    land = set(np.unique(pid).tolist()) - water - {0}
    coastal, riverside, lake = coastal & land, riverside & land, lake & land
    either = coastal | riverside
    print(f"map read in {time.time() - t0:.1f}s; land provinces {len(land)}; coastal {len(coastal)}; riverside "
          f"{len(riverside)}; either {len(either)} ({100 * len(either) / len(land):.0f}%); lake-adjacent {len(lake)}, "
          f"of them in neither {len(lake - either)}")
    ref = ports_in_reference(read_save(REF).gamestate)
    miss = ref - either
    print(f"(1) fresh 1.21 port districts: {len(ref)}; outside coastal|riverside: {len(miss)} "
          f"(of them lake-adjacent {len(miss & lake)}) {sorted(miss)[:20]}")
    if V17.is_file():
        tp = tradeports_in_120(read_save(V17).gamestate)
        miss = tp - either
        print(f"(2) v17 common_tradeport provinces: {len(tp)}; outside: {len(miss)} (lake-adjacent "
              f"{len(miss & lake)}) {sorted(miss)[:20]}")
    else:
        print("(2) v17 not found:", V17)


if __name__ == "__main__":
    main()
