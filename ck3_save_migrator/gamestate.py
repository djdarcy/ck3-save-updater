"""Locate, iterate and edit a CK3 gamestate as raw bytes -- no full parse, no copies of 222 MB.

The gamestate is Paradox "Clausewitz" text: ``key=value``, ``key={ ... }``, anonymous
``{ ... }`` list items, quoted strings with backslash escapes. This module works on
byte offsets into that text:

* ``find_section`` / ``find_sections`` -- top-level ``key={`` blocks. Measured on the
  1.8.1 and 1.20 saves: every non-numeric key at column 0 is top-level, and a
  top-level key may repeat (``triggered_event`` appears 2,123-12,293 times), so
  the plural form exists.
* ``find_child`` -- a named block at depth 0 of another block's body (the guard that
  keeps a ``faiths={ 0 }`` id list inside ``religions`` from being mistaken for the
  ``faiths`` database).
* ``iter_entries`` -- the direct child blocks of a body, keyed (``123={``) or
  anonymous (``{``), lazily: a 125 MB ``living`` section streams.
* ``iter_children`` -- every direct child of a (small) body, scalars included, with
  exact key and value spans; the basis of the edits.
* ``EditPass`` -- delete a key and its value (line-aware), rename a key token, insert
  bytes at a block's start or end. Edits are collected with the rule that made
  them and applied in one splice; everything outside them stays byte-identical.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator

# braces and whole quoted strings (escapes honoured); everything else is skipped in C
_BRACE_OR_STRING = re.compile(rb'[{}]|"(?:[^"\\]|\\.)*"')
# full tokens: quoted string, a structural char, or a bare word
_TOKEN = re.compile(rb'"(?:[^"\\]|\\.)*"|[{}=]|[^\s{}="]+')
# bare words that prefix a block value: color=rgb { 1 2 3 }
_VALUE_PREFIXES = {b"rgb", b"hsv", b"hsv360", b"LIST"}
_WS = b" \t\r\n"
# what may stand before a title's `key=` on its line: 1.21 writes `type=title_type_x\tkey=c_y` on ONE line, where 1.20
# wrote `key=` alone. Every title-key pattern puts this between its indentation and `key=`, so it reads both layouts.
# Missing it, the transplant read 19 of a 1.21 reference's 20,499 keys and copied the whole title database (S10,
# 2026-11-18: 12,086 keys held twice in the chain save).
TITLE_KEY_PREFIX = rb"(?:type=[^\s=]*\t)?"


class GamestateError(ValueError):
    """The bytes do not have the structure an operation expected."""


@dataclass(frozen=True)
class Block:
    """A ``key={...}`` or anonymous ``{...}`` block. Offsets index the gamestate bytes."""
    key: bytes | None   # None for an anonymous list item
    start: int          # start of the key token, or of "{" when anonymous
    open: int           # index of "{"
    close: int          # index of the matching "}"

    @property
    def end(self) -> int:
        return self.close + 1

    @property
    def body(self) -> tuple[int, int]:
        return self.open + 1, self.close


@dataclass(frozen=True)
class Child:
    """A direct child of a body: ``key=value``, ``key={...}``, ``{...}``, or a bare list value."""
    key: bytes | None   # None for an anonymous block or a bare value; b"" for "=value"
    key_start: int      # start of the key token (or of the value when key is None)
    key_end: int
    value_start: int
    value_end: int      # exclusive
    block: Block | None  # set when the value is (or ends in) a {...} block

    @property
    def start(self) -> int:
        return self.key_start

    @property
    def end(self) -> int:
        return self.value_end


# --------------------------------------------------------------------------- #
# scanning
# --------------------------------------------------------------------------- #
# Two ways to find where a block closes, with the same results:
#
# * the pattern (``_match_brace_pattern``, ``_iter_entries_pattern``), which the public names use: one regular
#   expression that matches a whole balanced block up to BALANCED_DEPTH levels deep, so the walk runs inside the
#   regex engine. Its possessive quantifiers (Python 3.11) keep the engine from backtracking.
# * the walk (``_match_brace_walk``, ``_iter_entries_walk``): one regex match per brace or quoted string, the depth
#   counted in Python. It answers what the pattern cannot match to a close: a block deeper than BALANCED_DEPTH, an
#   unclosed one, a quote that never closes. It is the pattern's fallback, and the reference the tests hold it to.
#
# Measured 2026-11-25 on the 1.20-path update: 208,041 calls replayed through both, every result the same; the update
# 286 s with the walk, 182 s with the pattern (tests/one-offs/thinking/poc-scanner/, the design note of 2026-11-25
# 03:31 and its addenda). Until the package required Python 3.11 the walk was also what 3.10 ran.
# tests/test_gamestate_scanners.py runs both on the same inputs.
BALANCED_DEPTH = 12
_STRING_POSSESSIVE = rb'"(?:[^"\\]|\\.)*+"'
_OPEN_OR_QUOTE = re.compile(rb'[{"}]')


def _balanced_pattern(depth: int) -> bytes:
    pat = rb"\{(?:[^{}\"]++|" + _STRING_POSSESSIVE + rb")*+\}"
    for _ in range(depth - 1):
        pat = rb"\{(?:[^{}\"]++|" + _STRING_POSSESSIVE + rb"|" + pat + rb")*+\}"
    return pat


_BALANCED = re.compile(_balanced_pattern(BALANCED_DEPTH))


def _match_brace_walk(data: bytes, open_pos: int, limit: int | None = None) -> int:
    """Index of the "}" matching the "{" at ``open_pos``, skipping quoted strings: the walk."""
    if data[open_pos:open_pos + 1] != b"{":
        raise GamestateError(f"no '{{' at offset {open_pos}")
    depth = 0
    end = len(data) if limit is None else limit
    for m in _BRACE_OR_STRING.finditer(data, open_pos, end):
        t = m.group()
        if t == b"{":
            depth += 1
        elif t == b"}":
            depth -= 1
            if depth == 0:
                return m.start()
    raise GamestateError(f"unbalanced '{{' at offset {open_pos}")


def _match_brace_pattern(data: bytes, open_pos: int, limit: int | None = None) -> int:
    """The same as the walk, by the balanced-block pattern; the walk answers what the pattern cannot match."""
    if data[open_pos:open_pos + 1] != b"{":
        raise GamestateError(f"no '{{' at offset {open_pos}")
    m = _BALANCED.match(data, open_pos, len(data) if limit is None else limit)
    if m is not None:
        return m.end() - 1
    return _match_brace_walk(data, open_pos, limit)


def _key_before(data: bytes, open_pos: int, floor: int) -> tuple[bytes | None, int]:
    """The key of a block whose "{" is at ``open_pos``: (key, key_start) or (None, open_pos)."""
    i = open_pos - 1
    while i >= floor and data[i] in _WS:
        i -= 1
    if i < floor or data[i] != 0x3D:  # "="
        return None, open_pos
    i -= 1
    while i >= floor and data[i] in b" \t":
        i -= 1
    end = i + 1
    while i >= floor and data[i] not in _WS and data[i] not in b"{}=":
        i -= 1
    return data[i + 1:end], i + 1


def _iter_entries_walk(data: bytes, start: int, end: int) -> Iterator[Block]:
    """Yield the direct child blocks of the body ``data[start:end]``, lazily: the walk.

    Keyed (``id={``) and anonymous (``{``) blocks both; scalar children are skipped.
    Copes with the game's ``}\\n {`` list layout and with braces inside strings.
    """
    depth = 0
    open_pos = -1
    for m in _BRACE_OR_STRING.finditer(data, start, end):
        t = m.group()
        if t == b"{":
            if depth == 0:
                open_pos = m.start()
            depth += 1
        elif t == b"}":
            depth -= 1
            if depth == 0:
                key, key_start = _key_before(data, open_pos, start)
                yield Block(key, key_start, open_pos, m.start())
            elif depth < 0:
                raise GamestateError(f"unbalanced '}}' at offset {m.start()}")
    if depth != 0:
        raise GamestateError(f"unclosed '{{' at offset {open_pos}")


def _iter_entries_pattern(data: bytes, start: int, end: int) -> Iterator[Block]:
    """The same as the walk, child by child: each child's "{" is found (a quoted string at depth 0 skipped whole) and
    its close matched by the balanced-block pattern, so the braces inside a child are not visited in Python."""
    pos = start
    while True:
        m = _OPEN_OR_QUOTE.search(data, pos, end)
        if m is None:
            return
        p = m.start()
        c = data[p]
        if c == 0x22:                                   # a quoted string at depth 0: skipped whole, as the walk does
            s = _BRACE_OR_STRING.match(data, p, end)
            pos = s.end() if s is not None else p + 1
            continue
        if c == 0x7D:
            raise GamestateError(f"unbalanced '}}' at offset {p}")
        b = _BALANCED.match(data, p, end)
        if b is not None:
            close = b.end() - 1
        else:
            try:
                close = _match_brace_walk(data, p, end)
            except GamestateError:
                raise GamestateError(f"unclosed '{{' at offset {p}") from None
        key, key_start = _key_before(data, p, start)
        yield Block(key, key_start, p, close)
        pos = close + 1


# the two public names: the pattern, whose fallback is the walk (see above)
match_brace, iter_entries = _match_brace_pattern, _iter_entries_pattern


_TOP_INDEX: list[tuple[bytes, dict[bytes, list[Block]] | None]] = []   # the last few gamestates' sections


def _top_index(data: bytes) -> dict[bytes, list[Block]] | None:
    """key -> top-level blocks, from one walk that jumps from each section's end to the next (a 220 MB gamestate
    was being rescanned once per lookup: 174 lookups, 148 of a transplant's 217 seconds). None when a section
    does not close (the caller then scans the old way). Cached for the last 4 gamestates, by identity."""
    for d, idx in _TOP_INDEX:
        if d is data:
            return idx
    idx: dict[bytes, list[Block]] | None = {}
    pos = 0
    while (m := _TOP_KEY.search(data, pos)) is not None:
        op = m.end() - 1
        try:
            close = match_brace(data, op)
        except GamestateError:
            idx = None
            break
        idx.setdefault(m.group(1), []).append(Block(m.group(1), m.start(), op, close))
        pos = close + 1
    _TOP_INDEX.insert(0, (data, idx))
    del _TOP_INDEX[4:]
    return idx


def _well_nested(text: bytes) -> bool:
    """Braces outside quoted strings close only what the text itself opened, and all are closed: removing or
    inserting such a text inside a block cannot move where that block (or any block around it) closes."""
    depth = 0
    for m in _BRACE_OR_STRING.finditer(text):
        tok = m.group()
        if tok == b"{":
            depth += 1
        elif tok == b"}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _shifted_top_index(idx: dict[bytes, list[Block]], edits: list["Edit"], old: bytes
                       ) -> dict[bytes, list[Block]] | None:
    """``idx`` (the top-level index of ``old``) carried through ``edits`` (in file order), or None when it cannot
    be: an edit outside a section's interior, or removed or inserted text that is not well nested. Each section's
    offsets move by the length changes of the edits that end at or before them (an insert just before a section's
    closing brace moves that brace). Measured 2026-11-07 (poc_top_index_shift.py): 23 of the v12 recipe's 26 edit
    passes, equal to a rebuild on all 23; under 0.2 s each against ~6 s for a rebuild."""
    import bisect
    blocks = sorted((b for bs in idx.values() for b in bs), key=lambda b: b.start)
    opens = [b.open for b in blocks]
    for e in edits:
        i = bisect.bisect_left(opens, e.start) - 1           # the last section that opens before the edit
        if i < 0 or not (blocks[i].open < e.start and e.end <= blocks[i].close):
            return None
        if not (_well_nested(old[e.start:e.end]) and _well_nested(e.replacement)):
            return None
    ends = [e.end for e in edits]
    delta = [0]
    for e in edits:
        delta.append(delta[-1] + len(e.replacement) - (e.end - e.start))

    def moved(p: int) -> int:
        return p + delta[bisect.bisect_right(ends, p)]      # every edit that ends at or before p
    return {k: [Block(b.key, moved(b.start), moved(b.open), moved(b.close)) for b in bs] for k, bs in idx.items()}


def _carry_top_index(old: bytes, new: bytes, edits: list["Edit"]) -> None:
    """After an edit pass: when ``old``'s top-level index is cached, cache ``new``'s by shifting it, instead of
    walking the new gamestate again (each walk ~6 s on a 220 MB save, ~30 per update; U16, 2026-10-25, and the
    count of 2026-11-07). Nothing is built here: an index not yet cached stays lazy. CK3UPDATE_CHECK_INDEX=1
    re-walks after every shift and raises on any difference."""
    if new is old:                                           # an empty pass can return the same object
        return
    idx = next((i for d, i in _TOP_INDEX if d is old), None)
    if idx is None:
        return
    shifted = _shifted_top_index(idx, edits, old)
    if shifted is None:
        return
    import os
    if os.environ.get("CK3UPDATE_CHECK_INDEX") == "1":
        walked = _top_index(new)                             # new is not cached yet: this is a real walk
        if walked != shifted:
            raise GamestateError("the shifted top-level index differs from a fresh walk")
        return
    _TOP_INDEX.insert(0, (new, shifted))
    del _TOP_INDEX[4:]


def splice(data: bytes, start: int, end: int, replacement: bytes) -> bytes:
    """``data[:start] + replacement + data[end:]``, with the top-level index carried to the result when ``data``'s
    is cached and the splice is inside a section (2026-11-25: carry_1_21._append built its result by slicing, so the
    next lookup walked the 244 MB gamestate again). A splice the shift cannot follow leaves the index lazy."""
    out = data[:start] + replacement + data[end:]
    _carry_top_index(data, out, [Edit(start, end, replacement, "splice")])
    return out


def find_sections(data: bytes, key: str | bytes) -> Iterator[Block]:
    """Every top-level ``key={`` block, in file order (top-level keys may repeat)."""
    k = key.encode() if isinstance(key, str) else key
    idx = _top_index(data)
    if idx is not None:
        yield from idx.get(k, [])
        return
    for m in re.finditer(rb"(?m)^" + re.escape(k) + rb"[ \t]*=[ \t]*\{", data):
        open_pos = m.end() - 1
        yield Block(k, m.start(), open_pos, match_brace(data, open_pos))


def find_section(data: bytes, key: str | bytes) -> Block:
    """The first top-level ``key={`` block; GamestateError if absent."""
    for b in find_sections(data, key):
        return b
    raise GamestateError(f"top-level section {key!r} not found")


def find_child(data: bytes, parent: Block, key: str | bytes) -> Block:
    """The first block named ``key`` at depth 0 of ``parent``'s body; GamestateError if absent."""
    k = key.encode() if isinstance(key, str) else key
    for b in iter_entries(data, *parent.body):
        if b.key == k:
            return b
    raise GamestateError(f"child block {k!r} not found at depth 0 of {parent.key!r}")


def locate(data: bytes, path: str) -> Block:
    """``"landed_titles/landed_titles"`` -> the inner block; the first component is top-level."""
    parts = path.split("/")
    block = find_section(data, parts[0])
    for p in parts[1:]:
        block = find_child(data, block, p)
    return block


def iter_children(data: bytes, start: int, end: int) -> Iterator[Child]:
    """Yield every direct child of the body ``data[start:end]`` with exact spans.

    Tokenises the whole body, so use it on entry-sized bodies (a character, a
    title), not on a 125 MB section -- ``iter_entries`` is the streaming form.
    """
    toks = [(m.start(), m.end(), m.group()) for m in _TOKEN.finditer(data, start, end)]
    n = len(toks)
    i = 0

    def skip_block(j: int) -> int:
        """toks[j] is "{": index of its matching "}" token."""
        depth = 0
        while j < n:
            t = toks[j][2]
            if t == b"{":
                depth += 1
            elif t == b"}":
                depth -= 1
                if depth == 0:
                    return j
            j += 1
        raise GamestateError(f"unclosed '{{' at offset {toks[-1][0] if toks else start}")

    while i < n:
        s, e, t = toks[i]
        if t == b"}":
            raise GamestateError(f"unbalanced '}}' at offset {s}")
        if t == b"{":                                   # anonymous block
            j = skip_block(i)
            blk = Block(None, s, s, toks[j][0])
            yield Child(None, s, s, s, toks[j][1], blk)
            i = j + 1
            continue
        if t == b"=":                                   # "=value" with an empty key
            key, ks, ke, vi = b"", s, s, i + 1
        elif i + 1 < n and toks[i + 1][2] == b"=":
            key, ks, ke, vi = t, s, e, i + 2
        else:                                           # bare list value
            yield Child(None, s, s, s, e, None)
            i += 1
            continue
        if vi >= n:
            raise GamestateError(f"key {key!r} at offset {ks} has no value")
        vs, ve, vt = toks[vi]
        if vt == b"{":
            j = skip_block(vi)
            yield Child(key, ks, ke, vs, toks[j][1], Block(key, ks, vs, toks[j][0]))
            i = j + 1
        elif vt in _VALUE_PREFIXES and vi + 1 < n and toks[vi + 1][2] == b"{":
            j = skip_block(vi + 1)
            yield Child(key, ks, ke, vs, toks[j][1], Block(key, ks, toks[vi + 1][0], toks[j][0]))
            i = j + 1
        else:
            yield Child(key, ks, ke, vs, ve, None)
            i = vi + 1


_TOP_KEY = re.compile(rb"(?m)^([A-Za-z_][\w.]*)[ \t]*=[ \t]*\{")


_SMALL_BLOCK = 256 * 1024   # bodies up to this size are tokenised; larger ones are streamed


def child_at(data: bytes, positions: list[int]) -> dict[int, tuple[Block, Child]]:
    """For each offset that is the start of a child (``key=``, ``=value``...), its (parent block, child).

    Resolves all offsets in grouped passes: each block is scanned once for every
    offset inside it -- tokenised with ``iter_children`` when its body is small,
    streamed with ``iter_entries`` when large, the offsets handed down to the child
    block that contains them. Work is proportional to the bytes scanned, not to
    bytes x offsets (the first version re-tokenised a 6 MB ``artifacts`` entry once
    per offset and ran for hours on the 1.8.1 save). Offsets that are not a child
    start (inside a string, mid value) are absent from the result; so are scalar
    children at depth 0 of a block larger than 256 KB, which a stream cannot see.
    """
    wanted = sorted(set(positions))
    if not wanted:
        return {}
    out: dict[int, tuple[Block, Child]] = {}

    def resolve(block: Block, poss: list[int]) -> None:
        if block.close - block.open <= _SMALL_BLOCK:
            i = 0
            for c in iter_children(data, *block.body):
                while i < len(poss) and poss[i] < c.start:
                    i += 1                                   # between children: not a child start
                if i >= len(poss):
                    return
                inner = []
                while i < len(poss) and poss[i] < c.end:
                    p = poss[i]
                    if p == c.key_start:
                        out[p] = (block, c)
                    elif c.block is not None and c.block.open < p < c.block.close:
                        inner.append(p)
                    i += 1
                if inner:
                    resolve(c.block, inner)
            return
        i = 0
        for e in iter_entries(data, *block.body):
            while i < len(poss) and poss[i] < e.start:
                i += 1                                       # depth-0 scalar of a large block: not seen
            if i >= len(poss):
                return
            inner = []
            while i < len(poss) and poss[i] < e.end:
                p = poss[i]
                if p == e.start and e.key is not None:       # the entry's own key
                    out[p] = (block, Child(e.key, e.start, e.start + len(e.key), e.open, e.end, e))
                elif e.open < p < e.close:
                    inner.append(p)
                i += 1
            if inner:
                resolve(e, inner)

    tops = [(m.group(1), m.start(), m.end() - 1) for m in _TOP_KEY.finditer(data)]
    j = 0
    by_section: dict[int, list[int]] = {}
    for pos in wanted:
        while j + 1 < len(tops) and tops[j + 1][1] <= pos:
            j += 1
        if tops and tops[j][1] <= pos:
            by_section.setdefault(j, []).append(pos)
    for idx, poss in by_section.items():
        key, key_start, open_pos = tops[idx]
        section = Block(key, key_start, open_pos, match_brace(data, open_pos))
        inside = [p for p in poss if section.open < p < section.close]
        if inside:
            resolve(section, inside)
    return out


def parent_cycles(parent: dict) -> list[list]:
    """Every cycle of a parent map (each node has at most one parent), a self-parent included. A walk up such a
    chain ends only at a node with no parent; on a cycle it never ends (the 8 November 987 freeze, 2026-10-27)."""
    state, found = {}, []
    for start in parent:
        if start in state:
            continue
        path, pos, n = [], {}, start
        while n in parent and n not in state:
            state[n] = 1
            pos[n] = len(path)
            path.append(n)
            n = parent[n]
        if n in pos:
            found.append(path[pos[n]:])
        for p in path:
            state[p] = 2
    return found


def find_keys(data: bytes, parent: Block, key: str | bytes) -> list[Child]:
    """Children of ``parent`` named ``key`` at depth 0 (repeats included, e.g. spouse=)."""
    k = key.encode() if isinstance(key, str) else key
    return [c for c in iter_children(data, *parent.body) if c.key == k]


# --------------------------------------------------------------------------- #
# edits
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Edit:
    start: int
    end: int
    replacement: bytes
    rule: str
    note: str = ""


@dataclass
class RuleCount:
    matched: int = 0    # entries the rule looked at and found applicable
    edited: int = 0     # edits the rule produced


def removal_span(data: bytes, start: int, end: int) -> tuple[int, int]:
    """Widen ``[start, end)`` so deleting it leaves tidy text.

    Alone on its line: take the whole line, newline included. First on a line with
    more after it: take the trailing spaces/tabs too. After other content: take the
    leading spaces/tabs instead.
    """
    line_start = data.rfind(b"\n", 0, start) + 1
    nl = data.find(b"\n", end)
    line_end = len(data) if nl < 0 else nl
    before_blank = data[line_start:start].strip(b" \t") == b""
    after_blank = data[end:line_end].strip(b" \t\r") == b""
    if before_blank and after_blank:
        return line_start, (line_end + 1 if nl >= 0 else line_end)
    if before_blank:
        j = end
        while j < line_end and data[j] in b" \t":
            j += 1
        return start, j
    i = start
    while i > line_start and data[i - 1] in b" \t":
        i -= 1
    return i, end


@dataclass
class EditPass:
    """Edits collected from one pass of rules, applied together in one splice."""
    edits: list[Edit] = field(default_factory=list)
    counts: dict[str, RuleCount] = field(default_factory=dict)

    def count(self, rule: str) -> RuleCount:
        return self.counts.setdefault(rule, RuleCount())

    def add(self, edit: Edit) -> None:
        self.edits.append(edit)
        self.count(edit.rule).edited += 1

    # -- the three primitives ------------------------------------------------
    def delete_key(self, data: bytes, parent: Block, key: str | bytes, rule: str, note: str = "") -> int:
        """Delete every depth-0 ``key=value`` / ``key={...}`` in ``parent``, line-aware. Returns the count."""
        hits = find_keys(data, parent, key)
        for c in hits:
            s, e = removal_span(data, c.start, c.end)
            self.add(Edit(s, e, b"", rule, note))
        return len(hits)

    def delete_block(self, data: bytes, block: Block, rule: str, note: str = "") -> None:
        """Delete a whole block (an entry from ``iter_entries``), line-aware."""
        s, e = removal_span(data, block.start, block.end)
        self.add(Edit(s, e, b"", rule, note))

    def rename_key(self, data: bytes, parent: Block, old: str | bytes, new: str | bytes, rule: str,
                   note: str = "") -> int:
        """Rename the key token of every depth-0 ``old=`` in ``parent``. Returns the count."""
        n = new.encode() if isinstance(new, str) else new
        hits = find_keys(data, parent, old)
        for c in hits:
            self.add(Edit(c.key_start, c.key_end, n, rule, note))
        return len(hits)

    def insert(self, block: Block, position: str, payload: bytes, rule: str, note: str = "") -> None:
        """Insert ``payload`` just inside ``block``: ``position`` is "start" (after "{") or "end" (before "}")."""
        if position == "start":
            at = block.open + 1
        elif position == "end":
            at = block.close
        else:
            raise ValueError(f"position must be 'start' or 'end', not {position!r}")
        self.add(Edit(at, at, payload, rule, note))

    # -- application ----------------------------------------------------------
    def ordered(self) -> list[Edit]:
        """Edits in file order (stable for inserts at one offset); GamestateError on overlap."""
        eds = sorted(self.edits, key=lambda e: (e.start, e.end))
        prev = None
        for e in eds:
            if e.end < e.start:
                raise GamestateError(f"edit with end before start: {e}")
            if prev is not None and e.start < prev.end:
                raise GamestateError(f"overlapping edits: {prev.rule} {prev.start}:{prev.end} and "
                                     f"{e.rule} {e.start}:{e.end}")
            prev = e
        return eds

    def apply(self, data: bytes) -> bytes:
        """Return ``data`` with every edit applied in one pass; untouched bytes are copied unchanged. The top-level
        index is carried to the result when ``data``'s is cached (2026-11-25: apply's results were walked again on
        their first lookup, 6 of an update's 16 index builds, about 7 s each on a 244 MB gamestate)."""
        pieces = []
        pos = 0
        ordered = self.ordered()
        for e in ordered:
            if e.end > len(data):
                raise GamestateError(f"edit {e.start}:{e.end} beyond the data ({len(data)} bytes)")
            pieces.append(data[pos:e.start])
            pieces.append(e.replacement)
            pos = e.end
        pieces.append(data[pos:])
        out = b"".join(pieces)
        _carry_top_index(data, out, ordered)
        return out

    def apply_to(self, save) -> None:
        """Apply to a ``savefile.CK3Save``'s gamestate and log the edits on it.

        The plaintext meta block is re-derived from the gamestate when the save is
        written, so edits inside ``meta_data`` update both copies.
        """
        from .savefile import Edit as SaveEdit
        ordered = self.ordered()
        save.set_gamestate(self.apply(save.gamestate))          # apply carries the top-level index itself
        save.edits.extend(SaveEdit(e.start, e.end, len(e.replacement)) for e in ordered)
