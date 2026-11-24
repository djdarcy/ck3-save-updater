"""E21: what the ten restored barons the game does not count in the realm have in common that the other restored
barons do not (the director's question, 2026-11-23).

Run: python -I tests/one-offs/thinking/e21_ten_vs_rest.py <witness> <the game's re-save> <the repaired save> <game listing debug.log>

A barony counts as R37's when its holder in the re-save differs from the witness's and the repaired save gives it back
to the witness's holder. For each such baron: in the game's listing or not; his contract's liege and its `levels`; the
liege's government; the barony's 1.21 county (its de jure liege in the repaired save) and who holds it; whether the
liege holds that county. Read-only.
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import realms as R  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

_DJ = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"de_jure_liege=(\d+)")
_GOV = re.compile(rb"\n\t+government=\"?([\w]+)")
_VASSAL = re.compile(rb"[\n\t ]vassal=(\d+)")
_LIEGE = re.compile(rb"[\n\t ]liege=(\d+)")
_LEVELS = re.compile(rb"levels=\{([^}]*)\}")


def contracts(g):
    out = {}
    for sec in R.CONTRACT_SECTIONS:
        for e in R._blocks(g, sec):
            v = _VASSAL.search(g, e.open, e.close)
            if v:
                lg = _LIEGE.search(g, e.open, e.close)
                lv = _LEVELS.search(g, e.open, e.close)
                out[v.group(1)] = (lg.group(1) if lg else None, lv.group(1).split() if lv else None, e.key)
    return out


def governments(g):
    out = {}
    for e in R._blocks(g, "living"):
        if e.key and e.key.isdigit() and (m := _GOV.search(g, e.open, e.close)):
            out[e.key] = m.group(1).decode()
    return out


def main(wit_p, re_p, rep_p, log_p):
    lw, lre = Land(read_save(wit_p).gamestate), Land(read_save(re_p).gamestate)
    g = read_save(rep_p).gamestate
    lr = Land(g)
    listed = set(re.findall(rb"Character - (\d+)\)", Path(log_p).read_bytes()))
    con, gov = contracts(g), governments(g)
    dj = {}
    for e in R._blocks(g, "landed_titles/landed_titles"):
        if e.key and e.key.isdigit() and (m := _DJ.search(g, e.open, min(e.close, e.open + 4096))):
            dj[e.key] = m.group(1)
    keyof = {t: f[b"key"] for t, f in lr.realms.titles.items()}
    rows = []
    for key, t in lr.by_key.items():
        if not key.startswith(b"b_"):
            continue
        hw, hre, hr = lw.holder_of(key), lre.holder_of(key), lr.holder_of(key)
        if hw and hre != hw and hr == hw:
            lg, lv, cid = con.get(hr, (None, None, None))
            county = dj.get(t)
            ch = lr.realms.holder(county) if county else None
            rows.append(dict(barony=key.decode(), baron=hr, listed=hr in listed, liege=lg, levels=" ".join(
                x.decode() for x in lv) if lv else "-", liege_gov=gov.get(lg, "?"), baron_gov=gov.get(hr, "?"),
                county=(keyof.get(county) or b"?").decode(), liege_holds_county=(ch == lg) if lg else None,
                contract=cid.decode() if cid else "-"))
    ten = [r for r in rows if not r["listed"]]
    rest = [r for r in rows if r["listed"]]
    print(f"R37-restored baronies found: {len(rows)}; not in the game's listing: {len(ten)}; listed: {len(rest)}")
    for name in ("levels", "liege_gov", "baron_gov", "liege_holds_county"):
        print(f"\n{name}:\n  the not-listed: {Counter(r[name] for r in ten).most_common(6)}"
              f"\n  the listed:     {Counter(r[name] for r in rest).most_common(6)}")
    print("\nthe not-listed, one by one:")
    for r in ten:
        print(f"  {r['barony']}: baron {r['baron'].decode()} ({r['baron_gov']}), liege {r['liege'].decode() if r['liege'] else '-'}"
              f" ({r['liege_gov']}), levels {r['levels']}, county {r['county']}, liege holds it {r['liege_holds_county']},"
              f" contract {r['contract']}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
