"""Does the logs tool fold and compare as errorlog_families.py did, on real logs?

The tooling goal's slice 7 known answer. errorlog_families.py's `families()` and the tool's are compared on kept
error.logs: the family counters must be equal, and so must the new / gone / changed lists the script prints (its own
code, imported from the file, never run as a script).

PREDICTION: equal on every pair.
CONTROL: a third folding (thinking/error_family_diff.py's simpler rule) is counted too, and must differ: if all three
agreed, the comparison could not tell a fold from another.

Read-only. Usage: python -I tests/one-offs/thinking/logs_known_answer.py
"""
import importlib.util
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.toolbox import logs as L  # noqa: E402

spec = importlib.util.spec_from_file_location("elf", ROOT / "tests/one-offs/errorlog_families.py")
elf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(elf)                       # defines functions only; its main() runs under __name__ == "__main__"

RUNS = ROOT / "private/data/runs"
PAIRS = [("2026-10-24__20-19-01__baseline-orig-1.8.1-loadsave", "2026-10-24__21-28-30__A3-987-r1-r5-nobump"),
         ("2026-10-24__22-39-23__A6-987-r1-r12-wos-faith", "2026-10-24__22-41-35__A6-987-r1-r12-wos-rite"),
         ("2026-10-25__15-15-53__unit6-full", "2026-10-25__15-29-32__unit6-full-v2")]


def simpler(p):
    c = Counter()
    for line in open(p, encoding="utf-8", errors="replace"):
        line = re.sub(r"^\[[^\]]*\]\[[^\]]*\]", "", line.strip())
        line = re.sub(r"'[^']*'|\"[^\"]*\"", "'_'", line)
        c[re.sub(r"\d+(\.\d+)?", "N", line)[:140]] += 1
    return c


ok = True
for x, y in PAIRS:
    pa, pb = RUNS / x / "logs/error.log", RUNS / y / "logs/error.log"
    sa, sb, ta, tb = elf.families(pa), elf.families(pb), L.families(pa), L.families(pb)
    same = sa == ta and sb == tb
    new, gone, changed = L.compare(ta, tb)
    s_new = {k for k, n in sb.items() if k not in sa}
    s_gone = {k for k, n in sa.items() if k not in sb}
    s_changed = {k for k in sa.keys() & sb.keys() if abs(sb[k] - sa[k]) > max(2, sa[k] * 0.05)}
    lists = ({k for k, _ in new}, {k for k, _ in gone}, {k for k, *_ in changed}) == (s_new, s_gone, s_changed)
    control = len(simpler(pa)) != len(ta)
    ok &= same and lists and control
    print(f"{x[:28]} vs {y[:28]}: families {len(ta):,}/{len(tb):,} equal: {same}; new {len(new)} gone {len(gone)} "
          f"changed {len(changed)} equal: {lists}; the simpler fold differs: {control} ({len(simpler(pa)):,})")
print("ALL AGREE" if ok else "DISAGREEMENT")
sys.exit(0 if ok else 1)
