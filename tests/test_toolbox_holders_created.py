"""``holders --created`` and ``--removed``: titles one save has and the other lacks, with their holders.

Known answer on real saves (2026-11-27): from the 1.8.1 original to the route's 1.20 output, 5,925 titles created and
119 removed, the same counts the grammar reader of ``holdings.dejure_lieges`` gives for the same two saves (two
readers that share nothing: land.Land's and the landed_titles grammar). These tests hold the rows' meaning.
"""
from __future__ import annotations

from ck3_save_migrator.toolbox import holders as H
from ck3_save_migrator.toolbox.holdings import Holdings

OLD = Holdings("old", names={"1": "Player", "2": "Duke", "3": "Gone"},
               titles={"k_a": "1", "d_old": "2", "c_lost": "3", "b_old": "", "c_kept": "2"},
               realm=["1", "2", "3"])
NEW = Holdings("new", names={"1": "Player", "2": "Duke", "4": "Outsider", "5": "Joiner"},
               titles={"k_a": "1", "c_kept": "2", "d_new": "2", "c_new": "4", "b_new": "", "x_mc_1": "4",
                       "k_new": "5"},
               realm=["1", "2", "5"])                       # Joiner is in the realm only in the later save


def test_created_and_removed_titles_carry_their_holders_and_the_realm():
    created, removed = H.title_set_changes(OLD, NEW, "bcdke")
    assert created == [["b_new", H.UNHELD, "-", "-"],
                       ["c_new", "Outsider (4)", "no", "-"],                 # held outside the realm
                       ["d_new", "Duke (2)", "yes", "d 1, c 1"],             # what he held in the first save
                       ["k_new", "Joiner (5)", "yes", "-"]]                  # the later save's realm decides
    assert removed == [["b_old", H.UNHELD, "-", "-"],
                       ["c_lost", "Gone (3)", "yes", "dead"],                # his holder is not among the living
                       ["d_old", "Duke (2)", "yes", "d 1, c 1"]]              # what he holds after
    assert "x_mc_1" not in {r[0] for r in created}                          # not a land tier: never listed


def test_tiers_filter_and_an_unchanged_pair_lists_nothing():
    created, removed = H.title_set_changes(OLD, NEW, "d")
    assert [r[0] for r in created] == ["d_new"] and [r[0] for r in removed] == ["d_old"]
    assert H.title_set_changes(OLD, OLD, "bcdke") == ([], [])


def test_the_command_counts_and_refuses_bad_tiers(monkeypatch, capsys, tmp_path):
    readings = iter([OLD, NEW])
    monkeypatch.setattr(H, "load", lambda label, path, fresh=False: next(readings))
    for f in ("a.ck3", "b.ck3"):
        (tmp_path / f).write_bytes(b"x")
    assert H.main([str(tmp_path / "a.ck3"), str(tmp_path / "b.ck3"), "--created", "--removed", "c"]) == 0
    out = capsys.readouterr().out
    assert "titles in new and not in old (tiers cdke): 3; 3 held, 2 of them inside the player's realm" in out
    assert "titles in old and not in new (tiers c): 1; 1 were held, 1 inside the player's realm" in out
    try:
        H.main([str(tmp_path / "a.ck3"), str(tmp_path / "b.ck3"), "--created", "cz"])
    except SystemExit as e:
        assert e.code == 2
    assert "takes tier letters" in capsys.readouterr().err
