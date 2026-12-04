"""scanner_trace: how much of the same text do gamestate.match_brace and iter_entries re-read in one command?

Step 1 of the scanner proof of concept (2026-11-25__03-31-14__claude_poc-design-a-faster-scanner-compiled-or-the-
block-index-we-have.md). Wraps both functions and runs any ck3update command unchanged, as top_index_hits.py does:

    python tests/one-offs/scanner_trace.py update <save> ... -o <scratch output>

For each gamestate object the two functions are called on, it counts the calls and the bytes each call walks
(match_brace: from the open brace to the close it returns; iter_entries: the body it is given), and prints, per
object, the bytes walked divided by the object's size: the number of times the object's text was walked over.

PREDICTION (before the run, on the 1.20-path update at 94f735f): on the gamestates the rules work on, the text is
walked over 10 times or more between edits, so a map built once per object (the block index, about 11 s to build)
would pay; at least 80% of all bytes walked fall on objects walked 5 times or more.
CONTROL: the totals of calls by function must match a plain profile's call counts for the same command (cProfile
on 2026-11-25: 297,756 match_brace and 2,507,604 iter_entries calls before the lead's 0.6.107 and 0.6.108, so
fewer now); a count far off means the wrapper misses calls.
FALSIFIER: if most bytes walked fall on objects walked fewer than 5 times, arm B (the block index) cannot pay and
step 2 is skipped.

Changes nothing: each wrapped function returns what the real one returns (iter_entries stays a lazy generator).
Writes only what the command itself writes, and one summary to stdout.
"""
# ck3update-tools: no-game-action (it runs only the ck3update command it is given)
from __future__ import annotations

import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ck3_save_migrator import gamestate as gs  # noqa: E402

_match, _entries = gs.match_brace, gs.iter_entries
size: dict[int, int] = {}
calls: dict[int, collections.Counter] = collections.defaultdict(collections.Counter)
walked: dict[int, collections.Counter] = collections.defaultdict(collections.Counter)
keep: list = []                     # the objects themselves, so an id is never reused by a new object mid-run


def _seen(data) -> int:
    k = id(data)
    if k not in size:
        size[k] = len(data)
        keep.append(data)
    return k


def match_brace(data, open_pos, limit=None):
    close = _match(data, open_pos, limit)
    k = _seen(data)
    calls[k]["match_brace"] += 1
    walked[k]["match_brace"] += close - open_pos
    return close


yields = collections.Counter()


def iter_entries(data, start, end):
    k = _seen(data)
    calls[k]["iter_entries"] += 1
    walked[k]["iter_entries"] += end - start
    for block in _entries(data, start, end):        # counted, so a profiler's count of resumptions can be checked
        yields["iter_entries"] += 1
        yield block


gs.match_brace, gs.iter_entries = match_brace, iter_entries
# modules that took the names at import time see the wrappers only if they look them up through the module; count
# the ones that copied them, so the control can say what is missed
copied = sorted(m.__name__ for m in list(sys.modules.values())
                if m is not None and getattr(m, "__name__", "").startswith("ck3_save_migrator")
                and (getattr(m, "match_brace", None) is _match or getattr(m, "iter_entries", None) is _entries))

from ck3_save_migrator.cli import main  # noqa: E402

rc = main(sys.argv[1:])
copied += sorted(m.__name__ for m in list(sys.modules.values())
                 if m is not None and getattr(m, "__name__", "").startswith("ck3_save_migrator")
                 and (getattr(m, "match_brace", None) is _match or getattr(m, "iter_entries", None) is _entries))
tot_calls = collections.Counter()
for c in calls.values():
    tot_calls.update(c)
tot_walked = sum(sum(w.values()) for w in walked.values())
print(f"\n[trace] calls: {dict(tot_calls)}; entries yielded by iter_entries: {yields['iter_entries']:,}; "
      f"objects: {len(size)}; bytes walked {tot_walked:,}", flush=True)
print(f"[trace] modules holding their own copy of a wrapped function (calls through them are not counted): "
      f"{sorted(set(copied)) or 'none'}")
rows = sorted(((sum(walked[k].values()) / size[k], k) for k in size if size[k]), reverse=True)
heavy = sum(sum(walked[k].values()) for times, k in rows if times >= 5)
print(f"[trace] bytes walked on objects walked 5 times or more: {heavy:,} of {tot_walked:,} "
      f"({100 * heavy / max(tot_walked, 1):.1f}%)")
print("[trace] per object, most walked first: times walked = bytes walked / its size")
for times, k in rows[:25]:
    c, w = calls[k], walked[k]
    print(f"[trace]   {size[k]:>13,} bytes  walked {times:8.1f} times  match_brace {c['match_brace']:>8,} "
          f"({w['match_brace']:>15,} B)  iter_entries {c['iter_entries']:>9,} ({w['iter_entries']:>15,} B)")
sys.exit(rc)
