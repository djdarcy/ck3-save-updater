"""relations: every relation a save holds, compared before and after: kept, changed to another object, or gone.

    python -m ck3_save_migrator.toolbox.relations [label=]BEFORE.ck3 [label=]AFTER.ck3 [--all] [--kinds K,...]
                                                  [--cap N] [--json FILE]

A relation is a reference from one entry of a save to another object: a character's employer, a title's holder, a
vassal contract's liege. Which fields hold references, and to which kind of object, is the package's measured
catalogue (``idschema.FIELDS``), walked with the package's own reader (``translate.references``), the walk the
transplant's rewriter uses. Read-only: nothing is written unless ``--json`` names a file.

**The join comes first.** An entry is the same object in both saves when:
- a character has the same id and the same ``birth=``; an id whose birth differs is counted as "join refused", is
  listed, and is never compared;
- a title has the same ``key`` (its id may differ);
- any other object has the same id.

For each relation in BEFORE whose entry and target both have a counterpart in AFTER:
- **kept**: the AFTER entry holds the target at the same field;
- **changed**: a single-valued field now holds another object;
- **gone**: the field no longer holds it.
A relation whose entry or target has no counterpart is counted under "ends gone" and not compared. A character who
died between the saves is "source died": his living-only fields are not compared. Each lost relation is counted as
inside the player's realm in AFTER (the entry is a character in it, or a title held by one) or outside.

One-sided pairs in AFTER (a fact the game keeps in two places, written in one):
- a character's claim on a title against the title's claimants;
- a title's de jure liege against that liege's de jure vassals;
- a vassal contract's liege against the liege's list of contracts.

By default: characters, titles and vassal contracts. ``--all`` walks every database the catalogue knows.

Built 2026-11-25 for the director's reattach design (the note `2026-11-25__23-38-54__claude_relations-tool-contract-
and-predictions.md`), after the survey found that a relation simply not written is seen by no check of ours.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .. import gamestate as gs
from .. import idschema as ID
from .. import translate as T
from . import saves as S

CHAR_KINDS = ID.SPACES["character"]                       # living, dead_unprunable, characters/dead_prunable
TITLE_KIND = "landed_titles/landed_titles"
CONTRACT_KINDS = ID.SPACES["vassal_contract"]
DEFAULT_KINDS = (*CHAR_KINDS, TITLE_KIND, *CONTRACT_KINDS)
_BIRTH = re.compile(rb"[\s{]birth=(\S+)")       # any whitespace before it: 1.21 joins some fields on one line


@dataclass
class Side:
    """One save, read for relations."""
    g: bytes
    entries: dict = field(default_factory=dict)            # kind -> {id: Block}
    char_kind: dict = field(default_factory=dict)          # character id -> the section holding him
    birth: dict = field(default_factory=dict)              # character id -> birth date (bytes)
    title_key: dict = field(default_factory=dict)          # title id -> key
    title_by_key: dict = field(default_factory=dict)       # key -> title id
    ids: dict = field(default_factory=dict)                # space -> set of ids present
    section_of: dict = field(default_factory=dict)         # space -> {id: the section holding it}

    @classmethod
    def read(cls, g: bytes, kinds) -> "Side":
        s = cls(g)
        wanted = set(kinds) | set(CHAR_KINDS) | {TITLE_KIND}
        for sp, secs in ID.SPACES.items():
            for kind in secs:
                try:
                    blk = gs.locate(g, kind)
                except gs.GamestateError:
                    continue
                ents = {int(e.key): e for e in gs.iter_entries(g, *blk.body) if e.key and e.key.isdigit()}
                s.ids.setdefault(sp, set()).update(ents)
                if kind in wanted:
                    s.entries[kind] = ents
        for kind in CHAR_KINDS:
            for cid, e in s.entries.get(kind, {}).items():
                s.char_kind[cid] = kind
                m = _BIRTH.search(g, e.open, e.close)
                s.birth[cid] = m.group(1) if m else None
        for tid, e in s.entries.get(TITLE_KIND, {}).items():
            # the title's own direct `key` child, by the grammar: 1.21 writes `type=...<TAB>key=b_bedford` on one
            # line, so a line pattern finds no key at all there (2026-11-25, the first run: 18,351 titles unjoined)
            for c in gs.iter_children(g, e.open + 1, e.close):
                if c.key == b"key" and c.block is None:
                    key = g[c.value_start:c.value_end].strip(b'"').decode()
                    s.title_key[tid] = key
                    s.title_by_key[key] = tid
                    break
        for sp, secs in ID.SPACES.items():                 # an entry's section, by space (contracts: active or database)
            for kind in secs:
                for eid in s.entries.get(kind, {}):
                    s.section_of.setdefault(sp, {})[eid] = kind
        return s


@dataclass
class Join:
    """How an object of BEFORE is found in AFTER."""
    before: Side
    after: Side
    refused: dict = field(default_factory=dict)            # character id -> (birth before, birth after)

    def character(self, cid: int) -> int | None:
        if cid not in self.after.char_kind or cid not in self.before.char_kind:
            return None
        b, a = self.before.birth.get(cid), self.after.birth.get(cid)
        if b != a:
            self.refused[cid] = (b, a)
            return None
        return cid

    def target(self, space: str, oid: int) -> int | None:
        if space == "character":
            return self.character(oid)
        if space == "title":
            key = self.before.title_key.get(oid)
            return self.after.title_by_key.get(key) if key else None
        return oid if oid in self.after.ids.get(space, ()) else None

    def entry(self, kind: str, eid: int) -> tuple[str, int] | None:
        """(kind in AFTER, id in AFTER) for an entry of BEFORE, or None."""
        if kind in CHAR_KINDS:
            c = self.character(eid)
            return (self.after.char_kind[c], c) if c is not None else None
        if kind == TITLE_KIND:
            t = self.target("title", eid)
            return (kind, t) if t is not None else None
        # the same id in any section of the same space (1.20 keeps contracts in `active`, 1.21 in `database`)
        sec = self.after.section_of.get(ID.KIND_SPACE.get(kind, ""), {}).get(eid)
        return (sec, eid) if sec is not None else None


def family(kind: str) -> str:
    return "character" if kind in CHAR_KINDS else kind


def refs(side: Side, kind: str, e: gs.Block) -> dict[str, list[tuple[str, int]]]:
    """path -> [(space, id), ...] for one entry."""
    out: dict[str, list] = defaultdict(list)
    for path, space, oid in T.references(side.g, e, kind):
        out[path].append((space, oid))
    return out


def is_list(path: str) -> bool:
    return path.endswith("/*") or path.endswith("#key") or "/*/" in path or "[]" in path


@dataclass
class FieldCount:
    before: int = 0
    kept: int = 0
    changed: int = 0
    gone: int = 0
    ends_gone: int = 0
    refused: int = 0                                       # the entry's or the target's join was refused (birth)
    died: int = 0
    lost_in_realm: int = 0
    examples: list = field(default_factory=list)


@dataclass
class Result:
    fields: dict = field(default_factory=lambda: defaultdict(FieldCount))   # (family, path) -> FieldCount
    entries_gone: Counter = field(default_factory=Counter)                  # family -> entries with no counterpart
    contracts_gone: list = field(default_factory=list)                      # (contract id, vassal, liege)
    one_sided: dict = field(default_factory=lambda: defaultdict(list))      # pair name -> [(a, b), ...]
    refused: dict = field(default_factory=dict)


def realm_of(side: Side):
    """A test for "in the player's realm in this save" for a relation's entry (by kind and id)."""
    try:
        from ..land import Land
        land = Land(side.g)
        realm = land.realm()
        holder = {int(t): land.realms.holder(t) for t in land.realms.titles}
    except Exception:                                       # a save the realm reader cannot read: no split
        return lambda kind, eid: False

    def test(kind: str, eid: int) -> bool:
        if kind in CHAR_KINDS:
            return str(eid).encode() in realm
        if kind == TITLE_KIND:
            h = holder.get(eid)
            return h is not None and h in realm
        return False
    return test


def compare(before: Side, after: Side, kinds=DEFAULT_KINDS, cap: int = 10) -> Result:
    j, res = Join(before, after), Result()
    in_realm = realm_of(after)
    for kind in kinds:
        for eid, e in before.entries.get(kind, {}).items():
            hit = j.entry(kind, eid)
            rb = refs(before, kind, e)
            fam = family(kind)
            if hit is None and kind in CHAR_KINDS and eid in j.refused:
                for path, items in rb.items():               # counted apart, listed, never compared
                    res.fields[(fam, path)].before += len(items)
                    res.fields[(fam, path)].refused += len(items)
                continue
            if hit is None:
                res.entries_gone[fam] += 1
                for path, items in rb.items():
                    res.fields[(fam, path)].before += len(items)
                    res.fields[(fam, path)].ends_gone += len(items)
                if kind in CONTRACT_KINDS:
                    parties = {p.split("/")[-1]: oid for p, items in rb.items() for _, oid in items}
                    res.contracts_gone.append((eid, parties.get("vassal"), parties.get("liege")))
                continue
            akind, aid = hit
            died = kind == "living" and akind != "living"
            ra = refs(after, akind, after.entries[akind][aid])
            for path, items in rb.items():
                fc = res.fields[(fam, path)]
                now = {oid for _, oid in ra.get(path, [])}
                for space, oid in items:
                    fc.before += 1
                    if died and path.startswith(("alive_data", "court_data", "landed_data")):
                        fc.died += 1
                        continue
                    t = j.target(space, oid)
                    if t is None:
                        if space == "character" and oid in j.refused:
                            fc.refused += 1
                        else:
                            fc.ends_gone += 1
                        continue
                    if t in now:
                        fc.kept += 1
                        continue
                    verdict = "gone" if is_list(path) or not now else "changed"
                    setattr(fc, verdict, getattr(fc, verdict) + 1)
                    realm = in_realm(akind, aid)
                    fc.lost_in_realm += realm
                    if len(fc.examples) < cap:
                        fc.examples.append({"entry": eid, "target": oid, "verdict": verdict, "now": sorted(now)[:5],
                                            "realm": realm})
    res.refused = dict(j.refused)
    res.one_sided = one_sided(after)
    return res


def one_sided(side: Side) -> dict[str, list]:
    """The three facts the game keeps in two places, counted where only one place holds them."""
    out: dict[str, list] = defaultdict(list)
    char_claims, title_claims = set(), set()
    for kind in CHAR_KINDS:
        for cid, e in side.entries.get(kind, {}).items():
            for path, space, oid in T.references(side.g, e, kind):
                if path == "alive_data/claim/[]/title":
                    char_claims.add((cid, oid))
    liege_of, vassals_of = {}, defaultdict(set)
    for tid, e in side.entries.get(TITLE_KIND, {}).items():
        for path, space, oid in T.references(side.g, e, TITLE_KIND):
            if path == "claim/*":
                title_claims.add((oid, tid))
            elif path == "de_jure_liege":
                liege_of[tid] = oid
            elif path == "de_jure_vassals/*":
                vassals_of[tid].add(oid)
    out["claim: character only"] = sorted(char_claims - title_claims)
    out["claim: title only"] = sorted(title_claims - char_claims)
    out["de jure: liege names a parent that does not list it"] = sorted(
        (t, p) for t, p in liege_of.items() if t not in vassals_of.get(p, ()))
    out["de jure: parent lists a vassal whose liege is another"] = sorted(
        (p, v) for p, vs in vassals_of.items() for v in vs if liege_of.get(v) != p)
    contract_liege, listed = {}, set()
    for kind in CONTRACT_KINDS:
        for kid, e in side.entries.get(kind, {}).items():
            for path, space, oid in T.references(side.g, e, kind):
                if path.endswith("liege"):
                    contract_liege[kid] = oid
    for kind in CHAR_KINDS:
        for cid, e in side.entries.get(kind, {}).items():
            for path, space, oid in T.references(side.g, e, kind):
                if path == "landed_data/vassal_contracts/*":
                    listed.add((cid, oid))
    out["contract: not in its liege's list"] = sorted(
        (k, lg) for k, lg in contract_liege.items() if (lg, k) not in listed)
    return out


def report(res: Result, labels: tuple[str, str], cap: int) -> str:
    lines = [f"relations, {labels[0]} -> {labels[1]}"]
    if res.refused:
        lines.append(f"join refused (same id, different birth; never compared): {len(res.refused)}: "
                     + ", ".join(f"{c} ({b} / {a})" for c, (b, a) in list(res.refused.items())[:cap]))
    lines.append("entries with no counterpart after: " + (", ".join(f"{k} {n:,}" for k, n in
                                                                   res.entries_gone.most_common()) or "none"))
    head = ["field", "before", "kept", "changed", "gone", "lost in realm", "ends gone", "join refused",
            "source died"]
    rows = []
    for (fam, path), fc in sorted(res.fields.items(), key=lambda kv: -(kv[1].changed + kv[1].gone)):
        if fc.changed + fc.gone == 0 and fc.before < 1:
            continue
        rows.append([f"{fam}: {path}", f"{fc.before:,}", f"{fc.kept:,}", f"{fc.changed:,}", f"{fc.gone:,}",
                     f"{fc.lost_in_realm:,}", f"{fc.ends_gone:,}", f"{fc.refused:,}", f"{fc.died:,}"])
    lines.append(S.table(head, rows, [int(r[3].replace(",", "")) + int(r[4].replace(",", "")) > 0 for r in rows]))
    lines.append("\none-sided pairs in after:")
    for name, items in res.one_sided.items():
        lines.append(f"  {name}: {len(items):,}" + (f"  e.g. {items[:min(cap, 5)]}" if items else ""))
    if res.contracts_gone:
        lines.append(f"\nvassal contracts with no counterpart after: {len(res.contracts_gone):,} "
                     f"(id, vassal, liege): {res.contracts_gone[:cap]}")
    lost = [(k, fc) for k, fc in res.fields.items() if fc.examples]
    if lost:
        lines.append("\nlost relations, first instances per field (entry -> target before; now):")
        for (fam, path), fc in sorted(lost, key=lambda kv: -(kv[1].changed + kv[1].gone))[:25]:
            ex = "; ".join(f"{x['entry']}->{x['target']} {x['verdict']}{' [realm]' if x['realm'] else ''}"
                           f" now {x['now']}" for x in fc.examples[:min(cap, 4)])
            lines.append(f"  {fam}: {path}: {ex}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="relations", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 2)[2])
    ap.add_argument("saves", nargs=2, metavar="[label=]save", help="the save before, then the save after")
    ap.add_argument("--all", action="store_true", help="every database the catalogue knows, not only characters, "
                                                       "titles and vassal contracts")
    ap.add_argument("--kinds", metavar="K,...", help="these sections only (e.g. living,landed_titles/landed_titles)")
    ap.add_argument("--cap", type=int, default=10, metavar="N", help="instances shown per field (default 10)")
    ap.add_argument("--json", metavar="FILE", help="also write the counts and instances to this JSON file")
    ap.add_argument("--saves-file", "--saves", dest="saves_file", metavar="FILE", help="names for @name")
    a = ap.parse_args(argv)
    kinds = (tuple(k for secs in ID.SPACES.values() for k in secs) if a.all
             else tuple(a.kinds.split(",")) if a.kinds else DEFAULT_KINDS)
    try:
        (lb, pb), (la, pa) = S.parse(a.saves, S.read_names(a.saves_file))
        b, af = S.open_save(lb, pb), S.open_save(la, pa)
    except S.SavesError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    res = compare(Side.read(b.gamestate, kinds), Side.read(af.gamestate, kinds), kinds, a.cap)
    print(f"{lb}: {pb} (game {b.version or '?'}, {b.date or '?'})\n{la}: {pa} (game {af.version or '?'}, "
          f"{af.date or '?'})")
    print(report(res, (lb, la), a.cap))
    if a.json:
        out = {"fields": {f"{k[0]}: {k[1]}": vars(v) for k, v in res.fields.items()},
               "entries_gone": dict(res.entries_gone), "contracts_gone": res.contracts_gone,
               "one_sided": {k: v for k, v in res.one_sided.items()},
               "refused": {str(c): [str(x) for x in v] for c, v in res.refused.items()}}
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1, default=str)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
