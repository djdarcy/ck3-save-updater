"""The questions an update can ask are listed before the run, and ``--auto @<file>`` answers them from a file.

Two units of 2026-12-04 (the director's, from djdarcy's use of the tool):

* ``status`` and the plan ``update`` prints name every question the planned rules can ask, with its answers, its
  default and the ``--auto`` word. Before, the plan named ``resources`` only (one rule id typed into cli.py), so the
  three later questions were asked without being announced. The source is the declared decisions (policies.py),
  never a second list.
* ``--auto @answers.txt``: one ``name=answer`` per line, ``#`` comments, the same names and answers as on the command
  line. The command line wins wherever it stands. A wrong line stops before the plan and names the file and the
  line. The report says where each automatic answer came from.

Prediction, written before the code: every test here fails on the tree as it was (no ``policies.questions``, no
``choices.read_auto``, ``say_choices`` knows R46 only), except the two guards marked below."""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from ck3_save_migrator import choices as CH
from ck3_save_migrator import cli, policies


def said_by(monkeypatch, plan, args, asking):
    said = []
    monkeypatch.setattr(cli, "say", lambda level, text, *a, **k: said.append(text))
    cli.say_choices(plan, args, asking)
    return said


def plan_of(*ids):
    return NS(steps=[NS(id=i, will_run=True) for i in ids])


# ---- the questions come from the declared decisions
def test_every_registered_question_has_a_decision_that_asks_it():
    asked = policies.questions()
    assert set(asked) == set(CH.KINDS)                      # a new kind without a policy row fails here
    assert asked["resources"] == ("R46",) and asked["duchies"] == ("R50", "R14")
    assert asked["lost_land"] == ("R55",) and asked["lost_buildings"] == ("R41", "R42")


def test_the_plan_names_every_question_its_rules_can_ask(monkeypatch):
    said = said_by(monkeypatch, plan_of("R46", "R14", "R55", "R42", "R9"), NS(auto=None), False)
    assert [s.split(":")[1].strip() for s in said] == ["resources", "duchies", "lost_land", "lost_buildings"]
    assert all(s.startswith("question  : ") for s in said)


def test_each_line_gives_the_answers_the_default_and_the_auto_word(monkeypatch):
    said = said_by(monkeypatch, plan_of("R55"), NS(auto=None), None)            # None: status, no run in view
    assert said == ["question  : lost_land: accommodating by default; answers strict, accommodating; "
                    "--auto lost_land=s|a"]


def test_a_question_whose_rules_will_not_run_is_not_listed(monkeypatch):       # a guard: true before and after
    plan = NS(steps=[NS(id="R46", will_run=False), NS(id="R55", will_run=False)])
    assert said_by(monkeypatch, plan, NS(auto=None), True) == []


def test_how_it_will_be_answered_is_said_for_each_kind(monkeypatch):
    auto = said_by(monkeypatch, plan_of("R46", "R50"), NS(auto=["duchies=l"]), False)
    assert "resources: minor (the default; no terminal, --no-ask or --dry-run); answers keep, minor, replace" in auto[0]
    assert auto[1].startswith("question  : duchies: leave (--auto); answers fix, leave; --auto duchies=f|l")
    asking = said_by(monkeypatch, plan_of("R46", "R50"), NS(auto=None), True)
    assert "resources: asked for each province (a<letter> answers the rest)" in asking[0]
    assert "duchies: asked at the prompt" in asking[1]


# ---- the answers file
def answers(tmp_path, text: str):
    f = tmp_path / "answers.txt"
    f.write_text(text, encoding="utf-8")
    return f


def test_a_file_answers_one_question_per_line(tmp_path):
    f = answers(tmp_path, "# my campaign's answers\n\nresources = keep\nduchies=l   # leave them\nlost_land=s\n")
    got, where = CH.read_auto([f"@{f}"])
    assert got == {"resources": "k", "duchies": "l", "lost_land": "s"}
    assert set(where.values()) == {f"@{f}"}
    assert CH.parse_auto([f"@{f}"]) == got


def test_the_command_line_wins_wherever_it_stands(tmp_path):
    f = answers(tmp_path, "resources=keep\nduchies=leave\n")
    for specs in (["resources=r", f"@{f}"], [f"@{f}", "resources=r"], [f"resources=r,@{f}"]):
        got, where = CH.read_auto(specs)
        assert got == {"resources": "r", "duchies": "l"}, specs
        assert where == {"resources": "--auto", "duchies": f"@{f}"}, specs


def test_all_in_a_file_is_the_same_word_as_on_the_command_line(tmp_path):
    f = answers(tmp_path, "all=newgame\nresources=m\n")
    got, _ = CH.read_auto([f"@{f}"])
    assert got == {"resources": "m", "duchies": "l", "lost_land": "s", "lost_buildings": "s"}


@pytest.mark.parametrize("text, says", [
    ("resources=keep\npastures=k\n", "line 2: pastures: no such question; the questions are: duchies"),
    ("duchies=maybe\n", "line 1: duchies=maybe: the answers are f (fix), l (leave)"),
    ("resources\n", "line 1: 'resources': write name=answer"),
    ("@other.txt\n", "line 1: a file of answers cannot name another file"),
])
def test_a_wrong_line_names_the_file_and_the_line(tmp_path, text, says):
    f = answers(tmp_path, text)
    with pytest.raises(CH.AutoError) as exc:
        CH.read_auto([f"@{f}"])
    assert says in str(exc.value) and "answers.txt" in str(exc.value)


def test_a_file_that_is_not_there_is_refused(tmp_path):
    with pytest.raises(CH.AutoError, match="no such file"):
        CH.read_auto([f"@{tmp_path / 'nope.txt'}"])


def test_a_wrong_file_stops_update_before_the_plan(tmp_path, monkeypatch):
    """The refusal must not depend on the plan: make_plan raises if it is reached at all."""
    def reached(*a, **k):
        raise AssertionError("the plan was made before the answers were read")
    monkeypatch.setattr(cli, "make_plan", reached)
    f = answers(tmp_path, "pastures=k\n")
    with pytest.raises(CH.AutoError, match="pastures"):
        cli.cmd_update(NS(in_place=False, output=None, ask=False, dry_run=True, auto=[f"@{f}"], save="x.ck3"))


def test_the_plan_says_which_file_answered(tmp_path, monkeypatch):
    f = answers(tmp_path, "lost_buildings=strict\n")
    said = said_by(monkeypatch, plan_of("R41"), NS(auto=[f"@{f}"]), False)
    assert said[0].startswith(f"question  : lost_buildings: strict (--auto @{f}); answers strict, grow")


# ---- the report
def test_the_report_says_where_each_automatic_answer_came_from(tmp_path):
    f = answers(tmp_path, "duchies=leave\n")
    got, where = CH.read_auto(["resources=k", f"@{f}"])
    a = CH.Asker(auto=got, sources=where)
    a.ask("resources", "province 1")
    a.ask("duchies", "3 counties")
    a.ask("lost_land", "2 titles")
    assert a.rows() == [
        {"question": "resources", "item": "province 1", "answer": "k", "how": "auto", "source": "--auto"},
        {"question": "duchies", "item": "3 counties", "answer": "l", "how": "auto", "source": f"@{f}"},
        {"question": "lost_land", "item": "2 titles", "answer": "a", "how": "default"},
    ]


def test_an_asker_made_the_old_way_still_reports(tmp_path):                     # a guard for the rules' `Asker()`
    a = CH.Asker(auto={"resources": "r"})
    a.ask("resources", "p")
    assert a.record == [("resources", "p", "r", "auto")]


def test_the_sample_file_in_the_docs_is_valid():
    from pathlib import Path
    sample = Path(__file__).resolve().parents[1] / "docs" / "examples" / "answers.txt"
    got, _ = CH.read_auto([f"@{sample}"])
    assert set(got) == set(CH.KINDS)                        # the sample answers every question
