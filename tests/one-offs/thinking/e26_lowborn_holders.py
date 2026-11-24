"""E26 (the director, 2026-11-24): the game's "create_dynamic_title ... title_type_merchant_family ... intended holder
'...' is a lowborn" refusals in our runs. For each, the run, its input save, the candidate, and whether the candidate
was already a living character in that input save (carried by our update or the game's conversion) or is absent from
it (made by the game during play).

Run: python -I tests/one-offs/thinking/e26_lowborn_holders.py "<save games folder>"
Read-only.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.savefile import read_save  # noqa: E402

LOWBORN = re.compile(r"intended holder '([^']*)' is a lowborn")


def main(save_games: str) -> None:
    cache: dict = {}
    for log in sorted((ROOT / "private" / "data" / "runs").glob("*/logs/error.log")):
        lines = [x for x in log.read_text(encoding="utf-8", errors="replace").splitlines()
                 if "create_dynamic_title" in x and "lowborn" in x]
        if not lines:
            continue
        run = log.parents[1]
        inp = (run / "cmdline.txt").read_text(encoding="utf-8").split("-loadsave=")[-1].strip()
        p = Path(save_games) / inp
        if p not in cache:
            try:
                g = read_save(p).gamestate
                lv, dd = g.find(b"\nliving={"), g.find(b"\ndead_unprunable={")
                cache[p] = g[lv:dd] if 0 < lv < dd else g
            except Exception as ex:  # noqa: BLE001 -- a probe: say why and go on
                cache[p] = None
                print(f"{run.name}: input {inp} unreadable ({type(ex).__name__})")
        for x in lines:
            m = LOWBORN.search(x)
            holder = m.group(1) if m else "?"
            cid = re.search(r"Internal ID (\d+)", holder)
            living = cache[p]
            if living is None or cid is None:
                where = "unknown"
            elif re.search(rb"\n\t" + cid.group(1).encode() + rb"=\{", living):
                where = "living in the input save"
            else:
                where = "absent from the input: made by the game in play"
            print(f"{run.name} | {inp[:48]} | {holder[:72]} | {where}")


if __name__ == "__main__":
    main(sys.argv[1])
