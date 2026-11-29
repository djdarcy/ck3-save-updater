"""E56: count the vassal contracts whose vassal holds no title (an empty domain), and of those, the ones whose liege
holds none either. A game-written save is the control: if it has none, such a contract is ours.

    python -I tests/one-offs/thinking/settlement-poc/count_titleless_vassals.py SAVE.ck3 [SAVE.ck3 ...]

Read-only.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_won_courts import contracts, people          # noqa: E402
from ck3_save_migrator.savefile import read_save        # noqa: E402


def main(paths: list[str]) -> int:
    for p in paths:
        g = read_save(p).gamestate
        ppl, kc = people(g), contracts(g)
        n = Counter()
        ex = []
        for i, (v, lg) in kc.items():
            pv = ppl.get(v)
            if pv is None:
                n["vassal not living"] += 1
            elif not pv["domain"]:
                n["vassal holds nothing"] += 1
                if not ppl.get(lg, {}).get("domain"):
                    n["  ... and the liege holds nothing"] += 1
                if len(ex) < 6:
                    ex.append((i, v, lg))
        print(f"{Path(p).name}: {len(kc)} contracts; {dict(n)}; e.g. {ex}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
