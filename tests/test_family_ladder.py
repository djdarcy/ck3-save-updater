"""Addenda K and L (the settlement DWP): the family ladder's order and its conditions, closed by djdarcy on 2026-11-26:
spouse, then a child who is not the primary heir, then the heir, then other relatives, then the county's count; each
candidate in the save, alive, adult, landless, able to hold under the realm's gender law, not theocratic."""
from ck3_save_migrator import family_ladder as FL

TODAY = (987, 10, 27)


def kin(i, born=(950, 1, 1), female=False, **kw):
    base = dict(in_save=True, alive=True, birth=born, female=female, landless=True, theocratic=False)
    base.update(kw)
    return FL.Kin(i, **base)


def test_the_order_is_spouse_then_a_non_heir_child_then_the_heir_then_siblings_then_parents():
    order = FL.order(spouses=[1], children=[10, 11], heir=10, siblings=[20], parents=[30])
    assert order == [(1, "his spouse"), (11, "a child, not his primary heir"), (10, "his primary heir"),
                     (20, "a sibling"), (30, "a parent")]
    # a person named twice keeps his first step
    assert FL.order(spouses=[1], children=[], heir=None, siblings=[1], parents=[]) == [(1, "his spouse")]


def test_the_first_candidate_who_qualifies_takes_it_and_the_others_are_named_with_their_reason():
    cands = FL.order(spouses=[1], children=[10, 11], heir=10, siblings=[], parents=[])
    k = {1: kin(1, alive=False), 11: kin(11, born=(980, 1, 1)), 10: kin(10)}
    pick, step, passed = FL.choose(cands, k, TODAY, None)
    assert (pick, step) == (10, "his primary heir")
    assert passed == [(1, "his spouse", "not living"), (11, "a child, not his primary heir", "not an adult (7)")]


def test_each_condition_passes_a_candidate_over():
    for k, reason in ((kin(1, in_save=False), "not in the updated save"),
                      (kin(1, landless=False), "holds land of his own"),
                      (kin(1, theocratic=True), "of a theocratic government"),
                      (kin(1, birth=None), "no birth date")):
        assert FL.why_not(k, TODAY, None) == reason
    # adulthood is 16 (the game's defines): 16 on the day qualifies, 15 does not
    assert FL.why_not(kin(1, born=(971, 10, 27)), TODAY, None) is None
    assert FL.why_not(kin(1, born=(971, 10, 28)), TODAY, None) == "not an adult (15)"


def test_the_realms_gender_law_decides_who_may_hold():
    assert FL.why_not(kin(1, female=True), TODAY, "male_only_law") == "the realm's law lets only men hold land"
    assert FL.why_not(kin(1, female=False), TODAY, "female_only_law") == "the realm's law lets only women hold land"
    for law in ("male_preference_law", "equal_law", "female_preference_law", None):
        assert FL.why_not(kin(1, female=True), TODAY, law) is None


def test_nobody_qualifying_leaves_it_to_the_countys_count():
    pick, step, passed = FL.choose([(1, "his spouse")], {1: kin(1, landless=False)}, TODAY, None)
    assert (pick, step) == (None, "the county's count") and passed == [(1, "his spouse", "holds land of his own")]
    assert FL.choose([], {}, TODAY, None)[:2] == (None, "the county's count")
