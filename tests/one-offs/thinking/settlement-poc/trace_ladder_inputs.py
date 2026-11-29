"""The family ladder batch, a trace of its inputs: runs the route (or the 1.20 path) update in-process up to the
transplant's edit pass and stops there (no output is written), printing for the named baronies and barons the values
the ladder and the lone-baron step decide on: the reparent plan's county, its holder by each plan, the baron's
contracts in the save and in contract_moves, and attach_plan's created contracts for the named rulers.

    python -I tests/one-offs/thinking/settlement-poc/trace_ladder_inputs.py route|v17 <scratch_dir>

Reads only; stops before writing.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import transplant as TR          # noqa: E402
from ck3_save_migrator import cli                        # noqa: E402

INPUTS = {
    "route": ROOT / "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3",
    "v17": Path.home() / "Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3",
}
REFERENCE = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
BARONIES = ("b_orange", "b_yichun", "b_yongfeng", "b_deventer", "b_buccino", "b_termini")


class Stop(Exception):
    pass


def traced(self):
    plan, head = self.reparent_plan(), self._ent["_reparent_head"]
    skey = {v: k for k, v in ((k, i) for i, (k, *_r) in head.items())} if head else {}
    sv = self.save_titles()
    settle, hp = self.settle_plan(), self.holdings_plan()
    moves = {cid: (o, n) for cid, _s, o, n in self.contract_moves()}
    for s, (old, want, case) in plan.items():
        if head[s][0] in BARONIES:
            c = want[1]
            print(f"TRACE {head[s][0]}: baron {head[s][1]} case {case!r} want {want} "
                  f"county_holder {self.county_holder(want, head)} settle {settle.get(c, {}).get('new')} "
                  f"holdings {hp['titles'].get(c, (None,))[0]} arena_moves "
                  f"{[r for r in self.arena_moves() if r.get('county') == c][:1]}", flush=True)
    for key in BARONIES:
        sid = next((i for i in sv.ids() if self.save_title_key(i) == key), None)
        rid = next((r for r, k in self.title_keys().items() if k == key), None)
        print(f"TRACE {key}: save id {sid} (holder {sv.holder(sid) if sid else None}, de facto "
              f"{self.save_title_key(sv.de_facto(sid)) if sid and sv.de_facto(sid) else None}); ref id {rid} "
              f"(holder {self.ref_titles().holder(rid) if rid else None}, capital {self.ref_titles().capital_barony(rid) if rid else None})",
              flush=True)
    at = self.attach_plan()
    for x in (112163, 112647):                     # output ids of b_buccino's and b_termini's holders
        refs = [r for r in at["create"] if self.tr.spaces["character"].translate(r) == x]
        print(f"TRACE attach create for {x}: {[(r, at['create'][r]) for r in refs]}", flush=True)
    print(f"TRACE contract_moves: {len(moves)}; for the named barons: "
          f"{[(cid, m) for cid, m in moves.items() if m[0] in (33580778, 110904, 16835700)][:6]}", flush=True)
    raise Stop()


TR.Transplant.edits = traced

if __name__ == "__main__":
    arm, out_dir = sys.argv[1], Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        cli.main(["update", str(INPUTS[arm]), "--reference", str(REFERENCE), "--custom-faith-as", "faith",
                  "--auto", "all", "--force", "-o", str(out_dir / f"trace_{arm}.ck3")])
    except Stop:
        pass
