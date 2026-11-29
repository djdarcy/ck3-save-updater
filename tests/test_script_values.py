"""script_values: the game's named values resolved to numbers through @variables and @[arithmetic].

Known answers on the real files (2026-11-29, checked by hand): 1.20's cheap_building_tier_2_cost is 150 (100 + 50),
normal_building_tier_2_cost 250 (150 + 100), normal_building_tier_8_cost 2,240 (the quadratic tiers, with
@building_cost_scaling_modifier_normal 0.1); 1.21's poor_building_tax_tier_2 is 0.2 (0.1 + 0.1).
"""
from __future__ import annotations

from ck3_save_migrator.script_values import definitions, resolve, script_values

TEXT = """@base = 100
@step = 50   # a comment after the value
@scale = 0.1
@tier_1 = @[base]
@tier_2 = @[tier_1 + step]
@tier_3 = @[tier_2 + 3*3*step*scale + 0]
tier_2_cost = @[tier_2]
tier_3_cost = @[tier_3]
shared_name = @shared_name
@shared_name = 7
plain = 12
a_block = { value = 3 }
missing = @[nowhere + 1]
"""


def test_chains_arithmetic_and_shared_names_resolve():
    v = resolve(definitions([TEXT]))
    assert v["tier_2_cost"] == 150 and v["tier_3_cost"] == 195 and v["plain"] == 12     # 150 + 3*3*50*0.1
    assert v["shared_name"] == 7                     # "x = @x": the variable, not the name itself (no loop)


def test_what_does_not_resolve_is_left_out():
    v = resolve(definitions([TEXT]))
    assert "a_block" not in v and "missing" not in v and "@base" not in v


def test_a_self_reference_does_not_loop():
    assert resolve(definitions(["loop = @[loop + 1]\n"])) == {}


def test_the_game_folder_reader(tmp_path):
    d = tmp_path / "common" / "script_values"
    d.mkdir(parents=True)
    (d / "00_x.txt").write_text(TEXT, encoding="utf-8-sig")
    assert script_values(tmp_path)["tier_2_cost"] == 150
    assert script_values(tmp_path / "nothing") == {}
