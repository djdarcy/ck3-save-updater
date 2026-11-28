"""The toolbox's ``databases``: entries per database across saves, and field shares for one database.

Small gamestates written here. The known answers on real saves (the tool's counts equal build_baseline's on four
saves, and ``living`` equals the gamestate reader's count) are in tests/one-offs/thinking/databases_known_answer.py.
"""
from __future__ import annotations

import json

from ck3_save_migrator.toolbox import databases as D
from tests.fixtures.make_ck3 import build_ck3

A = b"""living={
1={
\tfirst_name="A"
\tbirth=900.1.1
}
2={
\tfirst_name="B"
\tbirth=901.1.1
\tculture=7
}
}
faiths={
\tdatabase={
\t\t10={
\t\t\ttag="x"
\t\t}
\t}
}
schemes={
\tactive={
\t\t20={
\t\t\ttype=murder
\t\t}
\t}
}
"""
B = b"""living={
1={
\tfirst_name="A"
\tbirth=900.1.1
\tculture=7
}
2={
\tfirst_name="B"
\tbirth=901.1.1
\tculture=7
}
3={
\tfirst_name="C"
\tbirth=902.1.1
\tculture=7
}
4={
\tfirst_name="D"
\tbirth=903.1.1
\tculture=7
}
5={
\tfirst_name="E"
\tbirth=904.1.1
\tculture=7
}
}
faiths={
\tdatabase={
\t\t10={
\t\t\ttag="x"
\t\t}
\t\t11={
\t\t\ttag="y"
\t\t}
\t}
}
"""


def test_each_database_is_counted_and_a_missing_one_is_not_a_zero():
    a, b = D.counts(A), D.counts(B)
    assert a == {"living": 2, "faiths/database": 1, "schemes/active": 1}
    assert b == {"living": 5, "faiths/database": 2}
    rows, marks = D.count_table(["a", "b"], [a, b], None)
    by = {r[0]: r[1:] for r in rows}
    assert by["schemes/active"] == ["1", D.ABSENT]                    # absent in b: "-", never "0"
    assert all(marks)                                                 # every row differs here


def test_an_empty_database_is_not_listed_even_with_no_minimum():
    empty = A + b"wars={\n\tactive={\n\t}\n}\n"
    assert "wars/active" not in D.counts(empty, 0)                    # present but empty: nothing to count
    assert D.counts(empty, 0)["living"] == 2


def test_only_diff_keeps_the_rows_past_the_ratio_and_every_row_a_save_lacks():
    a, b = D.counts(A), D.counts(B)
    rows, _ = D.count_table(["a", "b"], [a, b], 2.0)
    assert [r[0] for r in rows] == ["living", "schemes/active"]       # 5 > 2*2; 2 is not > 2*1; absent always
    rows, _ = D.count_table(["a", "a2"], [a, a], 1.0)
    assert rows == []                                                 # a save against itself: nothing differs
    assert D.differs([0, 3], 10) and D.differs([None, 3], 10) and not D.differs([4, 4], 1) and not D.differs([None, None], 1)


def test_field_shares_are_per_entry_and_an_absent_database_has_none():
    assert D.fields(A, "living") == (2, {"first_name": 1.0, "birth": 1.0, "culture": 0.5})
    assert D.fields(B, "living")[1]["culture"] == 1.0
    assert D.fields(B, "schemes/active") == (0, {})


def test_the_command_prints_the_table_and_writes_the_json(tmp_path, capsys):
    pa, pb, out = tmp_path / "a.ck3", tmp_path / "b.ck3", tmp_path / "r.json"
    pa.write_bytes(build_ck3(body=A))
    pb.write_bytes(build_ck3(body=B))
    assert D.main([f"old={pa}", f"new={pb}", "--json", str(out)]) == 0
    text = capsys.readouterr().out
    assert "database" in text and "old" in text and "new" in text and "schemes/active" in text
    assert json.loads(out.read_text(encoding="utf-8"))["databases"]["new"]["living"] == 5
    assert D.main([f"old={pa}", f"new={pb}", "--fields", "living"]) == 0
    text = capsys.readouterr().out
    line = next(ln for ln in text.splitlines() if "culture" in ln)
    assert line.startswith("*") and "50%" in line and "100%" in line   # the share that differs is marked
    assert D.main([f"old={pa}", str(tmp_path / "nothing.ck3")]) == 2
    assert "no such save" in capsys.readouterr().err
