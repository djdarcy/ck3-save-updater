"""The toolbox's ``logs``: a log folded into families, two logs compared, and a listing script's objects read.

Known answer on real logs (tests/one-offs/thinking/logs_known_answer.py): on three pairs of kept error.logs the
families, and the new / gone / changed lists, equal errorlog_families.py's. These tests hold the folding's rules, the
comparison's threshold, and the two scope forms the listing one-offs met (E10's first parse missed the second).
"""
from __future__ import annotations

from collections import Counter

from ck3_save_migrator.toolbox import logs as L

LOG_A = """[20:19:01][pdx_entity.cpp:123]: Unexpected token: owner_influence, near line: 4
[20:19:01][pdx_entity.cpp:123]: Unexpected token: ready, near line: 90
[20:19:02][jomini_script.cpp:9]: Failed to read key reference 'c_x' in 'landed_titles'
  a continuation line, not counted
[20:19:03][x.cpp:1]: Gone soon 0x1F
"""
LOG_B = """[20:19:01][pdx_entity.cpp:777]: Unexpected token: owner_influence, near line: 5
[20:19:02][jomini_script.cpp:9]: Failed to read key reference 'c_y' in 'landed_titles'
[20:19:02][jomini_script.cpp:9]: Failed to read key reference 'c_z' in 'landed_titles'
[20:19:02][jomini_script.cpp:9]: Failed to read key reference 'c_w' in 'landed_titles'
[20:19:02][jomini_script.cpp:9]: Failed to read key reference 'c_v' in 'landed_titles'
[20:19:04][y.cpp:2]: Brand new
[20:30:00][y.cpp:2]: After play began
"""


def test_a_family_drops_what_varies_and_keeps_where_it_varies():
    assert L.fold("[20:19:01][pdx_entity.cpp:123]: Unexpected token: ready, near line: 90") == \
        "[src]: Unexpected token: W, near line: N"
    assert L.fold("[20:19:02][a.cpp:9]: Failed to read key reference 'c_x' in 'landed_titles'") == \
        "[src]: Failed to read key reference 'X' in 'X'"
    assert L.fold("[20:19:03][x.cpp:1]: Gone soon 0x1F") == "[src]: Gone soon N"
    assert L.fold("  a continuation line") is None
    assert len(L.fold("[20:19:03]" + "x" * 400)) == L.WIDTH


def test_two_logs_compare_by_family_with_the_threshold(tmp_path):
    a, b = tmp_path / "a.log", tmp_path / "b.log"
    a.write_text(LOG_A, encoding="utf-8")
    b.write_text(LOG_B, encoding="utf-8")
    fa, fb = L.families(a), L.families(b)
    assert fa["[src]: Unexpected token: W, near line: N"] == 2 and sum(fa.values()) == 4
    new, gone, changed = L.compare(fa, fb)
    assert new == [("[src]: After play began", 1), ("[src]: Brand new", 1)]
    assert gone == [("[src]: Gone soon N", 1)]
    assert changed == [("[src]: Failed to read key reference 'X' in 'X'", 1, 4)]   # +3: past "more than 2"
    assert "[src]: Unexpected token: W, near line: N" not in {k for k, *_ in changed}   # 2 -> 1: not more than 2
    upto = L.families(b, until="20:19:59")
    assert "[src]: After play began" not in upto and upto["[src]: Brand new"] == 1


def test_a_small_relative_change_on_a_large_family_is_not_counted():
    a, b = Counter({"f": 1000}), Counter({"f": 1040})
    assert L.compare(a, b)[2] == []                       # 4% of 1000
    assert L.compare(a, Counter({"f": 1060}))[2] == [("f", 1000, 1060)]


def test_a_listing_is_read_in_both_scope_forms_and_its_end_is_seen(tmp_path):
    log = tmp_path / "debug.log"
    log.write_text(
        "[1][x.cpp:1]: line: 19: E10 CHAR\n"
        "Bhima Silara of  (Internal ID 68823) weak (Character - 68823)!\n"
        "[1][x.cpp:1]: line: 19: E10 CHAR\n"
        "Someone (Internal ID: 110857 - Historical ID 217207) weak (Character - 110857)!\n"
        "[1][x.cpp:1]: line: 25: E10 COUNTY\n"
        "Zhang Family (Internal ID: 21042 - Internal Key: x_c_nf_1394) weak (Landed_title - 21042)!\n"
        "[1][x.cpp:1]: line: 19: E10 CHAR\n"
        "no scope on this line\n"
        "[1][x.cpp:1]: E18 VASSAL\n"                         # another tag: not this listing's
        "x weak (Character - 5)\n", encoding="utf-8")
    found, ended = L.listing(log, "E10")
    assert found == {"CHAR": [{"type": "Character", "id": "68823"}, {"type": "Character", "id": "110857"},
                              {"type": "?", "id": "?"}],
                     "COUNTY": [{"type": "Landed_title", "id": "21042", "key": "x_c_nf_1394"}]}
    assert ended is False
    log.write_text(log.read_text(encoding="utf-8") + "[1][x.cpp:1]: E10 END\n", encoding="utf-8")
    again, ended = L.listing(log, "E10")
    assert ended is True and again == found               # the end marker is not an object, nor a kind


def test_the_command_compares_two_logs_and_refuses_a_missing_one(tmp_path, capsys):
    a, b = tmp_path / "a.log", tmp_path / "b.log"
    a.write_text(LOG_A, encoding="utf-8")
    b.write_text(LOG_B, encoding="utf-8")
    assert L.main([str(a), str(b), "--grep", "key reference"]) == 0
    out = capsys.readouterr().out
    assert "new in the second (0)" in out and "1 -> 4" in out
    assert L.main([str(a), str(tmp_path / "none.log")]) == 2
    assert "no such file" in capsys.readouterr().err
