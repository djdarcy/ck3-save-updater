"""Kind (a)'s acceptance, addendum E of the 19:51 design (2026-11-24): who holds the successors of what Thomas
(b_dassel -> b_corvey), Niccolo (b_monaco -> b_ventimiglia) and Flann (c_tivoli, b_tivoli -> c_segni, c_tuscolo,
c_gaeta; keeps d_latium) held, and the four noble houses' re-tiered titles (d_nf_* -> c_nf_*), in our R54 output and
in the game's 1.21 re-save of it.

Run: python -I tests/one-offs/thinking/kinda_addendum_e_holders.py <our 1.20 output> <the game's re-save>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

KEYS = ["b_dassel", "b_corvey", "b_monaco", "b_ventimiglia", "c_tivoli", "b_tivoli", "c_segni", "c_tuscolo",
        "c_gaeta", "d_latium"] + [f"{t}_nf_{h}" for h in ("doukas", "melissenos", "skleros", "phokas")
                                  for t in ("d", "c")]
for label, path in (("our output", sys.argv[1]), ("the game's re-save", sys.argv[2])):
    land = Land(read_save(path).gamestate)
    realm = land.realm()
    print(f"== {label}")
    for k in KEYS:
        if k.encode() not in land.by_key:
            print(f"  {k:18} (no such title)")
            continue
        h = land.holder_of(k.encode())
        print(f"  {k:18} {land.who(h) if h else '(unheld)'}{'  [realm]' if h in realm else ''}")
