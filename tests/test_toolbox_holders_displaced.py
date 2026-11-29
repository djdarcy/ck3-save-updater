"""``holders --displaced``: where the old holders of the counties that changed hands went, and their vassals' lieges.

The known answer on real saves (2026-11-29): the lead's route outputs before 0.6.163 and before 0.6.167, 83 counties
changed hands: 73 old holders at a good court, 9 still landed, 1 at a bad court (c_chiny's Siegfried at the court of
Julienne, who lost a county herself); the displaced rulers' vassals, 15 under a landed liege and 1 under lieges who
hold nothing. Equal to settlement-poc/check_won_courts.py, the one-off it replaces, on that pair and on 0.6.163
against 0.6.169. Since the lead's ruling the same day (a court is bad only when its host holds nothing), the same
pair reads 74 at a good court and 0 bad (the change's own known answer). These tests hold every fate and every
vassal outcome on readings built by hand.
"""
from __future__ import annotations

from ck3_save_migrator.toolbox import holders as H
from ck3_save_migrator.toolbox import holdings as HD
from ck3_save_migrator.toolbox.holdings import Holdings

NAMES = {str(i): f"P{i}" for i in range(1, 12)}
# P1 gains every county and is never displaced. P2 loses two counties and keeps a barony; P3 goes to P1's court;
# P4 dies; P5 goes to P4's court (P4 is dead); P7 goes to no court; P8 dies. c_was_unheld had no holder before.
BEFORE = Holdings("before", names=NAMES,
                  titles={"c_landed": "2", "c_extra": "2", "b_x": "2", "c_good": "3", "c_dead_host": "4",
                          "c_landless_host": "5", "c_nocourt": "7", "c_died": "8", "c_same": "1",
                          "c_was_unheld": "", "d_d": "1"},
                  lieges={"9": ["3"], "10": ["7"], "11": ["7"], "1": ["2"]})
AFTER = Holdings("after", names={k: v for k, v in NAMES.items() if k not in ("4", "8", "11")},
                 titles={"c_landed": "1", "c_extra": "1", "b_x": "2", "c_good": "1", "c_dead_host": "1",
                         "c_landless_host": "1", "c_nocourt": "1", "c_died": "1", "c_same": "1",
                         "c_was_unheld": "1", "d_d": "1"},
                 lieges={"9": ["1"], "10": ["5"]},
                 employers={"3": "1", "5": "4", "2": "1"})


def fates_of():
    fates, rows, vassals = H.displaced(BEFORE, AFTER)
    return fates, {r[0]: (r[3], r[4]) for r in rows}, vassals


def test_every_fate_is_named_and_counted():
    fates, by, _ = fates_of()
    assert by["c_landed"] == by["c_extra"] == ("still landed", "b 1")    # P2 lost two counties, keeps a barony
    assert by["c_good"] == (H.GOOD_COURT, "P1 (1)")
    assert by["c_died"][0] == by["c_dead_host"][0] == "not among the living"
    assert by["c_nocourt"][0] == H.NO_COURT
    assert by["c_landless_host"] == (H.BAD_COURT, "4: dead")             # P5's host P4 is dead
    assert "c_same" not in by and "c_was_unheld" not in by and "d_d" not in by and "b_x" not in by
    assert fates == {"still landed": 2, H.GOOD_COURT: 1, "not among the living": 2, H.BAD_COURT: 1, H.NO_COURT: 1}


def test_a_landless_host_is_a_bad_court_and_a_host_who_lost_one_county_is_not():
    after = Holdings("after", names={"1": "A", "2": "B", "3": "C"}, titles={"c_a": "1", "c_b": "1"},
                     employers={"2": "3", "3": "1"})
    before = Holdings("before", names={"1": "A", "2": "B", "3": "C"}, titles={"c_a": "2", "c_b": "3"})
    _, rows, _ = H.displaced(before, after)
    by = {r[0]: (r[3], r[4]) for r in rows}
    assert by["c_a"] == (H.BAD_COURT, "C (3): landless")          # C holds nothing after
    after.titles["b_c"] = "3"                                    # C lost c_b and keeps a barony: a court
    _, rows, _ = H.displaced(before, after)
    assert {r[0]: (r[3], r[4]) for r in rows}["c_a"] == (H.GOOD_COURT, "C (3)")


def test_the_displaced_rulers_vassals():
    _, _, vassals = fates_of()
    # P9 under P3 (displaced): now under P1, landed. P10 under P7: now under P5, who holds nothing.
    # P11 under P7: not living. P1 under P2: P1 has no contract after.
    assert vassals == {"under a landed liege": 1, "under lieges who hold nothing": 1, "vassal not living": 1,
                       "under no contract": 1}


def test_employers_are_read_from_the_living_court_data():
    g = (b"living={\n1={\n\tfirst_name=\"A\"\n\tcourt_data={\n\t\temployer=7\n\t}\n}\n"
         b"2={\n\tfirst_name=\"B\"\n}\n}\n")
    assert HD.employers(g) == {"1": "7"}
    assert HD.employers(b"dead={\n}\n") == {}


def test_the_command_prints_the_totals_and_the_rows_to_look_at(monkeypatch, capsys, tmp_path):
    readings = iter([BEFORE, AFTER])
    monkeypatch.setattr(H, "load", lambda label, path, fresh=False: next(readings))
    for n in ("a", "b"):
        (tmp_path / f"{n}.ck3").write_bytes(b"x")
    assert H.main([str(tmp_path / "a.ck3"), str(tmp_path / "b.ck3"), "--displaced"]) == 0
    out = capsys.readouterr().out
    assert "counties that changed hands, before to after: 7" in out and "at a good court 1" in out
    assert "c_nocourt" in out and "c_good " not in out           # well placed: not listed without --list
    monkeypatch.setattr(H, "load", lambda label, path, fresh=False: Holdings(label, str(path)))
    assert H.main([str(tmp_path / "a.ck3"), "--displaced"]) == 2
