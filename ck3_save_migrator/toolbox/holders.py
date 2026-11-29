"""holders: who holds what across saves, oldest first: by person, by title, the largest holders, or who changed rank.

    python -m ck3_save_migrator.toolbox.holders ours=Ours.ck3 resave=Resave.ck3 --who Jiong
    python -m ck3_save_migrator.toolbox.holders a.ck3 b.ck3 --who 67121329,16826551
    python -m ck3_save_migrator.toolbox.holders a.ck3 b.ck3 --title c_tivoli,c_segni,d_latium
    python -m ck3_save_migrator.toolbox.holders a.ck3 b.ck3 --top 5
    python -m ck3_save_migrator.toolbox.holders before=a.ck3 after=b.ck3 --rank-changes

The question it answers: "who holds these titles, or what does this person hold, at each point along the line, who
is his liege, and is he in the player's realm?" Three probes written on 2026-11-24 were this one question.

  --who     a character by number, or everyone whose first name starts with the text; several, comma-separated.
            For each: how many titles he holds, by tier, his liege, whether he is in the player's realm.
            --list adds a row for every title he holds in any of the saves.
  --title   title keys, comma-separated: who holds each, and whether that holder is in the player's realm.
  --top N   the N characters who hold the most titles in each save.
  --rank-changes
            between the first save and the last: every character whose highest title moved to another tier,
            grouped by the move (b -> c: barons who became counts), each with his liege before and after. A liege
            he had before and has not after is marked LOST LIEGE. (2026-11-24: the game's conversion promoted five
            barons of the realm to counts and left them without a liege; this grouping is what showed it.)
  --realm   between the first save and the last: who left the player's realm (gone from the living, or alive and
            out, landed or not, with his liege after) and who joined it.
  --dejure [TIER]
            titles of a tier (c, counties, by default) whose de jure liege differs, first save to last, grouped by
            the last save's liege; a liege the first save lacks is marked. Keys are read whole by the grammar
            (c_BAL_anbyeon, d_tao-klarjeti).
  --created [TIERS], --removed [TIERS]
            titles the last save has and the first lacks, with their holder and whether he is in the realm; and the
            reverse, with who held them and what he holds after ("dead" when he is gone). Default tiers cdke.
  --capitals
            in each save: held counties with no capital flag, with two, or whose flagged capital barony another
            holds or nobody holds. A game-written save has none (3,549 of 3,549 sound in a fresh 1.21 game, 2,571
            of 2,571 in the 1.8.1 original). A noble family's title (c_nf_*) has no baronies and is not judged.
            A capital nobody holds is split, with the game folder, into "no holding yet" (its province has no
            holding: the game builds one and gives it to the count at load) and "with a holding" (a real fault).
  --displaced
            between the first save and the last: for each county that changed hands, where its old holder went:
            still landed, at a good court (the host alive and landed), at a bad court (dead or landless), at no
            court, or no longer living; and what became of the displaced rulers' own vassals (under a landed liege,
            under lieges who hold nothing, under no contract). Rows are shown for the counties whose old holder is
            not well placed; --list shows every one.

A row is marked * when the saves do not all agree. Each save is read once and remembered (see holdings.py), so asking
again, or asking another question of the same saves, is immediate; --forget removes what is remembered. Read-only on
the saves.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import saves as S
from .holdings import TIERS, Holdings, by_tier, load, tier, top_tier
from .holdings import clear as holdings_clear
from .holdings import folder as holdings_folder

NO_TITLE, UNHELD = "(no such title)", "(unheld)"


def find_people(spec: str, hs: list[Holdings]) -> list[str]:
    """The character ids a ``--who`` item names: itself when a number, else every character, in any of the saves,
    whose first name starts with it (case ignored), most titles first."""
    if spec.isdigit():
        return [spec]
    want = spec.lower()
    found: dict[str, int] = {}
    for h in hs:
        held = h.held_by()
        for c, name in h.names.items():
            if name.lower().startswith(want):
                found[c] = max(found.get(c, 0), len(held.get(c, ())))
    return sorted(found, key=lambda c: (-found[c], int(c)))


def person_rows(c: str, hs: list[Holdings], with_list: bool, no_baronies: bool) -> tuple[list[list[str]], list[bool]]:
    held = [[k for k in h.held_by().get(c, []) if not (no_baronies and k.startswith("b_"))] for h in hs]
    known = [c in h.names or bool(ks) for h, ks in zip(hs, held)]
    rows = [
        ["titles held", *[str(len(ks)) if ok else "(not living)" for ks, ok in zip(held, known)]],
        ["by tier", *[by_tier(ks) for ks in held]],
        ["liege", *[h.liege_of(c) if ok else "-" for h, ok in zip(hs, known)]],
        ["in the player's realm", *[("yes" if c in h.realm else "no") if ok else "-" for h, ok in zip(hs, known)]],
    ]
    if with_list:
        every = sorted({k for ks in held for k in ks}, key=lambda k: (-TIERS.find(k[0]), k))
        rows += [[k, *["held" if k in ks else (hs[i].who(hs[i].titles[k]) if hs[i].titles.get(k) else
                                                 UNHELD if k in hs[i].titles else NO_TITLE)
                       for i, ks in enumerate(held)]] for k in every]
    return rows, [len(set(r[1:])) > 1 for r in rows]


def title_rows(keys: list[str], hs: list[Holdings]) -> tuple[list[list[str]], list[bool]]:
    rows = []
    for k in keys:
        cells = []
        for h in hs:
            if k not in h.titles:
                cells.append(NO_TITLE)
            elif not h.titles[k]:
                cells.append(UNHELD)
            else:
                cells.append(h.who(h.titles[k]) + ("  [realm]" if h.titles[k] in h.realm else ""))
        rows.append([k, *cells])
    return rows, [len(set(r[1:])) > 1 for r in rows]


def rank_changes(a: Holdings, b: Holdings) -> list[tuple[str, list[list[str]]]]:
    """``[(move, rows)]``: the characters whose highest tier differs between ``a`` and ``b``, grouped by the move,
    the largest group first. Only characters who hold land in both saves (a death or a first title is not a change
    of rank)."""
    ha, hb = a.held_by(), b.held_by()
    groups: dict[str, list[list[str]]] = {}
    for c in ha.keys() & hb.keys():
        ta, tb = top_tier(ha[c]), top_tier(hb[c])
        if ta == tb or "-" in (ta, tb):
            continue
        la, lb = a.liege_of(c), b.liege_of(c)
        lost = la != "none" and lb == "none"
        best = lambda ks, t: sorted(k for k in ks if k.startswith(t + "_"))[0]          # noqa: E731
        groups.setdefault(f"{ta} -> {tb}", []).append([
            b.who(c) if c in b.names else a.who(c), f"{best(ha[c], ta)} -> {best(hb[c], tb)}", la, lb,
            ("yes" if c in a.realm else "no") + " -> " + ("yes" if c in b.realm else "no"),
            "LOST LIEGE" if lost else ""])
    order = sorted(groups, key=lambda m: (-len(groups[m]), m))
    return [(m, sorted(groups[m], key=lambda r: (r[5] == "", r[0]))) for m in order]


def realm_changes(a: Holdings, b: Holdings) -> tuple[dict[str, int], list[list[str]], list[list[str]]]:
    """Who left the player's realm and who joined it, from ``a`` to ``b``: (counts by kind, rows of those who left,
    rows of those who joined). Someone who left is "gone from the living" (not among ``b``'s living) or "alive,
    out", landed or not (holding any title in ``b``)."""
    ra, rb = set(a.realm), set(b.realm)
    held_a, held_b = a.held_by(), b.held_by()
    kinds: dict[str, int] = {}
    left, joined = [], []
    for c in sorted(ra - rb, key=int):
        kind = ("gone from the living" if c not in b.names
                else "alive, out, " + ("landed" if held_b.get(c) else "unlanded"))
        kinds[kind] = kinds.get(kind, 0) + 1
        left.append([a.who(c), kind, top_tier(held_a.get(c, [])), str(len(held_a.get(c, []))),
                     b.liege_of(c) if c in b.names else "-"])
    for c in sorted(rb - ra, key=int):
        kind = "landed" if held_b.get(c) else "unlanded"
        kinds["joined, " + kind] = kinds.get("joined, " + kind, 0) + 1
        joined.append([b.who(c), kind, top_tier(held_b.get(c, [])), str(len(held_b.get(c, []))), b.liege_of(c)])
    return kinds, left, joined


def dejure_changes(a: Holdings, b: Holdings, tier_: str) -> tuple[int, dict[str, list[tuple[str, str]]]]:
    """Titles of one tier whose de jure liege differs from ``a`` to ``b``: (titles of that tier in both, ``b``'s
    liege -> [(title, ``a``'s liege)]), each group sorted. A liege that does not exist in ``a`` shows as itself; its
    absence is what the caller marks."""
    both = sorted(k for k in a.dejure if k in b.dejure and tier(k) == tier_)
    groups: dict[str, list[tuple[str, str]]] = {}
    for k in both:
        if a.dejure[k] != b.dejure[k]:
            groups.setdefault(b.dejure[k] or "(none)", []).append((k, a.dejure[k] or "(none)"))
    return len(both), groups


def title_set_changes(a: Holdings, b: Holdings, tiers: str) -> tuple[list[list[str]], list[list[str]]]:
    """(rows for the titles ``b`` has and ``a`` lacks, rows for the titles ``a`` has and ``b`` lacks), of the given
    tiers. A created title's row: key, its holder in ``b``, whether he is in ``b``'s realm, and whether he held land in
    ``a``. A removed title's row: key, its holder in ``a``, whether he was in ``a``'s realm, and what he holds in ``b``
    ("dead" when he is not among ``b``'s living)."""
    ra, rb = set(a.realm), set(b.realm)
    held_a, held_b = a.held_by(), b.held_by()
    created, removed = [], []
    for k in sorted(set(b.titles) - set(a.titles)):
        if tier(k) in tiers:
            h = b.titles[k]
            created.append([k, b.who(h) if h else UNHELD, "yes" if h in rb else "no" if h else "-",
                            by_tier(held_a.get(h, [])) if h else "-"])
    for k in sorted(set(a.titles) - set(b.titles)):
        if tier(k) in tiers:
            h = a.titles[k]
            after = "-" if not h else ("dead" if h not in b.names else by_tier(held_b.get(h, [])))
            removed.append([k, a.who(h) if h else UNHELD, "yes" if h in ra else "no" if h else "-", after])
    return created, removed


GOOD_COURT, BAD_COURT, NO_COURT = "at a good court", "at a bad court", "at no court"


def displaced(a: Holdings, b: Holdings) -> tuple[dict[str, int], list[list[str]], dict[str, int]]:
    """Where the old holders of the counties that changed hands went, from ``a`` to ``b``: (count by fate, one row per
    county [key, old holder, new holder, fate, detail], count by what became of the displaced rulers' own vassals).

    A county changed hands when ``a`` and ``b`` both have it and its holder differs (a county unheld in ``a`` is not
    counted). Its old holder is, in ``b``: not among the living; still landed (holds a title); at a good court (his
    employer is alive and holds a title, even one who lost a county himself); at a bad court (his employer is dead or
    holds nothing); or at no court. Each vassal
    whose contract in ``a`` named a displaced ruler is, in ``b``: not living; under a landed liege; under lieges who
    hold nothing; or under no contract. (2026-11-28, the lead's check_won_courts.py, the director's court check for
    the settlement rule's "won" counties.)"""
    moved = sorted(k for k, x in a.titles.items() if k.startswith("c_") and x and k in b.titles and b.titles[k] != x)
    gone = {a.titles[k] for k in moved}
    held_b = b.held_by()
    fates: dict[str, int] = {}
    rows = []
    for k in moved:
        x = a.titles[k]
        detail = ""
        if x not in b.names:
            fate = "not among the living"
        elif held_b.get(x):
            fate, detail = "still landed", by_tier(held_b[x])
        elif not b.employers.get(x):
            fate = NO_COURT
        else:
            host = b.employers[x]
            # a host who lost a county and holds others keeps a court (2026-11-29, the lead: c_chiny's Siegfried at
            # Julienne's court read "bad" because she lost c_echternach, though she holds plenty)
            why = "dead" if host not in b.names else "landless" if not held_b.get(host) else ""
            fate, detail = (BAD_COURT, f"{b.who(host)}: {why}") if why else (GOOD_COURT, b.who(host))
        fates[fate] = fates.get(fate, 0) + 1
        rows.append([k, a.who(x), b.who(b.titles[k]), fate, detail])
    vassals: dict[str, int] = {}
    for v, lieges in a.lieges.items():
        for d in lieges:
            if d not in gone:
                continue
            after = b.lieges.get(v) or []
            kind = ("vassal not living" if v not in b.names else "under a landed liege"
                    if any(held_b.get(lg) for lg in after) else "under lieges who hold nothing" if after
                    else "under no contract")
            vassals[kind] = vassals.get(kind, 0) + 1
    return fates, rows, vassals


NO_HOLDING_YET = "capital unheld, no holding yet"
UNHELD_WITH_HOLDING = "capital unheld, with a holding"
UNHELD = "capital unheld"


def capital_faults(h: Holdings, barony_province: dict[str, int] | None = None) -> tuple[int, dict[str, list[str]]]:
    """(held counties, kind -> ["c_x: ..." rows]) for one save. A game-written save has none: every held county
    flags exactly one barony under it, and its count holds it (capital_flags.py's measure: 3,549 of 3,549 in a fresh
    1.21 game, 2,571 of 2,571 in the 1.8.1 original).

    A flagged capital nobody holds is split by ``barony_province`` (mapdata.barony_provinces) when given: *no holding
    yet* when its province has no holding (the game builds one and gives it to the count at load: the director's
    ruling (b), 2026-11-28, E53; R56 reports the same split), or *with a holding* (a real fault: none in a game-written
    save). Without the map the two are one kind, "capital unheld"."""
    caps = h.capitals()
    faults: dict[str, list[str]] = {"no capital flag": [], "two or more flags": [], "capital held by another": []}
    faults.update({NO_HOLDING_YET: [], UNHELD_WITH_HOLDING: []} if barony_province is not None else {UNHELD: []})
    have = set(h.with_holding)
    for county, flags in sorted(caps.items()):
        if not flags:
            faults["no capital flag"].append(county)
        elif len(flags) > 1:
            faults["two or more flags"].append(f"{county}: {', '.join(flags)}")
        elif h.titles.get(flags[0]) != h.titles[county]:
            row = (f"{county}: {flags[0]} held by {h.who(h.titles.get(flags[0]))}, "
                   f"the count is {h.who(h.titles[county])}")
            if h.titles.get(flags[0]):
                faults["capital held by another"].append(row)
            elif barony_province is None:
                faults[UNHELD].append(row)
            else:
                p = barony_province.get(flags[0])
                faults[UNHELD_WITH_HOLDING if p is not None and str(p) in have else NO_HOLDING_YET].append(row)
    return len(caps), faults


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="holders", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 3)[3] + "\n\n" + S.__doc__)
    ap.add_argument("saves", nargs="*", metavar="[label=]save", help="the saves, oldest first")
    ap.add_argument("--forget", action="store_true", help="remove every remembered save reading, and stop")
    ap.add_argument("--who", metavar="ID|NAME[,...]", help="what these characters hold")
    ap.add_argument("--title", metavar="KEY[,...]", help="who holds these titles")
    ap.add_argument("--top", type=int, metavar="N", help="the N largest holders in each save")
    ap.add_argument("--rank-changes", action="store_true", help="who moved to another tier, first save to last")
    ap.add_argument("--realm", action="store_true", help="who left the player's realm and who joined it, first save "
                                                         "to last")
    ap.add_argument("--dejure", metavar="TIER", nargs="?", const="c", choices=list(TIERS),
                    help="titles of a tier (default c, counties) whose de jure liege differs, first save to last, "
                         "grouped by the last save's liege")
    ap.add_argument("--created", metavar="TIERS", nargs="?", const="cdke",
                    help="titles the last save has and the first lacks (default tiers cdke: no baronies), with "
                         "their holder and whether he is in the realm")
    ap.add_argument("--removed", metavar="TIERS", nargs="?", const="cdke",
                    help="titles the first save has and the last lacks, with who held them and what he holds after")
    ap.add_argument("--capitals", action="store_true",
                    help="in each save: held counties with no capital flag, with two, or whose flagged capital "
                         "another holds (a game-written save has none)")
    ap.add_argument("--game-dir", help="with --capitals: the game folder, for which province each barony is in "
                                       "(default: $CK3_GAME_DIR, then discovery)")
    ap.add_argument("--capitals-list", type=int, default=5, metavar="N",
                    help="with --capitals: name the first N counties of each fault (default 5)")
    ap.add_argument("--displaced", action="store_true",
                    help="first save to last: where the old holders of the counties that changed hands went (still "
                         "landed, at a good court, a bad court, no court), and their vassals' lieges")
    ap.add_argument("--list", action="store_true", help="with --who: a row for every title held; with --displaced: "
                                                        "every county, not only those whose old holder is not at a "
                                                        "good court or still landed")
    ap.add_argument("--no-baronies", action="store_true", help="with --who: leave baronies out")
    ap.add_argument("--changed", action="store_true", help="only the rows that differ")
    ap.add_argument("--fresh", action="store_true", help="read every save again, whatever is remembered")
    ap.add_argument("--saves-file", "--saves", dest="saves_file", metavar="FILE", help="names for @name (see below)")
    a = ap.parse_args(argv)
    if a.forget:
        n, size = holdings_clear()
        print(f"removed {n} remembered save reading(s), {size / 1e3:,.1f} KB, from {holdings_folder()}")
        return 0
    if not a.saves:
        ap.error("give at least one save")
    for opt in ("created", "removed"):
        bad = set(getattr(a, opt) or "") - set(TIERS)
        if bad:
            ap.error(f"--{opt} takes tier letters from {TIERS}, not {''.join(sorted(bad))}")
    if not (a.who or a.title or a.top or a.rank_changes or a.realm or a.dejure or a.created or a.removed
            or a.capitals or a.displaced):
        a.top = 4

    try:
        hs = [load(label, path, a.fresh) for label, path in S.parse(a.saves, S.read_names(a.saves_file))]
    except S.SavesError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    labels = [h.label for h in hs]
    for h in hs:
        print(f"{h.label}: {h.path}\n    game {h.version or '?'}, date {h.date or '?'}; player {h.who(h.player)}; "
              f"{sum(1 for v in h.titles.values() if v):,} of {len(h.titles):,} titles held; "
              f"{len(h.realm):,} in the player's realm" + ("  (remembered)" if h.remembered else ""))

    def show(rows, marks):
        keep = [(r, m) for r, m in zip(rows, marks) if m or not a.changed]
        if keep:
            print(S.table(["", *labels], [r for r, _ in keep], [m for _, m in keep]))
        else:
            print("  (no row differs)")

    if a.top:
        print()
        for h in hs:
            held = sorted(h.held_by().items(), key=lambda kv: (-len(kv[1]), int(kv[0])))[:a.top]
            print(f"{h.label}: the most titles held: " + "; ".join(f"{h.who(c)} {len(ks)}" for c, ks in held))
    for spec in (a.who or "").split(","):
        if not spec:
            continue
        people = find_people(spec.strip(), hs)
        if not people:
            print(f"\n{spec}: no living character of that name in any of the saves")
        for c in people:
            name = next((h.who(c) for h in hs if c in h.names), c)
            print(f"\n{name}")
            show(*person_rows(c, hs, a.list, a.no_baronies))
    if a.title:
        print()
        show(*title_rows([k.strip() for k in a.title.split(",") if k.strip()], hs))
    if a.rank_changes:
        if len(hs) < 2:
            print("ERROR: --rank-changes compares the first save with the last: give two", file=sys.stderr)
            return 2
        groups = rank_changes(hs[0], hs[-1])
        total = sum(len(rows) for _, rows in groups)
        lost = sum(1 for _, rows in groups for r in rows if r[5])
        print(f"\nrank changes, {labels[0]} to {labels[-1]}: {total} character(s) whose highest title changed tier; "
              f"{lost} lost their liege")
        for move, rows in groups:
            print(f"\n{move}: {len(rows)}")
            print(S.table(["who", "highest title", f"liege in {labels[0]}", f"liege in {labels[-1]}", "in realm", ""],
                          rows, [bool(r[5]) for r in rows]))
    if a.realm:
        if len(hs) < 2:
            print("ERROR: --realm compares the first save with the last: give two", file=sys.stderr)
            return 2
        kinds, left, joined = realm_changes(hs[0], hs[-1])
        print(f"\nthe player's realm, {labels[0]} to {labels[-1]}: {len(hs[0].realm):,} -> {len(hs[-1].realm):,}; "
              f"left {len(left):,}, joined {len(joined):,}")
        print("  " + "; ".join(f"{k}: {n:,}" for k, n in sorted(kinds.items())))
        for title, rows in (("left", left), ("joined", joined)):
            if rows:
                print(f"\n{title}: {len(rows):,}")
                print(S.table(["who", "how", f"highest title in {labels[0] if title == 'left' else labels[-1]}",
                               "titles", f"liege in {labels[-1]}"], rows))
    if a.dejure:
        if len(hs) < 2:
            print("ERROR: --dejure compares the first save with the last: give two", file=sys.stderr)
            return 2
        first, last = hs[0], hs[-1]
        n, groups = dejure_changes(first, last, a.dejure)
        moved = sum(len(v) for v in groups.values())
        print(f"\nde jure lieges of tier {a.dejure}, {labels[0]} to {labels[-1]}: {n:,} in both; {moved:,} differ, "
              f"under {len(groups):,} liege(s) in {labels[-1]}")
        rows = []
        for lg, items in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            members = sum(1 for v in first.dejure.values() if v == lg)
            where = (f"absent in {labels[0]}" if lg not in first.dejure and lg != "(none)"
                     else f"{members} under it in {labels[0]}")
            rows.append([lg, where, str(len(items)), ", ".join(f"{k} (was {was})" for k, was in items[:4])
                         + (f" ... and {len(items) - 4} more" if len(items) > 4 else "")])
        if rows:
            print(S.table([f"liege in {labels[-1]}", "that liege", "moved", "titles"], rows))
    if a.created or a.removed:
        if len(hs) < 2:
            print("ERROR: --created and --removed compare the first save with the last: give two", file=sys.stderr)
            return 2
        created, removed = title_set_changes(hs[0], hs[-1], (a.created or "") + (a.removed or ""))
        if a.created:
            created = [r for r in created if tier(r[0]) in a.created]
            held = sum(1 for r in created if r[1] != UNHELD)
            print(f"\ntitles in {labels[-1]} and not in {labels[0]} (tiers {a.created}): {len(created):,}; "
                  f"{held:,} held, {sum(1 for r in created if r[2] == 'yes'):,} of them inside the player's realm")
            if created:
                print(S.table(["title", f"holder in {labels[-1]}", "in realm", f"he held in {labels[0]}"], created))
        if a.removed:
            removed = [r for r in removed if tier(r[0]) in a.removed]
            held = sum(1 for r in removed if r[1] != UNHELD)
            print(f"\ntitles in {labels[0]} and not in {labels[-1]} (tiers {a.removed}): {len(removed):,}; "
                  f"{held:,} were held, {sum(1 for r in removed if r[2] == 'yes'):,} inside the player's realm")
            if removed:
                print(S.table(["title", f"holder in {labels[0]}", "in realm", f"he holds in {labels[-1]}"], removed))
    if a.capitals:
        print()
        from .arenas import game_dir                      # --game-dir, $CK3_GAME_DIR, then discovery
        gd = game_dir(a.game_dir)
        bp = None
        if gd is not None:
            from ..mapdata import barony_provinces
            bp = barony_provinces(Path(gd)) or None
        if bp is None:
            print("(no game folder found: unheld capitals are not split by whether their province has a holding; "
                  "give --game-dir)")
        for h in hs:
            n, faults = capital_faults(h, bp)
            total = sum(len(v) for v in faults.values())
            print(f"{h.label}: {n:,} held counties; {n - total:,} with one capital flag held by the count"
                  + ("" if not total else "; " + "; ".join(f"{k}: {len(v):,}" for k, v in faults.items() if v)))
            for k, rows in faults.items():
                for r in rows[:a.capitals_list]:
                    print(f"    {k}: {r}")
    if a.displaced:
        if len(hs) < 2:
            print("ERROR: --displaced compares the first save with the last: give two", file=sys.stderr)
            return 2
        fates, rows, vassals = displaced(hs[0], hs[-1])
        print(f"\ncounties that changed hands, {labels[0]} to {labels[-1]}: {len(rows):,}; where the old holder is in "
              f"{labels[-1]}: " + ("; ".join(f"{k} {n:,}" for k, n in sorted(fates.items(), key=lambda kv: -kv[1]))
                                   or "-"))
        print(f"  the displaced rulers' vassals (by their contracts in {labels[0]}): "
              + ("; ".join(f"{k} {n:,}" for k, n in sorted(vassals.items(), key=lambda kv: -kv[1])) or "none"))
        show_rows = rows if a.list else [r for r in rows if r[3] not in (GOOD_COURT, "still landed")]
        if show_rows:
            print(S.table(["county", f"holder in {labels[0]}", f"holder in {labels[-1]}", "the old holder", ""],
                          show_rows, [r[3] not in (GOOD_COURT, "still landed") for r in show_rows]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
