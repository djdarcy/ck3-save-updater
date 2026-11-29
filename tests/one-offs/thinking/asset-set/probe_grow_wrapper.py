"""The probe build for S2 step 3's proof load (the director, 2026-11-29: "the probe build is acceptable as step 3's
proof ... It is a probe, never shipped: the wrapper and the proposal's rows stay out of the package; the save's name
says so"). Runs the update with carry_1_21.load_successors answering the shipped table plus the 2026-11-25 proposal's
rows (the same reading as districts_over_slots_by_the_carry.table_with_proposal), so grow, the ports, the
kept-though-culture-locked rule and the border-forts gate meet real rows. Nothing in the package or its table changes.

    python scripts/identity.py route --fresh --wrap tests/one-offs/thinking/asset-set/probe_grow_wrapper.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/one-offs/thinking"))

from districts_over_slots_by_the_carry import table_with_proposal  # noqa: E402

from ck3_save_migrator import carry_1_21, cli                     # noqa: E402

_table = table_with_proposal()[0]
carry_1_21.load_successors = lambda path=None: _table            # the rules import it at call time

if __name__ == "__main__":
    sys.exit(cli.main(sys.argv[1:]))
