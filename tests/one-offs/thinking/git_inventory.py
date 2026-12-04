"""Inventory of what lives in a repository's .git besides history, for the relicense swap (djdarcy, 2026-12-04, via
the director: "That we should be careful to make sure we duplicate all hooks / configs / etc"). Read-only.

    python -I -X utf8 tests/one-offs/thinking/git_inventory.py <repo> <out.md>         # write the inventory
    python -I -X utf8 tests/one-offs/thinking/git_inventory.py --diff <a.md> <b.md>     # compare two inventories

Lists: .git's top level; hooks/ with sha256 (active = not .sample); core.hooksPath; .git/config whole; info/exclude
and info/attributes; every ref with its hash (git for-each-ref); stash; worktrees; status --short; and the presence
of lfs/, modules/, rr-cache/, refs/notes/.
"""
from __future__ import annotations

import difflib
import hashlib
import subprocess
import sys
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    return (r.stdout + r.stderr).rstrip()


def inventory(repo: Path) -> str:
    g = repo / ".git"
    out = [f"# git inventory of {repo}", ""]
    out += ["## .git top level", ""] + [f"- {p.name}{'/' if p.is_dir() else ''}" for p in sorted(g.iterdir())] + [""]
    out += ["## hooks (sha256; active unless .sample)", ""]
    for p in sorted((g / "hooks").iterdir()) if (g / "hooks").is_dir() else []:
        if p.is_file():
            h = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            out.append(f"- {p.name}  {h}  {'sample' if p.name.endswith('.sample') else 'ACTIVE'}")
    out += ["", f"core.hooksPath: {git(repo, 'config', '--get', 'core.hooksPath') or '(not set)'}", ""]
    out += ["## .git/config", "", "```", (g / "config").read_text(encoding="utf-8", errors="replace").rstrip(), "```", ""]
    for name in ("info/exclude", "info/attributes"):
        p = g / name
        out += [f"## {name}", "", "```", p.read_text(encoding="utf-8", errors="replace").rstrip() if p.exists()
                else "(absent)", "```", ""]
    out += ["## refs", "", "```", git(repo, "for-each-ref", "--format=%(objectname:short) %(refname)"), "```", ""]
    out += ["## stash", "", "```", git(repo, "stash", "list") or "(none)", "```", ""]
    out += ["## worktrees", "", "```", git(repo, "worktree", "list"), "```", ""]
    out += ["## status --short", "", "```", git(repo, "status", "--short") or "(clean)", "```", ""]
    out += ["## other .git-only stores", ""]
    for name in ("lfs", "modules", "rr-cache", "refs/notes"):
        out.append(f"- {name}: {'PRESENT' if (g / name).exists() else 'absent'}")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--diff":
        a, b = (Path(x).read_text(encoding="utf-8").splitlines() for x in argv[1:3])
        d = list(difflib.unified_diff(a, b, argv[1], argv[2], lineterm=""))
        print("\n".join(d) if d else "identical")
        return 0
    repo, out = Path(argv[0]), Path(argv[1])
    out.write_text(inventory(repo), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
