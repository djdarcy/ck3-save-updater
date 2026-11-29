"""S2 step 3's proof load (the director, 2026-11-29): predictions per holding before djdarcy loads the probe build, and
the reading of the game's own save after it.

--predict <probe output.ck3> <out.json>: Galway (20) and twenty holdings chosen to cover the cases, not at random --
level 3 and level 5 holdings; castle, city, temple and tribal; a port; a kept-though-culture-locked building; an inland
contrast; a few of other rulers' -- each with the districts written (type and buildings), the size and level written,
the regular slots the files give at that level (1 + district_slot_add), and the prediction: every written district
present and active at load, the size as written.

--read <game-written save.ck3> <predictions.json>: for each predicted holding, yes or no to: every written district
present; all active (the game's own regular_district_slot_limit holds them); the size as written. Prints a table.
(The kept-though-locked building's effects and the port's working are read in the game's panels by djdarcy; the
holders and titles by `lint --before`.)

Read-only, beyond the JSON it is told to write.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import gamestate as gs                       # noqa: E402
from ck3_save_migrator.district_lint import EMPTY, water_facts      # noqa: E402
from ck3_save_migrator.host_rules import HostRules                  # noqa: E402
from ck3_save_migrator.land import Land                             # noqa: E402
from ck3_save_migrator.mapdata import barony_provinces              # noqa: E402
from ck3_save_migrator.savefile import read_save                    # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")


def holdings(g: bytes) -> dict[str, dict]:
    """province -> holding type, size value and level, slot limit (if written), districts [(type, [buildings])]."""
    D = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "districts/database").body) if e.key}
    B = {e.key: re.search(rb'type="?([\w\-]+)', g[e.open:e.close]).group(1).decode()
         for e in gs.iter_entries(g, *gs.locate(g, "buildings/database").body) if e.key}
    out = {}
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if not (e.key and e.key.isdigit()):
            continue
        body = g[e.open:e.close]
        h = re.search(rb"\n\t\tholding=\{(.*?)\n\t\t\}", body, re.S)
        if not h:
            continue
        t = re.search(rb'\n\t\t\ttype="?(\w+)', h.group(1))
        m = re.search(rb"\bdistricts=\{([^}]*)\}", h.group(1))
        ds = []
        for i in (m.group(1).split() if m else []):
            if i == EMPTY or i not in D:
                continue
            dt = re.search(rb"\btype=(\w+)", D[i]).group(1).decode()
            bl = re.search(rb"buildings=\{([^}]*)\}", D[i])
            ds.append((dt, [B.get(b, "?") for b in (bl.group(1).split() if bl else []) if b != EMPTY]))
        v = re.search(rb"\bprovince_size_value=([\d.]+)", body)
        lv = re.search(rb"\bprovince_size_level=(\d+)", body)
        sl = re.search(rb"\bregular_district_slot_limit=(\d+)", h.group(1))
        out[e.key.decode()] = {"holding": t.group(1).decode() if t else None, "districts": ds,
                               "size": float(v.group(1)) if v else None, "level": int(lv.group(1)) if lv else None,
                               "slot_limit": int(sl.group(1)) if sl else None}
    return out


def predict(src: str, out: str) -> None:
    g = read_save(Path(src)).gamestate
    H = holdings(g)
    land = Land(g)
    realm = land.realm()
    pb = {str(p): b for b, p in barony_provinces(GAME).items()}
    water = water_facts(GAME)
    grown = {p: h for p, h in H.items() if h["level"] and h["level"] >= 3 and len(h["districts"]) >= 3}

    def info(p):
        h = H[p]
        b = pb.get(p, "")
        holder = land.holder_of(b.encode()) if b else None
        types = [d for d, _ in h["districts"]]
        blds = [x for _, bs in h["districts"] for x in bs]
        return {"province": p, "barony": b, "holder": land.who(holder), "realm": holder in realm,
                # no size written (not grown): the game's conversion puts the province at level 1 (2 slots)
                "holding": h["holding"], "districts": h["districts"], "size": h["size"], "level": h["level"] or 1,
                "file_slots": HostRules.regular_slot_limit(h["level"] or 1),
                "port": "port_district" in types, "turbary": any(x.startswith("turbary_common") for x in blds),
                "inland": water(p, "coastal") is False and water(p, "riverside") is False,
                "predict": {"districts_present": len(h["districts"]), "active": len(h["districts"]),
                            "size": h["size"]}}
    chosen = ["20"]
    cases = [("level 5", lambda x: x["level"] == 5), ("level 3", lambda x: x["level"] == 3),
             ("city", lambda x: x["holding"] == "city_holding"), ("temple", lambda x: x["holding"] == "church_holding"),
             ("tribal", lambda x: x["holding"] == "tribal_holding"), ("castle", lambda x: x["holding"] == "castle_holding"),
             ("port", lambda x: x["port"]), ("turbary (kept though locked)", lambda x: x["turbary"]),
             ("inland", lambda x: x["inland"]), ("another ruler's", lambda x: not x["realm"])]
    rows = {p: info(p) for p in grown}
    # a case no grown holding meets (no city or tribal holding grew) takes a holding that carries districts without
    # growing: the control that the carry's districts stand there too
    others = {p: info(p) for p, h in H.items() if h["districts"] and p not in grown}
    why = {"20": ["Galway, the known answer"]}
    for name, test in cases:                 # two per case where they exist, then fill to twenty-one
        pool = rows if any(test(x) for x in rows.values()) else others
        for p in sorted(pool, key=lambda q: (int(q))):
            if len([c for c in chosen if any(w.startswith(name) for w in why.get(c, []))]) >= 2:
                break
            if test(pool[p]):
                if p not in chosen:
                    chosen.append(p)
                    rows.setdefault(p, pool[p])
                why.setdefault(p, []).append(name + ("" if pool is rows else " (not grown)"))
    for p in sorted(rows, key=int):
        if len(chosen) >= 21:
            break
        if p not in chosen:
            chosen.append(p)
            why.setdefault(p, []).append("fill")
    picked = [dict(rows[p] if p in rows else info(p), cases=why.get(p, [])) for p in chosen[:21]]
    Path(out).write_text(json.dumps(picked, indent=1), encoding="utf-8")
    for x in picked:
        print(f"{x['province']:>6} {x['barony']:<22} {x['holding']:<16} {'realm' if x['realm'] else 'other':<5} "
              f"level {x['level']} ({x['size']}) slots {x['file_slots']} districts {len(x['districts'])}: "
              f"{', '.join(d for d, _ in x['districts'])}  [{'; '.join(x['cases'])}]")


def read(src: str, preds: str) -> None:
    H = holdings(read_save(Path(src)).gamestate)
    for x in json.loads(Path(preds).read_text(encoding="utf-8")):
        h = H.get(x["province"], {})
        want = sorted(d for d, _ in x["districts"])
        have = sorted(d for d, _ in h.get("districts", []))
        present = all(want.count(d) <= have.count(d) for d in set(want))
        active = h.get("slot_limit") is not None and h["slot_limit"] >= len(want)
        if x["size"] is None:                    # not grown: no size was written to compare
            size = "n/a"
        else:
            size = "yes" if h.get("size") is not None and abs(h["size"] - x["size"]) < 1 else "NO"
        print(f"{x['province']:>6} {x['barony']:<22} present {'yes' if present else 'NO'}  active "
              f"{'yes' if active else 'NO'} (limit {h.get('slot_limit')} for {len(want)})  size {size} "
              f"({h.get('size')} vs {x['size']})")


if __name__ == "__main__":
    {"--predict": predict, "--read": read}[sys.argv[1]](*sys.argv[2:4])
