"""E47's known answer: every county whose capital barony, as the save marks it (`capital_barony=yes`), is not the first
barony listed under the county in the game's `common/landed_titles` (the premise of lint's check_capital_holders and
of settlement_ck3.arenas).

For each save given: one row per held county where the two differ, with the county, the save's flagged capital, the
file's first barony, the county's holder, and who holds each of the two baronies. Also the subset where the
file-order capital is held by someone other than the count (lint's warning) while the flagged one is the count's
(the false positives). Read-only; writes the rows to a TSV beside the given output path.

    python -I tests/one-offs/thinking/e47_capital_flag_vs_file_order.py <out.tsv> <label>=<save> [...]

Written 2026-11-26 for the lead (E47).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import deadtitles as D  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.toolbox import relations as R  # noqa: E402

LANDED = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game\common\landed_titles")
FLAG = re.compile(rb"(?:^|\s)capital_barony=yes")


def first_listed() -> dict[str, str]:
    parent, _ = D.title_tree(LANDED)
    out: dict[str, str] = {}
    for k, p in parent.items():
        if k.startswith("b_") and p and p.startswith("c_") and p not in out:
            out[p] = k
    return out


def read(path: str):
    g = read_save(path).gamestate
    s = R.Side.read(g, (R.TITLE_KIND,))
    hold, dj, flagged = {}, {}, {}
    for tid, e in s.entries[R.TITLE_KIND].items():
        k = s.title_key.get(tid)
        if not k:
            continue
        for path_, _, o in R.T.references(g, e, R.TITLE_KIND):
            if path_ == "holder":
                hold[k] = o
            elif path_ == "de_jure_liege":
                dj[k] = s.title_key.get(o)
        if k.startswith("b_") and FLAG.search(g[e.open:e.close]):
            flagged[dj.get(k)] = k
    return hold, flagged


def main(argv: list[str]) -> int:
    out, specs = Path(argv[0]), argv[1:]
    first = first_listed()
    rows = ["save\tcounty\tflagged capital\tfile-order first\tcounty holder\tflagged held by\tfile-order held by"
            "\tlint false positive"]
    for spec in specs:
        label, _, path = spec.partition("=")
        hold, flagged = read(path)
        differ = fp = 0
        for c in sorted(k for k in hold if k.startswith("c_")):
            fc, ff = flagged.get(c), first.get(c)
            if fc is None or ff is None or fc == ff:
                continue
            differ += 1
            false_pos = hold.get(ff) not in (None, hold[c]) and hold.get(fc) == hold[c]
            fp += false_pos
            rows.append(f"{label}\t{c}\t{fc}\t{ff}\t{hold[c]}\t{hold.get(fc)}\t{hold.get(ff)}\t{'yes' if false_pos else ''}")
        print(f"{label}: {differ} held counties where the flagged capital is not the file's first barony; "
              f"{fp} of them would be lint false positives")
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"rows: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
