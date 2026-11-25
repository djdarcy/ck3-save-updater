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

A row is marked * when the saves do not all agree. Each save is read once and remembered (see holdings.py), so asking
again, or asking another question of the same saves, is immediate; --forget removes what is remembered. Read-only on
the saves.
"""
from __future__ import annotations

import argparse
import sys

from . import saves as S
from .holdings import TIERS, Holdings, by_tier, load, top_tier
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
    ap.add_argument("--list", action="store_true", help="with --who: a row for every title held")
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
    if not (a.who or a.title or a.top or a.rank_changes):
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
