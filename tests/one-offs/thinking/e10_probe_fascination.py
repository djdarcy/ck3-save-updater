"""E10 probe (goal 2026-11-21__15-06-39): give the cultures that lack `fascination_marker` one, to test in the game
whether a culture without it loads as null (error.log: "Scoped object of type 'culture' is not valid ( weak (Culture -
4294967295)!)"). A PROBE ONLY: the marker value is provisional and nothing here ships.

Value: the fresh game's marker for a culture of the same template, else the fresh game's commonest marker. Inserted
after the entry's
`culture_reformation` block, where the game writes it.

Prediction (written first, design 15:05 addendum): if a culture without the marker loads as null, the soak's
culture-trigger errors fall by more than 80%; if not, they stay within run-to-run noise (roughly 11,000 to 15,000).

Usage: python -I tests/one-offs/thinking/e10_probe_fascination.py <fresh.ck3> <in.ck3> <out.ck3>
"""
import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save, write_save  # noqa: E402

TEMPLATE = re.compile(rb'culture_template="?([a-z_0-9]+)')
MARKER = re.compile(rb"\n\t\t\tfascination_marker=([a-z_0-9]+)")


def cultures(g):
    return [(e.key, e.open, e.close) for e in gs.iter_entries(g, *gs.locate(g, "culture_manager/cultures").body)
            if e.key]


def main(fresh, src, out):
    f = read_save(fresh).gamestate
    by_template, common = {}, collections.Counter()
    for _, o, c in cultures(f):
        b = f[o:c]
        t, m = TEMPLATE.search(b), MARKER.search(b)
        if m:
            common[m.group(1)] += 1
            if t:
                by_template.setdefault(t.group(1), m.group(1))
    save = read_save(src)
    g = save.gamestate
    edits = []
    for key, o, c in cultures(g):
        b = g[o:c]
        if MARKER.search(b):
            continue
        # (a "known" filter was tried and dropped: culture_innovation lists in-progress entries too, so every
        # innovation looked known; any valid innovation key is enough for a probe)
        t = TEMPLATE.search(b)
        val = (by_template.get(t.group(1)) if t else None) or common.most_common(1)[0][0]
        r = b.find(b"\n\t\t\tculture_reformation=")
        if r < 0:
            sys.exit(f"culture {key.decode()}: no culture_reformation field to anchor on")
        end = gs.match_brace(b, b.index(b"{", r))
        edits.append((o + end + 1, b"\n\t\t\tfascination_marker=" + val, key, t.group(1) if t else b"?"))
    for at, ins, _, _ in sorted(edits, reverse=True):
        save.replace_range(at, at, ins)
    res = write_save(save, out)
    print(f"wrote {out}: {len(edits)} cultures given a marker; sha256 {res.sha256[:16]}")
    for _, ins, k, t in edits:
        print(f"  {k.decode()} {t.decode()}: {ins.strip().decode()}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
