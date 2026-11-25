"""time_reference_fields: what does remembering the reference's half of lint's field check save?

    python tests/one-offs/time_reference_fields.py <an updated save> <the reference save>

Runs lint.check_reference_fields three times on the same two gamestates, in one process: with remembering switched
off (what every update paid before 2026-11-25), then switched on with nothing remembered yet, then switched on
again. Prints each wall time and whether the three reports are the same.

PREDICTION (before the first run, on the 1.20-path output and the 1.21 reference): off and the first "on" take the
same time within a tenth; the second "on" takes about half of it or less; the three reports are identical.
CONTROL: "off" is the old code path (reference_coverage computes and keeps nothing), so off against the second "on"
is the before and after on one machine state.

The remembered file goes to a scratch cache folder made here (CK3UPDATE_CACHE_DIR), never the real one.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("save")
    ap.add_argument("reference")
    a = ap.parse_args(argv)
    os.environ["CK3UPDATE_CACHE_DIR"] = tempfile.mkdtemp(prefix="ck3-time-reference-fields-")
    from ck3_save_migrator import config
    from ck3_save_migrator import lint as L
    from ck3_save_migrator.savefile import read_save
    g, ref = read_save(a.save).gamestate, read_save(a.reference).gamestate
    print(f"save {len(g):,} bytes; reference {len(ref):,} bytes; scratch cache {os.environ['CK3UPDATE_CACHE_DIR']}")
    real = config.index_cache_on
    reports = []
    for label, on in (("remembering off", False), ("on, nothing remembered", True), ("on, remembered", True)):
        config.index_cache_on = (lambda path=None: True) if on else (lambda path=None: False)
        rep = L.LintReport()
        t = time.perf_counter()
        L.check_reference_fields(g, rep, ref)
        print(f"{label:24} {time.perf_counter() - t:7.1f} s; findings {len(rep.findings)}; "
              f"remembered files {len(L.coverage_cache_files())}", flush=True)
        reports.append([(f.check, f.severity, f.count, f.examples) for f in rep.findings])
    config.index_cache_on = real
    print("the three reports are identical:", reports[0] == reports[1] == reports[2])
    return 0 if reports[0] == reports[1] == reports[2] else 1


if __name__ == "__main__":
    raise SystemExit(main())
