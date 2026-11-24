"""Kind (a)'s load check (2026-11-24): after the game converts our R54 output, do the four counts E20 found cut loose
(Konrad, Aimery, Cnes, Everardo) still have a liege, and are they in the player's realm?

Run: python -I tests/one-offs/thinking/kinda_four_counts_after_load.py <our 1.20 output> <the game's re-save of it>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

FOUR = {b"67121329": "Konrad", b"16826551": "Aimery", b"57365": "Cnes", b"77646": "Everardo"}


def held(land: Land, c: bytes) -> list[str]:
    return sorted(f[b"key"].decode() for t, f in land.realms.titles.items()
                  if f[b"key"] and land.holder_of(f[b"key"]) == c and not f[b"key"].startswith(b"b_"))


for label, path in (("our output", sys.argv[1]), ("the game's re-save", sys.argv[2])):
    land = Land(read_save(path).gamestate)
    realm = land.realm()
    print(f"== {label}: the player {land.who(land.player)}")
    for c, name in FOUR.items():
        lieges = sorted(land.lieges.get(c) or ())                 # contracts_by_vassal: vassal -> set of lieges
        print(f"  {name} ({c.decode()}): holds {held(land, c)}; "
              f"liege {', '.join(land.who(x) for x in lieges) or 'NONE'}; "
              f"in the player's realm: {c in realm}")
