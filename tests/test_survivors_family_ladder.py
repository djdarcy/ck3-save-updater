"""The family ladder's one surviving mutant: a candidate the updated save does not hold.

Written for M47 of the v0.6.192 sweep, from the contract in family_ladder.py's docstring: "Each candidate must be in
the save, alive, an adult, landless, able to hold under the realm's gender law, and not of a theocratic government."
A name read from a character's ``family_data`` may belong to nobody in the output (a relative the update did not
carry), and ``choose`` is given no Kin record for him at all.

The module decides and returns; it writes nothing (rule 1b).
"""
from __future__ import annotations

from ck3_save_migrator import family_ladder as FL
from tests.test_family_ladder import TODAY, kin


def test_a_candidate_with_no_record_in_the_updated_save_is_passed_over():
    """CONSEQUENCE: 6 (behaviour) -- a candidate the save holds nothing about is never chosen, and says why.

    ``family_data`` names relatives the update need not have carried. Made the holder of a barony, such an id is a
    title held by a character the save does not define: the ladder's own first condition, and the one case where the
    reason cannot come from ``why_not`` because there is nothing to ask.
    """
    cands = FL.order(spouses=[1], children=[10], heir=None, siblings=[], parents=[])
    pick, step, passed = FL.choose(cands, {10: kin(10)}, TODAY, None)      # nothing is known about 1
    assert (pick, step) == (10, "a child, not his primary heir")
    assert passed == [(1, "his spouse", "not in the updated save")]
