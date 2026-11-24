"""The director's inference (2026-11-24): Transplant.add() resets _closed but not the plan caches in _ent, so a plan
asked for before a later add() may be stale. Read: R50 calls redrawn_plan() (which calls orphan_plan(), and both read
self.carry) before t.add("title", want, "R50").

Measure on real runs, changing nothing: wrap Transplant.add; at each call, for every carry-dependent cache that already
exists, recompute it after the add on a copy of _ent and compare with the cached value; then put _ent back exactly, so
the run's output is the tool's own. Prints one line per add and a total.

Run: python -I tests/one-offs/thinking/stale_plan_caches_at_add.py <update args ...>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import transplant as TP  # noqa: E402
from ck3_save_migrator.cli import main  # noqa: E402

CACHES = {"_orphans": "orphan_plan", "_redrawn": "redrawn_plan", "_newduchy": "newduchy_plan",
          "_reparent": "reparent_plan", "_moves": "contract_moves", "_settle": "settle_plan",
          "_holdings": "holdings_plan", "_attach": "attach_plan", "_duchy_holders": "duchy_holders",
          "_title_moves": "title_moves"}
STALE = []
_add = TP.Transplant.add


def add(self, space, ids, rule):
    before = {k for k in CACHES if k in self._ent}
    _add(self, space, ids, rule)
    for k in sorted(before):
        keep = dict(self._ent)
        old = keep[k]
        for kk in CACHES:                       # recompute from scratch: drop every carry-dependent cache
            self._ent.pop(kk, None)
        self._ent.pop("_moved_titles", None)
        try:
            new = getattr(self, CACHES[k])()
        finally:
            self._ent.clear()
            self._ent.update(keep)
        same = old == new
        size = len(old) if hasattr(old, "__len__") else "?"
        diff = ""
        if not same and isinstance(old, dict) and isinstance(new, dict):
            ks = set(old) ^ set(new) | {x for x in set(old) & set(new) if old[x] != new[x]}
            diff = f"; {len(ks)} key(s) differ, e.g. {sorted(ks, key=str)[:5]}"
        print(f"[stale-probe] add({space}, {len(set(ids))}, {rule}): cache {k} ({size}) "
              f"{'unchanged' if same else 'STALE'}{diff}", flush=True)
        if not same:
            STALE.append((rule, k))


TP.Transplant.add = add
rc = main(sys.argv[1:])
print(f"[stale-probe] total: {len(STALE)} stale cache(s) at add(): {STALE}", flush=True)
sys.exit(rc)
