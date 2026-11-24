"""How do changes to the shipped game data arrive: one kind at a time, or one build at a time?

Reads git history for the five data folders and classes each commit by how many kinds and how many builds
it touched. Read-only. Run from the repository root: python -I <this file>
"""
import collections
import re
import subprocess

DIRS = ["baselines", "known_genes", "known_slots", "known_titles", "successors"]
cmd = ["git", "log", "--format=@%h %ad %s", "--date=short", "--name-only", "--"]
cmd += ["ck3_save_migrator/" + d for d in DIRS]
out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def build(kind, rest):
    first = rest.split("/")[0]
    if kind == "known_slots":
        return first.replace(".json", "")
    if kind == "successors":
        return "1.21"
    if first in ("README.md", "created_at_load.json"):
        return None
    return first


commits, cur = [], None
for line in out.splitlines():
    if line.startswith("@"):
        cur = [line[1:], set(), set()]
        commits.append(cur)
    elif line.strip() and cur:
        m = re.match(r"ck3_save_migrator/(\w+)/(.*)", line)
        if m and m.group(1) in DIRS:
            cur[1].add(m.group(1))
            b = build(m.group(1), m.group(2))
            if b:
                cur[2].add(re.sub(r"^vanilla_", "", b))

count = collections.Counter()
for subject, kinds, builds in commits:
    k, b = len(kinds), len(builds)
    if k == 1 and b <= 1:
        t = "one kind, one build"
    elif k == 1:
        t = "one kind, several builds"
    elif b <= 1:
        t = "several kinds, one build"
    else:
        t = "several kinds, several builds"
    count[t] += 1
    print(f"{t:30} kinds={sorted(kinds)} builds={sorted(builds)} | {subject[:64]}")
print()
for t, n in count.most_common():
    print(n, t)
print("commits:", len(commits))
