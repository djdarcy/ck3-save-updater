"""Unit 4, consumer (1a): the settling plan's capital baron takes the settlement rule's ladder instead of "landless at
the new count's court" (E45: the route's 31 dropped contracts), but only where the rule and the plan agree on the
contest and on the capital. The wiring is checked on the route (the pair, the land check); this pins the decision."""
from ck3_save_migrator.settlement import Allocation
from ck3_save_migrator.transplant import capital_baron_ladder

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
