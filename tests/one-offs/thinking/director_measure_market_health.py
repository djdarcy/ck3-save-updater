"""Are a migrated campaign's markets as healthy as a new game's?

Question (djdarcy, 2026-11-24): "if all the economies in the game crater because of the update then the whole
thing is a failure". Read every market in a save and compare, field by field, a new game with a migrated
campaign and a game-converted one, at load and over the years of the soaks we have.

Method, read-only: cut `trade_markets={ database={ <id>={...} } }`, split into markets, and for every numeric
field that appears as `name=<number>` anywhere inside a market, collect the values. Report per save: the number
of markets, and for each field its count, median, 10th and 90th percentile and how many values are zero or
negative. Print one whole market first so a reader sees what the fields are. Nothing is assumed about which
field means health: all of them are shown.

Known-answer: 922 markets in the new game and in the migrated re-save; 902 in the migrated soak
(baselines.build_baseline's counts).

Run: python -X utf8 <this file> [show]     (from the repository root; `show` prints one market in full)
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.getcwd())
from ck3_save_migrator.savefile import read_save  # noqa: E402

R = r"private\data\runs"
SAVES = [
    ("new game 987", r"private\data\originals\reference-1.21\ref_1_21_987_10_27.ck3"),
    ("new game 1002", R + r"\2026-11-20__21-06-46__soak5-ref\soak__autosave.ck3"),
    ("migrated 987 (re-save)", r"private\data\b4\b4_v17_resave_input.ck3"),
    ("migrated 990", R + r"\2026-11-20__20-57-27__soak5-ours\soak__autosave_2.ck3"),
    ("migrated 992", R + r"\2026-11-20__20-57-27__soak5-ours\soak__autosave.ck3"),
    ("game-converted 991", R + r"\2026-11-20__20-49-10__soak5-conv\soak__autosave.ck3"),
]
TOP = re.compile(rb"^[A-Za-z_][\w.]*\s*=", re.M)


def section(data, key):
    m = re.search(rb"^" + key + rb"\s*=", data, re.M)
    if not m:
        return b""
    n = TOP.search(data, m.end())
    return data[m.start():n.start() if n else len(data)]


def entries(sec):
    i = sec.find(b"database")
    if i < 0:
        return []
    i = sec.find(b"{", i) + 1
    out, depth, start, cur = [], 0, None, None
    for m in re.finditer(rb"(\d+)\s*=\s*\{|[{}]", sec[i:]):
        if depth == 0 and m.group(1):
            cur, start, depth = m.group(1).decode(), m.end(), 1
        elif m.group(0) != b"}":
            depth += 1
        else:
            if depth == 0:
                break
            depth -= 1
            if depth == 0 and cur is not None:
                out.append((cur, sec[i + start:i + m.start()]))
                cur = None
    return out


def pct(vs, p):
    return vs[min(len(vs) - 1, int(len(vs) * p))]


show = len(sys.argv) > 1
table = collections.OrderedDict()
for label, path in SAVES:
    if not os.path.exists(path):
        print("MISSING", label)
        continue
    data = max((m.data for m in read_save(path).members), key=len)
    mk = entries(section(data, b"trade_markets"))
    if show and label == "new game 987":
        print("one market in full (new game):\n   " + mk[len(mk) // 2][1].decode("utf-8", "replace").strip().replace("\n", "\n   ")[:3500])
    if show and label == "migrated 990":
        print("\none market in full (migrated, 990):\n   " + mk[len(mk) // 2][1].decode("utf-8", "replace").strip().replace("\n", "\n   ")[:3500])
    fields = collections.defaultdict(list)
    carry = collections.Counter()
    for _id, txt in mk:
        seen = set()
        for m in re.finditer(rb"(?:^|[\s{])([a-z_]+)=(-?\d+(?:\.\d+)?)(?=[\s}])", txt):
            k = m.group(1).decode()
            fields[k].append(float(m.group(2)))
            if k not in seen:
                seen.add(k)
                carry[k] += 1
    table[label] = (len(mk), fields, carry)
    print(f"read {label}: {len(mk)} markets, {len(fields)} numeric fields")

if not show:
    names = sorted({k for _n, f, _c in table.values() for k in f})
    for k in names:
        rows = []
        for label, (n, f, c) in table.items():
            vs = sorted(f.get(k, []))
            if not vs:
                rows.append(f"    {label:24} -")
                continue
            rows.append(f"    {label:24} markets {c[k]:4}/{n:<4} values {len(vs):6}  p10 {pct(vs, .1):10.3f}  "
                        f"median {pct(vs, .5):10.3f}  p90 {pct(vs, .9):10.3f}  <=0: {sum(v <= 0 for v in vs):6}")
        print(f"\n{k}")
        print("\n".join(rows))
