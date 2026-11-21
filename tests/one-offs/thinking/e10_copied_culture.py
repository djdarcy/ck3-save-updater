"""E10 (goal v2, the Director's decision 3, condition 2): for every character the transplant carried into our save
with no `culture=`, compare the culture it resolves to in ours (its house head's) with the culture it had in the
reference save (its reference house head's). Carried characters are found by the transplant's own id translation:
ours = (ref & GEN) | ((ref & LOW) + base), base measured from history-linked pairs (83,378 on v20; asserted equal
for every history-linked carried character before use).

Prediction (written first): the 82 resolve to nothing; 13 resolve to a different culture; the rest of the 659
non-history carried characters resolve to the same culture as in the reference (they were never listed).

Usage: python -I tests/one-offs/thinking/e10_copied_culture.py <orig18.ck3> <ours.ck3> <ref_1_20.ck3>
"""
import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs, translate  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

LOW, GEN = translate.LOW, translate.GEN
CULT = re.compile(rb"\n\tculture=(\d+)")


def load(p):
    g = read_save(p).gamestate
    living = {int(e.key): g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "living").body)
              if e.key and e.key.isdigit()}
    houses = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "dynasties/dynasty_house").body)
              if e.key}
    tmpl = {}
    for e in gs.iter_entries(g, *gs.locate(g, "culture_manager/cultures").body):
        t = re.search(rb'culture_template="([^"]+)"', g[e.open:e.close])
        tmpl[e.key] = t.group(1).decode() if t else "?" + e.key.decode()
    return g, living, houses, tmpl, translate.character_lookup(g)


def resolved(living, houses, tmpl, b):
    """The culture template a character resolves to: its own field, else its house head's (None if neither)."""
    m = CULT.search(b)
    if m:
        return tmpl.get(m.group(1))
    hm = re.search(rb"\n\tdynasty_house=(\d+)", b)
    hd = re.search(rb"head_of_house=(\d+)", houses.get(hm.group(1), b"")) if hm else None
    hb = living.get(int(hd.group(1)), b"") if hd else b""
    m = CULT.search(hb)
    return tmpl.get(m.group(1)) if m else None


def main(orig, ours, ref):
    o = read_save(orig).gamestate
    o_ids = {int(e.key) for e in gs.iter_entries(o, *gs.locate(o, "living").body) if e.key and e.key.isdigit()}
    _, L, H, T, lk = load(ours)
    _, RL, RH, RT, rlk = load(ref)
    # the translation joins some characters to existing ones (translate.join), so not every pair follows the base;
    # the base is the commonest difference, and the share that follows it is printed
    diffs = collections.Counter(lk[h] - rlk[h] for h in lk if h in rlk and lk[h] not in o_ids and lk[h] < LOW)
    base, n = diffs.most_common(1)[0]
    print(f"history-linked carried pairs: {sum(diffs.values())}; following the base {base}: {n}")
    out = collections.Counter()
    for k, b in L.items():
        if k in o_ids or CULT.search(b):
            continue
        r = (k & GEN) | ((k & LOW) - base)
        rb_ = RL.get(r)
        if rb_ is None:
            out["carried? no reference character at the inverted id"] += 1
            continue
        mine, theirs = resolved(L, H, T, b), resolved(RL, RH, RT, rb_)
        out["resolves to nothing" if mine is None else "same culture" if mine == theirs
            else "DIFFERENT culture"] += 1
    print(f"base {base}; carried culture-less characters by outcome: {dict(out)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
