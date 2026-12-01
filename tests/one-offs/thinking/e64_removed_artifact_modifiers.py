"""E64: the artifact modifiers 1.21 removed -- which a save uses, on how many artifacts, and whose (read only).

Row E64 of the emerging track: at the 1.21 load the game turns a removed modifier's name into "" on an artifact.
This probe (1) diffs the artifact modifier names defined by two game folders, quoting each removed one's 1.20
definition; (2) counts, in a save, the artifacts whose `modifiers` list names a removed one; (3) says whose those
artifacts are: the player's, the realm's (rulers and courtiers), outside it, or a dead or unknown holder's.

Prediction, written before the first run (2026-11-30 20:5x, the generalist worker): the save uses only the five
names E64 saw blanked (23 artifacts), no other of the removed ones; most of the 23 are held outside the player's
realm (the realm holds about a third of the artifacts: 1,707 of 4,757 on the 1.20 save).
What would prove it wrong: a removed name on an artifact that E64's pair did not show as blanked (then the game
keeps some removed names), or a count other than 23.

Usage: python -I -X utf8 tests/one-offs/thinking/e64_removed_artifact_modifiers.py <old game dir> <new game dir> <save>
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ck3_save_migrator import artifacts as A  # noqa: E402
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import holder_scope as H  # noqa: E402
from ck3_save_migrator.characters import CharacterIndex  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

print("imported from:", Path(A.__file__).parent)
DEF = re.compile(r"(?m)^(artifact_[a-z0-9_]+)\s*=\s*\{([^{}]*)\}")


def defs(game: str) -> dict[str, str]:
    out = {}
    for f in sorted(Path(game, "common", "modifiers").glob("*.txt")):
        for m in DEF.finditer(f.read_text(encoding="utf-8-sig", errors="replace")):
            out[m.group(1)] = " ".join(m.group(2).split())
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    old, new = defs(argv[0]), defs(argv[1])
    removed = sorted(set(old) - set(new))
    print(f"artifact modifiers defined on one line: old {len(old)}, new {len(new)}, removed {len(removed)}, "
          f"added {len(set(new) - set(old))}")
    g = read_save(argv[2]).gamestate
    arts = A.artifacts(g)
    uses: dict[str, list[int]] = defaultdict(list)
    undefined = Counter()
    for i, a in arts.items():
        open_ = g.index(b"{", a.start)
        for child in gs.iter_entries(g, open_ + 1, a.end - 1):
            if child.key in (b"modifiers", "modifiers"):
                for name in g[child.open + 1:child.close].split():
                    n = name.decode().strip('"')
                    if n in old and n not in new:
                        uses[n].append(i)
                    elif n and n not in new:
                        undefined[n] += 1
    ix = CharacterIndex(g)
    realm, player = H.realm_members(g, ix)
    living = set(ix.living) if hasattr(ix, "living") else None
    hit = sorted({i for ids in uses.values() for i in ids})
    print(f"\nsave {Path(argv[2]).name}: {len(arts)} artifacts; {len(hit)} name a removed modifier; player {player}")
    for n in removed:
        if uses.get(n):
            print(f"  {len(uses[n]):>3}  {n} = {{ {old[n]} }}")
    whose = Counter()
    for i in hit:
        o = arts[i].owner
        whose["the player" if o == player else "the realm (not the player)" if o in realm
              else "no owner" if o is None else "outside the realm, or dead"] += 1
        print(f"    artifact {i} {arts[i].name!r} type={arts[i].type or '(none)'} owner={o}"
              f"{' PLAYER' if o == player else ' realm' if o in realm else ''}")
    print("whose:", dict(whose))
    print(f"\nnames on artifacts that the new game does not define on one line and the old game did not either: "
          f"{len(undefined)} distinct, {sum(undefined.values())} uses; top: {undefined.most_common(8)}")
    print("\nremoved, not used by this save:", len([n for n in removed if not uses.get(n)]))
    for n in removed:
        print(f"  {n} = {{ {old[n]} }}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
