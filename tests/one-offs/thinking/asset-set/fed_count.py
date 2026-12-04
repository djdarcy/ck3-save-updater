"""The fed count over the grown holdings, and what the game's routes carry (goal 2026-12-04__05-08-49, S2).

    python -I -X utf8 tests/one-offs/thinking/asset-set/fed_count.py <game-written save> <probe build's report.json>

Reads a save the game wrote after the month (food per holding, as food_at_load.py reads it), the grown holdings from
the update's report (R41's ``grown_holdings`` lines: barony, province, realm or elsewhere), the save's trade markets
and trade routes. Prints: fed / part fed / unfed for the grown holdings, realm against elsewhere; which food category
is short (a category is short when its supplied food is under half the level's requirement: the castle, city and
temple ask cereals and meat in equal parts); the routes by owner and goods sold; and for each grown holding short of a
category, whether a route sells a good of that category into its market.

Known answers (djdarcy's panels, 2026-12-04): Galway (province 20) 350/350 in the one-month save, cereals and meats
each 21/21; one route into Connacht's market, owner 50822, created 987.11.4, d_valois to d_connacht, 75 grain.

Read-only. Writes nothing.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import food_at_load as F  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.script_values import script_values  # noqa: E402

LINE = re.compile(r"^(b_[\w\-]+) \((\d+), .*?, (realm|elsewhere)\)")
FOOD = ("trade_category_cereals", "trade_category_meat")


def categories(game: Path) -> dict[str, str]:
    """trade good -> its need category (cereals, meat, ...)."""
    out = {}
    text = re.sub(r"#[^\n]*", "", (game / "common/trade/trade_good_categories/01_need_type_trade_good_categories.txt")
                  .read_text(encoding="utf-8-sig"))
    for m in re.finditer(r"^(trade_category_\w+)\s*=\s*\{", text, re.M):
        body = text[m.end():F._block(text, m.end() - 1)]
        g = re.search(r"trade_goods\s*=\s*\{([^}]*)\}", body)
        for good in (g.group(1).split() if g else []):
            out[good] = m.group(1)
    return out


def main(argv: list[str]) -> int:
    g = F.read(Path(argv[0]))
    report = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    grown = {}
    for r in report["rules"]:
        for line in (r.get("extra") or {}).get("grown_holdings", []):
            m = LINE.match(line)
            if m:
                grown[int(m.group(2))] = (m.group(1), m.group(3))
    sv = script_values(F.GAME)
    needs = F.building_needs(F.GAME, sv)
    food_req = {lv: sv[f"province_size_level_{lv}_food_requirement"] for lv in range(11)}
    cat_of = categories(F.GAME)

    names = {}
    for k, e in T.entries(g, "landed_titles/landed_titles"):
        m = re.search(rb'key="?([a-z_0-9\-]+)', g[e.open:e.open + 300])
        if m:
            names[int(k)] = m.group(1).decode()
    by_key = {v: k for k, v in names.items()}

    i = g.find(b"\ntrade_markets={")
    j = g.find(b"\ntrade_monopolies=", i)
    market_of, duchy_of = {}, {}
    for m in re.finditer(rb"\n\t\t(\d+)=\{\n\t\t\tlocation=(\d+)\n\t\t\tduchy=(\d+)\n\t\t\ttitles=\{([^}]*)\}", g[i:j]):
        duchy_of[int(m.group(1))] = names.get(int(m.group(3)), m.group(3).decode())
        for t in m.group(4).split():
            market_of[int(t)] = int(m.group(1))

    i = g.find(b"\ntrade_routes={")
    j = g.find(b"\n}\n", i)
    sold = {}                                              # market -> Counter(category -> amount sold into it)
    owners, goods, n_routes = Counter(), Counter(), 0
    player = 50822
    for r in re.split(rb"\n\t\t(?=\d+=\{\n\t\t\towner)", g[i:j])[1:]:
        n_routes += 1
        own = int(re.search(rb"owner=(\d+)", r).group(1))
        owners["djdarcy's character" if own == player else "another ruler"] += 1
        for mk, good, amount in re.findall(rb"trade_market=(\d+)\s+trade_good=(\w+)\s+type=sell\s+amount=([\d.]+)", r):
            cat = cat_of.get(good.decode(), "other")
            sold.setdefault(int(mk), Counter())[cat] += float(amount)
            goods[good.decode()] += float(amount)

    d0 = g.find(b"\ndistricts={")
    b0 = g.find(b"\nbuildings={", d0)
    b1 = g.find(b"\n}\n", b0)
    dist = {int(m.group(1)): int(m.group(2)) for m in
            re.finditer(rb"\n\t\t(\d+)=\{\n\t\t\tbuildings=\{ (\d+)", g[d0:b0])}
    bld = {int(m.group(1)): (m.group(2).decode(), b0 + m.end())
           for m in re.finditer(rb"\n\t\t(\d+)=\{\n\t\t\ttype=(\w+)", g[b0:b1])}

    tally = {"realm": Counter(), "elsewhere": Counter()}
    short = {"realm": Counter(), "elsewhere": Counter()}
    route_helps, seen = Counter(), 0
    feedable = {"realm": Counter(), "elsewhere": Counter()}
    known = {}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        p = int(e.key)
        if p not in grown:
            continue
        body = g[e.open:e.close]
        hd = re.search(rb"holding_district=(\d+)", body)
        lv = re.search(rb"province_size_level=(\d+)", body)
        bid = dist.get(int(hd.group(1))) if hd else None
        if bid is None or bid not in bld or not lv:
            tally[grown[p][1]]["no holding read"] += 1
            continue
        seen += 1
        btype, at = bld[bid]
        inst = [int(x) for x in re.findall(rb"trade_good_fullfilment_instances=(\d+)", g[at:g.find(b"\n\t\t}\n", at)])]
        per = Counter()
        for n, (add, cat) in zip(inst, needs.get(btype, [])):
            per[cat] += n * add
        req = food_req[int(lv.group(1))]
        food = sum(per.values())
        where = grown[p][1]
        state = "fed" if food >= req else ("part fed" if food > 0 else "unfed")
        tally[where][state] += 1
        known[p] = (food, req)
        # the largest level whose food requirement the food it gets now would meet (a floor: at a lower level the
        # same market may fill more of a smaller need; the director's "grow only as far as it can be fed")
        stop = max((l for l in (0, 1, 2, 3, 4, 5) if food_req[l] <= food), default=0)
        feedable[where][(int(lv.group(1)), stop)] += 1
        mk = market_of.get(by_key.get(grown[p][0], -1))
        for cat in FOOD:
            if per[cat] < req / 2:
                short[where][cat] += 1
                if state != "fed":
                    route_helps["a route sells that category into its market" if mk is not None and sold.get(mk, {}).get(cat)
                                else "no route sells it there"] += 1
    print(f"grown holdings in the report: {len(grown)}; read in the save: {seen}")
    for where in ("realm", "elsewhere"):
        t = tally[where]
        print(f"  {where}: fed {t['fed']}, part fed {t['part fed']}, unfed {t['unfed']}"
              + (f", not read {t['no holding read']}" if t["no holding read"] else "")
              + f"; short of cereals {short[where][FOOD[0]]}, short of meat {short[where][FOOD[1]]}")
    print(f"  category shortfalls on holdings not fully fed: {dict(route_helps)}")
    for where in ("realm", "elsewhere"):
        print(f"  {where}, (level written, largest level its present food meets) -> holdings: "
              + ", ".join(f"{k}: {v}" for k, v in sorted(feedable[where].items())))
    print(f"routes: {n_routes}; by owner {dict(owners)}")
    print("  goods sold (units a month): " + ", ".join(f"{k.replace('trade_good_', '')} {v:g}" for k, v in goods.most_common(12)))
    fed_markets = sum(1 for c in sold.values() if c.get(FOOD[0]) or c.get(FOOD[1]))
    print(f"  markets a route sells food into: {fed_markets} of {len(duchy_of)}")
    for p in (20, 28, 34):
        if p in known:
            print(f"  known answer, province {p}: food {known[p][0]:g}/{known[p][1]:g}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
