"""The family ladder batch (addenda K and L, units A and B), every check on one build, each against its prediction:
the ladder rows and lone-baron rows in both reports, the foreign-baron count on both outputs, the contracts that bind
a titleless vassal (must stay 0), and the three lone barons' lieges. Prints PASS or DIFF per check.

    python -I tests/one-offs/thinking/settlement-poc/checks_ladder_batch.py

Read-only; reads private/data/identity/out/tree/{route,v17}.{ck3,report.json}.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from check_won_courts import contracts, people          # noqa: E402
from ck3_save_migrator.savefile import read_save        # noqa: E402

TREE = ROOT / "private/data/identity/out/tree"


def rows(arm: str, key: str) -> list:
    r = json.loads((TREE / f"{arm}.report.json").read_text(encoding="utf-8"))
    out = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == key and isinstance(v, list):
                    out.append(v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(r)
    return out[0] if out else []


def check(name, got, want):
    print(f"{'PASS' if got == want else 'DIFF'}  {name}: got {got!r}" + ("" if got == want else f", predicted {want!r}"))


def main() -> int:
    lad = rows("route", "family_ladder")
    got = sorted(b for r in lad for b in r["baronies"])
    check("route ladder baronies", got, sorted(["b_deventer", "b_fivizzano", "b_patti", "b_pozzuoli", "b_trivento",
                                                "b_xishouxiang"]))
    check("route ladder steps", {b: r["step"] for r in lad for b in r["baronies"]},
          {"b_deventer": "a parent", "b_patti": "a sibling", "b_trivento": "a sibling",
           "b_pozzuoli": "a child, not his primary heir", "b_fivizzano": "a child, not his primary heir",
           "b_xishouxiang": "his primary heir"})
    check("1.20 path ladder rows", len(rows("v17", "family_ladder")), 0)
    check("route lone barons", sorted((r["barony"], r["count"]) for r in rows("route", "lone_barons")),
          [("b_orange", 59988), ("b_yichun", 33578931)])
    check("1.20 path lone barons", sorted((r["barony"], r["count"]) for r in rows("v17", "lone_barons")),
          [("b_yongfeng", 16832356)])
    for arm, want in (("route", 5), ("v17", 8)):
        out = subprocess.run([sys.executable, "-I", str(HERE / "count_foreign_barons.py"), str(TREE / f"{arm}.ck3")],
                             capture_output=True, text=True).stdout.splitlines()[0]
        n = int(out.split(": ")[1].split()[0])
        check(f"{arm} foreign-baron count", n, want)
    for arm in ("route", "v17"):
        g = read_save(TREE / f"{arm}.ck3").gamestate
        pp, kc = people(g), contracts(g)
        check(f"{arm} titleless-vassal contracts", sum(1 for v, _lg in kc.values() if v in pp and not pp[v]["domain"]),
              0)
        lieges = {v: lg for v, lg in kc.values()}
        want = {"route": {62979: 59988, 71386: 33578931}, "v17": {114931: 16832356}}[arm]
        check(f"{arm} lone barons' lieges", {b: lieges.get(b) for b in want}, want)
    return 0


if __name__ == "__main__":
    sys.exit(main())
