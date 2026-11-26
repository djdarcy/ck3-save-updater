"""The settlement adapter (ck3_save_migrator.settlement_ck3; the settlement design's build step 3, the director's
addendum H): arenas by land from a save and two maps. It builds and returns; nothing reads it yet.

- A county whose land differs between the maps is an arena; each part is traced by province to the barony and the
  county it was before, with their holders; the capital (the first barony on the map after) is the required part.
- A county whose land is unchanged is an arena only under ``inherited=True``, when someone other than its holder
  holds its capital (a state an earlier update left).
- On the real saves (slow; skipped without the private data) it builds the 55 fixture arenas part for part."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ck3_save_migrator import settlement as S
from ck3_save_migrator import settlement_ck3 as A
from tests.test_translate import gamestate, title

OLD = ("c_a = { b_1 = { province = 1 } b_2 = { province = 2 } }\n"
       "c_b = { b_3 = { province = 3 } }\n"
       "c_k = { b_7 = { province = 7 } b_8 = { province = 8 } }\n")
NEW = ("c_a = { b_1 = { province = 1 } }\n"
       "c_n = { b_2 = { province = 2 } b_3 = { province = 3 } }\n"
       "c_k = { b_7 = { province = 7 } b_8 = { province = 8 } }\n")


def maps(tmp_path: Path):
    old, new = tmp_path / "old", tmp_path / "new"
    for d, text in ((old, OLD), (new, NEW)):
        d.mkdir()
        (d / "00.txt").write_text(text)
    return old, new


def save() -> bytes:
    titles = (title(1, "c_a", "\tholder=40\n") + title(2, "b_1", "\tholder=40\n") + title(3, "b_2", "\tholder=41\n")
              + title(4, "c_b", "\tholder=50\n") + title(5, "b_3", "\tholder=50\n")
              + title(6, "c_k", "\tholder=60\n") + title(7, "b_7", "\tholder=61\n") + title(8, "b_8", "\tholder=60\n"))
    living = ("40={\n\tfirst_name=\"A\"\n\tlanded_data={\n\t\tdomain={ 1 2 }\n\t}\n}\n"
              "41={\n\tfirst_name=\"B\"\n\tlanded_data={\n\t\tdomain={ 3 }\n\t}\n}\n"
              "50={\n\tfirst_name=\"C\"\n\tlanded_data={\n\t\tdomain={ 4 5 }\n\t}\n}\n"
              "60={\n\tfirst_name=\"D\"\n\tlanded_data={\n\t\tdomain={ 6 8 }\n\t}\n}\n"
              "61={\n\tfirst_name=\"E\"\n\tlanded_data={\n\t\tdomain={ 7 }\n\t}\n}\n")
    return gamestate(titles=titles, living=living)


def test_a_county_whose_land_changed_is_an_arena_traced_by_land(tmp_path: Path):
    old, new = maps(tmp_path)
    got = {a.id: a for a in A.arenas(save(), old, new, player=40)}
    assert set(got) == {"c_a", "c_n"}                 # c_k's land is unchanged
    n = got["c_n"]
    assert [(p.id, p.holder, p.under, p.required) for p in n.parts] == [("b_2", 41, 40, True), ("b_3", 50, 50, False)]
    assert n.people[40].side == S.PLAYER and n.people[40].tier == 2 and n.people[41].tier == 1
    out = S.settle(n)                                  # one part each; the player's side wins the tie
    assert out.winner == 40


def test_an_unchanged_county_with_its_capital_held_by_another_is_an_inherited_arena(tmp_path: Path):
    old, new = maps(tmp_path)
    got = A.arenas(save(), old, new, inherited=True)
    assert [a.id for a in got] == ["c_k"]
    assert [(p.id, p.holder, p.under, p.required) for p in got[0].parts] == [("b_7", 61, 60, True),
                                                                             ("b_8", 60, 60, False)]
    assert A.capitals_held_by_another(save(), new) == [("c_k", "b_7", 60, 61)]


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "private" / "data"
ORIGINAL = DATA / "originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
V17 = Path("C:/Users/Extreme/Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3")
GAME_LT = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game\common\landed_titles")


@pytest.mark.slow
@pytest.mark.skipif(not (ORIGINAL.exists() and V17.exists() and GAME_LT.exists()), reason="needs the private saves")
def test_the_adapter_builds_the_55_fixture_arenas_part_for_part():
    from ck3_save_migrator import deadtitles as D
    from ck3_save_migrator.savefile import read_save
    orig, v17 = read_save(ORIGINAL).gamestate, read_save(V17).gamestate
    lt120 = D.old_map(None, "1.20.1.2")[0]
    built = {"route": {a.id: a for a in A.arenas(orig, D.old_map(None, "1.8.1")[0], GAME_LT)},
             "1.20": {a.id: a for a in A.arenas(v17, lt120, GAME_LT, earliest=orig)
                      + A.arenas(v17, lt120, GAME_LT, earliest=orig, inherited=True)}}
    rows = json.loads((ROOT / "tests/fixtures/settlement_arenas.json").read_text(encoding="utf-8"))["arenas"]
    for r in rows:
        a = built[r["path"]][r["id"]]
        assert sorted((p.id, p.holder, p.under, p.required) for p in a.parts) == \
               sorted((p["id"], p["holder"], p["under"], p["required"]) for p in r["parts"]), (r["path"], r["id"])


def test_a_county_keeps_the_campaigns_capital_while_that_barony_is_still_in_it():
    """E47, the director's ruling of 2026-11-26: the campaign's capital where it is still in the county after the
    re-cut; the new map's (its first barony) where the campaign has none or its capital left the county."""
    assert A.county_capital("c_a", ["b_1", "b_2"], {"c_a": "b_2"}) == "b_2"        # kept: still in the county
    assert A.county_capital("c_a", ["b_1", "b_2"], {"c_a": "b_9"}) == "b_1"        # gone from the county: the new map's
    assert A.county_capital("c_n", ["b_1", "b_2"], {}) == "b_1"                    # a county new on this map
