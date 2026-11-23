"""X7's check (the consolidate goal, 2026-11-23): R31's found list and lint's four realm rows, from the package at the
given root, as counts and a hash of each full list, so two trees can be compared. Read-only.

    python -I tests/one-offs/x7_compare.py <package root> <save> [<save> ...]
"""
import hashlib
import sys

root, saves = sys.argv[1], sys.argv[2:]
sys.path.insert(0, root)
from ck3_save_migrator import lint  # noqa: E402
from ck3_save_migrator.rules.to_1_20 import r31_found  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


class FullReport(lint.LintReport):
    def add(self, check, severity, bad, note="", limit=8, gloss=""):
        self.rows = getattr(self, "rows", {})
        self.rows[check] = [str(b) for b in bad]


def h(items):
    return f"{len(items)}:{hashlib.sha256(repr(items).encode()).hexdigest()[:10]}"


print("package:", lint.__file__)
for p in saves:
    g = read_save(p).gamestate
    rep = FullReport()
    lint.check_realms(g, rep)
    rows = getattr(rep, "rows", {})
    print(p.replace("\\", "/").split("/")[-1][:40].ljust(40), "R31", h(r31_found(g)),
          "| lint", " ".join(h(v) for v in rows.values()) or "(returned early)")
