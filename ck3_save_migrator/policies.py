"""Where the tool takes a value from when the campaign and the new version's game could each supply it.

Each entry is a decision a rule makes today, named, with the side it takes (the consolidate goal's X8). Nothing here
changes what a rule does: the registry exists so the decisions can be read in one place, and docs/policies.md lists
them (a test keeps the two in step). Two of them disagree on the same two counties: R12 gives c_sobrarbe and
c_huesca their holder's rite, from the campaign, while R52 gives them a culture from the new game (track row E14;
which side both should take is an open decision, and no default changed here).

``takes`` is one of the poles of ``choices.PREFERENCE`` (``mygame``: what the campaign had; ``newgame``: what the new
version's own game sets up), or a short phrase when the decision is not on that axis.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    name: str
    rule: str
    what: str              # the value decided, in a player's words
    takes: str             # "mygame", "newgame", or a phrase for a decision off that axis
    how: str               # what exactly it takes
    chosen_by: str = ""    # how a player can choose otherwise ("" when they cannot yet)
    question: str = ""     # the question it asks: a kind in choices.KINDS ("" when it asks none)


POLICIES = (
    Policy("county-rite", "R12", "a county with no rite (1.8.1 left two without one)", "mygame",
           "the county holder's rite, else the player's"),
    Policy("county-culture", "R52", "a county with no culture (the same two counties)", "newgame",
           "the 1.21 reference's culture for that county"),
    Policy("person-culture", "R51", "a person whose culture cannot resolve (no culture, and a house with no head)",
           "newgame", "the same person's culture in the reference: the 1.20 one the transplant copied them from "
                      "first, then the 1.21 one"),
    Policy("title-type", "R38", "a title type the game's conversion left empty", "newgame",
           "what decides that type in a fresh 1.21 game"),
    Policy("province-size", "R40", "a province's size", "the larger",
           "a fresh 1.21 game's size where it is larger; never lowered"),
    Policy("resource-district", "R46", "a province whose old resource building has a district, while the game "
           "placed another one in its slot", "a question", "minor: the old building as a small one inside the "
           "game's district", "--auto resources=keep|minor|replace (mygame: replace, newgame: keep)", question="resources"),
    Policy("new-duchies", "R50, R14", "counties still in an old duchy while a duchy the current game added has none",
           "a question", "fix: moved into the new duchy, as a fresh game has them; the duchy goes to the old duke "
           "when he held the old duchy and all its counties in your realm (B1); a county a fresh game puts in another "
           "duchy your save has moves there too (B4)",
           "--auto duchies=fix|leave (both poles leave them)", question="duchies"),
    Policy("lost-land", "R55", "land your realm held in your last 1.20 save that someone outside it holds after the "
           "repairs", "a question", "accommodating: a pressed claim on its county, written on both sides of the claim",
           "--auto lost_land=strict|accommodating (mygame: accommodating, newgame: strict)", question="lost_land"),
    Policy("lost-buildings", "R41, R42", "a holding whose carried districts are more than its settlement size gives "
           "room for", "a question", "grow: the settlement's size is raised to the lowest level that holds them all, "
           "and never lowered. Strict keeps the size and each old building's first replacement only, and names the "
           "rest as lost",
           "--auto lost_buildings=strict|grow (mygame: grow, newgame: strict)", question="lost_buildings"),
)


def questions() -> dict[str, tuple[str, ...]]:
    """Each question an update can ask -> the rules that ask it, in the order the decisions are listed. The plan
    reads this to say, before a run, which questions its rules will ask; nothing else lists them."""
    return {p.question: tuple(r.strip() for r in p.rule.split(",")) for p in POLICIES if p.question}
