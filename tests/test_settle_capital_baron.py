"""Unit 4, consumer (1a): the settling plan's capital baron takes the settlement rule's ladder instead of "landless at
the new count's court" (E45: the route's 31 dropped contracts), but only where the rule and the plan agree on the
contest and on the capital. The wiring is checked on the route (the pair, the land check); this pins the decision."""
from ck3_save_migrator.settlement import Allocation
from ck3_save_migrator.transplant import (arena_exchange, arena_move, arena_promotion, arena_won, capital_baron_ladder,
                                          capital_baron_swap, capital_class, settle_won_over, successor_ladder,
                                          titles_kept)

TITLE = {10: 500, 20: 600}                   # character -> his primary title
primary = TITLE.get


def alloc(step, winner=10, holder=7, liege=10):
    return Allocation(arena="c_x", holder=holder, liege=liege, winner=winner, step=step)


def test_b_and_c_make_the_capitals_baron_count_under_the_liege_the_rule_names():
    assert capital_baron_ladder(alloc("b"), 10, 7, primary) == ((7, 500, "b"), None)          # under the winner
    assert capital_baron_ladder(alloc("c", liege=20), 10, 7, primary) == ((7, 600, "c"), None)  # under the ruler above


def test_a_disagreement_on_the_contest_the_capital_or_the_liege_is_named_and_changes_nothing():
    for a, plan_count, baron in ((alloc("b", winner=11), 10, 7),      # the rule's winner is not the plan's count
                                 (alloc("c", holder=8, liege=20), 10, 7),   # the rule's capital holder is someone else
                                 (alloc("b", liege=99), 10, 7)):      # the liege holds no title to be liege by
        taken, why = capital_baron_ladder(a, plan_count, baron, primary)
        assert taken is None and why.startswith(f"the settlement's ({a.step}) not taken")


def test_other_steps_are_not_this_consumers():
    for step in ("a", "one", "won", "refusal", "newcomer", "c barred"):
        assert capital_baron_ladder(alloc(step), 10, 7, primary) == (None, None)


HELD = {"b_other": 10, "b_far": 11}          # barony key -> holder in the save
held_by = HELD.get


def swap(winner=10, exchanges=((7, "b_cap", "b_other"),)):
    return Allocation(arena="c_x", holder=winner, winner=winner, step="a", exchanges=list(exchanges))


def test_the_swap_gives_the_baron_the_barony_the_rule_offers_when_the_winner_holds_it():
    assert capital_baron_swap(swap(), 10, 7, "b_cap", held_by) == ("b_other", None)


def test_a_swap_the_plan_cannot_carry_out_is_named_and_changes_nothing():
    for a, baron, cap in ((swap(winner=11), 7, "b_cap"),                          # another winner than the plan's count
                          (swap(exchanges=((8, "b_cap", "b_other"),)), 7, "b_cap"),   # the exchange is someone else's
                          (swap(exchanges=((7, "b_elsewhere", "b_other"),)), 7, "b_cap"),   # not this capital
                          (swap(exchanges=((7, "b_cap", "b_far"),)), 7, "b_cap")):  # the offered barony is not his
        got, why = capital_baron_swap(a, 10, baron, cap, held_by)
        assert got is None and why.startswith("the settlement's (a) not taken")


def test_the_swap_is_only_step_a():
    for step in ("b", "c", "one", "won"):
        assert capital_baron_swap(alloc(step), 10, 7, "b_cap", held_by) == (None, None)


# consumer (2): a removed title's successor county, which holdings_plan gives whole to the removed title's holder
def test_a_successor_goes_to_its_capitals_holder_under_the_plans_holder_or_the_winner():
    # c_gaeta, 1.20 path: winner Mael-Dubh (33577949), Vacho (75607) on the capital, raised under Flann (54099)
    gaeta = Allocation(arena="c_gaeta", holder=75607, liege=54099, winner=33577949, step="c")
    assert successor_ladder(gaeta, 54099, 75607) == ((75607, 54099, "c"), None)
    corfu = Allocation(arena="c_corfu", holder=7, liege=10, winner=10, step="b")     # under the plan's holder
    assert successor_ladder(corfu, 10, 7) == ((7, 10, "b"), None)


def test_a_successor_the_plan_cannot_hand_over_is_named_or_left():
    assert successor_ladder(Allocation(arena="c", holder=7, liege=10, winner=10, step="b"), 10, 8)[0] is None  # capital
    taken, why = successor_ladder(Allocation(arena="c", holder=7, liege=11, winner=12, step="c"), 10, 7)  # plan unseen
    assert taken is None and why.startswith("the settlement's (c) not taken")
    assert successor_ladder(Allocation(arena="c", holder=10, winner=10, step="b"), 10, 10) == (None, None)  # agrees
    assert successor_ladder(Allocation(arena="c", holder=7, winner=10, step="a"), 10, 7) == (None, None)   # a swap


# unit 4, (i), the general arena consumer: counties the save holds that no other plan touches
def test_the_arena_promotes_the_capitals_holder_under_the_liege_the_rule_names():
    # c_venaissin, both paths: winner 33580778 holds the county, 59988 holds b_avignon, (b) under the winner
    venaissin = Allocation(arena="c_venaissin", holder=59988, liege=33580778, winner=33580778, step="b")
    tops = {33580778: 900}.get
    assert arena_promotion(venaissin, 33580778, 59988, tops, county=40) == 900
    raised = Allocation(arena="c_x", holder=7, liege=20, winner=10, step="c")      # (c): under the ruler above
    assert arena_promotion(raised, 10, 7, TITLE.get, county=40) == 600


def test_the_arena_promotes_no_one_where_the_save_and_the_rule_disagree():
    b = Allocation(arena="c_x", holder=7, liege=10, winner=10, step="b")
    assert arena_promotion(b, 11, 7, TITLE.get, county=40) is None        # the winner does not hold the county
    assert arena_promotion(b, 10, 8, TITLE.get, county=40) is None        # someone else holds the capital
    assert arena_promotion(b, 10, 7, TITLE.get, county=500) is None       # the liege's title is this county
    assert arena_promotion(Allocation(arena="c_x", holder=7, liege=99, winner=10, step="b"), 10, 7, TITLE.get,
                           county=40) is None                              # the liege holds no title
    for step in ("a", "one", "won", "refusal", "c barred"):
        assert arena_promotion(Allocation(arena="c_x", holder=7, liege=10, winner=10, step=step), 10, 7, TITLE.get,
                               county=40) is None


VIENNOIS = {"b_valence": 53601, "b_far": 11}    # barony key -> holder in the save


def test_the_arena_swap_gives_the_capital_to_the_count_for_the_barony_the_rule_offers():
    # c_viennois, both paths: 53601 keeps it; 16849651 gives b_vienne and takes b_valence (the director, 11-27)
    viennois = Allocation(arena="c_viennois", holder=53601, winner=53601, step="c barred",
                          exchanges=[(16849651, "b_vienne", "b_valence")])
    assert arena_exchange(viennois, 53601, 16849651, "b_vienne", VIENNOIS.get) == "b_valence"


def test_the_arena_swap_is_not_taken_where_the_save_and_the_rule_disagree():
    ex = [(7, "b_cap", "b_valence")]
    held = {"b_valence": 10, "b_far": 11}.get
    for al, county, cap, key in (
            (Allocation(arena="c", holder=10, winner=10, step="c barred", exchanges=ex), 11, 7, "b_cap"),  # county
            (Allocation(arena="c", holder=10, winner=10, step="c barred", exchanges=ex), 10, 8, "b_cap"),  # giver
            (Allocation(arena="c", holder=10, winner=10, step="c barred", exchanges=ex), 10, 10, "b_cap"),  # his own
            (Allocation(arena="c", holder=10, winner=10, step="c barred", exchanges=ex), 10, 7, "b_x"),    # capital
            (Allocation(arena="c", holder=10, winner=10, step="c barred",
                        exchanges=[(7, "b_cap", "b_far")]), 10, 7, "b_cap"),                     # not the count's
            (Allocation(arena="c", holder=None, step="refusal"), 10, 7, "b_cap")):                # no allocation
        assert arena_exchange(al, county, cap, key, held) is None


def test_the_arena_move_gives_county_and_capital_to_the_winner_and_the_old_count_the_barony_offered():
    # c_vianden, 1.20 path: Jacques (33579071) holds the county and b_vianden; the rule (djdarcy's ruling, the
    # settlement DWP line 280): Julienne (33596804) is count with b_vianden, Jacques takes b_diekirch
    vianden = Allocation(arena="c_vianden", holder=33596804, winner=33596804, step="a",
                         exchanges=[(33579071, "b_vianden", "b_diekirch")])
    held = {"b_diekirch": 33596804}.get
    assert arena_move(vianden, 33579071, 33579071, "b_vianden", held) == "b_diekirch"


def test_the_arena_move_is_not_taken_where_the_save_and_the_rule_disagree():
    ex = [(7, "b_cap", "b_off")]
    held = {"b_off": 10, "b_far": 11}.get
    a = Allocation(arena="c", holder=10, winner=10, step="a", exchanges=ex)
    assert arena_move(a, 10, 7, "b_cap", held) is None              # the winner already holds the county
    assert arena_move(a, 7, 8, "b_cap", held) is None               # the capital is not the old count's
    own = Allocation(arena="c", holder=10, winner=10, step="a", exchanges=[(10, "b_cap", "b_off")])
    assert arena_move(own, 10, 10, "b_cap", held) is None           # the winner holds county and capital already
    other = Allocation(arena="c", holder=10, winner=10, step="a", exchanges=[(8, "b_cap", "b_off")])
    assert arena_move(other, 7, 8, "b_cap", held) is None           # the capital's holder is not the old count
    assert arena_move(a, 7, 7, "b_x", held) is None                 # the exchange names another capital
    assert arena_move(Allocation(arena="c", holder=10, winner=10, step="a",
                                 exchanges=[(7, "b_cap", "b_far")]), 7, 7, "b_cap", held) is None   # not the winner's
    for step in ("b", "c", "c barred", "won", "one"):
        assert arena_move(Allocation(arena="c", holder=10, winner=10, step=step, exchanges=ex), 7, 7, "b_cap",
                          held) is None


class _SV:                                                # a save's titles: save id -> holder
    def __init__(self, holders):
        self.h = holders

    def holder(self, s):
        return self.h.get(s)


class _T:                                                 # the transplant's arenas, keyed by county
    def __init__(self, arenas):
        self.a = arenas

    def settle_arenas(self):
        return self.a


def test_a_created_county_goes_to_the_rules_winner_when_its_a_names_the_capitals_holder(monkeypatch):
    # c_vianden on the 1.20 path, created by R50: Jacques (33579071) holds b_vianden, Julienne (33596804) b_diekirch
    from ck3_save_migrator import settlement as SR
    from ck3_save_migrator.rules.to_1_21 import _carved_by_the_rule
    arena = SR.Arena(id="c_vianden", tier=2, parts=(SR.Part("b_vianden", 33579071, None, required=True),
                                                     SR.Part("b_diekirch", 33596804, None)), people={})
    save_id, sv = {"b_vianden": 1, "b_diekirch": 2}, _SV({1: 33579071, 2: 33596804})
    ruled = Allocation(arena="c_vianden", holder=33596804, winner=33596804, step="a",
                       exchanges=[(33579071, "b_vianden", "b_diekirch")])
    monkeypatch.setattr(SR, "settle", lambda a: ruled)
    assert _carved_by_the_rule(_T({"c_vianden": arena}), "c_vianden", 33579071, save_id, sv) == 33596804
    # the exchange offers a barony the winner does not hold: the capital's holder keeps the county (J)
    monkeypatch.setattr(SR, "settle", lambda a: Allocation(arena="c_vianden", holder=33596804, winner=33596804,
                                                           step="a", exchanges=[(33579071, "b_vianden", "b_x")]))
    assert _carved_by_the_rule(_T({"c_vianden": arena}), "c_vianden", 33579071, save_id, sv) == 33579071
    # no arena for the county: J
    assert _carved_by_the_rule(_T({}), "c_vianden", 33579071, save_id, sv) == 33579071


def _carved(parts, holder, rungs, after):
    from ck3_save_migrator import settlement as SR
    a = SR.Arena(id="c_x", tier=2, parts=tuple(SR.Part(*p) for p in parts), people={})
    return a, Allocation(arena="c_x", holder=holder, winner=holder, step="won", rungs=rungs, parts=after)


def test_a_carved_county_won_on_the_land_or_the_title_above_goes_to_the_winner():
    from ck3_save_migrator.rules.to_1_21 import carved_won
    # c_bogen, 1.20 path: 16823861 has more of the land (2 to 1); 72962 holds no part
    a, al = _carved([("b_tegernheim", None, 72962, True), ("b_deggendorf", 33590696, 16823861),
                     ("b_waldkirchen", None, 16823861)], 16823861,
                    {72962: (1, 1, False, True), 16823861: (2, 0, False, False)},
                    {"b_tegernheim": 16823861, "b_deggendorf": 33590696, "b_waldkirchen": None})
    assert carved_won(a, al, 72962)
    assert not carved_won(a, al, 16823861)          # the row already gives it to the winner: nothing to change
    # c_echternach: equal land, 50349811 holds the title above; Julienne (33596804) holds no part
    a, al = _carved([("b_echternach", None, None, True), ("b_beda", None, 50349811), ("b_prum", 50346689, 33596804)],
                    50349811, {50349811: (1, 0, True, False), 33596804: (1, 0, False, False)},
                    {"b_echternach": 50349811, "b_beda": None, "b_prum": 50346689})
    assert carved_won(a, al, 33596804)


def test_a_carved_county_won_on_the_capital_alone_or_at_a_holders_cost_stays():
    from ck3_save_migrator.rules.to_1_21 import carved_won
    # the winner differs only on the last rung (the capital's land): the row's holder keeps it
    a, al = _carved([("b_cap", None, 20, True), ("b_o", None, 21)], 20,
                    {20: (1, 0, False, True), 21: (1, 0, False, False)}, {"b_cap": 20, "b_o": None})
    assert not carved_won(a, al, 21)
    # ... but with nobody sitting in the county, the capital's land is the designed tie-break (c_andechs, 2026-11-28)
    assert carved_won(a, al, None)
    # the loser held a part and would hold fewer afterwards
    a, al = _carved([("b_cap", None, 20, True), ("b_o", 21, 20), ("b_p", None, 20)], 20,
                    {20: (3, 0, False, True), 21: (0, 0, False, False)}, {"b_cap": 20, "b_o": 20, "b_p": None})
    assert not carved_won(a, al, 21)
    # the rule already gives it to the row's holder
    assert not carved_won(a, al, 20)
    # the tie steps after the capital's land (held land, territory; djdarcy 2026-11-28) are weaker still: a win on
    # one of them does not take the county from someone who sits there, but settles it where nobody does
    a, al = _carved([("b_cap", None, None, True), ("b_o", 22, 20), ("b_p", None, 21)], 20,
                    {20: (1, 0, False, False, 1, 0), 21: (1, 0, False, False, 0, 1)}, {"b_cap": 20, "b_o": 22,
                                                                                         "b_p": None})
    assert not carved_won(a, al, 21)
    assert carved_won(a, al, None)


def test_a_county_no_campaign_person_holds_a_barony_of_is_created_for_the_rules_winner(monkeypatch):
    # the 1.20 path's 16 (c_kreva: every barony unheld, the land under 48499's control); "we create" (the director)
    from ck3_save_migrator import settlement as SR
    from ck3_save_migrator.rules.to_1_21 import _won_by_the_rule
    arena = SR.Arena(id="c_kreva", tier=2, parts=(SR.Part("b_kreva", None, 48499, required=True),), people={})
    monkeypatch.setattr(SR, "settle", lambda a: Allocation(arena="c_kreva", holder=48499, winner=48499, step="won",
                                                           rungs={48499: (1, 0, False, True)},
                                                           parts={"b_kreva": 48499}))
    assert _won_by_the_rule(_T({"c_kreva": arena}), "c_kreva") == 48499
    monkeypatch.setattr(SR, "settle", lambda a: Allocation(arena="c_kreva", holder=None, step="one"))
    assert _won_by_the_rule(_T({"c_kreva": arena}), "c_kreva") is None     # the rule gives no one: left to the game
    monkeypatch.setattr(SR, "settle", lambda a: Allocation(arena="c_kreva", holder=7, liege=48499, winner=48499,
                                                           step="b"))
    assert _won_by_the_rule(_T({"c_kreva": arena}), "c_kreva") is None     # another step: not this consumer's
    assert _won_by_the_rule(_T({}), "c_kreva") is None                      # no arena: left to the game


def test_the_settlement_winner_breaks_a_copied_countys_several_old_counts(monkeypatch):
    # unit 4 (3), c_verdun on the route: its campaign baronies came from c_bar (50042) and c_rethel (16837032); the
    # settling plan gave up ("no single old count"); the rule's winner 50042 now takes the plan's count
    from ck3_save_migrator import settlement as SR
    from ck3_save_migrator.transplant import settle_winner
    monkeypatch.setattr(SR, "settle", lambda a: Allocation(arena="c_verdun", holder=62017, liege=50042, winner=50042,
                                                           step="b"))
    assert settle_winner({"c_verdun": object()}, "c_verdun") == 50042
    assert settle_winner({"c_verdun": object()}, "c_other") is None       # no arena for the county
    assert settle_winner({}, "c_verdun") is None and settle_winner(None, "c_verdun") is None


# 0.6.135: a lone baron's moved barony is a "capital" only when it is the rule's capital of its county
def test_a_flagged_barony_is_a_capital_only_when_the_rule_takes_it_for_its_county():
    assert capital_class(True, "b_pingxiang", "b_yichun") == "baron only"   # b_yichun: c_yuanzhou's is b_pingxiang
    assert capital_class(True, "b_vienne", "b_vienne") == "capital"
    assert capital_class(True, None, "b_x") == "capital"                     # no rule capital: the reference's flag
    assert capital_class(False, "b_x", "b_x") == "baron only"                # the reference does not flag it


def test_the_rules_winner_takes_a_settled_county_from_the_plans_count_on_the_carved_ruling(monkeypatch):
    from ck3_save_migrator import settlement as SR
    # c_grosseto on the route: the plan gives it to 60575 (c_siena's count, b_montalcino); the rule gives it to Cnes
    # 57365 on the player's side, and 60575 keeps b_montalcino
    a, al = _carved([("b_grosseto", None, 57365, True), ("b_montalcino", 60575, 60575)], 57365,
                    {57365: (1, 1, False, True), 60575: (1, 0, False, False)},
                    {"b_grosseto": 57365, "b_montalcino": 60575})
    monkeypatch.setattr(SR, "settle", lambda arena: al)
    assert settle_won_over({"c_grosseto": a}, "c_grosseto", 60575, {57365, 60575}) == (57365, "the player's side")
    assert settle_won_over({"c_grosseto": a}, "c_grosseto", 57365, {57365}) is None      # the plan agrees
    assert settle_won_over({"c_grosseto": a}, "c_grosseto", 60575, {60575}) is None      # winner not campaign
    assert settle_won_over({}, "c_grosseto", 60575, {57365}) is None                    # no arena
    assert settle_won_over({"c_x": a}, "c_grosseto", 60575, {57365}) is None
    # a win on the capital's land alone, with the plan's count sitting there, leaves the county with him
    a2, al2 = _carved([("b_cap", None, 20, True), ("b_o", 21, 21)], 20,
                      {20: (1, 0, False, True), 21: (1, 0, False, False)}, {"b_cap": 20, "b_o": 21})
    monkeypatch.setattr(SR, "settle", lambda arena: al2)
    assert settle_won_over({"c_x": a2}, "c_x", 21, {20, 21}) is None
    # a step other than "won" is not this ruling's, even on rungs that would pass it
    monkeypatch.setattr(SR, "settle", lambda arena: Allocation(arena="c_grosseto", holder=57365, winner=57365,
                                                                 step="b", rungs=al.rungs, parts=al.parts))
    assert settle_won_over({"c_grosseto": a}, "c_grosseto", 60575, {57365, 60575}) is None


def test_a_copied_vassal_keeps_only_the_titles_no_plan_took_or_gave_away():
    out = {4344: 17046, 4236: 16938, 20393: 33095}.get                   # reference title -> output id
    # 110729's two counties, both won by campaign lords (x_drop): nothing left, his contract binds nothing
    assert titles_kept([4344, 4236], {17046, 16938}, {}, 110729, out) == []
    # one of them kept: he still holds a title
    assert titles_kept([4344, 4236], {17046}, {}, 110729, out) == [4236]
    # a plan gives a title to someone else without listing him as displaced (B1's duchies): gone too
    assert titles_kept([4344], set(), {4344: 33596804}, 110729, out) == []
    # a plan gives it to him: kept
    assert titles_kept([4344], set(), {4344: 110729}, 110729, out) == [4344]
    # no carried title at all (every one joined to the campaign's): nothing
    assert titles_kept([], set(), {}, 110729, out) == []


def test_a_copied_county_the_rule_says_a_campaign_lord_won_goes_to_him():
    won = Allocation(arena="c_anket", holder=10, winner=10, step="won")
    assert arena_won(won, {10, 20}, 110729) == 10                        # the reference ruler gives way
    assert arena_won(won, {10, 20}, None) == 10                          # the reference ruler is not one character
    assert arena_won(won, {20}, 110729) is None                          # the winner is not a campaign person
    assert arena_won(won, {10, 20}, 10) is None                          # the reference's holder is the winner himself
    for step in ("a", "b", "c", "one"):                                  # only "won" moves a copied county
        assert arena_won(Allocation(arena="c_x", holder=10, winner=10, step=step), {10}, 7) is None
    assert arena_won(Allocation(arena="c_x", holder=None, winner=None, step="won"), {10}, 7) is None
