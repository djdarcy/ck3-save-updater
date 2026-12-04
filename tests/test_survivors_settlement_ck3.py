"""The CK3 adapter's reading of a save: which counties are arenas, and what it says about the people in them.

Written for the nine surviving mutants of the v0.6.192 sweep in settlement_ck3.py (M20, M13, M14, M16, M17, M18,
M19, M21, M22), from the contracts in the module's and ``county_capital``'s docstrings and the settlement design
(2026-11-25__13-59-10, E47 / E51 / addenda H and N): the capital a county has after the re-cut, which counties are
arenas at all, and the facts about each person that settlement.py's rungs then read.

The adapter builds and returns; it writes nothing, and every map file here is under ``tmp_path`` (rule 1b).
"""
from __future__ import annotations

from pathlib import Path

from ck3_save_migrator import settlement_ck3 as A
from tests.test_foreign_baronies import contract
from tests.test_settlement_ck3 import maps as plain_maps
from tests.test_settlement_ck3 import save as plain_save
from tests.test_translate import char, gamestate, title


def maps(tmp_path: Path, old_text: str, new_text: str, name: str = "m") -> tuple[Path, Path]:
    old, new = tmp_path / f"{name}-old", tmp_path / f"{name}-new"
    for d, text in ((old, old_text), (new, new_text)):
        d.mkdir()
        (d / "00.txt").write_text(text)
    return old, new


def landed(i: int, domain: str) -> str:
    return char(i, f"\tlanded_data={{\n\t\tdomain={{ {domain} }}\n\t}}\n")


# --- an unchanged county whose capital another holds (addendum H's inherited arenas) ------------------------------
INHERITED = ("d_d = {\n"
             "\tc_u = { b_9 = { province = 9 } b_10 = { province = 10 } }\n"
             "\tc_s = { b_11 = { province = 11 } }\n"
             "}\n")


def inherited_save() -> bytes:
    """c_u's capital (b_9, the first barony on the map) is held by 71 while 70 holds the county: what an earlier
    update left. 70's primary title is the duchy, and c_s's capital is held by c_s's own holder."""
    titles = (title(1, "d_d", "\tholder=70\n") + title(2, "c_u", "\tholder=70\n") + title(3, "b_9", "\tholder=71\n")
              + title(4, "b_10", "\tholder=70\n") + title(5, "c_s", "\tholder=72\n")
              + title(6, "b_11", "\tholder=72\n"))
    return gamestate(titles=titles, living=landed(70, "1 2 4") + landed(71, "3") + landed(72, "5 6"))


def inherited_arena(tmp_path: Path):
    old, new = maps(tmp_path, INHERITED, INHERITED, "inh")
    return A.arenas(inherited_save(), old, new, inherited=True)


# --- a county whose land changed, with lieges above its participants ---------------------------------------------
CHAIN_OLD = ("d_d = {\n\tc_a = { b_1 = { province = 1 } b_2 = { province = 2 } }\n"
             "\tc_b = { b_3 = { province = 3 } }\n}\n")
CHAIN_NEW = ("d_d = {\n\tc_a = { b_1 = { province = 1 } }\n"
             "\tc_n = { b_2 = { province = 2 } b_3 = { province = 3 } }\n}\n")


def chain_save() -> bytes:
    """c_n is cut from c_a's b_2 and c_b's b_3. Above 40, who held c_a, stand 90 (a duke), 91 (a king), 92 (an
    emperor) and 93, each the next one's vassal by contract."""
    titles = (title(1, "c_a", "\tholder=40\n") + title(2, "b_1", "\tholder=40\n") + title(3, "b_2", "\tholder=41\n")
              + title(4, "c_b", "\tholder=50\n") + title(5, "b_3", "\tholder=50\n") + title(6, "d_d", "\tholder=93\n")
              + title(7, "d_x", "\tholder=90\n") + title(8, "k_x", "\tholder=91\n") + title(9, "e_x", "\tholder=92\n"))
    living = (landed(40, "1 2") + landed(41, "3") + landed(50, "4 5") + landed(90, "7") + landed(91, "8")
              + landed(92, "9") + landed(93, "6"))
    return gamestate(titles=titles, living=living,
                     extra="vassal_contracts={\n\tactive={\n" + contract(100, 40, 90) + contract(101, 90, 91)
                           + contract(102, 91, 92) + contract(103, 92, 93) + "\t}\n}\n")


def chain_arena(tmp_path: Path):
    old, new = maps(tmp_path, CHAIN_OLD, CHAIN_NEW, "chain")
    return next(a for a in A.arenas(chain_save(), old, new) if a.id == "c_n")


# --- changed counties the campaign has a stake in by one half of the two -----------------------------------------
HALF_OLD = ("c_x = { b_5 = { province = 5 } b_6 = { province = 6 } }\n"
            "c_w = { b_7 = { province = 7 } b_8 = { province = 8 } }\n")
HALF_NEW = ("c_y = { b_5 = { province = 5 } }\n"
            "c_x = { b_6 = { province = 6 } }\n"
            "c_z = { b_7 = { province = 7 } }\n"
            "c_w = { b_8 = { province = 8 } }\n")


def half_save() -> bytes:
    """b_5 has a holder while the county it sat under (c_x) has none; b_7 has no holder while its county (c_w)
    does. Each new county has one of the two marks of land the campaign held, and not the other."""
    titles = (title(1, "c_x") + title(2, "b_5", "\tholder=80\n") + title(3, "b_6", "\tholder=80\n")
              + title(4, "c_w", "\tholder=85\n") + title(5, "b_7") + title(6, "b_8", "\tholder=85\n"))
    return gamestate(titles=titles, living=landed(80, "2 3") + landed(85, "4 6"))


def test_only_a_king_or_above_holds_a_part_from_above(tmp_path: Path):
    """CONSEQUENCE: 6 (behaviour) -- "held from above" is the realm's own higher lord, two tiers over the arena.

    A part held from above is outside the contest and is not held land, so a duke counted as holding from above is
    dropped from the land stake of every county arena he is in: the rungs are then computed over the wrong people,
    and a county can be settled on a liege nobody meant to include.
    """
    a = chain_arena(tmp_path)
    assert a.people[90].from_above is False                    # a duke (d_x): his tier is the arena's plus one
    assert a.people[91].from_above is True and a.people[92].from_above is True      # a king and an emperor


def test_exactly_one_flagged_barony_is_the_capital_and_several_are_a_different_rule():
    """CONSEQUENCE: 5 (behaviour) -- one flagged barony in a county is its capital; two or more go by the map.

    The capital is the arena's required part, which decides who must hold what and whether a swap happens at all.
    With several flags, taking the first found makes the answer depend on the order the save was read in (E51: the
    game keeps a save's single flag, so the rule may only choose where the save gives it a choice).
    """
    assert A.county_capital("c_a", ["b_1", "b_2"], {}, ["b_2"]) == "b_2"            # exactly one: that barony
    assert A.county_capital("c_a", ["b_1", "b_2"], {}, ["b_2", "b_1"]) == "b_1"     # several: the map's, among them


def test_the_maps_capital_wins_among_several_flags_only_when_it_is_one_of_them():
    """CONSEQUENCE: 5 (behaviour) -- with several flags and the map's capital not among them, the rule falls through.

    It falls to the campaign's capital of that county where that barony is still in it (E47: "adhere to what the
    original had where possible"), and only then to the map's. Taking the map's capital regardless marks a barony
    the campaign never had as the seat, and the game may take it from its holder at load.
    """
    assert A.county_capital("c_a", ["b_1", "b_2", "b_3"], {"c_a": "b_3"}, ["b_2", "b_3"]) == "b_3"
    assert A.county_capital("c_a", ["b_1", "b_2", "b_3"], {}, ["b_2", "b_3"]) == "b_1"   # no campaign capital: the map's


def test_a_changed_county_is_an_arena_on_either_mark_of_the_campaigns_land(tmp_path: Path):
    """CONSEQUENCE: 5 (behaviour) -- a county is passed over only when nobody held its parts AND none was under anyone.

    Either mark on its own is land the campaign has a stake in: a barony with a holder whose old county has none,
    and a barony with no holder whose old county had one. Requiring both marks drops those arenas, and the counties
    they name are never settled at all.
    """
    old, new = maps(tmp_path, HALF_OLD, HALF_NEW, "half")
    got = {a.id: a for a in A.arenas(half_save(), old, new)}
    assert {"c_y", "c_z"} <= set(got)
    assert [(p.holder, p.under) for p in got["c_y"].parts] == [(80, None)]      # a holder, under nobody
    assert [(p.holder, p.under) for p in got["c_z"].parts] == [(None, 85)]      # under someone, held by nobody


def test_an_inherited_arena_is_only_a_county_whose_capital_someone_else_holds(tmp_path: Path):
    """CONSEQUENCE: 5 (behaviour) -- in inherited mode, a county whose holder also holds its capital is not an arena.

    Inherited mode exists for one state: an unchanged county whose capital an earlier update left in another's hand
    (addendum H). A county already in order has nothing to settle, and settling it anyway puts a county the player
    never lost through the whole rule and reports it as a case.
    """
    got = inherited_arena(tmp_path)
    assert [a.id for a in got] == ["c_u"]
    assert A.capitals_held_by_another(inherited_save(), maps(tmp_path, INHERITED, INHERITED, "ctl")[1]) == \
           [("c_u", "b_9", 70, 71)]


def test_territory_counts_the_other_counties_under_the_duchy_not_the_arena_itself(tmp_path: Path):
    """CONSEQUENCE: 5 (behaviour) -- the territory tie step counts counties other than the arena.

    It is the rule's last tie step (djdarcy, 2026-11-28), so it decides arenas nothing else could. Counting the
    arena's own county gives every participant who holds or stands above its present holder a free point there, and
    the tie is then broken by the state the settlement is meant to change.
    """
    a = next(x for x in inherited_arena(tmp_path) if x.id == "c_u")
    assert a.people[70].territory == 0          # 70 holds the arena county itself, and c_s's holder is not his
    assert a.people[71].territory == 0


def test_the_arena_is_a_persons_primary_only_when_it_is_his_first_domain_title(tmp_path: Path):
    """CONSEQUENCE: 5 (behaviour) -- ``primary_is_arena`` is the first title of his domain, not any title in it.

    It bars the (c) raising ("a ruler's primary title is never taken"): read as any title he holds, the winner of a
    county he already holds is treated as having it for his primary, and the holder of the required part is left in
    place and named instead of being raised or swapped.
    """
    a = next(x for x in inherited_arena(tmp_path) if x.id == "c_u")
    assert a.people[70].primary_is_arena is False      # he holds c_u, but d_d is his primary
    assert a.people[70].holds_above is True            # the control: he does hold the title above it


def test_the_lieges_above_a_participant_are_in_the_arena_to_four_levels(tmp_path: Path):
    """CONSEQUENCE: 5 (behaviour) -- the people of an arena include the lieges above its participants, four deep.

    settlement.py's (c) walks that chain for "the nearest ruler above him who outranks it" and stops at the first
    person it cannot find. With only the direct lieges in the arena, a baron under a count under a king is raised
    as independent, or left in place, when a king stood ready to take him.
    """
    a = chain_arena(tmp_path)
    assert {90, 91, 92, 93} <= set(a.people)
    assert a.people[90].liege == 91 and a.people[91].liege == 92


def test_a_person_with_no_house_is_not_of_the_players_house(tmp_path: Path):
    """CONSEQUENCE: 5 (behaviour) -- the player's house rung needs a house on both sides.

    The side rung is the player's character, then his house (the rule's one handicap: it wins a tie on the land
    rung). Where the player has no house recorded, every houseless stranger would count as his kin and win counties
    on his behalf.
    """
    old, new = plain_maps(tmp_path)
    a = next(x for x in A.arenas(plain_save(), old, new, player=40) if x.id == "c_n")
    assert a.people[40].side == A.PLAYER                       # the control: the player himself
    assert a.people[41].side == A.NONE and a.people[50].side == A.NONE
