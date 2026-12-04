"""R56's foreign-barony settlement (addenda K, L, R, S): the edits it writes, and who stands above whom.

Written for the surviving mutants of the v0.6.192 sweep (M36, M31, M32, M26, M33, M35), from the contracts in
foreign_baronies.py's own docstring and the settlement design's addenda: a re-parented barony is filed under exactly
one county, the re-parent edits are written whether or not anything goes up the ladder, a holder who stands above the
count (at any distance up his lieges) is left alone, the realm's gender law is the top liege's, and one relative is
never picked for two ladder groups.

``settle`` writes no file: it returns the gamestate its callers write (rule 1b).
"""
from __future__ import annotations

import re

from ck3_save_migrator import translate as T
from ck3_save_migrator.foreign_baronies import settle
from tests.test_foreign_baronies import contract
from tests.test_translate import char, gamestate, title


def person(i: int, domain: str = "", *, capital: int | None = None, female: bool = False, family: str = "") -> str:
    body = "\tbirth=950.1.1\n" + ("\tfemale=yes\n" if female else "")
    body += f"\tfamily_data={{\n{family}\t}}\n" if family else ""
    cap = f"\t\trealm_capital={capital}\n" if capital is not None else ""
    return char(i, body + f"\tlanded_data={{\n\t\tdomain={{ {domain} }}\n{cap}\t}}\n")


def title_body(g: bytes, tid: int) -> bytes:
    e = dict(T.entries(g, "landed_titles/landed_titles"))[tid]
    return g[e.open:e.close]


def char_body(g: bytes, cid: int) -> bytes:
    e = dict(T.entries(g, "living"))[cid]
    return g[e.open:e.close]


def de_jure_vassals(g: bytes, tid: int) -> list[int]:
    m = re.search(rb"\n\tde_jure_vassals=\{([^}]*)\}", title_body(g, tid))
    return [int(x) for x in m.group(1).split()] if m else []


def realm_capital(g: bytes, cid: int) -> int | None:
    m = re.search(rb"\n\t\trealm_capital=(\d+)", char_body(g, cid))
    return int(m.group(1)) if m else None


def mixed_save() -> bytes:
    """b_mixed is recorded under c_one while the map puts it in c_six, its holder's own county (addendum R). Nothing
    in this save is new, so the family ladder takes nothing and only the re-parent is left to write."""
    return gamestate(
        titles=title(10, "c_one", "\tholder=1\n\tde_jure_vassals={ 13 14 }\n")
        + title(13, "b_mixed", "\tde_jure_liege=10\n\tde_facto_liege=10\n\tholder=6\n")
        + title(14, "b_other", "\tde_jure_liege=10\n\tde_facto_liege=10\n\tholder=1\n")
        + title(20, "c_six", "\tholder=6\n\tde_jure_vassals={ 21 }\n")
        + title(21, "b_six", "\tde_jure_liege=20\n\tde_facto_liege=20\n\tholder=6\n"),
        living=person(1, "10 14") + person(6, "20 21 13"),
        extra="date=987.10.27\n")


MIXED_MAP = {"b_mixed": "c_six"}


def ladder_save(*, domain: str, capital: int) -> bytes:
    """b_new's key is not in the save the update read and its holder (2) was carried in, so it goes up the family
    ladder to his spouse (3). 2 keeps c_far, and b_own where his domain names it."""
    return gamestate(
        titles=title(10, "c_one", "\tholder=1\n") + title(11, "b_new", "\tde_facto_liege=10\n\tholder=2\n")
        + title(19, "c_far", "\tholder=2\n") + title(22, "b_own", "\tde_facto_liege=19\n\tholder=2\n"),
        living=person(1, "10") + person(2, domain, capital=capital, family="\t\tspouse=3\n") + person(3, ""),
        extra="date=987.10.27\n")


LADDER_BEFORE = ({"c_one", "c_far", "b_own"}, {1, 3})          # b_new is new; character 2 was carried in


def test_a_refiled_barony_is_listed_by_exactly_one_county():
    """CONSEQUENCE: 8 (safety) -- the barony leaves its old county's de jure list as it joins the new one's.

    A barony named in two counties' ``de_jure_vassals`` is in the map twice: the de jure tree the game reads has one
    parent per title, so one of the two counties is wrong whichever it reads.
    """
    r = settle(mixed_save(), None, None, MIXED_MAP)
    g = r.gamestate
    assert de_jure_vassals(g, 10) == [14] and de_jure_vassals(g, 20) == [21, 13]
    assert [c for c in (10, 20) if 13 in de_jure_vassals(g, c)] == [20]


def test_the_reparent_edits_are_written_even_when_nothing_goes_up_the_ladder():
    """CONSEQUENCE: 7 (safety) -- the re-parent is written on its own, without a ladder move to carry it.

    The decision and the edits are one pass: dropping the pass when the ladder is empty loses every re-parent
    silently, and the report still says the barony was filed under the map's county.
    """
    r = settle(mixed_save(), None, None, MIXED_MAP)
    assert r.ladder == [] and [(x["barony"], x["county"]) for x in r.reparented] == [("b_mixed", "c_six")]
    body = title_body(r.gamestate, 13)
    assert b"\tde_jure_liege=20" in body and b"\tde_facto_liege=20" in body
    assert r.gamestate != mixed_save()                          # the pass was applied, not dropped


def test_the_holders_realm_capital_moves_only_when_the_barony_that_left_was_it():
    """CONSEQUENCE: 7 (safety) -- a capital that went up the ladder is replaced by his next title; one he keeps stays.

    A ``realm_capital`` naming a title he no longer holds is a realm with its seat outside it; moving a capital he
    still holds relocates a campaign's realm for no reason.
    """
    keys, chars = LADDER_BEFORE
    went = settle(ladder_save(domain="19 11", capital=11), keys, chars)         # b_new (11) was his capital
    assert [row["to"] for row in went.ladder] == [3]
    assert realm_capital(went.gamestate, 2) == 19                               # c_far, the title he has left

    stayed = settle(ladder_save(domain="19 11 22", capital=22), keys, chars)    # b_own (22) is his capital
    assert [row["to"] for row in stayed.ladder] == [3]
    assert realm_capital(stayed.gamestate, 2) == 22                             # untouched: he still holds it


def test_a_holder_who_stands_above_the_count_through_a_chain_of_lieges_is_left_out():
    """CONSEQUENCE: 6 (behaviour) -- "above the count" is anywhere up his lieges, not only his direct liege.

    b_fondi's shape (Flann over Vacho) is the settled one and must be left alone; read as the direct liege only, a
    baron two steps above the count becomes a case to settle and his barony is reported or moved.
    """
    g = gamestate(
        titles=title(10, "c_one", "\tholder=1\n") + title(12, "b_high", "\tde_facto_liege=10\n\tholder=3\n")
        + title(19, "c_far", "\tholder=3\n"),
        living=person(1, "10") + person(2, "") + person(3, "19 12"),
        extra="vassal_contracts={\n\tactive={\n" + contract(100, 1, 2) + contract(101, 2, 3) + "\t}\n}\n"
              "date=987.10.27\n")
    r = settle(g, {"c_one", "b_high", "c_far"}, {1, 2, 3})          # count 1 serves 2, who serves 3
    assert not r.ladder and not r.lone and not r.kept


def test_the_gender_law_comes_from_the_top_lieges_realm_not_the_counts_own_title():
    """CONSEQUENCE: 5 (behaviour) -- the law that decides who may hold is read from the top of the count's lieges.

    A realm under male-only law may not hand a barony to a woman: read from the count's own title, whose laws block
    holds the realm's, and the ladder picks a candidate the game will take the land from.
    """
    g = gamestate(
        titles=title(10, "c_one", "\tholder=1\n") + title(11, "b_new", "\tde_facto_liege=10\n\tholder=2\n")
        + title(19, "c_far", "\tholder=2\n") + title(30, "k_realm", "\tholder=5\n\tlaws={ \"male_only_law\" }\n"),
        living=person(1, "10") + person(2, "19 11", family="\t\tspouse=3\n") + person(3, "", female=True)
        + person(5, "30"),
        extra="vassal_contracts={\n\tactive={\n" + contract(100, 1, 5) + "\t}\n}\ndate=987.10.27\n")
    r = settle(g, {"c_one", "c_far", "k_realm"}, {1, 3, 5})
    row = next(x for x in r.ladder if x["baronies"] == ["b_new"])
    assert (row["to"], row["step"]) == (1, "the county's count")
    assert [why for _k, _s, why in row["passed"]] == ["the realm's law lets only men hold land"]


def test_a_relative_given_a_barony_is_not_picked_again_for_a_second_group():
    """CONSEQUENCE: 5 (behaviour) -- a candidate this settlement has already landed counts as holding land.

    The save still shows him landless (the domain edits come later), so without the running tally one spouse is made
    the holder of two counties' baronies and answers to two counts.
    """
    g = gamestate(
        titles=title(10, "c_one", "\tholder=1\n") + title(11, "b_new_one", "\tde_facto_liege=10\n\tholder=2\n")
        + title(19, "c_far", "\tholder=2\n") + title(20, "c_two", "\tholder=5\n")
        + title(21, "b_new_two", "\tde_facto_liege=20\n\tholder=2\n"),
        living=person(1, "10") + person(2, "19 11 21", family="\t\tspouse=3\n") + person(3, "") + person(5, "20"),
        extra="date=987.10.27\n")
    r = settle(g, {"c_one", "c_far", "c_two"}, {1, 3, 5})           # both baronies are new, their holder carried
    assert [(row["baronies"], row["to"], row["step"]) for row in r.ladder] == [
        (["b_new_one"], 3, "his spouse"), (["b_new_two"], 5, "the county's count")]
    assert [why for _k, _s, why in r.ladder[1]["passed"]] == ["holds land of his own"]
    assert r.new_holders == {3}
