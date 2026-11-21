"""E10: apply the repair pack's R51 (people's cultures) and R52 (counties with none) to a save, alone, through the
same rule functions the pack runs, for the in-game check (listing, then soaks). The full repair pack would also run
R38, R40, R47 and the rest; this one-off isolates the two.

Usage: python -I tests/one-offs/thinking/e10_apply_r51_r52.py <in.ck3> <out.ck3> <ref_1_21.ck3> <ref_1_20.ck3>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.rule_types import RuleContext  # noqa: E402
from ck3_save_migrator.rules import repair_1_21 as RP  # noqa: E402
from ck3_save_migrator.savefile import read_save, write_save  # noqa: E402


class _Rule:
    def __init__(self, rid):
        self.id = rid

    def result(self, matched=0, edited=0, extra=None):
        return {"rule": self.id, "matched": matched, "edited": edited, "extra": extra or {}}


def main(src, out, ref21, ref20):
    save = read_save(src)
    ctx = RuleContext(reference=Path(ref21), source_reference=Path(ref20))
    for rid, fn in (("R51", RP.r51_cultures_without_a_head), ("R52", RP.r52_null_county_cultures)):
        print(fn(save, ctx, _Rule(rid)))
    res = write_save(save, out)
    print(f"wrote {out}; sha256 {res.sha256[:16]}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
