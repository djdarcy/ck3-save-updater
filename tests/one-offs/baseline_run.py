"""Run the tool as it was at a commit, for a byte-identical or timing baseline, and prove which code ran.

Exports <commit> (git archive) into the session's scratch folder, then runs ``python -m ck3_save_migrator <args>``
there with PYTHONPATH set to the export. Before running it imports the package the same way and **refuses** unless
``ck3_save_migrator.__file__`` is under the export and the version in it equals the version in that commit's
``_version.py``. It prints the commit, the version, the import path, the exit code, the wall time and, for the file
named by ``-o``, its sha256: the record of every baseline carries its own proof.

Why it exists (2026-11-23, the director's ruling): ``cd <export> && python -I -m ck3_save_migrator`` imports the
installed, editable package, the live tree, because ``-I`` leaves the current folder off ``sys.path``. Two baselines
ran the code under test that way, and one claim in B2's commit rested on one of them.

Usage: python -I tests/one-offs/baseline_run.py <commit> [--keep] -- <ck3update arguments...>
  Paths in the arguments should be absolute (the tool runs in the export). --keep reuses an existing export.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRATCH = Path(os.environ.get("CK3_BASELINE_DIR")
               or r"C:\Users\Extreme\AppData\Local\Temp\claude\7578d54a5330c463\432b5fd1-2af8-4008-baf1-c8e33f495795"
                  r"\scratchpad\baselines")
_V = re.compile(rb"^(MAJOR|MINOR|PATCH) = (\d+)", re.M)


def version_of(src: bytes) -> str:
    v = dict(_V.findall(src))
    return f"{int(v[b'MAJOR'])}.{int(v[b'MINOR'])}.{int(v[b'PATCH'])}"


def export(commit: str, keep: bool) -> tuple[str, Path]:
    sha = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short=8", commit], check=True,
                         capture_output=True, text=True).stdout.strip()
    dest = SCRATCH / sha
    if dest.exists() and not keep:
        shutil.rmtree(dest)
    if not dest.exists():
        dest.mkdir(parents=True)
        arch = subprocess.run(["git", "-C", str(REPO), "archive", sha], check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(dest)], input=arch, check=True)
    return sha, dest


def main(argv: list[str]) -> int:
    if "--" not in argv or not argv:
        print(__doc__)
        return 2
    cut = argv.index("--")
    head, tool_args = argv[:cut], argv[cut + 1:]
    commit, keep = head[0], "--keep" in head
    sha, dest = export(commit, keep)
    want = version_of(subprocess.run(["git", "-C", str(REPO), "show", f"{sha}:ck3_save_migrator/_version.py"],
                                     check=True, capture_output=True).stdout)
    env = dict(os.environ, PYTHONPATH=str(dest))
    probe = subprocess.run([sys.executable, "-c", "import ck3_save_migrator as m, ck3_save_migrator._version as v; "
                            "print(m.__file__); print(v.MAJOR, v.MINOR, v.PATCH)"],
                           cwd=dest, env=env, check=True, capture_output=True, text=True).stdout.split("\n")
    path, got = probe[0].strip(), ".".join(probe[1].split())
    inside = Path(path).resolve().is_relative_to(dest.resolve())
    print(f"commit {sha}; version {got} (wanted {want}); imports {path}")
    if not inside or got != want:
        print("REFUSED: the package imported is not the export's (or its version differs); nothing run")
        return 3
    t = time.perf_counter()
    rc = subprocess.run([sys.executable, "-m", "ck3_save_migrator", *tool_args], cwd=dest, env=env).returncode
    wall = time.perf_counter() - t
    out = tool_args[tool_args.index("-o") + 1] if "-o" in tool_args else None
    digest = hashlib.sha256(Path(out).read_bytes()).hexdigest()[:16] if out and Path(out).is_file() else "-"
    print(f"commit {sha}; version {got}; exit {rc}; wall {wall:.0f} s; output {out or '-'} sha256 {digest}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
