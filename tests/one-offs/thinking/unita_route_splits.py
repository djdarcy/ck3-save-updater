"""E39 on the route (the director, 2026-11-25): the counties the route's 1.20 step removes and does not rename (R15's
table, class not clean), what each held in the source save, and what each successor has in the route's output.

On the route R15 settles the save against the installed (1.21) map in its 1.20 step, before the transplant, and the
1.21 step's R54 skips; so v0.6.114's hand-over (R54 keeps the record, R50 writes it) never runs there.

    python -I tests/one-offs/thinking/unita_route_splits.py <route report.json> <source save> <route output>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

FIELDS = ("development", "development_progress", "county_control", "culture", "rite")


def records(g: bytes) -> dict[str, dict[str, str]]:
    cm = gs.locate(g, "county_manager/counties")
    body = g[cm.open:cm.close]
    out = {}
    for m in re.finditer(rb"\n\t*(c_[\w\-']+)=\{", body):
        s = cm.open + m.end() - 1
        rec = g[s + 1:gs.match_brace(g, s)]
        vals = {f: (v.group(1).decode() if (v := re.search(rb"\n\t*" + f.encode() + rb"=([^\n]*)", rec)) else "-")
                for f in FIELDS}
        vals["mods"] = str(len(re.findall(rb"timed_modifier=", rec)))
        out.setdefault(m.group(1).decode(), vals)
    return out


def main(report: str, src: str, out: str) -> None:
    rep = json.load(open(report, encoding="utf-8"))
    table = next(r["extra"]["table"] for r in rep["rules"] if r["id"] == "R15")
    rows = [t for t in table if t["key"].startswith("c_") and t["class"] != "clean" and t["successors"]]
    rs, ro = records(read_save(src).gamestate), records(read_save(out).gamestate)
    print(f"{len(rows)} counties the route removes without a rename\n")
    fmt = lambda v: (f"dev {v['development']} prog {v['development_progress'][:6]} ctl {v['county_control']} "  # noqa
                     f"cul {v['culture']} rite {v['rite']} mods {v['mods']}") if v else "no record"
    for t in sorted(rows, key=lambda t: t["key"]):
        print(f"{t['key']} ({t['class']}, holder {t['holder']}): in the source {fmt(rs.get(t['key']))}")
        for s in t["successors"]:
            print(f"    -> {s}: {fmt(ro.get(s))}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
