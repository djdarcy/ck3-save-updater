"""``holders --dejure``: titles whose de jure liege differs between two saves, read by the grammar.

The one-off it replaces (thinking/dejure_diff.py) read keys with ``[a-z_0-9]+``: on the fresh 1.21 game and the
campaign's re-save (2026-11-27) it lost 309 counties whose keys hold capitals (``c_BAL_anbyeon``), read
``d_tao-klarjeti`` as ``d_tao``, and reported one difference (``c_ak``) that was a cut-short key. The tool's 6
differences are the one-off's 7 without it. These tests hold the key shapes it got wrong, both title layouts, and the
grouping.
"""
from __future__ import annotations

from ck3_save_migrator.toolbox import holders as H
from ck3_save_migrator.toolbox.holdings import Holdings, dejure_lieges

G120 = b"""landed_titles={
\tlanded_titles={
1={
\tkey=d_tao-klarjeti
}
2={
\tkey=c_tao
\tde_jure_liege=1
}
3={
\tkey=c_BAL_anbyeon
\tde_jure_liege=4
\thistory={
\t\tkey=c_not_this_one
\t\tde_jure_liege=1
\t}
}
4={
\tkey=d_BAL_x
}
\t}
}
"""
G121 = b"""landed_titles={
\tlanded_titles={
\t\t11={
\t\t\ttype=duchy\tkey="d_tao-klarjeti"
\t\t}
\t\t12={
\t\t\ttype=county\tkey=c_tao
\t\t\tde_jure_liege=11
\t\t}
\t\t13={
\t\t\ttype=county\tkey=c_BAL_anbyeon
\t\t\tde_jure_liege=11
\t\t}
\t\t14={
\t\t\ttype=duchy\tkey=d_BAL_x
\t\t}
\t}
}
"""


def test_keys_with_capitals_hyphens_and_quotes_are_read_whole_in_both_layouts():
    old, new = dejure_lieges(G120), dejure_lieges(G121)
    assert old == {"d_tao-klarjeti": "", "c_tao": "d_tao-klarjeti", "c_BAL_anbyeon": "d_BAL_x", "d_BAL_x": ""}
    assert new == {"d_tao-klarjeti": "", "c_tao": "d_tao-klarjeti", "c_BAL_anbyeon": "d_tao-klarjeti", "d_BAL_x": ""}
    assert "c_not_this_one" not in old                    # a key one level down is not the title's own


def test_the_titles_that_moved_are_grouped_by_their_new_liege():
    a, b = Holdings("old", dejure=dejure_lieges(G120)), Holdings("new", dejure=dejure_lieges(G121))
    n, groups = H.dejure_changes(a, b, "c")
    assert n == 2 and groups == {"d_tao-klarjeti": [("c_BAL_anbyeon", "d_BAL_x")]}
    assert H.dejure_changes(a, b, "d") == (2, {})          # the duchies have no liege on either side
    assert H.dejure_changes(a, a, "c") == (2, {})


def test_the_command_marks_a_liege_the_first_save_lacks(monkeypatch, capsys, tmp_path):
    a = Holdings("old", dejure={"c_x": "d_old", "d_old": ""})
    b = Holdings("new", dejure={"c_x": "d_new", "d_old": "", "d_new": ""})
    readings = iter([a, b])
    monkeypatch.setattr(H, "load", lambda label, path, fresh=False: next(readings))
    for f in ("a.ck3", "b.ck3"):
        (tmp_path / f).write_bytes(b"x")
    assert H.main([str(tmp_path / "a.ck3"), str(tmp_path / "b.ck3"), "--dejure"]) == 0
    out = capsys.readouterr().out
    assert "1 in both; 1 differ, under 1 liege(s)" in out
    line = next(ln for ln in out.splitlines() if ln.strip().startswith("d_new"))
    assert "absent in old" in line and "c_x (was d_old)" in line
