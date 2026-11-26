"""E33 kind (b), the second stage (the we-create design, addendum O): the counties 1.21 carves out of counties that still
exist where the campaign holds no barony, and whose territory their land was.

For each: its baronies, the 1.20 county each sat in (de jure, in the save), that county's holder and his top liege
(the realm the land belonged to), whether the 1.20 county is held at all, and who the 1.21 reference gives the new
county to. Read on the 1.20 path's output (the counties are not in it: the game creates them at its load).

    python -I tests/one-offs/thinking/kindb_19_whose_land.py <1.20 path output> <1.21 reference>
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import deadtitles as D, translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")


def titles(g: bytes):
    out = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if k:
            b = g[e.open:e.close]
            h = re.search(rb"\n\tholder=(\d+)", b)
            dj = re.search(rb"\n\tde_jure_liege=(\d+)", b)
            df = re.search(rb"\n\tde_facto_liege=(\d+)", b)
            out[k.decode()] = (i, int(h.group(1)) if h else None, int(dj.group(1)) if dj else None,
                               int(df.group(1)) if df else None)
    return out


def main(out_path: str, ref_path: str) -> None:
    g, r = read_save(out_path).gamestate, read_save(ref_path).gamestate
    to, tr = titles(g), titles(r)
    key_of = {v[0]: k for k, v in to.items()}
    parent, _ = D.title_tree(GAME / "common" / "landed_titles")
    bar = defaultdict(list)
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_"):
            bar[p].append(k)
    chars = dict(T.entries(g, "living"))

    def primary(c):
        e = chars.get(c)
        d = re.search(rb"\n\t\tdomain=\{\s*(\d+)", g[e.open:e.close]) if e else None
        return key_of.get(int(d.group(1)), "?") if d else "-"

    def top(k):                                       # follow de facto lieges from a title to the realm's top
        seen = set()
        while k in to and to[k][3] is not None and k not in seen:
            seen.add(k)
            nk = key_of.get(to[k][3])
            if nk is None:
                break
            k = nk
        return k

    rows = []
    for c, bs in sorted(bar.items()):
        if c in to or c not in tr:
            continue
        held = [b for b in bs if b in to and to[b][1] is not None]
        if held:
            continue                                  # stage one: campaign holders (v0.6.113)
        olds = Counter(key_of.get(to[b][2]) for b in bs if b in to)
        rows.append((c, bs, olds, tr[c][1]))
    print(f"{len(rows)} carved counties with no campaign holding\n")
    shapes = Counter()
    for c, bs, olds, refh in rows:
        parts = []
        for old, n in olds.most_common():
            h = to.get(old, (None, None))[1] if old else None
            parts.append(f"{old} ({n} of {len(bs)}; holder {h if h else 'none'}"
                         f"{', ' + primary(h) + ', realm ' + top(old) if h else ''})")
        absent = [b for b in bs if b not in to]
        shape = ("parent held" if any(to.get(o, (0, None))[1] for o in olds if o) else "parent unheld") + \
            (", new land" if absent else "")
        shapes[shape] += 1
        print(f"  {c}: baronies {len(bs)} ({len(absent)} new to 1.20: {', '.join(absent) or '-'}); "
              f"land from {'; '.join(parts) or 'nowhere in the save'}; the reference's holder {refh} [{shape}]")
    print(f"\nby shape: {dict(shapes)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
