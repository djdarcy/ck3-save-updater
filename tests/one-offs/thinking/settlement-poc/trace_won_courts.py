"""Unit 4 (4), a trace: why do some reference rulers displaced by the "won" rows (117662, 117642, 117691) get no
court? The court step in Transplant.edits gives an employer only when every title of the ruler's REFERENCE domain
(less those joined to the campaign's) is among the titles he loses (x_drop). Runs the route update in-process with
settle_plan wrapped: after the first call, prints for each named ruler his reference domain (key, ref id, joined?),
the settle rows he is displaced from, the holdings_plan titles he loses, and which domain titles are in neither.

    python -I tests/one-offs/thinking/settlement-poc/trace_won_courts.py <scratch_dir> [ruler ...]

Writes the update's output only under <scratch_dir>; reads the 1.8.1 original and the 1.21 reference.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import transplant as TR          # noqa: E402
from ck3_save_migrator import cli                        # noqa: E402

ORIGINAL = ROOT / "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
REFERENCE = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
RULERS = [int(a) for a in sys.argv[2:]] or [117662, 117642, 117691, 110729]

_orig = TR.Transplant.holdings_plan
_done: set = set()


def traced(self):
    out = _orig(self)
    if id(self) in _done:
        return out
    _done.add(id(self))
    tmap = self.tr.spaces["title"]
    settle = self.settle_plan()
    keys = self.title_keys()
    cm = self.tr.spaces["character"]
    # RULERS are output ids (as the tools print them); the plans work in reference ids
    refs = sorted({d["x"] for d in settle.values() if cm.translate(d["x"]) in RULERS or d["x"] in RULERS})
    print(f"TRACE rulers {RULERS} -> reference ids {refs}", flush=True)
    for x in refs:
        print(f"TRACE {x} -> output {cm.translate(x)}: joined={x in cm.join}", flush=True)
        ch = self.character(x)
        m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.ref[ch[1].start:ch[1].end]) if ch else None
        dom = [int(t) for t in (m.group(1).split() if m else [])]
        rows = {c: d for c, d in settle.items() if d["x"] == x}
        lost = {tmap.translate(c) for c in rows} | {tmap.translate(d["capital"]) for d in rows.values()
                                                    if d["capital"] is not None}
        lost |= out["x_drop"].get(x, set())
        print(f"TRACE {x}: in carry={x in self.carry['character']} employer={self.employer.get(x)}", flush=True)
        for t in dom:
            print(f"TRACE   domain {keys.get(t, t)} ref={t} joined={t in tmap.join} out={tmap.translate(t)} "
                  f"lost={tmap.translate(t) in lost} carried={t in self.carry['title']}", flush=True)
        for c, d in rows.items():
            print(f"TRACE   row {keys.get(c, c)} new={d['new']} settled_by={d['settled_by']} "
                  f"capital={keys.get(d['capital'], d['capital'])}", flush=True)
    return out


TR.Transplant.holdings_plan = traced

if __name__ == "__main__":
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    sys.exit(cli.main(["update", str(ORIGINAL), "--reference", str(REFERENCE), "--custom-faith-as", "faith",
                       "--auto", "all", "--force", "-o", str(out_dir / "trace_route.ck3")]))
