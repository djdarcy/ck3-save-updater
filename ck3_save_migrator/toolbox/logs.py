"""logs: what the game's logs say, folded into families, compared between two runs, or read as a script's listing.

    python -m ck3_save_migrator.toolbox.logs error.log                         # the largest families
    python -m ck3_save_migrator.toolbox.logs base/error.log test/error.log     # new, gone, and changed families
    python -m ck3_save_migrator.toolbox.logs a.log b.log --until 20:19:41 --grep "Unexpected token"
    python -m ck3_save_migrator.toolbox.logs debug.log --listing E18           # what a listing script logged

The question it answers is "what does the game say about this save, and what changed since the last run?". 14 one-off
scripts asked it (the questions pass, 2026-11-27), each with its own way of folding a line, so two of them could not be
compared with each other.

A *family* is a timestamped line with its timestamp dropped, the source location (``[pdx_entity.cpp:123]``) written
``[src]``, every quoted text written ``'X'``, the word after a few known prefixes (``Unexpected token:``, ``key
reference``, ``on action``, ``template``, ``culture``) written ``W``, and every number or hex value written ``N``, cut
to 160 characters: errorlog_families.py's rules, kept as they were so its counts carry over. Lines without a timestamp
(a stack, a continuation) are not counted.

Two logs: the families new in the second, gone from it, and those whose count changed by more than 5% (and by more
than 2). ``--until HH:MM:SS`` stops reading the second log at that time, so a load is compared with a load before play
began logging.

``--listing TAG``: a listing script (one that makes the game log each object it finds) writes a line ending
``TAG KIND`` (``E18 VASSAL``) and, on the next line, the object's scope, ``... weak (Character - 68823)``, or for a
title ``(Internal ID: 21042 - Internal Key: x_c_nf_1394) weak (Landed_title - 21042)``. Prints how many objects of
each kind and type were listed, and whether ``TAG END`` was seen; ``--json`` writes the ids.

Read-only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

STAMP = re.compile(r"^\[\d\d:\d\d:\d\d\]")
NUM = re.compile(r"\b0x[0-9a-fA-F]+\b|-?\d+(?:\.\d+)?")
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
WORD_AFTER = re.compile(r"(Unexpected token: |key reference |on action |template |culture )[\w.:\-]+")
SOURCE = re.compile(r"\[[\w./\\]+\.cpp:\d+\]")
WIDTH = 160
SCOPE = re.compile(r"weak \((\w+) - (\d+)\)")
KEY = re.compile(r"Internal Key: ([^\s)]+)\)")


def fold(line: str) -> str | None:
    """A line's family; None for a line without a timestamp."""
    if not STAMP.match(line):
        return None
    s = STAMP.sub("", line)
    s = SOURCE.sub("[src]", s)
    s = QUOTED.sub("'X'", s)
    s = WORD_AFTER.sub(lambda m: m.group(1) + "W", s)
    s = NUM.sub("N", s)
    return s.strip()[:WIDTH]


def families(path: Path, until: str | None = None) -> Counter:
    """family -> lines, for one log; ``until`` (HH:MM:SS) stops at the first line stamped after it."""
    c: Counter = Counter()
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if until and STAMP.match(line) and line[1:9] > until:
            break
        f = fold(line)
        if f is not None:
            c[f] += 1
    return c


def compare(a: Counter, b: Counter) -> tuple[list, list, list]:
    """(new in b, gone from b, changed): (family, count) pairs, the largest first; changed as (family, a, b), by the
    size of the change. A change counts when it is more than 5% of a's count and more than 2 lines."""
    new = sorted(((k, n) for k, n in b.items() if k not in a), key=lambda x: (-x[1], x[0]))
    gone = sorted(((k, n) for k, n in a.items() if k not in b), key=lambda x: (-x[1], x[0]))
    changed = sorted(((k, a[k], b[k]) for k in a.keys() & b.keys() if abs(b[k] - a[k]) > max(2, a[k] * 0.05)),
                     key=lambda x: (-abs(x[2] - x[1]), x[0]))
    return new, gone, changed


def listing(path: Path, tag: str) -> tuple[dict[str, list[dict]], bool]:
    """(kind -> the listed objects, each {"type", "id"[, "key"]}; whether ``TAG END`` was seen). The object's scope is
    read from the line after its marker; a marker with no readable scope after it is listed with id "?"."""
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    marker = re.compile(re.escape(tag) + r" (\w+)\s*!?\s*$")
    out: dict[str, list[dict]] = {}
    ended = False
    for i, ln in enumerate(lines):
        m = marker.search(ln)
        if not m:
            continue
        kind = m.group(1)
        if kind == "END":
            ended = True
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        s = SCOPE.search(nxt)
        obj = {"type": s.group(1), "id": s.group(2)} if s else {"type": "?", "id": "?"}
        if (k := KEY.search(nxt)):
            obj["key"] = k.group(1)
        out.setdefault(kind, []).append(obj)
    return out, ended


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="logs", description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("logs", nargs="+", type=Path, help="one log (its families) or two (the second against the first)")
    ap.add_argument("--until", metavar="HH:MM:SS", help="read the second log only up to this time")
    ap.add_argument("--grep", metavar="REGEX", help="only the families matching this (case ignored)")
    ap.add_argument("--top", type=int, default=30, help="families shown per list (default 30)")
    ap.add_argument("--listing", metavar="TAG", help="read the objects a listing script logged under TAG")
    ap.add_argument("--json", type=Path, help="also write the result as JSON")
    a = ap.parse_args(argv)
    if len(a.logs) > 2 or (a.listing and len(a.logs) != 1):
        ap.error("give one log, or two to compare (--listing takes one)")
    for p in a.logs:
        if not p.is_file():
            print(f"logs: no such file: {p}", file=sys.stderr)
            return 2
    keep = (lambda k: re.search(a.grep, k, re.I) is not None) if a.grep else (lambda k: True)
    if a.listing:
        found, ended = listing(a.logs[0], a.listing)
        total = sum(len(v) for v in found.values())
        print(f"{a.logs[0]}: {total:,} object(s) listed under {a.listing}; "
              f"{a.listing} END {'seen' if ended else 'NOT seen (the listing may have stopped early)'}")
        for kind, objs in sorted(found.items()):
            types = Counter(o["type"] for o in objs)
            unread = sum(1 for o in objs if o["id"] == "?")
            print(f"  {kind}: {len(objs):,} ({', '.join(f'{t} {n:,}' for t, n in types.most_common())})"
                  + (f"; {unread:,} with no readable scope" if unread else ""))
        result: dict = {"listing": found, "ended": ended}
    elif len(a.logs) == 1:
        fams = families(a.logs[0])
        print(f"{a.logs[0]}: {sum(fams.values()):,} lines in {len(fams):,} families")
        for k, n in [(k, n) for k, n in fams.most_common() if keep(k)][:a.top]:
            print(f"  {n:>7,}  {k}")
        result = {"families": dict(fams)}
    else:
        fa, fb = families(a.logs[0]), families(a.logs[1], a.until)
        print(f"{a.logs[0]}: {sum(fa.values()):,} lines in {len(fa):,} families\n"
              f"{a.logs[1]}: {sum(fb.values()):,} lines in {len(fb):,} families"
              + (f" (read up to {a.until})" if a.until else ""))
        new, gone, changed = compare(fa, fb)
        new, gone, changed = ([x for x in lst if keep(x[0])] for lst in (new, gone, changed))
        for title, rows in ((f"new in the second ({len(new):,})", new), (f"gone from the second ({len(gone):,})", gone)):
            print(f"\n{title}:")
            for k, n in rows[:a.top]:
                print(f"  {n:>7,}  {k}")
        print(f"\ncount changed by more than 5% ({len(changed):,}):")
        for k, x, y in changed[:a.top]:
            print(f"  {x:>7,} -> {y:<7,} {k}")
        result = {"new": new, "gone": gone, "changed": changed}
    if a.json:
        a.json.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"\nwritten: {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
