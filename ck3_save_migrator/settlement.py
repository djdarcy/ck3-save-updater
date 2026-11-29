"""Settlement: who holds a re-cut title, decided once (the settlement design, 2026-11-25__13-59-10, addenda A to G;
djdarcy's rule, approved 2026-11-25 20:54: "Alright we'll do it this way. Let's go.").

A map change makes a new title out of parts of old ones. This module decides, for one such title (an ARENA), who
holds it and its parts afterwards, and why. It knows nothing of any game: tiers are integers (a higher number is a
higher rank), people and parts are ids, and the part the holder must hold himself (the seat a game may require) is
data. A game adapter builds arenas from its saves and maps; consumers write what this returns.

Three stages, in order:

1. **Who is in.** The holders of the prior titles one tier up whose land the arena is made of, by land (each part
   says whose control it was under before). A part held from above, by the realm's own higher lord, is outside.
   New land brings nobody in. With no participant there is nothing to settle.
2. **The rungs**, each a contest resolved alone; only a tie passes to the next: more of the arena's land, counted by
   whose control it was under (vassals' holdings included; the player's side, his character then his house, wins a
   tie on this rung only); who holds the title above the arena on the new map; whose side held the required part's
   land. Then two tie steps (djdarcy, 2026-11-28: "If they can't then we should do the "held land" exactly for the
   reason of affecting the fewest existing people. If that still doesn't settle it then we can use the "territory"
   evaluation"): held land, the parts under his control that have a holder (a person sits there); territory, the
   prior titles of the arena's tier he controlled under the title above the arena on the new map. A tie through
   every rung is a named refusal.
3. **The holder of the required part, when he is not the winner**, kept whole by the first that applies: (a) a swap
   inside the arena with a part the winner already holds there, the closest match; (b) the arena under the winner,
   where the winner outranks the arena's tier and the holder had a liege before; (c) raised to hold the arena
   under the nearest ruler above him who outranks it, if he was in the earlier save (an independent stays
   independent). A ruler's primary title is never taken: where (c) is barred by that, a part the winner holds
   nearby (never a required one), else left and named. For a newcomer, the winner keeps the arena.

Always: nobody ends with fewer holdings than he had in the arena; no holder of the arena answers to someone of the
same tier or lower; every line carries its reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

PLAYER, HOUSE, NONE = 2, 1, 0                    # how close a person is to the player's side (character, house)
# The index of the required part's rung. It and the tie steps after it (held land, territory) are weak reasons: a
# win on one of them alone does not take a title from someone who already sits in it (the director's ruling for
# carved titles, 2026-11-27; the game adapter's consumers apply it)
CAPITAL_RUNG = 3


@dataclass(frozen=True)
class Part:
    """One part of the arena (a title one tier below it): who holds it before, whose control its land was under before
    (a participant one tier up, or None for new land), and whether the arena's holder must hold it himself."""
    id: str
    holder: int | None
    under: int | None
    required: bool = False


@dataclass(frozen=True)
class Person:
    id: int
    tier: int                                    # his primary title's tier
    liege: int | None = None                     # his liege before (None: independent)
    side: int = NONE                             # PLAYER, HOUSE or NONE
    holds_above: bool = False                    # he holds the title above the arena on the new map
    primary_is_arena: bool = False               # the arena's title is already his primary
    in_earlier: bool = True                      # he is in the player's earlier save (False: a newcomer)
    from_above: bool = False                     # he holds his part from above (the realm's own higher lord)
    nearby: tuple[str, ...] = ()                 # parts he holds near the arena, outside it, none required
    territory: int = 0                           # prior titles of the arena's tier he controlled under its new parent


@dataclass(frozen=True)
class Arena:
    id: str
    tier: int
    parts: tuple[Part, ...]
    people: dict                                 # id -> Person, everyone named by a part, and their lieges


@dataclass
class Allocation:
    arena: str
    holder: int | None                           # who holds the arena's title afterwards
    liege: int | None = None                     # the holder's liege, when this settlement sets it
    winner: int | None = None                    # who won the contest (may differ from the holder: (b), (c))
    parts: dict = field(default_factory=dict)    # part id -> holder afterwards
    exchanges: list = field(default_factory=list)  # (person, gave, got)
    reasons: list = field(default_factory=list)
    refusal: str | None = None
    rungs: dict = field(default_factory=dict)    # participant -> what he scored on each rung, for the report
    ranks: list = field(default_factory=list)    # (person, tier before, tier after): who now holds a higher title
    step: str = ""                               # which stage or ladder step decided it: "one", "a", "b", "c", ...


# The dial (addendum G: one line, strict, assumed, heuristic, forced). A mode sets the rungs' order and each rung's
# handicap. Only the default is built; asking for another says so instead of guessing.
MODES = {
    "assumed": {"rungs": ("land", "player's side", "title above", "required part's land", "held land", "territory"),
                "handicap": {"player's side": "wins a tie on the land rung only"}},
    "strict": None,
    "heuristic": None,
    "forced": None,
}


def _distance_default(a: Part, b: Part) -> float:
    return 0.0


def settle(arena: Arena, distance: Callable[[Part, Part], float] = _distance_default,
           mode: str = "assumed") -> Allocation:
    """The settlement of one arena. ``distance`` measures how close two parts are in what was built on them; the
    closest is offered in a swap. ``mode`` is the dial's stop; only "assumed" is built."""
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}: one of {', '.join(MODES)}")
    if MODES[mode] is None:
        raise NotImplementedError(f"mode {mode!r} is not built; only 'assumed' is")
    people = arena.people
    out = Allocation(arena.id, None, parts={p.id: p.holder for p in arena.parts})
    req = next((p for p in arena.parts if p.required), None)

    # 1. who is in. A required part held from above (by the realm's own higher lord) puts the arena outside the
    # contest: left as it is (the settlement design, addendum S)
    if req is not None and req.holder is not None and people.get(req.holder, Person(req.holder, 0)).from_above:
        out.step = "one"
        out.reasons.append(f"{req.id} is held from above by {req.holder}: left as it is")
        return out
    stake: dict[int, int] = {}
    for p in arena.parts:
        if p.under is None:
            continue
        holder = people.get(p.holder)
        if holder is not None and holder.from_above:
            continue
        stake[p.under] = stake.get(p.under, 0) + 1
    if not stake:
        out.step = "one"
        out.reasons.append("no prior holder one tier up: nothing to settle")
        return out

    # 2. the rungs
    held: dict[int, int] = {}                    # held land: his controlled parts a person sits on
    for p in arena.parts:
        if p.under in stake and p.holder is not None and not people.get(p.holder, Person(p.holder, 0)).from_above:
            held[p.under] = held.get(p.under, 0) + 1

    def rungs(pid: int) -> tuple:
        who = people.get(pid, Person(pid, 0))
        return (stake[pid], who.side, who.holds_above, req is not None and req.under == pid, held.get(pid, 0),
                who.territory)
    out.rungs = {pid: rungs(pid) for pid in stake}
    order = sorted(stake, key=lambda pid: (rungs(pid), -pid), reverse=True)
    if len(order) > 1 and rungs(order[0]) == rungs(order[1]):
        out.step = "refusal"
        out.refusal = f"tie on every rung between {order[0]} and {order[1]}"
        out.reasons.append(out.refusal)
        return out
    win = order[0]
    out.winner = out.holder = win
    out.reasons.append(f"{win} wins: {_why(rungs(win), rungs(order[1]) if len(order) > 1 else None)}")
    if req is None or req.holder is None or req.holder == win:
        out.step = "won"
        if req is not None:
            out.parts[req.id] = win
        return out

    # 3. the holder of the required part
    h = req.holder
    hp = people.get(h, Person(h, 0))
    wp = people.get(win, Person(win, 0))
    mine = sorted((p for p in arena.parts if p.holder == win and not p.required),
                  key=lambda p: (distance(req, p), p.id))
    if mine:                                                         # (a) a swap inside the arena
        got = mine[0]
        out.step = "a"
        out.parts[req.id], out.parts[got.id] = win, h
        out.exchanges.append((h, req.id, got.id))
        out.reasons.append(f"(a) {h} swaps {req.id} for {got.id}, a part {win} held in it")
        return out
    if wp.tier > arena.tier and hp.liege is not None:                # (b) the arena under the winner
        out.step = "b"
        out.holder, out.liege = h, win
        if hp.tier < arena.tier:
            out.ranks.append((h, hp.tier, arena.tier))
        out.reasons.append(f"(b) {h} holds {arena.id} as {win}'s vassal ({win} outranks it)")
        return out
    if hp.in_earlier:                                                # (c) raised
        if wp.primary_is_arena:
            near = [n for n in wp.nearby]
            out.step = "c barred"
            if near:
                out.parts[req.id] = win
                out.exchanges.append((h, req.id, near[0]))
                out.reasons.append(f"(c) barred: {arena.id} is {win}'s primary; {h} takes {near[0]} nearby")
            else:
                out.reasons.append(f"(c) barred: {arena.id} is {win}'s primary; {h} left on {req.id}, named")
            return out
        lg = _nearest_above(h, arena.tier, people)
        out.step = "c"
        out.holder, out.liege = h, lg
        if hp.tier < arena.tier:
            out.ranks.append((h, hp.tier, arena.tier))
        out.reasons.append(f"(c) {h} raised to hold {arena.id}"
                           + (f" under {lg}, the nearest ruler above who outranks it" if lg is not None
                              else ", independent as before"))
        return out
    near = list(hp.nearby)                                           # a newcomer
    out.step = "newcomer"
    out.parts[req.id] = win
    out.reasons.append(f"newcomer {h}: {win} keeps {arena.id}; " + (f"{h} takes {near[0]}" if near else
                                                                   f"{h} goes to a court"))
    return out


def _nearest_above(pid: int, tier: int, people: dict) -> int | None:
    """The nearest ruler above ``pid`` whose tier is above ``tier``: his liege, else that liege's, and so on."""
    seen, cur = set(), people.get(pid)
    if cur is None or cur.liege is None:
        return None
    lg = cur.liege
    while lg is not None and lg not in seen:
        seen.add(lg)
        who = people.get(lg)
        if who is None:
            return None
        if who.tier > tier:
            return lg
        lg = who.liege
    return None


def _why(top: tuple, second: tuple | None) -> str:
    names = ("more of the land", "the player's side", "holds the title above", "the required part's land",
             "held land (more of his parts have a person on them)", "territory (more of the old titles under the "
             "new title above)")
    if second is None:
        return "the only participant"
    for name, a, b in zip(names, top, second):
        if a != b:
            return name
    return "a stable order"


def holdings_kept(arena: Arena, out: Allocation) -> list[str]:
    """The invariant: nobody holds fewer of the arena's parts and title than before. Returns the people who would."""
    before: dict[int, int] = {}
    for p in arena.parts:
        if p.holder is not None:
            before[p.holder] = before.get(p.holder, 0) + 1
    after: dict[int, int] = {}
    for pid in out.parts.values():
        if pid is not None:
            after[pid] = after.get(pid, 0) + 1
    if out.holder is not None:
        after[out.holder] = after.get(out.holder, 0) + 1
    gone_elsewhere = {h for h, gave, got in out.exchanges if got not in out.parts}
    return sorted(str(pid) for pid, n in before.items()
                  if after.get(pid, 0) < n and pid not in gone_elsewhere)
