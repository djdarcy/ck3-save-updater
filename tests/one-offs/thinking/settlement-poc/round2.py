"""Round two of the settlement collaboration (the director, 2026-11-25 14:09): "territory with the capital's worth" on
the 55 real arenas, parts keyed by LAND, under two settings of the player's side, beside capital second.

Stage one: participants are the holders of the prior counties the arena's land came from (by province, through the
1.20 map); a capital held from above is outside; new land brings nobody in.
Stage two, rungs between them: more of the arena's prior parts by land (the player's side wins a tie here); holds
the title above (ranks above a count); his old county held the capital's land; else a named refusal.
Stage three, the capital's holder when he is not the winner: (a) a swap inside the arena with a barony the winner
holds; (b) a near swap: a barony the winner holds in the county the capital's land came from, then in the arena's
duchy; (c) where the winner outranks a count, the baron is count as his vassal; (d) the winner not of the player's
side: the capital's holder takes the county ("the most worthy"); (e) else a named refusal.

    python -I tests/one-offs/thinking/settlement-poc/round2.py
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
import territory as TR  # noqa: E402
from ck3_save_migrator import deadtitles as D, translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

DATA = HERE.parents[3] / "private" / "data"
GAME_LT = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game\common\landed_titles")
V17 = "C:/Users/Extreme/Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3"


def names(g, ids):
    out = {}
    for c, e in T.entries(g, "living"):
        if c in ids:
            m = re.search(rb'\n\tfirst_name="([^"]*)"', g[e.open:e.close])
            out[c] = m.group(1).decode("utf-8", "replace") if m else str(c)
    return out


ORDER = sys.argv[1] if len(sys.argv) > 1 else "round2"
EARLIER: set[int] = set()
ABOVE: dict[str, dict[str, int | None]] = {}       # path -> title key -> its holder in that path's earlier save


def main() -> None:
    if ORDER in ("v3", "fixtures"):
        orig = read_save(DATA / "originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died"
                                ".ck3").gamestate
        EARLIER.update(c for p in ("living", "dead_unprunable") for c, _ in T.entries(orig, p))
        ABOVE["route"] = {k: v[1] for k, v in S._titles(orig).items()}
        ABOVE["1.20"] = {k: v[1] for k, v in S._titles(read_save(V17).gamestate).items()}
    new_parent, new_prov = D.title_tree(GAME_LT)
    old_lt, _ = D.old_map(None, "1.20.1.2")
    old_parent, old_prov = D.title_tree(old_lt)
    old_at = {p: b for b, p in old_prov.items()}            # province -> 1.20 barony
    bar = defaultdict(list)
    for k, p in new_parent.items():
        if k.startswith("b_") and p and p.startswith("c_"):
            bar[p].append(k)

    rep = json.load(open(DATA / "identity/out/tree/route.report.json", encoding="utf-8"))
    settled = [s for r in rep["rules"] for s in (r.get("extra") or {}).get("settled", []) if isinstance(s, dict)]
    route = S.route_arenas(DATA / "identity/out/tree/route.report.json", DATA / "identity/out/tree/route.ck3")
    path = S.path_arenas(DATA / "b4/kinda/e39_build.ck3")

    # ---- holdings after, for the winner's spare baronies (each path's own output)
    outs = {"route": read_save(DATA / "identity/out/tree/route.ck3").gamestate,
            "1.20": read_save(DATA / "b4/kinda/e39_build.ck3").gamestate}
    held_by = {}
    for label, g in outs.items():
        hb = defaultdict(list)
        for k, (i, h, dj) in S._titles(g).items():
            if h is not None and k.startswith("b_"):
                hb[h].append(k)
        held_by[label] = hb

    # ---- parts by land: the county each part's province sat under before, and that county's holder
    gi = read_save(V17).gamestate
    ti = S._titles(gi)

    def before_path(b):                                      # 1.20 path: through the 1.20 map and the input save
        ob = old_at.get(new_prov.get(b))
        oc = old_parent.get(ob) if ob else None
        return (oc, ti.get(oc, (None, None))[1]) if oc else (None, None)
    row_of = {s["barony"]: s for s in settled}

    def before_route(b, a):                                  # route: settle_plan's own rows (land-based); else
        s = row_of.get(b)                                    # the count's own baronies sat under his county
        if s:
            return s.get("old county"), s.get("old count") or s.get("old holder")
        h = a.people[1]
        return (None, h.id) if b in h.held else (None, None)

    # ---- the player's side, two settings
    ids = {w.id for a in route + path for w in a.people} | {TR.PLAYER}
    fam = TR.families(outs["route"], ids) | TR.families(outs["1.20"], ids)
    house = fam.get(TR.PLAYER, (None, None))[0]
    sides = {"character": {TR.PLAYER},
             "house": {c for c, (h, sp) in fam.items() if c == TR.PLAYER or (h is not None and h == house)}}
    nm = names(outs["route"], ids) | names(outs["1.20"], ids)
    rank = {w.id: w.rank for a in route + path for w in a.people}

    def run(a, label, side):
        parts = bar.get(a.key, [])
        before = {b: (before_route(b, a) if label == "route" else before_path(b)) for b in parts}
        pts = Counter(h for oc, h in before.values() if h is not None)
        capw = next((w for w in a.people if a.capital in w.held), None)
        if capw is not None and capw.rank >= S.RANK["c"] + 2 and not capw.context:
            return None, "stage one: capital held from above, left"
        if not pts:
            return (capw.id if capw else None), "no prior holder: the capital's holder"
        cap_land = before.get(a.capital, (None, None))[1]

        above = ABOVE.get(label, {}).get(new_parent.get(a.key, ""))

        def key(p):
            # the second rung: in the approved rule (addendum G) "who holds the title above the new title on the new
            # map"; the round-two runs used "ranks above a count" here, which decided c_gaeta on the 1.20 path for
            # Flann (a duke, but not of d_capua); "fixtures" and "v3" now use the approved rung
            if ORDER in ("v3", "fixtures"):
                return (pts[p], p in side, p == above, p == cap_land)
            return (pts[p], p in side, rank.get(p, 2) > S.RANK["c"], p == cap_land)
        order = sorted(pts, key=key, reverse=True)
        if len(order) > 1 and key(order[0]) == key(order[1]):
            return None, f"refusal: tie {order[0]} / {order[1]}"
        win = order[0]
        if capw is None or capw.id == win:
            return win, "winner holds the capital"
        mine = held_by[label].get(win, [])
        spare = [b for b in mine if b in parts and b != a.capital]
        if spare:
            return win, f"(a) swap {spare[0]}"
        came = before.get(a.capital, (None, None))[0]
        # never a county's capital: giving one away moves the problem to the winner's other county (the first run
        # offered b_napoli, b_capua, b_mantua: each the capital of the winner's own county)
        caps = {bs[0] for bs in bar.values()}
        mine_free = [b for b in mine if b not in caps]
        near = [b for b in mine_free if came and new_parent.get(b) == came] or \
               [b for b in mine_free if new_parent.get(new_parent.get(b, "")) == new_parent.get(a.key)
                and b not in parts]
        if ORDER in ("v3", "fixtures"):
            # the order after djdarcy's 19:58 words (the director, addendum E): (a) a swap inside; (b) count under the
            # winner where he outranks a count; (c) raised to count under the nearest ruler above who outranks a
            # count, for anyone in the earlier save; (d) a newcomer: the old count keeps it (near barony, else court)
            if rank.get(win, 2) > S.RANK["c"]:
                return win, "(b) count under the winner"
            if capw.id in EARLIER:
                # addendum F: a ruler's primary is never taken; where that bars raising, a barony nearby
                wp = next((w for w in a.people if w.id == win), None)
                if wp is not None and wp.primary_here:
                    return win, f"(c) barred, {'near ' + near[0] if near else 'left'}"
                return capw.id, "(c) raised to count under the nearest ruler above"
            return win, f"(d) newcomer: {near[0] if near else 'a court'}"
        if near:
            return win, f"(b) near swap {near[0]}"
        if rank.get(win, 2) > S.RANK["c"]:
            return win, "(c) vassal-count"
        if win not in side:
            return capw.id, "(d) the capital's holder takes the county"
        return win, f"(e) refusal: {nm.get(capw.id, capw.id)} left on {a.capital}"

    if ORDER == "fixtures":
        dump_fixtures(route, path, bar, new_parent, before_route, before_path, outs, held_by, run, fam, house)
        return
    for setting, side in sides.items():
        print(f"\n=== the player's side = {setting} ({len(side)} people) ===")
        for label, arenas in (("route", route), ("1.20", path)):
            t, lines = Counter(), []
            for a in sorted(arenas, key=lambda a: a.key):
                for w in a.people:
                    w.player = w.id in side
                win, how = run(a, label, side)
                step = how.split(" ")[0] if how.startswith("(") else how.split(":")[0]
                t[step] += 1
                c2, _ = TR.personal(a, capital_second=True)
                capw = next((w for w in a.people if a.capital in w.held), None)
                c2way = "count" if capw and c2.id == capw.id else "kept by swap" if [
                    b for b in c2.held if b != a.capital] else "loses the capital"
                worse = capw is not None and c2way == "count" and how.startswith(("(e)", "refusal", "(b)", "(a)"))
                if how.startswith(("(d)", "(e)", "(b)", "refusal")) or worse:
                    lines.append(f"  {label} {a.key}: {how}; winner {nm.get(win, win)}; "
                                 f"capital second: {nm.get(c2.id, c2.id)} ({c2way})"
                                 f"{'  <-- the baron ends lower than under capital second' if worse else ''}")
            print(f"{label}: {dict(t)}")
            print("\n".join(lines))


TIER = {"b": 1, "c": 2, "d": 3, "k": 4, "e": 5, "h": 6}
FIXTURES = HERE.parents[2] / "fixtures" / "settlement_arenas.json"


def dump_fixtures(route, path, bar, new_parent, before_route, before_path, outs, held_by, run, fam, house):
    """The 55 arenas as data for ck3_save_migrator.settlement's tests (unit 2 of the settlement build): ids and title
    keys only (no names), each with the outcome this simulation reaches by its own code, independently of the module.
    Built by land: the route from settle_plan's rows, the 1.20 path from its input through the 1.20 map."""
    orig = read_save(DATA / "originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died"
                            ".ck3").gamestate
    v17 = read_save(V17).gamestate
    earlier_titles = {"route": S._titles(orig), "1.20": S._titles(v17)}
    earlier_save = {"route": orig, "1.20": v17}
    side = {TR.PLAYER}
    data = {"note": "generated by tests/one-offs/thinking/settlement-poc/round2.py fixtures; ids and keys only",
            "arenas": []}
    for label, arenas in (("route", route), ("1.20", path)):
        g = outs[label]
        tl = S._titles(g)
        # each person's tier, liege and primary BEFORE: from the path's earlier save (the route's settling has
        # already left the capital barons landless in its output, with no contract)
        gb = earlier_save[label]
        tb = earlier_titles[label]
        key_of = {v[0]: k for k, v in tb.items()}
        doms, lieges = {}, {}
        for c, e in T.entries(gb, "living"):
            d = re.search(rb"\n\t\tdomain=\{([^}]*)\}", gb[e.open:e.close])
            if d:
                doms[c] = [key_of.get(int(x), "") for x in d.group(1).split()]
        for p in ("vassal_contracts/active", "vassal_contracts/database"):
            try:
                for i, e in T.entries(gb, p):
                    b = gb[e.open:e.close]
                    v, lg = re.search(rb"\n\t+vassal=(\d+)", b), re.search(rb"\n\t+liege=(\d+)", b)
                    if v and lg:
                        lieges.setdefault(int(v.group(1)), int(lg.group(1)))
            except T.TranslationError:
                pass
        caps = {bs[0] for bs in bar.values()}
        for a in sorted(arenas, key=lambda a: a.key):
            for w in a.people:
                w.player = w.id in side
            win, how = run(a, label, side)
            parts = bar.get(a.key, [])
            before = {b: (before_route(b, a) if label == "route" else before_path(b)) for b in parts}
            capw = next((w for w in a.people if a.capital in w.held), None)
            holder_of = {b: (tl.get(b, (None, None))[1]) for b in parts}
            if label == "route":                     # before the settling: the capital was the baron's
                holder_of[a.capital] = capw.id if capw else holder_of.get(a.capital)
            elif capw is not None:
                holder_of[a.capital] = capw.id
            pids = {h for h in holder_of.values() if h} | {u for _, u in before.values() if u}
            for _ in range(4):                        # their lieges, for the nearest-ruler walk
                pids |= {lieges[p] for p in list(pids) if p in lieges}
            above_holder = earlier_titles[label].get(new_parent.get(a.key, ""), (None, None))[1]
            came = before.get(a.capital, (None, None))[0]
            people = {}
            for p in sorted(pids):
                tier = max((TIER.get(k[:1], 0) for k in doms.get(p, [])), default=1)
                mine = [b for b in held_by[label].get(p, []) if b not in caps]
                near = [b for b in mine if came and new_parent.get(b) == came] or \
                       [b for b in mine if new_parent.get(new_parent.get(b, "")) == new_parent.get(a.key)
                        and b not in parts]
                h = fam.get(p, (None, None))[0]
                people[str(p)] = {"tier": tier, "liege": lieges.get(p), "side": 2 if p == TR.PLAYER else (
                    1 if h is not None and h == house else 0), "holds_above": p == above_holder,
                    "primary_is_arena": label == "1.20" and bool(doms.get(p)) and doms[p][0] == a.key,
                    "in_earlier": p in EARLIER,
                    "from_above": bool(capw and p == capw.id and capw.rank >= S.RANK["c"] + 2 and not capw.context),
                    "nearby": near}
            step = (how.split(")")[0].lstrip("(") if how.startswith("(") else
                    "one" if how.startswith(("stage one", "no prior")) else
                    "won" if how.startswith("winner") else "refusal")
            if how.startswith("(c) barred"):
                step = "c barred"
            holder = None if step == "one" else (capw.id if step in ("b", "c") else win)
            data["arenas"].append({
                "path": label, "id": a.key, "tier": 2,
                "parts": [{"id": b, "holder": holder_of.get(b), "under": before[b][1], "required": b == a.capital}
                          for b in parts],
                "people": people,
                "expected": {"step": step, "winner": win if step not in ("one",) else None, "holder": holder,
                             "how": how}})
    FIXTURES.parent.mkdir(parents=True, exist_ok=True)
    FIXTURES.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    print(f"wrote {FIXTURES}: {len(data['arenas'])} arenas")


if __name__ == "__main__":
    main()
