"""E36 (the director, 2026-11-24 18:10): the two routes write different `dna` for the same dead man (Tylze, 50353947).
Separate route from tool version before reading genes: the 1.20 path's input (MIGRATE_TEST__v17.ck3) was written by an
older version of this tool, so compare (1) the v17 input with its 1.21 output (does the 1.21 step touch dna at all?),
(2) the route's output with the 1.20 path's output, person by person.

Run: python -I tests/one-offs/thinking/e36_dna_by_route.py <v17 input> <1.20 path output> <route output>
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

DNA = re.compile(rb'\n\tdna="([^"]*)"')
TYLZE = 50353947


def dnas(path: str) -> dict[int, bytes]:
    g = read_save(path).gamestate
    out = {}
    for sec in ("living", "dead_unprunable", "characters/dead_prunable"):
        try:
            for i, e in T.entries(g, sec):
                m = DNA.search(g, e.open, e.close)
                if m:
                    out[i] = m.group(1)
        except Exception as ex:                     # a section the save does not have
            print(f"  ({path[-30:]}: no {sec}: {type(ex).__name__})")
    return out


v17_in, v17_out, route = (dnas(p) for p in sys.argv[1:4])
for label, d in (("v17 input", v17_in), ("1.20 path output", v17_out), ("route output", route)):
    print(f"{label:17} people with dna: {len(d):6}; Tylze: {d.get(TYLZE, b'(none)')[:60]!r}")


def compare(a: dict, b: dict, la: str, lb: str) -> None:
    both = set(a) & set(b)
    diff = sorted(i for i in both if a[i] != b[i])
    print(f"{la} vs {lb}: {len(both)} people in both, {len(diff)} differ; e.g. {diff[:8]}")


compare(v17_in, v17_out, "v17 input", "1.20 path output")
compare(v17_out, route, "1.20 path output", "route output")
