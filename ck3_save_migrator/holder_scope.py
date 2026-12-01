"""Which characters a scope names, for an edit that acts on many holders at once (``repair-artifacts`` first).

A scope is one of::

    all                        everything, whoever holds it (the edit decides what that means for it)
    outside                    every living character outside the player's realm
    realm                      the realm's rulers and everyone employed at their courts, the player included
    mine                       the player alone
    <character>                one living character: an id, or a first name and what narrows it
    house <character | id>     every living member of a house: a number is the house's id
    dynasty <character | id>   every living member of every house of a dynasty: a number is the dynasty's id

The realm's rulers are ``land.Land.realm()``: the player and everyone a vassal contract or a primary title's de facto
liege leads up to him from, read by holder (EMERGING-TRACK E15). A courtier is a living character whose
``court_data={ employer= }`` names one of those rulers; a guest (``host`` alone) is not. A dead character is in no
scope but ``all``. A character is found by ``characters.resolve_character``, the editor's own lookup.

Design: 2026-11-29__19-26-17__dev-workflow-process__the-repair-artifacts-edit.md (section 4, item 2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import gamestate as gs
from . import translate as T
from .characters import CharacterError, CharacterIndex, resolve_character
from .names import norm

SCOPES = ("all", "outside", "realm", "mine", "<character>", "house <character | id>", "dynasty <character | id>")
_PLAYED = re.compile(rb"currently_played_characters=\{\s*(\d+)")      # the same reading as land.Land.player
_COURT = re.compile(rb"\n\tcourt_data=\{")
_EMPLOYER = re.compile(rb"\n\t\temployer=(\d+)")
_HOUSE = re.compile(rb"(?m)^\tdynasty_house=(\d+)")


class ScopeError(ValueError):
    """A scope that names nothing the tool can find: the message lists the scopes."""


@dataclass(frozen=True)
class Scope:
    word: str                               # "all", "outside", "realm", "mine", "character", "house", "dynasty"
    holders: frozenset | None               # the character ids in scope; None for ``all``
    label: str                              # one phrase naming it, for the edit's target line

    def holds(self, owner: int | None) -> bool:
        return self.holders is None or (owner is not None and owner in self.holders)


def _valid() -> str:
    return "a scope is one of: " + ", ".join(SCOPES)


def _player(g: bytes) -> int:
    m = _PLAYED.search(g)
    if not m:
        raise ScopeError("this save names no played character (currently_played_characters), so it has no 'mine', "
                         "'realm' or 'outside'")
    return int(m.group(1))


def _who(ix: CharacterIndex, cid: int) -> str:
    return f"{cid} {ix.shown(ix.first_names.get(cid, '')) or '?'}"


def employers(g: bytes, ix: CharacterIndex) -> dict[int, int]:
    """living character -> the ruler at whose court he is employed (``court_data={ employer= }``)."""
    out = {}
    for cid, e in ix.living.items():
        m = _COURT.search(g, e.open, e.close)
        if not m:
            continue
        close = gs.match_brace(g, m.end() - 1, e.close + 1)
        em = _EMPLOYER.search(g, m.end() - 1, close)
        if em:
            out[cid] = int(em.group(1))
    return out


def houses_of_living(g: bytes, ix: CharacterIndex) -> dict[int, int]:
    """living character -> his house (``dynasty_house=``)."""
    out = {}
    for cid, e in ix.living.items():
        m = _HOUSE.search(g, e.open, e.close)
        if m:
            out[cid] = int(m.group(1))
    return out


def houses(g: bytes, ix: CharacterIndex) -> dict[int, tuple[int | None, str]]:
    """house -> (its dynasty, its name), from the house entry's own ``dynasty=`` and its ``localized_name=`` (a
    name the player gave), else its ``name=`` or ``key=`` as the game shows it; "" when it has none."""
    out: dict[int, tuple[int | None, str]] = {}
    for hid, e in T.entries(g, "dynasties/dynasty_house"):
        own = {c.key: g[c.value_start:c.value_end] for c in gs.iter_children(g, e.open + 1, e.close)
               if c.block is None and c.key in (b"dynasty", b"localized_name", b"name", b"key")}
        d = own.get(b"dynasty", b"")
        loc = own.get(b"localized_name", b"").strip(b'"').decode("utf-8", "replace")
        key = (own.get(b"name") or own.get(b"key") or b"").strip(b'"').decode("utf-8", "replace")
        out[hid] = (int(d) if d.isdigit() else None, loc or ix.shown(key))
    return out


def realm_members(g: bytes, ix: CharacterIndex) -> tuple[frozenset, int]:
    """(the realm's rulers and their courtiers, how many rulers): the player's realm as ``realm`` reads it."""
    from .land import Land
    rulers = {int(c) for c in Land(g).realm() if c.isdigit()}
    courtiers = {c for c, emp in employers(g, ix).items() if emp in rulers}
    return frozenset(rulers | courtiers), len(rulers)


def find_house(g: bytes, ix: CharacterIndex, text: str) -> int:
    """A house by its id or its name, for an edit that names one: a number that is a house's id; else the name the
    game shows, the name a player gave it (``localized_name``) or its key with or without the ``dynn_`` prefix.
    Accents and case never matter. No house, or more than one of that name, is refused with the candidates."""
    words = " ".join(str(text).split())
    if not words:
        raise ScopeError("name a house: its id, or its name")
    table = houses(g, ix)
    if words.isdigit():
        if int(words) in table:
            return int(words)
        raise ScopeError(f"no house has the id {words}")
    want = norm(words)
    found = []
    for hid, (_, shown) in table.items():
        forms = ix._forms(ix.houses.get(str(hid), ""), prefixed=True) | ({norm(shown)} if shown else set())
        if want in forms:
            found.append(hid)
    if len(found) == 1:
        return found[0]
    if not found:
        raise ScopeError(f"no house answers to {words!r} (a house's id, or its name as the game shows it)")
    lines = [f"  house {h} {table[h][1]}, of dynasty {table[h][0] if table[h][0] is not None else '?'}"
             for h in sorted(found)[:10]]
    if len(found) > 10:
        lines.append(f"  ... and {len(found) - 10} more")
    raise ScopeError(f"{words!r} names {len(found)} houses; give the id:\n" + "\n".join(lines))


def _character(g: bytes, ix: CharacterIndex, text: str) -> int:
    try:
        return resolve_character(g, text, ix).id
    except CharacterError as exc:
        raise ScopeError(f"{exc}\n{_valid()}") from None


def resolve(g: bytes, ix: CharacterIndex, text: str) -> Scope:
    """The scope a player typed, as the set of character ids it names. A first word that is not a scope word is
    taken as a character; when no character answers to it either, the error names the valid scopes."""
    words = " ".join(str(text).split())
    if not words:
        raise ScopeError(f"name a scope; {_valid()}")
    head, _, rest = words.partition(" ")
    word = head.lower()
    if word == "all" and not rest:
        return Scope("all", None, "every artifact in the save")
    if word in ("mine", "realm", "outside") and not rest:
        pid = _player(g)
        if word == "mine":
            return Scope("mine", frozenset({pid}), f"{_who(ix, pid)}'s own")
        inside, n_rulers = realm_members(g, ix)
        if word == "realm":
            return Scope("realm", inside, f"the realm of {_who(ix, pid)} ({n_rulers:,} rulers and their courtiers)")
        return Scope("outside", frozenset(set(ix.living) - inside), f"outside the realm of {_who(ix, pid)} "
                                                                    "(the living)")
    if word in ("house", "dynasty"):
        if not rest:
            raise ScopeError(f"'{word}' needs a character or an id after it; {_valid()}")
        table = houses(g, ix)
        house_of = houses_of_living(g, ix)
        via = ""
        if word == "house":
            if rest.isdigit() and int(rest) in table:
                hid = int(rest)
            else:
                try:
                    cid = _character(g, ix, rest)
                except ScopeError as no_character:
                    try:                                   # not a character: a house's own name ("house Kildare")
                        cid, hid = None, find_house(g, ix, rest)
                    except ScopeError as no_house:
                        if "names" in str(no_house):       # several houses of that name: that is the useful answer
                            raise ScopeError(f"{no_house}\n{_valid()}") from None
                        raise no_character from None
                if cid is not None:
                    if cid not in house_of:
                        raise ScopeError(f"{_who(ix, cid)} belongs to no house")
                    hid, via = house_of[cid], f", the house of {_who(ix, cid)}"
            members = frozenset(c for c, h in house_of.items() if h == hid)
            name = table.get(hid, (None, ""))[1]
            return Scope("house", members, f"house {hid}{(' ' + name) if name else ''}{via} (its living members)")
        if rest.isdigit() and any(d == int(rest) for d, _ in table.values()):
            did = int(rest)
        else:
            cid = _character(g, ix, rest)
            did = table.get(house_of.get(cid, -1), (None, ""))[0]
            if did is None:
                raise ScopeError(f"{_who(ix, cid)} belongs to no dynasty")
            via = f", the dynasty of {_who(ix, cid)}"
        its = {h for h, (d, _) in table.items() if d == did}
        members = frozenset(c for c, h in house_of.items() if h in its)
        return Scope("dynasty", members, f"dynasty {did}{via} (the living members of its {len(its):,} "
                                         f"house{'' if len(its) == 1 else 's'})")
    cid = _character(g, ix, words)
    return Scope("character", frozenset({cid}), f"{_who(ix, cid)}'s own")
