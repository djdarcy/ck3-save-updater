"""B3's design question (goal 2026-11-22__18-03-08): which baronies change holder when the game loads a save the tool
wrote, and does one rule predict them from the tool's output alone? Read-only.

The rule, from the S5 measurements (17:47, 17:56): a barony changes hands at load when its holder is neither the
holder of its de jure county nor that holder's vassal (a vassal contract naming him), and it is not the holder's
realm capital; it goes to the county's holder.

For every barony whose holder differs between <before> (a tool output) and <after> (the game's re-save of it),
prints the two holders and whether the rule predicted it; then every barony the rule predicts that did not change.

Usage: python -I tests/one-offs/thinking/b3_load_changes.py <before> <after> [<reference>]
  <reference>: a save the current game wrote; its map gives each barony's county (the game re-seats by its map).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import realms as R  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

_DJ = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"de_jure_liege=(\d+)")
_CAP = re.compile(rb"realm_capital=(\d+)")


def read(path: str):
    g = read_save(path).gamestate
    r = R.Realms(g)
    dj = {}
    for e in R._blocks(g, "landed_titles/landed_titles"):
        if e.key and e.key.isdigit():
            m = _DJ.search(g[e.open:min(e.close, e.open + 4096)])
            dj[e.key] = m.group(1) if m else None
    cap = {}
    for e in R._blocks(g, "living"):
        if e.key and e.key.isdigit():
            m = _CAP.search(g[e.open:e.close])
            if m:
                cap[e.key] = m.group(1)
    return r, dj, cap, R.contracts_by_vassal(g)


def game_counties(path: str) -> dict[bytes, bytes]:
    """barony key -> its de jure county key, as a save the current game wrote has it (the reference)."""
    r, dj, _cap, _lg = read(path)
    return {f[b"key"]: r.key(dj[t]) for t, f in r.titles.items()
            if f[b"key"] and f[b"key"].startswith(b"b_") and dj.get(t)}


def predicted(r, dj, cap, lieges, county_of=None) -> dict[bytes, tuple[bytes, bytes]]:
    """With ``county_of`` (barony key -> county key, the current game's map), the county is the game's; without it,
    the save's own de jure county."""
    by_key = {f[b"key"]: t for t, f in r.titles.items() if f[b"key"]}
    out = {}
    for t, f in r.titles.items():
        k = f[b"key"]
        if not k or not k.startswith(b"b_") or not f[b"holder"]:
            continue
        h = f[b"holder"]
        c = by_key.get(county_of[k]) if county_of and k in county_of else dj.get(t)
        kh = r.holder(c) if c else None
        if kh and h != kh and kh not in lieges.get(h, ()) and cap.get(h) != t:
            out[k] = (h, kh)
    return out


def main(before: str, after: str, reference: str | None = None) -> int:
    rb, djb, capb, lgb = read(before)
    ra = read(after)[0]
    hb = {f[b"key"]: f[b"holder"] for f in rb.titles.values() if f[b"key"]}
    ha = {f[b"key"]: f[b"holder"] for f in ra.titles.values() if f[b"key"]}
    pred = predicted(rb, djb, capb, lgb, game_counties(reference) if reference else None)
    changed = sorted(k for k in hb if k.startswith(b"b_") and k in ha and hb[k] != ha[k])
    hit = [k for k in changed if k in pred]
    print(f"baronies whose holder changed at load: {len(changed)}; predicted by the rule: {len(hit)}")
    for k in changed:
        tag = "PREDICTED" if k in pred else "not predicted"
        to_right = " (to the county's holder)" if k in pred and pred[k][1] == ha[k] else ""
        print(f"  {k.decode()}: {hb[k] and hb[k].decode()} -> {ha[k] and ha[k].decode()}  {tag}{to_right}")
    missed = sorted(k for k in pred if k not in changed)
    print(f"predicted but unchanged: {len(missed)}")
    for k in missed:
        print(f"  {k.decode()}: holder {pred[k][0].decode()}, county holder {pred[k][1].decode()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:4]))
