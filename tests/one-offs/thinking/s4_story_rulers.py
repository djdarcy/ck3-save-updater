"""S4 (post-E10 goal): the reference rulers `holdings_plan` displaced, split by what the game's files can say about
"a ruler who brings story or events" (djdarcy 12:07). Read-only.

For each displaced ruler (R17's `kept_by_holder` rows in the run report):
  - history: is he a history-file character (his id is a value in the reference's `character_lookup`, which maps a
    history id to the save's character id)?
  - named: is his history id named in script (`character:<id>` under game/events or game/common)?
  - title: does he hold, in the reference, a title named in script (`title:<key>`)?

Usage: python -I tests/one-offs/thinking/s4_story_rulers.py <fresh 1.21 reference> <report.json> <game dir>
Output ids map to the reference by the transplant's offset (83,378; checked on Hind, 109118 -> 25740).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s3_measure as M  # noqa: E402
from s3_split import ref_id  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


def script_refs(game: Path) -> tuple[set[str], set[str]]:
    chars, titles = set(), set()
    for sub in ("events", "common"):
        for p in (game / sub).rglob("*.txt"):
            t = p.read_text(encoding="utf-8-sig", errors="replace")
            chars.update(re.findall(r"\bcharacter:(\w+)", t))
            titles.update(re.findall(r"\btitle:([ekdcb]_[\w-]+)", t))
    return chars, titles


def main(pref: str, preport: str, game: str) -> int:
    ref = M.Save(pref, "reference")
    g = read_save(pref).gamestate
    hist_of = {}
    b = gs.locate(g, "character_lookup")
    for m in re.finditer(rb"\n\t(\d+)=(\d+)", g[b.body[0]:b.body[1]]):
        hist_of[m.group(2).decode()] = m.group(1).decode()
    chars, titles = script_refs(Path(game))
    rep = json.load(open(preport, encoding="utf-8"))
    rows = next(r for r in rep["rules"] if r.get("id") == "R17")["extra"]["kept_by_holder"]
    seen = {}
    for r in rows:
        d = str(r.get("displaced") or "")
        if d and d != "None":
            seen.setdefault(d, []).append(r["title"])
    split = {"history, named in script": [], "history, holds a title named in script": [], "history only": [],
             "generated (no history id)": []}
    for d, kept in sorted(seen.items()):
        rid = ref_id(d)
        hid = hist_of.get(rid)
        held = ref.held_by.get(rid, [])
        named_titles = sorted(set(held) & titles)
        if hid and hid in chars:
            k = "history, named in script"
        elif hid and named_titles:
            k = "history, holds a title named in script"
        elif hid:
            k = "history only"
        else:
            k = "generated (no history id)"
        split[k].append(f"{ref.who(rid)} history {hid}; titles handed back {kept}; named titles held {named_titles[:4]}")
    print(f"displaced reference rulers: {len(seen)} (from {len(rows)} hand-back rows); script names "
          f"{len(chars)} characters and {len(titles)} titles")
    for k, items in split.items():
        print(f"  {k}: {len(items)}")
        for it in items:
            print(f"    {it}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:4]))
