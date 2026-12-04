"""/measure for the asset-carry set (djdarcy, 2026-11-29: "a document with everything we think we know and what we
don't and what we're doing so we can track our understanding over time"): one row per building family of the 1.21
successor table, with what the carry does to the founding campaign's buildings of that family.

Per family: its instances in the route golden's 1.20 holdings; the table's row (successors, or open with its text);
the 2026-11-25 proposal's pick and confidence; and the carry (carry_1_21.carry_districts, phase one as R41 runs it,
six slots per holding so grow is not cut by the conversion's two) under the shipped table and with the proposal's rows
read as accepted: written, kept though culture-locked, refused (with the commonest reason), dropped, open.

PREDICTION: the five mapped families written in the hundreds; the open ones open under the shipped table; with the
proposal, the high rows mostly written, the tribal rows written only under tribal holders, the tradeport split by the
port rule.

Read-only; writes the JSON named by --json. python -I -X utf8 tests/one-offs/thinking/asset-set/asset_set_families.py
    --json <path>
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/one-offs/thinking"))
sys.path.insert(0, str(ROOT / "tests/one-offs/thinking/coast-poc"))
from carry_checks_before_after import GAME, GOLDEN, ref_sizes, six_slots   # noqa: E402
from districts_over_slots_by_the_carry import PROPOSAL, table_with_proposal  # noqa: E402

from ck3_save_migrator import carry_1_21 as C                         # noqa: E402
from ck3_save_migrator.district_lint import Facts, province_facts, stage_two_facts   # noqa: E402
from ck3_save_migrator.host_rules import load                         # noqa: E402
from ck3_save_migrator.savefile import read_save                      # noqa: E402

fam = lambda k: re.sub(r"_\d+$", "", k)   # noqa: E731


def proposal_rows() -> dict[str, tuple[str, str]]:
    """family -> (proposed successors cell, confidence) from the 2026-11-25 note's table."""
    out = {}
    for line in PROPOSAL.read_text(encoding="utf-8").splitlines():
        c = [x.strip() for x in line.split("|")]
        if len(c) > 7 and c[1] and c[1] not in ("family", "---"):
            out[c[1]] = (c[5], c[6])
    return out


def outcome(r) -> dict[str, dict]:
    o = collections.defaultdict(lambda: collections.Counter())
    why = collections.defaultdict(collections.Counter)
    for _, _, keys, _ in r.written:
        pass
    for p, d, keys, _ in r.written:
        for k in keys:
            o["*written_new"][k] += 1
    for _, old, _ in r.kept_locked:
        o[fam(old)]["kept_locked"] += 1
    for _, old, w in r.refused:
        o[fam(old)]["refused"] += 1
        why[fam(old)][w.split(":")[-1].strip()[:70]] += 1
    for _, old, w in r.dropped:
        o[fam(old)]["dropped"] += 1
        why[fam(old)]["dropped: " + re.sub(r"\d+", "N", w)[:70]] += 1     # the carry's own reason (E68: it was not kept)
    for _, old, _ in r.open:
        o[fam(old)]["open"] += 1
    return o, why


def main() -> None:
    out_path = Path(sys.argv[sys.argv.index("--json") + 1]) if "--json" in sys.argv else None
    host = load(str(GAME))
    shipped = C.load_successors()
    proposed, added = table_with_proposal()
    g0 = read_save(GOLDEN).gamestate
    g = six_slots(g0)
    sizes = ref_sizes()
    base = province_facts(g, str(GAME), capitals="game")
    facts = stage_two_facts(g, str(GAME), {k: Facts(v.place, sizes.get(k, 1)) for k, v in base.items()})
    seen = collections.Counter(fam(k) for ks in C._witness_mains(g0).values() for k in ks)
    rows = {}
    for label, table in (("shipped", shipped), ("proposal", proposed)):
        r = C.carry_districts(g, host, g0, facts, table, tier_policy="raise")
        o, why = outcome(r)
        written_by_old = collections.Counter()
        # written per old family: what was planned and kept = seen - refused - dropped - open (kept_locked inside)
        for f in set(shipped) | set(seen):
            n = seen.get(f, 0)
            c = o.get(f, collections.Counter())
            w = n - c["refused"] - c["dropped"] - c["open"]
            rows.setdefault(f, {})[label] = {"written": max(w, 0), "kept_locked": c["kept_locked"],
                                             "refused": c["refused"], "dropped": c["dropped"], "open": c["open"],
                                             "why": why[f].most_common(4)}
    prop = proposal_rows()
    out = []
    for f in sorted(rows, key=lambda x: (-seen.get(x, 0), x)):
        row = shipped.get(f, {})
        out.append({"family": f, "seen": seen.get(f, 0),
                    "table": [s["building"] + "/" + s["district"] for s in row.get("successors", [])],
                    "table_open": row.get("open", "" if row.get("successors") else "not in the table"),
                    "proposal_pick": prop.get(f, ("", ""))[0], "confidence": prop.get(f, ("", ""))[1],
                    "shipped": rows[f]["shipped"], "with_proposal": rows[f]["proposal"]})
    if out_path:
        out_path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for x in out:
        s, p = x["shipped"], x["with_proposal"]
        print(f"{x['family']:<26} {x['seen']:>5}  table {'row' if x['table'] else 'open':<4}  conf {x['confidence'][:14]:<14}"
              f"  shipped w{s['written']}/r{s['refused']}/o{s['open']}/k{s['kept_locked']}"
              f"  proposal w{p['written']}/r{p['refused']}/d{p['dropped']}/o{p['open']}/k{p['kept_locked']}"
              f"  {p['why'][:1]}")


if __name__ == "__main__":
    main()
