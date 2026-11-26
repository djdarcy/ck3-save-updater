"""Arm P2: match_brace as one regular expression that matches balanced braces up to a fixed depth, so the whole walk
runs inside the regex engine (C) instead of a Python loop per brace. Deeper than the depth, or unbalanced: the
reference walk answers. Python 3.11+ (possessive quantifiers, which keep the engine from backtracking).

    python tests/one-offs/thinking/poc-scanner/balanced_regex.py <save>     # times it against the reference on the
                                                                            # save's largest top-level sections
"""
from __future__ import annotations

import importlib.util
import re
import sys
import time
from pathlib import Path

# the package already on the path (an export, by PYTHONPATH) wins; the checkout only when none is
if importlib.util.find_spec("ck3_save_migrator") is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from ck3_save_migrator import gamestate as gs  # noqa: E402

DEPTH = 12
_STR = rb'"(?:[^"\\]|\\.)*+"'


def _pattern(depth: int) -> bytes:
    pat = rb"\{(?:[^{}\"]++|" + _STR + rb")*+\}"
    for _ in range(depth - 1):
        pat = rb"\{(?:[^{}\"]++|" + _STR + rb"|" + pat + rb")*+\}"
    return pat


BAL = re.compile(_pattern(DEPTH))


def match_brace(data: bytes, open_pos: int, limit: int | None = None) -> int:
    m = BAL.match(data, open_pos, len(data) if limit is None else limit)
    if m is not None:
        return m.end() - 1
    return gs.match_brace(data, open_pos, limit)          # deeper than DEPTH, or no close: the reference decides


def main(path: str) -> int:
    from ck3_save_migrator.savefile import read_save
    g = read_save(path).gamestate
    idx = gs._top_index(g)
    blocks = sorted(((b.close - b.open, k, b) for k, bl in idx.items() for b in bl), key=lambda r: -r[0])[:8]
    for size, k, b in blocks:
        t = time.perf_counter()
        want = gs.match_brace(g, b.open)
        t1 = time.perf_counter()
        m = BAL.match(g, b.open)
        t2 = time.perf_counter()
        got = m.end() - 1 if m else None
        print(f"{k.decode():30} {size / 1e6:7.1f} MB  reference {t1 - t:6.2f} s  regex {t2 - t1:6.2f} s  "
              f"{'same' if got == want else ('too deep: falls back' if got is None else 'DIFFERENT')}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
