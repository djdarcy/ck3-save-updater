"""E62: which artifacts carry a `modifiers` block, before and after the game's 1.21 load (read only).

Row E62 of the emerging track: the share of artifacts with a `modifiers` field goes from 100% to 84% between our
route output and the game's own save of it. This probe reads every artifact entry through the package's reader
(by braces, so no entry is missed: row E61) and reports, per save, how many entries have a child block named
`modifiers`, split by rarity and by whether the block is empty; then, by id across the pair, which entries lose it.

Prediction, written before the first run (2026-11-30 20:5x, the generalist worker):
  1. the count is real, not a reading fault: about 16% of the pair's artifacts have the block before and not after;
  2. the ones that lose it are the ones whose block was EMPTY before (`modifiers={ }`): the game does not write an
     empty list, and our output carries the empty block from the 1.8.1 save's layout;
  3. so a fresh 1.21 game (the control: a save no tool touched) also has artifacts without the block, and none
     with an empty one.
What would prove it wrong: entries that lose a NON-empty block (then the game dropped modifiers, and which ones
matters), or a fresh game where every artifact has the block.

Usage: python -I -X utf8 tests/one-offs/thinking/e62_modifiers_field.py <before.ck3> <after.ck3> [<control.ck3> ...]
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ck3_save_migrator import artifacts as A  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

print("imported from:", Path(A.__file__).parent)


def read(path: str) -> dict[int, dict]:
    g = read_save(path).gamestate
    arts = A.artifacts(g)
    out = {}
    for i, a in arts.items():
        open_ = g.index(b"{", a.start)
        mods, rarity = None, ""
        for child in gs.iter_entries(g, open_ + 1, a.end - 1):
            if child.key == b"modifiers" or child.key == "modifiers":
                mods = g[child.open + 1:child.close].split()
        for s, e in A._depth1(g, open_, a.end - 1):
            for m in A._FIELD.finditer(g, s, e):
                if m.group(1) == b"rarity":
                    rarity = m.group(2).decode()
        out[i] = {"mods": mods, "rarity": rarity, "type": a.type, "name": a.name, "owner": a.owner}
    return out


def summary(label: str, d: dict[int, dict]) -> None:
    n = len(d)
    none = [i for i, v in d.items() if v["mods"] is None]
    empty = [i for i, v in d.items() if v["mods"] == []]
    full = n - len(none) - len(empty)
    print(f"\n{label}: {n} artifacts; block with entries {full} ({full / n:.1%}); empty block {len(empty)} "
          f"({len(empty) / n:.1%}); no block {len(none)} ({len(none) / n:.1%})")
    by = Counter((v["rarity"], "none" if v["mods"] is None else "empty" if v["mods"] == [] else "has") for v in d.values())
    for (rar, kind), c in sorted(by.items()):
        print(f"    rarity {rar or '(none)':<12} {kind:<5} {c}")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    before, after = read(argv[0]), read(argv[1])
    summary("BEFORE " + Path(argv[0]).name, before)
    summary("AFTER  " + Path(argv[1]).name, after)
    both = sorted(set(before) & set(after))
    print(f"\npair: {len(both)} ids in both; only before {len(set(before) - set(after))}; only after "
          f"{len(set(after) - set(before))}")
    moves = Counter()
    lost_nonempty = []
    for i in both:
        b, a = before[i]["mods"], after[i]["mods"]
        kb = "none" if b is None else "empty" if b == [] else "has"
        ka = "none" if a is None else "empty" if a == [] else "has"
        moves[(kb, ka)] += 1
        if kb == "has" and ka != "has":
            lost_nonempty.append(i)
        elif kb == "has" and b != a:
            moves[("has", "has, changed")] += 1
    for (kb, ka), c in sorted(moves.items()):
        print(f"    {kb:<5} -> {ka:<12} {c}")
    print(f"lost a NON-empty block: {len(lost_nonempty)}")
    for i in lost_nonempty[:15]:
        v = before[i]
        print(f"    {i} {v['name']!r} type={v['type']} rarity={v['rarity']} mods={[m.decode() for m in v['mods']][:6]}")
    for extra in argv[2:]:
        summary("CONTROL " + Path(extra).name, read(extra))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
