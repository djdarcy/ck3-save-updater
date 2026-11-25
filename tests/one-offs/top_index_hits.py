"""top_index_hits: how often does gamestate._top_index rebuild the index of top-level sections, and for whom?

A function profile of one update (2026-11-25, the 1.20-path save): _top_index was called 286 times and took 157 s of
695 s, with 185,299 calls to match_brace inside it, about 648 per call. That reads as a full rebuild on every call,
though the function keeps the last 4 gamestates' indexes by identity.

PREDICTION (before the run): most calls are misses; the callers alternate between more than 4 distinct byte
objects, or pass a new object each time, so the 4-entry cache thrashes.
CONTROL: a second call with the same object right after a miss must be a hit (the cache itself works).

Wraps _top_index and runs any ck3update command unchanged, like stale_plan_caches_at_add.py wraps Transplant.add:

    python tests/one-offs/top_index_hits.py lint <save> --reference <ref>
    python tests/one-offs/top_index_hits.py update <save> ... -o <scratch output>

Prints, at the end: calls, hits, misses, seconds in misses, the distinct objects (by id and length) with their
hit and miss counts, and the callers of the misses. Changes nothing: the wrapped function's result is returned as is.
"""
from __future__ import annotations

import collections
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.cli import main  # noqa: E402

_real = gs._top_index
calls = collections.Counter()
by_object: dict[tuple[int, int], collections.Counter] = collections.defaultdict(collections.Counter)
miss_callers = collections.Counter()
miss_seconds = 0.0
order: list[str] = []


def _caller() -> str:
    f = sys._getframe(2)
    names = []
    while f is not None and len(names) < 4:
        if f.f_code.co_filename.endswith(".py") and "top_index_hits" not in f.f_code.co_filename:
            names.append(f"{Path(f.f_code.co_filename).stem}.{f.f_code.co_name}")
        f = f.f_back
    return " < ".join(names)


def counted(data):
    global miss_seconds
    hit = any(d is data for d, _ in gs._TOP_INDEX)
    t = time.perf_counter()
    out = _real(data)
    key = (id(data), len(data))
    if hit:
        calls["hit"] += 1
        by_object[key]["hit"] += 1
    else:
        miss_seconds += time.perf_counter() - t
        calls["miss"] += 1
        by_object[key]["miss"] += 1
        miss_callers[_caller()] += 1
        if len(order) < 60:
            order.append(f"{len(data):,}")
    return out


gs._top_index = counted
rc = main(sys.argv[1:])
total = calls["hit"] + calls["miss"]
print(f"\n[top-index] {total} calls: {calls['hit']} hits, {calls['miss']} misses ({miss_seconds:.1f} s in misses); "
      f"{len(by_object)} distinct objects", flush=True)
for (ident, size), c in sorted(by_object.items(), key=lambda kv: -kv[1]["miss"])[:12]:
    print(f"[top-index]   object {ident:#x} of {size:,} bytes: {c['miss']} misses, {c['hit']} hits")
print("[top-index] the lengths of the first misses, in order: " + " ".join(order[:40]))
for who, n in miss_callers.most_common(12):
    print(f"[top-index]   {n:4d} misses from {who}")
sys.exit(rc)
