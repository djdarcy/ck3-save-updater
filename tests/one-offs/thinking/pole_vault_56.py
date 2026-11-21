"""EMERGING E3: are the 56 cultures listing Pole Vault in ours-1.20 exactly the transplanted (new-map) cultures?

Prediction, written before the run (2026-11-21, the Director's /emerging test unit): the 56 are exactly the cultures
whose template original-1.8 does not have (the transplant "brings in 55 cultures", docs/what-the-tool-adds-1.8-to-1.20.md),
plus one not yet named. What would show it false: a culture listing Pole Vault whose template the 1.8 save already had,
or a transplanted culture without it.

Usage: python -I tests/one-offs/thinking/pole_vault_56.py <ours-1.20> <original-1.8>
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


def cultures(g):
    out = {}
    for e in gs.iter_entries(g, *gs.locate(g, "culture_manager/cultures").body):
        if not e.key:
            continue
        b = g[e.open:e.close]
        t = re.search(rb'culture_template="?([a-z_0-9]+)', b)
        n = re.search(rb'\n\t+name="([^"]*)"', b)
        out[e.key.decode()] = (t.group(1).decode() if t else None, n.group(1).decode() if n else "?",
                               b"innovation_pole_vault" in b)
    return out


def main(ours, orig):
    o, r = cultures(read_save(ours).gamestate), cultures(read_save(orig).gamestate)
    old_templates = {t for t, _, _ in r.values() if t}
    pv = {k for k, (_, _, p) in o.items() if p}
    new = {k for k, (t, _, _) in o.items() if t and t not in old_templates}
    print(f"ours-1.20 cultures {len(o)}; listing Pole Vault {len(pv)}; template absent from original-1.8 {len(new)}; "
          f"original-1.8 cultures {len(r)} ({sum(1 for t, _, _ in r.values() if t)} with a template)")
    print(f"both {len(pv & new)}; Pole Vault but an old template {len(pv - new)}; new template without it {len(new - pv)}")
    for k in sorted(pv - new, key=int)[:10]:
        print("  PV, old template:", k, o[k][:2])
    for k in sorted(new - pv, key=int)[:10]:
        print("  new template, no PV:", k, o[k][:2])
    nt = {k for k, (t, _, _) in o.items() if not t}
    print(f"ours cultures with no template: {len(nt)}; of them listing PV: {len(nt & pv)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
