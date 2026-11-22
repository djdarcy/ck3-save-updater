"""Count, per save, how many cultures have each Development / Prosperity innovation done (progress 100) or part-way,
and how many cultures carry a fascination marker on one. Read-only.

Usage: python -I tests/one-offs/innovation_progress.py <label>=<save.ck3> [...]

Written for R53 (v0.6.58): the Prosperity counts of the tool's 1.21 output, and of the game's own save of it, should
equal the Development counts of the 1.20 input."""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ck3_save_migrator import gamestate as gs            # noqa: E402
from ck3_save_migrator.savefile import read_save         # noqa: E402

_INN = re.compile(rb'type="?innovation_(development|prosperity)_0([1-4])"?\s*(?:progress=([0-9.]+))?')
_MARK = re.compile(rb'fascination_marker="?innovation_(development|prosperity)_0([1-4])')


def count(path: str) -> tuple[collections.Counter, collections.Counter, int]:
    g = read_save(path).gamestate
    prog, marks, n = collections.Counter(), collections.Counter(), 0
    for e in gs.iter_entries(g, *gs.locate(g, "culture_manager/cultures").body):
        if not e.key:
            continue
        n += 1
        body = g[e.open:e.close]
        for m in _INN.finditer(body):
            if m.group(3):
                state = "done" if float(m.group(3)) >= 100 else "part-way"
                prog[(m.group(1).decode(), int(m.group(2)), state)] += 1
        mm = _MARK.search(body)
        if mm:
            marks[f"{mm.group(1).decode()}_0{mm.group(2).decode()}"] += 1
    return prog, marks, n


def main(args: list[str]) -> int:
    if not args:
        print(__doc__)
        return 2
    for arg in args:
        label, _, path = arg.partition("=")
        prog, marks, n = count(path)
        print(f"== {label}: {n} cultures")
        for (kind, i, state), c in sorted(prog.items()):
            print(f"   {kind}_0{i} {state}: {c}")
        print(f"   fascination markers: {dict(sorted(marks.items())) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
