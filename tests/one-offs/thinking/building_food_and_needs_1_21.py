"""What food supply, food requirement and trade-good needs do named 1.21 buildings carry? (the lead's reads 1 and 3)

In 1.21 a province's size baseline loses 1 for every point its food supply is below its food requirement
(below_food_requirement_modifier; the requirement grows with the size level: 0, 50, 100, 150, 250, 350, ...). Food
supply comes from `food_supply_add`, often inside a `trade_good_need` block: the building needs a trade good category
from the market, and only a need that is filled gives its modifiers. This prints, per building: every food_supply_add
and food_requirement_add with its block chain, and every trade_good_need with its category, amount, the size level it
applies from, how many times it can be filled, and what filling it gives.

Read-only. Usage: python -I tests/one-offs/thinking/building_food_and_needs_1_21.py <building> [<building> ...]
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.gamediff import entries, tokens  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")


def values() -> dict[str, str]:
    out = {}
    for f in (GAME / "common/script_values").rglob("*.txt"):
        for m in re.finditer(r"^([A-Za-z_]\w*)\s*=\s*(-?\d+(?:\.\d+)?)", f.read_text(encoding="utf-8-sig", errors="replace"),
                             re.M):
            out[m.group(1)] = m.group(2)
    return out


def flat(t, s, e) -> str:
    return " ".join(x.decode("utf-8", "replace") for x in t[s:e])


def main():
    want = set(sys.argv[1:])
    sv = values()
    r = lambda x: f"{x}({sv[x]})" if x in sv else x                          # noqa: E731
    for f in sorted((GAME / "common/buildings").rglob("*.txt")):
        t = tokens(f.read_bytes())
        for key, v, j in entries(t):
            name = key.decode("utf-8", "replace")
            if name not in want or t[v] != b"{":
                continue
            print(f"\n== {name}  ({f.relative_to(GAME).as_posix()})")

            def walk(s, e, chain):
                for k, vv, jj in entries(t, s, e):
                    kk = k.decode("utf-8", "replace")
                    if kk == "assets":
                        continue
                    if kk == "trade_good_need" and t[vv] == b"{":
                        fields = {k2.decode(): t[v2].decode() for k2, v2, j2 in entries(t, vv + 1, jj) if t[v2] != b"{"}
                        gives = [m for m in re.findall(r"(\w+) = (\S+)", flat(t, vv + 1, jj))
                                 if m[0] not in fields and m[0] not in ("modifiers",)]
                        print(f"   need {fields.get('trade_good_category', fields.get('trade_good', '?'))}: amount "
                              f"{r(fields.get('amount', '?'))}, from size {fields.get('province_size', '-')}, x"
                              f"{fields.get('can_be_filled_multiple_times', '1')}"
                              + "".join(f", {k3}={fields[k3]}" for k3 in fields if k3.endswith("parameter"))
                              + f"; gives {', '.join(f'{a}={r(b)}' for a, b in gives)}")
                    elif t[vv] == b"{":
                        walk(vv + 1, jj, chain + [kk])
                    elif kk in ("food_supply_add", "food_requirement_add", "province_size_baseline_add"):
                        print(f"   {'/'.join(chain) or '(top)'}: {kk} = {r(t[vv].decode())}")
            walk(v + 1, j, [])


if __name__ == "__main__":
    main()
