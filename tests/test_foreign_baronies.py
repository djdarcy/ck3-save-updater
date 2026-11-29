"""Addenda K and L, read on an update's output (foreign_baronies.settle): a barony whose county's count is neither its
holder nor above him. A new barony carried with an outside ruler who holds land elsewhere goes to his family; a lone
baron stays and is bound to the count (by the lock-step, afterwards); a campaign person's own cross-county barony is
kept and named; a holder already under the count, or above him, is not this case."""
import re

from ck3_save_migrator import translate as T
from ck3_save_migrator.foreign_baronies import settle
from tests.test_translate import char, gamestate, title


def landed(domain, employer=None, family="", extra=""):
    emp = f"\tcourt_data={{\n\t\temployer={employer}\n\t}}\n" if employer else ""
    fam = f"\tfamily_data={{\n{family}\t}}\n" if family else ""
    return f"\tbirth=950.1.1\n{extra}{fam}\tlanded_data={{\n\t\tdomain={{ {domain} }}\n\t}}\n{emp}"


def contract(i, v, lg):
    return f"{i}={{\n\tvassal={v}\n\tliege={lg}\n}}\n"


SAVE = gamestate(
    titles=title(10, "c_one", "\tholder=1\n\tlaws={ \"male_preference_law\" }\n")
    + title(11, "b_new", "\tde_facto_liege=10\n\tholder=2\n") + title(12, "b_lone", "\tde_facto_liege=10\n\tholder=4\n")
    + title(13, "b_kept", "\tde_facto_liege=10\n\tholder=6\n") + title(14, "b_under", "\tde_facto_liege=10\n\tholder=7\n")
    + title(19, "c_far", "\tholder=2\n\their={ 8 }\n") + title(20, "c_six", "\tholder=6\n"),
    living=char(1, landed("10")) + char(2, landed("19 11", family="\t\tspouse=3\n\t\tchild={ 8 }\n"))
    + char(3, landed("", employer=2, extra="\tfemale=yes\n")) + char(4, landed("12")) + char(5, landed(""))
    + char(6, landed("20 13")) + char(7, landed("14")) + char(8, landed("")),
    extra="vassal_contracts={\n\tactive={\n" + contract(100, 4, 5) + contract(101, 7, 1) + "\t}\n}\n" + "date=987.10.27\n",
)
BEFORE_KEYS = {"c_one", "b_lone", "b_kept", "b_under", "c_far", "c_six"}      # b_new is new
BEFORE_CHARS = {1, 4, 5, 6, 7}                                                # 2, 3 and 8 were carried


def holder(g, key):
    for _i, e in T.entries(g, "landed_titles/landed_titles"):
        b = g[e.start:e.end]
        if re.search(rb"[\n\t]key=" + key.encode() + rb"\n", b):
            return int(re.search(rb"\n\tholder=(\d+)", b).group(1))


def domain(g, c):
    e = dict(T.entries(g, "living"))[c]
    return re.search(rb"\n\t\tdomain=\{([^}]*)\}", g[e.start:e.end]).group(1).split()


def test_each_kind_is_found_and_only_the_new_carried_barony_moves():
    r = settle(SAVE, BEFORE_KEYS, BEFORE_CHARS)
    assert [row["baronies"] for row in r.ladder] == [["b_new"]]
    assert r.ladder[0]["to"] == 3 and r.ladder[0]["step"] == "his spouse"
    assert [x["barony"] for x in r.lone] == ["b_lone"]                      # 4 holds only b_lone
    assert [x["barony"] for x in r.kept] == ["b_kept"]                      # 6, a campaign person, keeps it
    assert r.new_holders == {3}
    g = r.gamestate
    assert holder(g, "b_new") == 3 and holder(g, "b_under") == 7          # 7 already serves the count
    assert b"11" not in domain(g, 2) and domain(g, 3) == [b"11"]
    e = dict(T.entries(g, "living"))[3]
    text = g[e.start:e.end]
    assert b"realm_capital=11" in text and b"employer=" not in text        # a court of her own


def test_without_the_save_the_update_read_nothing_is_new_and_the_ladder_takes_nothing():
    r = settle(SAVE, None, None)
    assert r.ladder == [] and r.gamestate == SAVE
    assert {x["barony"] for x in r.kept} == {"b_new", "b_kept"} and [x["barony"] for x in r.lone] == ["b_lone"]


def test_only_a_new_barony_with_a_carried_holder_goes_up_the_ladder():
    both = SAVE.replace(b"living={\n", b"living={\n" + char(9, landed("21 15")).encode()).replace(
        b"\tlanded_titles={\n", b"\tlanded_titles={\n" + (
            title(15, "b_oldcarried", "\tde_facto_liege=10\n\tholder=9\n")       # old key, carried holder
            + title(16, "b_newcamp", "\tde_facto_liege=10\n\tholder=6\n")         # new key, campaign holder
            + title(21, "c_nine", "\tholder=9\n")).encode())
    both = both.replace(b"\t\tdomain={ 20 13 }", b"\t\tdomain={ 20 13 16 }")
    r = settle(both, BEFORE_KEYS | {"b_oldcarried", "c_nine"}, BEFORE_CHARS)
    assert [row["baronies"] for row in r.ladder] == [["b_new"]]
    assert {"b_oldcarried", "b_newcamp"} <= {x["barony"] for x in r.kept}


def test_a_mixed_barony_is_filed_under_the_maps_county_and_goes_up_the_ladder():
    # addendum R (djdarcy 2026-11-29): b_kept is recorded under c_one, but the map puts it in c_six (6's own county);
    # 6 holds c_six, so filed there he is its count: re-parent only. b_under (7, under count 1) the map puts in c_far
    # (2's county): 7 is not under 2, holds nothing else -> lone, bound to 2. b_lone's map county is c_one: unchanged
    mp = {"b_kept": "c_six", "b_under": "c_far", "b_lone": "c_one", "b_new": "c_one"}
    with_lists = SAVE.replace(b"\tholder=6\n", b"\tholder=6\n\tde_jure_vassals={ 20 }\n", 1)
    r = settle(with_lists, BEFORE_KEYS, BEFORE_CHARS, mp)
    assert {x["barony"]: x["county"] for x in r.reparented} == {"b_kept": "c_six", "b_under": "c_far"}
    assert "b_kept" not in [x["barony"] for x in r.kept]                    # filed under its own county now
    assert ("b_under", 2) in {(x["barony"], x["count"]) for x in r.lone}
    g = r.gamestate
    for key, county in (("b_kept", b"20"), ("b_under", b"19")):
        e = next(e for _i, e in T.entries(g, "landed_titles/landed_titles")
                 if re.search(rb"[\n\t]key=" + key.encode() + rb"\n", g[e.start:e.end]))
        assert b"\tde_facto_liege=" + county in g[e.start:e.end]


def test_a_refiled_barony_stays_with_its_holder_unless_the_target_game_takes_it():
    # addendum S (djdarcy 2026-11-29): "If he can keep it, then he should"; else the ladder. b_kept (6, who holds c_six)
    # is filed under c_far (2's county): kept by 6 when the target lets him, else up the ladder (6 has no family here,
    # so to the county's count, 2)
    mp = {"b_kept": "c_far"}
    keep = settle(SAVE, BEFORE_KEYS, BEFORE_CHARS, mp, mixed_ladder=False)
    assert {"barony": "b_kept", "holder": 6, "county": "c_far", "count": 2, "mixed": True} in keep.kept
    assert holder(keep.gamestate, "b_kept") == 6
    take = settle(SAVE, BEFORE_KEYS, BEFORE_CHARS, mp, mixed_ladder=True)
    row = next(r for r in take.ladder if r["baronies"] == ["b_kept"])
    assert (row["to"], row["step"], row["mixed"]) == (2, "the county's count", True)
    assert holder(take.gamestate, "b_kept") == 2


def test_a_holder_who_stands_above_the_count_is_left_out():
    above = SAVE.replace(b"\tactive={\n", b"\tactive={\n" + contract(102, 1, 2).encode())   # the count serves 2
    r = settle(above, BEFORE_KEYS, BEFORE_CHARS)
    assert "b_new" not in [b for row in r.ladder for b in row["baronies"]]
