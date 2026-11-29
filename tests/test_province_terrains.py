"""mapdata.province_terrains: the one reader of common/province_terrain.

Known answers on the installed 1.21.0.3 (2026-11-29): 12,141 assignments, default_land plains; province 20 (Galway)
wetlands, 2877 (Nürnberg) plains, 2333 (Paris) farmlands, an absent id nothing (callers then take default_land). The
tokenizer reader equals the line reader it replaced, entry for entry, on those files. These tests hold the game's
stated rules on small folders: files read in name order with a later assignment winning, winter-property blocks
skipped, and a layout the game's own file does not use read the same.
"""
from __future__ import annotations

from ck3_save_migrator import mapdata


def folder(tmp_path, files: dict[str, str]):
    d = tmp_path / "common" / "province_terrain"
    d.mkdir(parents=True)
    for name, text in files.items():
        (d / name).write_text(text, encoding="utf-8-sig")
    mapdata.province_terrains.cache_clear()
    return tmp_path


def test_assignments_and_the_default_and_winter_blocks_skipped(tmp_path):
    g = folder(tmp_path, {
        "00_province_terrain.txt": "default_land=plains\ndefault_sea=sea\n20=wetlands\n21=hills\n",
        "01_province_properties.txt": "20 = {\n\twinter_severity_bias = 0.40\n}\n# b_athenry\n23 = {\n}\n"})
    assert mapdata.province_terrains(g) == ({20: "wetlands", 21: "hills"}, "plains")


def test_a_later_file_replaces_an_earlier_assignment(tmp_path):
    g = folder(tmp_path, {"00_province_terrain.txt": "20=wetlands\n", "zz_mod_terrain.txt": "20=farmlands\n"})
    assert mapdata.province_terrains(g)[0] == {20: "farmlands"}


def test_a_layout_the_games_file_does_not_use_reads_the_same(tmp_path):
    g = folder(tmp_path, {"00_province_terrain.txt":
                          "default_land = plains  20 = wetlands # Galway\n21=\"hills\"\n  22   =   forest\n"})
    assert mapdata.province_terrains(g) == ({20: "wetlands", 21: "hills", 22: "forest"}, "plains")


def test_no_folder_reads_as_nothing(tmp_path):
    mapdata.province_terrains.cache_clear()
    assert mapdata.province_terrains(tmp_path) == ({}, "")
