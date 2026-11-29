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


def settle(g: bytes, before_keys: set[str] | None, before_chars: set[int] | None) -> Settled:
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
    for b, (key, h, county, _e) in titles.items():
        if not key.startswith("b_") or h is None or county not in titles or not titles[county][0].startswith("c_"):
            continue
        count = titles[county][1]
        if count is None or count == h or count in _chain(h, lieges):
            continue
        if h in _chain(count, lieges):
            continue                                        # he stands above the count: the settled shape
        other = [t for t in domain(h) if t != b]
        if not other:
            out.lone.append({"barony": key, "baron": h, "count": count})
        elif before_keys is not None and key not in before_keys and h not in before_chars:
            ladder[(h, count)].append(b)
        else:
            out.kept.append({"barony": key, "holder": h, "county": titles[county][0], "count": count})
    if not ladder:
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
        out.ladder.append({"baronies": [titles[b][0] for b in bs], "county": titles[titles[bs[0]][2]][0],
                           "count": count, "from": h, "to": new, "step": step,
                           "passed": [[k, s, why] for k, s, why in passed]})
    ep = gs.EditPass()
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
