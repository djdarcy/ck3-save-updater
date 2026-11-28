"""Unit 4 (3), a trace: why does Transplant.settle_plan leave the route's two "capital" re-parent cases (b_verdun in
c_verdun, b_castellane in c_castellane) to the reference ruler, when its loop would give such a county to the
barony's old count? Runs the route update in-process with settle_plan wrapped: after it returns, prints, for each
named barony, every value settle_plan's filter tests (the re-parent case, want, want in carry["title"], in carved,
county_holder) and whether the county got a row.

    python -I tests/one-offs/thinking/settlement-poc/trace_capital_case.py <scratch_dir>

Writes the update's output only under <scratch_dir>; reads the 1.8.1 original and the 1.21 reference.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import transplant as TR          # noqa: E402
from ck3_save_migrator import cli                        # noqa: E402

BARONIES = ("b_verdun", "b_castellane")
ORIGINAL = ROOT / "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
REFERENCE = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"

_orig = TR.Transplant.settle_plan
_done: set = set()


def traced(self):
    first = "_settle" not in self._ent
    if first:                       # the filter's inputs at the moment of the first (cached) call
        plan0 = self.reparent_plan()
        head0 = self._ent["_reparent_head"]
        for s, (old, want, case) in plan0.items():
            if head0[s][0] in BARONIES:
                print(f"TRACE-FIRST-CALL {head0[s][0]}: case={case!r} in_carry="
                      f"{want[0] == 'ref' and want[1] in self.carry['title']} in_carved={want[1] in self.carved} "
                      f"county_holder={self.county_holder(want, head0)} carry_titles={len(self.carry['title'])}",
                      flush=True)
    out = _orig(self)
    if id(self) in _done:
        return out
    _done.add(id(self))
    from ck3_save_migrator import settlement as SR
    arenas = self.settle_arenas()
    print(f"TRACE stepped_aside: {self._ent.get('_settle_stepped_aside')}", flush=True)
    for k in ("c_verdun", "c_castellane"):
        a = arenas.get(k) if arenas else None
        al = SR.settle(a) if a else None
        print(f"TRACE arena {k}: step={al.step if al else None} holder={al.holder if al else None} "
              f"winner={al.winner if al else None} required={[p.id for p in a.parts if p.required] if a else None} "
              f"kept_for={ {row['holder'] for row in self.r15_kept if k in row['successors']} }", flush=True)
    plan, head = self.reparent_plan(), self._ent["_reparent_head"]
    for s, (old, want, case) in plan.items():
        key = head[s][0]
        if key not in BARONIES:
            continue
        in_carry = want[0] == "ref" and want[1] in self.carry["title"]
        print(f"TRACE {key}: case={case!r} want={want} old={old} (old holder "
              f"{head.get(old, (None, None))[1] if old is not None else None}) in_carry={in_carry} "
              f"in_carved={want[1] in self.carved} county_holder={self.county_holder(want, head)} "
              f"row={want[1] in out}", flush=True)
    return out


TR.Transplant.settle_plan = traced

if __name__ == "__main__":
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    sys.exit(cli.main(["update", str(ORIGINAL), "--reference", str(REFERENCE), "--custom-faith-as", "faith",
                       "--auto", "all", "--force", "-o", str(out_dir / "trace_route.ck3")]))
