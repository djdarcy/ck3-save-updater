"""Keep it in the family: who takes a new barony an update carried with an outside ruler.

The settlement design's addenda K and L (djdarcy, 2026-11-26, confirmed 03:1x: "Yeah I think just going from spouse,
children, relatives, is a simple system for trying to "keep it in the family"?"; "And your last rule of "else the
county's count" is a perfect fallback."; the non-heir child first: "Sounds good"). The director's scope (2026-11-28):
a barony NEW to the save, carried with a reference character who rules land elsewhere, inside a county someone else
holds. Campaign people's own cross-county baronies are not this (djdarcy, 2026-10-25: his campaign uses them on
purpose), and a fresh 1.21 save has such a barony too (b_canterbury).

The order is closed: his spouse, then a child who is not his primary heir, then the primary heir, then other
relatives (siblings, then parents), then the county's count. Each candidate must be in the save, alive, an adult,
landless, able to hold under the realm's gender law, and not of a theocratic government. The new holder becomes the
count's vassal. This module only decides; the transplant writes.
"""
from __future__ import annotations

from dataclasses import dataclass

ADULT_AGE = 16          # common/defines/00_defines.txt: MALE_ADULT_AGE = 16, FEMALE_ADULT_AGE = 16 (1.21.0.3)


@dataclass(frozen=True)
class Kin:
    """A candidate as the save shows him."""
    id: int
    in_save: bool               # written in the output (a carried character, not a campaign person)
    alive: bool
    birth: tuple[int, int, int] | None
    female: bool
    landless: bool              # holds no title after every plan
    theocratic: bool            # his government is a theocracy


def order(spouses: list[int], children: list[int], heir: int | None, siblings: list[int],
          parents: list[int]) -> list[tuple[int, str]]:
    """The candidates in the closed order, each with the step that names him; a person named twice keeps his first
    step. A child who is not the primary heir comes before the one who is (the heir brings the barony straight back
    to the outside line)."""
    out = [(s, "his spouse") for s in spouses]
    out += [(c, "a child, not his primary heir") for c in children if c != heir]
    out += [(c, "his primary heir") for c in children if c == heir]
    out += [(s, "a sibling") for s in siblings] + [(p, "a parent") for p in parents]
    seen: set[int] = set()
    return [(i, step) for i, step in out if not (i in seen or seen.add(i))]


def age(birth: tuple[int, int, int] | None, today: tuple[int, int, int]) -> int | None:
    if birth is None:
        return None
    y = today[0] - birth[0]
    return y - 1 if (today[1], today[2]) < (birth[1], birth[2]) else y


def why_not(k: Kin, today: tuple[int, int, int], gender_law: str | None) -> str | None:
    """None when ``k`` may take the barony; otherwise the reason he is passed over."""
    if not k.in_save:
        return "not in the updated save"
    if not k.alive:
        return "not living"
    a = age(k.birth, today)
    if a is None or a < ADULT_AGE:
        return f"not an adult ({a})" if a is not None else "no birth date"
    if not k.landless:
        return "holds land of his own"
    if k.theocratic:
        return "of a theocratic government"
    if gender_law == "male_only_law" and k.female:
        return "the realm's law lets only men hold land"
    if gender_law == "female_only_law" and not k.female:
        return "the realm's law lets only women hold land"
    return None


def choose(cands: list[tuple[int, str]], kin: dict[int, Kin], today: tuple[int, int, int],
           gender_law: str | None) -> tuple[int | None, str, list[tuple[int, str, str]]]:
    """(the chosen candidate or None, the step that chose him or "the county's count", the candidates passed over
    with their step and reason)."""
    passed = []
    for i, step in cands:
        k = kin.get(i)
        reason = "not in the updated save" if k is None else why_not(k, today, gender_law)
        if reason is None:
            return i, step, passed
        passed.append((i, step, reason))
    return None, "the county's count", passed
