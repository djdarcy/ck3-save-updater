"""The claim ledger, observing only (the settlement design's build step 1, 2026-11-25): every planner and merge says
what it wants for a title, contract or person; a second, different claim on the same thing becomes one report row
naming both claimants and which one today's code lets win. It changes nothing that is written."""

from __future__ import annotations

from ck3_save_migrator.transplant import Claims, Report


def test_two_planners_claiming_one_title_give_one_row_naming_both():
    rep = Report()
    cl = Claims(rep.claim_conflicts)
    cl.claim("holder", "c_gaeta", 54099, "R54 kind (a)", "a removed title's successor")
    cl.claim("holder", "c_gaeta", 75607, "R50 carved (excluded)", "its capital's holder", wins="first")
    assert len(rep.claim_conflicts) == 1
    row = rep.claim_conflicts[0]
    assert row["what"] == "c_gaeta" and row["kind"] == "holder" and row["wins"] == "first"
    assert row["first"]["by"] == "R54 kind (a)" and row["first"]["value"] == 54099
    assert row["second"]["by"] == "R50 carved (excluded)" and row["second"]["value"] == 75607
    assert "claim_conflicts" in rep.as_dict() and rep.as_dict()["claim_conflicts"] == [row]


def test_agreeing_claims_and_repeats_are_not_rows():
    rep = Report()
    cl = Claims(rep.claim_conflicts)
    cl.claim("holder", "c_x", 1, "settle_plan")
    cl.claim("holder", "c_x", 1, "holdings_plan")             # the same value: no conflict
    cl.claim("contract liege", 7, 2, "settle_plan")
    cl.claim("contract liege", 7, 3, "attach_plan", wins="last")
    cl.claim("contract liege", 7, 3, "attach_plan", wins="last")   # the same conflict again: recorded once
    cl.claim("holder", "c_y", 5, "settle_plan")
    cl.claim("title liege", "c_y", 5, "attach_plan")         # another kind on the same title: no conflict
    assert [(r["kind"], r["what"]) for r in rep.claim_conflicts] == [("contract liege", 7)]
