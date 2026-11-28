"""Does `lint --check` give the same findings as the full lint for the checks it names, and is the full lint unchanged?

The known answer for the tooling goal's slice 3: the full lint of the working copy (with --check added) must write
the same JSON as HEAD's full lint on one real save, and `--check companies,armies` must keep exactly the full lint's
companies and armies findings and list every other check as skipped.

PREDICTION: the two full reports are byte-identical; the --check report holds the full report's companies and armies
findings unchanged (or none, if the full one has none) and lists 20 other checks as skipped.
CONTROL: the package each run imports is printed, so a run of the wrong tree cannot pass for the right one.

Read-only: lint reads the save and writes only the JSON reports under the work folder.

Usage: python -I tests/one-offs/thinking/lint_check_known_answer.py <copy of the repository> <save> <out folder>
"""
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def lint(tree: Path, save: Path, out: Path, *extra: str) -> tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(tree), PYTHONDONTWRITEBYTECODE="1")
    where = subprocess.run([sys.executable, "-c", "import ck3_save_migrator as m; print(m.__file__)"],
                           cwd=tree, env=env, capture_output=True, text=True).stdout.strip()
    r = subprocess.run([sys.executable, "-m", "ck3_save_migrator", "lint", str(save), "--json", str(out), *extra],
                       cwd=tree, env=env, capture_output=True, text=True, errors="replace")
    out.with_suffix(".log").write_text(r.stdout + r.stderr, encoding="utf-8")
    return r.returncode, where


def main() -> int:
    copy, save, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    runs = {"head_full": (REPO, ()), "mine_full": (copy, ()), "mine_check": (copy, ("--check", "companies,armies"))}
    for name, (tree, extra) in runs.items():
        code, where = lint(tree, save, out / f"{name}.json", *extra)
        print(f"{name:10} exit {code}  imports {where}")
    same = (out / "head_full.json").read_bytes() == (out / "mine_full.json").read_bytes()
    print("full reports byte-identical:", same)
    full = json.loads((out / "head_full.json").read_text(encoding="utf-8"))
    chk = json.loads((out / "mine_check.json").read_text(encoding="utf-8"))
    want = [f for f in full["findings"] if f["check"].split(":")[0].strip().lower() in ("companies", "armies")
            or f["check"] in {x["check"] for x in chk["findings"]}]
    print("full report's checks:", sorted({f["check"] for f in full["findings"]}))
    print("--check report's findings:", [(f["check"], f["count"]) for f in chk["findings"]])
    print("the same as the full report's:", chk["findings"] == want)
    print("skipped by --check:", sum(s.endswith("not asked for (--check)") for s in chk["skipped"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
