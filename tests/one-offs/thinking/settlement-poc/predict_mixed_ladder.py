"""Addendum R (the settlement DWP; djdarcy 2026-11-29: the family ladder for the mixed baronies), the prediction
before the build: for each held barony an update's output records under a county the target map does not give it,
the holder, the map's county and its count, whether the holder already stands under that count, and, when not, his
relatives in the ladder's order (family_ladder) with the predicted new holder or "none: to the count".

    python -I tests/one-offs/thinking/settlement-poc/predict_mixed_ladder.py OUTPUT.ck3 [GAME_DIR]

Read-only.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import deadtitles as D           # noqa: E402
from ck3_save_migrator import family_ladder as FL       # noqa: E402
from ck3_save_migrator import translate as T            # noqa: E402
from ck3_save_migrator.foreign_baronies import _chain, _lieges, _titles   # noqa: E402
from ck3_save_migrator.savefile import read_save        # noqa: E402

GAME = Path("E:/SteamLibrary/steamapps/common/Crusader Kings III/game")


def main(out_p: str, game: Path) -> int:
    g = read_save(out_p).gamestate
    new_parent, _ = D.title_tree(game / "common" / "landed_titles")
    titles = _titles(g)
    by_key = {k: i for i, (k, *_r) in titles.items()}
    lieges = _lieges(g)
    living = dict(T.entries(g, "living"))
    dead = dict(T.entries(g, "dead_unprunable"))

    def body(c):
        e = living.get(c) or dead.get(c)
        return g[e.start:e.end] if e is not None else b""

    def dom(c):
        m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", body(c)) if c in living else None
        return [int(t) for t in (m.group(1).split() if m else [])]

    def fam(field, c):
        f = re.search(rb"\n\tfamily_data=\{(.*?)\n\t\}", body(c), re.S)
        return [int(t) for m in re.finditer(rb"\n\t\t" + field + rb"=\{?([^}\n]*)\}?", f.group(1) if f else b"")
                for t in m.group(1).split()]

    parents = defaultdict(list)
    for c in list(living) + list(dead):
        for ch in fam(b"child", c):
            parents[ch].append(c)
    today = (987, 10, 27)
    for b, (key, h, county, e) in sorted(titles.items(), key=lambda kv: kv[1][0]):
        if not key.startswith("b_") or h is None:
            continue
        dj = re.search(rb"\n\tde_jure_liege=(\d+)", g[e.start:e.end])
        rec = titles.get(int(dj.group(1)), ("",))[0] if dj else ""
        mc = new_parent.get(key)
        if not mc or not mc.startswith("c_") or rec == mc or mc not in by_key:
            continue
        count = titles[by_key[mc]][1]
        under = count is not None and (count == h or count in _chain(h, lieges))
        other = [t for t in dom(h) if t != b]
        line = f"{key}: holder {h}, recorded {rec}, map {mc} (count {count})"
        if under:
            print(line + " -> stays (he is the count or under him); re-parent only")
            continue
        if not other:
            print(line + " -> holds nothing else: stays, bound to the count (lock-step)")
            continue
        d = dom(h)
        prim = d[0] if d else None
        pe = titles.get(prim, (None, None, None, None))[3]
        hm = re.search(rb"\n\their=\{\s*(\d+)", g[pe.start:pe.end]) if pe is not None else None
        heir = int(hm.group(1)) if hm else None
        sibs = [s for p in parents.get(h, []) for s in fam(b"child", p) if s != h]
        cands = FL.order(fam(b"primary_spouse", h) + fam(b"spouse", h), fam(b"child", h), heir, sibs, parents.get(h, []))
        kin = {}
        for k, _s in cands:
            kb = body(k)
            bm = re.search(rb"\n\tbirth=(\d+)\.(\d+)\.(\d+)", kb)
            kin[k] = FL.Kin(k, bool(kb), k in living, tuple(int(x) for x in bm.groups()) if bm else None,
                            b"\n\tfemale=yes" in kb, not dom(k), b"theocracy_government" in kb)
        pick, step, passed = FL.choose(cands, kin, today, None)
        print(line + f" -> {pick if pick is not None else 'none: to the count'} ({step}); "
                     f"candidates {[(k, s) for k, s in cands][:5]}; passed {passed[:4]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else GAME))
