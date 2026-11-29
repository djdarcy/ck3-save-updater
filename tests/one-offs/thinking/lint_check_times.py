"""Which of lint's checks hold its time on a real output? (unit 5, the lead's build loop: lint was 177 s of the route's
532 s on 2026-11-28, 43 s of reading the game data and 134 s of checks.)

Runs `ck3update lint OUTPUT --reference REF` in-process with every `check_*` function of lint.py wrapped in a timer
(lint_gamestate looks each one up in the module when it calls it, so the wrapper is what runs), and prints each
check's time, largest first, then the total and what the checks do not account for.

PREDICTION (before the first run): one or two checks hold most of the 134 s, as the reference-field check held 118 s
in 2026-11 before its cache; the rest are under 5 s each.
CONTROL: the sum of the checks plus the game data must come to about the lint total the update printed (177 s); a
much smaller sum means the time is outside the check_* functions, and the table is not the answer.

Read-only: lint writes nothing. Usage:
    python -I tests/one-offs/thinking/lint_check_times.py OUTPUT.ck3 REFERENCE.ck3
"""
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import cli, lint as L  # noqa: E402

spent = defaultdict(float)
calls = defaultdict(int)


def timed(name, fn):
    def wrapper(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            spent[name] += time.perf_counter() - t
            calls[name] += 1
    return wrapper


for name in [n for n in dir(L) if n.startswith(("check_", "load_game_data", "lint_gamestate"))]:
    fn = getattr(L, name)
    if callable(fn):
        setattr(L, name, timed(name, fn))
        if hasattr(cli, name):
            setattr(cli, name, getattr(L, name))   # cli imported load_game_data and lint_gamestate by name

out, ref = sys.argv[1], sys.argv[2]
t0 = time.perf_counter()
code = cli.main(["lint", out, "--reference", ref, "-q"])
total = time.perf_counter() - t0
print(f"\nexit {code}; total {total:.1f}s")
for name, s in sorted(spent.items(), key=lambda kv: -kv[1]):
    if s >= 0.5 or name in ("load_game_data", "lint_gamestate"):
        print(f"  {s:7.1f}s  {name}  ({calls[name]} call(s))")
checks = sum(s for n, s in spent.items() if n.startswith("check_"))
print(f"  checks together {checks:.1f}s (they nest: a check that calls another counts both)")
