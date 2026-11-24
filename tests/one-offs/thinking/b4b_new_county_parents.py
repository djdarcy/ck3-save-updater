"""Where does the game put a county it creates at the 1.21 conversion? (B4b's measurement, first part.)

Run: python -I tests/one-offs/thinking/b4b_new_county_parents.py <pre-load output> <game re-save> <fresh 1.21 reference>

For every county in the re-save that the pre-load output lacks (the game created it at load): its baronies (from the
fresh reference's de jure map), which county held those baronies in the pre-load output (the "parent"), the parent's
duchy there, the duchy the game gave the new county, and the fresh game's duchy. Classes: subdivision (all its
baronies existed in the output under one county), split parents (under several), new land (none existed).
Hypothesis under test: the game puts a new county in the duchy its parent county has in the save. Read-only.
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import realms as R  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

_DJ = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"de_jure_liege=(\d+)")
_KEY = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"key=\"?([\w\-']+)\"?")


def liege_of(path):
    """title key -> its de jure liege's key, for every titled entry."""
    g = read_save(path).gamestate
    keys, dj = {}, {}
    for e in R._blocks(g, "landed_titles/landed_titles"):
        if e.key and e.key.isdigit():
            b = g[e.open:min(e.close, e.open + 4096)]
            if k := _KEY.search(b):
                keys[e.key] = k.group(1).decode()
            if d := _DJ.search(b):
                dj[e.key] = d.group(1)
    return {k: keys.get(dj[i]) for i, k in keys.items() if i in dj}


def main(out_p, resave_p, fresh_p):
    out, re_, fresh = liege_of(out_p), liege_of(resave_p), liege_of(fresh_p)
    new = sorted(c for c in re_ if c.startswith("c_") and c not in out)
    kinds, verdict = Counter(), Counter()
    for c in new:
        baronies = [b for b, lg in fresh.items() if b.startswith("b_") and lg == c]
        parents = Counter(out.get(b) for b in baronies if b in out)
        missing = sum(1 for b in baronies if b not in out)
        kind = "new land" if not parents else ("subdivision" if len(parents) == 1 and not missing else "mixed")
        kinds[kind] += 1
        par = parents.most_common(1)[0][0] if parents else None
        par_duchy = out.get(par) if par else None
        game, fr = re_.get(c), fresh.get(c)
        v = ("follows parent" if par_duchy and game == par_duchy else "not parent's") + \
            ("; right" if game == fr else "; WRONG")
        verdict[v] += 1
        print(f"{c}: {kind}; {len(baronies)} baronies ({missing} new); parent {par} in {par_duchy}; "
              f"game put it in {game}; fresh {fr}  [{v}]")
    print(f"\n{len(new)} counties created at load; {dict(kinds)}")
    print(f"verdicts: {dict(verdict)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
