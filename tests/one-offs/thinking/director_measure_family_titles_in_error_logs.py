"""What do the game's error logs say about merchant and noble-family titles?

Follow-up to measure_missing_titles_in_logs.py, which found 1,473 lines naming such a title in error.log files.
For every error.log under the runs folder: take each line naming a c_merchant_* / c_nf_* title (or d_napoli),
reduce it to its shape (the title name replaced by <T>, numbers by <n>, the timestamp dropped), and count shapes
per run. Then say which runs they are. Read-only.

Run: python -I <this file> <runs dir>     (set PYTHONIOENCODING=utf-8)
"""
import collections
import os
import re
import sys

runs = sys.argv[1]
fam = re.compile(r"\b[cdkeh]_(?:merchant|nf)_[A-Za-z0-9_]+|\bd_napoli\b")
shapes = collections.Counter()
runs_of = collections.defaultdict(collections.Counter)
example = {}
titles_of = collections.defaultdict(set)
n_logs = 0
for root, _d, files in os.walk(runs):
    if "error.log" not in files:
        continue
    n_logs += 1
    run = os.path.basename(os.path.dirname(root)) if os.path.basename(root) == "logs" else os.path.basename(root)
    for line in open(os.path.join(root, "error.log"), encoding="utf-8", errors="replace"):
        if not fam.search(line):
            continue
        body = re.sub(r"^\[\d\d:\d\d:\d\d\]", "", line.strip())
        for m in fam.finditer(body):
            titles_of[None].add(m.group(0))
        shape = fam.sub("<T>", body)
        shape = re.sub(r"\d+", "<n>", shape)[:200]
        shapes[shape] += 1
        runs_of[shape][run] += 1
        titles_of[shape].update(m.group(0) for m in fam.finditer(body))
        example.setdefault(shape, body[:260])
print(f"error.log files read: {n_logs}; lines naming a family title: {sum(shapes.values())}; "
      f"distinct shapes: {len(shapes)}; distinct titles named: {len(titles_of[None])}")
for shape, c in shapes.most_common():
    r = runs_of[shape]
    print(f"\n{c:6}  {shape}")
    print(f"        e.g. {example[shape]}")
    print(f"        titles: {len(titles_of[shape])}; runs: {len(r)}: " + "; ".join(f"{k} ({v})" for k, v in sorted(r.items())[:14])
          + (" ..." if len(r) > 14 else ""))
