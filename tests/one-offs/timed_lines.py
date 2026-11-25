"""timed_lines: run a command and stamp each line it prints with the seconds since it started.

    python tests/one-offs/timed_lines.py <out.txt> -- <command> [args...]

Why: `ck3update -vv` times each rule, but not what happens between them (the plan, the checks, lint, the write).
With every line stamped, the gap before a line is the time the step before it took, so one run gives the whole
profile: read, each rule, lint, write, total. stdout and stderr are merged in the order they arrive; the child runs
with PYTHONUNBUFFERED=1 so a line is stamped when it is printed, not when a buffer fills. The command's exit code is
this script's. Nothing is written but <out.txt> (and whatever the command itself writes).
"""
# ck3update-tools: no-game-action (it starts only the command it is given, and nothing of its own)
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", help="the file the stamped lines are written to")
    ap.add_argument("command", nargs=argparse.REMAINDER, help="-- then the command and its arguments")
    a = ap.parse_args(argv)
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        ap.error("no command given (put it after --)")
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONUTF8="1")
    t0 = time.perf_counter()
    with open(a.out, "w", encoding="utf-8", newline="\n") as out:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        for raw in p.stdout:
            out.write(f"{time.perf_counter() - t0:8.1f}  {raw.decode('utf-8', 'replace').rstrip()}\n")
            out.flush()
        rc = p.wait()
        out.write(f"{time.perf_counter() - t0:8.1f}  [exit {rc}]\n")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
