"""Land the player's realm held in the earlier save and someone outside it holds now: the lost-land unit (B5's generic
form; the B5 design, addenda H and J; djdarcy 2026-11-23: build it, the pressed claim as the default, and a way to
turn it off that belongs to the rule).

A claim is written on both sides, as a game-written save keeps it: in the claimant's ``claim`` list (``{ title=N
pressed=yes }``, inside ``alive_data``) and in the title's own ``claim`` list of claimant ids (lint's "a claim is
written on both sides"; 2,118 claims on each side of the 1.20 reference, all matching).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import gamestate as gs
from . import translate as T

_CHAR_CLAIM = re.compile(rb"\n\t+claim=\{\s*((?:\{[^{}]*\}\s*)+)\}")
_CLAIM_ONE = re.compile(rb"\{([^{}]*)\}")
_CLAIM_TITLE = re.compile(rb"title=(\d+)")
_TITLE_CLAIMANTS = re.compile(rb"\n\tclaim=\{([\d\s]*)\}")
_ALIVE = re.compile(rb"\n\talive_data=\{")


@dataclass
class Claimed:
    gamestate: bytes
    added: list = field(default_factory=list)       # title ids given a pressed claim
    already: list = field(default_factory=list)     # title ids the player already claims
    not_written: list = field(default_factory=list)  # (title id, why)


def pressed_claims(g: bytes, player: int, titles: list[int]) -> Claimed:
    """A pressed claim for ``player`` on each of ``titles`` (ids), on both sides. A title he already claims, pressed
    or not, is left as it is."""
    out = Claimed(g)
    chars = dict(T.entries(g, "living"))
    ce = chars.get(player)
    if ce is None:
        out.not_written = [(t, f"the player ({player}) is not among the living") for t in titles]
        return out
    body = g[ce.open:ce.close]
    m = _CHAR_CLAIM.search(body)
    have = {int(x.group(1)) for one in _CLAIM_ONE.finditer(m.group(1)) if (x := _CLAIM_TITLE.search(one.group(1)))} \
        if m else set()
    want = []
    for t in titles:
        (out.already if t in have else want).append(t)
    tit = dict(T.entries(g, "landed_titles/landed_titles"))
    out.not_written += [(t, "no such title") for t in want if t not in tit]
    want = [t for t in want if t in tit]             # never half a claim: both sides or neither
    if not want:
        return out
    ep = gs.EditPass()
    new = "".join(f"{{\n\t\t\t\ttitle={t}\n\t\t\t\tpressed=yes\n\t\t\t}}\n " for t in want).encode()
    if m:                                            # append inside the existing list, before its closing brace
        at = ce.open + m.end() - 1
        ep.add(gs.Edit(at, at, new, "R55", "the player's pressed claims"))
    else:
        a = _ALIVE.search(body)
        if a is None:
            out.not_written += [(t, "the player has no alive_data") for t in want]   # every title asked for is in one list
            return out
        at = ce.open + a.end()
        ep.add(gs.Edit(at, at, b"\n\t\tclaim={ " + new + b"}", "R55", "the player's pressed claims"))
    for t in want:                                   # the title side: the player among its claimants
        te = tit[t]
        tb = g[te.open:te.close]
        tm = _TITLE_CLAIMANTS.search(tb)
        if tm:
            at = te.open + tm.end() - 1
            ep.add(gs.Edit(at, at, f" {player} ".encode(), "R55", f"title {t}'s claimants"))
        else:
            ep.add(gs.Edit(te.open + 1, te.open + 1, f"\n\tclaim={{ {player} }}".encode(), "R55",
                           f"title {t}'s claimants"))
        out.added.append(t)
    out.gamestate = ep.apply(g)
    return out
