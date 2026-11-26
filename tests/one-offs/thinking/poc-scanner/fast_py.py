"""Arm P of the scanner proof of concept: gamestate.match_brace and iter_entries with fewer Python-level steps, no
new dependency. Same arguments, same results; the gamestate functions stay the reference.

Today's match_brace makes one regex match object per brace or quoted string and compares its text in Python. Here
one regular expression matches a whole balanced block up to DEPTH levels deep (balanced_regex.py), so the walk runs
inside the regex engine; a block deeper than that, or one that never closes, is answered by the reference walk.

iter_entries walks a body child by child: it finds each child's "{" (skipping quoted strings at depth 0) and jumps
to that child's close with the same match, instead of visiting every brace inside the child in Python.

A first version counted braces a chunk at a time with bytes.count; it was no faster (a shallow block can close
inside any chunk, so totals cannot rule it out) and was replaced, 2026-11-25. Equality with the reference is checked
call by call by replay.py; nothing here is trusted on its own.
"""
from __future__ import annotations

import re

from ck3_save_migrator import gamestate as gs

from balanced_regex import BAL

_TOKEN = re.compile(rb'[{}]|"(?:[^"\\]|\\.)*"')            # the reference's own token: a brace or a whole string
_OPEN_OR_QUOTE = re.compile(rb'[{"}]')


def match_brace(data: bytes, open_pos: int, limit: int | None = None) -> int:
    if data[open_pos:open_pos + 1] != b"{":
        raise gs.GamestateError(f"no '{{' at offset {open_pos}")
    m = BAL.match(data, open_pos, len(data) if limit is None else limit)
    if m is not None:
        return m.end() - 1
    return gs.match_brace(data, open_pos, limit)              # deeper than DEPTH, or no close: the reference decides


def iter_entries(data: bytes, start: int, end: int):
    pos = start
    while True:
        m = _OPEN_OR_QUOTE.search(data, pos, end)
        if m is None:
            return
        p = m.start()
        c = data[p]
        if c == 0x22:                                         # a quoted string at depth 0: skip it whole
            s = _TOKEN.match(data, p, end)
            pos = s.end() if s else p + 1
            continue
        if c == 0x7D:
            raise gs.GamestateError(f"unbalanced '}}' at offset {p}")
        b = BAL.match(data, p, end)
        if b is not None:
            close = b.end() - 1
        else:
            try:
                close = gs.match_brace(data, p, end)
            except gs.GamestateError:
                raise gs.GamestateError(f"unclosed '{{' at offset {p}") from None
        key, key_start = gs._key_before(data, p, start)
        yield gs.Block(key, key_start, p, close)
        pos = close + 1
