"""Vassal rulers and their contracts: one reading for R31 and lint (the consolidate goal's X7).

A living ruler whose primary title (the first of his domain, held by him) has a de facto liege title held by someone
else is that someone's vassal, and the game's realm code expects a vassal contract between them, in
``vassal_contracts/active`` or ``/database`` (where 1.20 writes them). R31 asks whether such a ruler has any contract
at all, and writes one when he has none; lint asks whether he has one with that very liege. The two questions stay
each caller's; the reading they share is here.

Titles are read through the fields as the game writes them in any version: ``gamestate.TITLE_KEY_PREFIX`` lets a field
follow ``type=...\\t`` on the same line, which 1.21 does for titles without a key (23 de facto lieges on the game's
own 1.21 re-save of the founding campaign that R31's older reader could not see; measured 2026-11-23,
tests/one-offs/x7_reader_diffs.py, which also found the two readers identical on every 1.8 and 1.20 save checked).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import gamestate as gs

CONTRACT_SECTIONS = ("vassal_contracts/active", "vassal_contracts/database")
_VASSAL = re.compile(rb"[\n\t ]vassal=(\d+)")
_LIEGE = re.compile(rb"[\n\t ]liege=(\d+)")
_DOMAIN = re.compile(rb"\n\t\tdomain=\{([^}]*)\}")
_FIELD = {k: re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + k + rb"=\"?([\w\-']+)\"?")
          for k in (b"key", b"holder", b"de_facto_liege")}
_WINDOW = 4096                     # a title's own fields come first; measured: none past this (HOLD item 9)


def _blocks(g: bytes, path: str):
    try:
        blk = gs.locate(g, path)
    except gs.GamestateError:
        return
    yield from gs.iter_entries(g, *blk.body)


def contracts_by_vassal(g: bytes) -> dict[bytes, set[bytes]]:
    """vassal -> the lieges he has a contract with (an empty set for a contract that names no liege)."""
    out: dict[bytes, set[bytes]] = {}
    for sec in CONTRACT_SECTIONS:
        for e in _blocks(g, sec):
            v = _VASSAL.search(g, e.open, e.close)
            if v:
                lieges = out.setdefault(v.group(1), set())
                lg = _LIEGE.search(g, e.open, e.close)
                if lg:
                    lieges.add(lg.group(1))
    return out


@dataclass(frozen=True)
class VassalRuler:
    ruler: bytes
    primary: bytes                 # the first title of his domain, which he holds
    liege_title: bytes             # its de facto liege title
    liege_holder: bytes | None     # who holds that (None: nobody, or the title is not in the save)


class Realms:
    """The titles, the living characters' domains and who is filed dead, read once."""

    def __init__(self, g: bytes):
        self.titles: dict[bytes, dict[bytes, bytes | None]] = {}
        for e in _blocks(g, "landed_titles/landed_titles"):
            if e.key and e.key.isdigit():
                b = g[e.open:min(e.close, e.open + _WINDOW)]
                self.titles[e.key] = {k: (m.group(1) if (m := rx.search(b)) else None) for k, rx in _FIELD.items()}
        self.domains: dict[bytes, list[bytes]] = {}       # every living character, [] when he has no domain
        self.filed_dead: set[bytes] = set()               # filed among the living with dead_data
        for e in _blocks(g, "living"):
            if e.key and e.key.isdigit():
                # searched in place (no slice of each block): the patterns carry no anchor or lookbehind, so
                # search(g, open, close) finds what a search of the slice would (the speed unit, 2026-11-23)
                d = _DOMAIN.search(g, e.open, e.close)
                self.domains[e.key] = d.group(1).split() if d else []
                if g.find(b"\n\tdead_data=", e.open, e.close) != -1:
                    self.filed_dead.add(e.key)

    def key(self, t: bytes) -> bytes | None:
        return self.titles.get(t, {}).get(b"key")

    def holder(self, t: bytes) -> bytes | None:
        return self.titles.get(t, {}).get(b"holder")

    def vassal_rulers(self):
        """Every living ruler whose primary title has a de facto liege title, in the file's order."""
        for c, ts in self.domains.items():
            if not ts or self.holder(ts[0]) != c:
                continue
            lg = self.titles[ts[0]][b"de_facto_liege"]
            if lg is not None:
                yield VassalRuler(c, ts[0], lg, self.holder(lg) if lg in self.titles else None)


def uncontracted_rulers(g: bytes) -> list[tuple[int, str, str, int]]:
    """R31's question: each living ruler under a liege title someone else holds who has no vassal contract at all, as
    (ruler, his primary title's key, the liege title's key, that title's holder). Left out: a character filed among
    the living with ``dead_data`` (the game moves him to the dead on load)."""
    realms, contracts = Realms(g), contracts_by_vassal(g)
    out = []
    for v in realms.vassal_rulers():
        if v.ruler in contracts or v.ruler in realms.filed_dead or v.liege_holder in (None, v.ruler):
            continue
        out.append((int(v.ruler), (realms.key(v.primary) or b"?").decode(), (realms.key(v.liege_title) or b"?").decode(),
                    int(v.liege_holder)))
    return out
