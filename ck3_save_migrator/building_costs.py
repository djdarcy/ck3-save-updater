"""What a building cost to build in 1.20: gold, and prestige or piety where a building asks for them.

S2 step 3 (grow, the building design's addendum B): with ``district_rank=invested``, the districts a holding keeps
first are the ones its owner put the most into, so each 1.20 building's own build cost is summed per district.

1.20 writes a cost two ways, both read here by the grammar:

    cost_gold = cheap_building_tier_2_cost         (and cost_prestige, cost_piety; the standard building files)
    cost = { gold = 1000 piety = 1000 }            (the legendary and achievement buildings)

A named value is resolved through the game's own script values (``script_values``). A value that does not resolve (an
expression this reader leaves alone, a name the game defines elsewhere) is kept as text in ``unresolved``, never
guessed. Each tier is its own key (``curtain_walls_02``): a building's cost is that tier's own price; what a holding
spent to reach tier 3 is the sum over tiers 1 to 3, which ``invested`` leaves to the caller.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .gamediff import entries, tokens
from .script_values import script_values

_KINDS = ("gold", "prestige", "piety")


@dataclass
class BuildCost:
    gold: float | None = None
    prestige: float | None = None
    piety: float | None = None
    unresolved: dict = field(default_factory=dict)      # kind -> the text the file gives, when it did not resolve
    file: str = ""


def build_costs(game_dir: Path) -> dict[str, BuildCost]:
    """Building key -> its build cost, for every building in ``game_dir``/common/buildings that states one."""
    game_dir = Path(game_dir)
    sv = script_values(game_dir)
    out: dict[str, BuildCost] = {}

    def number(text: str) -> float | None:
        try:
            return float(text)
        except ValueError:
            return sv.get(text)

    for f in sorted((game_dir / "common" / "buildings").rglob("*.txt")):
        t = tokens(f.read_bytes())
        for key, v, j in entries(t):
            if t[v] != b"{" or key.startswith(b"@"):
                continue
            found: dict[str, str] = {}
            for k, vv, jj in entries(t, v + 1, j):
                kk = k.decode("utf-8", "replace")
                if kk.startswith("cost_") and kk[5:] in _KINDS and t[vv] != b"{":
                    found[kk[5:]] = t[vv].decode("utf-8", "replace")
                elif kk == "cost" and t[vv] == b"{":
                    for k2, v2, _ in entries(t, vv + 1, jj):
                        kind = k2.decode("utf-8", "replace")
                        if kind in _KINDS and t[v2] != b"{":
                            found[kind] = t[v2].decode("utf-8", "replace")
            if not found:
                continue
            c = BuildCost(file=f.relative_to(game_dir).as_posix())
            for kind, text in found.items():
                n = number(text)
                if n is None:
                    c.unresolved[kind] = text
                else:
                    setattr(c, kind, n)
            out[key.decode("utf-8", "replace")] = c
    return out


def build_cost_1_20(game_dir_1_20: Path) -> dict[str, float]:
    """Building key -> its gold build cost in 1.20, for the buildings whose gold cost resolves (``build_costs`` keeps
    prestige, piety and what does not resolve)."""
    return {k: c.gold for k, c in build_costs(game_dir_1_20).items() if c.gold is not None}


SHIPPED_BUILD = "vanilla_1.20.1.2"


def shipped_costs(build: str = SHIPPED_BUILD) -> dict[str, float] | None:
    """The gold costs the tool ships for an old build (game_data/costs/<build>/costs.json), since a player who has
    updated no longer has the old game's files; None when it ships none."""
    import json

    from . import gamedata
    d = gamedata.find("costs", build)
    return json.loads((d / "costs.json").read_text(encoding="utf-8")) if d and (d / "costs.json").is_file() else None


def invested(costs: dict[str, float]) -> dict[str, float]:
    """Building key -> what a holding spent to reach it: the gold of its tier and every tier below it (``x_3``: x_1 +
    x_2 + x_3), the measure lost_buildings ranks districts by (district_rank=invested)."""
    import re
    out: dict[str, float] = {}
    for k in costs:
        m = re.fullmatch(r"(.+)_(\d+)", k)
        if not m:
            out[k] = costs[k]
            continue
        fam, n = m.group(1), int(m.group(2))
        width = len(m.group(2))
        out[k] = sum(costs.get(f"{fam}_{i:0{width}d}", 0) for i in range(1, n + 1))
    return out
