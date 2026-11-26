"""Replay every call one ck3update command makes to gamestate.match_brace and iter_entries through each arm of the
scanner proof of concept, compare every result with the reference's, and time each arm on the same calls.

    python tests/one-offs/thinking/poc-scanner/replay.py [--arms A,P,R] -- update <save> ... -o <scratch output>

Steps: run the command once with the two functions wrapped, recording each call's arguments and keeping the gamestate
objects it was called on; then, with the real functions back in place, replay all the calls through each arm in
turn: A, the reference (gamestate's own functions); P, fewer Python steps (fast_py.py); R, compiled (the Rust module
`ck3scan`, when it is built and importable). iter_entries results are taken whole (a list), for every arm alike.

Prints, per arm and per function: seconds, bytes walked per second, and how many calls gave a result different from
the reference's (a different value, or a different kind of error). Any difference is listed with its call. The
written prediction and the falsifiers live in the design note's addenda, written before each arm was built.

Writes nothing but what the command itself writes.
"""
# ck3update-tools: no-game-action (it runs only the ck3update command it is given)
from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# the package already on the path (an export, by PYTHONPATH) wins; the checkout only when none is
if importlib.util.find_spec("ck3_save_migrator") is None:
    sys.path.insert(0, str(HERE.parents[3]))
sys.path.insert(0, str(HERE))
import ck3_save_migrator  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402

print(f"[replay] package: {Path(ck3_save_migrator.__file__).parent}", flush=True)

REF = {"match_brace": gs.match_brace, "iter_entries": gs.iter_entries}
objects: dict[int, bytes] = {}
trace: list[tuple] = []


def _keep(data) -> int:
    k = id(data)
    objects.setdefault(k, data)
    return k


def rec_match(data, open_pos, limit=None):
    trace.append(("match_brace", _keep(data), open_pos, limit))
    return REF["match_brace"](data, open_pos, limit)


def rec_entries(data, start, end):
    trace.append(("iter_entries", _keep(data), start, end))
    return REF["iter_entries"](data, start, end)


def arm(name):
    if name == "A":
        return REF["match_brace"], REF["iter_entries"]
    if name == "P":
        import fast_py
        return fast_py.match_brace, fast_py.iter_entries
    if name == "R":
        import ck3scan                         # the Rust module, built from rust/ beside this file
        return ck3scan.match_brace, ck3scan.iter_entries
    raise SystemExit(f"no arm {name}")


def outcome(fn, call):
    kind, k, a, b = call
    try:
        if kind == "match_brace":
            return fn(objects[k], a, b)
        return [(e.key, e.start, e.open, e.close) for e in fn(objects[k], a, b)]
    except gs.GamestateError as exc:
        return ("GamestateError", str(exc).split(" at offset")[0])


def main(argv: list[str]) -> int:
    cut = argv.index("--") if "--" in argv else -1
    if cut < 0:
        print(__doc__)
        return 2
    opts, cmd = argv[:cut], argv[cut + 1:]
    arms = (opts[opts.index("--arms") + 1] if "--arms" in opts else "A,P").split(",")

    gs.match_brace, gs.iter_entries = rec_match, rec_entries
    from ck3_save_migrator.cli import main as ck3update
    t = time.perf_counter()
    rc = ck3update(cmd)
    print(f"[replay] the command: exit {rc}, {time.perf_counter() - t:.0f} s; {len(trace):,} calls recorded on "
          f"{len(objects):,} objects", flush=True)
    gs.match_brace, gs.iter_entries = REF["match_brace"], REF["iter_entries"]

    walked = {"match_brace": 0, "iter_entries": 0}
    reference = []
    for call in trace:
        r = outcome(REF[call[0]], call)
        reference.append(r)
        walked[call[0]] += (r - call[2]) if call[0] == "match_brace" and isinstance(r, int) else (call[3] - call[2])
    for name in arms:
        fns = dict(zip(("match_brace", "iter_entries"), arm(name)))
        secs = {"match_brace": 0.0, "iter_entries": 0.0}
        diffs = []
        for call, want in zip(trace, reference):
            t = time.perf_counter()
            got = outcome(fns[call[0]], call)
            secs[call[0]] += time.perf_counter() - t
            if got != want:
                diffs.append((call[0], call[2], call[3], str(want)[:80], str(got)[:80]))
        for fn in ("match_brace", "iter_entries"):
            n = sum(1 for c in trace if c[0] == fn)
            rate = walked[fn] / secs[fn] / 1e6 if secs[fn] else 0.0
            print(f"[replay] arm {name} {fn:12}: {n:>8,} calls, {secs[fn]:8.1f} s, {rate:8.1f} MB/s walked, "
                  f"{sum(1 for d in diffs if d[0] == fn)} different from the reference", flush=True)
        for d in diffs[:10]:
            print(f"[replay]   different: {d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
