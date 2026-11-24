"""What is a trade route in a save, and how do the routes of a migrated campaign compare with a new game's?

Question (djdarcy, 2026-11-24): a migrated save starts with no trade routes. Do they establish themselves in
play, how fast, and are a new game's routes "mature" in a way a migrated campaign's are not?

Method, read-only: for each save, cut the top-level `trade_routes={...}` section, split its `database` into
entries, and report: how many routes; which fields a route carries (with how many routes carry each); the
distribution of every numeric field; and the first route in full, so a reader sees the shape. Also the same
count for `trade_markets`. Saves: a new 1.21 game at its start and after 14 years; a migrated campaign right
after the game's conversion and at three points of a soak; a game-converted save after its soak.

Known-answer: the counts must equal those of baselines.build_baseline (fresh at start 106; fresh soaked 214;
ours soaked 274; converted soaked 239), which the lead measured independently.

Run: python -X utf8 <this file>     (from the repository root)
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.getcwd())
from ck3_save_migrator.savefile import read_save  # noqa: E402

R = r"private\data\runs"
SAVES = [
    ("new game, at its start (987)", r"private\data\originals\reference-1.21\ref_1_21_987_10_27.ck3"),
    ("new game, soaked", R + r"\2026-11-20__21-06-46__soak5-ref\soak__autosave.ck3"),
    ("migrated: the game's re-save after conversion", r"private\data\b4\b4_v17_resave_input.ck3"),
    ("migrated (tool output), soak autosave_2", R + r"\2026-11-20__20-57-27__soak5-ours\soak__autosave_2.ck3"),
    ("migrated (tool output), soak autosave_1", R + r"\2026-11-20__20-57-27__soak5-ours\soak__autosave_1.ck3"),
    ("migrated (tool output), soak autosave", R + r"\2026-11-20__20-57-27__soak5-ours\soak__autosave.ck3"),
    ("game-converted, soaked", R + r"\2026-11-20__20-49-10__soak5-conv\soak__autosave.ck3"),
]
TOP = re.compile(rb"^[A-Za-z_][\w.]*\s*=", re.M)


def section(data, key):
    m = re.search(rb"^" + key + rb"\s*=", data, re.M)
    if not m:
        return None
    n = TOP.search(data, m.end())
    return data[m.start():n.start() if n else len(data)]


def entries(sec):
    """Split `database={ <id>={...} <id>=none ... }` into (id, text) by brace depth."""
    i = sec.find(b"database")
    if i < 0:
        return []
    i = sec.find(b"{", i) + 1
    out, depth, start, cur = [], 0, None, None
    for m in re.finditer(rb"(\d+)\s*=\s*\{|[{}]", sec[i:]):
        tok = m.group(0)
        if depth == 0 and m.group(1):
            cur, start, depth = m.group(1).decode(), m.end(), 1
        elif tok == b"{" or (m.group(1) and depth > 0):
            depth += 1
        elif tok == b"}":
            if depth == 0:
                break
            depth -= 1
            if depth == 0 and cur is not None:
                out.append((cur, sec[i + start:i + m.start()]))
                cur = None
    return out


for label, path in SAVES:
    if not os.path.exists(path):
        print("MISSING", label, path)
        continue
    data = max((m.data for m in read_save(path).members), key=len)
    date = re.search(rb'\bdate="?(\d+\.\d+\.\d+)', data)
    routes = entries(section(data, b"trade_routes") or b"")
    markets = entries(section(data, b"trade_markets") or b"")
    print(f"\n=== {label}  (date {date.group(1).decode() if date else '?'})")
    print(f"  trade routes: {len(routes)}; trade markets: {len(markets)}")
    if not routes:
        sec = section(data, b"trade_routes")
        print(f"  trade_routes section: {'absent' if sec is None else sec[:120]!r}")
        continue
    fields = collections.Counter()
    nums = collections.defaultdict(list)
    for _id, txt in routes:
        seen = set()
        for m in re.finditer(rb"(?:^|[\s{])([a-z_]+)\s*=\s*(\S+)", txt):
            k, v = m.group(1).decode(), m.group(2)
            if k not in seen:
                seen.add(k)
                fields[k] += 1
            if re.fullmatch(rb"-?\d+(\.\d+)?", v):
                nums[k].append(float(v))
    print("  fields (routes carrying each): " + ", ".join(f"{k} {c}" for k, c in fields.most_common()))
    for k, vs in sorted(nums.items()):
        if len(set(vs)) > 1 and len(vs) >= len(routes) // 2:
            vs.sort()
            print(f"    {k}: min {vs[0]:g}, median {vs[len(vs) // 2]:g}, max {vs[-1]:g}  (n {len(vs)})")
    dates = sorted(m.group(1).decode() for _i, t in routes for m in re.finditer(rb'(\d{3,4}\.\d+\.\d+)', t))
    if dates:
        years = collections.Counter(d.split(".")[0] for d in dates)
        print(f"    dates inside routes: earliest {dates[0]}, latest {dates[-1]}; by year: "
              + ", ".join(f"{y}:{c}" for y, c in sorted(years.items())[-8:]))
    print("  first route in full:")
    print("   ", routes[0][1].decode("utf-8", "replace").strip().replace("\n", "\n    ")[:900])
