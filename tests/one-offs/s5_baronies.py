"""The `mixed` and `capital` baronies the transplant leaves (the director's questions for djdarcy, 2026-11-22 17:5x).
Read-only.

Part A: one row per barony R17's report leaves as `mixed` or `capital`, across the 1.8 original, the route output and
the game's own re-save of an output with the same holders: the loser (campaign or copied, his highest title, what
else he holds, his liege), the barony in 1.8 (county, its holder, whether the loser held it), the county the new map
puts it in (new or existing, its holder, campaign or copied, whether he held it in 1.8), and who holds it after the
game's load.

Part B, a fact about the game: in saves the game wrote itself, how many baronies have a holder who is neither the
holder of the barony's county nor that holder's vassal (his vassal-contract liege is not the county's holder)?

Usage: python -I tests/one-offs/s5_baronies.py <1.8 save> <route output> <report.json> <pre> <post> <fresh 1.21>

(The consolidate goal's X9: this copy reads titles through tests/one-offs/s3_measure.py, which uses the package's
TitleView, and serves B3's check; tests/one-offs/thinking/s5_baronies.py is the record of the 2026-11-22 run.)
  <pre>/<post>: a tool output and the game's re-save of it (here MIGRATE_TEST__r50_poc / _conv).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s3_measure as M  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

RANK = {"b": 0, "c": 1, "d": 2, "k": 3, "e": 4}


def lieges(path: str) -> dict[str, str]:
    """{vassal: liege} from the vassal-contract section, in either layout (1.21's `database={}`, 1.20's `active={}`):
    every contract block lists `vassal=` then `liege=`."""
    g = read_save(path).gamestate
    sec = gs.find_section(g, "vassal_contracts")
    seg = g[sec.start:sec.end]
    return {m.group(1).decode(): m.group(2).decode()
            for m in re.finditer(rb"\n\t+vassal=(\d+)\s*\n\t+liege=(\d+)", seg)}


def top_title(s: M.Save, ch: str) -> str:
    ts = s.held_by.get(ch, [])
    return max(ts, key=lambda t: RANK.get(t[0], 0)) if ts else "-"


def part_b(path: str, label: str) -> None:
    s, lg = M.Save(path, label), lieges(path)
    odd = []
    n = 0
    for b, r in s.t.items():
        if not b.startswith("b_") or not r["holder"] or not r["dj"]:
            continue
        n += 1
        k = s.t.get(r["dj"], {}).get("holder")
        h = r["holder"]
        if k and h != k and lg.get(h) != k:
            odd.append((b, r["dj"], s.who(h), s.who(lg.get(h)), s.who(k)))
    print(f"  {label}: held baronies {n}; holder is neither the county's holder nor his vassal: {len(odd)}")
    for x in odd[:8]:
        print(f"    {x[0]} in {x[1]}: holder {x[2]}, his liege {x[3]}, county holder {x[4]}")


def main(p18, pout, prep, ppre, ppost, pref) -> int:
    s18, out, pre, post = M.Save(p18, "1.8"), M.Save(pout, "route"), M.Save(ppre, "pre"), M.Save(ppost, "post")
    lg_out = lieges(pout)
    rows = next(r for r in json.load(open(prep, encoding="utf-8"))["rules"] if r.get("id") == "R17")["extra"]
    rows = [r for r in rows["reparent_left"] if r["case"] in ("mixed", "capital")]
    print("== Part A: the mixed and capital baronies")
    for r in rows:
        b, h, newc = r["barony"], str(r["holder"]), r["county in 1.20"]
        camp = "1.8 character" if h in s18.names else "copied"
        others = [t for t in out.held_by.get(h, []) if t != b]
        c18 = s18.t.get(b, {}).get("dj")
        held18 = s18.t.get(b, {}).get("holder") == h
        nk = out.t.get(newc, {}).get("holder")
        nk_camp = "1.8 character" if nk and nk in s18.names else ("copied" if nk else "-")
        nk_held18 = bool(newc in s18.t and nk and s18.t[newc]["holder"] == nk)
        after = post.who(post.t.get(b, {}).get("holder"))
        print(f"- {b} ({r['case']}): loser {out.who(h)}, {camp}; highest {top_title(out, h)}; holds {len(others)} "
              f"other titles; his liege {out.who(lg_out.get(h))}")
        print(f"    1.8: in {c18} held by {s18.who(s18.t.get(c18, {}).get('holder')) if c18 else '-'}; the loser held "
              f"the barony in 1.8: {held18}")
        print(f"    new map: in {newc} ({'new to the map' if newc not in s18.t else 'existing county'}), held by "
              f"{out.who(nk)}, {nk_camp}; he held {newc} in 1.8: {nk_held18}")
        print(f"    after the game's load: held by {after}")
    print("\n== Part B: does the game allow a barony held outside its county's holder's realm?")
    part_b(pref, "fresh 1.21 (game-written)")
    part_b(ppost, "the game's re-save of our output")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:7]))
