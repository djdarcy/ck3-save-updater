"""identity_bisect: a batch's end-of-batch pair differs unexpectedly; which commit changed the output?

    python scripts/identity_bisect.py BASE                # every arm, over the commits BASE..HEAD
    python scripts/identity_bisect.py BASE route          # one arm
    python scripts/identity_bisect.py BASE --to 4a7132d   # over BASE..4a7132d
    python scripts/identity_bisect.py BASE --plan         # the commits and their package source; runs nothing

BASE is a commit whose output was right (usually the batch's start). Each commit of the range is exported (as
`identity.py --at` does) and its package source hashed the way identity hashes it (`tree_sha`: only the files that can
change what an update writes). Consecutive commits with the same source give the same bytes, so they are one state,
and a batch of probes, docs and tests between two rule changes costs nothing. Over the distinct states, a binary
search finds the first whose output differs from BASE's, running `update` only where no run is remembered (the record
is identity's own `runs.json`, so a result computed by `identity.py --at` is reused here, and the other way about).

It answers one commit. When a batch changed the output twice (once and back, or two changes), a binary search can
land on either: the states it ran are printed with their shas, so a second change shows as a state that differs
from its neighbour. `--all` runs every state instead (linear, each run once).

What it writes: exports and outputs under identity's work folder, and new entries in its runs.json. Never the
records (known.json, arms.toml): accepting a result stays with `identity.py --accept`.

Exit code: 0 when a commit was found (or every state matches BASE: then nothing changed the output); 2 when an arm
could not run.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import identity as I  # noqa: E402


def states(commits: list[str], folder: Path, export=None, tree=None) -> list[tuple[str, str, list[str]]]:
    """(first commit, its package source, the commits with that same source after it) for each run of commits."""
    export, tree = export or I.export, tree or I.tree_sha
    out: list[tuple[str, str, list[str]]] = []
    for c in commits:
        sha, root = export(c, folder)
        src = tree(root)
        if out and out[-1][1] == src:
            out[-1][2].append(sha)
        else:
            out.append((sha, src, []))
    return out


def result_at(commit: str, src: str, arm: I.Arm, folder: Path, spawn, run=None) -> tuple[str, bool, str]:
    """(output sha, remembered?, error) for one arm at one commit, from identity's record when it holds the run."""
    key = I.run_key(arm, src, None)
    seen = I.read_json(folder / "runs.json", {}).get(key)
    if seen:
        return seen["sha"], True, ""
    _, root = I.export(commit, folder)
    res = (run or I.run_arm)(arm, root, folder, commit, None, spawn)
    if res.error:
        return "-", False, res.error
    entry = {"arm": arm.name, "sha": res.sha, "said": res.said, "exit": res.exit, "wall": round(res.wall),
             "log": str(res.log), "commit": commit, "when": dt.datetime.now().isoformat("T", "seconds")}
    with I.exclusive_lock(folder / "runs.lock", timeout=30.0):
        I.write_json(folder / "runs.json", {**I.read_json(folder / "runs.json", {}), key: entry})
    return res.sha, False, ""


def bisect(base: str, todo: list[tuple[str, str, list[str]]], probe, every: bool = False):
    """Index into ``todo`` of the first state whose sha differs from ``base``'s (None when none does), and the
    {index: sha} of every state probed. ``probe(i)`` gives state i's sha (raises on an arm that could not run)."""
    seen: dict[int, str] = {}

    def at(i: int) -> str:
        if i not in seen:
            seen[i] = probe(i)
        return seen[i]
    if every:
        first = next((i for i in range(len(todo)) if at(i) != base), None)
        return first, seen
    lo, hi = 0, len(todo) - 1
    if not todo or at(hi) == base:
        return None, seen
    while lo < hi:
        mid = (lo + hi) // 2
        if at(mid) != base:
            hi = mid
        else:
            lo = mid + 1
    return lo, seen


def main(argv: list[str] | None = None, spawn=None) -> int:
    import subprocess
    spawn = spawn or subprocess.run
    ap = argparse.ArgumentParser(prog="identity_bisect.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("base", help="a commit whose output was right")
    ap.add_argument("arms", nargs="*", help="the arms (default: all)")
    ap.add_argument("--to", default="HEAD", help="the last commit of the range (default HEAD)")
    ap.add_argument("--all", action="store_true", help="run every state, not a binary search")
    ap.add_argument("--plan", action="store_true", help="show the commits grouped by package source; run nothing")
    ap.add_argument("--records", help="identity's records folder (arms.toml)")
    ap.add_argument("--dir", help="identity's work folder")
    a = ap.parse_args(argv)
    folder = Path(a.dir or os.environ.get("CK3_IDENTITY_DIR") or I.REPO / "private" / "data" / "identity")
    records = Path(a.records or os.environ.get("CK3_IDENTITY_RECORDS") or I.REPO / "private" / "claude" / "identity")
    arms = [arm for arm in I.read_arms(records) if not a.arms or arm.name in a.arms]
    if not arms:
        raise SystemExit(f"no arm named {', '.join(a.arms)}")
    commits = I.git("rev-list", "--reverse", f"{a.base}..{a.to}").split()
    if not commits:
        print(f"no commits in {a.base}..{a.to}")
        return 0
    base_sha, base_root = I.export(a.base, folder)
    base_src = I.tree_sha(base_root)
    todo = states(commits, folder)
    print(f"{len(commits)} commit(s) after {base_sha}, {len(todo)} package state(s):")
    for first, src, same in todo:
        tail = f" (+{len(same)} with the same source: {' '.join(same)})" if same else ""
        print(f"    {first}  source {src[:12]}{' = BASE' if src == base_src else ''}{tail}")
    if a.plan:
        return 0
    worst = 0
    for arm in arms:
        want, _, err = result_at(base_sha, base_src, arm, folder, spawn)
        if err:
            print(f"{arm.name}: BASE {base_sha} could not run: {err}")
            worst = 2
            continue

        def probe(i: int) -> str:
            sha, remembered, e = result_at(todo[i][0], todo[i][1], arm, folder, spawn)
            if e:
                raise RuntimeError(f"{todo[i][0]}: {e}")
            print(f"    {arm.name} at {todo[i][0]}: {sha}{'  (remembered)' if remembered else ''}", flush=True)
            return sha
        print(f"{arm.name}: BASE {base_sha} gives {want}")
        try:
            first, seen = bisect(want, todo, probe, a.all)
        except RuntimeError as e:
            print(f"{arm.name}: could not run: {e}")
            worst = 2
            continue
        if first is None:
            print(f"{arm.name}: every state gives BASE's output: no commit in the range changed it")
        else:
            c = todo[first][0]
            print(f"{arm.name}: first differs at {c} ({seen[first]} where BASE gives {want}): "
                  f"{I.git('log', '-1', '--format=%s', c)}")
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
