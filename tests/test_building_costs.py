"""building_costs: each building's 1.20 build cost, for grow's ``district_rank=invested`` (S2 step 3).

Known answers on the real 1.20.1.2 files (2026-11-29), checked by hand against the files: common_tradeport_02 250
gold (normal_building_tier_2_cost: 150 + 100), curtain_walls_02 150 and hunting_grounds_02 150
(cheap_building_tier_2_cost: 100 + 50), barracks_08 2,240 (normal tier 8, the quadratic tiers). 966 buildings state a
cost; none is left unresolved; 23 ask for prestige and 9 for piety.
"""
from __future__ import annotations

from ck3_save_migrator.building_costs import build_cost_1_20, build_costs


def game(tmp_path):
    (tmp_path / "common" / "script_values").mkdir(parents=True)
    (tmp_path / "common" / "script_values" / "00_v.txt").write_text(
        "@cheap_base = 100\n@cheap_step = 50\ncheap_tier_2_cost = @[cheap_base + cheap_step]\n", encoding="utf-8-sig")
    b = tmp_path / "common" / "buildings"
    b.mkdir(parents=True)
    (b / "00_a.txt").write_text(
        "walls_02 = {\n\tcost_gold = cheap_tier_2_cost\n\tcounty_modifier = {\n\t\tbuild_gold_cost = -0.1\n\t}\n}\n"
        "shrine_01 = {\n\tcost_gold = 200\n\tcost_piety = 50\n}\n"
        "odd_01 = {\n\tcost_gold = some_value_elsewhere\n}\n"
        "free_01 = {\n\tcounty_modifier = { tax_mult = 0.1 }\n}\n", encoding="utf-8-sig")
    (b / "99_legend.txt").write_text("legend_01 = { cost = { gold = 1000 prestige = 500 } }\n", encoding="utf-8-sig")
    return tmp_path


def test_each_form_of_cost_is_read_and_resolved(tmp_path):
    c = build_costs(game(tmp_path))
    assert (c["walls_02"].gold, c["walls_02"].prestige) == (150, None)
    assert (c["shrine_01"].gold, c["shrine_01"].piety) == (200, 50)
    assert (c["legend_01"].gold, c["legend_01"].prestige) == (1000, 500)          # the cost = { } block
    assert c["walls_02"].file == "common/buildings/00_a.txt"


def test_an_unresolved_cost_is_kept_as_text_and_a_building_without_one_is_absent(tmp_path):
    c = build_costs(game(tmp_path))
    assert c["odd_01"].gold is None and c["odd_01"].unresolved == {"gold": "some_value_elsewhere"}
    assert "free_01" not in c


def test_the_gold_map_has_only_resolved_gold(tmp_path):
    assert build_cost_1_20(game(tmp_path)) == {"walls_02": 150, "shrine_01": 200, "legend_01": 1000}


def test_invested_is_the_gold_of_a_tier_and_every_tier_below_it():
    """district_rank=invested ranks by what a holding spent to reach a building: x_03 is x_01 + x_02 + x_03."""
    from ck3_save_migrator.building_costs import invested, shipped_costs
    assert invested({"walls_01": 100, "walls_02": 150, "walls_03": 200, "shrine": 40}) == {
        "walls_01": 100, "walls_02": 250, "walls_03": 450, "shrine": 40}
    shipped = shipped_costs()                    # the table the tool ships for 1.20.1.2 (scripts/build_cost_table.py)
    assert shipped["common_tradeport_02"] == 250 and invested(shipped)["common_tradeport_02"] == 400
