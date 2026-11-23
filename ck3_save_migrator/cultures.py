"""A living person's culture, as the game resolves it: their own ``culture=``, else their house head's.

The game writes a living character's ``culture=`` only when it differs from the culture of the head of the
character's house, and restores it from that head on load (E10, 2026-11-21: no exception in five saves the game
wrote). Three places read that rule: lint (who cannot resolve), R51's carry (what each person resolves to, in our save
and in the references) and the transplant (what a house head's culture is, in the reference and in the save). They
share this module (the consolidate goal's X6).

Where a head is looked up is the one real difference between them, and it is a parameter: a house head is not always
living (6 houses in the 1.8 original, 7 in a fresh 1.21 game, have a head outside ``living``), so which character
sections are searched changes the answer for those houses. Each caller passes what it has always searched.
"""
from __future__ import annotations

import re

from . import gamestate as gs

ALL_CHARACTERS = ("living", "dead_unprunable", "characters/dead_prunable")   # R51's carry
LIVING_AND_UNPRUNABLE = ("living", "dead_unprunable")                        # the transplant

_CULTURE = re.compile(rb"\n\tculture=(\d+)")
_HOUSE = re.compile(rb"\n\tdynasty_house=(\d+)")
_HEAD = re.compile(rb"head_of_house=(\d+)")


def _entries(g: bytes, path: str):
    """The keyed entries of the block at ``path`` (nothing when it is absent); a repeated key is yielded once, the
    first (1.20 writes every ``dead_unprunable`` entry twice, byte-identical)."""
    try:
        blk = gs.locate(g, path)
    except gs.GamestateError:
        return
    seen = set()
    for e in gs.iter_entries(g, *blk.body):
        if e.key and e.key not in seen:
            seen.add(e.key)
            yield e


def own_culture(g: bytes, e) -> bytes | None:
    """The character's own ``culture=`` (None when the game left it to the house head, or ``e`` is None)."""
    m = _CULTURE.search(g[e.open:e.close]) if e is not None else None
    return m.group(1) if m else None


class Cultures:
    """The culture index of one gamestate: house -> head, the characters a head is looked up in, and each living
    person's effective culture. Keys are the file's own (bytes)."""

    def __init__(self, g: bytes, heads_from: tuple[str, ...] = ALL_CHARACTERS):
        self.g = g
        self.living = {e.key: e for e in _entries(g, "living")}
        self.heads: dict[bytes, bytes | None] = {}           # house -> its head, None when it has none
        for e in _entries(g, "dynasties/dynasty_house"):
            m = _HEAD.search(g[e.open:e.close])
            self.heads[e.key] = m.group(1) if m else None
        self.chars: dict[bytes, object] = {}                  # where a head is looked up: the first section wins
        for sec in heads_from:
            for e in (self.living.values() if sec == "living" else _entries(g, sec)):
                self.chars.setdefault(e.key, e)

    def house(self, e) -> bytes | None:
        m = _HOUSE.search(self.g[e.open:e.close])
        return m.group(1) if m else None

    def head_culture(self, house: bytes) -> bytes | None:
        """The own culture of ``house``'s head; None when the house is unknown, has no head, its head is not in the
        sections searched, or the head has no ``culture=``."""
        head = self.heads.get(house)
        return own_culture(self.g, self.chars.get(head)) if head is not None else None

    def of(self, e) -> tuple[bytes | None, str, bytes | None]:
        """(culture or None, how, house) for the living character ``e``. ``how``: "own"; "head" (resolved from the
        house head); or why it does not resolve: "no house", "house missing" (not in the house database), "no head",
        "head missing" (not in the sections searched), "head has none"."""
        c = own_culture(self.g, e)
        h = self.house(e)
        if c is not None:
            return c, "own", h
        if h is None:
            return None, "no house", None
        if h not in self.heads:
            return None, "house missing", h
        head = self.heads[h]
        if head is None:
            return None, "no head", h
        he = self.chars.get(head)
        if he is None:
            return None, "head missing", h
        hc = own_culture(self.g, he)
        return (hc, "head", h) if hc is not None else (None, "head has none", h)


def effective_culture(g: bytes, *, heads_from: tuple[str, ...] = ALL_CHARACTERS
                      ) -> dict[bytes, tuple[bytes | None, str, bytes | None]]:
    """Every living person -> (culture or None, how, house), in the file's order (see ``Cultures.of``)."""
    cu = Cultures(g, heads_from)
    return {k: cu.of(e) for k, e in cu.living.items()}
