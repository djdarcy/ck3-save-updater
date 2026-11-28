"""databases: how many entries each database holds in each save, and which fields its entries carry.

    python -m ck3_save_migrator.toolbox.databases fresh=New.ck3 conv=Converted.ck3 ours=Ours.ck3
    python -m ck3_save_migrator.toolbox.databases a.ck3 b.ck3 --only-diff 2
    python -m ck3_save_migrator.toolbox.databases a.ck3 b.ck3 --fields living
    python -m ck3_save_migrator.toolbox.databases a.ck3 b.ck3 --json out.json

The question it answers is "what kinds of thing does one save have that another lacks, and in what numbers?": a new
game against a converted one, our output against the game's re-save of it, a soak's start against its end. 13 one-off
scripts asked it (the questions pass, 2026-11-27), and a dozen more asked it of one database.

A *database* is a top-level section with entries (``living``), or a named child of one with entries
(``faiths/database``, ``vassal_contracts/active``). The list and the counts come from the vendored savediff
(``database_paths``, ``field_coverage``), the same reading the shipped field baselines are built with, so a count here
is the count lint's carried-fields check works from. A database is listed if any save given holds it with at least
``--min-entries`` entries (default 1); a save without it shows ``-``, which is not the same as 0.

``--only-diff R`` keeps the rows where the largest count is more than R times the smallest (a missing database counts
as 0, and always differs). ``--fields DB`` prints, for one database, the share of entries carrying each field in each
save, and marks the fields whose shares differ by more than ``--field-gap`` (default 0.10).

Read-only. Any game version.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .._vendor.savediff import keys as K
from .._vendor.savediff import text as T
from . import saves as S

ABSENT = "-"


def counts(g: bytes, min_entries: int = 1) -> dict[str, int]:
    """database path -> its entry count, for one gamestate."""
    idx = T.SectionIndex(g)
    out = {}
    for path in K.database_paths(g, idx, min_entries):
        n = K.field_coverage(g, idx, path)["entries"]
        if n:
            out[path] = n
    return out


def fields(g: bytes, path: str) -> tuple[int, dict[str, float]]:
    """(entries, field -> share of entries carrying it) for one database of one gamestate; (0, {}) when absent."""
    cov = K.field_coverage(g, T.SectionIndex(g), path)
    n = cov["entries"]
    return n, ({k: f["present"] / n for k, f in cov["fields"].items()} if n else {})


def differs(row: list[int | None], ratio: float) -> bool:
    """A row differs when a save lacks the database, or the largest count is more than ``ratio`` times the
    smallest."""
    vals = [v or 0 for v in row]
    lo, hi = min(vals), max(vals)
    return lo == 0 and hi > 0 or (lo > 0 and hi > ratio * lo)


def count_table(labels: list[str], per_save: list[dict[str, int]], only_diff: float | None) -> tuple[list, list]:
    """(rows, marks): one row per database, sorted by path; a mark where the row differs (ratio 1 when no
    --only-diff is given, so any difference is marked)."""
    rows, marks = [], []
    for path in sorted({p for c in per_save for p in c}):
        row = [c.get(path) for c in per_save]
        d = differs(row, only_diff if only_diff is not None else 1.0)
        if only_diff is not None and not d:
            continue
        rows.append([path] + [ABSENT if v is None else str(v) for v in row])
        marks.append(d)
    return rows, marks


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="databases", description="Entries per database, and fields per database, "
                                 "across saves (oldest first). Read-only.")
    ap.add_argument("saves", nargs="+", help="label=path, a path, or @name from the saves file")
    ap.add_argument("--saves-file", help="a TOML file of [saves] name = path (default: $CK3_SAVES_FILE)")
    ap.add_argument("--min-entries", type=int, default=1, help="list a database only with at least this many entries "
                    "in some save (default 1)")
    ap.add_argument("--only-diff", type=float, metavar="RATIO",
                    help="only the databases whose largest count is more than RATIO times the smallest")
    ap.add_argument("--fields", metavar="DATABASE", help="the share of entries carrying each field, for one database")
    ap.add_argument("--field-gap", type=float, default=0.10, help="mark a field whose shares differ by more than "
                    "this (default 0.10)")
    ap.add_argument("--json", type=Path, help="also write the counts (and the fields, with --fields) as JSON")
    a = ap.parse_args(argv)
    if a.only_diff is not None and a.only_diff < 1:
        ap.error("--only-diff is a ratio of at least 1")
    try:
        opened = [S.open_save(label, path) for label, path in S.parse(a.saves, S.read_names(a.saves_file))]
    except S.SavesError as e:
        print(f"databases: {e}", file=sys.stderr)
        return 2
    labels = [s.label for s in opened]
    for s in opened:
        print(f"{s.label}: {s.path}  (version {s.version or '?'}, date {s.date or '?'})")
    print()
    report: dict = {"saves": {s.label: str(s.path) for s in opened}}
    if a.fields:
        per = [fields(s.gamestate, a.fields) for s in opened]
        names = sorted({k for _, f in per for k in f})
        rows, marks = [["(entries)"] + [str(n) if n else ABSENT for n, _ in per]], [False]
        for k in names:
            shares = [f.get(k) if n else None for n, f in per]
            got = [x for x in shares if x is not None]
            vals = [0.0 if (x is None and n) else x for x, (n, _) in zip(shares, per)]
            rows.append([k] + [ABSENT if v is None else f"{v:.0%}" for v in vals])
            known = [v for v in vals if v is not None]
            marks.append(bool(known) and max(known) - min(known) > a.field_gap)
        print(f"fields of {a.fields} (share of entries carrying each; * where they differ by more than "
              f"{a.field_gap:.0%}):")
        print(S.table(["field"] + labels, rows, marks))
        report["fields"] = {a.fields: {lab: {"entries": n, "fields": f} for lab, (n, f) in zip(labels, per)}}
    else:
        per_save = [counts(s.gamestate, a.min_entries) for s in opened]
        rows, marks = count_table(labels, per_save, a.only_diff)
        print(f"entries per database ({len(rows)} database(s); * where the counts differ"
              + (f" by more than {a.only_diff:g} times" if a.only_diff is not None else "") + "; - = none in that save):")
        print(S.table(["database"] + labels, rows, marks))
        report["databases"] = {lab: c for lab, c in zip(labels, per_save)}
    if a.json:
        a.json.write_text(json.dumps(report, indent=1, sort_keys=True), encoding="utf-8")
        print(f"\nwritten: {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
