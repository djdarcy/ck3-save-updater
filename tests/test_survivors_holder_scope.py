"""Which characters a scope names: the words that are scopes, and the words that are lookups.

Written for the surviving mutants of the v0.6.192 sweep (M51, M56, M60), from holder_scope.py's own docstring (the
scope grammar) and the repair-artifacts design (2026-11-29__19-26-17, section 4 item 2): a scope word is the whole
word and nothing after it, a number after ``dynasty`` is a dynasty's id only where a dynasty has it, and a house is
shown by the name the player gave it.

Nothing here writes a file: ``resolve`` reads a gamestate and returns a set of ids (rule 1b).
"""
from __future__ import annotations

import pytest

from ck3_save_migrator import holder_scope as H
from ck3_save_migrator.characters import CharacterIndex
from tests.test_edit_repair_artifacts import world
from tests.test_translate import gamestate


def test_a_scope_word_with_anything_after_it_is_not_that_scope():
    """CONSEQUENCE: 7 (safety) -- only the bare word ``all`` is every artifact in the save.

    ``all`` names no holders, so every edit it reaches applies to the whole save. A scope the tool does not
    recognise must be refused with the list of scopes, never widened to everything: the player who typed a word too
    many meant one holder, and would be told nothing before the edit ran.
    """
    g = world()
    ix = CharacterIndex(g)
    assert H.resolve(g, ix, "all").holders is None                  # the control: the bare word is the all scope

    for typed in ("all artifacts", "all 41"):
        with pytest.raises(H.ScopeError) as exc:
            H.resolve(g, ix, typed)
        assert "a scope is one of" in str(exc.value), typed


def test_a_number_after_dynasty_is_a_dynasty_id_only_where_a_dynasty_has_it():
    """CONSEQUENCE: 6 (behaviour) -- a number no dynasty answers to is read as a character, as the grammar says.

    ``dynasty <character | id>``: a number is first a dynasty's id, and otherwise the character of that id, whose
    dynasty the scope then names. Taken as a dynasty id regardless, the scope names nobody at all, and an edit for a
    whole dynasty runs over an empty set while reporting the number back as if it had been understood.
    """
    g = world()
    ix = CharacterIndex(g)
    assert H.resolve(g, ix, "dynasty 1").holders == frozenset({40, 41, 50, 99})   # dynasty 1: houses 7 and 8

    scope = H.resolve(g, ix, "dynasty 51")        # no dynasty 51: character 51, of house 9, of dynasty 2
    assert scope.holders == frozenset({51, 52, 98})
    assert "the dynasty of 51" in scope.label


# --- the name a house is matched and shown by -------------------------------------------------------------------
def test_a_house_answers_to_the_name_the_player_gave_it_over_the_games_own():
    """CONSEQUENCE: 4 (behaviour) -- ``localized_name`` (a name the player gave a house) is the name shown for it.

    The name is both the label of a scope and one of the forms ``find_house`` matches on, so with the game's key
    winning, a player who renamed his house is told about a house he does not recognise and the name he knows it by
    is no longer the one shown back to him.
    """
    g = gamestate(houses='600={\n\tlocalized_name="Scarcity"\n\tname="dynn_Kildare"\n\tdynasty=1\n}\n'
                         '700={\n\tname="dynn_Kildare"\n\tdynasty=1\n}\n')
    table = H.houses(g, CharacterIndex(g))
    assert table[600] == (1, "Scarcity")
    assert table[700] == (1, "dynn_Kildare")      # the control: with no given name, the game's own is shown
