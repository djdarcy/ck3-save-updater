"""Vassal rulers and their contracts (ck3_save_migrator.realms, the consolidate goal's X7): one reading for R31 and
lint's realm check, which keep their own questions.

The gamestate has the shape a game-written save has: each entry at the start of its line, its own fields one tab
under it, a character's landed_data fields two tabs (E16: fixtures two tabs deeper passed for the wrong reason).
"""
from __future__ import annotations

from ck3_save_migrator import realms as R


def save(contracts: bytes, liege_line: bytes = b"\tde_facto_liege=1\n", dead: bytes = b"") -> bytes:
    return (b"landed_titles={\n\tlanded_titles={\n"
            b"1={\n\tkey=\"k_a\"\n\tholder=10\n}\n"
            b"2={\n\tkey=\"c_x\"\n\tholder=20\n" + liege_line + b"}\n"
            b"3={\n\tkey=\"b_y\"\n\tholder=30\n\tde_facto_liege=2\n}\n"
            b"\t}\n}\n"
            b"living={\n"
            b"10={\n\tfirst_name=\"king\"\n\tlanded_data={\n\t\tdomain={ 1 }\n\t}\n}\n"
            b"20={\n\tfirst_name=\"count\"\n" + dead + b"\tlanded_data={\n\t\tdomain={ 2 }\n\t}\n}\n"
            b"30={\n\tfirst_name=\"baron\"\n\tlanded_data={\n\t\tdomain={ 3 }\n\t}\n}\n"
            b"}\n"
            b"vassal_contracts={\n\tdatabase={\n" + contracts + b"\t}\n}\n")


def test_r31_asks_for_any_contract_and_lint_for_one_with_that_liege():
    from ck3_save_migrator import lint
    # the count holds a contract, but with someone other than his liege (99, not the king, 10); the baron holds none
    g = save(b"7={\n\t\t\tvassal=20\n\t\t\tliege=99\n\t\t}\n")
    assert R.uncontracted_rulers(g) == [(30, "b_y", "c_x", 20)]      # the baron has none at all; the count has one
    rep = lint.LintReport()
    lint.check_realms(g, rep)
    rows = {f.check: f.examples for f in rep.findings}
    assert rows["a vassal ruler has a contract with his liege"] == ["20 (c_x) under k_a of 10, contracts with ['99']"]
    assert rows["a baron has a contract with his county's holder"] == ["30 (b_y) under c_x of 20, contracts with nobody"]


def test_a_liege_written_after_type_on_the_same_line_is_read():
    # 1.21 writes `type=...<tab>de_facto_liege=` on one line for a title without a key; R31's older reader missed 23
    # such lieges on the game's own 1.21 re-save of the founding campaign
    g = save(b"", liege_line=b"\ttype=title_type_dynamic\tde_facto_liege=1\n")
    assert [v.ruler for v in R.Realms(g).vassal_rulers()] == [b"20", b"30"]
    assert (20, "c_x", "k_a", 10) in R.uncontracted_rulers(g)


def test_a_ruler_filed_dead_among_the_living_is_left_out():
    g = save(b"", dead=b"\tdead_data={\n\t\tdate=987.1.1\n\t}\n")
    assert [r[0] for r in R.uncontracted_rulers(g)] == [30]
    assert R.contracts_by_vassal(save(b"7={\n\t\t\tvassal=20\n\t\t}\n")) == {b"20": set()}   # a contract with no liege
