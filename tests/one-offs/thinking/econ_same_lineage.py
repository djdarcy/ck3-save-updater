"""The director's market-needs measure (director_measure_market_needs_met.py, 2026-11-24), on saves given as
arguments, so a soak is compared with its own input and not with a save of another tool version (the trap E28 fell
into: the 922 and 902 markets came from two lineages).

Formula, unchanged from his: for every good or category row with need > 0, supplied = production + import +
distribution_import, capped at need; reported per save: markets, total need, share supplied, and total production.
It is his reading of the fields, not the game's own definition.

Run: python -I tests/one-offs/thinking/econ_same_lineage.py <label>=<save> [<label>=<save> ...]
Read-only.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.savefile import read_save  # noqa: E402

ROW = re.compile(rb"\d+=\{\s*need=(-?[\d.]+)\s*import_only_need=(-?[\d.]+)\s*production=(-?[\d.]+)\s*surplus=(-?[\d.]+)\s*"
                 rb"import=(-?[\d.]+)\s*export=(-?[\d.]+)\s*distribution_import=(-?[\d.]+)")
ENTRY = re.compile(rb"\n\t\t\d+=\{\n\t\t\tlocation=")


def block(txt: bytes, key: bytes) -> bytes:
    i = txt.find(key + b"={")
    if i < 0:
        return b""
    depth, j = 0, txt.index(b"{", i)
    for k in range(j, len(txt)):
        c = txt[k]
        if c == 123:
            depth += 1
        elif c == 125:
            depth -= 1
            if depth == 0:
                return txt[j:k + 1]
    return txt[j:]


def main(args: list[str]) -> None:
    print(f"{'save':34} {'date':>10} {'kind':10} {'mkts':>5} {'total need':>11} {'supplied':>9} {'production':>11}")
    for arg in args:
        label, path = arg.split("=", 1)
        g = read_save(path).gamestate
        date = re.search(rb"\n\s*date=([\d.]+)", g[:200000]).group(1).decode()
        tm = block(g, b"\ntrade_markets")
        starts = [m.start() for m in ENTRY.finditer(tm)] + [len(tm)]
        markets = [tm[a:b] for a, b in zip(starts, starts[1:])]
        for kind, key in (("goods", b"good_balances"), ("categories", b"category_balances")):
            need = sup = prod = 0.0
            for txt in markets:
                for m in ROW.finditer(block(txt, key)):
                    n, _io, p, _s, i, _e, d = (float(x) for x in m.groups())
                    prod += p
                    if n > 0:
                        need += n
                        sup += min(n, p + i + d)
            share = f"{100 * sup / need:8.1f}%" if need else "       -"
            print(f"{label:34} {date:>10} {kind:10} {len(markets):5} {need:11.0f} {share} {prod:11.0f}")


if __name__ == "__main__":
    main(sys.argv[1:])
