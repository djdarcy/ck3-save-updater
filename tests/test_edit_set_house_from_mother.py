"""``set-house`` and ``house_from_mother``: the mark game 1.21.1 writes on a character of the mother's house.

Measured 2026-12-04 on the one save 1.21.1 wrote (92,721 characters): everyone whose house is the mother's and not
the father's carries ``house_from_mother=yes`` (4,559 of 4,559); nobody in the father's house does (0 of 42,597);
where both parents are of one house, some do and some do not (164 of 2,848), which the houses cannot settle. It sits
after ``female=yes`` or ``birth=`` (or ``was_playable=``), before ``nickname_text=``.

The contract (the director, addendum B of the set-house design, five points):
  1. on a save whose layout carries the field (present on anyone), write it when the character ends in the mother's
     house and the father's house differs, or he has none, or is unknown;
  2. remove it when the character ends in a house that is not the mother's;
  3. both parents of the new house: leave the field as it is;
  4. decided by the layout, never the version: on a save without the field, write nothing;
  5. with ``--with-children``, the same for each child moved, against that child's own parents.

Prediction, written before the code: on the tree as it was, the edit never writes or removes the field, so points
1, 2 and 5 fail; points 3 and 4 pass on both trees (guards: nothing is written there). Every file is under
``tmp_path``."""

from __future__ import annotations

import pytest

from ck3_save_migrator import cli
from ck3_save_migrator.savefile import read_save
from tests.fixtures.make_ck3 import build_ck3
from tests.test_edit_set_house import BODY, HOUSES, person

MARK = b"\thouse_from_mother=yes\n"

# Odo (5) is of house 200, his mother Litava's; no father on record: in a 1.21.1 save he carries the mark
ODO = b'5={\n\tfirst_name="Odo"\n\tbirth=950.1.5\n'
LAYOUT = BODY.replace(ODO, ODO + MARK)
assert LAYOUT != BODY

# both parents of one house: Pia (20) and Per (21) are of house 100; their child Kid (22) is of house 300
SAME = LAYOUT.replace(b"}\n" + HOUSES, person(20, "Pia", 100, female=True, rite=5, children=(22,))
                      + person(21, "Per", 100, rite=5, children=(22,))
                      + person(22, "Kid", 300, rite=7) + b"}\n" + HOUSES)
assert SAME != LAYOUT


@pytest.fixture(autouse=True)
def no_terminal(monkeypatch):
    monkeypatch.setattr(cli, "interactive", lambda: False)


def run(tmp_path, body: bytes, *values, code: int = 0):
    save = tmp_path / "Camp.ck3"
    save.write_bytes(build_ck3(body=body))
    assert cli.main(["edit", str(save), "set-house", *values]) == code
    out = save.with_name("Camp__set-house.ck3")
    return (read_save(out).gamestate if out.exists() else None), read_save(save).gamestate


def entry(g: bytes, cid: int) -> bytes:
    a = g.index(f"\n{cid}={{\n".encode()) + 1
    return g[a:g.index(b"\n}\n", a)]


# ---- point 1
def test_the_mark_is_written_for_someone_who_joins_the_mothers_house(tmp_path, capsys):
    after, before = run(tmp_path, LAYOUT, "Litava", "mother")
    said = capsys.readouterr()
    assert MARK not in entry(before, 4) + b"\n"
    # after female=yes, before the culture line the edit also writes, the rite and the house: the game's own order
    assert entry(after, 4).startswith(b'4={\n\tfirst_name="Litava"\n\tbirth=950.1.4\n\tfemale=yes\n'
                                      b'\thouse_from_mother=yes\n\tculture=20\n\trite=7\n\tdynasty_house=100\n')
    assert "house_from_mother=yes written" in said.out + said.err


def test_the_mark_follows_birth_where_there_is_no_female_line(tmp_path):
    """A man with no mark, moved to his mother's house: Odo without the mark, his mother Litava of house 200."""
    body = LAYOUT.replace(ODO + MARK, ODO).replace(b'\tfirst_name="Odo"\n\tbirth=950.1.5\n\trite=7\n\tdynasty_house=200\n',
                                                  b'\tfirst_name="Odo"\n\tbirth=950.1.5\n\trite=7\n\tdynasty_house=300\n')
    body = body.replace(b'6={\n\tfirst_name="Ema"\n\tbirth=950.1.6\n\tfemale=yes\n',
                        b'6={\n\tfirst_name="Ema"\n\tbirth=950.1.6\n\tfemale=yes\n' + MARK)      # keeps the layout present
    after, _ = run(tmp_path, body, "Odo", "mother")
    assert entry(after, 5).startswith(b'5={\n\tfirst_name="Odo"\n\tbirth=950.1.5\n\thouse_from_mother=yes\n')
    assert b"\tdynasty_house=200\n" in entry(after, 5) + b"\n"


# ---- point 2
def test_the_mark_is_removed_when_the_new_house_is_not_the_mothers(tmp_path, capsys):
    after, before = run(tmp_path, LAYOUT, "Odo", "of Wim")
    said = capsys.readouterr()
    assert MARK in entry(before, 5) + b"\n" and MARK not in entry(after, 5) + b"\n"
    assert b"\tdynasty_house=300\n" in entry(after, 5) + b"\n"
    assert "house_from_mother removed" in said.out + said.err


# ---- point 3 (a guard: nothing is written on either tree)
def test_both_parents_of_the_new_house_leave_the_mark_as_it_is(tmp_path, capsys):
    after, before = run(tmp_path, SAME, "Kid", "mother")
    said = capsys.readouterr()
    assert b"\tdynasty_house=100\n" in entry(after, 22) + b"\n"
    assert MARK not in entry(after, 22) + b"\n"                        # absent before, absent after
    assert "house_from_mother" not in said.out + said.err


# ---- point 4 (a guard)
def test_a_save_without_the_mark_anywhere_gets_none(tmp_path, capsys):
    after, _ = run(tmp_path, BODY, "Litava", "mother")
    assert b"house_from_mother" not in after
    assert "house_from_mother" not in capsys.readouterr().out


# ---- point 5
def test_with_children_each_child_is_judged_against_their_own_parents(tmp_path, capsys):
    """Litava and her son Odo move to house 100. Litava: her mother's house, her father's is 200: the mark is
    written. Odo: his mother is Litava, now of house 100, and no father is on record: he keeps his mark, which was
    already there. Ema (house 300) is not moved and not touched."""
    after, before = run(tmp_path, LAYOUT, "Litava", "mother", "--with-children")
    assert MARK in entry(after, 4) + b"\n"
    assert (entry(after, 5) + b"\n").count(MARK) == 1 and b"\tdynasty_house=100\n" in entry(after, 5) + b"\n"
    assert entry(after, 6) == entry(before, 6)


def test_a_child_moved_with_the_father_loses_the_mark(tmp_path, capsys):
    """Tylze cannot move (he heads his house), so the father here is Per: Kid carries the mark as a child of Pia's
    house... made so by hand: Kid of house 300 with the mark, his father Per moved with him to house 400. The new
    house is the father's and not the mother's (Pia stays in 100): the mark goes."""
    body = SAME.replace(b'22={\n\tfirst_name="Kid"\n\tbirth=950.1.22\n', b'22={\n\tfirst_name="Kid"\n\tbirth=950.1.22\n' + MARK)
    body = body.replace(b'\tfirst_name="Per"\n\tbirth=950.1.21\n\trite=5\n\tdynasty_house=100\n',
                        b'\tfirst_name="Per"\n\tbirth=950.1.21\n\trite=5\n\tdynasty_house=300\n')
    after, before = run(tmp_path, body, "Per", "house 400", "--with-children")
    assert MARK in entry(before, 22) + b"\n" and MARK not in entry(after, 22) + b"\n"
    assert b"\tdynasty_house=400\n" in entry(after, 22) + b"\n"


def test_a_marked_child_left_behind_is_named_in_the_plan(tmp_path, capsys):
    """Litava moves alone. Odo's house came from her and he carries the mark; he stays in the house she leaves, a
    state no game-written save has. The edit leaves him as he is and the plan says so (the director, 2026-12-04:
    until a load shows what the game does). With --with-children he moves, and the line is not said."""
    after, before = run(tmp_path, LAYOUT, "Litava", "mother")
    said = capsys.readouterr().out
    assert entry(after, 5) == entry(before, 5)
    assert "5 Odo: their house came from her; they stay in it; the game's own saves have no such case; " \
           "--with-children moves them with her" in " ".join(said.split())
    (tmp_path / "Camp__set-house.ck3").unlink()
    run(tmp_path, LAYOUT, "Litava", "mother", "--with-children")
    assert "their house came from her" not in capsys.readouterr().out


# ---- the door's promise
def test_revert_puts_the_mark_back_as_it_was(tmp_path):
    save = tmp_path / "Camp.ck3"
    save.write_bytes(build_ck3(body=LAYOUT))
    assert cli.main(["edit", str(save), "set-house", "Odo", "of Wim"]) == 0
    out = save.with_name("Camp__set-house.ck3")
    assert cli.main(["edit", str(out), "revert"]) == 0
    assert read_save(out.with_name("Camp__set-house__revert.ck3")).gamestate == read_save(save).gamestate
