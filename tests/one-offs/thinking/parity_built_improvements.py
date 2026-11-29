"""S3's parity check (goal 2026-11-28): every built improvement of the 1.20 save, per holding type, as carried,
alternative, inactive, refunded or lost in the 1.21 save the game wrote after loading our update.

Per province with a 1.20 holding:
- a regular 1.20 building's family (its key less ``_NN``) is **carried** when the same family is in an active 1.21
  district of that province; **alternative** when a successor the table lists for it is there
  (``game_data/successors/vanilla_1.21.0/from_vanilla_1.20.1.2.toml``); **inactive** when it, or a successor, sits only
  in a regular district past the province's slot limit; **refunded** never yet (the update refunds nothing today);
  else **lost**.
- the holding's main building (castle_01, city_02, temple_01, ...) is **carried** when the 1.21 holding has a holding
  district, else **lost**; the special building is **carried** when the 1.21 special district has its type.
Prints a table per holding type, the families most often lost, and writes the rows as JSON when asked.

    python -I tests/one-offs/thinking/parity_built_improvements.py OLD_1_20.ck3 NEW_1_21.ck3 [--json OUT]

Read-only.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import gamestate as gs           # noqa: E402
from ck3_save_migrator import translate as T            # noqa: E402
from ck3_save_migrator.carry_1_21 import load_successors  # noqa: E402
from ck3_save_migrator.savefile import read_save        # noqa: E402

EMPTY = b"4294967295"
MAIN = re.compile(r"^(castle|city|temple|tribe|nomad|herder|monastery|church|holy_order|mercenary|clan|republic|"
                  r"admin|estate|family_estate|wanderer|camp|fort|settlement)_\d+$")


def family(k: str) -> str:
    return re.sub(r"_\d+$", "", k)


def old_province(b: bytes):
    h = re.search(rb"\n\t\tholding=\{(.*?)\n\t\t\}", b, re.S)
    if not h:
        return None
    t = re.search(rb'\n\t\t\ttype="?(\w+)', h.group(1))      # values are quoted in some provinces, bare in others
    if not t:
        return None
    hb = h.group(1)
    keys = []
    s = hb.find(b"buildings={")
    if s >= 0:                                  # the list's own braces: "buildings={ { type=x } { } ... }"
        i, depth = s + len(b"buildings="), 0
        for j in range(i, len(hb)):
            depth += {123: 1, 125: -1}.get(hb[j], 0)
            if depth == 0:
                keys = re.findall(rb'type="?(\w+)', hb[i:j + 1])
                break
    sp = re.search(rb'special_building=\{\s*type="?(\w+)', h.group(1))
    return t.group(1).decode(), [k.decode() for k in keys], sp.group(1).decode() if sp else None


def main(old_p: str, new_p: str, out_json: str | None) -> int:
    table = load_successors()
    g0, g1 = read_save(old_p).gamestate, read_save(new_p).gamestate
    p0, p1 = dict(T.entries(g0, "provinces")), dict(T.entries(g1, "provinces"))
    dist = {e.key: g1[e.open:e.close] for e in gs.iter_entries(g1, *gs.locate(g1, "districts/database").body)}
    btype = {e.key: re.search(rb'type="?(\w+)', g1[e.open:e.close]).group(1).decode()
             for e in gs.iter_entries(g1, *gs.locate(g1, "buildings/database").body)}

    def district(i: bytes):
        d = dist.get(i)
        if d is None:
            return None, []
        t = re.search(rb'\btype="?(\w+)', d)
        bl = re.search(rb"buildings=\{([^}]*)\}", d)
        return (t.group(1).decode() if t else None,
                [btype.get(b, "?") for b in (bl.group(1).split() if bl else []) if b != EMPTY])

    tally: dict[str, Counter] = defaultdict(Counter)
    lost_fam: Counter = Counter()
    rows = []
    for pid, e in p0.items():
        old = old_province(g0[e.start:e.end])
        if old is None:
            continue
        htype, keys, special = old
        e1 = p1.get(pid)
        b1 = g1[e1.start:e1.end] if e1 is not None else b""
        h1 = re.search(rb"\n\t\tholding=\{(.*?)\n\t\t\}", b1, re.S)
        h1 = h1.group(1) if h1 else b""
        lim = re.search(rb"regular_district_slot_limit=(\d+)", h1)
        limit = int(lim.group(1)) if lim else 0
        regs = re.search(rb"\bdistricts=\{([^{}]*)\}", h1)
        reg_ids = [i for i in (regs.group(1).split() if regs else []) if i != EMPTY]
        active, inactive = set(), set()
        for n, i in enumerate(reg_ids):
            _t, bs = district(i)
            (active if n < limit else inactive).update(family(k) for k in bs)
        for slot in (b"holding_district", b"resource_district", b"duchy_capital_district", b"special_district"):
            s = re.search(rb"\n\t\t\t" + slot + rb"=(\d+)", h1)
            if s:
                _t, bs = district(s.group(1))
                active.update(family(k) for k in bs)
        sdt = re.search(rb'special_district_type="?(\w+)', h1)
        for k in keys:
            f = family(k)
            if MAIN.match(k):
                v = "carried" if re.search(rb"holding_district=\d+", h1) else "lost"
                tally[htype][f"main {v}"] += 1
                continue
            succ = [s["building"] for s in table.get(f, {}).get("successors", [])]
            if f in active:
                v = "carried"
            elif any(s in active for s in succ):
                v = "alternative"
            elif f in inactive or any(s in inactive for s in succ):
                v = "inactive"
            else:
                # lost: split by whether the successor table names a successor at all (an open family waits on a
                # decision; one with successors was not built)
                v = "lost" if succ or f not in table else "lost (no successor)"
                lost_fam[f] += 1
            tally[htype][v] += 1
            rows.append({"province": pid, "holding": htype, "building": k, "verdict": v})
        if special:
            v = "carried" if sdt and sdt.group(1).decode().startswith(special) else "lost"
            tally[htype][f"special {v}"] += 1
    cols = ("carried", "alternative", "inactive", "refunded", "lost", "lost (no successor)", "main carried",
            "main lost", "special carried", "special lost")
    print("holding type".ljust(22) + "".join(c.rjust(10) for c in cols) + "   (regular buildings, then main and special)")
    for ht, c in sorted(tally.items(), key=lambda kv: -sum(kv[1].values())):
        print(ht.ljust(22) + "".join(str(c.get(k, 0)).rjust(10) for k in cols))
    tot = sum(tally.values(), Counter())
    print("all".ljust(22) + "".join(str(tot.get(k, 0)).rjust(10) for k in cols))
    print("families most often lost:", lost_fam.most_common(15))
    if out_json:
        Path(out_json).write_text(json.dumps({"tally": {k: dict(v) for k, v in tally.items()},
                                              "lost_families": lost_fam.most_common(), "rows": rows}, indent=1),
                                  encoding="utf-8")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    j = a[a.index("--json") + 1] if "--json" in a else None
    sys.exit(main(a[0], a[1], j))
