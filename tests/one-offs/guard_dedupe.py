"""Deduplicate the autosave-guard copies under private/data/runs (djdarcy, 2026-11-22 20:3x: direct delete after
verification; the director's design, relayed 20:2x).

261 guard files were 11 distinct contents (tests/one-offs/guard_inventory.py, 2026-11-22). This keeps one copy of each
content in a store, private/data/autosave-guard-store/<sha256>.ck3, writes a MANIFEST.json in every guard folder
naming each file it held and where its content now is, and deletes a duplicate only after hashing it again and
finding it equal to the store copy (which is hashed again too). It never reads or writes outside the runs folder, the
store and the R: copy it checks; the game's own save folder is not touched.

    python -I tests/one-offs/guard_dedupe.py check-r   # every distinct content has a copy under R: (read-only)
    python -I tests/one-offs/guard_dedupe.py plan      # what apply would do (read-only)
    python -I tests/one-offs/guard_dedupe.py apply     # move one copy per content to the store, manifest, delete

`apply` refuses unless `check-r` passes in the same run, and stops at the first file whose hash does not match, or
that is not a plain file inside the runs folder. Linked folders and files (symlinks, junctions) are never walked, moved
or deleted, and a link anywhere under a walked root (or the root itself a link) stops the run before anything
changes, naming the links (2026-11-25: os.walk descends junctions by default; 2026-11-26, the safedel session: never
skip a part quietly).

The R: backup gets the same treatment once C: is done (djdarcy, 2026-11-22: "after you're certain we didn't lose at
least one original backup we can then also apply the same concept on our R:\\ drive"), with the check turned round:
each content must already be in C:'s store, hashed again, before anything on R: is deleted.

    python -I tests/one-offs/guard_dedupe.py apply-r   # R:'s runs, R:'s own store, checked against C:'s store
"""
import hashlib
import json
import os
import stat
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "private" / "data" / "runs"
STORE = ROOT / "private" / "data" / "autosave-guard-store"
R_RUNS = Path(r"R:\code\ck3-save-migrator\private\data\runs")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def linked(p: Path) -> bool:
    """A symlink, a junction or any other reparse point (a OneDrive placeholder, an app alias, a WSL link); and a path
    that cannot be read. os.walk descends a junction even with followlinks=False (it tests is_symlink, false for a
    junction; observed on 3.12, 2026-11-25), so every walk here refuses a tree that holds one: nothing reached through
    a link is copied, moved or deleted, and nothing is skipped quietly (the safedel session, 2026-11-26). Read with
    os.lstat, on every supported Python (Path.is_junction is 3.12+; it failed CI's 3.11 job, E48). The same body is in
    docs_guard.py and guard_dedupe.py; tests/test_guard_dedupe_safety.py pins the two equal."""
    try:
        st = os.lstat(p)
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


class Linked(Exception):
    """A link under (or at) the walked root: the run stops before anything is moved or deleted."""


def walk(root: Path) -> list[tuple[Path, list[str]]]:
    """[(folder, its files)] under ``root``, walked whole before anything is done. ``root`` itself a link, or any
    link under it, raises Linked naming them: the dedupe covers the whole tree or does nothing, and never skips a part
    quietly (the safedel session, 2026-11-26)."""
    if linked(root):
        raise Linked(f"{root} is itself a link (a junction, symlink or other reparse point)")
    out, skipped = [], []
    for dirpath, dirs, files in os.walk(root):
        here = Path(dirpath)
        skipped += [str(here / d) for d in dirs if linked(here / d)]
        dirs[:] = [d for d in dirs if not linked(here / d)]
        skipped += [str(here / f) for f in files if linked(here / f)]
        out.append((here, [f for f in files if not linked(here / f)]))
    if skipped:
        raise Linked(f"{len(skipped)} linked path(s) under {root}: {', '.join(skipped[:10])}"
                     f"{' ...' if len(skipped) > 10 else ''}")
    return out


def guard_files() -> list[Path]:
    out = []
    for here, files in walk(RUNS):
        if here.name == "autosave-guard":
            out.extend(here / f for f in files if f != "MANIFEST.json")
    return sorted(out)


def inside(p: Path, root: Path) -> bool:
    try:
        p.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def by_content() -> dict[str, list[tuple[Path, os.stat_result]]]:
    groups = defaultdict(list)
    for p in guard_files():
        groups[sha256(p)].append((p, p.stat()))
    for k in groups:
        groups[k].sort(key=lambda t: (t[1].st_mtime, str(t[0])))     # the oldest copy is the one kept
    return groups


def check_r(groups) -> bool:
    """Each content has a copy under R: with the same size and sha256 (same-size R: guard files hashed until found)."""
    if not R_RUNS.is_dir():
        print(f"R: copy not found at {R_RUNS}")
        return False
    sized = defaultdict(list)
    for here, files in walk(R_RUNS):
        if here.name == "autosave-guard":
            for f in files:
                p = here / f
                sized[p.stat().st_size].append(p)
    ok = True
    for sha, copies in groups.items():
        size = copies[0][1].st_size
        hit = next((p for p in sized.get(size, []) if sha256(p) == sha), None)
        print(f"  {sha[:16]} {size:>12,} x{len(copies):<3} R: {'yes ' + str(hit.relative_to(R_RUNS)) if hit else 'NO'}")
        ok &= hit is not None
    return ok


def check_c_store(groups) -> bool:
    """For the R: pass: each content R: holds is already in C:'s store under its sha256, and hashes to it."""
    c_store = ROOT / "private" / "data" / "autosave-guard-store"
    ok = True
    for sha, copies in groups.items():
        p = c_store / f"{sha}.ck3"
        good = p.is_file() and sha256(p) == sha
        print(f"  {sha[:16]} {copies[0][1].st_size:>12,} x{len(copies):<3} C: store {'yes' if good else 'NO'}")
        ok &= good
    return ok


def main() -> int:
    """The run; a link anywhere it would walk stops it before anything is moved or deleted (every walk comes first)."""
    try:
        return _run()
    except Linked as exc:
        print(f"STOP: {exc}. The dedupe covers the whole tree or does nothing; nothing was moved or deleted")
        return 1


def _run() -> int:
    global RUNS, STORE, ROOT
    mode = sys.argv[1] if len(sys.argv) > 1 else "plan"
    t0 = time.time()
    if mode == "apply-r":
        RUNS, STORE = R_RUNS, R_RUNS.parent / "autosave-guard-store"
        groups = by_content()
        print(f"R: {sum(len(v) for v in groups.values())} guard files, {len(groups)} distinct contents")
        if not check_c_store(groups):
            print("C:'s store does not hold every content R: has; nothing changed")
            return 1
        ROOT = R_RUNS.parents[2]                      # the store path in R:'s manifests is relative to R:'s repo
        mode = "apply-checked"
    else:
        groups = by_content()
    n = sum(len(v) for v in groups.values())
    dup_bytes = sum(c[1].st_size for v in groups.values() for c in v[1:])
    print(f"{n} guard files, {len(groups)} distinct contents; duplicates {dup_bytes / 1e9:.2f} GB")
    if mode == "plan":
        for sha, copies in groups.items():
            print(f"  keep {sha[:16]} from {copies[0][0].relative_to(RUNS)}; delete {len(copies) - 1}")
        return 0
    if mode not in ("check-r", "apply", "apply-checked"):
        print("modes: check-r, plan, apply, apply-r")
        return 2
    if mode != "apply-checked":
        print("R: check:")
        if not check_r(groups):
            print("R: does not hold every content; nothing changed")
            return 1
    if mode == "check-r":
        return 0
    # apply: the store first, one copy per content, moved (same volume: no copy, timestamps kept)
    STORE.mkdir(parents=True, exist_ok=True)
    stored = {}
    for sha, copies in groups.items():
        dest = STORE / f"{sha}.ck3"
        if dest.exists():
            if sha256(dest) != sha:
                print(f"STOP: {dest} exists with another content")
                return 1
        else:
            src = copies[0][0]
            if not inside(src, RUNS) or linked(src):        # an explicit stop: an assert vanishes under python -O
                print(f"STOP: {src} is not a plain file inside {RUNS}; nothing more moved")
                return 1
            os.rename(src, dest)
            if sha256(dest) != sha:
                print(f"STOP: {dest} does not hash to {sha} after the move")
                return 1
        stored[sha] = dest
    # the manifests: every file each guard folder held, with its content's place in the store
    folders = defaultdict(list)
    for sha, copies in groups.items():
        for p, st in copies:
            folders[p.parent].append({"name": p.name, "sha256": sha, "size": st.st_size, "mtime": st.st_mtime,
                                      "store": str(stored[sha].relative_to(ROOT))})
    for folder, rows in folders.items():
        (folder / "MANIFEST.json").write_text(json.dumps(
            {"note": "autosave guard copies deduplicated 2026-11-22: each file's content is in the store path",
             "files": sorted(rows, key=lambda r: r["name"])}, indent=1), encoding="utf-8")
    # the duplicates: hashed again, against the store copy hashed again, then deleted
    freed = deleted = 0
    for sha, copies in groups.items():
        store_sha = sha256(stored[sha])
        for p, st in copies:
            if not p.exists():
                continue                                    # the copy moved into the store
            if not inside(p, RUNS) or p.parent.name != "autosave-guard" or linked(p):
                print(f"STOP: {p} is not a plain guard file inside {RUNS}; left in place, nothing more deleted")
                return 1
            if store_sha != sha or sha256(p) != store_sha:
                print(f"STOP: {p} does not match its store copy; left in place")
                return 1
            os.remove(p)
            freed += st.st_size
            deleted += 1
    print(f"stored {len(stored)}, manifests {len(folders)}, deleted {deleted}, freed {freed / 1e9:.2f} GB "
          f"in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
