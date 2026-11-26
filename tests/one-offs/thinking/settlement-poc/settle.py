"""POC (2026-11-25): djdarcy's point-based settlement of a new title made from parts of old ones, as a pure function,
run over real arenas read from saves and over synthetic degenerate ones. Throwaway; it decides nothing by itself.

The idea (notes/engine 2026-11-25__13-55-43__both_settlement-by-points-who-gets-a-new-title.md): an ARENA is a new
tier-N title C. Its PARTICIPANTS are the characters who held land in it, or held an old tier-N title its land came
from. Each scores POINTS: one per tier N-1 title he holds in C (new Z titles score for nobody), a context bonus for
holding the old title the land came from, a bonus for ranking above tier N (holding N+1), a player bias. The MODE
sets the weights. The winner takes C. A loser keeps his N-1 titles where the tier pair lets him (county/barony does
not for the capital: the count must hold it); a loser on the capital is SWAPPED onto one of the winner's other N-1
titles in C; with none to swap he loses it, and is LANDLESS if he held nothing else.

Arms (the predictions are in the reply that started this POC and in RESULTS.md):
  A1 assumed weights on the real arenas; A2 the rulings; C1 the P.4 weights (control: must differ on the ties);
  C2 order independence (control: a non-transitive comparator must be order-dependent).

    python -I tests/one-offs/thinking/settlement-poc/settle.py
"""
from __future__ import annotations

import itertools
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

RANK = {"b": 1, "c": 2, "d": 3, "k": 4, "e": 5, "h": 6}


@dataclass
class Who:
    id: int
    held: list[str]            # tier N-1 titles of the arena he holds (not new Z ones)
    context: bool = False      # he holds the old tier-N title the land came from
    rank: int = 1              # his primary title's tier
    player: bool = False
    titles_elsewhere: int = 0  # titles he holds outside the arena (for "landless")
    primary_here: bool = False  # the arena's title is his primary (A3: never taken from him)


@dataclass
class Arena:
    key: str
    capital: str
    people: list[Who]
    note: str = ""


@dataclass
class Weights:
    barony: float = 1.0
    context: float = 0.5
    above: float = 0.5         # ranks above tier N (a duke over a county)
    player: float = 10.0
    capital: float = 0.0       # P.4's control: a tie to the capital's holder
    tie: tuple = ("points", "context", "rank", "id")


ASSUMED = Weights()
P4 = Weights(context=0.0, above=0.0, capital=0.5, tie=("points", "capital", "id"))


def points(w: Who, a: Arena, wt: Weights) -> float:
    return (wt.barony * len(w.held) + (wt.context if w.context else 0) + (wt.above if w.rank > RANK["c"] else 0)
            + (wt.player if w.player else 0) + (wt.capital if a.capital in w.held else 0))


def key(w: Who, a: Arena, wt: Weights):
    vals = {"points": points(w, a, wt), "context": w.context, "rank": w.rank, "capital": a.capital in w.held,
            "id": -w.id}
    return tuple(vals[k] for k in wt.tie)


def settle(a: Arena, wt: Weights, order=None) -> dict:
    """Pairwise reduction: the first two compared, the winner against the next, and so on."""
    people = order or a.people
    if not people:
        return {"winner": None, "why": "no participant: left to the game"}
    best = people[0]
    for w in people[1:]:
        if key(w, a, wt) > key(best, a, wt):
            best = w
    out = {"winner": best.id, "swaps": [], "lost": [], "landless": []}
    for w in a.people:
        if w is best or a.capital not in w.held:
            continue
        spare = [t for t in best.held if t != a.capital]
        if spare:                                   # the swap: the winner's other N-1 title for the capital
            out["swaps"].append((w.id, a.capital, spare[0]))
        else:
            out["lost"].append((w.id, a.capital))
            if len(w.held) == 1 and w.titles_elsewhere == 0:
                out["landless"].append(w.id)
    return out


def settle_constrained(a: Arena, wt: Weights) -> dict:
    """A3, the fallback after A1 failed: points choose only among FEASIBLE winners. Three hard rules, from the rulings
    on record, decide feasibility before any points: (i) a holder whose primary title is the arena keeps it (c_viennois,
    addendum S); (ii) a capital held from above (by someone ranking two tiers or more above the arena, who did not
    hold its old title) is left as it is (the Song four, addendum S); (iii) nobody is left landless: a participant who
    does not hold the capital can win only if he has another title in the arena to swap onto its holder, or its holder
    holds something else."""
    cap = next((w for w in a.people if a.capital in w.held), None)
    if cap is not None and cap.rank >= RANK["c"] + 2 and not cap.context:
        return {"winner": None, "why": "(ii) the capital is held from above: left as it is", "rule": "(ii)"}
    keeper = next((w for w in a.people if w.primary_here), None)
    if keeper is not None:
        r = settle(a, wt, [keeper])
        # with nothing to swap, the capital is left with its baron and named (addendum S), never taken
        r["left"], r["lost"], r["landless"] = r["lost"], [], []
        return dict(r, rule="(i) his primary")

    def feasible(w):
        if cap is None or w is cap:
            return True
        return bool([t for t in w.held if t != a.capital]) or len(cap.held) > 1 or cap.titles_elsewhere > 0
    ok = [w for w in a.people if feasible(w)]
    return dict(settle(a, wt, sorted(ok, key=lambda w: a.people.index(w))), rule="(iii) feasible only")


def settle_rungs(a: Arena, primary_rung: bool = False, player_rung: int = 1) -> dict:
    """A4 (djdarcy's refinement, 2026-11-25: "RESOLVED points and total POINTS ... a handicap RESOLVES at the level the
    handicap is targeting not across all levels"): no weighted sum. Each rung is its own contest with a discrete
    result, and only a tie passes to the next. Rung 1: who holds more of the arena's N-1 titles (the player's handicap
    resolves here: he wins a tie on this rung, never a majority against him). Rung 2: who held the old title the land
    came from. Rung 3: who ranks above the arena's tier. Rung 4: a stable order (id). With ``primary_rung`` a rung 0
    comes first: the arena's title is his primary. Totals per rung are kept for the report."""
    def ladder(w):
        rung1 = len(w.held) + (0.5 if w.player and player_rung == 1 else 0)
        rungs = (rung1, w.context, w.rank > RANK["c"], -w.id)
        return ((w.primary_here,) if primary_rung else ()) + rungs
    r = settle(a, Weights(), sorted(a.people, key=ladder, reverse=True)[:1] + [])
    r["rungs"] = {w.id: ladder(w) for w in a.people}
    return r


def way(a: Arena, r: dict) -> str:
    """Which of djdarcy's three ways the outcome is, for the arenas whose capital was a baron's."""
    cap = next((w for w in a.people if a.capital in w.held), None)
    if r["winner"] is None or cap is None:
        return "-"
    if r["winner"] == cap.id:
        return "3/2 baron count"
    return "1 swap" if r["swaps"] else ("LANDLESS" if r["landless"] else "baron loses the capital")


# ---- real arenas -------------------------------------------------------------------------------------------------

def _titles(g):
    from ck3_save_migrator import translate as T
    ent = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if k:
            b = g[e.open:e.close]
            h = re.search(rb"\n\tholder=(\d+)", b)
            dj = re.search(rb"\n\tde_jure_liege=(\d+)", b)
            ent[k.decode()] = (i, int(h.group(1)) if h else None, int(dj.group(1)) if dj else None)
    return ent


def _domains(g, key_of):
    from ck3_save_migrator import translate as T
    out = {}
    for c, e in T.entries(g, "living"):
        d = re.search(rb"\n\t\tdomain=\{([^}]*)\}", g[e.open:e.close])
        if d:
            out[c] = [key_of.get(int(x), "?") for x in d.group(1).split()]
    return out


def _map():
    from ck3_save_migrator import deadtitles as D
    parent, _ = D.title_tree(Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game\common\landed_titles"))
    bar = defaultdict(list)
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_"):
            bar[p].append(k)
    return bar


def route_arenas(report: Path, out: Path):
    """The route's 31 capital barons the 1.20 step's settling left landless, rebuilt as they stood before it: the
    baron on the capital, the new holder (the old count) with his other baronies in the county."""
    from ck3_save_migrator.savefile import read_save
    rep = json.load(open(report, encoding="utf-8"))
    rows = [s for r in rep["rules"] for s in (r.get("extra") or {}).get("settled", []) if isinstance(s, dict)
            and str(s.get("baron's fate", "")).startswith("landless")]
    g = read_save(out).gamestate
    ent = _titles(g)
    key_of = {v[0]: k for k, v in ent.items()}
    dom = _domains(g, key_of)
    bar = _map()
    arenas = []
    for s in rows:
        c, cap, baron, h = s["new county"], s["barony"], s["baron"], s["new holder"]
        others = [b for b in bar.get(c, []) if b != cap and ent.get(b, (0, None))[1] == h]
        hd = dom.get(h, [])
        people = [Who(baron, [cap], rank=1, titles_elsewhere=0),
                  Who(h, others, context=True, rank=max((RANK.get(t[:1], 0) for t in hd), default=2),
                      titles_elsewhere=len([t for t in hd if t not in others and t != c and t != cap]))]
        arenas.append(Arena(c, cap, people, "route"))
    return arenas


def path_arenas(out: Path):
    """The 1.20 path's counties whose capital someone other than the count holds, from its output: the count (who
    holds the county; context) and every holder of the county's baronies."""
    from ck3_save_migrator.savefile import read_save
    g = read_save(out).gamestate
    ent = _titles(g)
    key_of = {v[0]: k for k, v in ent.items()}
    dom = _domains(g, key_of)
    bar = _map()
    arenas = []
    for c, bs in bar.items():
        if c not in ent or ent[c][1] is None or bs[0] not in ent:
            continue
        ch, bh = ent[c][1], ent[bs[0]][1]
        if bh is None or bh == ch:
            continue
        holders = defaultdict(list)
        for b in bs:
            if b in ent and ent[b][1] is not None:
                holders[ent[b][1]].append(b)
        holders.setdefault(ch, [])
        people = []
        for h, held in holders.items():
            hd = dom.get(h, [])
            people.append(Who(h, held, context=(h == ch), rank=max((RANK.get(t[:1], 0) for t in hd), default=1),
                              titles_elsewhere=len([t for t in hd if t not in held and t != c]),
                              primary_here=bool(hd) and hd[0] == c))
        arenas.append(Arena(c, bs[0], people, "1.20 path"))
    return arenas


# ---- the arms ----------------------------------------------------------------------------------------------------

def main() -> None:
    data = ROOT / "private" / "data"
    route = route_arenas(data / "identity/out/tree/route.report.json", data / "identity/out/tree/route.ck3")
    path = path_arenas(data / "b4/kinda/e39_build.ck3")
    print(f"real arenas: route {len(route)}, 1.20 path {len(path)}\n")

    for label, arenas in (("route", route), ("1.20 path", path)):
        tally = defaultdict(int)
        diffs = []
        for a in sorted(arenas, key=lambda a: a.key):
            ra, rp = settle(a, ASSUMED), settle(a, P4)
            tally[way(a, ra)] += 1
            if ra["winner"] != rp["winner"]:
                diffs.append(a.key)
            print(f"  [{label}] {a.key:20} assumed: winner {ra['winner']}, {way(a, ra)}"
                  f"{', swaps ' + str(ra['swaps']) if ra['swaps'] else ''}"
                  f"{', LANDLESS ' + str(ra['landless']) if ra['landless'] else ''}"
                  f" | P.4: winner {rp['winner']}, {way(a, rp)}")
        print(f"  {label}: A1 by way {dict(tally)}; C1 (P.4 differs) on {len(diffs)}: {diffs}\n")

    # A3 the fallback: hard rules first, then points among the feasible
    for label, arenas in (("route", route), ("1.20 path", path)):
        tally = defaultdict(int)
        for a in sorted(arenas, key=lambda a: a.key):
            r = settle_constrained(a, ASSUMED)
            w = way(a, r) if r.get("winner") else "left"
            tally[f"{w} {r.get('rule', '')}"] += 1
            if r.get("landless") or r.get("left") or r.get("winner") is None or "(i)" in r.get("rule", ""):
                print(f"  A3 [{label}] {a.key}: {r}")
        print(f"  A3 {label}: {dict(tally)}\n")

    # A4 rungs, no hard rules; A4p the same with "his primary" as rung 0
    for label, arenas in (("route", route), ("1.20 path", path)):
        for prim in (False, True):
            tally, odd = defaultdict(int), []
            for a in sorted(arenas, key=lambda a: a.key):
                r = settle_rungs(a, primary_rung=prim)
                tally[way(a, r)] += 1
                if r["landless"] or a.key in ("c_vianden", "c_schwerin", "c_trapani", "c_viennois", "c_corfu",
                                              "c_shanzhou", "c_shunzhou", "c_suzhou", "c_xingqing", "c_gaeta"):
                    odd.append(f"{a.key}->{r['winner']}{' swap' if r['swaps'] else ''}"
                               f"{' LANDLESS' if r['landless'] else ''}{' lost ' + str(r['lost']) if r['lost'] else ''}")
            print(f"  A4{'p' if prim else ''} {label}: {dict(tally)}")
            print(f"      named: {'; '.join(odd)}")
    print()

    # A2 rulings, on the 1.20 path's arenas
    by = {a.key: a for a in path + route}
    for c, want in (("c_vianden", "the old count (Julienne 33596804) keeps it, Jacques swapped"),
                    ("c_viennois", "never taken from its count (Ekkehard 53601)")):
        if c in by:
            print(f"  A2 {c}: {settle(by[c], ASSUMED)} -- ruled: {want}")
    print()

    # C2 order: a total key gives one winner over every order; a rock-paper-scissors comparator does not
    syn = Arena("c_syn", "b_cap", [Who(1, ["b_cap"]), Who(2, ["b_x"], context=True), Who(3, ["b_y"], rank=3),
                                    Who(4, [], player=True)], "synthetic")
    winners = {settle(syn, ASSUMED, list(p))["winner"] for p in itertools.permutations(syn.people)}
    print(f"  C2 total key, 4 participants, 24 orders: winners {winners} (want one)")
    beats = {(1, 2), (2, 3), (3, 1)}
    rps = Arena("c_rps", "b_cap", [Who(1, ["b_cap"]), Who(2, ["b_x"]), Who(3, ["b_y"])])

    def rps_settle(order):
        best = order[0]
        for w in order[1:]:
            if (w.id, best.id) in beats:
                best = w
        return best.id
    rw = {rps_settle(list(p)) for p in itertools.permutations(rps.people)}
    print(f"  C2 control, non-transitive comparator, 6 orders: winners {rw} (want more than one)")

    # synthetic degenerate arenas
    print()
    cases = {
        "Z titles only, nobody held anything": Arena("c_z", "b_z1", []),
        "the player holds N+1 and nothing in C": Arena("c_p", "b_cap", [Who(1, ["b_cap", "b_2"]),
                                                                      Who(9, [], rank=3, player=True)]),
        "a duke with no barony in C against the capital's baron": Arena("c_d", "b_cap", [
            Who(1, ["b_cap"]), Who(2, [], context=True, rank=3)]),
        "four old counts, one barony each, capital to one": Arena("c_4", "b_a", [
            Who(1, ["b_a"]), Who(2, ["b_b"], context=True), Who(3, ["b_c"], rank=3), Who(4, ["b_d"])]),
    }
    for name, a in cases.items():
        print(f"  {name}: {settle(a, ASSUMED)}")


if __name__ == "__main__":
    main()
