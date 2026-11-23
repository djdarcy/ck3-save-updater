"""B2's check (goal 2026-11-22__18-03-08): R50's report names the same baronies, with the same old and new county,
as the S5 probe found by comparing titles before and after R50.

Reads two files and writes nothing:
  - an update report JSON (``--report`` of ``update`` on a 1.20 save); every ``baronies_moved`` list in it, the lines
    reading ``b_x: c_old -> c_new``;
  - the probe's output, ``python -I tests/one-offs/thinking/s5_r50_side.py ... > r50_side.txt``; its lines reading
    ``  b_x: county c_old -> c_new (...)``.

Prints both counts, whether the barony sets agree, and every barony whose counties differ. Exit 0 when they agree.

Usage: python -I tests/one-offs/b2_compare_baronies.py <report.json> <r50_side.txt>
"""
from __future__ import annotations

import json
import re
import sys


def report_moves(path: str) -> dict[str, str]:
    def walk(o):
        if isinstance(o, dict):
            if "baronies_moved" in o:
                yield from o["baronies_moved"]
            for v in o.values():
                yield from walk(v)
        elif isinstance(o, list):
            for v in o:
                yield from walk(v)
    with open(path, encoding="utf-8") as f:
        return dict(line.split(": ", 1) for line in walk(json.load(f)))


def probe_moves(path: str) -> dict[str, str]:
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s+(b_\w+): county (\w+) -> (\w+)", line)
            if m:
                out[m[1]] = f"{m[2]} -> {m[3]}"
    return out


def main(argv: list[str]) -> int:
    rep, pro = report_moves(argv[0]), probe_moves(argv[1])
    print(f"report: {len(rep)} baronies; probe: {len(pro)}")
    only_rep, only_pro = sorted(set(rep) - set(pro)), sorted(set(pro) - set(rep))
    differ = {k: (rep[k], pro[k]) for k in sorted(set(rep) & set(pro)) if rep[k] != pro[k]}
    if only_rep:
        print("only in the report:", ", ".join(only_rep))
    if only_pro:
        print("only in the probe:", ", ".join(only_pro))
    for k, (a, b) in differ.items():
        print(f"{k}: report {a}, probe {b}")
    agree = not (only_rep or only_pro or differ)
    print("agree" if agree else "DISAGREE")
    return 0 if agree else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
