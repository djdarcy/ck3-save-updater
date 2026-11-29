"""Baronies whose county's count is neither their holder nor above him, settled on an update's written output.

The settlement design's addenda K and L, with the director's scope (2026-11-28): the test is the one the count
tool uses (tests/one-offs/thinking/settlement-poc/count_foreign_barons.py): a barony whose de facto liege is a county
held by someone who is neither the barony's holder nor above him through vassal contracts. Read on the output, after
every plan, because only the written save has the final holders and lieges (the plan-time attempt read them from the
save before the update and took 15 baronies where the count found 6; 2026-11-28).

- **A new barony carried with a reference ruler who holds land elsewhere** (new: its key is not in the save the
  update read; carried: its holder is not one of that save's characters) goes to his family by the closed ladder
  (``family_ladder``), else to the county's count. The new holder becomes the count's vassal (the contract is written
  by the lock-step, the one contract writer).
- **A barony whose holder holds nothing else** stays with him, and he becomes the county's count's vassal (addendum K;
  the lock-step moves or writes his contract).
- **A campaign person's own barony across counties** is kept as he holds it (djdarcy, 2026-10-25: his campaign uses
  such holdings on purpose; the game keeps all of them at load, and a fresh 1.21 save has one): named, not touched.
- **A holder who stands above the count** (b_fondi: Flann over Vacho) is the settled shape: left out.

This module decides and writes the titles, domains and courts; ``rules.to_1_21`` (R56) calls the lock-step after it.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from . import family_ladder as FL
from . import gamestate as gs
from . import translate as T

GENDER_LAWS = (b"male_only_law", b"male_preference_law", b"equal_law", b"female_preference_law", b"female_only_law")


@dataclass
class Settled:
    gamestate: bytes
    ladder: list = field(default_factory=list)        # {"barony", "county", "count", "from", "to", "step", "passed"}
    lone: list = field(default_factory=list)          # {"barony", "baron", "count"}: the lock-step binds them
    kept: list = field(default_factory=list)          # {"barony", "holder", "county", "count"}: as held, named
    new_holders: set = field(default_factory=set)     # characters the lock-step must give a contract
    reparented: list = field(default_factory=list)    # {"barony", "county"}: mixed baronies filed under the map's county


def _titles(g: bytes) -> dict[int, tuple[str, int | None, int | None, gs.Block]]:
    out = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        b = g[e.start:e.end]
        k = re.search(rb"[\n\t]key=\"?([\w\-']+)", b)
        h = re.search(rb"\n\tholder=(\d+)", b)
        lg = re.search(rb"\n\tde_facto_liege=(\d+)", b)
        out[i] = (k.group(1).decode() if k else "", int(h.group(1)) if h else None,
                  int(lg.group(1)) if lg else None, e)
    return out


def _lieges(g: bytes) -> dict[int, int]:
    out = {}
    for path in ("vassal_contracts/active", "vassal_contracts/database"):
        try:
            for _i, e in T.entries(g, path):
                b = g[e.open:e.close]
                v, lg = re.search(rb"\n\t+vassal=(\d+)", b), re.search(rb"\n\t+liege=(\d+)", b)
                if v and lg:
                    out[int(v.group(1))] = int(lg.group(1))
        except T.TranslationError:
            continue
    return out


def _chain(h: int | None, lieges: dict[int, int]) -> list[int]:
    out, seen = [], set()
    while h is not None and h not in seen:
        seen.add(h)
        out.append(h)
        h = lieges.get(h)
    return out


def _edit_lieges(g: bytes, ep: gs.EditPass, titles: dict, b: int, county: int) -> None:
    """File barony ``b`` under ``county``: its de jure and de facto lieges, and the two counties' de jure lists."""
    e = titles[b][3]
    body = g[e.start:e.end]
    old = re.search(rb"\n\tde_jure_liege=(\d+)", body)
    for f in (rb"de_jure_liege", rb"de_facto_liege"):
        m = re.search(rb"\n\t" + f + rb"=(\d+)", body)
        if m:
            ep.add(gs.Edit(e.start + m.start(1), e.start + m.end(1), str(county).encode(), "R56", "mixed barony"))
    for c, add in ((int(old.group(1)) if old else None, False), (county, True)):
        if c is None or c not in titles or c == (int(old.group(1)) if old else None) and add:
            continue
        ce = titles[c][3]
        cb = g[ce.start:ce.end]
        m = re.search(rb"\n\tde_jure_vassals=\{([^}]*)\}", cb)
        if not m:
            continue
        ids = [x for x in m.group(1).split() if int(x) != b] + ([str(b).encode()] if add else [])
        ep.add(gs.Edit(ce.start + m.start(1), ce.start + m.end(1), b" " + b" ".join(ids) + b" ", "R56",
                       "mixed barony's county list"))


# Addendum S (djdarcy, 2026-11-29): a mixed barony is always filed under the map's county ("I don't want to break the
# map"); "If he can keep it, then he should"; where the target game will not let him, the family ladder; where it finds
# nobody, the county's count. Whether the target game lets the holder keep a barony filed under its map county is
# measured per target version, here and nowhere else:
HOLDER_KEEPS_FILED_BARONY = {
    # 1.21: at the 0.6.167 proof load the game moved a barony only when its recorded county was wrong (route 10 kept,
    # 8 taken; 1.20 path 8 and 9; 35 cases, no exception). Confirmed by the load of the refiled saves (2026-11-29,
    # MIGRATE_TEST__mixed_B_keep_route: 0 of 6,739 held baronies changed holder, the nine mixed ones all kept).
    "1.21": True,
}


def settle(g: bytes, before_keys: set[str] | None, before_chars: set[int] | None,
           map_parent: dict[str, str] | None = None, mixed_ladder: bool | None = None) -> Settled:
    """Find and settle every such barony in ``g`` (an update's output). ``before_keys``: the title keys of the save
    the update read; ``before_chars``: its living and dead character ids (a holder outside them was carried). Both
    None (no such save recorded): nothing is new, so the ladder takes nothing; the lone barons and the kept are
    still found."""
    from .transplant import _edit_landed_list, _set_landed_scalar
    out = Settled(gamestate=g)
    titles = _titles(g)
    lieges = _lieges(g)
    living = dict(T.entries(g, "living"))
    dead = {}
    try:
        dead = dict(T.entries(g, "dead_unprunable"))
    except T.TranslationError:
        pass

    def body(c):
        e = living.get(c) or dead.get(c)
        return g[e.start:e.end] if e is not None else b""

    def domain(c):
        m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", body(c)) if c in living else None
        return [int(t) for t in (m.group(1).split() if m else [])]

    ladder: dict[tuple[int, int], list[int]] = defaultdict(list)
    by_key = {k: i for i, (k, *_r) in titles.items()}
    # addendum R (djdarcy 2026-11-29, "the family ladder is the best default case"): a held barony recorded under a
    # county the target map does not give it ("mixed") is re-parented to the map's county, and its holder answers to
    # that county's count; the game would otherwise give it to that count at load (route: 8 of 6,739 at 0.6.167)
    target: dict[int, int] = {}                             # barony -> the county it is settled under
    reparent: dict[int, int] = {}                           # mixed barony -> the map's county
    for b, (key, h, county, _e) in titles.items():
        if not key.startswith("b_") or h is None:
            continue
        mc = (map_parent or {}).get(key)
        if mc and mc.startswith("c_") and mc in by_key and (county not in titles or titles[county][0] != mc):
            reparent[b] = county = by_key[mc]
        if county not in titles or not titles[county][0].startswith("c_"):
            continue
        target[b] = county
        count = titles[county][1]
        if count is None or count == h or count in _chain(h, lieges):
            continue
        if h in _chain(count, lieges):
            continue                                        # he stands above the count: the settled shape
        other = [t for t in domain(h) if t != b]
        if not other:
            out.lone.append({"barony": key, "baron": h, "count": count})
        elif (b in reparent and bool(mixed_ladder)) or (
                before_keys is not None and key not in before_keys and h not in before_chars):
            ladder[(h, count)].append(b)
        elif b in reparent:
            out.kept.append({"barony": key, "holder": h, "county": titles[county][0], "count": count,
                             "mixed": True})
        else:
            out.kept.append({"barony": key, "holder": h, "county": titles[county][0], "count": count})
    ep = gs.EditPass()
    for b, county in sorted(reparent.items()):
        _edit_lieges(g, ep, titles, b, county)
        out.reparented.append({"barony": titles[b][0], "county": titles[county][0]})
    if not ladder:
        out.gamestate = ep.apply(g) if reparent else g
        return out

    parents: dict[int, list[int]] = defaultdict(list)
    for c in list(living) + list(dead):
        f = re.search(rb"\n\tfamily_data=\{(.*?)\n\t\}", body(c), re.S)
        cm_ = re.search(rb"\n\t\tchild=\{([^}]*)\}", f.group(1)) if f else None
        for ch in (cm_.group(1).split() if cm_ else []):
            parents[int(ch)].append(c)

    def ids(field_, c):
        f = re.search(rb"\n\tfamily_data=\{(.*?)\n\t\}", body(c), re.S)
        return [int(t) for m in re.finditer(rb"\n\t\t" + field_ + rb"=\{?([^}\n]*)\}?", f.group(1) if f else b"")
                for t in m.group(1).split()]

    dm = re.search(rb"(?m)^date=(\d+)\.(\d+)\.(\d+)", g)
    today = tuple(int(x) for x in dm.groups()) if dm else (1, 1, 1)
    taken: set[int] = set()

    def gender_law(count):
        top = _chain(count, lieges)[-1]
        d = domain(top)
        if not d or d[0] not in titles:
            return None
        e = titles[d[0]][3]
        m = re.search(rb"\n\tlaws=\{([^}]*)\}", g[e.start:e.end])
        names = re.findall(rb'"?(\w+_law)"?', m.group(1)) if m else []
        return next((n.decode() for n in names if n in GENDER_LAWS), None)

    def kin(c):
        b = body(c)
        bm = re.search(rb"\n\tbirth=(\d+)\.(\d+)\.(\d+)", b)
        return FL.Kin(c, in_save=bool(b), alive=c in living, birth=tuple(int(x) for x in bm.groups()) if bm else None,
                      female=b"\n\tfemale=yes" in b, landless=not domain(c) and c not in taken,
                      theocratic=re.search(rb'government="?theocracy_government', b) is not None)

    holder_edit: dict[int, int] = {}                        # barony -> new holder
    dom_add: dict[int, list[int]] = defaultdict(list)
    dom_drop: dict[int, set[int]] = defaultdict(set)
    courtless: set[int] = set()
    for (h, count), bs in sorted(ladder.items()):
        d = domain(h)
        prim = d[0] if d else None
        hm = re.search(rb"\n\their=\{\s*(\d+)", g[titles[prim][3].start:titles[prim][3].end]) \
            if prim in titles else None
        heir = int(hm.group(1)) if hm else None
        sibs = [s for p in parents.get(h, []) for s in ids(b"child", p) if s != h]
        cands = FL.order(ids(b"primary_spouse", h) + ids(b"spouse", h), ids(b"child", h), heir, sibs,
                         parents.get(h, []))
        pick, step, passed = FL.choose(cands, {k: kin(k) for k, _s in cands}, today, gender_law(count))
        new = pick if pick is not None else count
        for b in bs:
            holder_edit[b] = new
            dom_drop[h].add(b)
            dom_add[new].append(b)
        if pick is not None:
            taken.add(pick)
            courtless.add(pick)
            out.new_holders.add(pick)
        out.ladder.append({"baronies": [titles[b][0] for b in bs], "county": titles[target[bs[0]]][0],
                           "count": count, "from": h, "to": new, "step": step,
                           "mixed": any(b in reparent for b in bs),
                           "passed": [[k, s, why] for k, s, why in passed]})
    for b, new in holder_edit.items():
        e = titles[b][3]
        m = re.search(rb"\n\tholder=(\d+)", g[e.start:e.end])
        ep.add(gs.Edit(e.start + m.start(1), e.start + m.end(1), str(new).encode(), "R56", "family ladder holder"))
    for c in set(dom_add) | set(dom_drop):
        e = living.get(c)
        if e is None:
            continue
        text = g[e.start:e.end]
        new = _edit_landed_list(text, b"domain", add=dom_add.get(c, ()), drop=dom_drop.get(c, set()))
        if c in courtless:
            if not re.search(rb"\n\t\trealm_capital=\d+", new):
                new = _set_landed_scalar(new, b"realm_capital", dom_add[c][0])
            new = re.sub(rb"\n\t+employer=\d+", b"", new, count=1)
        rc = re.search(rb"\n\t\trealm_capital=(\d+)", new)
        if rc and int(rc.group(1)) in dom_drop.get(c, set()):    # his capital went with the barony: his next title
            left = re.search(rb"\n\t\tdomain=\{([^}]*)\}", new)
            rest = left.group(1).split() if left else []
            new = _set_landed_scalar(new, b"realm_capital", int(rest[0]) if rest else None)
        if new != text:
            ep.add(gs.Edit(e.start, e.end, new, "R56", "family ladder domain"))
    out.gamestate = ep.apply(g)
    return out
