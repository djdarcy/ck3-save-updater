"""identity: does the tool still write the same bytes? Run `update` on a fixed set of saves, side by side, and compare
each output's sha256 with the last one accepted.

Every unit of work on the rules ends with this question, and it was typed by hand each time: two `update` runs of
about 13 minutes on the founding campaign (the route from 1.8.1, and the 1.20 path), their hashes compared by eye
with the last known pair (2026-11-24: 117 such commands in eight days). This script is that check:

    python scripts/identity.py                    # every arm, in parallel, on the working tree
    python scripts/identity.py route              # only the arms named
    python scripts/identity.py --at 4298ad6       # the tool as it was at a commit (an export; never the live tree)
    python scripts/identity.py --tree <folder>    # the package in another folder (a copy with one change, say)
    python scripts/identity.py --wrap probe.py    # run `python probe.py update ...` instead (a script that wraps cli.main)
    python scripts/identity.py --accept "R54 keeps a re-tiered title's holder"     # make this result the known one
    python scripts/identity.py --list             # the arms, the known shas and their reasons; runs nothing
    python scripts/identity.py --needed           # can the files changed since HEAD change an output at all?
    python scripts/identity.py --needed 4298ad6   # ... since a commit; file by file, with the reason; runs nothing
    python scripts/identity.py route --checks unit.toml   # build, then run a unit's checks on it (scripts/checks.py)
    python scripts/identity.py route --build --checks unit.toml   # the same without lint: ~2.5 min sooner, no record

What it prints for each arm: the output's sha256 (first 16), a hash of what the tool printed (`said`: its lines with
times and full paths taken out, since a unit can change the report and leave the save alone), the tool's exit code,
the wall time, and `same` or `differs` against the known result, with both shas and the reason recorded when the
known one was accepted. When what was printed differs, the lines that changed are listed. When the save
differs, the rule lines of the tool's output that changed since the accepted run are listed, then the top-level
sections of the gamestate that differ from the accepted output's. A difference is reported, never repaired: the known sha changes only with --accept and a reason.

A run is remembered. The same package source, the same arm, the same input files and the same Python give the same
bytes, so a second ask for a result already computed answers from the record at once (`remembered`); --fresh runs it
again. This is what makes `--at <commit>` cheap: a commit's result is computed once. "The package source" is the
files that can change what an update writes, and the rule for that is in one place (`why_needed`, below): tests,
one-offs, docs and the changelog cannot; the tool's version file cannot (measured); a module the update imports,
the rules, the packs and the shipped game data can; a file the rule does not know is taken as able to. So a commit
of probes or docs answers `remembered` without a run, and `--needed` says so file by file before anything runs.

Proof of which code ran: before an arm runs, the package is imported the same way the run will import it, and the
run is refused unless `ck3_save_migrator.__file__` is under the tree asked for (2026-11-23: two baselines ran the
live tree by mistake; tests/one-offs/baseline_run.py is where that check comes from).

Two folders. **The records**, small text kept in git: `arms.toml` (what to run) and `known.json` (each accepted
result with its commit and its reason) -- default `private/claude/identity` in the vault, or $CK3_IDENTITY_RECORDS,
or --records. **The work**, large and not kept in git: the outputs, logs, exports, the accepted outputs and the record
of remembered runs -- default `private/data/identity`, or $CK3_IDENTITY_DIR, or --dir. (2026-11-25: both lived in
the work folder, which git ignores, so the accepted results existed only on one disk.) After `--accept`, commit
`known.json` in the vault.

The arms are in `<records>/arms.toml`:

    reference = "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
    args = ["--custom-faith-as", "faith", "--auto", "all", "--force"]

    [arm.route]
    input = "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"

    [arm.v17]
    input = "~/Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3"

An arm may give its own `reference` and `args`. Relative paths are from the repository root; `~` is the home folder.
The inputs are only read. `known.json` is written under the records folder (by --accept only); everything else under
the work folder.

Exit code: 0 when every arm matches its known sha; 1 when one differs or has no known sha yet; 2 when an arm could
not run or wrote no output.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from dazzle_filekit.locking import exclusive_lock
from dazzle_filekit.operations import atomic_write_json
from dazzle_filekit.verification import calculate_file_hash

import tomllib

REPO =Path(__file__).resolve().parents[1]
PACKAGE = "ck3_save_migrator"
RULE_LINE = re.compile(r"^\s*R\d+\b")


@dataclass(frozen=True)
class Arm:
    name: str
    input: Path
    reference: Path | None
    args: tuple[str, ...]


@dataclass
class Result:
    arm: str
    sha: str = "-"
    said: str = ""
    exit: int | None = None
    wall: float = 0.0
    remembered: bool = False
    error: str = ""
    log: Path | None = None
    imports: str = ""
    key: str = ""
    extra: dict = field(default_factory=dict)


# ----------------------------------------------------------------------------- reading the arms and the records
def resolve(text: str) -> Path:
    p = Path(os.path.expanduser(text))
    return p if p.is_absolute() else REPO / p


def read_arms(folder: Path) -> list[Arm]:
    path = folder / "arms.toml"
    if not path.is_file():
        raise SystemExit(f"no arms file: {path}\n(this script's docstring shows what goes in it)")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    arms = []
    for name, a in (data.get("arm") or {}).items():
        ref = a.get("reference", data.get("reference"))
        arms.append(Arm(name, resolve(a["input"]), resolve(ref) if ref else None,
                        tuple(a.get("args", data.get("args", ())))))
    if not arms:
        raise SystemExit(f"{path} names no arm ([arm.<name>] with input = ...)")
    return arms


def read_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, data, indent=1, sort_keys=True)       # dazzle-filekit: a torn record is never left


# ----------------------------------------------------------------------------- what identifies a run
def file_sha(path: Path) -> str:
    return calculate_file_hash(path, ["sha256"], buffer_size=1 << 20)["sha256"].lower()


# ---- which files can change what an update writes: the one place this rule lives ---------------------------------
# Outside the package, a change that cannot reach an update's output (anything else outside it is taken as needed).
OUTSIDE_NOT_NEEDED = ("tests/", "docs/", "private/", "scripts/", "CHANGELOG.md", "README.md", "ROADMAP.md",
                      "CONTRIBUTING.md", "AGENTS.md", "CLAUDE.md", ".github/")
# Inside the package. _version.py: measured 2026-11-24, no output carries the tool's version (0 matches in the
# gamestate and the header of the route's output; 4298ad6 at 0.6.100 and a03d52e at 0.6.101 gave the same two
# hashes), and every commit changes it, so counting it would make every commit need the pair.
VERSION_FILE = "_version.py"
# Package paths an update is believed never to load. Believed is not enough: each counts as not needed only while
# the import walk from the command's entry does not reach it (tools.py was on this list in the brief and the walk
# reaches it: a run patch's `tool =` builds its command with tools.script_command).
BELIEVED_UNUSED = ("toolbox/",)
# Folders loaded by name at run time (rules, patch packs, shipped game data), which no import statement shows.
ALWAYS_NEEDED = ("rules/", "packs/", "patches/", "game_data/")
ENTRY = "cli.py"


def imported_modules(root: Path) -> set[str]:
    """The package's ``.py`` files (package-relative, ``/``) reachable from the command's entry by import
    statements, read from the source (every ``import``, the ones inside functions included; nothing is run)."""
    import ast
    base = root / PACKAGE

    def to_file(dotted: list[str]) -> str | None:
        p = base.joinpath(*dotted)
        if p.with_suffix(".py").is_file():
            return p.with_suffix(".py").relative_to(base).as_posix()
        if (p / "__init__.py").is_file():
            return (p / "__init__.py").relative_to(base).as_posix()
        return None

    seen, todo = set(), [ENTRY]
    while todo:
        rel = todo.pop()
        if rel in seen:
            continue
        seen.add(rel)
        here = rel.split("/")[:-1]                      # the package the file is in
        try:
            tree = ast.parse((base / rel).read_bytes())
        except (SyntaxError, OSError):
            continue
        for node in ast.walk(tree):
            targets: list[list[str]] = []
            if isinstance(node, ast.ImportFrom):
                if node.level:
                    up = here[:len(here) - (node.level - 1)] if node.level > 1 else here
                    stem = up + (node.module.split(".") if node.module else [])
                elif node.module and node.module.split(".")[0] == PACKAGE:
                    stem = node.module.split(".")[1:]
                else:
                    continue
                targets = [stem] + [stem + [a.name] for a in node.names]
            elif isinstance(node, ast.Import):
                targets = [a.name.split(".")[1:] for a in node.names if a.name.split(".")[0] == PACKAGE]
            for t in targets:
                for n in range(len(t), -1, -1):         # x.y.z, and the packages above it (their __init__ runs too)
                    f = to_file(t[:n]) if n else "__init__.py"
                    if f and f not in seen:
                        todo.append(f)
    return seen


def why_needed(rel: str, reached: set[str]) -> str | None:
    """For a package-relative path: None when a change to it cannot change an update's output, else the reason
    the pair is needed."""
    if rel == VERSION_FILE or "__pycache__" in rel:
        return None
    if rel.startswith(ALWAYS_NEEDED):
        return "loaded by name at run time (rules, packs, patches, game data)"
    if rel in reached:
        return "the update imports it"
    if rel.startswith(BELIEVED_UNUSED):
        return None
    return "not known to this rule, so taken as needed"


def tree_sha(root: Path) -> str:
    """One hash of every file of the package under ``root`` that can change what an update writes (names and
    bytes): see ``why_needed``. Two trees with the same hash give the same bytes on the same inputs."""
    h = hashlib.sha256()
    base = root / PACKAGE
    reached = imported_modules(root)
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(base).as_posix()
        if p.is_file() and why_needed(rel, reached):
            h.update(rel.encode() + b"\0")
            h.update(file_sha(p).encode() + b"\n")
    return h.hexdigest()


def needed_report(changed: list[str], root: Path) -> tuple[bool, list[str]]:
    """(is the pair needed, one line per changed file saying why or why not), for repository-relative paths."""
    reached = imported_modules(root)
    lines, needed = [], False
    for f in sorted(set(changed)):
        f = f.replace("\\", "/")
        if f.startswith(PACKAGE + "/"):
            why = why_needed(f[len(PACKAGE) + 1:], reached)
        elif f.startswith(OUTSIDE_NOT_NEEDED):
            why = None
        else:
            why = "outside the package and not known to this rule, so taken as needed"
        needed = needed or bool(why)
        lines.append(f"  {'NEEDED    ' if why else 'not needed'}  {f}" + (f"  ({why})" if why else ""))
    return needed, lines


def run_key(arm: Arm, tree: str, wrap: Path | None) -> str:
    """The same key means the same bytes: the package source, the arm, its input files, the wrapper, the Python."""
    parts = [tree, arm.name, json.dumps(arm.args), file_sha(arm.input),
             file_sha(arm.reference) if arm.reference else "-", file_sha(wrap) if wrap else "-",
             ".".join(map(str, sys.version_info[:3]))]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:24]


# ----------------------------------------------------------------------------- the trees a run can use
def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True, text=True).stdout.strip()


def export(commit: str, folder: Path) -> tuple[str, Path]:
    """``commit``'s tree, exported once under ``folder``/exports/<sha>; (short sha, its root)."""
    sha = git("rev-parse", "--short=8", commit)
    dest = folder / "exports" / sha
    if not (dest / PACKAGE).is_dir():
        dest.mkdir(parents=True, exist_ok=True)
        arch = subprocess.run(["git", "-C", str(REPO), "archive", sha, PACKAGE], check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(dest)], input=arch, check=True)
    return sha, dest


def imported_from(root: Path, env: dict) -> str:
    """Where ``import ck3_save_migrator`` finds the package when run the way an arm runs."""
    return subprocess.run([sys.executable, "-c", f"import {PACKAGE} as m; print(m.__file__)"], cwd=root, env=env,
                          check=True, capture_output=True, text=True).stdout.strip()


# ----------------------------------------------------------------------------- one arm
def command(arm: Arm, out: Path, wrap: Path | None) -> list[str]:
    head = [sys.executable, str(wrap)] if wrap else [sys.executable, "-m", PACKAGE]
    cmd = [*head, "update", str(arm.input)]
    if arm.reference:
        cmd += ["--reference", str(arm.reference)]
    return [*cmd, *arm.args, "-o", str(out)]


def run_arm(arm: Arm, root: Path, folder: Path, tag: str, wrap: Path | None, spawn=subprocess.run) -> Result:
    """Run one arm with the package under ``root``; its output and log go under ``folder``/out/<tag>/."""
    res = Result(arm.name)
    for need in (arm.input, arm.reference):
        if need and not need.is_file():
            res.error = f"missing input: {need}"
            return res
    out_dir = folder / "out" / tag
    out_dir.mkdir(parents=True, exist_ok=True)
    out, res.log = out_dir / f"{arm.name}.ck3", out_dir / f"{arm.name}.log"
    if out.exists():
        out.unlink()                      # our own earlier output: a stale file must never be hashed as this run's
    env = dict(os.environ, PYTHONPATH=str(root), PYTHONUTF8="1")
    env.pop("CK3_REFERENCE_SAVE", None)   # the arm's --reference is the only reference
    res.imports = imported_from(root, env)
    if not Path(res.imports).resolve().is_relative_to(root.resolve()):
        res.error = f"REFUSED: the package would be imported from {res.imports}, not from {root}"
        return res
    t = time.perf_counter()
    with open(res.log, "wb") as log:
        res.exit = spawn(command(arm, out, wrap), cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    res.wall = time.perf_counter() - t
    res.said = said_sha(res.log)
    if out.is_file():
        res.sha = file_sha(out)[:16]
    else:
        res.error = f"no output written (exit {res.exit}); see {res.log}"
    return res


# ----------------------------------------------------------------------------- comparing with the known result
_VOLATILE = (
    (re.compile(r"\b\d[\d,]*(?:\.\d+)?\s?(?:ms|s|min)\b"), "<time>"),        # "in 4.4s", "13 min"
    (re.compile(r"[A-Za-z]:[\\/][^\s\"']*|(?<![\w.])/[\w.-]+(?:/[^\s\"']*)+"), "<path>"),
)


def said_lines(log: Path | None) -> list[str]:
    """What the tool printed, with the parts that differ from run to run for no reason of the rules (times, full
    paths) replaced, so two runs that said the same thing give the same lines."""
    if not log or not log.is_file():
        return []
    out = []
    for ln in log.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = ln.rstrip()
        for pat, to in _VOLATILE:
            ln = pat.sub(to, ln)
        out.append(ln)
    return out


def said_sha(log: Path | None) -> str:
    """One hash of what the tool printed (``said_lines``): a unit can change the report and leave the save alone
    (v0.6.101: the land check's line changed, both saves stayed byte-identical)."""
    return hashlib.sha256("\n".join(said_lines(log)).encode()).hexdigest()[:16]


def changed_lines(now: Path | None, accepted: Path | None, limit: int = 40) -> list[str]:
    """The lines the tool printed that differ between the accepted run and this one, as - and + lines."""
    a, b = said_lines(accepted), said_lines(now)
    if not a:
        return []
    gone, new = [ln for ln in a if ln not in b], [ln for ln in b if ln not in a]
    lines = [f"- {ln}" for ln in gone] + [f"+ {ln}" for ln in new]
    return lines[:limit] + ([f"... and {len(lines) - limit} more changed line(s)"] if len(lines) > limit else [])


_TOP_KEY = re.compile(rb"^([A-Za-z_][\w.]*)\s*=", re.M)


def top_sections(gamestate: bytes) -> dict[str, bytes]:
    """Each top-level section's bytes, by its key (a repeated key gets #2, #3 ...); the text before the first
    key is ``(head)``."""
    marks = [(m.start(), m.group(1).decode()) for m in _TOP_KEY.finditer(gamestate)]
    out, seen = {"(head)": gamestate[:marks[0][0]] if marks else gamestate}, {}
    for i, (start, key) in enumerate(marks):
        seen[key] = seen.get(key, 0) + 1
        name = key if seen[key] == 1 else f"{key}#{seen[key]}"
        out[name] = gamestate[start:marks[i + 1][0] if i + 1 < len(marks) else len(gamestate)]
    return out


def changed_sections(now: Path, accepted: Path, read=None) -> list[str]:
    """Which top-level sections of the gamestate differ between the accepted output and this one, with sizes."""
    if read is None:
        sys.path.insert(0, str(REPO))
        from ck3_save_migrator.savefile import read_save
        read = lambda p: read_save(p).gamestate     # noqa: E731
    a, b = top_sections(read(accepted)), top_sections(read(now))
    lines = []
    for name in sorted(set(a) | set(b)):
        if name not in b:
            lines.append(f"section {name}: gone ({len(a[name]):,} bytes before)")
        elif name not in a:
            lines.append(f"section {name}: new ({len(b[name]):,} bytes)")
        elif a[name] != b[name]:
            lines.append(f"section {name}: differs ({len(a[name]):,} -> {len(b[name]):,} bytes)")
    return lines or ["no top-level section of the gamestate differs: the difference is outside it (the header or "
                     "the archive)"]


def verdict(res: Result, known: dict) -> str:
    k = (known.get(res.arm) or [None])[-1]
    if res.error:
        return res.error
    if not k:
        return "no known sha yet (--accept \"<why>\" records this one)"
    where = f"{k['commit']}: {k['why']}"
    if k["sha"] != res.sha:
        return f"differs: now {res.sha}, known {k['sha']} ({where})"
    if k.get("exit") is not None and res.exit is not None and k["exit"] != res.exit:
        return f"the save is the same as known, the tool's exit code differs: now {res.exit}, known {k['exit']} ({where})"
    if k.get("said") and res.said and k["said"] != res.said:
        return f"the save is the same as known, what the tool printed differs ({where})"
    return f"same as known ({where})"


def error_lines(log: Path | None) -> list[str]:
    """The tool's own ERROR lines (lint's among them): a non-zero exit beside a hash is stated with its reason
    every time, never left to memory."""
    return [ln.strip() for ln in said_lines(log) if re.match(r"\s*ERROR\b", ln)]


# ----------------------------------------------------------------------------- the command
def run_checks(file: str, tag: str, records: Path, folder: Path, check_spawn) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import checks as C                                 # scripts/checks.py, beside this file
    print(f"checks: {file}", flush=True)
    return C.main([file, "--tag", tag, "--records", str(records), "--dir", str(folder)], spawn=check_spawn)


def build(a, arms: list[Arm], root: Path, folder: Path, records: Path, tag: str, wrap: Path | None, spawn,
          check_spawn) -> int:
    """--build: every arm with --no-lint into out/<tag>/, then the checks. No comparison and no record: a build's log
    has no lint lines, so its "said" is not the pair's, and its outputs are kept apart from the pair's (out/tree/)
    so a remembered pair result never points at a build's log. The save itself is the same bytes (measured
    2026-11-29 on the route: 8178724ad1545054 with lint and without; 532 s against 377 s)."""
    import dataclasses
    built = [dataclasses.replace(arm, args=(*arm.args, "--no-lint")) for arm in arms]
    print(f"building {len(built)} arm(s) without lint, into {folder / 'out' / tag}: "
          f"{', '.join(arm.name for arm in built)} ...", flush=True)
    worst = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs or len(built)) as pool:
        results = list(pool.map(lambda arm: run_arm(arm, root, folder, tag, wrap, spawn), built))
    for res in results:
        if res.error:
            worst = 2
            print(f"{res.arm:10s} NOT BUILT: {res.error}")
        else:
            print(f"{res.arm:10s} {res.sha:16s}  exit {res.exit}  {res.wall:.0f} s  "
                  f"{folder / 'out' / tag / (res.arm + '.ck3')}")
            for ln in dict.fromkeys(error_lines(res.log)):
                print(f"    exit {res.exit}: {ln[:230]}")
    if a.checks:
        if worst == 2:
            print("checks not run: an arm was not built")
        else:
            worst = max(worst, run_checks(a.checks, tag, records, folder, check_spawn))
    return worst


def main(argv: list[str] | None = None, spawn=subprocess.run, read=None, check_spawn=subprocess.run) -> int:
    """``spawn`` starts an arm's process, ``check_spawn`` a check's (--checks), and ``read`` returns a save's
    gamestate: all three are given by tests."""
    ap = argparse.ArgumentParser(prog="identity.py", description=__doc__.split("\n\n")[0],
                                 epilog="The docstring at the top of scripts/identity.py has the arms file and the rest.")
    ap.add_argument("arms", nargs="*", help="the arms to run (default: all)")
    ap.add_argument("--at", metavar="COMMIT", help="run the tool as it was at a commit (an export)")
    ap.add_argument("--tree", metavar="FOLDER", help="run the package found in another folder (a copy, an export)")
    ap.add_argument("--wrap", metavar="SCRIPT", help="run `python SCRIPT update ...` instead of the tool itself")
    ap.add_argument("--accept", metavar="WHY", help="record this result as the known one, with its reason")
    ap.add_argument("--fresh", action="store_true", help="run even when the result is remembered")
    ap.add_argument("--jobs", type=int, help="arms run at once (default: all of them)")
    ap.add_argument("--list", action="store_true", help="show the arms and the known shas; run nothing")
    ap.add_argument("--needed", nargs="?", const="HEAD", metavar="BASE",
                    help="say whether the files changed since BASE (default HEAD, with the uncommitted ones) can "
                         "change an update's output at all, file by file; run nothing")
    ap.add_argument("--build", action="store_true",
                    help="build the outputs for checks only: each arm with --no-lint (the same save, about 29%% "
                         "sooner on the route), into out/<tag>-build/, with no comparison and no record")
    ap.add_argument("--checks", metavar="FILE",
                    help="then run the read-only checks in FILE on the outputs just built (scripts/checks.py)")
    ap.add_argument("--records", help="the folder of arms.toml and known.json (kept in git)")
    ap.add_argument("--dir", help="the work folder: outputs, logs, exports, the record of runs")
    a = ap.parse_args(argv)

    folder = Path(a.dir or os.environ.get("CK3_IDENTITY_DIR") or REPO / "private" / "data" / "identity")
    records = Path(a.records or os.environ.get("CK3_IDENTITY_RECORDS") or REPO / "private" / "claude" / "identity")
    arms = read_arms(records)
    unknown = sorted(set(a.arms) - {arm.name for arm in arms})
    if unknown:
        raise SystemExit(f"no arm named {', '.join(unknown)} in {records / 'arms.toml'}")
    arms = [arm for arm in arms if not a.arms or arm.name in a.arms]
    known = read_json(records / "known.json", {})
    if a.list:
        for arm in arms:
            print(f"{arm.name}: {arm.input}")
            for k in known.get(arm.name, [])[-3:]:
                print(f"    {k['sha']}  {k['when']}  {k['commit']}: {k['why']}")
        return 0
    if a.needed:
        changed = git("diff", "--name-only", a.needed).splitlines() + git(
            "ls-files", "--others", "--exclude-standard").splitlines()
        needed, lines = needed_report([c for c in changed if c.strip()], REPO)
        print("\n".join(lines) or "  (nothing changed)")
        print(f"the pair is {'NEEDED' if needed else 'not needed'} for the changes since {a.needed}"
              + ("" if needed else ": none of these files can change what an update writes"))
        return 1 if needed else 0
    wrap = Path(a.wrap).resolve() if a.wrap else None
    if a.at and a.tree:
        raise SystemExit("--at or --tree, not both")
    if wrap and (a.at or a.tree):
        raise SystemExit("--wrap with --at or --tree is refused: a wrapper script puts the live tree first on its "
                         "own path")
    if a.accept and (a.at or a.tree or wrap):
        raise SystemExit("--accept records the working tree's own result: not with --at, --tree or --wrap")
    if a.build and a.accept:
        raise SystemExit("--build makes outputs for checks, without lint: it is never the accepted pair")

    if a.at:
        commit, root = export(a.at, folder)
        tag = commit
    elif a.tree:
        root = Path(a.tree).resolve()
        if not (root / PACKAGE).is_dir():
            raise SystemExit(f"--tree: no {PACKAGE} folder in {root}")
        commit = tag = "tree-" + hashlib.sha256(str(root).encode()).hexdigest()[:8]
    else:
        root, tag = REPO, "tree"
        dirty = bool(git("status", "--porcelain", "--", PACKAGE))
        commit = git("rev-parse", "--short=8", "HEAD") + ("+uncommitted" if dirty else "")
    tree = tree_sha(root)
    print(f"tree: {root} ({commit}); package source {tree[:12]}" + (f"; wrapped by {wrap.name}" if wrap else ""))
    if a.build:
        return build(a, arms, root, folder, records, tag + ("__" + wrap.stem if wrap else "") + "-build", wrap,
                     spawn, check_spawn)

    runs = read_json(folder / "runs.json", {})
    fresh: dict = {}
    results: dict[str, Result] = {}
    todo = []
    for arm in arms:
        key = run_key(arm, tree, wrap) if arm.input.is_file() and (not arm.reference or arm.reference.is_file()) else ""
        seen = runs.get(key) if key and not a.fresh else None
        if seen:
            results[arm.name] = Result(arm.name, seen["sha"], seen.get("said", ""), seen["exit"], seen["wall"], True,
                                       log=Path(seen["log"]), key=key)
        else:
            todo.append((arm, key))
    if todo:
        print(f"running {len(todo)} arm(s) at once: {', '.join(arm.name for arm, _ in todo)} ...", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs or len(todo)) as pool:
            jobs = {pool.submit(run_arm, arm, root, folder, tag + ("__" + wrap.stem if wrap else ""), wrap, spawn):
                    (arm, key) for arm, key in todo}
            for job in concurrent.futures.as_completed(jobs):
                arm, key = jobs[job]
                res = job.result()
                res.key = key
                results[arm.name] = res
                if not res.error and key:
                    fresh[key] = {"arm": arm.name, "sha": res.sha, "said": res.said, "exit": res.exit,
                                 "wall": round(res.wall),
                                 "log": str(res.log), "commit": commit, "when": dt.datetime.now().isoformat("T", "seconds")}
        # two runs may be going at once (they take a quarter of an hour): add this run's results to the record as
        # it is now, under a lock, never write back the copy read at the start (that lost another run's results
        # on 2026-11-24)
        folder.mkdir(parents=True, exist_ok=True)
        with exclusive_lock(folder / "runs.lock", timeout=30.0):
            write_json(folder / "runs.json", {**read_json(folder / "runs.json", {}), **fresh})

    worst = 0
    for arm in arms:
        res = results[arm.name]
        v = verdict(res, known)
        how = "remembered" if res.remembered else f"{res.wall:.0f} s"
        print(f"{arm.name:10s} {res.sha:16s}  said {res.said or '-':16s}  exit "
              f"{res.exit if res.exit is not None else '-'}  {how:>10s}  {v}")
        for ln in dict.fromkeys(error_lines(res.log)):
            print(f"    exit {res.exit}: {ln[:230]}")
        if res.error:
            worst = 2
        elif not v.startswith("same"):
            worst = max(worst, 1)
            last = (known.get(arm.name) or [{}])[-1]
            for ln in changed_lines(res.log, Path(last["log"]) if last.get("log") else None):
                print(f"    {ln}")
            out = res.log.with_suffix(".ck3") if res.log else None
            kept = Path(last["output"]) if last.get("output") else None
            if last.get("sha") == res.sha:
                pass                                   # only what was printed changed: the lines above are the whole story
            elif out and kept and out.is_file() and kept.is_file() and file_sha(out)[:16] == res.sha:
                for ln in changed_sections(out, kept, read):
                    print(f"    {ln}")
            elif last:
                print("    (sections not compared: this run's output or the accepted one is no longer on disk)")
    if a.checks:
        if worst == 2:
            print("checks not run: an arm did not run")
        else:
            worst = max(worst, run_checks(a.checks, tag + ("__" + wrap.stem if wrap else ""), records, folder,
                                          check_spawn))
    if a.accept:
        if worst == 2:
            print("nothing accepted: an arm did not run")
            return 2
        stamp = dt.datetime.now().isoformat("T", "seconds")
        for arm in arms:
            res = results[arm.name]
            last = (known.get(arm.name) or [{}])[-1]
            if last.get("sha") == res.sha and last.get("said") == res.said and last.get("exit") == res.exit:
                continue
            kept = folder / "accepted" / f"{arm.name}__{res.sha}.log"
            kept.parent.mkdir(parents=True, exist_ok=True)
            entry = {"sha": res.sha, "said": res.said, "exit": res.exit, "commit": commit, "why": a.accept,
                     "when": stamp}
            if res.log and res.log.is_file():
                kept.write_bytes(res.log.read_bytes())
                entry["log"] = str(kept)
                out = res.log.with_suffix(".ck3")
                if out.is_file() and file_sha(out)[:16] == res.sha:      # kept so a later difference can be located
                    kept.with_suffix(".ck3").write_bytes(out.read_bytes())
                    entry["output"] = str(kept.with_suffix(".ck3"))
                    old = (known.get(arm.name) or [{}])[-1].get("output")
                    if old and Path(old).is_file() and Path(old).parent == kept.parent:
                        Path(old).unlink()                               # one accepted output per arm (32 MB each)
            known.setdefault(arm.name, []).append(entry)
            print(f"accepted {arm.name} {res.sha} at {commit}: {a.accept}")
        write_json(records / "known.json", known)
        print(f"recorded in {records / 'known.json'}: commit it in the vault "
              f"(git -C private add -- claude/identity/known.json)")
        return 0
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
