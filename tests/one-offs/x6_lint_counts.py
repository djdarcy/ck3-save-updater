"""X6's extra check (the consolidate goal, 2026-11-22): lint's two culture rows on the E10 trial's four saves, from the
package at the given root, printed as counts and a hash of each row's full list, so two trees can be compared.

    python -I tests/one-offs/x6_lint_counts.py <package root, e.g. . or a HEAD export> <save> [<save> ...]

Expected (the goal record): fresh 0, the 1.8 original 0, v20 82, the repaired save 0 people without a culture.
Read-only.
"""
import hashlib
import sys

root, saves = sys.argv[1], sys.argv[2:]
sys.path.insert(0, root)
from ck3_save_migrator import lint  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

class FullReport(lint.LintReport):
    """Keeps every item of every row (a LintReport keeps 8), so two trees' lists can be compared whole."""
    def add(self, check, severity, bad, note="", limit=8, gloss=""):
        self.rows = getattr(self, "rows", {})
        self.rows[check] = [str(b) for b in bad]


print("package:", lint.__file__)
for p in saves:
    g = read_save(p).gamestate
    rep = FullReport()
    lint.check_culture_resolves(g, rep)
    rows = getattr(rep, "rows", None)
    out = []
    for check in ("a character without a culture field has a house head", "a house with living members has a head"):
        items = rows.get(check, []) if rows is not None else ["(the check returned early: no rows)"]
        out.append(f"{len(items)} ({hashlib.sha256(repr(items).encode()).hexdigest()[:12]})")
    print(p.replace("\\", "/").split("/")[-1][:46].ljust(46), "no culture:", out[0], "| headless houses:", out[1])
