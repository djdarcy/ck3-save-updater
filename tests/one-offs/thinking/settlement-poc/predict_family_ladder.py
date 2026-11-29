"""Addenda K and L, the prediction before the run: for each barony the family ladder takes, who the reference's own
family data says gets it, read from the 1.21 reference alone (ids are the reference's). Assumes every living
candidate is carried into the output and that "landless" means an empty reference domain; the run itself tests both.

    python -I tests/one-offs/thinking/settlement-poc/predict_family_ladder.py b_deventer b_patti ...

Read-only.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import family_ladder as FL      # noqa: E402
from ck3_save_migrator import translate as T            # noqa: E402
from ck3_save_migrator.savefile import read_save        # noqa: E402

REF = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"


def main(keys: list[str]) -> int:
    g = read_save(REF).gamestate
    titles = dict(T.entries(g, "landed_titles/landed_titles"))
    key_of = {}
    for i, e in titles.items():
        k = re.search(rb"[\n\t]key=\"?([\w-]+)", g[e.start:e.end])
        if k:
            key_of[k.group(1).decode()] = i
    people, alive = {}, set()
    for kind in ("living", "dead_unprunable"):
        for i, e in T.entries(g, kind):
            people[i] = g[e.start:e.end]
            if kind == "living":
                alive.add(i)
    parents = defaultdict(list)
    fam = {}
    for i, b in people.items():
        f = re.search(rb"\n\tfamily_data=\{(.*?)\n\t\}", b, re.S)
        if f:
            fam[i] = f.group(1)
            c = re.search(rb"\n\t\tchild=\{([^}]*)\}", f.group(1))
            for ch in (c.group(1).split() if c else []):
                parents[int(ch)].append(i)

    def ids(field, k):
        return [int(t) for m in re.finditer(rb"\n\t\t" + field + rb"=\{?([^}\n]*)\}?", fam.get(k, b""))
                for t in m.group(1).split()]

    def dom(k):
        m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", people.get(k, b""))
        return [int(t) for t in (m.group(1).split() if m else [])]

    today = (987, 10, 27)
    for key in keys:
        t = titles[key_of[key]]
        h = int(re.search(rb"\n\tholder=(\d+)", g[t.start:t.end]).group(1))
        prim = next(iter(dom(h)), None)
        hm = re.search(rb"\n\their=\{\s*(\d+)", g[titles[prim].start:titles[prim].end]) if prim in titles else None
        heir = int(hm.group(1)) if hm else None
        sibs = [s for p in parents.get(h, []) for s in ids(b"child", p) if s != h]
        cands = FL.order(ids(b"primary_spouse", h) + ids(b"spouse", h), ids(b"child", h), heir, sibs,
                         parents.get(h, []))
        kin = {}
        for k, _s in cands:
            b = people.get(k, b"")
            bm = re.search(rb"\n\tbirth=(\d+)\.(\d+)\.(\d+)", b)
            kin[k] = FL.Kin(k, True, k in alive, tuple(int(x) for x in bm.groups()) if bm else None,
                            b"\n\tfemale=yes" in b, not dom(k), b"theocracy_government" in b)
        pick, step, passed = FL.choose(cands, kin, today, None)
        print(f"{key}: holder {h}; candidates {len(cands)}; -> {pick} ({step}); passed {passed[:4]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
