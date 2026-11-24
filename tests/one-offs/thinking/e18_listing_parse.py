"""E18: read what e18_list_realm.txt made the game log (the player's realm, every vassal or below of the played
character), and compare it with the land check's own reading of the same save. Read-only.

The game writes, per character, a debug.log line ending "E18 VASSAL" (or "E18 PLAYER") followed by its scope line,
in either of the two forms E10 found: "(Internal ID 68823) weak (Character - 68823)" or "(Internal ID: 110857 -
Historical ID 217207) weak (Character - 110857)". The id after "Character -" is read in both.

Prints: the known answer (Karacik 54543 listed, Bickili 33575221 not); the game's realm size against the land check's;
and for the rulers the land check reads with a liege who pay none (E18's 107), how many are inside each reading, and
any inside the land check's realm but not the game's (the director's question).

Usage: python -I tests/one-offs/thinking/e18_listing_parse.py <debug.log> <the same save>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import land as L  # noqa: E402
from ck3_save_migrator import realms as R  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

CHAR = re.compile(r"weak \(Character - (\d+)\)")
_PAYS = re.compile(rb"\n\t\t(?:liege_tax|strength_for_liege)=")


def listed(path: str) -> tuple[set[str], set[str], bool]:
    lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    vassals, players, ended = set(), set(), False
    for i, ln in enumerate(lines):
        tail = ln.rstrip()
        if tail.endswith("E18 VASSAL") or tail.endswith("E18 PLAYER"):
            m = CHAR.search(lines[i + 1]) if i + 1 < len(lines) else None
            (vassals if tail.endswith("VASSAL") else players).add(m.group(1) if m else "?")
        elif tail.endswith("E18 END"):
            ended = True
    return vassals, players, ended


def main(log: str, save: str) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    vassals, players, ended = listed(log)
    print(f"game listing: {len(vassals)} vassals or below, players {sorted(players)}, END seen: {ended}, "
          f"unread ids: {sum(1 for v in vassals if v == '?')}")
    print(f"known answer: Karacik 54543 listed {'54543' in vassals}; Bickili 33575221 listed {'33575221' in vassals}")
    g = read_save(save).gamestate
    land = L.Land(g)
    ours = {c.decode() for c in land.realm()} - {land.player.decode() if land.player else ""}
    game = set(vassals)
    print(f"land check realm (without the player): {len(ours)}; game's: {len(game)}; both {len(ours & game)}; "
          f"ours only {len(ours - game)}; game's only {len(game - ours)}")
    pays = set()
    for e in R._blocks(g, "living"):
        if e.key and e.key.isdigit() and _PAYS.search(g[e.open:e.close]):
            pays.add(e.key.decode())
    landed_ours_only = sorted(c for c in ours - game if land.realms.domains.get(c.encode()))
    nonpayers_inside = sorted(c for c in ours if land.realms.domains.get(c.encode()) and c not in pays)
    print(f"landed rulers inside our realm but not the game's: {len(landed_ours_only)}")
    for c in landed_ours_only[:20]:
        print(f"  {land.who(c.encode())} pays a liege: {c in pays}")
    print(f"E18's non-payers inside our realm: {len(nonpayers_inside)}; of these listed by the game: "
          f"{sum(1 for c in nonpayers_inside if c in game)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
