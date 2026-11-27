"""How many baronies each county flags as its capital (`capital_barony=yes`), per save.

Seen 2026-11-26 while reading the capital warnings left after unit 4's consumer (2b): in the route's output c_jiuquan
flags only b_dongting, a campaign barony that was the capital of its OLD county and moved into c_jiuquan with its
flag, held by the baron the settlement's swap gave it to; and five other swap counties flag no barony at all. The
game takes a flagged capital for the count at load (E47). This counts, per save, the counties with 0, 1 and 2 or more
flagged baronies (by each barony's de jure county), and lists the ones that are not exactly 1 and are held.

    python -I tests/one-offs/thinking/capital_flags_per_county.py [label=save.ck3 ...]

With no arguments: the route's and the 1.20 path's outputs, their two inputs, and the 1.21 reference (the control: a
game-written save). Read-only.
"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import settlement_ck3 as A        # noqa: E402
from ck3_save_migrator import translate as T             # noqa: E402
from ck3_save_migrator.savefile import read_save         # noqa: E402
from ck3_save_migrator.transplant import TITLES, TitleView  # noqa: E402

DOCS = Path.home() / "Documents/Paradox Interactive/Crusader Kings III/save games"
DEFAULT = [
    ("reference 1.21 (game-written)", ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"),
    ("1.8.1 original", ROOT / "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"),
    ("v17 (1.20 input)", DOCS / "MIGRATE_TEST__v17.ck3"),
    ("route output", ROOT / "private/data/identity/out/tree/route.ck3"),
    ("1.20 path output", ROOT / "private/data/identity/out/tree/v17.ck3"),
    ("kindb_loaded (the game's save of our output)", DOCS / "MIGRATE_TEST__kindb_loaded.ck3"),
]


def read(path: Path):
    g = read_save(path).gamestate
    ti = A._titles(g)
    key_of = {i: k for k, (i, _) in ti.items()}
    ent = dict(T.entries(g, TITLES))
    tv = TitleView(g, ent)
    flagged, baronies = collections.defaultdict(list), collections.Counter()
    for i in ent:
        k = key_of.get(i, "")
        if not k.startswith("b_"):
            continue
        c = key_of.get(tv.de_jure(i))
        if c is None:
            continue
        baronies[c] += 1
        if tv.capital_barony(i):
            flagged[c].append((k, tv.holder(i)))
    return ti, flagged, baronies


def main(argv: list[str]) -> int:
    saves = [(a.split("=", 1)[0], Path(a.split("=", 1)[1])) for a in argv] or DEFAULT
    for label, path in saves:
        if not path.exists():
            print(f"{label}: not found ({path})")
            continue
        ti, flagged, baronies = read(path)
        held = [c for c in baronies if c.startswith("c_") and ti.get(c, (None, None))[1] is not None]
        n = collections.Counter(min(len(flagged.get(c, [])), 2) for c in held)
        wrong_holder = [c for c in held if len(flagged.get(c, [])) == 1 and flagged[c][0][1] != ti[c][1]]
        print(f"{label}: {len(held)} held counties; capital flags 0: {n[0]}, 1: {n[1]}, 2+: {n[2]}; "
              f"exactly one flag held by someone other than the count: {len(wrong_holder)}")
        for c in sorted(c for c in held if len(flagged.get(c, [])) != 1)[:12]:
            print(f"    {c} (count {ti[c][1]}): {flagged.get(c, [])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
