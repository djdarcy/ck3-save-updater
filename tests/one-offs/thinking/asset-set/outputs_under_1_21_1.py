"""What the installed game's rules forbid in what the update wrote (goal 2026-12-04__05-08-49, S6; the director's
1.21.1 list, item 2).

    python -I -X utf8 tests/one-offs/thinking/asset-set/outputs_under_1_21_1.py <save> [<save> ...]

For each save: district_lint.lint with the installed game's host rules and the save's own facts (stage two included),
then the breaches tallied by kind and by a shape of the detail (numbers and building tiers folded), with the largest
families of "building illegal here". The game updated from 1.21.0.3 to 1.21.1 on 2026-12-03; the director's agent
found 732 such buildings in a fresh 1.21.0 game under 1.21.1's rules (resource districts' secondary buildings below a
raised district level). This asks the same of our outputs.

Read-only. Writes nothing.
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from ck3_save_migrator import district_lint as DL  # noqa: E402
from ck3_save_migrator import host_rules as H  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")


def main(paths: list[str]) -> int:
    host = H.load(str(GAME))
    for p in paths:
        g = read_save(Path(p)).gamestate
        facts = DL.stage_two_facts(g, GAME, DL.province_facts(g, GAME))
        res = DL.lint(g, host, facts)
        kinds = collections.Counter(k for _, k, _ in res.breaches)
        shape = collections.Counter((k, re.sub(r"_?\d+", "", d)[:110]) for _, k, d in res.breaches)
        print(f"=== {Path(p).name}: {res.holdings} holdings, {len(res.breaches)} breaches; "
              f"unknown {sum(res.unknown.values())}; kept though culture-locked {sum(res.kept.values())}")
        for k, n in kinds.most_common():
            print(f"  {n:6}  {k}")
        for (k, d), n in shape.most_common(12):
            print(f"      {n:5}  {k}: {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
