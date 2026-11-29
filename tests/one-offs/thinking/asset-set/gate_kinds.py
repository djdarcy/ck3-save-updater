"""/measure for the asset-carry set, its second table: the kinds of condition in the gates of the 1.21 buildings the
successor table and the 2026-11-25 proposal name (and their districts), and which kinds host_rules evaluates.

A gate is the building's is_enabled, can_construct_potential, can_construct_showing_failures_only and can_construct,
and its district's is_enabled and can_construct_potential. Each leaf condition (not AND / OR / NOT / NOR /
custom_tooltip / trigger_if-else / limit / text) is counted once per building that asks it, with whether _eval
answers it (True or False) for a probe Place that has every fact the reader knows, or leaves it None.

PREDICTION: the evaluated kinds (capital, holding, goods, government, innovation, building, duchy capital, coast,
river, cultural parameter, terrain) cover most leaves; the rest are a handful of kinds (comparisons such as
county_control >= x, has_realm_law, faith checks), each named with the buildings that ask it.

Read-only. python -I -X utf8 tests/one-offs/thinking/asset-set/gate_kinds.py
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/one-offs/thinking"))
from districts_over_slots_by_the_carry import table_with_proposal  # noqa: E402

from ck3_save_migrator import carry_1_21 as C                    # noqa: E402
from ck3_save_migrator import host_rules as H                     # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
STRUCT = {"AND", "OR", "NOT", "NOR", "custom_tooltip", "trigger_if", "trigger_else_if", "trigger_else", "limit", "text",
          "county", "culture", "scope:holder", "holder", "county.holder", "scope:holder.culture",
          "county.holder.culture", "holder.culture", "custom_description", "desc", "subject", "object"}
PLACE = H.Place(True, "castle_holding", frozenset({"grain"}), government_flags=frozenset({"government_is_feudal"}),
                main_building="castle_01", buildings=frozenset(), innovations=frozenset(), duchy_capital=True,
                coastal=True, riverside=False, culture_parameters=frozenset(), holder_culture_parameters=frozenset(),
                terrain="plains")


def leaves(items, rules, depth=0):
    for key, val in items:
        if isinstance(val, list):
            if key in STRUCT:
                yield from leaves(val, rules, depth)
            elif key in rules.triggers and depth < 4:
                body = rules.triggers[key]
                for p, v in val:
                    if isinstance(v, str):
                        body = body.replace(f"${p}$", v)
                yield from leaves(H._parse(body), rules, depth + 1)
            else:
                yield key, val
        elif key in rules.triggers and val in ("yes", "no") and depth < 4:
            yield from leaves(H._parse(rules.triggers[key]), rules, depth + 1)
        elif key not in STRUCT:
            yield key, val


def main() -> None:
    rules = H.load(str(GAME))
    table, _ = table_with_proposal()
    cands = {(s["building"], s["district"]) for r in table.values() for s in r.get("successors", [])}
    count, unanswered, who = collections.Counter(), collections.Counter(), collections.defaultdict(set)
    for b, d in sorted(cands):
        chain = C._chain(rules, b)
        texts = [t.get(k) for k in chain[:1] for t in (rules.b_enabled, rules.b_potential, rules.b_failures,
                                                        rules.b_construct)]
        dd = rules.districts.get(d)
        texts += [dd.enabled, dd.potential] if dd else []
        seen = set()
        for text in filter(None, texts):
            for key, val in leaves(H._parse(text), rules):
                kind = key if key != "terrain" else "terrain"
                if kind in seen:
                    continue
                seen.add(kind)
                count[kind] += 1
                scope = "culture" if key in ("has_cultural_parameter", "has_innovation") else "province"
                ans = H._eval([(key, val)], PLACE, rules, 0, scope)
                if ans is None:
                    unanswered[kind] += 1
                    who[kind].add(b)
    print(f"candidate (building, district) pairs: {len(cands)}; condition kinds asked: {len(count)}")
    print("answered by the reader:", sorted(k for k in count if k not in unanswered))
    print("not answered (kind: buildings asking it):")
    for k, n in unanswered.most_common():
        print(f"  {k}: {n} -- {sorted(who[k])[:6]}")


if __name__ == "__main__":
    main()
