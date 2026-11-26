"""SUPERSEDED AND WRONG (2026-11-25 21:53): its lookup reads `(\\d+)=(\\d+)`, which takes `han_1176` as `1176` and joins
unrelated people. Use `python -m ck3_save_migrator.toolbox.census` (or `ck3update tools run census`), which calls
translate.character_lookup. The corrected counts are in the census note's addendum of 21:53. Kept as the record of
the run that note first reported.

The director's census question (2026-11-25, design `2026-11-24__11-54-09__dev-workflow-process__historys-people-saints-
and-the-religion-rules-clears.md`, addendum 07:09): of the reference game's characters authored in the game's history
files, which does the campaign lack, joined by history id?

    python tests/one-offs/thinking/history_people_census.py <reference.ck3> <campaign.ck3> [--check <ref id>=<camp id> ...]

A save's `character_lookup` maps history id to the save's character id. Read-only on both saves.

Prints: (1) characters in the reference with a history id, and how many of those are alive (in `living`); (2) how many
of those the campaign has by the same history id, alive or dead; (3) of the reference's ones the campaign lacks: how
many hold land in the reference (`landed_data` with a domain), how many are courtiers (`court_data.employer`), and how
many are a child or spouse of a character the campaign has (by history id). With --check, first prints the history
id each given character has in each save, so the join can be checked on a known pair.

PREDICTION (written before the first run): (1) about 20,000 to 30,000 with a history id in the reference, most of
them dead (history ends at 987); a few thousand alive. (2) The campaign has most of the alive ones' history ids (it
started from the same history in 2022), around 80%. (3) The lacked alive ones are mostly courtiers and kin rather
than landed (the transplant carries landed rulers of the new map), so landed under 10% of the lacked.
CONTROL: the known pairs (Rainier 16086 in the reference and 6480 in the lead's build; Sigebert 21568 and 9136)
must show the same history id on both sides; if not, the join is wrong and nothing after it is trusted.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

_PAIR = re.compile(rb"(\d+)\s*=\s*(\d+)")
_EMPLOYER = re.compile(rb"\n\t+employer=(\d+)")
_DOMAIN = re.compile(rb"\n\t+domain=\{\s*\d")
_CHILD = re.compile(rb"\n\t+child=\{([^}]*)\}")
_SPOUSE = re.compile(rb"\n\t+(?:primary_)?spouse=(\d+)")


def lookup(g: bytes) -> dict[int, int]:
    """character id -> history id, from character_lookup (history id = character id pairs)."""
    b = gs.find_section(g, "character_lookup")
    return {int(c): int(h) for h, c in _PAIR.findall(g, b.open, b.close)}


def homes(g: bytes) -> tuple[dict[int, gs.Block], set[int]]:
    """(living character id -> its block, every dead character id)."""
    living = {int(e.key): e for e in gs.iter_entries(g, *gs.find_section(g, "living").body) if e.key and e.key.isdigit()}
    dead: set[int] = set()
    for path in ("dead_unprunable", "characters/dead_prunable", "characters/dead_unprunable"):
        try:
            blk = gs.locate(g, path)
        except gs.GamestateError:
            continue
        dead |= {int(e.key) for e in gs.iter_entries(g, *blk.body) if e.key and e.key.isdigit()}
    return living, dead


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("reference")
    ap.add_argument("campaign")
    ap.add_argument("--check", nargs="*", default=[], metavar="REF=CAMP")
    a = ap.parse_args(argv)
    ref, camp = read_save(a.reference).gamestate, read_save(a.campaign).gamestate
    rl, cl = lookup(ref), lookup(camp)
    print(f"reference: character_lookup {len(rl):,} pairs; campaign: {len(cl):,} pairs")
    for pair in a.check:
        r, c = (int(x) for x in pair.split("="))
        print(f"  check: reference {r} has history id {rl.get(r)}; campaign {c} has history id {cl.get(c)}; "
              f"{'AGREE' if rl.get(r) is not None and rl.get(r) == cl.get(c) else 'DIFFER'}")
    r_living, r_dead = homes(ref)
    c_living, c_dead = homes(camp)
    camp_hist = {h: c for c, h in cl.items()}
    with_hist = {c: h for c, h in rl.items()}
    alive = {c: h for c, h in with_hist.items() if c in r_living}
    print(f"\n(1) reference characters with a history id: {len(with_hist):,}; alive (in living): {len(alive):,}; "
          f"dead: {sum(1 for c in with_hist if c in r_dead):,}; neither home: "
          f"{sum(1 for c in with_hist if c not in r_living and c not in r_dead):,}")
    has = {c: camp_hist[h] for c, h in alive.items() if h in camp_hist}
    has_alive = sum(1 for cc in has.values() if cc in c_living)
    has_dead = sum(1 for cc in has.values() if cc in c_dead)
    print(f"(2) of the {len(alive):,} alive, the campaign has {len(has):,} by history id "
          f"({100 * len(has) / max(len(alive), 1):.1f}%): {has_alive:,} alive there, {has_dead:,} dead there, "
          f"{len(has) - has_alive - has_dead:,} in neither home")
    lacked = [c for c in alive if c not in has]
    camp_has_hist = set(camp_hist)
    landed = courtier = kin = 0
    for c in lacked:
        e = r_living[c]
        body = ref[e.open:e.close]
        if _DOMAIN.search(body):
            landed += 1
        if _EMPLOYER.search(body):
            courtier += 1
        kids = [int(x) for x in b" ".join(_CHILD.findall(body)).split()]
        spouses = [int(x) for x in _SPOUSE.findall(body)]
        if any(rl.get(k) in camp_has_hist for k in kids + spouses):
            kin += 1
    print(f"(3) alive in the reference, lacked by the campaign: {len(lacked):,}; of them landed (a domain) {landed:,}, "
          f"courtiers (an employer) {courtier:,}, a child or spouse of someone the campaign has {kin:,} "
          f"(the three overlap)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
