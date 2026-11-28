"""``holders --realm``: who left the player's realm and who joined it, and how each left.

The known answer on real saves (the route's output against the game's re-save: 1,687 -> 1,657, 30 left, all alive and
unlanded) matches thinking/e20_split_the_59.py, the one-off it replaces; that pair is in the goal's notes. These tests
hold the three ways out and the join, on readings built by hand.
"""
from __future__ import annotations

from ck3_save_migrator.toolbox import holders as H
from ck3_save_migrator.toolbox.holdings import Holdings

BEFORE = Holdings("before", player="1",
                  names={"1": "Player", "2": "Count", "3": "Baron", "4": "Dead", "5": "Steady"},
                  titles={"k_a": "1", "c_x": "2", "b_y": "3", "b_z": "4", "c_s": "5", "c_new": ""},
                  lieges={"2": ["1"], "3": ["2"], "4": ["1"], "5": ["1"]},
                  realm=["1", "2", "3", "4", "5"])
AFTER = Holdings("after", player="1",
                 names={"1": "Player", "2": "Count", "3": "Baron", "5": "Steady", "6": "Newcomer", "7": "King"},
                 titles={"k_a": "1", "c_x": "2", "b_y": "", "c_s": "5", "c_new": "6", "k_b": "7"},
                 lieges={"2": ["7"], "5": ["1"], "6": ["1"]},
                 realm=["1", "5", "6"])


def test_each_way_out_is_named_and_counted():
    kinds, left, joined = H.realm_changes(BEFORE, AFTER)
    assert kinds == {"alive, out, landed": 1, "alive, out, unlanded": 1, "gone from the living": 1,
                     "joined, landed": 1}
    by = {r[0]: r for r in left}
    assert by["Count (2)"][1:] == ["alive, out, landed", "c", "1", "King (7)"]        # follows another liege out
    assert by["Baron (3)"][1:] == ["alive, out, unlanded", "b", "1", "none"]          # lost his barony and his liege
    assert by["Dead (4)"][1:] == ["gone from the living", "b", "1", "-"]
    assert [r[:2] for r in joined] == [["Newcomer (6)", "landed"]]
    assert "Steady (5)" not in by                                                     # stayed: not listed


def test_a_realm_that_did_not_change_lists_nobody():
    assert H.realm_changes(BEFORE, BEFORE) == ({}, [], [])


def test_the_command_needs_two_saves(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(H, "load", lambda label, path, fresh=False: Holdings(label, str(path), realm=["1"]))
    (tmp_path / "a.ck3").write_bytes(b"x")
    assert H.main([str(tmp_path / "a.ck3"), "--realm"]) == 2
    assert "give two" in capsys.readouterr().err
    readings = iter([BEFORE, AFTER])
    monkeypatch.setattr(H, "load", lambda label, path, fresh=False: next(readings))
    (tmp_path / "b.ck3").write_bytes(b"x")
    assert H.main([str(tmp_path / "a.ck3"), str(tmp_path / "b.ck3"), "--realm"]) == 0
    out = capsys.readouterr().out
    assert "the player's realm, before to after: 5 -> 3; left 3, joined 1" in out
    assert "gone from the living: 1" in out and "Newcomer (6)" in out
