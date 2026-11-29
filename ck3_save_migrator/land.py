"""The land check (the consolidate goal's B3; the S5 design's unit 6.4): no title a realm ruler held before is held
outside the realm after, and the baronies the update left behind, with their fate at the game's first load.

The update holds both saves, so the check runs there and goes into the update report; lint cannot see the source
(the S5 design's G14). ``lint --before`` runs the same comparison on a save the game wrote back, against the output
it loaded.

**The realm goes by holder, not by the title chain** (EMERGING-TRACK E15: a fresh 1.21 save leaves the de facto liege
off 2,312 of 3,557 vassal-held counties). A character is in the player's realm when a vassal contract, or his primary
title's de facto liege, leads up to the player. Titles are matched by key.

**Land is lost three ways** (the director's ruling, 2026-11-24, after E33): a title held outside the realm
(``land_lost``); a title that no longer exists (``titles_gone``: the game deletes every title it does not define, and
the update's R15 renames some on purpose, which are left out when their holder holds the successor); and a holder
left with nothing (``holders_left_with_nothing``), whoever took his land, even someone inside the realm.

**The baronies left behind.** R17's report lists each campaign barony the transplant did not move to the county the
current game puts it in (``reparent_left``, with that county). The game moves it at load, by its own map, and the
barony then answers to that county's holder. Measured on the founding route and the game's own re-save of it
(2026-11-23, ``tests/one-offs/thinking/b3_load_changes.py``), one rule held on all 11 ``mixed`` and ``capital`` rows:

- a ``mixed`` barony (its holder holds land outside that county) goes to the county's holder, unless it is its
  holder's realm capital, which stays (2 of 8). Since 0.6.177 R56 files each mixed barony under the county the map
  gives it, and the game keeps a barony so filed with its holder (two loads of 2026-11-29: none changed hands), so a
  mixed row whose barony the output already files under that county stays;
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
        self.living: set[bytes] = set()
        for e in _blocks(g, "living"):
            if e.key and e.key.isdigit():
                self.living.add(e.key)
                body = g[e.open:e.close]
                if m := _CAPITAL.search(body):
                    self.capital[e.key] = m.group(1)
                if n := _NAME.search(body):
                    self.names[e.key] = n.group(1).decode("utf-8", "replace")
        pm = _PLAYED.search(g)
        self.player = pm.group(1) if pm else None
        self.by_key = {f[b"key"]: t for t, f in self.realms.titles.items() if f[b"key"]}
        self._realm: set[bytes] | None = None
        self._primary_liege: dict[bytes, bytes | None] | None = None

    def holder_of(self, key: bytes) -> bytes | None:
        t = self.by_key.get(key)
        return self.realms.holder(t) if t else None

    def who(self, c: bytes | None) -> str:
        if c is None:
            return "nobody"
        return f"{self.names[c]} ({c.decode()})" if c in self.names else c.decode()

    def liege(self, c: bytes) -> bytes | None:
        """``c``'s liege: the one his vassal contract names, else the holder of his primary title's de facto liege
        title (the two ways realm() reads)."""
        ls = self.lieges.get(c)
        if ls:
            return sorted(ls)[0]
        if self._primary_liege is None:
            self._primary_liege = {vr.ruler: vr.liege_holder for vr in self.realms.vassal_rulers()}
        return self._primary_liege.get(c)

    def top_liege(self, c: bytes | None) -> bytes | None:
        """The top of ``c``'s chain of lieges (``c`` himself when he has none); a cycle stops where it closes."""
        seen: set[bytes] = set()
        while c is not None and c not in seen:
            seen.add(c)
            up = self.liege(c)
            if up is None or up == c:
                return c
            c = up
        return c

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


def titles_gone(before: Land, after: Land, successors: dict[str, list[str]] | None = None,
                kept: list[str] | None = None) -> list[dict]:
    """Each landed title a member of the player's realm held in ``before`` that ``after`` no longer has, by key: the
    second way land is lost (the director's ruling, 2026-11-24; E33: the game deletes every title it does not
    define, so ``b_dassel`` and ``b_monaco`` vanished at the 1.21 conversion and ``land_lost`` could not see them).

    ``successors`` (title key -> the titles that took its land; the dead-title rule's, where a map of the earlier
    version is known) says who holds that land now. A title whose successors its holder holds is renamed, not lost,
    and is left out (the update's own R15 renames some on purpose). With no successors known, the row says the land
    was not followed."""
    rb = before.realm()
    out = []
    for k, t in before.by_key.items():
        if k in after.by_key or k.startswith(b"x_"):
            continue
        h = before.realms.holder(t)
        if h is None or h not in rb:
            continue
        row = {"title": k.decode(), "held by": before.who(h)}
        succ = (successors or {}).get(k.decode())
        if succ is None:
            row["land now"] = "not followed (no map of the earlier version)"
        else:
            holders = [after.holder_of(s.encode()) for s in succ]
            if succ and all(x == h for x in holders):
                if kept is not None:
                    kept.append(k.decode())            # renamed, and its holder keeps it: counted apart, not lost
                continue
            row["land now"] = [f"{s}: {after.who(x)}" for s, x in zip(succ, holders)]
        out.append(row)
    return sorted(out, key=lambda x: x["title"])


def holders_left_with_nothing(before: Land, after: Land) -> list[dict]:
    """Each member of the player's realm who held a landed title in ``before`` and, still alive, holds none in
    ``after``, whoever took it: the third way land is lost, about the person, not the title (the director's ruling,
    2026-11-24; E20 found 50 barons who held one barony before the game's 1.21 conversion and none after). Runtime
    ``x_`` titles (an adventurer's camp, a holy order) are not land."""
    rb = before.realm()
    held: dict[bytes, list[str]] = defaultdict(list)
    for k, t in before.by_key.items():
        h = before.realms.holder(t)
        if h in rb and not k.startswith(b"x_"):
            held[h].append(k.decode())
    landed_after = {after.realms.holder(t) for k, t in after.by_key.items() if not k.startswith(b"x_")}
    return sorted(({"who": before.who(h), "held": sorted(ks)} for h, ks in held.items()
                   if h in after.living and h not in landed_after), key=lambda x: x["who"])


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
        elif r["case"] == "mixed" and out.realms.titles.get(t, {}).get(b"de_facto_liege") == \
                out.by_key.get(r["county in 1.20"].encode()):
            # addendum S (0.6.177): R56 files a mixed barony under the county the map gives it, and the game keeps a
            # barony so filed with its holder (the loads of 2026-11-29: 0 of 6,739 and 0 of 6,641 changed hands)
            res["stay"].append({**row, "gets": None, "leaves the realm": False,
                                "why": "filed under its map county; the game keeps it with its holder"})
        elif r["case"] in PREDICTED:
            res["change_hands"].append(row)
        else:
            res["game_decides"].append(row)
    return res


def land_check(before_g: bytes, after_g: bytes, results=(), successors: dict[str, list[str]] | None = None) -> dict:
    """The update report's ``land_check``: the three ways the realm's land is lost between the two saves (a title held
    outside the realm, a title gone, a holder left with nothing), and, from the rule results' ``reparent_left`` rows,
    the baronies' fate at the game's load."""
    before, after = Land(before_g), Land(after_g)
    left = [row for r in results for row in (getattr(r, "extra", {}) or {}).get("reparent_left", [])]
    kept: list[str] = []
    gone = titles_gone(before, after, successors, kept)
    return {"realm_titles_held_outside": land_lost(before, after),
            "realm_titles_gone": gone, "realm_titles_succeeded_by_same_holder": sorted(kept),
            "realm_holders_left_with_nothing": holders_left_with_nothing(before, after),
            "baronies_at_load": baronies_at_load(after, left)}


def summary(rep: dict) -> str:
    b = rep["baronies_at_load"]
    leave = sum(x["leaves the realm"] for x in b["change_hands"])
    return (f"realm land lost three ways: {len(rep['realm_titles_held_outside'])} title(s) held outside the realm, "
            f"{len(rep.get('realm_titles_gone', []))} title(s) gone "
            f"({len(rep.get('realm_titles_succeeded_by_same_holder', []))} more succeeded by a title the same holder "
            f"keeps), "
            f"{len(rep.get('realm_holders_left_with_nothing', []))} holder(s) left with nothing; baronies left: "
            f"{len(b['change_hands'])} change hands at load ({leave} to someone outside the realm), "
            f"{len(b['stay'])} stay with their holders ({_stay_why(b['stay'])}), {len(b['game_decides'])} the game "
            f"decides")


def _stay_why(stay: list[dict]) -> str:
    """The reasons the staying baronies stay, counted: realm capitals, and (since 0.6.177) mixed baronies the update
    filed under their map county."""
    n = sum(1 for x in stay if x.get("why") == "its holder's realm capital")
    parts = [f"{n} realm capital(s)"] if n else []
    if len(stay) - n:
        parts.append(f"{len(stay) - n} filed under their map county")
    return ", ".join(parts) or "none"
