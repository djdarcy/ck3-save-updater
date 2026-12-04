"""house_from_mother, arm B of the probe: the same save as arm A with one character's mark taken out by hand.

Arm A is `ck3update edit <1.21.1 save> set-house <who> mother`, which writes `house_from_mother=yes` on a save
whose layout carries the field (the director's addendum B of the set-house design, 2026-12-04). Arm B is that
output with the one line removed from that one character, so the game meets a character of the mother's house
without the mark on a save where everyone else has it. One load of each shows whether the game adds the mark
itself (then our write is a courtesy) or leaves it off (then our write is needed).

Writes one new file, named by the caller, and refuses any name that does not start with MIGRATE_TEST__.
It never writes in place and never touches the save folder unless the caller names a path there.

Usage: python -I -X utf8 tests/one-offs/thinking/house_from_mother_arm_b.py <arm A save> <arm B output> <character id>
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.characters import CharacterIndex  # noqa: E402
from ck3_save_migrator.savefile import read_save, write_save  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 3 or not argv[2].isdigit():
        print(__doc__)
        return 2
    src, out, cid = Path(argv[0]), Path(argv[1]), int(argv[2])
    if not out.name.startswith("MIGRATE_TEST__"):
        sys.exit("refused: the output must be a MIGRATE_TEST__ copy")
    if out.exists():
        sys.exit(f"refused: {out} exists")
    s = read_save(src)
    g = s.gamestate
    e = CharacterIndex(g).living.get(cid)
    if e is None:
        sys.exit(f"refused: no living character {cid}")
    nl = b"\r\n" if b"\r\n" in g[e.open:e.open + 200] else b"\n"
    line = b"\thouse_from_mother=yes" + nl
    at = g.find(b"\n" + line, e.open, e.close)
    if at < 0 or g.count(b"\n" + line, e.open, e.close) != 1:
        sys.exit(f"refused: {cid}'s entry does not hold exactly one house_from_mother=yes line (is this arm A?)")
    at += 1
    s.set_gamestate(g[:at] + g[at + len(line):])
    write_save(s, out)
    print(f"wrote {out}: removed {line!r} from character {cid} at {at}; "
          f"{g.count(b'house_from_mother=yes') - 1:,} other characters still carry it")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
