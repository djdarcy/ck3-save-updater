"""Finding a dead character by name (the generalist's G6, 2026-12-01): ``CharacterIndex.find_dead`` and
``resolve_dead_character`` look among the dead the save keeps whole (``dead_unprunable``) the way ``find`` and
``resolve_character`` look among the living: an id, or a first name and narrowing words (a parent's first name, the
house). The living lookup is unchanged: a dead character is never returned by it.

Used first by ``set-house <who> "of <character>"``, so a dead grandmother's house can be named by her name.

Prediction, written before the code: on the tree as it was, ``find_dead`` does not exist (every test of it errors),
the living lookup's two tests pass (guards), and ``set-house ... "of Bruide"`` is refused with "no living
character answers to 'Bruide'"."""

from __future__ import annotations

import pytest

from ck3_save_migrator import cli
from ck3_save_migrator.characters import CharacterError, CharacterIndex, resolve_character
from ck3_save_migrator.savefile import read_save
from tests.fixtures.make_ck3 import DEFAULT_META, build_ck3

BODY = (
    b"date=987.10.27\ncurrently_played_characters={ 1 }\n"
    b"living={\n"
    b"1={\n\tfirst_name=\"Beidh\"\n\tbirth=950.1.1\n\tculture=10\n\trite=5\n\tdynasty_house=100\n}\n"
    b"10={\n\tfirst_name=\"Conchenn\"\n\tbirth=980.8.16\n\tfemale=yes\n\trite=5\n\tdynasty_house=200\n}\n"
    b"11={\n\tfirst_name=\"Ailbe\"\n\tbirth=940.1.1\n\tculture=25\n\trite=5\n\tdynasty_house=200\n}\n"
    b"12={\n\tfirst_name=\"Fergus\"\n\tbirth=960.1.1\n\trite=5\n\tdynasty_house=200\n}\n"
    b"}\n"
    b"dead_unprunable={\n"
    b"30={\n\tfirst_name=\"Bruide\"\n\tbirth=920.1.1\n\tculture=20\n\trite=5\n\tdynasty_house=100\n"
    b"\tfamily_data={\n\t\tchild={ 31 }\n\t}\n\tdead_data={\n\t\tdate=970.1.1\n\t}\n}\n"
    b"31={\n\tfirst_name=\"Bruide\"\n\tbirth=945.1.1\n\trite=5\n\tdynasty_house=300\n"
    b"\tfamily_data={\n\t\tchild={ 10 }\n\t}\n\tdead_data={\n\t\tdate=980.1.1\n\t}\n}\n"
    b"40={\n\tfirst_name=\"Modron\"\n\tbirth=930.1.1\n\tfemale=yes\n\tculture=30\n\trite=5\n\tdynasty_house=300\n"
    b"\tdead_data={\n\t\tdate=975.1.1\n\t}\n}\n"
    b"}\n"
    b"dynasties={\n\tdynasties={\n50={\n\tname=\"dynn_A\"\n}\n60={\n\tname=\"dynn_B\"\n}\n\t}\n"
    b"\tdynasty_house={\n"
    b"100={\n\tname=\"dynn_Dorchaidhe\"\n\thead_of_house=1\n\tdynasty=50\n}\n"
    b"200={\n\tlocalized_name=\"Kildare\"\n\thead_of_house=11\n\tdynasty=60\n}\n"
    b"300={\n\tname=\"dynn_Osraige\"\n\thead_of_house=40\n\tdynasty=60\n}\n"
    b"\t}\n}\n"
)


@pytest.fixture
def g() -> bytes:
    return DEFAULT_META + BODY


def test_a_dead_character_is_found_by_id_and_by_a_unique_name(g):
    ix = CharacterIndex(g)
    assert [c.id for c in ix.find_dead("40")] == [40]
    assert [c.id for c in ix.find_dead("Modron")] == [40]
    c = ix.find_dead("Modron")[0]
    assert (c.first_name, c.female, c.house_id, c.age, c.dead) == ("Modron", True, "300", None, True)


def test_a_shared_dead_name_is_narrowed_by_a_parent_or_the_house(g):
    ix = CharacterIndex(g)
    assert sorted(c.id for c in ix.find_dead("Bruide")) == [30, 31]
    assert [c.id for c in ix.find_dead("Bruide mac Bruide")] == [31]          # 31's father is 30
    assert [c.id for c in ix.find_dead("Bruide Osraige")] == [31]
    assert [c.id for c in ix.find_dead("Bruide Dorchaidhe")] == [30]


def test_resolve_dead_refuses_none_and_several_with_the_candidates(g):
    from ck3_save_migrator.characters import resolve_dead_character
    assert resolve_dead_character(g, "Modron").id == 40
    with pytest.raises(CharacterError) as exc:
        resolve_dead_character(g, "Bruide")
    text = str(exc.value)
    assert "matches 2 dead characters" in text and "30  Bruide" in text and "31  Bruide" in text and "dead" in text
    with pytest.raises(CharacterError, match="no dead character answers to 'Nobody'"):
        resolve_dead_character(g, "Nobody")


# ---- the living lookup is as it was (guards: green on both trees)
def test_the_living_lookup_never_returns_the_dead(g):
    with pytest.raises(CharacterError, match="no living character answers to 'Modron'"):
        resolve_character(g, "Modron")
    assert resolve_character(g, "Conchenn").id == 10


def test_a_living_character_is_described_as_before(g):
    ix = CharacterIndex(g)
    assert ix.describe(ix.character(10)).split() == ["10", "Conchenn", "(F,", "age", "7,", "born", "980.8.16)",
                                                    "house", "200", "father", "31", "Bruide",
                                                    "mother", "-", "titles", "-"]


# ---- set-house takes a dead character by name
@pytest.fixture(autouse=True)
def no_terminal(monkeypatch):
    monkeypatch.setattr(cli, "interactive", lambda: False)


def test_set_house_takes_the_house_of_a_dead_character_by_name(tmp_path, capsys):
    save = tmp_path / "Camp.ck3"
    save.write_bytes(build_ck3(body=BODY))
    assert cli.main(["edit", str(save), "set-house", "Conchenn", "of Modron"]) == 0
    said = capsys.readouterr()
    assert "the house of 40 Modron (dead)" in said.out + said.err
    g1 = read_save(save.with_name("Camp__set-house.ck3")).gamestate
    assert CharacterIndex(g1).character(10).house_id == "300"


def test_set_house_lists_the_dead_when_a_dead_name_is_shared(tmp_path, capsys):
    save = tmp_path / "Camp.ck3"
    save.write_bytes(build_ck3(body=BODY))
    # Fergus is nobody's kin here, so both dead Bruides are strangers to him
    assert cli.main(["edit", str(save), "set-house", "Fergus", "of Bruide"]) == 1
    err = capsys.readouterr().err
    assert "matches 2 dead characters" in err
    assert cli.main(["edit", str(save), "set-house", "Fergus", "of Bruide Dorchaidhe"]) == 0
    assert CharacterIndex(read_save(save.with_name("Camp__set-house.ck3")).gamestate).character(12).house_id == "100"


def test_two_dead_relatives_of_one_name_are_listed_by_what_they_are_to_her(tmp_path, capsys):
    """Conchenn's father and his father are both dead Bruides: kin come first, and two of one name are refused
    with who each is to her."""
    save = tmp_path / "Camp.ck3"
    save.write_bytes(build_ck3(body=BODY))
    assert cli.main(["edit", str(save), "set-house", "Conchenn", "of Bruide"]) == 1
    err = capsys.readouterr().err
    assert "'Bruide' names 2 of her relatives" in err
    assert "her father: 31 Bruide" in err and "her father's father: 30 Bruide" in err
    assert cli.main(["edit", str(save), "set-house", "Conchenn", "of Bruide Dorchaidhe"]) == 0       # the grandfather
    assert CharacterIndex(read_save(save.with_name("Camp__set-house.ck3")).gamestate).character(10).house_id == "100"


def test_a_name_both_living_and_dead_say_so_and_narrowing_reaches_the_dead(tmp_path, capsys):
    """On the campaign, first names are shared widely (three living Belets for one dead grandmother), so the
    living list is not the end: the refusal counts the dead who also answer, and narrowing by the house reaches
    them (no living one answers to the narrowed text)."""
    body = BODY.replace(b'11={\n\tfirst_name="Ailbe"', b'12={\n\tfirst_name="Modron"\n\tbirth=960.1.1\n\trite=5\n'
                        b'\tdynasty_house=100\n}\n11={\n\tfirst_name="Ailbe"')
    save = tmp_path / "Camp.ck3"
    save.write_bytes(build_ck3(body=body))
    assert cli.main(["edit", str(save), "set-house", "Conchenn", "of Modron"]) == 0          # one living Modron
    save.with_name("Camp__set-house.ck3").unlink()
    save.with_name("Camp__set-house.edits.json").unlink()
    body2 = body.replace(b'12={\n\tfirst_name="Modron"\n\tbirth=960.1.1\n\trite=5\n\tdynasty_house=100\n}\n',
                         b'12={\n\tfirst_name="Modron"\n\tbirth=960.1.1\n\trite=5\n\tdynasty_house=100\n}\n'
                         b'13={\n\tfirst_name="Modron"\n\tbirth=961.1.1\n\trite=5\n\tdynasty_house=100\n}\n')
    save.write_bytes(build_ck3(body=body2))
    capsys.readouterr()
    assert cli.main(["edit", str(save), "set-house", "Conchenn", "of Modron"]) == 1
    assert "matches 2 living characters" in (err := capsys.readouterr().err) and "1 dead character also answers" in err
    assert cli.main(["edit", str(save), "set-house", "Conchenn", "of Modron Osraige"]) == 0   # the dead one's house
    assert CharacterIndex(read_save(save.with_name("Camp__set-house.ck3")).gamestate).character(10).house_id == "300"


def test_nobody_living_or_dead_is_said_so(tmp_path, capsys):
    save = tmp_path / "Camp.ck3"
    save.write_bytes(build_ck3(body=BODY))
    assert cli.main(["edit", str(save), "set-house", "Conchenn", "of Nobody"]) == 1
    assert "no living character answers to 'Nobody'" in (err := capsys.readouterr().err)
    assert "no dead character answers to it either" in err


def test_a_living_match_comes_first(tmp_path):
    """A name the living answer to is never looked up among the dead."""
    save = tmp_path / "Camp.ck3"
    save.write_bytes(build_ck3(body=BODY))
    assert cli.main(["edit", str(save), "set-house", "Conchenn", "of Beidh"]) == 0
    assert CharacterIndex(read_save(save.with_name("Camp__set-house.ck3")).gamestate).character(10).house_id == "100"
