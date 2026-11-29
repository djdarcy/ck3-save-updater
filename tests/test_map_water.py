"""The map's water (mapdata.compute_water, water_neighbours; district_lint.water_facts): which land provinces touch a
sea zone, a river province or a lake, the facts behind the game's ``is_coastal`` and ``is_riverside_province`` (S2
step 1, 2026-11-29; the measure: tests/one-offs/thinking/coast-poc/).

compute_water needs numpy and Pillow, which the package does not depend on: these tests skip without them, and the
package then reads the table it ships for the vanilla map."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ck3_save_migrator import mapdata

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")

# one row of pixels, left to right: sea 10 | land 1 | land 2 | lake 11 | land 3 | river 12 | land 5 | land 4
ROW = [10, 1, 2, 11, 3, 12, 5, 4]


def tiny_map(tmp_path: Path) -> Path:
    colour = {p: (p * 7 % 256, p * 13 % 256, p * 29 % 256) for p in set(ROW)}
    px = np.array([[colour[p] for p in ROW]], dtype=np.uint8)
    d = tmp_path / "map_data"
    d.mkdir()
    Image.fromarray(px, "RGB").save(d / "provinces.png")
    (d / "definition.csv").write_text("0;0;0;0;x;x;\n" + "".join(
        f"{p};{r};{g};{b};P{p};x;\n" for p, (r, g, b) in sorted(colour.items())), encoding="utf-8")
    (d / "default.map").write_text("sea_zones = LIST { 10 }\nlakes = LIST { 11 }  # a lake\n"
                                   "river_provinces = RANGE { 12 12 }\n", encoding="utf-8")
    return tmp_path


def test_a_province_is_coastal_riverside_or_by_a_lake_from_the_pixels_it_touches(tmp_path):
    w = mapdata.compute_water(tiny_map(tmp_path))
    assert w == {"coastal": [1], "riverside": [3, 5], "lake": [2, 3], "land": [1, 2, 3, 4, 5]}


def test_neighbours_are_the_land_provinces_whose_pixels_touch_and_the_straits(tmp_path):
    """mapdata.compute_neighbours (2026-11-29, the border-forts gate): land provinces touching in provinces.png, and
    adjacencies.csv's crossings; water provinces are never neighbours."""
    game = tiny_map(tmp_path)
    assert mapdata.compute_neighbours(game) == {"1": [2], "2": [1], "4": [5], "5": [4]}
    (game / "map_data" / "adjacencies.csv").write_text("From;To;Type;Through\n1;3;sea;11\n", encoding="utf-8")
    assert mapdata.compute_neighbours(game)["3"] == [1]                    # across the lake, by a strait


def test_the_gate_answers_true_false_and_not_known_for_a_lake_alone(tmp_path):
    from ck3_save_migrator.district_lint import water_facts
    game = tiny_map(tmp_path)
    mapdata.water_neighbours.cache_clear()
    ans = water_facts(game)
    assert [ans(p, "coastal") for p in ("1", "2", "3", "4")] == [True, None, None, False]   # 2 and 3: a lake alone
    assert [ans(p, "riverside") for p in ("1", "2", "3", "4", "5")] == [False, False, True, False, True]
    assert ans("99", "coastal") is None and ans("10", "coastal") is None                    # not land on this map


def test_the_shipped_table_is_used_only_for_the_map_it_was_read_from(tmp_path, monkeypatch):
    """A table whose hashes match the game's map files is read, never recomputed; another map is computed."""
    game = tiny_map(tmp_path)
    shipped = tmp_path / "shipped" / "map" / "test_build"
    shipped.mkdir(parents=True)
    fake = {"sha256": mapdata.map_hashes(game), "coastal": [4], "riverside": [], "lake": [], "land": [4]}
    (shipped / "water.json").write_text(json.dumps(fake), encoding="utf-8")
    from ck3_save_migrator import gamedata
    monkeypatch.setattr(gamedata, "kind_dir", lambda kind: tmp_path / "shipped" / kind)
    mapdata.water_neighbours.cache_clear()
    assert mapdata.water_neighbours(game)["coastal"] == {4}                  # the table, not the pixels
    (game / "map_data" / "default.map").write_text("sea_zones = LIST { 10 }\n", encoding="utf-8")
    mapdata.water_neighbours.cache_clear()
    assert mapdata.water_neighbours(game)["coastal"] == {1}                  # a changed map: computed
    mapdata.water_neighbours.cache_clear()


@pytest.mark.slow
@pytest.mark.skipif(not (GAME / "map_data" / "provinces.png").is_file(), reason="the 1.21 game is not installed")
def test_the_shipped_vanilla_table_is_what_the_installed_map_gives():
    from ck3_save_migrator import gamedata
    data = json.loads((gamedata.kind_dir("map") / "vanilla_1.21.0" / "water.json").read_text(encoding="utf-8"))
    if data["sha256"] != mapdata.map_hashes(GAME):
        pytest.skip("the installed map is not the one the table was read from")
    assert {k: data[k] for k in ("coastal", "riverside", "lake", "land")} == mapdata.compute_water(GAME)
    nb = json.loads((gamedata.kind_dir("map") / "vanilla_1.21.0" / "neighbours.json").read_text(encoding="utf-8"))
    assert nb["neighbours"] == mapdata.compute_neighbours(GAME)
