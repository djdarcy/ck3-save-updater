"""E28 (2026-11-24): 20 trade markets vanish in play in a migrated or game-converted world (922 to 902), none in a
fresh one. Which ones, and what do they share?

For a soak run: the markets in the run's input save and in one of its autosaves, matched by their duchy's key (ids
are not stable across saves). For each market gone: its duchy, its location's key, the duchy's de jure counties and
their holders in the input and in the autosave, and whether the duchy is held.

Run: python -I tests/one-offs/thinking/e28_lost_markets.py <input save> <autosave>
Read-only.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.savefile import read_save  # noqa: E402

ENTRY = re.compile(rb"\n\t\t(\d+)=\{\n\t\t\tlocation=(\d+)\n\t\t\tduchy=(\d+)\n\t\t\ttitles=\{([\d ]*)\}")


def block(g: bytes, key: bytes) -> bytes:
    i = g.find(b"\n" + key + b"={")
    if i < 0:
        return b""
    depth, j = 0, g.index(b"{", i)
    for j in range(j, len(g)):
        c = g[j]
        if c == 0x7B:
            depth += 1
        elif c == 0x7D:
            depth -= 1
            if depth == 0:
                return g[i:j + 1]
    return g[i:]


def titles(g: bytes) -> dict:
    """title id -> (key, holder or None, de jure liege id or None), through the package's own title readers (X1's
    TitleView, and translate.keyed), not a regex of this probe's own."""
    from ck3_save_migrator import translate as T
    from ck3_save_migrator.transplant import TITLES, TitleView
    view = TitleView(g, dict(T.entries(g, TITLES)))
    return {i: (k.decode(), view.holder(i), view.de_jure(i)) for k, i in T.keyed(g, TITLES).items()}


def markets(g: bytes, t: dict) -> dict:
    tm = block(g, b"trade_markets")
    out = {}
    for m in ENTRY.finditer(tm):
        duchy = t.get(int(m.group(3)), ("?",))[0]
        loc = t.get(int(m.group(2)), ("?",))[0]
        out[duchy] = (loc, len(m.group(4).split()))
    return out


def counties_of(t: dict, duchy_key: str) -> list:
    did = next((i for i, v in t.items() if v[0] == duchy_key), None)
    return sorted(v[0] for v in t.values() if v[2] == did and v[0].startswith("c_")) if did is not None else []


def main(inp: str, auto: str) -> None:
    a, b = read_save(inp).gamestate, read_save(auto).gamestate
    ta, tb = titles(a), titles(b)
    ma, mb = markets(a, ta), markets(b, tb)
    print(f"markets: input {len(ma)}, autosave {len(mb)}; gone {len(set(ma) - set(mb))}, new {len(set(mb) - set(ma))}")
    for d in sorted(set(ma) - set(mb)):
        held_a = next((v[1] for v in ta.values() if v[0] == d), "absent")
        held_b = next((v[1] for v in tb.values() if v[0] == d), "absent")
        print(f"- {d}: location {ma[d][0]}, {ma[d][1]} titles | duchy holder input {held_a}, autosave {held_b} | "
              f"de jure counties input {counties_of(ta, d)} | autosave {counties_of(tb, d)}")
    for d in sorted(set(mb) - set(ma)):
        print(f"+ {d}: location {mb[d][0]}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
