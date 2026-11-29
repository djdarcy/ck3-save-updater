"""Does lint's new check (a vassal contract's vassal holds a title, E56) give the lead's predicted counts?

The lead's predictions (2026-11-28): fresh 1.21 game 0 of 2,644 contracts; the route output before 0.6.167, 58 (10 with
a landless liege); the 1.20 path output, 18 (1 with a landless liege). CONTROL: the lead's own one-off
(settlement-poc/count_titleless_vassals.py, a different reader) is run on the same saves beside it.

Read-only. Usage: python -I tests/one-offs/thinking/e56_lint_check_known_answer.py SAVE.ck3 [SAVE.ck3 ...]
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import lint as L  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

for p in sys.argv[1:]:
    g = read_save(p).gamestate
    rep = L.LintReport()
    L.check_vassals_hold_titles(g, rep)
    f = next((x for x in rep.findings if x.check.startswith("a vassal contract's vassal")), None)
    items = (f.items or f.examples) if f else []
    n = f.count if f else 0
    either = sum("holds no title either" in i for i in items)
    other = subprocess.run([sys.executable, "-I", str(ROOT / "tests/one-offs/thinking/settlement-poc/"
                                                         "count_titleless_vassals.py"), p],
                           capture_output=True, text=True).stdout.strip()
    print(f"{Path(p).name}: lint {n} (landless liege {either})\n    the lead's one-off: {other[:220]}")
