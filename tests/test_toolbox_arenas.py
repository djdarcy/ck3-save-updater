"""The toolbox's ``arenas``: an update's output against the settlement rule, arena by arena.

The known answer on real saves (2026-11-28, the outputs in private/data/identity/out/tree at 0.6.152+): the route 432
arenas, 345 agree, won 84, b 1, c 1, refusal 1; the 1.20 path 230, 202 agree, won 18, a 5, one 4, refusal 1, equal to
tests/one-offs/thinking/settlement-poc/arena_consumer_count.py on the same files. These tests hold the comparison's
rules with the rule stubbed, so each case is exact.
"""
from __future__ import annotations

import pytest

from ck3_save_migrator import settlement as S
from ck3_save_migrator.toolbox import arenas as T


def arena(aid, cap="b_cap", people=(1, 2)):
    parts = (S.Part(cap, 1, 1, required=True), S.Part("b_other", 2, 1)) if cap else (S.Part("b_other", 2, 1),)
    return S.Arena(aid, 2, parts, {p: None for p in people})


@pytest.fixture
def rule(monkeypatch):
    table = {}
    monkeypatch.setattr(T.S, "settle", lambda a: table[a.id])
    return table


def test_agreement_needs_the_county_and_the_capital(rule):
    rule.update({"c_ok": S.Allocation("c_ok", holder=1, step="won"),
                 "c_unheld_cap": S.Allocation("c_unheld_cap", holder=1, step="won"),
                 "c_wrong_count": S.Allocation("c_wrong_count", holder=1, step="won"),
                 "c_wrong_cap": S.Allocation("c_wrong_cap", holder=1, step="b"),
                 "c_none": S.Allocation("c_none", holder=None, step="one"),
                 "c_refused": S.Allocation("c_refused", holder=None, step=None)})
    out = {"c_ok": (1, 1), "b_cap": (2, 1), "c_unheld_cap": (3, 1), "c_wrong_count": (4, 2), "c_wrong_cap": (5, 1)}
    # c_unheld_cap's capital is the same b_cap key; make a separate arena whose capital is unheld
    arenas = [arena("c_ok"), arena("c_unheld_cap", cap="b_empty"), arena("c_wrong_count"),
              arena("c_wrong_cap", cap="b_held_by_2"), arena("c_none"), arena("c_refused")]
    out["b_held_by_2"] = (6, 2)
    n, rows = T.compare(arenas, out)
    assert n == {"output agrees": 2, "differs, step won": 1, "differs, step b": 1,
                 "no allocation (one)": 1, "no allocation (refusal)": 1}
    assert [(r[0].id, r[2], r[3], r[4]) for r in rows] == [("c_wrong_count", 2, "b_cap", 1),
                                                           ("c_wrong_cap", 1, "b_held_by_2", 2)]


def test_parts_asks_every_part_the_rule_moves(rule):
    rule["c_x"] = S.Allocation("c_x", holder=1, step="a", parts={"b_cap": 1, "b_other": 1, "b_free": None})
    out = {"c_x": (1, 1), "b_cap": (2, 1), "b_other": (3, 2)}
    assert T.compare([arena("c_x")], out)[0] == {"output agrees": 1}             # county and capital agree
    n, rows = T.compare([arena("c_x")], out, parts=True)
    assert n == {"differs, step a": 1} and rows[0][0].id == "c_x"                 # b_other is held by 2, not 1
    out["b_other"] = (3, 1)
    out["b_free"] = (4, 5)                                                         # held by someone the rule ignores
    assert T.compare([arena("c_x")], out, parts=True)[0] == {"output agrees": 1}  # a part the rule leaves (None) is free


def test_an_arena_without_a_required_part_is_judged_by_its_county(rule):
    rule["c_y"] = S.Allocation("c_y", holder=7, step="won")
    assert T.compare([arena("c_y", cap=None)], {"c_y": (1, 7)})[0] == {"output agrees": 1}


def test_the_realm_split_says_who_has_it_instead(rule, monkeypatch):
    rule.update({"c_ref": S.Allocation("c_ref", holder=1, step="won"),
                 "c_camp": S.Allocation("c_camp", holder=9, step="a"),
                 "c_nobody": S.Allocation("c_nobody", holder=1, step="won")})
    out = {"c_ref": (1, 50), "c_camp": (2, 2), "b_cap": (3, None)}
    n, rows = T.compare([arena("c_ref"), arena("c_camp"), arena("c_nobody")], out)
    monkeypatch.setattr(T.A, "_titles", lambda g: {})
    monkeypatch.setattr(T.A, "_people", lambda g, k: ({}, {}, {1: 100}, set()))     # 1 is under the player (100)
    split = T.realm_split(rows, b"", player=100)
    assert split == {"won: the output has a reference character; the rule's holder in the player's realm": 1,
                     "a: the output has a campaign person; the rule's holder outside the player's realm": 1,
                     "won: the output has nobody; the rule's holder in the player's realm": 1}


def test_the_command_refuses_a_missing_game_folder(tmp_path, capsys, monkeypatch):
    assert T.main([str(tmp_path / "a.ck3"), str(tmp_path / "b.ck3"), "--old-version", "1.8.1",
                   "--game-dir", str(tmp_path)]) == 2                              # not a game folder: refused
    assert "arenas:" in capsys.readouterr().err
    monkeypatch.setattr(T, "game_dir", lambda explicit: None)                      # no install found at all
    assert T.main([str(tmp_path / "a.ck3"), str(tmp_path / "b.ck3"), "--old-version", "1.8.1"]) == 2
    assert "no game folder" in capsys.readouterr().err
