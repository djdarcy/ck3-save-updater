"""E51: exactly one capital flag per held county, on the capital the rule decides (capital_flags.one_flag_per_county).
A game-written save always has it so, and the game restores it at load by handing the capital to the count; an update
that leaves a county with no flag, two, or a stale one lets the game take a barony from its holder."""
from ck3_save_migrator.capital_flags import one_flag_per_county
from tests.test_translate import gamestate, title

ORDER = {"c_a": ["b_a1", "b_a2"], "c_b": ["b_b1", "b_b2"], "c_c": ["b_c1", "b_c2"], "c_u": ["b_u1"]}
FLAG = "\tcapital_barony=yes\n"


def save(a1="", a2="", b1="", b2="", c1="", c2="") -> bytes:
    return gamestate(titles=(
        title(0, "c_a", "\tholder=40\n") + title(1, "b_a1", "\tdate=1.1.1\n\tde_jure_liege=0\n\tholder=40\n" + a1)
        + title(2, "b_a2", "\tdate=1.1.1\n\tde_jure_liege=0\n\tholder=41\n" + a2)
        + title(3, "c_b", "\tholder=50\n") + title(4, "b_b1", "\tdate=1.1.1\n\tde_jure_liege=3\n\tholder=50\n" + b1)
        + title(5, "b_b2", "\tdate=1.1.1\n\tde_jure_liege=3\n\tholder=51\n" + b2)
        + title(6, "c_c", "\tholder=60\n") + title(7, "b_c1", "\tdate=1.1.1\n\tde_jure_liege=6\n\tholder=60\n" + c1)
        + title(8, "b_c2", "\tdate=1.1.1\n\tde_jure_liege=6\n\tholder=61\n" + c2)
        + title(9, "c_u", "") + title(10, "b_u1", "\tdate=1.1.1\n\tde_jure_liege=9\n")))     # unheld: never touched


def flags(g: bytes) -> list[str]:
    import re                                      # a flag anywhere among the entry's own (one-tab) lines
    return [m.group(1).decode() for m in re.finditer(rb"\n\tkey=(b_\w+)\n(?:\t[^\n]*\n)*?\tcapital_barony=yes", g)]


def test_a_missing_flag_goes_to_the_first_barony_and_a_single_flag_stays_where_it_is():
    r = one_flag_per_county(save(b2=FLAG), ORDER)          # c_a and c_c have none; c_b flags its second barony
    assert flags(r.gamestate) == ["b_a1", "b_b2", "b_c1"]
    assert b"\tkey=b_a1\n\tdate=1.1.1\n\tcapital_barony=yes\n" in r.gamestate   # after the date line, as the game writes
    assert r.added == ["c_a: b_a1", "c_c: b_c1"] and not r.moved and not r.cleared and r.counties == 3
    assert r.not_counts == ["c_b: b_b2 held by 51, the count is 50"]      # named: the game would take it from 51
    assert one_flag_per_county(r.gamestate, ORDER).gamestate == r.gamestate     # a second pass changes nothing


def test_the_rules_capital_wins_a_second_flag_is_cleared_and_a_stale_one_moves():
    g = save(a1=FLAG, a2=FLAG, b1=FLAG, c2=FLAG)
    r = one_flag_per_county(g, ORDER, {"c_a": "b_a2", "c_b": "b_b2", "c_c": "b_c2"})
    assert flags(r.gamestate) == ["b_a2", "b_b2", "b_c2"]
    assert r.cleared == ["c_a: b_a1"] and r.moved == ["c_b: b_b1 -> b_b2"] and not r.added
    # two flags and no rule: the map's first barony that the save has
    assert flags(one_flag_per_county(save(a1=FLAG, a2=FLAG), ORDER).gamestate)[0] == "b_a1"
    # a rule's capital the county does not have is ignored: the single flag stays
    assert flags(one_flag_per_county(save(a2=FLAG, b1=FLAG, c1=FLAG), ORDER, {"c_a": "b_zzz"}).gamestate)[0] == "b_a2"


def test_a_capital_that_is_not_under_the_county_in_this_save_gets_no_stand_in():
    # the map's capital of c_a is a barony the save does not have under it (the game makes it at load, or the save
    # still has it under its old county): no other barony is flagged in its place, since the game would take a
    # flagged barony from its holder (b_a2 is 41's), and it fills the missing flag from the map by itself
    order = dict(ORDER, c_a=["b_new", "b_a1", "b_a2"])
    r = one_flag_per_county(save(b1=FLAG, c1=FLAG), order)
    assert "b_a1" not in flags(r.gamestate) and "b_a2" not in flags(r.gamestate)
    assert r.left == ["c_a: b_new"] and not r.added and r.gamestate == save(b1=FLAG, c1=FLAG)
    r = one_flag_per_county(save(b1=FLAG, c1=FLAG), ORDER, {"c_a": "b_elsewhere"})     # the same for the rule's capital
    assert r.left == ["c_a: b_elsewhere"] and r.gamestate == save(b1=FLAG, c1=FLAG)


def test_an_unheld_county_is_left_alone():
    r = one_flag_per_county(save(a1=FLAG, b1=FLAG, c1=FLAG), ORDER)
    assert r.gamestate == save(a1=FLAG, b1=FLAG, c1=FLAG) and "b_u1" not in flags(r.gamestate)


def test_a_capital_another_holds_goes_to_the_count_unless_its_holder_would_be_left_with_nothing():
    # unit 4 (2), the reference rulers' capitals: 110904 (an emperor, many titles) holds c_xingqing's capital and keeps
    # the rest; 117361 holds only b_stolp (c_slupsk's capital) and is left to the displacement unit
    from ck3_save_migrator.capital_flags import capitals_to_counts
    char = lambda i, dom: f"{i}={{\n\tlanded_data={{\n\t\tdomain={{ {dom} }}\n\t}}\n}}\n"
    g = gamestate(
        living=char(55600, "1") + char(500, "2 3 9") + char(50341665, "4") + char(117361, "5"),
        titles=title(1, "c_xingqing", "\tholder=55600\n") + title(2, "b_shunzheng", "\tholder=500\n")
        + title(3, "b_other", "\tholder=500\n") + title(9, "k_big", "\tholder=500\n")
        + title(4, "c_slupsk", "\tholder=50341665\n") + title(5, "b_stolp", "\tholder=117361\n"))
    lines = ["c_xingqing: b_shunzheng held by 500, the count is 55600",
             "c_slupsk: b_stolp held by 117361, the count is 50341665"]
    r = capitals_to_counts(g, lines)
    assert r.given == ["c_xingqing: b_shunzheng to the count 55600, from 500 (who keeps 2 titles)"]
    assert r.left == [lines[1]]
    s = r.gamestate.decode()
    assert "2={\n\tkey=b_shunzheng\n\tholder=55600\n" in s and "5={\n\tkey=b_stolp\n\tholder=117361\n" in s
    assert "55600={\n\tlanded_data={\n\t\tdomain={ 1 2 }" in s and "500={\n\tlanded_data={\n\t\tdomain={ 3 9 }" in s


def test_a_lone_baron_who_is_the_counts_vassal_gives_up_the_capital_and_goes_to_the_counts_court():
    # unit 4 (3), c_slupsk: 117361 holds only b_stolp and is 50341665's vassal (contract 10496)
    from ck3_save_migrator.capital_flags import capitals_to_counts
    char = lambda i, dom, extra="": (f"{i}={{\n\tlanded_data={{\n\t\tdomain={{ {dom} }}\n{extra}\t}}\n}}\n")
    g = gamestate(
        living=char(50341665, "4", "\t\tvassal_contracts={ 10496 }\n")
        + char(117361, "5", "\t\trealm_capital=5\n"),
        titles=title(4, "c_slupsk", "\tholder=50341665\n") + title(5, "b_stolp", "\tholder=117361\n"),
        extra="vassal_contracts={\n\tdatabase={\n\t\t10496={\n\t\t\tvassal=117361\n\t\t\tliege=50341665\n\t\t}\n\t}\n}\n")
    r = capitals_to_counts(g, ["c_slupsk: b_stolp held by 117361, the count is 50341665"])
    assert r.given == ["c_slupsk: b_stolp to the count 50341665, from 117361 (who holds nothing else: now at the "
                       "count's court)"] and r.left == []
    s = r.gamestate.decode()
    assert "5={\n\tkey=b_stolp\n\tholder=50341665\n" in s
    assert "10496={" not in s                                         # his contract is gone
    assert "vassal_contracts={  }" in s or "vassal_contracts={ }" in s  # and gone from the count's list
    assert "employer=50341665" in s and "realm_capital=5" not in s    # at the count's court, no realm capital
    # a lone baron whose liege is someone else stays, named
    g2 = g.replace(b"liege=50341665", b"liege=999")
    r2 = capitals_to_counts(g2, ["c_slupsk: b_stolp held by 117361, the count is 50341665"])
    assert r2.given == [] and len(r2.left) == 1


def test_an_unheld_capital_with_no_holding_is_the_games_and_one_with_a_holding_is_named(monkeypatch, tmp_path):
    # E53 / the director's position (b), 2026-11-28: b_soest's province had an empty holding block in our output; the
    # game built a castle and gave it to the count at load. A holding with nobody on the barony would be a real case.
    from ck3_save_migrator import mapdata
    from ck3_save_migrator.rules.to_1_21 import capitals_without_holding
    g = (b"provinces={\n\t2674={\n\t\tholding={\n\t\t\tbuildings={ {\n\t\t\t\t}\n }\n\t\t\tincome=0\n\t\t}\n\t}\n"
         b"\t2675={\n\t\tholding={\n\t\t\ttype=castle_holding\n\t\t\tincome=1\n\t\t}\n\t}\n}\n")
    monkeypatch.setattr(mapdata, "barony_provinces", lambda game_dir: {"b_soest": 2674, "b_built": 2675})
    lines = ["c_soest: b_soest held by None, the count is 50343376", "c_built: b_built held by None, the count is 7"]
    assert capitals_without_holding(g, tmp_path, lines) == ([lines[0]], [lines[1]])
