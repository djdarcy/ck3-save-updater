"""The shared preference and the named decisions (the consolidate goal's X8): ``choices.PREFERENCE`` is the axis the
questions are read along, and ``policies.POLICIES`` names each decision that takes one side, with docs/policies.md
listing exactly those."""
from __future__ import annotations

from pathlib import Path

import pytest

from ck3_save_migrator import choices, policies

DOC = Path(__file__).resolve().parents[1] / "docs" / "policies.md"


def test_all_names_a_pole_of_the_one_preference_and_each_question_maps_it():
    assert {choices.PREFERENCE.plus, choices.PREFERENCE.minus} == {"mygame", "newgame"}
    assert choices.parse_auto(["all=mygame"]) == {k.name: k.mygame for k in choices.KINDS.values()}
    assert choices.parse_auto(["all=newgame"]) == {k.name: k.newgame for k in choices.KINDS.values()}
    assert choices.parse_auto(["all"]) == {k.name: k.default for k in choices.KINDS.values()}
    with pytest.raises(choices.AutoError, match="all=campaign: use all, all=mygame or all=newgame"):
        choices.parse_auto(["all=campaign"])


def test_every_named_decision_is_in_the_docs_table_and_nothing_else_is():
    rows = [ln for ln in DOC.read_text(encoding="utf-8").splitlines() if ln.startswith("| ") and "---" not in ln][1:]
    assert [r.split("|")[1].strip() for r in rows] == [p.name for p in policies.POLICIES]
    for p, r in zip(policies.POLICIES, rows):
        cells = [c.strip() for c in r.split("|")[1:-1]]
        assert cells[1] == p.rule and cells[2] == p.what, p.name
        side = {"mygame": "your campaign", "newgame": "the new game"}.get(p.takes, p.takes)
        assert cells[3] == side, p.name


def test_every_question_the_tool_can_ask_is_a_named_decision():
    asked = {p.chosen_by.split("=")[0].removeprefix("--auto ") for p in policies.POLICIES if p.chosen_by}
    assert asked == set(choices.KINDS)
