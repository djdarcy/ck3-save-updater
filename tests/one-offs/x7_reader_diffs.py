r"""X7's measurement before one reader serves R31 and lint (the consolidate goal, 2026-11-23): where their two ways of
reading the same things disagree on real saves. Read-only.

    python -I tests/one-offs/x7_reader_diffs.py <save> [<save> ...]

For each save: (a) contract entries whose first vassal match differs between R31's `\n\t+vassal=` and lint's
`[\n\t ]vassal=` (and the same for liege=); (b) living characters where R31's dead test (`dead_data={` anywhere) and
lint's (`\n\tdead_data=`) disagree; (c) titles where R31's reader (structural entries, 4,096-byte window,
`\n\tholder=`) and lint's (`^\d+={` at column 0, the body to the next `\n}`, `_T_FIELD`) give a different key, holder
or de facto liege, or where one reader sees a title the other does not.
"""
import re
import sys

sys.path.insert(0, ".")
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import lint as L  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

V_R31, V_LINT = re.compile(rb"\n\t+vassal=(\d+)"), re.compile(rb"[\n\t ]vassal=(\d+)")
L_R31, L_LINT = re.compile(rb"\n\t+liege=(\d+)"), re.compile(rb"[\n\t ]liege=(\d+)")


def first(rx, b):
    m = rx.search(b)
    return m.group(1) if m else None


for p in sys.argv[1:]:
    g = read_save(p).gamestate
    name = p.replace("\\", "/").split("/")[-1][:44]
    cv = cl = n = 0
    for sec in ("vassal_contracts/active", "vassal_contracts/database"):
        try:
            blk = gs.locate(g, sec)
        except gs.GamestateError:
            continue
        for e in gs.iter_entries(g, *blk.body):
            b = g[e.open:e.close]
            n += 1
            cv += first(V_R31, b) != first(V_LINT, b)
            cl += first(L_R31, b) != first(L_LINT, b)
    dd = 0
    liv = gs.locate(g, "living")
    for e in gs.iter_entries(g, *liv.body):
        b = g[e.open:e.close]
        dd += (b"dead_data={" in b) != (b"\n\tdead_data=" in b)
    lt = gs.locate(g, "landed_titles/landed_titles")
    r31 = {}
    for e in gs.iter_entries(g, *lt.body):
        if e.key and e.key.isdigit():
            b = g[e.open:min(e.close, e.open + 4096)]
            k = re.search(rb'\n\t' + gs.TITLE_KEY_PREFIX + rb'key="?([\w\-\']+)', b)
            h, f = re.search(rb"\n\tholder=(\d+)", b), re.search(rb"\n\tde_facto_liege=(\d+)", b)
            r31[e.key] = (k.group(1) if k else None, h.group(1) if h else None, f.group(1) if f else None)
    lnt = {}
    for m in L._ENTRY_COL0.finditer(g, lt.open, lt.close):
        end = g.find(b"\n}", m.end(), lt.close)
        b = g[m.end():min(end if end > 0 else lt.close, m.end() + 4096)]
        lnt[m.group(1)] = tuple((x.group(1) if (x := L._T_FIELD[k].search(b)) else None)
                                for k in (b"key", b"holder", b"de_facto_liege"))
    only_r31, only_lint = set(r31) - set(lnt), set(lnt) - set(r31)
    differ = [t for t in set(r31) & set(lnt) if r31[t] != lnt[t]]
    print(f"{name:44} contracts {n}: vassal differs {cv}, liege differs {cl} | dead test differs {dd} | "
          f"titles {len(r31)}/{len(lnt)}: only R31 {len(only_r31)}, only lint {len(only_lint)}, differ {len(differ)}"
          + (f" e.g. {differ[0]} {r31[differ[0]]} {lnt[differ[0]]}" if differ else ""))
