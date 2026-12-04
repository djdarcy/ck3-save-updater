"""``set-house``: one character joins another house and keeps their own culture and faith.

What a save records (measured 2026-11-30 on a pair of game-written saves between which a cadet house was founded,
and on a fresh 1.21 game): membership is the character's ``dynasty_house=`` alone; a house records its head and
never its members. But ``culture=`` is written only where it differs from the house head's and is restored from the
head on load, so a change of ``dynasty_house=`` alone hands the character the new head's culture. The edit writes
the culture they have today (and the faith, in the layout before ``rite=``) wherever that would otherwise change.

The fixture is in the layout 1.20 and 1.21 write (every character has a ``rite=``; ``culture=`` only where it
differs from the head's); OLD is the 1.8.1 layout (no ``rite=``; ``culture=`` and ``faith=`` both left to the head).
The 1.20 half rests on E10's reading of 1.20 saves: no 1.20 game-written save was read for this edit.

Prediction, written before the first run: with the edit as designed first (``dynasty_house=`` only),
``test_she_keeps_her_culture_and_rite`` fails, since her culture resolves to the new head's; the control inside it
shows that directly. Every file is under ``tmp_path``."""

from __future__ import annotations

import pytest

from ck3_save_migrator import cli
from ck3_save_migrator import edit as E
from ck3_save_migrator import holder_scope as H
from ck3_save_migrator.characters import CharacterIndex
from ck3_save_migrator.cultures import Cultures
from ck3_save_migrator.savefile import read_save
from tests.fixtures.make_ck3 import DEFAULT_META, build_ck3


def person(i: int, name: str, house: int | None, *, female=False, culture=None, rite=None, faith=None,
           children=(), extra: bytes = b"") -> bytes:
    out = f'{i}={{\n\tfirst_name="{name}"\n\tbirth=950.1.{i}\n'.encode()
    out += b"\tfemale=yes\n" if female else b""
    out += f"\tculture={culture}\n".encode() if culture is not None else b""
    out += f"\tfaith={faith}\n".encode() if faith is not None else b""
    out += f"\trite={rite}\n".encode() if rite is not None else b""
    out += f"\tdynasty_house={house}\n".encode() if house is not None else b""
    out += b"\tskill={ 1 2 3 4 5 6 }\n"
    if children:
        out += b"\tfamily_data={\n\t\tchild={ " + " ".join(map(str, children)).encode() + b" }\n\t}\n"
    return out + extra + b"}\n"


HOUSES = (
    b"dynasties={\n"
    b"\tdynasties={\n"
    b'50={\n\tname="dynn_Dorchaidhe"\n\tdynasty_head=1\n}\n'
    b'60={\n\tlocalized_name="Kildare"\n\tdynasty_head=3\n}\n'
    b"\t}\n"
    b"\tdynasty_house={\n"
    b'100={\n\tname="dynn_Dorchaidhe"\n\thead_of_house=1\n\tdynasty=50\n\thistorical={ 1 }\n}\n'
    b'200={\n\tlocalized_name="Kildare"\n\thead_of_house=3\n\tdynasty=60\n\thistorical={ 3 }\n}\n'
    b'300={\n\tname="dynn_Welf"\n\thead_of_house=7\n\tdynasty=60\n\thistorical={ 7 }\n}\n'
    b'400={\n\tkey="house_same"\n\thead_of_house=10\n\tdynasty=50\n\thistorical={ 10 }\n}\n'
    b'500={\n\tname="dynn_Welf"\n\thead_of_house=11\n\tdynasty=50\n\thistorical={ 11 }\n}\n'
    b"\t}\n"
    b"}\n"
)

# the layout 1.20 and 1.21 write: everyone has a rite; a member has culture= only where it differs from the head's
LIVING = (
    person(1, "Beidh", 100, culture=10, rite=5, extra=b"\tlanded_data={\n\t\tsuccession={ 4 2 }\n\t}\n")
    + person(2, "Aibinn", 100, female=True, rite=5, children=(4,))
    + person(3, "Tylze", 200, culture=20, rite=7, children=(4,))
    + person(4, "Litava", 200, female=True, rite=7, children=(5, 6))
    + person(5, "Odo", 200, rite=7)
    + person(6, "Ema", 300, female=True, rite=7)
    + person(7, "Wim", 300, culture=30, rite=7)
    + person(8, "Sib", 200, culture=25, rite=7)
    + person(9, "Same", 200, rite=7)
    + person(10, "Hed", 400, culture=20, rite=7)
    + person(11, "Otto", 500, culture=30, rite=7)
    + person(12, "Lone", None, culture=40, rite=7)
)
BODY = (b"date=987.10.27\ncurrently_played_characters={ 1 }\nliving={\n" + LIVING + b"}\n" + HOUSES)

# the 1.8.1 layout: no rite=; culture= and faith= both left to the house head
OLD_LIVING = (
    person(1, "Beidh", 100, culture=10, faith=102)
    + person(2, "Aibinn", 100, female=True, children=(4,))
    + person(3, "Tylze", 200, culture=20, faith=77, children=(4,))
    + person(4, "Litava", 200, female=True)
)
OLD_BODY = b"date=987.10.27\ncurrently_played_characters={ 1 }\nliving={\n" + OLD_LIVING + b"}\n" + HOUSES


@pytest.fixture(autouse=True)
def no_terminal(monkeypatch):
    monkeypatch.setattr(cli, "interactive", lambda: False)


def make(tmp_path, body: bytes = BODY):
    p = tmp_path / "Camp.ck3"
    p.write_bytes(build_ck3(body=body))
    return p


def run(save, *values, code: int = 0):
    assert cli.main(["edit", str(save), "set-house", *values]) == code
    return save.with_name("Camp__set-house.ck3")


def resolved(g: bytes, cid: int) -> tuple:
    """(culture as the game resolves it, the rite line) for a living character."""
    cu = Cultures(g)
    e = cu.living[str(cid).encode()]
    body = g[e.open:e.close]
    rite = [ln for ln in body.split(b"\n") if ln.startswith(b"\trite=")]
    return cu.of(e)[0], rite


def house(g: bytes, cid: int) -> str:
    return CharacterIndex(g).character(cid).house_id


# ---- the move, and what keeps her as she is
def test_she_joins_her_mothers_house_and_only_two_lines_change(tmp_path):
    save = make(tmp_path)
    g0 = read_save(save).gamestate
    g1 = read_save(run(save, "Litava", "mother")).gamestate
    want = g0.replace(b'4={\n\tfirst_name="Litava"\n\tbirth=950.1.4\n\tfemale=yes\n\trite=7\n\tdynasty_house=200\n',
                      b'4={\n\tfirst_name="Litava"\n\tbirth=950.1.4\n\tfemale=yes\n\tculture=20\n\trite=7\n'
                      b'\tdynasty_house=100\n')
    assert want != g0 and g1 == want                      # the culture line sits where the game writes it


def test_she_keeps_her_culture_and_rite(tmp_path):
    save = make(tmp_path)
    g0 = read_save(save).gamestate
    before = resolved(g0, 4)
    assert before == (b"20", [b"\trite=7"])               # today: her father's house head's culture
    # control: the change of house alone, as the design first had it, hands her the new head's culture
    alone = g0.replace(b'\tfemale=yes\n\trite=7\n\tdynasty_house=200\n\tskill={ 1 2 3 4 5 6 }\n\tfamily_data={\n'
                       b'\t\tchild={ 5 6 }', b'\tfemale=yes\n\trite=7\n\tdynasty_house=100\n\tskill={ 1 2 3 4 5 6 }\n'
                       b'\tfamily_data={\n\t\tchild={ 5 6 }')
    assert alone != g0 and resolved(alone, 4)[0] == b"10"
    g1 = read_save(run(save, "Litava", "mother")).gamestate
    assert house(g1, 4) == "100" and resolved(g1, 4) == before


def test_nothing_is_written_for_someone_with_a_culture_of_their_own(tmp_path):
    save = make(tmp_path)
    g0 = read_save(save).gamestate
    g1 = read_save(run(save, "Sib", "house Dorchaidhe")).gamestate
    assert g1 == g0.replace(b"\tculture=25\n\trite=7\n\tdynasty_house=200\n", b"\tculture=25\n\trite=7\n"
                            b"\tdynasty_house=100\n")


def test_nothing_is_written_where_the_new_head_has_the_same_culture(tmp_path):
    save = make(tmp_path)
    g1 = read_save(run(save, "Same", "house 400")).gamestate
    assert house(g1, 9) == "400" and b"\tculture=" not in g1[g1.index(b'9={\n\tfirst_name="Same"'):][:90]
    assert resolved(g1, 9)[0] == b"20"


def test_the_layout_before_rite_gets_culture_and_faith(tmp_path):
    save = make(tmp_path, OLD_BODY)
    g0 = read_save(save).gamestate
    g1 = read_save(run(save, "Litava", "mother")).gamestate
    assert g1 == g0.replace(b'4={\n\tfirst_name="Litava"\n\tbirth=950.1.4\n\tfemale=yes\n\tdynasty_house=200\n',
                            b'4={\n\tfirst_name="Litava"\n\tbirth=950.1.4\n\tfemale=yes\n\tculture=20\n\tfaith=77\n'
                            b'\tdynasty_house=100\n')


# ---- what the plan says
def test_the_plan_names_the_dynasty_change_the_heir_and_the_culture(tmp_path, capsys):
    save = make(tmp_path)
    run(save, "Litava", "mother", "--dry-run")
    said = capsys.readouterr()
    out = said.out + said.err
    # no localisation in a fixture, so a house named by its key shows the key, as the editor's other lines do
    assert "house 200 Kildare (dynasty 60 Kildare) -> house 100 dynn_Dorchaidhe (dynasty 50 dynn_Dorchaidhe)" in out
    assert "the house of her mother, 2 Aibinn" in out
    assert "this changes her dynasty from 60 Kildare to 50 dynn_Dorchaidhe" in out
    assert "culture 20 written, so she keeps what she has today" in out
    assert "she is the player's heir" in out and "after this edit she is of it" in out
    assert "her children not moved: 5 Odo (house 200), 6 Ema (house 300)" in out
    assert "the game's own change of house takes the children along" in out
    assert sorted(f.name for f in tmp_path.iterdir()) == ["Camp.ck3"]           # --dry-run wrote nothing


def test_a_dynasty_known_only_by_its_key_shows_no_name(tmp_path, capsys):
    """A dynasty's key= is a history id ("661"); the plan shows the id alone, never the key as if it were a name
    (seen on the campaign: "dynasty 1951 12270", 2026-12-01)."""
    save = make(tmp_path, BODY.replace(b'60={\n\tlocalized_name="Kildare"\n', b'60={\n\tkey="12270"\n'))
    run(save, "Litava", "mother", "--dry-run")
    said = capsys.readouterr()
    out = said.out + said.err
    assert "house 200 Kildare (dynasty 60) ->" in out and "12270" not in out


def test_a_house_of_the_same_dynasty_announces_no_change_of_dynasty(tmp_path, capsys):
    save = make(tmp_path)
    run(save, "Odo", "of Wim", "--dry-run")
    said = capsys.readouterr()
    out = said.out + said.err
    assert "-> house 300 dynn_Welf (dynasty 60 Kildare), the house of 7 Wim" in out and "changes his dynasty" not in out


# ---- children
def test_children_stay_unless_asked_and_only_those_of_the_old_house_move(tmp_path, capsys):
    save = make(tmp_path)
    g1 = read_save(run(save, "Litava", "mother")).gamestate
    assert (house(g1, 5), house(g1, 6)) == ("200", "300")
    save.with_name("Camp__set-house.ck3").unlink()
    save.with_name("Camp__set-house.edits.json").unlink()
    capsys.readouterr()
    g0 = read_save(save).gamestate
    g2 = read_save(run(save, "Litava", "mother", "--with-children")).gamestate
    assert (house(g2, 4), house(g2, 5), house(g2, 6)) == ("100", "100", "300")
    assert resolved(g2, 5) == resolved(g0, 5) == (b"20", [b"\trite=7"])         # the child keeps his culture too
    out = capsys.readouterr().out
    assert "moved with her: 5 Odo (house 200) [culture 20 written]" in out and "not moved: 6 Ema (house 300)" in out


# ---- the sources
@pytest.mark.parametrize("source, new", [("of Wim", "300"), ("house 300", "300"), ("house Kildare", "200"),
                                         ("house Dorchaidhe", "100"), ("house same", "400"),
                                         ("mother's mother", "100"), ("MOTHER’S MOTHER", "100")])
def test_a_source_names_the_house(tmp_path, source, new):
    save = make(tmp_path)
    who = "Odo" if "mother" in source.lower() else "Ema" if new == "200" else "Odo"
    assert house(read_save(run(save, who, source)).gamestate, 5 if who == "Odo" else 6) == new


def test_refusals(tmp_path, capsys):
    save = make(tmp_path)
    for values, said in (
            (("Tylze", "house Dorchaidhe"), "3 Tylze is the head of house 200 Kildare"),
            (("Litava", "uncle"), "'uncle' is not a house to take; the source is one of mother, father"),
            (("Beidh", "mother"), "this save records no mother of 1 Beidh"),
            (("Litava", "father's father"), "this save records no father of 3 Tylze"),
            (("Litava", "house Welf"), "'Welf' names 2 houses; give the id"),
            (("Litava", "house Nobody"), "no house answers to 'Nobody'"),
            (("Litava", "of Lone"), "12 Lone belongs to no house"),
            (("Lone", "house Kildare"), "12 Lone belongs to no house; giving a house to someone who has none")):
        assert cli.main(["edit", str(save), "set-house", *values]) == 1
        assert said in capsys.readouterr().err, values
    assert sorted(f.name for f in tmp_path.iterdir()) == ["Camp.ck3"]


def test_already_of_that_house_changes_nothing(tmp_path, capsys):
    save = make(tmp_path)
    assert cli.main(["edit", str(save), "set-house", "Litava", "father"]) == 0          # a result, not an error
    said = capsys.readouterr()
    assert "4 Litava is already of house 200 Kildare" in said.out and "nothing written" in said.out
    assert said.err == "" and sorted(f.name for f in tmp_path.iterdir()) == ["Camp.ck3"]   # no file, no ledger


# ---- "of <name>": her own kin first (the director's ruling, 2026-12-04)
def test_a_name_is_looked_for_among_her_kin_before_the_world(tmp_path, capsys):
    """On the campaign "of Tylze" took an unrelated living Tylze, not Litava's father. With a second, unrelated
    Tylze in the save the father is still the one taken, and the plan says who he is to her."""
    stranger = person(13, "Tylze", 300, culture=30, rite=7)
    save = make(tmp_path, BODY.replace(b"}\n" + HOUSES, stranger + b"}\n" + HOUSES))
    assert cli.main(["edit", str(save), "set-house", "Odo", "of Tylze", "--dry-run"]) == 0
    said = capsys.readouterr()
    out = said.out + said.err
    assert "the house of his mother's father, 3 Tylze" in out and "-> house 200" not in out
    # Odo is of house 200 already, as his grandfather is: nothing to change, said plainly
    assert "5 Odo is already of house 200 Kildare" in out
    # Ema is of house 300: her grandfather's house is 200, and the stranger (house 300) is never considered
    assert cli.main(["edit", str(save), "set-house", "Ema", "of Tylze", "--dry-run"]) == 0
    said = capsys.readouterr()
    assert "-> house 200 Kildare" in said.out + said.err and "her mother's father, 3 Tylze" in said.out + said.err


def test_kin_are_named_by_what_they_are_to_her(tmp_path, capsys):
    save = make(tmp_path)
    for who, source, said_as in (("Litava", "of Aibinn", "her mother, 2 Aibinn"),
                                 ("Litava", "of Odo", "her son, 5 Odo"),
                                 ("Odo", "of Ema", "his sister, 6 Ema"),
                                 ("Ema", "of Litava", "her mother, 4 Litava")):
        cli.main(["edit", str(save), "set-house", who, source, "--dry-run"])
        said = capsys.readouterr()
        assert f"the house of {said_as}" in said.out + said.err, (who, source)


def test_someone_who_is_not_kin_is_named_without_a_relation(tmp_path, capsys):
    save = make(tmp_path)
    assert cli.main(["edit", str(save), "set-house", "Odo", "of Wim", "--dry-run"]) == 0
    said = capsys.readouterr()
    assert "the house of 7 Wim" in said.out + said.err and "his " not in (said.out + said.err).split("the house of")[1][:12]


# ---- the door's promises
def test_revert_gives_the_original_back(tmp_path):
    save = make(tmp_path)
    out = run(save, "Litava", "mother", "--with-children")
    assert E.read_ledger(out)["entries"][0]["params"] == {"who": 4, "source": "mother", "with_children": True}
    assert cli.main(["edit", str(out), "revert"]) == 0
    assert read_save(out.with_name("Camp__set-house__revert.ck3")).gamestate == read_save(save).gamestate


def test_help_shows_the_switch(tmp_path):
    lines = E.help_lines(E.find_edit("set-house"))
    assert lines[3].endswith("set-house <who> <source> [--with-children]")


# ---- the house resolver, shared with the artifact scopes
def test_find_house_by_id_shown_name_given_name_and_key():
    g = DEFAULT_META + BODY
    ix = CharacterIndex(g)
    assert [H.find_house(g, ix, t) for t in ("200", "Kildare", "kildare", "dynn_Dorchaidhe", "Dorchaidhe",
                                             "house_same", "same")] == [200, 200, 200, 100, 100, 400, 400]
    with pytest.raises(H.ScopeError, match="names 2 houses"):
        H.find_house(g, ix, "Welf")
    with pytest.raises(H.ScopeError, match="no house has the id 999"):
        H.find_house(g, ix, "999")


def test_an_artifact_scope_takes_a_house_by_name():
    g = DEFAULT_META + BODY
    ix = CharacterIndex(g)
    assert H.resolve(g, ix, "house Kildare").holders == frozenset({3, 4, 5, 8, 9})
    assert H.resolve(g, ix, "house Tylze").holders == frozenset({3, 4, 5, 8, 9})     # a character still comes first
    with pytest.raises(H.ScopeError, match="no living character answers to 'Nobody'"):
        H.resolve(g, ix, "house Nobody")
