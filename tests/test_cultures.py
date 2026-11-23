"""A living person's culture as the game resolves it: their own ``culture=``, else their house head's
(ck3_save_migrator.cultures, the consolidate goal's X6; the rule from E10, 2026-11-21).

The gamestate below has the shape a game-written save has: a living entry's fields one tab under the entry, which
sits at the start of its line (E16: hand-written fixtures two tabs deeper passed for the wrong reason).
"""
from __future__ import annotations

from ck3_save_migrator import cultures as cu

G = (b"living={\n"
     b"1={\n\tfirst_name=\"own\"\n\tculture=5\n\tdynasty_house=10\n}\n"
     b"2={\n\tfirst_name=\"from her head\"\n\tdynasty_house=10\n}\n"
     b"3={\n\tfirst_name=\"no house\"\n}\n"
     b"4={\n\tfirst_name=\"unknown house\"\n\tdynasty_house=99\n}\n"
     b"5={\n\tfirst_name=\"headless house\"\n\tdynasty_house=11\n}\n"
     b"6={\n\tfirst_name=\"head long dead\"\n\tdynasty_house=12\n}\n"
     b"7={\n\tfirst_name=\"head without a culture\"\n\tdynasty_house=13\n}\n"
     b"8={\n\tfirst_name=\"that head\"\n\tdynasty_house=13\n}\n"
     b"}\n"
     b"dead_unprunable={\n}\n"
     b"characters={\n\tdead_prunable={\n500={\n\tfirst_name=\"old head\"\n\tculture=7\n}\n\t}\n}\n"
     b"dynasties={\n\tdynasty_house={\n"
     b"10={\n\thead_of_house=1\n}\n"
     b"11={\n\tname=\"no head\"\n}\n"
     b"12={\n\thead_of_house=500\n}\n"
     b"13={\n\thead_of_house=8\n}\n"
     b"\t}\n}\n")


def test_each_way_a_culture_resolves_or_fails_to_is_named():
    eff = cu.effective_culture(G)
    assert eff[b"1"] == (b"5", "own", b"10")
    assert eff[b"2"] == (b"5", "head", b"10")                 # no culture of her own: her house head's
    assert eff[b"3"] == (None, "no house", None)
    assert eff[b"4"] == (None, "house missing", b"99")
    assert eff[b"5"] == (None, "no head", b"11")
    assert eff[b"7"] == (None, "head has none", b"13")
    assert list(eff) == [b"1", b"2", b"3", b"4", b"5", b"6", b"7", b"8"]     # the file's order


def test_where_a_head_is_looked_up_decides_a_house_whose_head_is_dead():
    # 6 houses in the 1.8 original and 7 in a fresh 1.21 game have a head outside `living`; R51's carry looks in the
    # dead too, the transplant does not look in dead_prunable, and each keeps what it did
    assert cu.effective_culture(G)[b"6"] == (b"7", "head", b"12")
    assert cu.effective_culture(G, heads_from=cu.LIVING_AND_UNPRUNABLE)[b"6"] == (None, "head missing", b"12")
    c = cu.Cultures(G, heads_from=cu.LIVING_AND_UNPRUNABLE)
    assert c.head_culture(b"10") == b"5" and c.head_culture(b"12") is None and c.head_culture(b"99") is None
    assert c.heads[b"11"] is None and b"99" not in c.heads


def test_lint_names_only_a_culture_less_member_of_a_house_with_no_head():
    from ck3_save_migrator import lint
    rep = lint.LintReport()
    lint.check_culture_resolves(G, rep)
    rows = {f.check: f for f in rep.findings}
    assert rows["a character without a culture field has a house head"].examples == ["5: house 11 has no head"]
    assert rows["a house with living members has a head"].examples == ["11", "99"]
