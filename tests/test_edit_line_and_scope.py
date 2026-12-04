"""Two things a checklist run of the edits found (2026-12-04, the director's unit for the generalist worker).

1. ``-v`` on an ``edit`` line. The editor prints "... N more with -v", but ``edit <save> <edit> <values> -v`` was
   refused ("not understood: -v"), and ``edit <save> -v <edit> ...`` listed the edits instead of running one. ``-v``
   and ``-q`` are now taken from anywhere on an ``edit`` line.
2. "holders in scope". ``all`` counted the people who hold an artifact while the other scopes counted everyone in
   the scope, so ``all`` looked smaller than ``realm``. The phrase now means one thing: the people in the scope,
   "of whom N hold an artifact" where the two differ.

Prediction, written before the fix: on the tree as it was, the two ``-v`` placements fail as described (exit 1; the
list), and ``all`` prints "8 holders in scope" on the fixture. Every file is under ``tmp_path``."""

from __future__ import annotations

from ck3_save_migrator import cli
from ck3_save_migrator import edit as E
from tests.fixtures.make_ck3 import build_ck3
from tests.test_edit_repair_artifacts import game, no_terminal, save, world  # noqa: F401  (fixtures)


def many(tmp_path):
    """Fourteen worn artifacts of the player's: more than the ten change lines shown without -v."""
    p = tmp_path / "Many.ck3"
    p.write_bytes(build_ck3(body=world(extra={100 + i: (40, "1", "60", "", False, False) for i in range(12)})))
    return p


def test_v_after_the_edits_values_shows_every_change(tmp_path, capsys):
    p = many(tmp_path)
    assert cli.main(["edit", str(p), "repair-artifacts", "mine", "--dry-run", "-v"]) == 0
    out = capsys.readouterr().out
    assert out.count("change at") == 14 and "more with -v" not in out


def test_v_between_the_save_and_the_edit_runs_the_edit(tmp_path, capsys):
    p = many(tmp_path)
    assert cli.main(["edit", str(p), "-v", "repair-artifacts", "mine", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "EDITS  ck3update edit" not in out                  # it used to list the edits
    assert out.count("change at") == 14


def test_the_hint_is_true_as_typed(tmp_path, capsys):
    """The line says "... 4 more with -v": typing the same command with -v at its end shows them."""
    p = many(tmp_path)
    line = ["edit", str(p), "repair-artifacts", "mine", "--dry-run"]
    assert cli.main(line) == 0
    assert "... 4 more with -v" in capsys.readouterr().out
    assert cli.main(line + ["-v"]) == 0
    assert capsys.readouterr().out.count("change at") == 14


def test_only_an_edit_line_is_touched():
    assert cli.hoist_edit_verbosity(["edit", "S", "set-sex", "10", "male", "-v", "--dry-run"]) == \
        ["-v", "edit", "S", "set-sex", "10", "male", "--dry-run"]
    assert cli.hoist_edit_verbosity(["edit", "S", "-vv", "x", "-q"]) == ["-vv", "-q", "edit", "S", "x"]
    assert cli.hoist_edit_verbosity(["update", "S", "-v"]) == ["update", "S", "-v"]
    assert cli.hoist_edit_verbosity(["-v", "edit", "S", "x"]) == ["-v", "edit", "S", "x"]
    assert cli.hoist_edit_verbosity([]) == []


def test_all_says_who_is_in_scope_and_how_many_hold_an_artifact(save, game):  # noqa: F811
    what = E.plan_edit(save, "repair-artifacts", ["all"]).what
    assert what.startswith("every artifact in the save: everyone in the save, of whom 8 hold an artifact; "
                           "12 artifacts; ")
    assert "holders in scope" not in what


def test_a_scope_whose_people_all_hold_an_artifact_keeps_the_short_form(save, game):  # noqa: F811
    assert "1 holder in scope; 3 artifacts" in E.plan_edit(save, "repair-artifacts", ["mine"]).what
    assert "4 holders in scope; 6 artifacts" in E.plan_edit(save, "repair-artifacts", ["realm"]).what


def test_a_scope_with_people_who_hold_nothing_says_both(tmp_path, game):  # noqa: F811
    """The courtier's one artifact given to the player: four people in the realm, three of whom hold an artifact."""
    body = world()
    moved = body.replace(b"\t\t\towner=50\n", b"\t\t\towner=40\n")
    assert moved != body
    p = tmp_path / "Camp.ck3"
    p.write_bytes(build_ck3(body=moved))
    what = E.plan_edit(p, "repair-artifacts", ["realm"]).what
    assert "4 people in scope, of whom 3 hold an artifact; 6 artifacts" in what
