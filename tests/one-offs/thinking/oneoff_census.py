"""Census of tests/one-offs by ast: which helper functions are re-written across scripts, and which package
symbols the scripts stand on. Read-only; prints to stdout.

PREDICTION (before the run): at least 15 helper function names are defined in 5 or more scripts each (the same
helper re-typed), and the top package symbols are savefile readers.
CONTROL: `main` is expected at the top (a name that recurs without being a shared helper), so names are also
grouped by a hash of their normalised body: identical bodies under one name are true copies.
"""
import ast
import collections
import hashlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
files = sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)
defs = collections.defaultdict(list)          # name -> [(file, bodyhash, nlines)]
syms = collections.Counter()                  # package symbol -> files importing it
docs = {}
bad = []
for p in files:
    try:
        tree = ast.parse(p.read_bytes(), filename=str(p))
    except (SyntaxError, ValueError) as e:
        bad.append((p, e))
        continue
    d = ast.get_docstring(tree)
    docs[p] = d.strip().splitlines()[0] if d and d.strip() else ""
    seen = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("ck3_save_migrator"):
            for a in node.names:
                seen.add(f"{node.module.removeprefix('ck3_save_migrator').lstrip('.') or '(pkg)'}.{a.name}")
    for s in seen:
        syms[s] += 1
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = ast.dump(ast.Module(body=node.body, type_ignores=[]), annotate_fields=False)
            h = hashlib.sha1(body.encode()).hexdigest()[:8]
            defs[node.name].append((p, h, (node.end_lineno or node.lineno) - node.lineno + 1))

print(f"files parsed: {len(files) - len(bad)} of {len(files)}; unparsable: {len(bad)}")
print(f"no docstring: {sum(1 for v in docs.values() if not v)}")
print(f"distinct top-level function names: {len(defs)}; definitions: {sum(len(v) for v in defs.values())}")
print("\n== function names defined in 4+ scripts (name, scripts, distinct bodies, largest identical group, median lines)")
rows = []
for name, lst in defs.items():
    nfiles = len({p for p, _, _ in lst})
    if nfiles >= 4:
        groups = collections.Counter(h for _, h, _ in lst)
        lines = sorted(n for _, _, n in lst)
        rows.append((nfiles, name, len(groups), groups.most_common(1)[0][1], lines[len(lines) // 2]))
for nfiles, name, ng, big, med in sorted(rows, reverse=True):
    print(f"{nfiles:4d}  {name:34s} bodies={ng:3d} identical={big:3d} lines~{med}")
print(f"\nnames in 4+ scripts: {len(rows)}; in 5+: {sum(1 for r in rows if r[0] >= 5)}")
print("\n== package symbols by number of importing scripts (top 45)")
for s, n in syms.most_common(45):
    print(f"{n:4d}  {s}")
