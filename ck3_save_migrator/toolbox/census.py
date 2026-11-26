"""census: which characters a reference save's history gives an id that a campaign save lacks, joined by history id.

    python -m ck3_save_migrator.toolbox.census [label=]REFERENCE.ck3 [label=]CAMPAIGN.ck3 [--check R=C ...] [--list N]

A save's ``character_lookup`` maps each history id (the id a character has in the game's history files) to the
save's own character id. The two saves are joined on it, so a character is the same person in both whatever id each
save gave him. Read-only: nothing is written.

Prints, for the reference: how many characters have a history id, and how many of those are alive; how many of the
alive ones the campaign has (alive or dead there); and of those it lacks, how many hold land, how many have an
employer, and how many are a child or spouse of someone the campaign has (the three overlap). ``--check`` first
prints the history id each side gives a known pair (reference id = campaign id): when they differ, the join is wrong
and nothing after it can be trusted, and the exit code is 1. ``--list N`` names the first N lacked ones who hold land.

Every field is read by the grammar of the character's own record (``landed_data`` / ``domain``, ``court_data`` /
``employer``, ``family_data`` / ``child``, ``spouse``, ``primary_spouse``), whatever its indentation.

What it cannot tell: a campaign save keeps only the characters still in it, so a history character who lived and
died in the campaign and was then pruned counts here as lacked.

Built 2026-11-25 from the director's census one-off (tests/one-offs/thinking/history_people_census.py), whose
counts on the 1.21 reference game and the campaign's 1.20 save are in the note of 2026-11-25 11:46.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field

from .. import gamestate as gs
from .. import translate as T
from . import saves as S

DEAD_HOMES = ("dead_unprunable", "characters/dead_prunable", "characters/dead_unprunable")


def lookup(g: bytes) -> dict[int, str]:
    """character id -> history id, the package's own reading of ``character_lookup`` (``translate.character_lookup``)
    turned round. A history id is text, not a number: most are numbers (``100``), but many are words or carry a
    prefix (``han_1176``, ``188854bis``), and ``han_1176`` is not the person ``1176``. (The census one-off of
    2026-11-25 read the section with its own ``(\\d+)=(\\d+)`` and made that very mistake, which the package had fixed
    on 2026-10-26.)"""
    return {cid: hist for hist, cid in T.character_lookup(g).items()}


def homes(g: bytes) -> tuple[dict[int, gs.Block], set[int]]:
    """(living character id -> its record, every dead character id)."""
    living = {int(e.key): e for e in gs.iter_entries(g, *gs.find_section(g, "living").body)
              if e.key and e.key.isdigit()}
    dead: set[int] = set()
    for path in DEAD_HOMES:
        try:
            blk = gs.locate(g, path)
        except gs.GamestateError:
            continue
        dead |= {int(e.key) for e in gs.iter_entries(g, *blk.body) if e.key and e.key.isdigit()}
    return living, dead


@dataclass
class Facts:
    landed: bool = False
    employer: int | None = None
    kin: list[int] = field(default_factory=list)      # children and spouses
    name: str = ""


def facts(g: bytes, record: gs.Block) -> Facts:
    """What the census asks of one character's record, read from its own children by the grammar."""
    f = Facts()
    for c in gs.iter_children(g, *record.body):
        if c.key == b"first_name":
            f.name = g[c.value_start:c.value_end].strip(b'"').decode("utf-8", "replace")
        elif c.block is not None and c.key in (b"landed_data", b"court_data", b"family_data"):
            for d in gs.iter_children(g, *c.block.body):
                value = g[d.value_start:d.value_end]
                if c.key == b"landed_data" and d.key == b"domain" and d.block is not None:
                    f.landed = any(ch.isdigit() for ch in g[d.block.open:d.block.close].decode("ascii", "replace"))
                elif c.key == b"court_data" and d.key == b"employer" and value.isdigit():
                    f.employer = int(value)
                elif c.key == b"family_data" and d.key in (b"child", b"spouse", b"primary_spouse"):
                    ids = g[d.block.open + 1:d.block.close] if d.block is not None else value
                    f.kin += [int(x) for x in ids.split() if x.isdigit()]
    return f


@dataclass
class Census:
    ref_pairs: int
    camp_pairs: int
    with_history: int
    alive: int
    dead: int
    neither: int
    has: int
    has_alive: int
    has_dead: int
    lacked: list[tuple[int, str, Facts]]     # (reference id, history id, facts), in reference id order

    @property
    def landed(self) -> int:
        return sum(1 for *_, f in self.lacked if f.landed)

    @property
    def courtiers(self) -> int:
        return sum(1 for *_, f in self.lacked if f.employer is not None)


def census(ref: bytes, camp: bytes) -> tuple[Census, dict[int, str], dict[int, str]]:
    """The census of ``ref`` against ``camp``, with each save's lookup (character id -> history id)."""
    rl, cl = lookup(ref), lookup(camp)
    r_living, r_dead = homes(ref)
    c_living, c_dead = homes(camp)
    camp_by_hist = {h: c for c, h in cl.items()}
    alive = {c: h for c, h in rl.items() if c in r_living}
    has = {c: camp_by_hist[h] for c, h in alive.items() if h in camp_by_hist}
    lacked = [(c, alive[c], facts(ref, r_living[c])) for c in sorted(alive) if c not in has]
    camp_hist = set(camp_by_hist)
    for _, _, f in lacked:
        f.kin = [k for k in f.kin if rl.get(k) in camp_hist]      # only kin the campaign has
    return Census(len(rl), len(cl), len(rl), len(alive), sum(1 for c in rl if c in r_dead),
                  sum(1 for c in rl if c not in r_living and c not in r_dead), len(has),
                  sum(1 for cc in has.values() if cc in c_living), sum(1 for cc in has.values() if cc in c_dead),
                  lacked), rl, cl


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="census", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 2)[2])
    ap.add_argument("saves", nargs=2, metavar="[label=]save", help="the reference save, then the campaign save")
    ap.add_argument("--check", nargs="*", default=[], metavar="R=C",
                    help="known pairs, reference id = campaign id: their history ids should agree")
    ap.add_argument("--list", type=int, default=0, metavar="N", help="name the first N lacked ones who hold land")
    ap.add_argument("--saves-file", "--saves", dest="saves_file", metavar="FILE", help="names for @name")
    a = ap.parse_args(argv)
    try:
        (rlabel, rpath), (clabel, cpath) = S.parse(a.saves, S.read_names(a.saves_file))
        ref, camp = S.open_save(rlabel, rpath), S.open_save(clabel, cpath)
        pairs = [tuple(int(x) for x in p.split("=")) for p in a.check]
    except S.SavesError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except ValueError:
        print(f"ERROR: --check takes reference id = campaign id, numbers: {' '.join(a.check)}", file=sys.stderr)
        return 2
    c, rl, cl = census(ref.gamestate, camp.gamestate)
    print(f"reference {ref.label}: {ref.path} (game {ref.version or '?'}, {ref.date or '?'}); "
          f"character_lookup {c.ref_pairs:,} pairs")
    print(f"campaign  {camp.label}: {camp.path} (game {camp.version or '?'}, {camp.date or '?'}); "
          f"character_lookup {c.camp_pairs:,} pairs")
    wrong = 0
    for r, k in pairs:
        agree = rl.get(r) is not None and rl.get(r) == cl.get(k)
        wrong += not agree
        print(f"  check: reference {r} has history id {rl.get(r)}; campaign {k} has history id {cl.get(k)}; "
              f"{'AGREE' if agree else 'DIFFER'}")
    if wrong:
        print(f"  {wrong} known pair(s) differ: the join is wrong, and nothing below can be trusted")
    print(f"\n(1) reference characters with a history id: {c.with_history:,}; alive: {c.alive:,}; dead: {c.dead:,}; "
          f"in neither home: {c.neither:,}")
    print(f"(2) of the {c.alive:,} alive, the campaign has {c.has:,} by history id "
          f"({100 * c.has / max(c.alive, 1):.1f}%): {c.has_alive:,} alive there, {c.has_dead:,} dead there, "
          f"{c.has - c.has_alive - c.has_dead:,} in neither home")
    kin = sum(1 for *_, f in c.lacked if f.kin)
    print(f"(3) alive in the reference, lacked by the campaign: {len(c.lacked):,}; of them hold land {c.landed:,}, "
          f"have an employer {c.courtiers:,}, a child or spouse of someone the campaign has {kin:,} (they overlap)")
    if a.list:
        rows = [[str(r), str(h), f.name or "?", "yes" if f.kin else ""] for r, h, f in c.lacked if f.landed]
        print(f"\nthe first {min(a.list, len(rows))} of {len(rows):,} lacked who hold land:")
        print(S.table(["reference id", "history id", "name", "kin in campaign"], rows[:a.list]))
    print("\nNot told apart: a history character who lived and died in the campaign and was pruned counts as lacked.")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
