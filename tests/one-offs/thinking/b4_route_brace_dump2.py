"""B4's route failure, second probe (2026-11-23 14:5x). The first (b4_route_brace_dump.py) showed the unbalanced brace
is ``landed_titles={`` itself, first seen at about 251.9 MB, after the transplant. This reruns the same update,
prints B4's redrawn plan (save county, its old duchy, the new duchy), and at the first unbalanced brace writes the
whole gamestate to private/data/b4/bad_gamestate.txt and stops. Writes only under private/data/b4/.

Usage: python -I tests/one-offs/thinking/b4_route_brace_dump2.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import cli  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import transplant as TP  # noqa: E402

_orig = gs.match_brace


def traced(data, open_pos, *a, **k):
    try:
        return _orig(data, open_pos, *a, **k)
    except gs.GamestateError:
        Path("private/data/b4/bad_gamestate.txt").write_bytes(bytes(data))
        print(f"\n=== unbalanced at {open_pos}; gamestate written ({len(data):,} bytes)", flush=True)
        os._exit(3)


gs.match_brace = traced
for mod in list(sys.modules.values()):
    if getattr(mod, "match_brace", None) is _orig and mod is not gs:
        mod.match_brace = traced

_plan = TP.Transplant.redrawn_plan


def logged(self):
    out = _plan(self)
    if not getattr(self, "_b4_logged", False):
        self._b4_logged = True
        sv = self.save_titles()
        print(f"\n=== redrawn_plan: {len(out)}", flush=True)
        for s, (d, p) in sorted(out.items()):
            print(f"  {s} {self.save_title_key(s)}: {sv.de_jure(s)} {self.save_title_key(sv.de_jure(s))} -> {d} "
                  f"{self.save_title_key(d)}", flush=True)
    return out


TP.Transplant.redrawn_plan = logged

ORIG = "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
REF = "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
sys.exit(cli.main(["update", ORIG, "--reference", REF, "--custom-faith-as", "faith", "--auto", "all", "--force",
                   "-o", "private/data/b4/route_fix_dbg2.ck3", "--report", "private/data/b4/route_fix_dbg2.report.json"]))
