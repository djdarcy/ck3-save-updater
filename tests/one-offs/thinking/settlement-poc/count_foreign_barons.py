"""Addenda K and L (the settlement DWP), the count before the family ladder: baronies whose de facto liege is a county
held by someone who is neither the barony's holder nor above him (the holder is not the count, and no chain of vassal
contracts leads from him to the count). Each is split by whether the holder rules other land (the ladder's case: his
family, then the count) or holds nothing else (addendum K: he stays, as the count's vassal), and by whether the barony
is new (absent from the save the update read).

    python -I tests/one-offs/thinking/settlement-poc/count_foreign_barons.py OUTPUT.ck3 [READ.ck3]

Read-only.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_won_courts import contracts, people          # noqa: E402
from ck3_save_migrator import translate as T            # noqa: E402
from ck3_save_migrator.savefile import read_save        # noqa: E402


def titles(g: bytes) -> dict[int, tuple[str, int | None, int | None]]:
    """title id -> (key, holder, de facto liege title id)"""
    out = {}
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        b = g[e.start:e.end]
        # the 1.21 game writes "\ttype=title_type_default_static\tkey=b_x" on one line; our outputs "\n\tkey=b_x"
        k = re.search(rb"[\n\t]key=\"?([\w-]+)", b)
        h = re.search(rb"\n\tholder=(\d+)", b)
        lg = re.search(rb"\n\tde_facto_liege=(\d+)", b)
        out[i] = (k.group(1).decode() if k else "", int(h.group(1)) if h else None, int(lg.group(1)) if lg else None)
    return out


def main(out_p: str, read_p: str | None) -> int:
    g = read_save(out_p).gamestate
    ti, pp, kc = titles(g), people(g), contracts(g)
    liege_of = {v: lg for v, lg in kc.values()}
    before = {k for k, _h, _l in titles(read_save(read_p).gamestate).values()} if read_p else None

    def above(h, count):
        seen = set()
        while h is not None and h not in seen:
            if h == count:
                return True
            seen.add(h)
            h = liege_of.get(h)
        return False

    n, ex = Counter(), {}
    for i, (k, h, lg) in ti.items():
        if not k.startswith("b_") or h is None or lg not in ti or not ti[lg][0].startswith("c_"):
            continue
        count = ti[lg][1]
        if count is None or above(h, count):
            continue
        other = [t for t in pp.get(h, {}).get("domain", []) if int(t) != i]
        kind = ("the holder stands above the count" if above(count, h) else
                "rules other land" if other else "holds nothing else") + (
            "" if before is None else (", new barony" if k not in before else ", old barony"))
        n[kind] += 1
        ex.setdefault(kind, []).append((k, h, ti[lg][0], count))
    print(f"{Path(out_p).name}: {sum(n.values())} baronies whose county's count is neither holder nor above: {dict(n)}")
    for kind, rows in ex.items():
        print(f"  {kind}: {rows[:6]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
