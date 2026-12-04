"""Two of the settlement rule's orderings: the rungs' order, and which part a swap offers.

Written for the surviving mutants of the v0.6.192 sweep (M3, M9), from the rule as settlement.py's docstring states
it (the settlement design 2026-11-25__13-59-10, addendum G): the rungs are land, the player's side, the title above,
the required part's land, held land, territory -- in that order, each resolved alone; and the (a) swap offers the
part of the winner's that is closest to the required one.

The module decides and returns; it writes nothing (rule 1b).
"""
from __future__ import annotations

from ck3_save_migrator import settlement as S


def test_the_players_side_outranks_holding_the_title_above():
    """CONSEQUENCE: 6 (behaviour) -- the rungs are contested in the order the rule names, side before title above.

    Who wins a county is decided by the first rung that is not a tie, so the order *is* the rule. With the two rungs
    swapped, the campaign's own character loses counties he would win, to whoever holds the new duchy: a different
    settlement of every arena where the two disagree, with a reason line that still names the player's side.
    """
    people = {10: S.Person(10, 2, side=S.PLAYER),               # the player, equal land, does not hold the duchy
              11: S.Person(11, 2, holds_above=True)}            # a stranger who holds the title above the arena
    arena = S.Arena("x", 2, (S.Part("p0", None, 10), S.Part("p1", None, 11)), people)
    out = S.settle(arena)
    assert (out.winner, out.holder) == (10, 10)
    assert "the player's side" in out.reasons[0]


def test_a_swap_offers_the_part_of_the_winners_that_is_closest_to_the_required_one():
    """CONSEQUENCE: 6 (behaviour) -- (a) exchanges the required part for the closest part the winner holds in the arena.

    The holder of the required part is kept whole by giving him something comparable; offered the farthest part
    instead, the exchange hands him the least like what he had, which is what ``distance`` exists to prevent.
    """
    def distance(a: S.Part, b: S.Part) -> float:
        return {"p_near": 1.0, "p_far": 9.0}[b.id]

    people = {10: S.Person(10, 2), 11: S.Person(11, 2), 77: S.Person(77, 1, liege=11)}
    parts = (S.Part("p_req", 77, 11, required=True), S.Part("p_near", 10, 10), S.Part("p_far", 10, 10))
    out = S.settle(S.Arena("x", 2, parts, people), distance)
    assert out.step == "a" and out.winner == 10
    assert out.exchanges == [(77, "p_req", "p_near")]
    assert out.parts["p_near"] == 77 and out.parts["p_req"] == 10
