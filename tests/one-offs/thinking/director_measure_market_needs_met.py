"""How much of what markets need do they get: a new game against a migrated and a game-converted campaign.

Each market in a save lists, per trade good and per category of goods, `need`, `production`, `import`,
`distribution_import`, `export`, `surplus`. For every row with need > 0 this takes
    supplied = production + import + distribution_import      (capped at need)
and reports, per save and separately for goods and categories: rows with a need; total need; share supplied;
rows fully supplied; rows with nothing supplied; and the totals of production, import and export.
The formula is the probe's reading of the fields, not the game's own definition: it is stated so it can be
checked. Read-only.

Known-answer: 922 markets in the new game and in the migrated re-save, 902 in the migrated soak.

Run: python -X utf8 <this file>     (from the repository root)
"""
import os
import re
import sys

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ck3_save_migrator.savefile import read_save  # noqa: E402
from measure_market_health import SAVES, entries, section  # noqa: E402

ROW = re.compile(rb"\d+=\{\s*need=(-?[\d.]+)\s*import_only_need=(-?[\d.]+)\s*production=(-?[\d.]+)\s*surplus=(-?[\d.]+)\s*"
                 rb"import=(-?[\d.]+)\s*export=(-?[\d.]+)\s*distribution_import=(-?[\d.]+)")


def block(txt, key):
    i = txt.find(key + b"={")
    if i < 0:
        return b""
    depth, j = 0, txt.index(b"{", i)
    k = j
    while k < len(txt):
        c = txt[k]
        if c == 123:
            depth += 1
        elif c == 125:
            depth -= 1
            if depth == 0:
                return txt[j:k + 1]
        k += 1
    return txt[j:]


print(f"{'save':24} {'kind':10} {'mkts':>5} {'rows w/ need':>12} {'total need':>11} {'supplied':>9} "
      f"{'fully':>7} {'nothing':>8} {'production':>11} {'import':>9} {'distr.imp':>9} {'export':>9}")
for label, path in SAVES:
    if not os.path.exists(path):
        print("MISSING", label)
        continue
    data = max((m.data for m in read_save(path).members), key=len)
    mk = entries(section(data, b"trade_markets"))
    for kind, key in (("goods", b"good_balances"), ("categories", b"category_balances")):
        rows = need = sup = full = none = prod = imp = dimp = exp = 0.0
        for _id, txt in mk:
            for m in ROW.finditer(block(txt, key)):
                n, _io, p, _s, i, e, d = (float(x) for x in m.groups())
                prod += p
                imp += i
                dimp += d
                exp += e
                if n > 0:
                    rows += 1
                    need += n
                    got = min(n, p + i + d)
                    sup += got
                    full += got >= n - 1e-9
                    none += got <= 1e-9
        share = f"{100 * sup / need:8.1f}%" if need else "       -"
        print(f"{label:24} {kind:10} {len(mk):5} {int(rows):12} {need:11.0f} {share} "
              f"{100 * full / rows if rows else 0:6.1f}% {100 * none / rows if rows else 0:7.1f}% "
              f"{prod:11.0f} {imp:9.0f} {dimp:9.0f} {exp:9.0f}")
