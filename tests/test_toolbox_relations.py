"""The toolbox's ``relations``: every relation of a save compared before and after (the director's contract,
2026-11-25; the note `2026-11-25__23-38-54__claude_relations-tool-contract-and-predictions.md`).

Small gamestates written here: the join guard (same id, another birth: refused, never compared), one case per
verdict (kept, changed, gone, ends gone), a title joined by key across a renumbering, and a claim written on one side.
The known answers on the real saves are in the tool's acceptance note.
"""
from __future__ import annotations

from ck3_save_migrator.toolbox import relations as R

BEFORE = b"""living={
1={
\tbirth=900.1.1
\tcourt_data={
\t\temployer=2
\t}
}
2={
\tbirth=901.1.1
}
3={
\tbirth=902.1.1
\tcourt_data={
\t\temployer=2
\t}
}
4={
\tbirth=903.1.1
\tcourt_data={
\t\temployer=2
\t}
}
5={
\tbirth=904.1.1
\tcourt_data={
\t\temployer=2
\t}
}
6={
\tbirth=905.1.1
}
7={
\tbirth=906.1.1
\tcourt_data={
\t\temployer=6
\t}
}
}
landed_titles={
\tlanded_titles={
\t\t10={
\t\t\tkey="c_a"
\t\t\tholder=2
\t\t}
\t}
}
"""
# 1 keeps his employer; 3's employer is now 4 (changed); 4 has none (gone); 5 has another birth (join refused);
# 6 is gone, so 7's employer has no counterpart (ends gone); c_a is renumbered 10 -> 20 and keeps its holder, written
# the 1.21 way (`type=...<TAB>key=...` on one line); 1 claims c_a, and c_a does not list him (one-sided)
AFTER = b"""living={
1={
\tbirth=900.1.1
\tcourt_data={
\t\temployer=2
\t}
\talive_data={
\t\tclaim={
\t\t\t{
\t\t\t\ttitle=20
\t\t\t}
\t\t}
\t}
}
2={
\tbirth=901.1.1
}
3={
\tbirth=902.1.1
\tcourt_data={
\t\temployer=4
\t}
}
4={
\tbirth=903.1.1
}
5={
\tbirth=950.1.1
\tcourt_data={
\t\temployer=2
\t}
}
7={
\tbirth=906.1.1
\tcourt_data={
\t\temployer=2
\t}
}
}
landed_titles={
\tlanded_titles={
\t\t20={
\t\t\ttype=title_type_default_static\tkey=c_a
\t\t\tholder=2
\t\t}
\t}
}
"""


def run():
    kinds = (*R.CHAR_KINDS, R.TITLE_KIND)
    return R.compare(R.Side.read(BEFORE, kinds), R.Side.read(AFTER, kinds), kinds)


def test_each_verdict_and_the_join_guard():
    res = run()
    emp = res.fields[("character", "court_data/employer")]
    assert (emp.before, emp.kept, emp.changed, emp.gone, emp.ends_gone, emp.refused) == (5, 1, 1, 1, 1, 1)
    assert res.refused == {5: (b"904.1.1", b"950.1.1")}                 # listed, never compared
    assert res.entries_gone["character"] == 1                            # 6
    verdicts = {(x["entry"], x["verdict"]) for x in emp.examples}
    assert verdicts == {(3, "changed"), (4, "gone")}


def test_a_title_renumbered_joins_by_its_key_and_keeps_its_holder():
    res = run()
    h = res.fields[("landed_titles/landed_titles", "holder")]
    assert (h.before, h.kept, h.changed, h.gone, h.ends_gone) == (1, 1, 0, 0, 0)
    assert res.entries_gone.get("landed_titles/landed_titles", 0) == 0


def test_a_claim_written_on_one_side_is_listed():
    res = run()
    assert res.one_sided["claim: character only"] == [(1, 20)]
    assert res.one_sided["claim: title only"] == []
