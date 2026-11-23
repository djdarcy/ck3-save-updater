"""The land check (the consolidate goal's B3; the S5 design's unit 6.4): no title a realm ruler held before is held
outside the realm after, and the baronies the update left behind, with their fate at the game's first load.

The update holds both saves, so the check runs there and goes into the update report; lint cannot see the source
(the S5 design's G14). ``lint --before`` runs the same comparison on a save the game wrote back, against the output
it loaded.

**The realm goes by holder, not by the title chain** (EMERGING-TRACK E15: a fresh 1.21 save leaves the de facto liege
off 2,312 of 3,557 vassal-held counties). A character is in the player's realm when a vassal contract, or his primary
title's de facto liege, leads up to the player. Titles are matched by key; a title the after-save lacks is not
counted (the update drops or renames some by design, and reports those itself).

**The baronies left behind.** R17's report lists each campaign barony the transplant did not move to the county the
current game puts it in (``reparent_left``, with that county). The game moves it at load, by its own map, and the
barony then answers to that county's holder. Measured on the founding route and the game's own re-save of it
(2026-11-23, ``tests/one-offs/thinking/b3_load_changes.py``), one rule held on all 11 ``mixed`` and ``capital`` rows:

- a ``mixed`` barony (its holder holds land outside that county) goes to the county's holder, unless it is its
  holder's realm capital, which stays (2 of 8);
- a ``capital`` barony (the capital of that county) goes to the county's holder (3 of 3).

The "goes with its county" rows follow no rule we can see (7 of 18 changed hands; E17), so they are listed as the
game's to decide, with who would get each.
"""
from __future__ import annotations

import re
from collections import defaultdict

from .realms import Realms, _blocks, contracts_by_vassal

_CAPITAL = re.compile(rb"\brealm_capital=(\d+)")
_NAME = re.compile(rb'\n\tfirst_name="([^"]*)"')
_PLAYED = re.compile(rb"currently_played_characters=\{\s*(\d+)")
PREDICTED = ("mixed", "capital")      # R17's cases whose fate at load one rule predicts


class Land:
    """One save's titles, realm, realm capitals and first names, read once."""

    def __init__(self, g: bytes):
        self.realms = Realms(g)
        self.lieges = contracts_by_vassal(g)
        self.capital: dict[bytes, bytes] = {}
        self.names: dict[bytes, str] = {}
        for e in _blocks(g, "living"):
            if e.key and e.key.isdigit():
                body = g[e.open:e.close]
                if m := _CAPITAL.search(body):
                    self.capital[e.key] = m.group(1)
                if n := _NAME.search(body):
                    self.names[e.key] = n.group(1).decode("utf-8", "replace")
        pm = _PLAYED.search(g)
        self.player = pm.group(1) if pm else None
        self.by_key = {f[b"key"]: t for t, f in self.realms.titles.items() if f[b"key"]}
        self._realm: set[bytes] | None = None

    def holder_of(self, key: bytes) -> bytes | None:
        t = self.by_key.get(key)
        return self.realms.holder(t) if t else None

    def who(self, c: bytes | None) -> str:
        if c is None:
            return "nobody"
        return f"{self.names[c]} ({c.decode()})" if c in self.names else c.decode()

    def realm(self) -> set[bytes]:
        """The player and everyone a vassal contract or a primary title's de facto liege leads up to him from."""
        if self._realm is None:
            kids: dict[bytes, set[bytes]] = defaultdict(set)
            for v, ls in self.lieges.items():
                for lg in ls:
                    kids[lg].add(v)
            for vr in self.realms.vassal_rulers():
                if vr.liege_holder:
                    kids[vr.liege_holder].add(vr.ruler)
            seen: set[bytes] = set()
            todo = [self.player] if self.player else []
            while todo:
                c = todo.pop()
                if c not in seen:
                    seen.add(c)
                    todo.extend(kids.get(c, ()))
            self._realm = seen
        return self._realm


def land_lost(before: Land, after: Land) -> list[dict]:
    """Each title a member of the player's realm held in ``before`` that someone outside the player's realm holds in
    ``after``, by key."""
    rb, ra = before.realm(), after.realm()
    out = []
    for k, t in before.by_key.items():
        h = before.realms.holder(t)
        if h is None or h not in rb:
            continue
        h2 = after.holder_of(k)
        if h2 is not None and h2 not in ra:
            out.append({"title": k.decode(), "held by": before.who(h), "now held by": after.who(h2)})
    return sorted(out, key=lambda x: x["title"])


def baronies_at_load(out: Land, left: list[dict]) -> dict[str, list[dict]]:
    """The fate at the game's first load of each barony the update left (``reparent_left`` rows: ``barony``,
    ``case``, ``county in 1.20``, the county the current game puts it in): ``change_hands`` (predicted), ``stay``
    (its holder's realm capital), and ``game_decides`` (the cases no rule we know predicts). A barony already held by
    that county's holder, or by nobody, is in none of them."""
    res: dict[str, list[dict]] = {"change_hands": [], "stay": [], "game_decides": []}
    for r in left:
        b = r["barony"].encode()
        t = out.by_key.get(b)
        h = out.realms.holder(t) if t else None
        k = out.holder_of(r["county in 1.20"].encode())
        if h is None or k is None or k == h:
            continue
        row = {"barony": r["barony"], "case": r["case"], "holder": out.who(h), "county": r["county in 1.20"],
               "gets": out.who(k), "leaves the realm": h in out.realm() and k not in out.realm()}
        if r["case"] == "mixed" and out.capital.get(h) == t:
            res["stay"].append({**row, "gets": None, "leaves the realm": False, "why": "its holder's realm capital"})
        elif r["case"] in PREDICTED:
            res["change_hands"].append(row)
        else:
            res["game_decides"].append(row)
    return res


def land_check(before_g: bytes, after_g: bytes, results=()) -> dict:
    """The update report's ``land_check``: titles lost from the realm between the two saves, and, from the rule
    results' ``reparent_left`` rows, the baronies' fate at the game's load."""
    before, after = Land(before_g), Land(after_g)
    left = [row for r in results for row in (getattr(r, "extra", {}) or {}).get("reparent_left", [])]
    return {"realm_titles_held_outside": land_lost(before, after), "baronies_at_load": baronies_at_load(after, left)}


def summary(rep: dict) -> str:
    b = rep["baronies_at_load"]
    leave = sum(x["leaves the realm"] for x in b["change_hands"])
    return (f"{len(rep['realm_titles_held_outside'])} realm title(s) now held outside the realm; baronies left: "
            f"{len(b['change_hands'])} change hands at load ({leave} to someone outside the realm), "
            f"{len(b['stay'])} stay (realm capitals), {len(b['game_decides'])} the game decides")
