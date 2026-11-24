"""E29 (the director, 2026-11-24): for the first-year economy soak, what a player would feel from a food shortfall.

The game's food rule (`below_food_requirement_modifier`, common/modifiers/00_basic_modifiers.txt) costs -1 size
baseline per missing point of food supply and -0.1 popular opinion. So per save: each province's
`province_size_value` and `province_size_level` (under `provinces={ id={ ... } }`), and each county's
`popular_opinion_level` (in the county entries). Given several saves of one run in order, also the provinces whose
size level fell since the previous save, and the counties whose opinion level fell.

Run: python -I tests/one-offs/thinking/e29_settlement_and_opinion.py <label>=<save> [...]   (in date order)
Read-only.
"""
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.savefile import read_save  # noqa: E402

PROVINCE = re.compile(rb"\n\t(\d+)=\{(?:(?!\n\t\}).)*?\n\t\tprovince_size_value=([\d.]+)\n\t\tprovince_size_level=(\d+)",
                      re.S)
COUNTY = re.compile(rb"\n(?:\t\t)?(c_[\w\-']+)=\{(?:(?!\n\t\t\}).)*?\n\t\t\tpopular_opinion_level=(-?\d+)", re.S)


def section(g: bytes, key: bytes) -> bytes:
    i = g.find(b"\n" + key + b"={")
    if i < 0:
        return b""
    depth, j = 0, g.index(b"{", i)
    for k in range(j, len(g)):
        if g[k] == 123:
            depth += 1
        elif g[k] == 125:
            depth -= 1
            if depth == 0:
                return g[j:k + 1]
    return g[j:]


def read(path: str):
    g = read_save(path).gamestate
    date = re.search(rb"\n\s*date=([\d.]+)", g[:200000]).group(1).decode()
    prov = {int(m.group(1)): (float(m.group(2)), int(m.group(3))) for m in PROVINCE.finditer(section(g, b"provinces"))}
    opin = {m.group(1).decode(): int(m.group(2)) for m in COUNTY.finditer(g)}
    return date, prov, opin


def main(args: list[str]) -> None:
    prev = None
    for arg in args:
        label, path = arg.split("=", 1)
        date, prov, opin = read(path)
        levels = Counter(lv for _, lv in prov.values())
        mean = sum(v for v, _ in prov.values()) / len(prov) if prov else 0
        print(f"{label} ({date}): {len(prov):,} provinces, mean size {mean:.1f}, levels "
              + ", ".join(f"{k}:{levels[k]}" for k in sorted(levels))
              + f"; {len(opin):,} counties, mean popular opinion level {sum(opin.values()) / max(1, len(opin)):.2f}")
        if prev is not None:
            pp, po = prev
            fell = [p for p in prov if p in pp and prov[p][1] < pp[p][1]]
            rose = [p for p in prov if p in pp and prov[p][1] > pp[p][1]]
            ofell = [c for c in opin if c in po and opin[c] < po[c]]
            print(f"   since the previous save: size level fell in {len(fell)} provinces, rose in {len(rose)}; "
                  f"opinion level fell in {len(ofell)} counties")
        prev = (prov, opin)


if __name__ == "__main__":
    main(sys.argv[1:])
