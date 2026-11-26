"""Run one ck3update command with gamestate.match_brace and iter_entries replaced by an arm of the scanner proof of
concept, to measure the whole command's wall time with it, against the same command without.

    PYTHONPATH=<an export> python tests/one-offs/thinking/poc-scanner/with_arm.py P -- update <save> ... -o <out>
    PYTHONPATH=<an export> python tests/one-offs/thinking/poc-scanner/with_arm.py A -- update ...   # no change

Prints the package imported (it must be the export's) and the wall time. The output's hash is the caller's to
compare: an arm that changes a byte has failed, whatever its speed.
"""
# ck3update-tools: no-game-action (it runs only the ck3update command it is given)
from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if importlib.util.find_spec("ck3_save_migrator") is None:
    sys.path.insert(0, str(HERE.parents[3]))
sys.path.insert(0, str(HERE))
import ck3_save_migrator  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402

which, cmd = sys.argv[1], sys.argv[sys.argv.index("--") + 1:]
print(f"[with_arm] package: {Path(ck3_save_migrator.__file__).parent}; arm {which}", flush=True)
if which == "P":
    import fast_py
    gs.match_brace, gs.iter_entries = fast_py.match_brace, fast_py.iter_entries
elif which != "A":
    raise SystemExit(f"no arm {which}")
from ck3_save_migrator.cli import main  # noqa: E402

t = time.perf_counter()
rc = main(cmd)
print(f"[with_arm] arm {which}: exit {rc}, wall {time.perf_counter() - t:.1f} s", flush=True)
sys.exit(rc)
