#!/usr/bin/env python3
"""Find, and optionally rewrite, references to commits whose hashes a history rewrite changed.

After `git filter-repo` (or filter-branch, or a rebase) gives commits new hashes, every place that cites an old
hash -- a CHANGELOG compare link, a checklist, a postmortem, a vault note -- points at a commit the new history no
longer has. This script reads one or more old->new maps (filter-repo's `.git/filter-repo/commit-map` format: one
`old new` pair per line; extra columns and `#` comments are ignored; several maps are composed in the order given),
scans text files for hex tokens of 7 to 40 characters, and reports each one that is a prefix of exactly one mapped
old commit. With --apply it rewrites those tokens in place, each to the new commit's hash at the token's own length
(lengthened only when --new-repo shows that prefix is ambiguous in the new history), and writes a JSON record of
every edit so it can be reviewed or reverted.

It never guesses: a token that prefixes two or more mapped commits is reported as ambiguous and left alone, and a
token that names no mapped commit is not touched. Read the report before --apply -- a hex string that merely looks
like a commit prefix (a sha256 fragment, say) is shown with its line so a person can exclude it.

Usage:
  rewrite_hash_refs.py --map commit-map.txt [--map resign-map.txt] [PATH ...]           # report
  rewrite_hash_refs.py --map ... --apply --record edits.json [PATH ...]                  # rewrite
Options:
  --include GLOB / --exclude GLOB   filter files (repeatable; matched against the path relative to each root)
  --living-only                     skip dated documents (file names starting YYYY-MM-DD__), which some vaults
                                    treat as immutable records; resolve their hashes through the map instead
  --new-repo PATH                   a checkout of the rewritten repo, to keep each rewritten prefix unique
  --min-len N                       shortest token considered (default 7)
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

TOKEN = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{7,40}(?![0-9a-fA-F])")
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}__")
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv"}


def read_map(path: Path) -> dict[str, str]:
    """old -> new from one map file; identity rows and the filter-repo header are skipped."""
    out = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 2 or line.lstrip().startswith("#") or not re.fullmatch(r"[0-9a-f]{40}", parts[0]):
            continue
        out[parts[0]] = parts[1]
    return out


def compose(maps: list[dict[str, str]]) -> dict[str, str]:
    """Apply the maps in order: an old hash follows each map that knows its current value."""
    final: dict[str, str] = {}
    for old in maps[0] if maps else {}:
        cur = old
        for m in maps:
            cur = m.get(cur, cur)
        if cur != old:
            final[old] = cur
    # a later map's key is an earlier map's output (an intermediate hash) unless no earlier map produced it; only a
    # key no earlier map produced is a real old commit that only the later step changed
    produced = set()
    for i, m in enumerate(maps[1:], start=1):
        produced |= set(maps[i - 1].values())
        for old, new in m.items():
            if old not in final and old not in produced and all(old not in p for p in maps[:i]) and old != new:
                final[old] = new
    return final


def new_commits(repo: Path | None) -> list[str]:
    if repo is None:
        return []
    r = subprocess.run(["git", "-C", str(repo), "rev-list", "--all"], capture_output=True, text=True)
    return r.stdout.split()


def unique_prefix(full: str, length: int, population: list[str]) -> str:
    """full[:length], lengthened until no other commit in population shares it."""
    n = length
    while n < 40 and sum(1 for c in population if c.startswith(full[:n])) > 1:
        n += 1
    return full[:n]


def files(roots: list[Path], include: list[str], exclude: list[str], living_only: bool):
    for root in roots:
        if root.is_file():
            yield root, root.name
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
                continue
            rel = p.relative_to(root).as_posix()
            if include and not any(fnmatch.fnmatch(rel, g) for g in include):
                continue
            if any(fnmatch.fnmatch(rel, g) for g in exclude):
                continue
            if living_only and DATED.match(p.name):
                continue
            yield p, rel


def scan(text: str, final: dict[str, str], olds: list[str], min_len: int):
    """(start, end, token, old, status) for each token naming a mapped commit."""
    for m in TOKEN.finditer(text):
        tok = m.group(0)
        if len(tok) < min_len:
            continue
        hits = [o for o in olds if o.startswith(tok)]
        if not hits:
            continue
        yield m.start(), m.end(), tok, (hits[0] if len(hits) == 1 else None), ("unique" if len(hits) == 1 else "ambiguous")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="*", default=["."])
    ap.add_argument("--map", action="append", required=True, help="old->new map file; repeat to compose in order")
    ap.add_argument("--include", action="append", default=[])
    ap.add_argument("--exclude", action="append", default=[])
    ap.add_argument("--living-only", action="store_true")
    ap.add_argument("--new-repo", type=Path)
    ap.add_argument("--min-len", type=int, default=7)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--record", type=Path, help="JSON record of every edit (written with --apply)")
    a = ap.parse_args(argv)

    final = compose([read_map(Path(m)) for m in a.map])
    olds = sorted(final)
    population = new_commits(a.new_repo)
    edits, ambiguous, nfiles = [], 0, 0
    # the maps hold old hashes on purpose (they are how an old hash is resolved); never rewrite them, nor a file
    # whose name says it is a commit map
    guarded = {Path(m).resolve() for m in a.map}
    for path, rel in files([Path(p) for p in a.paths], a.include, a.exclude, a.living_only):
        if path.resolve() in guarded or "commit-map" in path.name:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue                                    # binary or unreadable: never edited
        found = list(scan(text, final, olds, a.min_len))
        if not found:
            continue
        nfiles += 1
        out, last = [], 0
        for start, end, tok, old, status in found:
            line_no = text.count("\n", 0, start) + 1
            line = text[text.rfind("\n", 0, start) + 1:text.find("\n", end) if text.find("\n", end) != -1 else len(text)]
            if status == "ambiguous":
                ambiguous += 1
                print(f"{rel}:{line_no}: {tok} AMBIGUOUS (prefixes several rewritten commits; left alone) | {line.strip()[:120]}")
                continue
            new = unique_prefix(final[old], len(tok), population) if population else final[old][:len(tok)]
            print(f"{rel}:{line_no}: {tok} -> {new} | {line.strip()[:120]}")
            edits.append({"file": str(path), "line": line_no, "old": tok, "new": new, "commit_old": old,
                          "commit_new": final[old]})
            out.append(text[last:start]); out.append(new); last = end
        if a.apply and out:
            out.append(text[last:])
            path.write_text("".join(out), encoding="utf-8", newline="")
    verb = "rewrote" if a.apply else "would rewrite"
    print(f"\n{verb} {len(edits)} reference(s) in {nfiles} file(s); {ambiguous} ambiguous left alone; "
          f"{len(final)} commits in the composed map")
    if a.apply and a.record:
        a.record.write_text(json.dumps(edits, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
