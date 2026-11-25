"""E39 (2026-11-25): a removed county's lived state follows its land at the 1.21 step (the director's contract for the
unit, from djdarcy's direction of 07:21: "the development should mirror the original ... as they were originally the
same county").

- Every successor NEW to the save takes the removed county's levels (development, its progress, control, culture,
  faith, county_fertility), replacing the record the carry brought from the reference: one record per key.
- A successor the save keeps keeps its own record.
- The removed county's timed modifiers go to each new successor with their expiry; a task-tied one (a councillor's or
  a councillor spouse's) follows the old capital barony into whichever county holds it now, a kept county included
  (added beside its own, skipped if it already carries the key), and is dropped and named when that barony is gone.
- ``council_tasks`` is never copied (a task targets one county).
- Lint names a successor whose development or fertility is below its predecessor's."""

from __future__ import annotations

from ck3_save_migrator import lint as L
from ck3_save_migrator.rules import to_1_21 as R
from tests.test_translate import gamestate

OLD = (b"\n\t\t\tdevelopment=27\n\t\t\tdevelopment_progress=75.62386\n"
       b"\t\t\ttimed_modifier={\n\t\t\t\tmodifier=\"benevolent\"\n\t\t\t\texpiration_date=995.4.10\n\t\t\t}\n"
       b"\t\t\ttimed_modifier={\n\t\t\t\tmodifier=\"steward_mismanaged\"\n\t\t\t\texpiration_date=990.8.10\n\t\t\t}\n"
       b"\t\t\ttimed_modifier={\n\t\t\t\tmodifier=\"opinion_up\"\n\t\t\t\texpiration_date=991.1.1\n\t\t\t}\n"
       b"\t\t\tcouncil_tasks={ 83891154 }\n\t\t\tcounty_control=100\n\t\t\tculture=98\n\t\t\trite=152\n"
       b"\t\t\tcounty_fertility=30\n\t\t")
COUNTIES = ("county_manager={\n\tcounties={\n"
            "\t\tc_kept={\n\t\t\tdevelopment=5\n\t\t\tcounty_control=80\n\t\t\tculture=3\n\t\t\trite=4\n\t\t}\n"
            "c_a={\n\tdevelopment=8\n\tcounty_control=36\n}\n"       # the reference's, as the carry writes it
            "\t\tc_other={\n\t\t\tdevelopment=2\n\t\t}\n\t}\n}\n")
TIED = {"steward_mismanaged"}
KINDS = {"opinion_up": "flat", "benevolent": "-", "steward_mismanaged": "flat"}


def save() -> bytes:
    return gamestate(extra=COUNTIES)


def county(g: bytes, key: str) -> str:
    import re
    ms = list(re.finditer(r"\n\t*" + key + r"=\{", g.decode()))
    assert len(ms) == 1, f"{key}: {len(ms)} records"
    s = ms[0].end()
    depth, i = 1, s
    text = g.decode()
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return text[s:i - 1]


def removed(capital_in):
    return {"c_old": {"record": OLD, "new": ["c_a", "c_b"], "kept": ["c_kept"], "capital": "b_old",
                      "capital_in": capital_in}}


def test_each_new_successor_takes_the_removed_countys_levels_and_modifiers():
    g, lines = R.split_county_records(save(), removed("c_kept"), TIED, KINDS)
    for c in ("c_a", "c_b"):                           # c_a's carried record replaced; c_b's written
        rec = county(g, c)
        for f in ("development=27", "development_progress=75.62386", "county_control=100", "culture=98",
                  "rite=152", "county_fertility=30"):
            assert f in rec, (c, f)
        assert "benevolent" in rec and "opinion_up" in rec and "expiration_date=995.4.10" in rec
        assert "steward_mismanaged" not in rec        # task-tied: follows the capital, not the land
        assert "council_tasks" not in rec             # a task targets one county
    assert "county_control=36" not in g.decode()
    kept = county(g, "c_kept")                         # a kept county keeps its levels ...
    assert "development=5" in kept and "county_control=80" in kept and "development=27" not in kept
    assert "steward_mismanaged" in kept and "990.8.10" in kept     # ... and gains the task-tied modifier
    assert "benevolent" not in kept
    assert "development=2" in county(g, "c_other")     # untouched
    text = " ".join(lines)
    assert "c_old" in text and "c_a" in text and "c_b" in text and "c_kept keeps its own record" in text
    assert "opinion_up" in text and "2 counties" in text          # a flat modifier copied more than once, named


def test_a_task_tied_modifier_whose_capital_is_gone_is_dropped_and_named():
    g, lines = R.split_county_records(save(), removed(None), TIED, KINDS)
    assert "steward_mismanaged" not in g.decode()
    assert any("steward_mismanaged" in ln and "990.8.10" in ln and "dropped" in ln for ln in lines)


def test_a_task_tied_modifier_the_kept_county_already_carries_is_not_added_twice():
    g0 = save().replace(b"\t\t\tdevelopment=5\n",
                        b"\t\t\tdevelopment=5\n\t\t\ttimed_modifier={\n\t\t\t\tmodifier=\"steward_mismanaged\"\n"
                        b"\t\t\t\texpiration_date=989.1.1\n\t\t\t}\n", 1)
    g, lines = R.split_county_records(g0, removed("c_kept"), TIED, KINDS)
    assert county(g, "c_kept").count("steward_mismanaged") == 1 and "989.1.1" in county(g, "c_kept")
    assert any("steward_mismanaged" in ln and "already" in ln for ln in lines)


def test_lint_names_a_successor_below_its_predecessor():
    g = save()
    rep = L.LintReport()
    L.check_successor_levels(g, rep, {"c_a": ("c_old", {"development": "27", "county_fertility": "30"}),
                                      "c_other": ("c_x", {"development": "2"})})
    f = next(x for x in rep.findings if x.check.startswith("successor below"))
    assert f.count == 1 and "c_a" in f.examples[0] and "c_old" in f.examples[0]
    rep = L.LintReport()
    L.check_successor_levels(g, rep, None)             # a new game: not applicable
    assert not rep.findings
