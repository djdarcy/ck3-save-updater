"""lint: a vassal contract's vassal holds a title (E56; the reattach design, addendum D, item 4).

Known answers on real saves (2026-11-28, tests/one-offs/thinking/e56_lint_check_known_answer.py, equal to the lead's
count_titleless_vassals.py on each): fresh 1.21 game 0 of 2,644; the route before 0.6.167, 58 (10 with a landless
liege); the 1.20 path before 0.6.168, 18 (1); the route after 0.6.167, 0. These tests hold the reading on small saves:
both contract sections, a landless liege, and the cases left to other checks.
"""
from __future__ import annotations

import pytest

from ck3_save_migrator import lint as L

LIVING = (b"living={\n"
          b"1={\n\tlanded_data={\n\t\tdomain={ 10 11 }\n\t}\n}\n"          # a liege with land
          b"2={\n\tlanded_data={\n\t\tdomain={ 12 }\n\t}\n}\n"             # a vassal with land
          b"3={\n\tfirst_name=\"Landless\"\n}\n"                            # holds nothing
          b"4={\n\tlanded_data={\n\t\tdomain={ }\n\t}\n}\n"                # an empty domain
          b"}\n")
TITLES = (b"landed_titles={\n\tlanded_titles={\n"
          b"10={\n\tkey=k_a\n\tholder=1\n}\n11={\n\tkey=c_a\n\tholder=1\n}\n12={\n\tkey=c_b\n\tholder=2\n}\n"
          b"\t}\n}\n")


def contracts(section: str, rows: list[tuple[int, int, int]]) -> bytes:
    body = "".join(f"\t\t{i}={{\n\t\t\tvassal={v}\n\t\t\tliege={lg}\n\t\t}}\n" for i, v, lg in rows)
    return f"vassal_contracts={{\n\t{section}={{\n{body}\t}}\n}}\n".encode()


def findings(g: bytes) -> list[str]:
    rep = L.LintReport()
    L.check_vassals_hold_titles(g, rep)
    f = next((x for x in rep.findings if x.check == "a vassal contract's vassal holds a title"), None)
    return list(f.items or f.examples) if f else []


@pytest.mark.parametrize("section", ["active", "database"])
def test_a_vassal_with_no_title_is_an_error_in_either_section(section):
    g = LIVING + TITLES + contracts(section, [(100, 2, 1), (101, 3, 1), (102, 4, 3)])
    rows = findings(g)
    assert rows == [f"vassal_contracts/{section} 101: vassal 3 holds no title; liege 1",
                    f"vassal_contracts/{section} 102: vassal 4 holds no title; liege 3 (who holds no title either)"]
    rep = L.LintReport()
    L.check_vassals_hold_titles(g, rep)
    assert next(f for f in rep.findings if f.check.startswith("a vassal contract's")).severity == "error"


def test_a_sound_save_is_quiet_and_a_dead_vassal_is_left_to_the_parties_check():
    assert findings(LIVING + TITLES + contracts("active", [(100, 2, 1)])) == []
    assert findings(LIVING + TITLES + contracts("active", [(100, 99, 1)])) == []     # 99 is not living
    assert findings(TITLES + contracts("active", [(100, 3, 1)])) == []               # no living section: nothing


def test_the_check_runs_in_lint_and_can_be_named():
    g = LIVING + TITLES + contracts("active", [(101, 3, 1)])
    assert "vassals_hold_titles" in L.checks_available()
    rep = L.lint_gamestate(g, keys=False, fields=False, only={"vassals_hold_titles"})
    assert any(f.check == "a vassal contract's vassal holds a title" for f in rep.findings)
