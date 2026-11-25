"""The toolbox's ``holders``: who holds what across saves, by person, by title, and who changed rank.

Small saves from the land check's own world (tests/test_land.py). The reproduction of the three probes of
2026-11-24 on the real saves is the tool's acceptance run, in its note.
"""
from __future__ import annotations

import pytest

from ck3_save_migrator.toolbox import holders, holdings
from tests.fixtures.make_ck3 import DEFAULT_META, build_ck3
from tests.test_land import ruler, title, world


@pytest.fixture
def line(tmp_path):
    """before: baron 43 holds b_x under a contract with the player 40. after: 43 holds the county c_new instead
    and has no contract (the game's conversion promoted him and left him without a liege); 41 lost c_a to 99."""
    before = world(extra_titles=title(5, "b_x", "\tholder=43\n"), extra_living=ruler(43, 5), extra_pairs=((43, 40),))
    after = world(c_a_holder=99, extra_titles=title(6, "c_new", "\tholder=43\n"), extra_living=ruler(43, 6))
    a, b = tmp_path / "before.ck3", tmp_path / "after.ck3"
    a.write_bytes(build_ck3(meta=DEFAULT_META, body=before))
    b.write_bytes(build_ck3(meta=DEFAULT_META, body=after))
    return a, b


def rows(out: str) -> dict[str, list[str]]:
    return {ln[2:].split("  ")[0].strip(): [c.strip() for c in ln[2:].split("  ") if c.strip()][1:]
            for ln in out.splitlines() if ln[:2] in ("* ", "  ") and ln[2:].strip()}


def test_who_holds_these_titles_and_is_the_holder_in_the_realm(line, capsys):
    a, b = line
    assert holders.main([f"before={a}", f"after={b}", "--title", "c_a,c_cap,b_x,c_new,c_nowhere"]) == 0
    out = capsys.readouterr().out
    r = rows(out)
    assert r["c_a"] == ["P41 (41)", "[realm]", "P99 (99)"] and "* c_a" in out          # left the realm: marked
    assert r["c_cap"] == ["P40 (40)", "[realm]", "P40 (40)", "[realm]"] and "  c_cap" in out
    assert r["b_x"] == ["P43 (43)", "[realm]", "(no such title)"] and r["c_new"][0] == "(no such title)"
    assert r["c_nowhere"] == ["(no such title)", "(no such title)"]


def test_what_a_person_holds_his_liege_and_his_realm(line, capsys):
    a, b = line
    assert holders.main([str(a), str(b), "--who", "43", "--list"]) == 0
    r = rows(capsys.readouterr().out)
    assert r["titles held"] == ["1", "1"] and r["by tier"] == ["b 1", "c 1"]
    assert r["liege"] == ["P40 (40)", "none"] and r["in the player's realm"] == ["yes", "no"]
    assert r["b_x"] == ["held", "(no such title)"] and r["c_new"] == ["(no such title)", "held"]
    # by name, and a ruler with no contract whose primary title's liege title the player holds (the E15 shape)
    assert holders.main([str(a), "--who", "P42"]) == 0
    assert rows(capsys.readouterr().out)["liege"] == ["P40 (40) (by title, no contract)"]


def test_rank_changes_group_the_promoted_and_mark_a_lost_liege(line, capsys):
    a, b = line
    assert holders.main([f"before={a}", f"after={b}", "--rank-changes"]) == 0
    out = capsys.readouterr().out
    assert "1 character(s) whose highest title changed tier; 1 lost their liege" in out and "b -> c: 1" in out
    (who,) = [ln for ln in out.splitlines() if ln.startswith("* P43 (43)")]
    assert "b_x -> c_new" in who and "LOST LIEGE" in who and "yes -> no" in who
    # nobody else: 41 lost his only title (no land after: not a change of rank), 40 and 42 kept their tier
    assert "P41" not in out.split("rank changes")[1]


def test_a_save_is_read_once_and_remembered_until_it_changes(line, capsys, monkeypatch):
    a, _ = line
    first = holdings.load("x", a)
    again = holdings.load("y", a)
    assert not first.remembered and again.remembered and again.label == "y"
    assert (again.titles, again.lieges, again.realm, again.player) == (first.titles, first.lieges, first.realm, "40")
    reads = []
    monkeypatch.setattr(holdings, "read", lambda label, path: reads.append(path) or first)
    holdings.load("z", a)
    assert reads == []                                                  # remembered: the save is not opened
    a.write_bytes(build_ck3(meta=DEFAULT_META, body=world(c_a_holder=99)))
    holdings.load("z", a)
    assert reads == [a]                                                 # another file under the same name: read
    # --forget removes what was remembered, and only that
    other = holdings.folder() / "not-ours.txt"
    other.write_text("kept", encoding="utf-8")
    assert len(list(holdings.folder().glob("holdings-*.json"))) == 2
    assert holders.main(["--forget"]) == 0
    assert "removed 2 remembered save reading(s)" in capsys.readouterr().out
    assert [p.name for p in holdings.folder().iterdir()] == ["not-ours.txt"]
