"""gamestate's two ways of finding where a block closes, the walk and the balanced-block pattern, give the same results
(the scanner unit, 2026-11-25). The public names use the pattern; the walk is its fallback and the reference.

Every test runs both on the same inputs and compares each result: a close position, a list of blocks, or the kind and
place of the error. The cases the pattern hands back to the walk are here on purpose: deeper
than BALANCED_DEPTH, unclosed, a quote that never closes, a quote holding a brace. A seeded generator adds save-shaped
text the hand-written cases did not think of.
"""
from __future__ import annotations

import random

import pytest

from ck3_save_migrator import gamestate as gs


def outcome(fn, *args):
    try:
        r = fn(*args)
        return [(b.key, b.start, b.open, b.close) for b in r] if not isinstance(r, int) else r
    except gs.GamestateError as exc:
        return ("error", str(exc))


def same_everywhere(text: bytes) -> list:
    """Every difference between the two, over every "{" (match_brace) and the whole text and each block's body
    (iter_entries)."""
    diffs = []
    for i, c in enumerate(text):
        if c == 0x7B:
            for limit in (None, len(text) - 1):
                a = outcome(gs._match_brace_walk, text, i, limit)
                b = outcome(gs._match_brace_pattern, text, i, limit)
                if a != b:
                    diffs.append(("match_brace", i, limit, a, b))
            close = outcome(gs._match_brace_walk, text, i)
            if isinstance(close, int):
                a = outcome(gs._iter_entries_walk, text, i + 1, close)
                b = outcome(gs._iter_entries_pattern, text, i + 1, close)
                if a != b:
                    diffs.append(("iter_entries", i + 1, close, a, b))
    a = outcome(gs._iter_entries_walk, text, 0, len(text))
    b = outcome(gs._iter_entries_pattern, text, 0, len(text))
    if a != b:
        diffs.append(("iter_entries", 0, len(text), a, b))
    return diffs


HANDWRITTEN = {
    "nested keyed and anonymous": b"a={ b={ c=1 } { 1 2 } d={ } }\nz=2\n",
    "the game's list layout": b"l={\n\t{ x=1 }\n {\n\t\ty=2\n\t}\n}\n",
    "a quote holding braces": b'x={\n\tname="a { b } c"\n\tv={ 1 }\n}\n',
    "a quote holding a close brace only": b'x={ n="}" m={ } }\n',
    "an escaped quote in a string": b'x={ n="a\\"{" m={ 1 } }\n',
    "a backslash at a string's end": b'x={ n="a\\\\" m={ 2 } }\n',
    "a quoted string at depth 0": b'"{ not a block }" k={ v=1 }\n',
    "a quote that never closes": b'x={ n="abc m={ 1 } }\n',
    "unclosed": b"u={ a={ b=1 }\n",
    "an extra close": b"o={ a=1 } } p={ }\n",
    "value prefixes": b"c={ color=rgb { 1 2 3 } hsv { 0.1 0.2 } }\n",
    f"deeper than {gs.BALANCED_DEPTH} levels": b"d=" + b"{ " * (gs.BALANCED_DEPTH + 8) + b"x"
                                               + b" }" * (gs.BALANCED_DEPTH + 8) + b"\n",
    f"exactly {gs.BALANCED_DEPTH} levels": b"d=" + b"{ " * gs.BALANCED_DEPTH + b"x" + b" }" * gs.BALANCED_DEPTH + b"\n",
    "empty blocks and bodies": b"e={}\nf={ }\ng={\n}\n",
    "entries at column 0 and indented in one home": b"h={\n\tc_a={ d=1 }\nc_b={\n\td=2\n}\n\t\tc_c={ d=3 }\n}\n",
}


@pytest.mark.parametrize("name", sorted(HANDWRITTEN))
def test_the_two_agree_on_the_handwritten_cases(name):
    assert same_everywhere(HANDWRITTEN[name]) == []


def save_shaped(rng: random.Random, depth: int = 0) -> bytes:
    """A random body: keyed blocks (numbers and words), anonymous list items, scalars, quoted strings with braces and
    escapes, at varied indentation. Kept small (every "{" of every text is checked, so the cost grows with the square
    of the size); nesting past BALANCED_DEPTH is the handwritten cases' job."""
    parts = []
    for _ in range(rng.randint(0, 4)):
        k = rng.random()
        ind = b"\t" * rng.choice((0, depth, depth + 1))
        if k < 0.35 and depth < 6:
            key = rng.choice((str(rng.randint(0, 99999)).encode(), b"c_" + bytes(rng.choices(b"abcdefg", k=4))))
            parts.append(ind + key + b"={" + save_shaped(rng, depth + 1) + b"}\n")
        elif k < 0.45 and depth < 6:
            parts.append(ind + b"{ " + save_shaped(rng, depth + 1) + b" }\n")
        elif k < 0.65:
            s = bytes(rng.choices(b'ab {}x\\"', k=rng.randint(0, 8))).replace(b'\\"', b"q").replace(b'"', b"")
            parts.append(ind + b'name="' + s.replace(b"\\", b"\\\\") + b'"\n')
        else:
            parts.append(ind + b"v=" + str(rng.randint(0, 9)).encode() + b"\n")
    return b"\n" + b"".join(parts)


def test_the_two_agree_on_seeded_save_shaped_text():
    rng = random.Random(20261125)
    diffs = []
    for n in range(3000):
        text = b"top={" + save_shaped(rng) + b"}\n"
        r = rng.random()
        if r < 0.1:
            text = text[:-2]                              # unclosed
        elif r < 0.15:
            text = text.replace(b"}", b"}}", 1)           # an extra close
        elif r < 0.2:
            text = text.replace(b'"', b"", 1)             # a quote that never closes
        diffs += [(n,) + d for d in same_everywhere(text)]
    assert diffs == [], diffs[:3]


def test_the_public_names_are_the_pattern():
    assert gs.match_brace is gs._match_brace_pattern and gs.iter_entries is gs._iter_entries_pattern
