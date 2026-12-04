"""house_from_mother: who carries the field a 1.21.1 save writes, and where it sits (read only).

A save written by game 1.21.1 has `house_from_mother=yes` on 4,723 characters; no 1.21.0 save has it (the
1.21.1 note of 2026-12-04). The question for the `set-house` edit: is it exactly "this character's house is the
mother's and not the father's", so that the edit should write it when a character takes the mother's house?

Prediction, written before the first run (2026-12-04, the generalist worker):
  1. everyone with the field has a known mother whose house is their own, and a father whose house differs or
     who has no house or is unknown;
  2. nobody whose house equals the father's and differs from the mother's has the field;
  3. the converse may not hold: some whose house is the mother's and not the father's lack the field (the game
     may write it only at birth under a matrilineal marriage, or only for the living);
  4. the field sits right after `birth=` (or after `female=yes`), before `dynasty_house=`.
What would prove 1 wrong: a carrier whose house is the father's, or who has no mother on record in numbers.

Usage: python -I -X utf8 tests/one-offs/thinking/house_from_mother.py <save.ck3>
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

FIELD = re.compile(rb"(?m)^\thouse_from_mother=(\S+)\r?$")
HOUSE = re.compile(rb"(?m)^\tdynasty_house=(\d+)\r?$")
CHILD = re.compile(rb"(?m)^\t\tchild=\{([^}]*)\}")
FEMALE = re.compile(rb"(?m)^\tfemale=yes\r?$")
KEYLINE = re.compile(rb"(?m)^\t([a-z_]+)=")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    g = read_save(argv[0]).gamestate
    print("save:", Path(argv[0]).name, "| version", re.search(rb'\n\tversion="([^"]*)"', g[:4000]).group(1).decode())
    house, flag, section, father, mother = {}, {}, {}, {}, {}
    before, after, values = Counter(), Counter(), Counter()
    for sec in ("living", "dead_unprunable", "characters/dead_prunable"):
        try:
            blk = gs.locate(g, sec)
        except gs.GamestateError:
            continue
        seen = set()
        for e in gs.iter_entries(g, blk.open + 1, blk.close):
            if not e.key or e.key in seen:
                continue
            seen.add(e.key)
            cid = int(e.key)
            body = g[e.open:e.close]
            section[cid] = sec
            h = HOUSE.search(body)
            house[cid] = int(h.group(1)) if h else None
            f = FIELD.search(body)
            flag[cid] = f.group(1).decode() if f else None
            if f:
                values[flag[cid]] += 1
                keys = [(m.start(), m.group(1).decode()) for m in KEYLINE.finditer(body)]
                i = next(n for n, (at, k) in enumerate(keys) if k == "house_from_mother")
                before[keys[i - 1][1] if i else "(first)"] += 1
                after[keys[i + 1][1] if i + 1 < len(keys) else "(last)"] += 1
            c = CHILD.search(body)
            if c:
                slot = mother if FEMALE.search(body) else father
                for k in c.group(1).split():
                    if k.isdigit():
                        slot[int(k)] = cid
    carriers = [c for c, v in flag.items() if v]
    print(f"characters read: {len(flag):,}; with the field: {len(carriers):,}; values: {dict(values)}")
    print("by section:", dict(Counter(section[c] for c in carriers)), "| of all:", dict(Counter(section.values())))
    print("the key before it:", before.most_common(4), "| after it:", after.most_common(4))

    def relation(c: int) -> str:
        h, m, f = house[c], mother.get(c), father.get(c)
        hm = house.get(m) if m is not None else None
        hf = house.get(f) if f is not None else None
        if h is None:
            return "no house"
        if m is None and f is None:
            return "no parent on record"
        same_m, same_f = hm == h, hf == h
        if same_m and same_f:
            return "house = mother's = father's"
        if same_m:
            return "house = mother's; father " + ("unknown" if f is None else "has no house" if hf is None else "of another house")
        if same_f:
            return "house = father's; mother " + ("unknown" if m is None else "has no house" if hm is None else "of another house")
        return "house is neither parent's (" + ("mother unknown" if m is None else "mother known") + ", " + \
            ("father unknown" if f is None else "father known") + ")"

    rel_all = Counter(relation(c) for c in flag)
    rel_car = Counter(relation(c) for c in carriers)
    print("\nrelation of own house to the parents' houses: with the field / all characters")
    for k in sorted(rel_all, key=lambda k: -rel_car.get(k, 0)):
        print(f"  {rel_car.get(k, 0):>6,} / {rel_all[k]:>7,}  {k}")
    for k in ("house = father's; mother of another house", "house = mother's = father's", "no house"):
        ex = [c for c in carriers if relation(c) == k][:3]
        if ex:
            print(f"  examples with the field, {k}: {ex}")
    ex = [c for c in flag if not flag[c] and relation(c).startswith("house = mother's; father of another")][:5]
    print("  examples WITHOUT the field whose house is the mother's and the father is of another house:", ex,
          [section[c] for c in ex])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
