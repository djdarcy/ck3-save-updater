"""``record --kind``: every entry of a database joined across saves, and per field how many differ.

The case that made it: the culture comparison one-off (thinking/culture_three_way.py) read entries with a fixed
indentation, and on 2026-11-27 it missed the 66 cultures our output writes at column 0 and, in the game's save, read
one entry's window 194,946 bytes long, into other cultures (the tooling goal's slice 4 note). These tests hold the
readings that one-off got wrong, and the join's own rules.
"""
from __future__ import annotations

from ck3_save_migrator.toolbox import record as R
from tests.test_savefile import build_ck3

OLD = b"""culture_manager={
\tcultures={
\t\t1={
\t\t\tculture_template=french
\t\t\tname="French"
\t\t\tethos=ethos_courtly
\t\t\thead=10
\t\t}
\t\t2={
\t\t\tname="Anglo-Irish"
\t\t\tethos=ethos_stoic
\t\t}
\t\t3={
\t\t\tculture_template=dup
\t\t}
\t\t4={
\t\t\tculture_template=dup
\t\t}
\t}
}
"""
# renumbered, one culture at column 0 (as our carry writes), a quoting change, an ethos change, a new culture
NEW = b"""culture_manager={
\tcultures={
\t\t7={
\t\t\tculture_template="french"
\t\t\tname="French"
\t\t\tethos=ethos_courtly
\t\t\thead=10
\t\t\tlanguage=language_french
\t\t}
8={
\tname="Anglo-Irish"
\tethos=ethos_bellicose
}
\t\t9={
\t\t\tculture_template=breton
\t\t\tname="Breton"
\t\t}
\t}
}
"""
JOIN = ["culture_template", "name"]


def test_entries_are_joined_by_the_first_field_they_carry_whatever_their_indentation_or_id():
    old, read, _, twice = R.kind_rows(OLD, "culture_manager/cultures", JOIN, {})
    new, read_new, _, _ = R.kind_rows(NEW, "culture_manager/cultures", JOIN, {})
    assert (read, read_new) == (4, 3)                                 # the column-0 entry is read
    assert set(old) == {"french", "name:Anglo-Irish"} and twice == 1  # "dup" is held twice: counted, left out
    assert set(new) == {"french", "name:Anglo-Irish", "breton"}
    only_old, only_new, both, diffs = R.compare_kind(old, new, [])
    assert (only_old, only_new, both) == ([], ["breton"], ["french", "name:Anglo-Irish"])
    assert diffs == {"ethos": [("name:Anglo-Irish", "ethos_stoic", "ethos_bellicose")],     # quoting is no change
                     "language": [("french", R.ABSENT, "language_french")]}               # a field only the later has


def test_without_a_join_the_entry_key_joins_and_where_filters():
    old, _, _, _ = R.kind_rows(OLD, "culture_manager/cultures", [], {})
    assert set(old) == {"#1", "#2", "#3", "#4"}
    picked, read, left_out, _ = R.kind_rows(OLD, "culture_manager/cultures", JOIN, {"ethos": "ethos_stoic"})
    assert (set(picked), read, left_out) == ({"name:Anglo-Irish"}, 4, 3)
    assert R.kind_rows(OLD, "no/such", JOIN, {}) == ({}, 0, 0, 0)


def test_chosen_fields_narrow_the_comparison():
    old = R.kind_rows(OLD, "culture_manager/cultures", JOIN, {})[0]
    new = R.kind_rows(NEW, "culture_manager/cultures", JOIN, {})[0]
    assert R.compare_kind(old, new, ["head"])[3] == {}
    assert set(R.compare_kind(old, new, ["ethos"])[3]) == {"ethos"}


def test_the_command_reports_each_pair(tmp_path, capsys):
    a, b = tmp_path / "a.ck3", tmp_path / "b.ck3"
    a.write_bytes(build_ck3(body=OLD))
    b.write_bytes(build_ck3(body=NEW))
    assert R.main([f"old={a}", f"new={b}", "--kind", "culture_manager/cultures", "--join", "culture_template,name"]) == 0
    out = capsys.readouterr().out
    assert "4 entries; WARNING: 1 join key(s) held by more than one entry, left out" in out
    assert "== old -> new: 2 in both, 0 only in old, 1 only in new" in out
    assert "ethos: 1 of 2 differ" in out and "ethos_stoic -> ethos_bellicose" in out
    assert R.main([f"old={a}", "--kind", "culture_manager/cultures", "--where", "ethos"]) == 2
    assert "--where takes FIELD=VALUE" in capsys.readouterr().err
