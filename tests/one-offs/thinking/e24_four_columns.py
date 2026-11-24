"""E24, the director's read (2026-11-24): above the county tier a fresh save is not the map, since de jure lieges drift
during play. For every duchy (and kingdom) whose liege in our output differs from the fresh reference save, four
columns: the 1.8 map's liege (the shipped known_titles copy), the 1.21 map's (the game's own common/landed_titles), the
campaign's (our output), the fresh save's. Then three classes:
  (i)   the map changed and the campaign sits where the old map had it: a border the game redrew (B4's kind);
  (ii)  the campaign differs from the old map: its own history, kept;
  (iii) the campaign is the 1.21 map and the fresh save drifted: the reference run's history, never a target.
Also: counties whose fresh-save duchy differs from the 1.21 map (B4 rests on there being none; c_hereford is one), and
the duchies our output has that its input lacked (R50's), each with its kingdom against the map.

Measured 2026-11-24 00:5x on v17_speed.ck3 (v0.6.76): duchy tier (i) 11 (7 + R15's four renamed), (ii) 18, (iii) 7;
kingdom tier (i) 2, (ii) 11, (iii) 4; one county (c_hereford); R50's 11 new duchies all take the map's kingdom.

Run: python -I tests/one-offs/thinking/e24_four_columns.py <output> <input before the step> <fresh reference> <1.21 game dir>
Read-only.
"""
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b4b_new_county_parents import liege_of  # noqa: E402
from ck3_save_migrator.deadtitles import title_tree  # noqa: E402

OLD_MAP = ROOT / "ck3_save_migrator" / "known_titles" / "vanilla_1.8.2" / "common" / "landed_titles"


def classify(k, m18, m21, camp):
    o18, o21 = m18.get(k), m21.get(k)
    if o18 is not None and o18 != o21 and camp == o18:
        return "(i) the map changed; the campaign is where the old map had it"
    if camp == o21:
        return "(iii) the campaign is the 1.21 map; the fresh save drifted"
    if o18 is not None and camp != o18:
        return "(ii) the campaign differs from the old map (its own history)"
    return "other (absent from the 1.8 map: renamed or new)"


def main(out_p, in_p, fresh_p, game_dir):
    m18, _ = title_tree(OLD_MAP)
    m21, _ = title_tree(Path(game_dir) / "game" / "common" / "landed_titles")
    out, before, fresh = liege_of(out_p), liege_of(in_p), liege_of(fresh_p)
    for tier, pre in (("duchy -> kingdom", "d_"), ("kingdom -> empire", "k_")):
        rows = [k for k in out if k.startswith(pre) and k in fresh and out[k] != fresh[k]]
        by = {}
        for k in rows:
            by.setdefault(classify(k, m18, m21, out[k]), []).append(k)
        print(f"== {tier}: {len(rows)} differ from the fresh save")
        for c, ks in sorted(by.items(), key=lambda x: -len(x[1])):
            print(f"  {len(ks)}  {c}")
            for k in ks:
                print(f"      {k}: 1.8 map {m18.get(k)} | 1.21 map {m21.get(k)} | campaign {out[k]} | fresh {fresh[k]}")
        drift = sum(1 for k in fresh if k.startswith(pre) and k in m21 and fresh[k] != m21[k])
        print(f"  (the fresh save itself differs from the 1.21 map on {drift} titles of this tier)")
    counties = [c for c in fresh if c.startswith("c_") and c in m21 and fresh[c] != m21[c]]
    print(f"\ncounties whose fresh-save duchy differs from the 1.21 map: {len(counties)}")
    for c in counties:
        print(f"  {c}: 1.21 map {m21[c]} | fresh {fresh[c]} | input {before.get(c)} | output {out.get(c)}")
    new = sorted(d for d in out if d.startswith("d_") and d not in before)
    off = [d for d in new if out[d] != m21.get(d)]
    print(f"\nduchies the step added: {len(new)}; whose kingdom differs from the 1.21 map: {len(off)} {off}")
    print(Counter(classify(k, m18, m21, out[k])[:4] for k in out if k.startswith("d_") and k in fresh
                  and out[k] != fresh[k]))


if __name__ == "__main__":
    main(*sys.argv[1:5])
