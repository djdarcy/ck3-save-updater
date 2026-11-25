"""Kind (b)'s build, a poc of reuse (2026-11-25, the we-create design's J, L, M, N): can the existing holdings_plan,
fed rows as kind (a) feeds it through r15_kept, give each carved county the right holder? Wraps Transplant.add for R50
(nothing in the package changes): for every reference county absent from the save whose barony a campaign person
holds (L's first two kinds: the capital's holder; else the holder of the county the capital was carved from), it adds
the county to R50's carry and a row {key, holder, successors=[county]} to t.r15_kept.

Predicted before the run (J, for the five): c_vianden to Jacques (b_vianden), c_taranto to Tressach (b_taranto),
c_volterra to Eicnech (b_volterra), c_guastalla to Folco (b_guastalla), c_castellane to Pernelle (b_castellane); each
under his former liege where that liege outranks a count, else the liege's liege; the other barons keep their baronies.

Run: python -I tests/one-offs/thinking/kindb_poc_rows.py update <the 1.20 save> --reference <1.21 ref> ... -o <out>
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import transplant as TP  # noqa: E402
from ck3_save_migrator import deadtitles as D  # noqa: E402
from ck3_save_migrator.cli import main  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
_add = TP.Transplant.add
done = []


def carved_rows(t):
    parent, _ = D.title_tree(GAME / "common" / "landed_titles")
    first = {}
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_") and p not in first:
            first[p] = k
    ref_keys = t.title_keys()                       # ref id -> key
    by_key = {k: i for i, k in ref_keys.items()}
    save_keys = {t.save_title_key(s): s for s in t.save_titles().ids()}       # key -> save id
    sv = t.save_titles()
    rows, ids = [], set()
    for c, cap in first.items():
        if c in save_keys or c not in by_key:
            continue                                 # not carved (the save has it) or not in the reference
        cap_s = save_keys.get(cap)
        h = sv.holder(cap_s) if cap_s is not None else None
        if h is None:                                # L's second kind: an unheld capital beside a campaign baron
            others = [save_keys[b] for b, p in parent.items() if p == c and b in save_keys and b != cap]
            if not any(sv.holder(s) is not None for s in others):
                continue                             # the 19: left to the game (the lead's read, 05:3x)
            old_county = sv.de_jure(cap_s) if cap_s is not None else None
            h = sv.holder(old_county) if old_county is not None else None
            if h is None:
                continue
        rows.append({"key": cap, "holder": h, "successors": [c], "id": cap_s, "old_liege_key": None})
        ids.add(by_key[c])
    return rows, ids


def add(self, space, ids, rule):
    if rule == "R50" and space == "title" and not done:
        rows, extra = carved_rows(self)
        self.r15_kept = list(self.r15_kept) + rows
        print(f"[kindb-rows] R50 carries {len(set(ids))}; adding {len(extra)} carved counties with {len(rows)} rows",
              flush=True)
        ids = set(ids) | extra
        done.append(rows)
    return _add(self, space, ids, rule)


TP.Transplant.add = add
rc = main(sys.argv[1:])
if not done:
    print("[kindb-rows] R50 never added titles", flush=True)
sys.exit(rc)
