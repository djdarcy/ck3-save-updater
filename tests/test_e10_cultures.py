"""E10 (goal 2026-11-21__15-06-39): the repairs for cultures the game cannot resolve, on synthetic saves.

The game writes a living person's culture= only when it differs from their house head's, and restores it from that
head on load; a county's culture 4294967295 is the game's "none". R51 writes a person's culture where their house
has no head (read in a reference, by history id); R52 gives a county with none the reference's culture for its key;
lint names the first case. Nothing here needs the gitignored real data.
"""
from __future__ import annotations

from ck3_save_migrator import lint as L
from ck3_save_migrator.carry_1_21 import cultures_without_a_head, null_county_cultures
from tests.test_translate import char, culture, gamestate

CULTURES = culture(0, "karluk") + culture(1, "basque")


def _person_saves(save_head: str = "", ref_has_karluk: bool = True):
    """Person 5 (history id 217207) has no culture= and sits in house 1. The reference holds the same person (its
    id 30) in a house whose head, 31, is karluk."""
    save = gamestate(living=char(5, "\tdynasty_house=1\n\trite=0\n") + char(6, "\tculture=1\n\trite=0\n"),
                     houses="1={\n\tkey=\"house_uz\"\n" + save_head + "}\n", cultures=CULTURES,
                     lookup="\t217207=5\n")
    ref = gamestate(living=char(30, "\tdynasty_house=7\n\trite=0\n") + char(31, "\tculture=0\n\tdynasty_house=7\n"),
                    houses="7={\n\tkey=\"house_uz\"\n\thead_of_house=31\n}\n",
                    cultures=culture(0, "karluk" if ref_has_karluk else "arpitan"), lookup="\t217207=30\n")
    return save, ref


def test_a_person_in_a_house_with_no_head_gets_the_references_culture():
    save, ref = _person_saves()
    r = cultures_without_a_head(save, ref)
    assert r.written == 1 and not r.unresolved
    assert b"5={\n\tfirst_name=\"P5\"\n\tdynasty_house=1\n\tculture=0\n\trite=0\n" in r.gamestate   # before rite
    assert b"6={\n\tfirst_name=\"P6\"\n\tculture=1\n" in r.gamestate                                 # untouched


def test_a_person_whose_house_has_a_head_is_left_alone():
    save, ref = _person_saves(save_head="\thead_of_house=6\n")
    r = cultures_without_a_head(save, ref)
    assert r.written == 0 and r.gamestate == save


def test_a_culture_the_save_lacks_is_never_guessed():
    save, ref = _person_saves(ref_has_karluk=False)
    r = cultures_without_a_head(save, ref)
    assert r.written == 0 and dict(r.unresolved) == {"culture not in this save": 1}


def test_the_first_reference_that_places_a_person_wins():
    save, ref = _person_saves()
    _, other = _person_saves(ref_has_karluk=False)
    assert cultures_without_a_head(save, [other, ref]).written == 1      # the second places him
    assert cultures_without_a_head(save, [ref, other]).written == 1


def _differing_saves(same_head: bool = False):
    """Person 5 (history 217207) has no culture= and a head, 6 (greek). In the source reference the same person's head
    is 31 (karluk). With same_head, our head 6 and the source head 31 are the same history person (the head changed
    culture in play, not the transplant's doing)."""
    lookup = "\t217207=5\n" + ("\tbalian_1=6\n" if same_head else "")
    save = gamestate(living=char(5, "\tdynasty_house=1\n\trite=0\n") + char(6, "\tculture=1\n\tdynasty_house=1\n"),
                     houses="1={\n\tkey=\"house_uz\"\n\thead_of_house=6\n}\n", cultures=CULTURES, lookup=lookup)
    ref = gamestate(living=char(30, "\tdynasty_house=7\n\trite=0\n") + char(31, "\tculture=0\n\tdynasty_house=7\n"),
                    houses="7={\n\tkey=\"house_uz\"\n\thead_of_house=31\n}\n", cultures=culture(0, "karluk"),
                    lookup="\t217207=30\n" + ("\tbalian_1=31\n" if same_head else ""))
    return save, ref


def test_a_carried_person_resolved_to_another_culture_gets_the_source_heads():
    save, ref = _differing_saves()
    r = cultures_without_a_head(save, [ref], source=ref)
    assert r.differing == 1 and r.written == 0
    assert b"5={\n\tfirst_name=\"P5\"\n\tdynasty_house=1\n\tculture=0\n\trite=0\n" in r.gamestate


def test_a_head_that_changed_culture_in_play_is_not_reverted():
    save, ref = _differing_saves(same_head=True)
    r = cultures_without_a_head(save, [ref], source=ref)
    assert r.differing == 0 and r.gamestate == save
    assert cultures_without_a_head(*_differing_saves(), ).differing == 0      # without a source: never


COUNTIES = ("county_manager={\n\tcounties={\n\t\tc_sobrarbe={\n\t\t\tculture=%s\n\t\t}\n"
            "\t\tc_jaca={\n\t\t\tculture=1\n\t\t}\n\t}\n}\n")


def test_a_county_with_no_culture_takes_the_references_for_that_county():
    save = gamestate(cultures=CULTURES, extra=COUNTIES % "4294967295")
    ref = gamestate(cultures=culture(3, "basque"), extra=COUNTIES % "3")
    r = null_county_cultures(save, ref)
    assert r.written == ["c_sobrarbe: basque"] and not r.left
    assert b"c_sobrarbe={\n\t\t\tculture=1\n" in r.gamestate          # the save's basque, by template
    assert b"c_jaca={\n\t\t\tculture=1\n" in r.gamestate


def test_a_county_whose_reference_culture_the_save_lacks_is_left_and_named():
    save = gamestate(cultures=culture(0, "karluk"), extra=COUNTIES % "4294967295")
    ref = gamestate(cultures=culture(3, "basque"), extra=COUNTIES % "3")
    r = null_county_cultures(save, ref)
    assert not r.written and r.left == ["c_sobrarbe: this save has no basque culture"] and r.gamestate == save


def test_lint_names_a_person_with_no_culture_in_a_house_with_no_head():
    save, _ = _person_saves()
    rep = L.LintReport()
    L.check_culture_resolves(save, rep)
    found = {f.check: f for f in rep.findings}
    assert found["a character without a culture field has a house head"].count == 1
    assert found["a house with living members has a head"].count == 1
    headed, _ = _person_saves(save_head="\thead_of_house=6\n")
    rep = L.LintReport()
    L.check_culture_resolves(headed, rep)
    assert rep.findings == []
