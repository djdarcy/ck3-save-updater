"""Round one of the settlement collaboration (the director, 2026-11-25 14:03): the same real arenas under three
readings of rung one, side by side, with names.

  personal  rung 1 counts the arena's baronies a person holds himself (settle.py's A4): parts, held the old title,
            ranks above, holds the capital.
  capital   as personal, but "holds the capital" second, as djdarcy told the director for two AI participants
            ("whoever holds the capital is the most worthy"; addendum A): parts, player's side, capital, old title,
            ranks above.
  territory rung 1 counts a barony for the holder of the county it SAT UNDER before ("title X originally resides
            under title A"), so a baron's barony scores for his old count; the capital's baron is then kept whole
            by the ladder: (a) a swap with one of the winner's own baronies in the arena; (c) where the winner
            outranks a count, the baron holds the county as his vassal; (d) a named refusal (the baron keeps the
            capital barony, the county stays the winner's; the game takes the barony at its load).

Also: who is on the player's side (50822, his house or dynasty, his spouse's), and how many arenas offer more than
one barony to swap ("closest to what was built" only matters there).

    python -I tests/one-offs/thinking/settlement-poc/territory.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3]))
import settle as S  # noqa: E402
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

DATA = HERE.parents[3] / "private" / "data"
PLAYER = 50822


def families(g: bytes, ids: set[int]) -> dict[int, tuple]:
    out = {}
    for c, e in T.entries(g, "living"):
        if c in ids:
            b = g[e.open:e.close]
            h = re.search(rb"\n\tdynasty_house=(\d+)", b)
            sp = re.search(rb"\n\t\tspouse=(\d+)", b) or re.search(rb"\n\tspouse=(\d+)", b)
            out[c] = (int(h.group(1)) if h else None, int(sp.group(1)) if sp else None)
    return out


def personal(a, capital_second=False):
    def ladder(w):
        cap = a.capital in w.held
        if capital_second:
            return (len(w.held), w.player, cap, w.context, w.rank > S.RANK["c"])
        return (len(w.held), w.context, w.rank > S.RANK["c"], cap)
    ranked = sorted(a.people, key=ladder, reverse=True)
    top = ranked[0]
    tie = len(ranked) > 1 and ladder(ranked[1]) == ladder(top)
    return top, tie


def territory(a, sat_under: dict[str, int]):
    """sat_under: barony -> the holder of the county it sat under before. The winner is the participant with most
    such baronies; then the capital's baron is kept whole by the ladder."""
    pts = Counter(sat_under[b] for w in a.people for b in w.held if b in sat_under)
    if not pts:
        return None, "no prior parts"
    best = max(pts.values())
    tops = [p for p, n in pts.items() if n == best]
    win = tops[0] if len(tops) == 1 else None
    if win is None:
        return None, f"tie between {tops}"
    capw = next((w for w in a.people if a.capital in w.held), None)
    winw = next((w for w in a.people if w.id == win), None)
    if capw is None or capw.id == win:
        return win, "winner holds the capital"
    spare = [t for t in (winw.held if winw else []) if t != a.capital]
    if spare:
        return win, f"(a) swap: {a.capital} to {win}, {spare[0]} to {capw.id}"
    if winw is not None and winw.rank > S.RANK["c"]:
        return win, f"(c) {capw.id} holds the county as {win}'s vassal"
    return win, f"(d) refusal: {capw.id} keeps {a.capital}; the game takes it at load"


def main() -> None:
    rep = json.load(open(DATA / "identity/out/tree/route.report.json", encoding="utf-8"))
    settled = [s for r in rep["rules"] for s in (r.get("extra") or {}).get("settled", []) if isinstance(s, dict)]
    route = S.route_arenas(DATA / "identity/out/tree/route.report.json", DATA / "identity/out/tree/route.ck3")
    path = S.path_arenas(DATA / "b4/kinda/e39_build.ck3")

    # route: a barony sat under the old county the settle row names; its old count holds that county
    sat_route = {s["barony"]: s.get("old count") or s["old holder"] for s in settled}
    for a in route:                                  # the count's own other baronies sat under his county
        h = a.people[1]
        for b in h.held:
            sat_route.setdefault(b, h.id)

    # 1.20 path: a barony's county before is its de jure county in the 1.20 input; its holder there
    gi = read_save("C:/Users/Extreme/Documents/Paradox Interactive/Crusader Kings III/save games/"
                   "MIGRATE_TEST__v17.ck3").gamestate
    ti = S._titles(gi)
    key_of = {v[0]: k for k, v in ti.items()}
    sat_path = {b: ti[key_of[ti[b][2]]][1] for b in ti if b.startswith("b_") and ti[b][2] in key_of
                and ti[key_of[ti[b][2]]][1] is not None}

    # the player's side
    go = read_save(DATA / "identity/out/tree/route.ck3").gamestate
    ids = {w.id for a in route + path for w in a.people} | {PLAYER}
    fam = families(go, ids)
    ph = fam.get(PLAYER, (None, None))
    side = {c for c, (h, sp) in fam.items() if c == PLAYER or (h is not None and h == ph[0]) or sp == PLAYER}
    print(f"player {PLAYER}, house {ph[0]}; participants on his side (him, his house, his spouse): "
          f"{sorted(side & (ids - {PLAYER})) or 'none'}\n")
    for a in route + path:
        for w in a.people:
            w.player = w.id in side

    print("| path | county | personal (A4) | capital second | territory |")
    print("|---|---|---|---|---|")
    tally = defaultdict(Counter)
    for label, arenas, sat in (("route", route, sat_route), ("1.20", path, sat_path)):
        for a in sorted(arenas, key=lambda a: a.key):
            p, pt = personal(a)
            c, ct = personal(a, capital_second=True)
            tw, how = territory(a, sat)
            capw = next((w for w in a.people if a.capital in w.held), None)
            pway = "baron count" if capw and p.id == capw.id else ("swap" if [t for t in p.held if t != a.capital]
                                                                   else "baron loses capital")
            cway = "baron count" if capw and c.id == capw.id else ("swap" if [t for t in c.held if t != a.capital]
                                                                   else "baron loses capital")
            tway = how.split(":")[0] if how.startswith("(") else how
            tally[label][("personal", pway)] += 1
            tally[label][("capital", cway)] += 1
            tally[label][("territory", tway)] += 1
            print(f"| {label} | {a.key} | {p.id} {pway}{' (tie)' if pt else ''} | {c.id} {cway}{' (tie)' if ct else ''}"
                  f" | {tw} {how} |")
    print()
    for label, t in tally.items():
        for reading in ("personal", "capital", "territory"):
            print(f"  {label} {reading}: {dict((k[1], v) for k, v in t.items() if k[0] == reading)}")

    # more than one spare barony to swap
    many = [a.key for a in route + path for w in a.people
            if a.capital not in w.held and len([t for t in w.held if t != a.capital]) > 1]
    print(f"\narenas where the count has more than one barony to give: {len(many)}: {sorted(set(many))}")


if __name__ == "__main__":
    main()
