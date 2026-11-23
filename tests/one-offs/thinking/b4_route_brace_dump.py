"""B4's route failure (2026-11-23 14:1x): ``update`` of the 1.8 original with B4 stopped with "unbalanced '{' at
offset 4195288". This runs the same update with ``gamestate.match_brace`` wrapped: on that error it prints the bytes
around the offset (with offsets) and re-raises. Writes the output under private/data/b4/ only.

Usage: python -I tests/one-offs/thinking/b4_route_brace_dump.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import cli  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402

_orig = gs.match_brace


def traced(data, open_pos, *a, **k):
    try:
        return _orig(data, open_pos, *a, **k)
    except gs.GamestateError:
        lo = max(0, open_pos - 1500)
        print(f"\n=== unbalanced at {open_pos} (data {len(data):,} bytes); bytes {lo}..{open_pos + 2500}:")
        print(bytes(data[lo:open_pos + 2500]).decode("latin-1"))
        print("=== end")
        raise


gs.match_brace = traced
for mod in list(sys.modules.values()):            # modules that imported the name directly
    if getattr(mod, "match_brace", None) is _orig and mod is not gs:
        mod.match_brace = traced

ORIG = "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
REF = "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
sys.exit(cli.main(["update", ORIG, "--reference", REF, "--custom-faith-as", "faith", "--auto", "all", "--force",
                   "-o", "private/data/b4/route_fix_dbg.ck3", "--report", "private/data/b4/route_fix_dbg.report.json"]))
