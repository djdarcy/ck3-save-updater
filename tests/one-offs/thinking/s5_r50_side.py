"""The director's item 4 on S5 unit 6.1 (2026-11-22): what R50 writes outside its new duchies on a 1.20 save, and
whether the game's own 1.21 conversion does the same when R50 does not. Read-only; writes nothing.

Runs R50 alone (to_1_21's rule, answer "fix") on the 1.20 input in memory, then compares titles before and after:
counties whose de jure duchy changed, baronies whose de jure or de facto county changed, titles that gained a
`lessee=`, and the vassal-contract count. Then, for each barony R50 re-parents, reads its county in the game's own
conversion of a 1.20 output made without R50 (its de jure liege there), and in the fresh 1.21 game.

Usage: python -I tests/one-offs/thinking/s5_r50_side.py <1.20 input> <fresh 1.21> <game dir> <game-converted save>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import s3_measure as M  # noqa: E402
from ck3_save_migrator.choices import Asker  # noqa: E402
from ck3_save_migrator.patches.pack import rules_from_pack  # noqa: E402
from ck3_save_migrator.rules import RuleContext, run_rules  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


class Fix(Asker):
    def ask(self, kind, text, *a, **k):
        return "f"


def main(p120: str, pref: str, game: str, pconv: str) -> int:
    before = M.Save(p120, "1.20 input")
    save = read_save(p120)
    n_contracts_before = len(re.findall(rb"\n\t\tvassal=\d+", save.gamestate))
    r50 = [r for r in rules_from_pack("to_1_21") if r.id == "R50"]
    ctx = RuleContext(reference=Path(pref), game_dir=Path(game))
    ctx.state["asker"] = Fix()
    res = run_rules(save, r50, ctx)[0]
    print(f"R50: matched {res.matched}, edited {res.edited}; extra keys {sorted((res.extra or {}).keys())}")
    from ck3_save_migrator.savefile import write_save
    outp = Path(__file__).resolve().parents[3] / "private" / "data" / "s3" / "r50_alone.ck3"   # gitignored scratch
    write_save(save, str(outp))
    after = M.Save(str(outp), "after R50")
    n_contracts_after = len(re.findall(rb"\n\t\tvassal=\d+", save.gamestate))
    counties = [(k, before.t[k]["dj"], r["dj"]) for k, r in after.t.items()
                if k.startswith("c_") and k in before.t and before.t[k]["dj"] != r["dj"]]
    baronies = [(k, before.t[k]["dj"], r["dj"], before.t[k]["df"], r["df"]) for k, r in after.t.items()
                if k.startswith("b_") and k in before.t and (before.t[k]["dj"] != r["dj"] or before.t[k]["df"] != r["df"])]
    new_titles = sorted(set(after.t) - set(before.t))
    print(f"counties whose de jure duchy changed: {len(counties)}")
    print(f"baronies whose county changed (de jure or de facto): {len(baronies)}")
    print(f"titles new to the save: {len(new_titles)} ({sum(1 for t in new_titles if t.startswith('d_'))} duchies, "
          f"{sum(1 for t in new_titles if t.startswith('c_'))} counties, {sum(1 for t in new_titles if t.startswith('b_'))} baronies)")
    print(f"vassal contracts: {n_contracts_before} -> {n_contracts_after}")
    conv, ref = M.Save(pconv, "game conversion without R50"), M.Save(pref, "fresh 1.21")
    same = 0
    for b, dj0, dj1, df0, df1 in baronies:
        c = conv.t.get(b, {}).get("dj")
        f = ref.t.get(b, {}).get("dj")
        same += c == dj1
        print(f"  {b}: county {dj0} -> {dj1} (de facto {df0} -> {df1}); game conversion without R50: {c}; fresh: {f}")
    print(f"baronies the game's own conversion also puts in R50's county: {same} of {len(baronies)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:5]))
