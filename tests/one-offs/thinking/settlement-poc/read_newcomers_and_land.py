"""Two reads the settled rule needs before any code (the director, 2026-11-25, from djdarcy's four answers):

1. For each capital's baron among the 55 arenas: is he in the player's earlier save (the 1.8.1 original), and as
   what? djdarcy: "In the situation where Vacho was NOT in 1.8 (neither as a baron nor as a count) then I'd say the
   answer should be Mael-Dubh". A newcomer is not raised to count; the old count keeps the county.
2. Each arena rebuilt BY LAND on both paths, from each path's own earlier save (the route from the 1.8.1 original
   through the 1.8 map; the 1.20 path from its 1.20 input through the 1.20 map), and the winner by the settled
   rungs (territory: the baronies under a participant's control before, his vassals' included; the player's side,
   character first then house; ranks above; the capital last). The two paths must agree on every arena they share.

    python -I tests/one-offs/thinking/settlement-poc/read_newcomers_and_land.py
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3]))
import settle as S  # noqa: E402
from ck3_save_migrator import deadtitles as D, translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

DATA = HERE.parents[3] / "private" / "data"
ORIGINAL = DATA / "originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
V17 = Path("C:/Users/Extreme/Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3")
GAME_LT = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game\common\landed_titles")
PLAYER = 50822


def people(g):
    """id -> (first name, house, domain title ids, alive)"""
    out = {}
    for path, alive in (("living", True), ("dead_unprunable", False)):
        try:
            ents = T.entries(g, path)
        except T.TranslationError:
            continue
        for c, e in ents:
            b = g[e.open:e.close]
            n = re.search(rb'\n\tfirst_name="([^"]*)"', b)
            h = re.search(rb"\n\tdynasty_house=(\d+)", b)
            d = re.search(rb"\n\t\tdomain=\{([^}]*)\}", b)
            out[c] = (n.group(1).decode("utf-8", "replace") if n else "?", int(h.group(1)) if h else None,
                      [int(x) for x in d.group(1).split()] if d else [], alive)
    return out


def lieges(g):
    out = {}
    for p in ("vassal_contracts/active", "vassal_contracts/database"):
        try:
            for i, e in T.entries(g, p):
                b = g[e.open:e.close]
                v, lg = re.search(rb"\n\t+vassal=(\d+)", b), re.search(rb"\n\t+liege=(\d+)", b)
                if v and lg:
                    out.setdefault(int(v.group(1)), int(lg.group(1)))
        except T.TranslationError:
            pass
    return out


def main() -> None:
    route = S.route_arenas(DATA / "identity/out/tree/route.report.json", DATA / "identity/out/tree/route.ck3")
    path = S.path_arenas(DATA / "b4/kinda/e39_build.ck3")
    go = {"route": read_save(DATA / "identity/out/tree/route.ck3").gamestate,
          "1.20": read_save(DATA / "b4/kinda/e39_build.ck3").gamestate}
    orig = read_save(ORIGINAL).gamestate
    po = people(orig)
    to = S._titles(orig)
    key_o = {v[0]: k for k, v in to.items()}

    # ---- 1. the capital barons in the 1.8.1 original
    print("1. capital barons of the 55 arenas, in the 1.8.1 original\n")
    seen, newcomers = set(), []
    for label, arenas in (("route", route), ("1.20", path)):
        pout = people(go[label])
        for a in sorted(arenas, key=lambda a: a.key):
            capw = next((w for w in a.people if a.capital in w.held), None)
            if capw is None or (capw.id, a.key) in seen:
                continue
            seen.add((capw.id, a.key))
            now = pout.get(capw.id, ("?",))[0]
            if capw.id in po:
                n, h, dom, alive = po[capw.id]
                same = "same name" if n == now else f"NAME DIFFERS ({n})"
                held = [key_o.get(t, "?") for t in dom] or ["nothing"]
                print(f"  [{label}] {a.key}: {now} ({capw.id}) in 1.8.1: {same}, {'living' if alive else 'dead'}, "
                      f"held {', '.join(held[:4])}{' ...' if len(held) > 4 else ''}")
            else:
                newcomers.append((label, a.key, now, capw.id))
                print(f"  [{label}] {a.key}: {now} ({capw.id}) NOT in the 1.8.1 original")
    print(f"\n  newcomers: {len(newcomers)} of {len(seen)}: "
          f"{', '.join(f'{n} ({c}, {k} on the {l})' for l, k, n, c in newcomers) or 'none'}\n")

    # ---- 2. the arenas by land, each path from its own earlier save
    new_parent, new_prov = D.title_tree(GAME_LT)
    bar = defaultdict(list)
    for k, p in new_parent.items():
        if k.startswith("b_") and p and p.startswith("c_"):
            bar[p].append(k)
    befores = {}
    for label, save, line in (("route", orig, "1.8.1"), ("1.20", read_save(V17).gamestate, "1.20.1.2")):
        lt, lab = D.old_map(None, line)
        op, oprov = D.title_tree(lt)
        befores[label] = (save, S._titles(save), {p: b for b, p in oprov.items()}, op, people(save), lieges(save))
        print(f"  before-save for the {label}: map {lab}")

    house = po.get(PLAYER, (None, None))[1]

    def arena(c, label):
        save, ti, at, op, ppl, lg = befores[label]
        parts = defaultdict(list)                  # participant (holder of the county the land sat under) -> parts
        capital_before = None
        for b in bar.get(c, []):
            ob = at.get(new_prov.get(b))
            oc = op.get(ob) if ob else None
            h = ti.get(oc, (None, None))[1] if oc else None
            if h is not None:
                parts[h].append(b)
            if b == bar[c][0]:
                capital_before = (ti.get(ob, (None, None))[1] if ob else None, h)
        return parts, capital_before, ppl

    def winner(parts, capital_before, ppl, above_holder):
        def side(p):
            return 2 if p == PLAYER else 1 if ppl.get(p, (0, None))[1] == house else 0

        def key(p):                                  # parts; the player's side; holds the title above; the capital
            return (len(parts[p]), side(p), p == above_holder, p == (capital_before or (None, None))[1])
        order = sorted(parts, key=key, reverse=True)
        if not order:
            return None, "no prior holder"
        if len(order) > 1 and key(order[0]) == key(order[1]):
            return None, f"tie {order[0]}/{order[1]}"
        return order[0], ""

    keys = sorted({a.key for a in route} | {a.key for a in path})
    print("\n2. the arenas by land, the winner on each path from its own earlier save\n")
    differ = []
    for c in keys:
        res = {}
        for label in ("route", "1.20"):
            parts, capb, ppl = arena(c, label)
            ti = befores[label][1]
            above = ti.get(new_parent.get(c, ""), (None, None))[1]     # the 1.21 duchy's holder in the earlier save
            w, why = winner(parts, capb, ppl, above)
            names = {p: ppl.get(p, ("?",))[0] for p in parts}
            res[label] = (w, why, {f"{names[p]} ({p})": len(v) for p, v in parts.items()},
                          capb[0] if capb else None)
        same = res["route"][0] == res["1.20"][0]
        if not same:
            differ.append(c)
        print(f"  {c:20} route: {res['route'][0]} {res['route'][1]} {res['route'][2]} | "
              f"1.20: {res['1.20'][0]} {res['1.20'][1]} {res['1.20'][2]}{'' if same else '   <-- DIFFER'}")
    print(f"\n  arenas: {len(keys)}; the two paths differ on {len(differ)}: {differ}")


if __name__ == "__main__":
    main()
