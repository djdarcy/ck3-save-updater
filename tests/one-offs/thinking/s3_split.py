"""S3 follow-ups the director asked for before S5 (2026-11-22 15:5x), read-only:

M8. The claims copied characters hold on titles the 1.8 save has, split by what the reference says of them:
    - family: in the reference, the claimed title's holder shares the claimant's house or dynasty;
    - own: the claimant held that title himself in the reference (a displaced reference ruler);
    - the rest.
    Every one exists in the fresh game by construction (the transplant copies the reference's claims).
M9. The new realm counties (in the realm in the output, absent from 1.8): which came with an attached ruler (R17's
    `attached` rows), and from whose land, judged by their baronies' 1.8 counties: the realm's, another ruler's,
    or none (no barony existed in 1.8).

Usage: python -I tests/one-offs/thinking/s3_split.py <1.8 save> <tool output> <fresh 1.21 reference> <report.json>
The output's copied characters map to reference ids by the transplant's offset (output id - 83,378 in the low 24
bits; checked: output 109118 is reference 25740, Hind).
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s3_measure as M  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

LOW, GEN, BASE = 0xFFFFFF, 0xFF000000, 83378


def ref_id(out_id: str) -> str:
    i = int(out_id)
    return str((i & GEN) | ((i & LOW) - BASE))


def families(path: str) -> tuple[dict, dict]:
    """{character: house}, {house: dynasty} over the living characters and the houses."""
    g = read_save(path).gamestate
    house = {}
    for e in gs.iter_entries(g, *gs.locate(g, "living").body):
        if e.key:
            m = re.search(rb"\n\tdynasty_house=(\d+)", g[e.open:min(e.close, e.open + 4000)])
            house[e.key.decode()] = m.group(1).decode() if m else None
    dyn = {}
    for e in gs.iter_entries(g, *gs.locate(g, "dynasties/dynasty_house").body):
        if e.key:
            m = re.search(rb"\n\t+dynasty=(\d+)", g[e.open:e.close])
            dyn[e.key.decode()] = m.group(1).decode() if m else None
    return house, dyn


def main(p18: str, pout: str, pref: str, preport: str) -> int:
    s18, out, ref = M.Save(p18, "1.8"), M.Save(pout, "output"), M.Save(pref, "reference")
    house, dyn = families(pref)

    print("== M8. Copied characters' claims on titles the 1.8 save has, by what the reference says")
    kinds = collections.defaultdict(list)
    for ch, t in out.claims:
        if ch in s18.names or not t or t not in s18.t:
            continue
        rid = ref_id(ch)
        rholder = ref.t.get(t, {}).get("holder")
        realm = out.in_realm(t)
        if rholder == rid:
            k = "own: he held it himself in the reference"
        elif rholder and house.get(rid) and (house.get(rholder) == house.get(rid) or
                                             (dyn.get(house.get(rholder)) and
                                              dyn.get(house.get(rholder)) == dyn.get(house.get(rid)))):
            k = "family: its reference holder shares his house or dynasty"
        else:
            k = "the rest"
        kinds[k].append((ch, t, realm))
    total = sum(len(v) for v in kinds.values())
    for k, items in kinds.items():
        print(f"  {k}: {len(items)} ({sum(1 for x in items if x[2])} on realm titles), by "
              f"{len({x[0] for x in items})} characters")
        for ch, t, realm in items[:6]:
            print(f"    {out.who(ch)} on {t}{' (realm)' if realm else ''}")
    print(f"  total {total}")

    print("\n== M9. New realm counties (absent from 1.8): who brought them, from whose land")
    rep = json.load(open(preport, encoding="utf-8"))
    r17 = next(r for r in rep["rules"] if r.get("id") == "R17")["extra"]
    attached = {}
    for row in r17.get("attached", []):
        for t in row.get("titles", []):
            attached[t] = (str(row.get("ruler")), row.get("why", ""))
    rows = collections.Counter()
    lines = collections.defaultdict(list)
    for c, r in sorted(out.t.items()):
        if not (c.startswith("c_") and r["holder"] and out.in_realm(c) and c not in s18.t):
            continue
        barons = [b for b, br in out.t.items() if b.startswith("b_") and br["dj"] == c]
        old = [s18.t[b]["dj"] for b in barons if b in s18.t and s18.t[b]["dj"]]
        if not old:
            land = "no 1.8 barony"
        elif any(s18.in_realm(o) for o in old):
            land = "realm land" if all(s18.in_realm(o) for o in old) else "partly realm land"
        else:
            land = "another ruler's land"
        how = "with an attached ruler" if c in attached else "not attached (settled or held by a campaign character)"
        rows[(how, land)] += 1
        lines[(how, land)].append(f"{c} ({out.who(r['holder'])}{'; ' + attached[c][1] if c in attached else ''})")
    for (how, land), n in sorted(rows.items()):
        print(f"  {how}, {land}: {n}")
        for ln in lines[(how, land)][:12]:
            print(f"    {ln}")
    print(f"  total {sum(rows.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:5]))
