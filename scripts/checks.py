"""checks: run a unit's read-only checks against the outputs already built, each against its expected result, and
print PASS or DIFF per check.

A unit of work on the rules ends with a handful of checks on the two built outputs: `tools run arenas`, `relations`,
`holders --capitals`, a one-off or two. Each was typed by hand, and its output read by eye against what was predicted
(2026-11-28: about fifteen builds in a day, most of them only to feed these checks). This script holds the checks and
their expected results in one file, and runs them all on one build:

    python scripts/checks.py unit.toml                 # every check, against the working tree's built outputs
    python scripts/checks.py unit.toml --only arenas   # the checks whose name contains "arenas"
    python scripts/checks.py unit.toml --tag 4a7132d   # against the outputs `identity.py --at 4a7132d` built
    python scripts/checks.py unit.toml --tag tree-build   # against what `identity.py --build` built (no lint)
    python scripts/checks.py unit.toml --list          # the checks with their commands filled in; runs nothing
    python scripts/identity.py route --checks unit.toml   # build, then run the checks on what was built

The checks file (TOML):

    # the unit, and what the checks are for
    [vars]                         # optional: more names for the commands to use
    orig = "private/data/originals/save games/<the 1.8.1 save>.ck3"

    [[check]]
    name = "arenas: the route agrees but for the won counties"
    run = "{python} -m ck3_save_migrator tools run arenas {route.input} {route} --old-version 1.8.1"
    expect = ["432 arenas", "won 84"]          # each must appear in what the command prints
    expect_re = ['refusal \\d']                 # optional: each regular expression must match somewhere
    exit = 0                                    # optional: the exit code it must give (unchecked when left out)

`run` is a string (split like a shell line, so quote a path with spaces) or a list. The names a command can use:

- `{python}`: this Python; `{root}`: the repository;
- for each arm of `identity.py` (its `arms.toml`): `{<arm>}` its built output, `{<arm>.report}` its report,
  `{<arm>.log}` its log, `{<arm>.input}` the save it read; `{reference}` the arms' reference save;
- anything under `[vars]`, and `--var name=value` on the command line (which wins).

A path in `[vars]` that is relative is taken from the repository root. A name a command uses and nobody defined is
refused before anything runs.

A check passes when every `expect` string appears and every `expect_re` matches in its output (stdout and stderr
together), and its exit code is `exit` when one is given. A DIFF shows what was missing and the output's last lines.
Checks run at once (`--jobs`, default 3: each reads a save of a few hundred MB), and print in the file's order.

Read-only by construction: the script starts the commands it is given and writes nothing. The commands are the
file's author's; this script never adds one.

Exit code: 0 when every check passes; 1 when one differs; 2 when the file is wrong or a check could not start.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import os
import re
import shlex
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
_NAME = re.compile(r"\{([A-Za-z_][\w.]*)\}")


@dataclass
class Check:
    name: str
    run: list[str]
    expect: list[str] = field(default_factory=list)
    expect_re: list[str] = field(default_factory=list)
    exit: int | None = None


@dataclass
class Outcome:
    check: Check
    ok: bool
    missing: list[str]
    exit: int | None
    output: str
    error: str = ""


def _path(text: str) -> str:
    p = Path(os.path.expanduser(text))
    return str(p if p.is_absolute() else REPO / p)


def arm_vars(records: Path, work: Path, tag: str = "tree") -> dict[str, str]:
    """The names for identity.py's arms: each arm's built output, report, log and input, and the reference."""
    sys.path.insert(0, str(REPO / "scripts"))
    import identity                                   # noqa: E402 -- the arms are read the way identity reads them
    out: dict[str, str] = {}
    for arm in identity.read_arms(records):
        built = work / "out" / tag / f"{arm.name}.ck3"
        out[arm.name] = str(built)
        out[f"{arm.name}.report"] = str(built.with_suffix(".report.json"))
        out[f"{arm.name}.log"] = str(built.with_suffix(".log"))
        out[f"{arm.name}.input"] = str(arm.input)
        if arm.reference:
            out.setdefault("reference", str(arm.reference))
    return out


def fill(text: str, names: dict[str, str]) -> str:
    def one(m: re.Match) -> str:
        if m.group(1) not in names:
            raise KeyError(m.group(1))
        return names[m.group(1)]
    return _NAME.sub(one, text)


def read_checks(path: Path, names: dict[str, str]) -> tuple[list[Check], dict[str, str]]:
    """The file's checks with their commands filled in, and the names they could use. Refuses (ValueError) a check
    with no name or command, an unknown key, or a name nobody defined, before anything runs."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ValueError(f"{path}: {e}") from e
    names = {**names, **{k: _path(str(v)) if isinstance(v, str) and ("/" in v or "\\" in v) else str(v)
                         for k, v in (data.get("vars") or {}).items()}}
    checks = []
    for i, c in enumerate(data.get("check") or [], 1):
        extra = set(c) - {"name", "run", "expect", "expect_re", "exit"}
        if extra:
            raise ValueError(f"check {i}: unknown key(s) {', '.join(sorted(extra))}")
        if not c.get("name") or not c.get("run"):
            raise ValueError(f"check {i}: needs a name and a run")
        argv = c["run"] if isinstance(c["run"], list) else shlex.split(c["run"], posix=True)
        try:
            argv = [fill(str(a), names) for a in argv]
        except KeyError as e:
            raise ValueError(f"check {c['name']!r}: {{{e.args[0]}}} is not defined "
                             f"(known: {', '.join(sorted(names))})") from None
        checks.append(Check(c["name"], argv, [str(x) for x in c.get("expect", [])],
                            [str(x) for x in c.get("expect_re", [])], c.get("exit")))
    if not checks:
        raise ValueError(f"{path}: no [[check]]")
    return checks, names


def judge(check: Check, exit_code: int | None, output: str) -> tuple[bool, list[str]]:
    missing = [f"expected {s!r}" for s in check.expect if s not in output]
    missing += [f"expected a match for /{r}/" for r in check.expect_re if not re.search(r, output, re.M)]
    if check.exit is not None and exit_code != check.exit:
        missing.append(f"expected exit {check.exit}, got {exit_code}")
    return not missing, missing


def run_one(check: Check, spawn=subprocess.run) -> Outcome:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=str(REPO))
    try:
        p = spawn(check.run, cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as e:
        return Outcome(check, False, [f"could not start: {e}"], None, "", error=str(e))
    output = (p.stdout or "") + (p.stderr or "")
    ok, missing = judge(check, p.returncode, output)
    return Outcome(check, ok, missing, p.returncode, output)


def main(argv: list[str] | None = None, spawn=subprocess.run) -> int:
    ap = argparse.ArgumentParser(prog="checks.py", description=__doc__.split("\n\n")[0],
                                 epilog="The docstring at the top of scripts/checks.py has the file's form.")
    ap.add_argument("file", help="the checks file (TOML)")
    ap.add_argument("--only", metavar="TEXT", help="only the checks whose name contains TEXT")
    ap.add_argument("--tag", default="tree", help="which build's outputs: tree (default), or the commit identity.py "
                                                  "--at built")
    ap.add_argument("--var", action="append", default=[], metavar="NAME=VALUE", help="define or override a name")
    ap.add_argument("--jobs", type=int, default=3, help="checks run at once (default 3)")
    ap.add_argument("--list", action="store_true", help="show the checks with their commands filled in; run nothing")
    ap.add_argument("--records", help="identity's records folder (arms.toml)")
    ap.add_argument("--dir", help="identity's work folder (the built outputs)")
    a = ap.parse_args(argv)

    work = Path(a.dir or os.environ.get("CK3_IDENTITY_DIR") or REPO / "private" / "data" / "identity")
    records = Path(a.records or os.environ.get("CK3_IDENTITY_RECORDS") or REPO / "private" / "claude" / "identity")
    names = {"python": sys.executable, "root": str(REPO)}
    try:
        names.update(arm_vars(records, work, a.tag))
    except SystemExit as e:                                # identity refuses a missing arms file this way
        print(f"(no arm names: {e})", file=sys.stderr)
    for v in a.var:
        k, sep, val = v.partition("=")
        if not sep:
            print(f"--var {v!r}: expected NAME=VALUE", file=sys.stderr)
            return 2
        names[k] = val
    try:
        checks, _ = read_checks(Path(a.file), names)
    except ValueError as e:
        print(f"checks: {e}", file=sys.stderr)
        return 2
    if a.only:
        checks = [c for c in checks if a.only in c.name]
        if not checks:
            print(f"checks: no check's name contains {a.only!r}", file=sys.stderr)
            return 2
    if a.list:
        for c in checks:
            print(f"{c.name}\n    {shlex.join(c.run)}\n    expect {c.expect + [f'/{r}/' for r in c.expect_re]}"
                  + (f", exit {c.exit}" if c.exit is not None else ""))
        return 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as pool:
        outcomes = list(pool.map(lambda c: run_one(c, spawn), checks))
    worst = 0
    for o in outcomes:
        print(f"{'PASS' if o.ok else 'DIFF'}  {o.check.name}")
        if not o.ok:
            worst = max(worst, 2 if o.error else 1)
            for m in o.missing:
                print(f"      {m}")
            for ln in o.output.rstrip().splitlines()[-8:]:
                print(f"    | {ln[:200]}")
    n_ok = sum(o.ok for o in outcomes)
    print(f"{n_ok} of {len(outcomes)} passed" + ("" if n_ok == len(outcomes) else f"; {len(outcomes) - n_ok} DIFF"))
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
