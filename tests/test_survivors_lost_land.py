"""R55's claim writing, where the title already has claimants: the places the claim text must land.

Written for the surviving mutants of the v0.6.192 sweep (M77, M81, M78), from the contract alone: a claim is written
on both sides, the title side as a list of claimant ids, and a game-written save keeps exactly one ``claim=`` key per
title entry (lost_land's docstring; lint's "a claim is written on both sides"). The existing tests cover the title
with no claimant list; these cover the title that has one.

Nothing here writes a file: ``pressed_claims`` returns the gamestate it would write (rule 1b).
"""
from __future__ import annotations

import re

from ck3_save_migrator import translate as T
from ck3_save_migrator.lost_land import pressed_claims
from tests.test_lost_land import save


def title_body(g: bytes, tid: int) -> bytes:
    e = dict(T.entries(g, "landed_titles/landed_titles"))[tid]
    return g[e.open:e.close]


def claim_lists(g: bytes, tid: int) -> list[set[bytes]]:
    """The claimant id sets of every ``claim={ ... }`` list in the title's entry, in the save's order."""
    return [set(m.split()) for m in re.findall(rb"\n\tclaim=\{([\d\s]*)\}", title_body(g, tid))]


def test_the_player_joins_the_claimant_list_the_title_already_has():
    """CONSEQUENCE: 8 (safety) -- the player's id is written inside the title's claimant list, between its braces.

    A title someone else already claims keeps that claimant and gains the player; an id written past the list's
    closing brace is a bare token in the title entry, which is a malformed save.
    """
    g = save(title_claims={10: "9"})                      # character 9 already claims title 10; the player (7) does not
    r = pressed_claims(g, 7, [10])
    assert r.added == [10] and not r.not_written
    assert claim_lists(r.gamestate, 10) == [{b"9", b"7"}]
    # and nothing of the player's id is loose in the entry, outside a list
    assert re.sub(rb"\n\tclaim=\{[\d\s]*\}", b"", title_body(r.gamestate, 10)).count(b"7") == 0


def test_a_title_that_already_has_claimants_never_gets_a_second_claim_list():
    """CONSEQUENCE: 7 (safety) -- one ``claim=`` key per title entry, however many claimants it gains.

    Two ``claim=`` keys in one entry is a duplicate key: the game reads one of them, so the claim recorded on the
    character's side has no match on the title's and the save is half written.
    """
    g = save(title_claims={10: "9", 11: "9 12"})
    r = pressed_claims(g, 7, [10, 11])
    assert r.added == [10, 11]
    for tid, before in ((10, {b"9"}), (11, {b"9", b"12"})):
        assert title_body(r.gamestate, tid).count(b"claim=") == 1, tid
        assert claim_lists(r.gamestate, tid) == [before | {b"7"}]


# --- the report's rows -------------------------------------------------------------------------------------------
def test_a_refusal_that_stops_everything_is_the_whole_report():
    """CONSEQUENCE: 4 (behaviour) -- every title asked for is accounted for exactly once, in ``added``, ``already`` or
    ``not_written`` (the director's ruling on M78, 2026-12-04: nothing is dropped silently).

    The alive_data refusal adds its rows to those gathered before it: a title that does not exist keeps its own
    reason beside the titles the claim could not be written for.
    """
    g = save(alive=False)                                 # the player has no alive_data: no claim can be written
    r = pressed_claims(g, 7, [10, 99])                    # 99 is no title of this save
    assert not r.added and not r.already
    assert r.not_written == [(99, "no such title"), (10, "the player has no alive_data")]
    assert r.gamestate == g
