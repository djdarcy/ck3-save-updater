"""arenas: where an update's output disagrees with the settlement rule, county by county, by the step the rule takes.

    python -m ck3_save_migrator.toolbox.arenas before=Old.ck3 out=Updated.ck3 --old-version 1.8.1
    python -m ck3_save_migrator.toolbox.arenas before=v17.ck3 out=Updated.ck3 --old-version 1.20.1.2 \\
        --earliest Original.ck3 --inherited
    python -m ck3_save_migrator.toolbox.arenas ... --parts       compare every part's holder, not only the capital's
    python -m ck3_save_migrator.toolbox.arenas ... --realm       split the disagreements by the player's realm

An *arena* is a county whose land the new map redrew (or, with --inherited, one an earlier update left with its
capital held by someone other than its count). For each, the settlement rule (`settlement.settle`, on the adapter's
arena, `settlement_ck3.arenas`) says who should hold the county and its parts; this compares that with the output.

Prints the counts: how many arenas, how many the output already agrees with, how many differ by each step the rule
takes, and how many the rule gives no allocation (and why). Then one row per disagreeing arena: the rule's holder (and
liege), the output's holder, the capital, and the rule's exchanges.

By default an arena agrees when the output's county holder is the rule's and the required capital is held by the rule's
holder or by nobody (the check unit 4's slice re-ran each unit, arena_consumer_count.py). --parts asks more: every part
the rule moves must be held as the rule says (adapter_table.py's reading). --realm splits the disagreements as
split_79.py did: won from a reference character or from a campaign person, and by members of the player's realm or not.

Read-only. Needs the game folder for the new map: --game-dir, else $CK3_GAME_DIR, else the install the package finds
through Steam's own records.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from pathlib import Path

from .. import deadtitles as D
from .. import settlement as S
from .. import settlement_ck3 as A
from . import saves as S2

def game_dir(explicit: str | None) -> Path | None:
    """The game folder: --game-dir, else $CK3_GAME_DIR, else what the package finds through Steam's own records
    (discover.discover_games, the same search ``ck3update lint`` uses); the newest install first. None when there is
    none."""
    from ..discover import discover_games
    found = discover_games(explicit, os.environ.get("CK3_GAME_DIR"))
    return found[0].path if found else None


def compare(arenas: list, out_titles: dict, parts: bool = False) -> tuple[Counter, list]:
    """(counts, rows): rows are (arena, allocation, the output's county holder, capital, the capital's holder) for
    each disagreeing arena."""
    n, rows = Counter(), []
    for a in arenas:
        al = S.settle(a)
        cap = next((p.id for p in a.parts if p.required), None)
        if al.holder is None:
            n[f"no allocation ({al.step or 'refusal'})"] += 1
            continue
        holder = out_titles.get(a.id, (None, None))[1]
        cap_holder = out_titles.get(cap, (None, None))[1] if cap else None
        ok = holder == al.holder and (cap is None or cap_holder in (al.holder, None))
        if ok and parts:
            ok = all(out_titles.get(pt, (None, None))[1] == who for pt, who in al.parts.items() if who is not None)
        if ok:
            n["output agrees"] += 1
            continue
        n[f"differs, step {al.step}"] += 1
        rows.append((a, al, holder, cap, cap_holder))
    return n, rows


def realm_split(rows: list, g: bytes, player: int | None) -> Counter:
    """split_79's split: who the output has instead (a reference character, another campaign person, nobody), and
    whether the rule's holder is inside the player's realm (by the output's liege chain)."""
    titles = A._titles(g)
    key_of = {i: k for k, (i, _) in titles.items()}
    _, _, lieges, _ = A._people(g, key_of)

    def inside(p):
        seen = set()
        while p is not None and p not in seen:
            if p == player:
                return True
            seen.add(p)
            p = lieges.get(p)
        return False
    out = Counter()
    for a, al, holder, _, _ in rows:
        instead = "nobody" if holder is None else ("a campaign person" if holder in a.people else "a reference character")
        out[f"{al.step}: the output has {instead}; the rule's holder {'in' if inside(al.holder) else 'outside'} "
            f"the player's realm"] += 1
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="arenas", description=(__doc__ or "").split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("before", help="the save the update read: [label=]path (the 1.8.1 original, or v17 for the 1.20 path)")
    ap.add_argument("output", help="the update's output: [label=]path")
    ap.add_argument("--old-version", required=True, help="the before save's map: 1.8.1, 1.20.1.2, ...")
    ap.add_argument("--earliest", help="the campaign's earliest save, for the 1.20 path (the original)")
    ap.add_argument("--inherited", action="store_true", help="also the counties an earlier update left (1.20 path)")
    ap.add_argument("--parts", action="store_true", help="every part must be held as the rule says")
    ap.add_argument("--realm", action="store_true", help="split the disagreements by realm and by who has them instead")
    ap.add_argument("--list", type=int, default=40, help="rows shown (default 40; 0 for all)")
    ap.add_argument("--game-dir", help="the game's 'game' folder (default: $CK3_GAME_DIR, else the install the "
                                       "package finds through Steam)")
    a = ap.parse_args(argv)
    try:
        game = game_dir(a.game_dir)
    except (OSError, ValueError) as e:                 # a --game-dir that is not a game folder is refused by discover
        print(f"arenas: {e}", file=sys.stderr)
        return 2
    new_lt = game / "common" / "landed_titles" if game else None
    if new_lt is None or not new_lt.is_dir():
        print(f"arenas: no game folder with common/landed_titles found{f' at {game}' if game else ''} "
              "(give --game-dir)", file=sys.stderr)
        return 2
    old_lt, why = D.old_map(None, a.old_version)
    if old_lt is None:
        print(f"arenas: no map for {a.old_version}: {why}", file=sys.stderr)
        return 2
    try:
        (bl, bp), (ol, op) = S2.parse([a.before, a.output])
        before, out = S2.open_save(bl, bp), S2.open_save(ol, op)
        earliest = S2.open_save("earliest", Path(a.earliest)).gamestate if a.earliest else None
    except S2.SavesError as e:
        print(f"arenas: {e}", file=sys.stderr)
        return 2
    arenas = A.arenas(before.gamestate, old_lt, new_lt, earliest=earliest)
    if a.inherited:
        arenas += A.arenas(before.gamestate, old_lt, new_lt, earliest=earliest, inherited=True)
    n, rows = compare(arenas, A._titles(out.gamestate), parts=a.parts)
    print(f"{ol} against the rule ({bl}, map {a.old_version}): {len(arenas)} arenas")
    for k, v in sorted(n.items(), key=lambda kv: (kv[0] != "output agrees", -kv[1], kv[0])):
        print(f"  {v:5}  {k}")
    if a.realm and rows:
        from ..land import _PLAYED                     # the land check's own reading of the player
        m = _PLAYED.search(out.gamestate)
        print("\nthe disagreements, split:")
        for k, v in realm_split(rows, out.gamestate, int(m.group(1)) if m else None).most_common():
            print(f"  {v:5}  {k}")
    shown = sorted(rows, key=lambda r: (r[1].step or "", r[0].id))
    for a_, al, holder, cap, cap_holder in (shown if a.list == 0 else shown[:a.list]):
        print(f"  {a_.id} [{al.step}]: rule {al.holder}{f' (liege {al.liege})' if al.liege else ''}; output {holder}; "
              f"capital {cap} held by {cap_holder}; exchanges {al.exchanges}")
    if a.list and len(rows) > a.list:
        print(f"  ... {len(rows) - a.list} more (--list 0)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
