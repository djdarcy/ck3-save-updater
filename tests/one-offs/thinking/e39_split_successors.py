"""E39 (2026-11-25): a removed county's lived state does not follow its land at the 1.21 step.

Read before the build of unit (b) (the director's contract, 07:5x):
1. every county 1.21 removes from a 1.20 input, with its successors and its record in the input;
2. for each successor: in the input already (a county the save keeps), a title in the output, and its record there;
3. successors fed by two removed counties;
4. the capitals lint's cases on an output, by shape: a kind (a) successor whose holder has a non-capital barony in
   the same county (the Gaeta shape: a swap is possible) and the rest.

    python -I tests/one-offs/thinking/e39_split_successors.py <input 1.20 save> <output save>
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import deadtitles as D, gamestate as gs, translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
FIELDS = ("development", "development_progress", "county_control", "culture", "rite")


def records(g: bytes) -> dict[str, dict[str, str]]:
    cm = gs.locate(g, "county_manager/counties")
    body = g[cm.open:cm.close]
    out = {}
    for m in re.finditer(rb"\n\t*(c_[\w\-']+)=\{", body):
        s = cm.open + m.end() - 1
        rec = g[s + 1:gs.match_brace(g, s)]
        out.setdefault(m.group(1).decode(), {f: (v.group(1).decode() if (v := re.search(
            rb"\n\t*" + f.encode() + rb"=([^\n]*)", rec)) else "-") for f in FIELDS})
    return out


def titles(g: bytes) -> dict[str, tuple[int, int | None]]:
    out = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if k:
            m = re.search(rb"\n\tholder=(\d+)", g[e.open:e.close])
            out[k.decode()] = (i, int(m.group(1)) if m else None)
    return out


def main(inp: str, outp: str) -> None:
    gi, go = read_save(inp).gamestate, read_save(outp).gamestate
    old_lt, label = D.old_map(None, "1.20.1.2")
    print("old map:", label)
    maps = D.classify(gi, old_lt, GAME / "common" / "landed_titles")
    ti, to = titles(gi), titles(go)
    ri, ro = records(gi), records(go)
    dead_c = [m for m in maps if m.key.startswith("c_") and m.kind == "dead"]
    print(f"\n1. counties 1.21 removes: {len(dead_c)} "
          f"({Counter(m.cls for m in dead_c)}; held {sum(1 for m in dead_c if m.holder)})")
    feeds = defaultdict(list)
    for m in dead_c:
        for s in m.successors:
            feeds[s].append(m.key)
    print(f"\n2. per removed county: successors (in input? / in output? / output dev vs removed dev)")
    worse = 0
    for m in sorted(dead_c, key=lambda m: m.key):
        rr = ri.get(m.key, {})
        parts = []
        for s in m.successors:
            so = ro.get(s, {})
            flag = "KEPT" if s in ti else ("out" if s in to else "ABSENT")
            if flag != "KEPT" and so and rr and so["development"] != "-" and rr["development"] != "-" \
                    and float(so["development"]) < float(rr["development"]):
                worse += 1
            parts.append(f"{s}[{flag} dev {so.get('development', '-')} ctl {so.get('county_control', '-')}]")
        print(f"  {m.key:22} {m.cls:8} holder {m.holder or '-':>9} dev {rr.get('development', '-'):>3} "
              f"ctl {rr.get('county_control', '-'):>5} cul {rr.get('culture', '-'):>4} -> {', '.join(parts)}")
    print(f"\n   successors new to the save with development below the removed county's: {worse}")
    multi = {s: ks for s, ks in feeds.items() if len(ks) > 1}
    print(f"\n3. successors fed by two or more removed counties: {len(multi)}")
    for s, ks in sorted(multi.items()):
        print(f"  {s}: {ks} (in input: {s in ti})")
    # 4. capitals held by another, by shape
    parent, _ = D.title_tree(GAME / "common" / "landed_titles")
    bar = defaultdict(list)
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_"):
            bar[p].append(k)
    succ_a = {s for m in maps if m.holder and m.cls in ("unclean", "by_key") for s in m.successors}
    shapes = Counter()
    print("\n4. capitals held by someone other than the count, on the output:")
    for c, bs in sorted(bar.items()):
        if c not in to or to[c][1] is None or bs[0] not in to:
            continue
        ch, bh = to[c][1], to[bs[0]][1]
        if bh is None or bh == ch:
            continue
        others = [b for b in bs[1:] if b in to and to[b][1] == ch]
        shape = ("swap" if others else "no-swap") + ("/kind-a" if c in succ_a else "/other")
        shapes[shape] += 1
        print(f"  {c:20} count {ch:>9} capital {bs[0]} by {bh:>9}  count's other baronies here: "
              f"{others or '-'}  [{shape}]")
    print(f"   by shape: {dict(shapes)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
