"""What points at a character, save by save: every mention of his id outside his own entry, by top-level section and
the field that names it (U22, the director's survey of what dying removes, 2026-12-04).

Run on a save where he lives, one just after his death, and a later one: the rows that go from some to none are what
the game drops when he dies; the rows that stay are what a bring-back finds still in place.

PREDICTION (before the first run): at death the titles' holder lines, his vassal contracts, his council and court
positions, secrets and schemes drop; spouse and child links on his family stay; title history keeps him.
CONTROL: a second character who stays alive across the saves keeps a similar count in each.

A mention is the id as a whole number (not part of a longer one). Its field is the nearest `key=` before it on its line,
else the key of the block it sits in. Read-only.
Usage: python -I tests/one-offs/thinking/dying_refs.py <char id> <save.ck3> [<save.ck3> ...]
"""
import bisect
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

TOP = re.compile(rb"(?m)^([A-Za-z_]\w*)=")


def own_span(g: bytes, cid: bytes):
    for sec in ("living", "dead_unprunable", "characters/dead_prunable"):
        try:
            b = gs.locate(g, sec)
        except gs.GamestateError:
            continue
        for e in gs.iter_entries(g, *b.body):
            if e.key == cid:
                return sec, e.open, e.close
    return None, -1, -1


def field_at(g: bytes, pos: int) -> str:
    line_start = g.rfind(b"\n", 0, pos) + 1
    m = None
    for m in re.finditer(rb"([A-Za-z_]\w*)\s*=", g[line_start:pos]):
        pass
    if m:
        return m.group(1).decode()
    depth, i = 0, pos
    while i > 0:                                     # the key of the innermost open block
        i -= 1
        c = g[i]
        if c == 0x7D:
            depth += 1
        elif c == 0x7B:
            if depth == 0:
                k = re.search(rb"([A-Za-z_]\w*|\d+)\s*=\s*$", g[max(0, i - 80):i])
                return k.group(1).decode() if k else "?"
            depth -= 1
    return "?"


def main():
    cid = sys.argv[1].encode()
    rx = re.compile(rb"(?<![\d.])" + cid + rb"(?![\d.])")
    for p in sys.argv[2:]:
        g = read_save(p).gamestate
        tops = [(m.start(), m.group(1).decode()) for m in TOP.finditer(g)]
        starts = [s for s, _ in tops]
        home, o, c = own_span(g, cid)
        count = Counter()
        for m in rx.finditer(g):
            if o <= m.start() < c:
                continue
            sec = tops[bisect.bisect_right(starts, m.start()) - 1][1]
            count[(sec, field_at(g, m.start()))] += 1
        print(f"{Path(p).name}: his entry in {home}; {sum(count.values())} mentions elsewhere")
        for (sec, fld), n in sorted(count.items(), key=lambda kv: (kv[0][0], -kv[1])):
            print(f"    {sec:24s} {fld:28s} {n}")


if __name__ == "__main__":
    main()
