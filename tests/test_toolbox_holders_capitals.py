"""``holders --capitals``: the counties that break the game's own capital invariant.

A game-written save flags exactly one barony of every held county (``capital_barony=yes``) and the count holds it.
Known answers (2026-11-27): a fresh 1.21 game 3,549 of 3,549, the 1.8.1 original 2,571 of 2,571, the numbers in
capital_flags.py's docstring, once the noble-family titles (``c_nf_*``: keyed like counties, no baronies) are left out.
These tests hold the three faults, that exclusion, and the flag read by the grammar in both title layouts.
"""
from __future__ import annotations

from ck3_save_migrator.toolbox import holders as H
from ck3_save_migrator.toolbox.holdings import Holdings, title_facts

G121 = b"""landed_titles={
\tlanded_titles={
\t\t1={
\t\t\ttype=county\tkey=c_a
\t\t}
\t\t2={
\t\t\ttype=barony\tkey=b_a1
\t\t\tde_jure_liege=1\tcapital_barony=yes
\t\t}
\t\t3={
\t\t\ttype=barony\tkey="b_a2"
\t\t\tde_jure_liege=1
\t\t\thistory={
\t\t\t\tcapital_barony=yes
\t\t\t}
\t\t}
\t}
}
"""


def test_the_flag_is_read_from_the_title_itself_in_the_one_line_layout():
    dejure, flagged = title_facts(G121)
    assert flagged == ["b_a1"]                              # b_a2's flag is one level down: not its own
    assert dejure == {"c_a": "", "b_a1": "c_a", "b_a2": "c_a"}


def held(titles, flags):
    dejure = {k: ("c_" + k[2:-1] if k.startswith("b_") else "") for k in titles}
    return Holdings("s", names={"1": "Count", "2": "Other"}, titles=titles, dejure=dejure, capital_flags=flags)


def test_each_fault_is_found_and_a_sound_county_is_quiet():
    h = held({"c_a": "1", "b_a1": "1", "b_a2": "1",         # sound
              "c_b": "1", "b_b1": "1",                      # no flag
              "c_c": "1", "b_c1": "1", "b_c2": "1",         # two flags
              "c_d": "1", "b_d1": "",                       # flagged capital unheld
              "c_e": "1", "b_e1": "2",                      # flagged capital held by another
              "c_f": "", "b_f1": "",                        # an unheld county: not judged
              "c_nf_house": "1"},                           # a noble family's title: no baronies, not judged
             ["b_a1", "b_c1", "b_c2", "b_d1", "b_e1"])
    n, faults = H.capital_faults(h)
    assert n == 5
    assert faults == {"no capital flag": ["c_b"],
                      "two or more flags": ["c_c: b_c1, b_c2"],
                      "capital held by another": ["c_e: b_e1 held by Other (2), the count is Count (1)"],
                      H.UNHELD: ["c_d: b_d1 held by nobody, the count is Count (1)"]}


def test_an_unheld_capital_is_split_by_whether_its_province_has_a_holding():
    """The director's ruling (b), 2026-11-28 (E53): no holding yet is left to the game, which builds one and gives it
    to the count at load; an unheld barony with a holding is a real fault (none in a game-written save)."""
    h = held({"c_d": "1", "b_d1": "", "c_g": "1", "b_g1": "", "c_e": "1", "b_e1": "2"}, ["b_d1", "b_g1", "b_e1"])
    h.with_holding = ["7"]                                   # b_g1's province has a holding; b_d1's has none
    n, faults = H.capital_faults(h, {"b_d1": 5, "b_g1": 7, "b_e1": 9})
    assert faults[H.NO_HOLDING_YET] == ["c_d: b_d1 held by nobody, the count is Count (1)"]
    assert faults[H.UNHELD_WITH_HOLDING] == ["c_g: b_g1 held by nobody, the count is Count (1)"]
    assert faults["capital held by another"] == ["c_e: b_e1 held by Other (2), the count is Count (1)"]
    assert H.UNHELD not in faults


def test_the_provinces_with_a_holding_are_read_by_r56s_test():
    from ck3_save_migrator.toolbox.holdings import provinces_with_holding
    g = (b"provinces={\n\t5={\n\t\tholding={\n\t\t}\n\t}\n\t7={\n\t\tholding={\n\t\t\ttype=\"castle_holding\"\n\t\t}\n"
         b"\t}\n\t8={\n\t\tfort_level=1\n\t}\n}\n")
    assert provinces_with_holding(g) == ["7"]
    assert provinces_with_holding(b"living={\n}\n") == []


def test_the_command_prints_each_save_with_its_faults(monkeypatch, capsys, tmp_path):
    sound = held({"c_a": "1", "b_a1": "1"}, ["b_a1"])
    broken = held({"c_a": "1", "b_a1": ""}, ["b_a1"])
    readings = iter([sound, broken])
    monkeypatch.setattr(H, "load", lambda label, path, fresh=False: next(readings))
    import ck3_save_migrator.toolbox.arenas as A
    monkeypatch.setattr(A, "game_dir", lambda explicit: None)      # no game folder: the unsplit kind, said so
    for f in ("a.ck3", "b.ck3"):
        (tmp_path / f).write_bytes(b"x")
    assert H.main([str(tmp_path / "a.ck3"), str(tmp_path / "b.ck3"), "--capitals"]) == 0
    out = capsys.readouterr().out
    assert "no game folder found: unheld capitals are not split" in out
    assert "s: 1 held counties; 1 with one capital flag held by the count\n" in out
    assert "s: 1 held counties; 0 with one capital flag held by the count; capital unheld: 1" in out
    assert "    capital unheld: c_a: b_a1 held by nobody" in out


def test_the_command_splits_with_the_game_folders_map(monkeypatch, capsys, tmp_path):
    broken = held({"c_a": "1", "b_a1": ""}, ["b_a1"])
    monkeypatch.setattr(H, "load", lambda label, path, fresh=False: broken)
    import ck3_save_migrator.mapdata as M
    import ck3_save_migrator.toolbox.arenas as A
    monkeypatch.setattr(A, "game_dir", lambda explicit: tmp_path)
    monkeypatch.setattr(M, "barony_provinces", lambda gd: {"b_a1": 3})
    (tmp_path / "a.ck3").write_bytes(b"x")
    assert H.main([str(tmp_path / "a.ck3"), "--capitals"]) == 0
    assert "    capital unheld, no holding yet: c_a: b_a1 held by nobody" in capsys.readouterr().out
