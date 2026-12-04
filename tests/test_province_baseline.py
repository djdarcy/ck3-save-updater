"""province_baseline.settles_at: the settlement-size baseline a province trends to with everything carried and fed.

Known answers on real saves (2026-11-29):
- Galway (province 20) with its four districts written (the probe save galway_all_districts_A, rebuilt byte-equal by
  toolbox.probe): 150 + wetlands 20 + county capital 30 + coastal county capital 10 + independent realm capital 30 +
  capital duchy 20 + castle_01 10 + pb_manor_houses_02 -20 + pb_walls_02 30 + pb_port_02 70 + wharf_2 50 = 400 fed,
  level 4, 3 slots; unfed it hovers between levels 2 and 3. Read 1's numbers, term for term.
- Nürnberg (2877) in the game's own proof save: 150 + plains 30 + county capital 30 + capital duchy 20 + castle_01 10
  = 240, level 2, 2 slots; its holder is a count-tier vassal, so no realm-capital term (said in a note).
These tests hold the arithmetic and the term rules on a small game folder and a small save.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ck3_save_migrator import province_baseline as PB


def game(tmp: Path) -> Path:
    c = tmp / "common"
    for d in ("defines", "modifiers", "script_values", "province_terrain", "terrain_types", "buildings"):
        (c / d).mkdir(parents=True)
    (c / "defines" / "00_defines.txt").write_text(
        "NProvince = {\n\tDEFAULT_PROVINCE_SIZE_BASELINE = 150\n"
        "\tPROVINCE_SIZE_LEVEL_CUTOFFS = { 0 100 200 300 400 500 }\n}\n", encoding="utf-8-sig")
    (c / "modifiers" / "00_basic_modifiers.txt").write_text(
        "".join(f"province_size_level_{lv} = {{ district_slot_add = {s} }}\n"
                for lv, s in ((0, 0), (1, 1), (2, 1), (3, 2), (4, 2), (5, 3))), encoding="utf-8-sig")
    (c / "modifiers" / "00_province_modifiers.txt").write_text(
        "county_capital_province_modifier = { fort_level = 1 province_size_baseline_add = 30 }\n"
        "coastal_land_county_capital_province_modifier = { province_size_baseline_add = 10 }\n"
        "independent_realm_capital_province_modifier = { province_size_baseline_add = 30 }\n"
        "high_tier_vassal_capital_province_modifier = { province_size_baseline_add = 30 }\n"
        "capital_duchy_province_modifier = { province_size_baseline_add = 20 }\n", encoding="utf-8-sig")
    (c / "script_values" / "district_values.txt").write_text(
        "".join(f"province_size_level_{lv}_food_requirement = {f}\n"
                for lv, f in ((0, 0), (1, 50), (2, 100), (3, 150), (4, 250), (5, 350)))
        + "@port_tier_2 = 70\nport_size_tier_2 = @[port_tier_2]\n", encoding="utf-8-sig")
    (c / "province_terrain" / "00_province_terrain.txt").write_text("default_land = plains\n20 = wetlands\n",
                                                                     encoding="utf-8-sig")
    (c / "terrain_types" / "00_terrains.txt").write_text(
        "plains = { province_modifier = { province_size_baseline_add = 30 } }\n"
        "wetlands = { province_modifier = { province_size_baseline_add = 20 } }\n", encoding="utf-8-sig")
    (c / "buildings" / "00_b.txt").write_text(
        "castle_01 = { province_modifier = { province_size_baseline_add = 10 } }\n"
        "pb_port_02 = { province_modifier = { province_size_baseline_add = port_size_tier_2 } }\n"
        "wharf_2 = { province_modifier = { province_size_baseline_add = 50 }\n"
        "\tprovince_culture_modifier = { parameter = monsoon province_size_baseline_add = 10 } }\n"
        "burgage_2 = { trade_good_need = { modifiers = { province_modifier = { province_size_baseline_add = 10 } } } }\n",
        encoding="utf-8-sig")
    PB.game_facts.cache_clear()
    return tmp


TITLES = (b"landed_titles={\n\tlanded_titles={\n"
          b"1={\n\tkey=b_home\n\tholder=7\n\tde_jure_liege=2\n\tcapital_barony=yes\n}\n"
          b"2={\n\tkey=c_home\n\tholder=7\n\tde_jure_liege=3\n}\n3={\n\tkey=d_home\n\tholder=7\n}\n\t}\n}\n")


def save(districts: bool = True, liege: bool = False) -> bytes:
    hold = b"\t\tholding={\n\t\t\ttype=\"castle_holding\"\n\t\t\tbuildings={ {\n\t\t\t\ttype=\"castle_01\"\n\t\t\t}\n }\n"
    if districts:
        hold += b"\t\t\tdistricts={ 5 }\n"
    hold += b"\t\t}\n"
    g = b"provinces={\n\t20={\n" + hold + b"\t\tfort_level=1\n\t}\n}\n"
    g += b"living={\n7={\n\tlanded_data={\n\t\tdomain={ 3 2 1 }\n\t\trealm_capital=1\n\t}\n}\n}\n" + TITLES
    if districts:
        g += (b"districts={\n\tdatabase={\n\t\t5={\n\t\t\tbuildings={ 8 9 10 }\n\t\t\ttype=port_district\n\t\t}\n\t}\n}\n"
              b"buildings={\n\tdatabase={\n\t\t8={\n\t\t\ttype=pb_port_02\n\t\t}\n\t\t9={\n\t\t\ttype=wharf_2\n\t\t}\n"
              b"\t\t10={\n\t\t\ttype=burgage_2\n\t\t}\n\t}\n}\n")
    if liege:
        g += b"vassal_contracts={\n\tactive={\n\t\t1={\n\t\t\tvassal=7\n\t\t\tliege=99\n\t\t}\n\t}\n}\n"
    return g


def test_the_terms_add_up_to_the_fed_baseline_with_its_level_and_slots(tmp_path):
    b = PB.settles_at(save(), game(tmp_path), 20, water={"coastal": frozenset({20})}, baronies={"b_home": 20})
    labels = {t.label: t.add for t in b.terms}
    assert labels == {"the base": 150, "terrain: wetlands": 20, "county capital": 30, "coastal county capital": 10,
                      "independent realm capital": 30, "capital duchy": 20, "the holding: castle_01": 10,
                      "port_district: pb_port_02": 70, "port_district: wharf_2": 50}
    assert (b.fed, b.level, b.slots, b.food_requirement, b.unfed) == (390, 3, 3, 150, 240)


def test_need_and_condition_bound_adds_are_listed_not_counted(tmp_path):
    b = PB.settles_at(save(), game(tmp_path), 20, water={"coastal": frozenset({20})}, baronies={"b_home": 20})
    assert any("wharf_2 +10 in province_culture_modifier (under a condition)" in x for x in b.not_counted)
    assert any("burgage_2 +10 in trade_good_need" in x and "while its need is filled" in x for x in b.not_counted)


def test_inland_and_a_count_tier_vassal_lose_their_terms(tmp_path):
    b = PB.settles_at(save(districts=False, liege=True), game(tmp_path), 20, water={"coastal": frozenset()},
                      baronies={"b_home": 20})
    labels = {t.label for t in b.terms}
    assert "coastal county capital" not in labels and "independent realm capital" not in labels
    assert "high-tier vassal capital" in labels                     # his primary title is the duchy (domain first)
    assert "the holding has no districts in this save" in b.notes


def test_where_an_unfed_size_rests():
    cut = [0, 100, 200, 300, 400, 500]
    food = {0: 0, 1: 50, 2: 100, 3: 150, 4: 250, 5: 350}
    assert PB.unfed_rest(400, cut, food) == "hovers between levels 2 and 3"          # Galway, read 1
    assert PB.unfed_rest(240, cut, food) == "rests at level 1 (baseline 190)"        # Nürnberg's figures
    assert PB.unfed_rest(120, cut, food) == "hovers between levels 0 and 1"   # 120 climbs to level 1, where 70 falls
    assert PB.unfed_rest(90, cut, food) == "rests at level 0 (baseline 90)"
    # the same rest as a number, for the report's "N of M districts hold" with no food: the lower level of a hover
    assert [PB.unfed_level(f, cut, food) for f in (400, 240, 120, 90)] == [2, 1, 0, 0]


def test_the_grown_line_gives_both_settle_points_and_what_holds_at_each():
    """CONSEQUENCE: 5 (report) -- a grown holding's line never gives the fed figure alone (the proof load of
    2026-12-04: Galway's baseline was 20 with no food where the report had said only "settles at 400 fed"). The player
    reads how many districts hold with the food met and with none."""
    from ck3_save_migrator.rules.to_1_21 import _settles
    galway = PB.Baseline(20, fed=400, level=4, slots=3, unfed_settles="hovers between levels 2 and 3",
                         unfed_level=2, unfed_slots=2)
    line = _settles(galway, 4, 5, 550)
    assert line == ("settles at 400 fed (level 4, 3 slots): 3 of 4 districts hold; "
                    "unfed it hovers between levels 2 and 3: 2 of 4 districts hold")
    small = PB.Baseline(1, fed=320, level=3, slots=3, unfed_settles="rests at level 2 (baseline 220)",
                        unfed_level=2, unfed_slots=2)
    assert _settles(small, 2, 3, 350).endswith("unfed it rests at level 2 (baseline 220): all 2 districts hold")
    assert "all 2 districts hold; unfed" in _settles(small, 2, 3, 350)      # the fed half is still said
    assert _settles(ValueError("x"), 2, 3, 350) == "settle point not computed (ValueError)"


def test_the_batch_answers_as_single_calls_and_reads_the_save_once(tmp_path, monkeypatch):
    """settles_at_many (next-d): the same Baseline per province as a call of its own, with the save indexed once.
    The real comparison against the committed per-call code is tests/one-offs/thinking/settles_at_many_equal.py:
    44 provinces equal across two saves, 6 s a call against 0.1-1 ms a province after a 4-5 s index."""
    import dataclasses
    g = save()
    gd = game(tmp_path)
    kw = dict(water={"coastal": frozenset({20})}, baronies={"b_home": 20, "b_none": 21})
    single = {p: PB.settles_at(g, gd, p, **kw) for p in (20,)}
    built = []
    real = PB.SaveIndex
    monkeypatch.setattr(PB, "SaveIndex", lambda gg: built.append(1) or real(gg))
    many = PB.settles_at_many(g, gd, [20, 20], **kw)
    assert dataclasses.asdict(many[20]) == dataclasses.asdict(single[20])
    assert built == [1]                                              # one index for the whole batch


def test_the_index_keeps_the_per_call_scans_first_match_rules():
    """The per-call form took the first living character in save order who names a title as realm_capital, and a
    character's own first realm_capital; the index keeps both."""
    g = (b"living={\n5={\n\tlanded_data={\n\t\trealm_capital=1\n\t}\n\told={ realm_capital=9 }\n}\n"
         b"6={\n\tlanded_data={\n\t\trealm_capital=1\n\t}\n}\n}\n" + TITLES)
    ix = PB.SaveIndex(g)
    assert ix.capital_of[b"1"] == 5 and ix.capital_of[b"9"] == 5      # 6 names title 1 too, after 5
    assert ix.own_capital[5] == b"1"                                  # his first mention, not the later one


@pytest.mark.parametrize("missing", ["coastal", "barony"])
def test_what_cannot_be_evaluated_is_said(tmp_path, missing):
    b = PB.settles_at(save(), game(tmp_path), 20, water=None if missing == "coastal" else {"coastal": frozenset()},
                      baronies={} if missing == "barony" else {"b_home": 20})
    want = "no map water facts" if missing == "coastal" else "no barony maps to this province"
    assert any(want in n for n in b.notes)
