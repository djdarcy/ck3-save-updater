"""The game's named values as numbers: ``common/script_values`` resolved.

Building files name their numbers (``cost_gold = cheap_building_tier_2_cost``, ``monthly_income =
poor_building_tax_tier_2``), and the names lead through @variables and inline arithmetic to a number:

    cheap_building_tier_2_cost = @[cheap_cost_tier_2]
    @cheap_cost_tier_2 = @[cheap_cost_tier_1 + cheap_cost_scale_addition_per_tier]

A value here is a number, an @variable, or ``@[arithmetic]`` over @variables and numbers. Names are substituted
recursively, by exact key ("@x" is the variable, "x" the named value; the two often share a name), a bare name inside
``@[...]`` meaning the @variable when one exists; the arithmetic is evaluated only once the text holds nothing but digits,
operators and brackets. A value written as a block (``x = { value = ... }``) or naming anything else is left out:
``unresolved`` says which names a caller asked for and did not get.

First written for the successor review page v4 (tests/one-offs/thinking/successor_review_v4.py, 2026-11-29), where it
resolved 208 named values on the page and left 2; spot-checked by hand (1.21's @poor_tax_base 0.1 plus 0.1 a tier: 0.2
at tier 2).
"""
from __future__ import annotations

import re
from pathlib import Path

_DEF = re.compile(r"^(@?[A-Za-z_]\w*)\s*=\s*(-?\d+(?:\.\d+)?|@\w+|@\[[^\]\n]*\])\s*(?:#.*)?$", re.M)
_TOKEN = re.compile(r"@?[A-Za-z_]\w*|-?\d+(?:\.\d+)?|[-+*/()]|\S")
_NAME = re.compile(r"@?[A-Za-z_]\w*")
_ARITH = re.compile(r"[\d.()+\-*/ e]*")


def definitions(texts) -> dict[str, str]:
    """name -> its raw right-hand side, for every scalar definition at the start of a line in ``texts``."""
    raw: dict[str, str] = {}
    for text in texts:
        for m in _DEF.finditer(text):
            raw[m.group(1)] = m.group(2)
    return raw


def resolve(raw: dict[str, str]) -> dict[str, float]:
    """Every name (without @) in ``raw`` that resolves to a number."""
    memo: dict[str, float | None] = {}

    def value(name: str, depth: int = 0) -> float | None:
        if name in memo:
            return memo[name]
        if depth > 30 or name not in raw:
            return None
        v = raw[name]
        expr = v[2:-1] if v.startswith("@[") else v
        out = []
        for tok in _TOKEN.findall(expr):
            if _NAME.fullmatch(tok):
                key = tok if tok.startswith("@") else ("@" + tok if "@" + tok in raw else tok)
                sub = value(key, depth + 1) if key != name else None
                if sub is None:
                    memo[name] = None
                    return None
                out.append(f"({sub!r})")
            else:
                out.append(tok)
        text = "".join(out)
        if not _ARITH.fullmatch(text):
            memo[name] = None
            return None
        try:
            memo[name] = float(eval(text, {"__builtins__": {}}, {}))     # digits and operators only, checked above
        except (SyntaxError, ZeroDivisionError, TypeError):
            memo[name] = None
        return memo[name]

    out = {}
    for k in raw:
        if not k.startswith("@"):
            v = value(k)
            if v is not None:
                out[k] = v
    return out


def script_values(game_dir: Path) -> dict[str, float]:
    """Named value -> number, from ``game_dir``/common/script_values (the game folder, ``game/``)."""
    files = sorted((Path(game_dir) / "common" / "script_values").glob("*.txt"))
    return resolve(definitions(f.read_text(encoding="utf-8-sig", errors="replace") for f in files))
