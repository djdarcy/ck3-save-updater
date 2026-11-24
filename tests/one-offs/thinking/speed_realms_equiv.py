"""The speed unit: realms.Realms and contracts_by_vassal searched in place, against the old slicing, on real saves.

Run: python -I tests/one-offs/thinking/speed_realms_equiv.py <gamestate> [<gamestate> ...]

The old reading (a slice of every block, then a search) is re-implemented here verbatim from v0.6.76 and compared
with the package's new reading: same titles, domains, filed-dead set and contracts, plus both times. Read-only.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import realms as R  # noqa: E402


def old_living(g):
    domains, dead = {}, set()
    for e in R._blocks(g, "living"):
        if e.key and e.key.isdigit():
            body = g[e.open:e.close]
            d = R._DOMAIN.search(body)
            domains[e.key] = d.group(1).split() if d else []
            if b"\n\tdead_data=" in body:
                dead.add(e.key)
    return domains, dead


def old_contracts(g):
    out = {}
    for sec in R.CONTRACT_SECTIONS:
        for e in R._blocks(g, sec):
            body = g[e.open:e.close]
            v = R._VASSAL.search(body)
            if v:
                lieges = out.setdefault(v.group(1), set())
                lg = R._LIEGE.search(body)
                if lg:
                    lieges.add(lg.group(1))
    return out


def main(paths):
    for p in paths:
        g = Path(p).read_bytes()
        t0 = time.perf_counter(); od, odead = old_living(g); oc = old_contracts(g); t1 = time.perf_counter()
        r = R.Realms(g); nc = R.contracts_by_vassal(g); t2 = time.perf_counter()
        same = (od == r.domains, odead == r.filed_dead, oc == nc)
        print(f"{p}: domains/dead/contracts same {same}; {len(od)} living, {len(oc)} vassals; "
              f"old living+contracts {t1 - t0:.2f}s, new Realms+contracts {t2 - t1:.2f}s")


if __name__ == "__main__":
    main(sys.argv[1:])
