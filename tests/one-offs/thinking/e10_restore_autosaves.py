"""Put the player's autosaves back from a run's autosave guard, after a game left open past the launcher overwrote them
(2026-11-21, run e10-repaired-soak1: the game stayed open 45 minutes after the launcher stopped waiting, and wrote
autosave.ck3, _1 and _2 at 18:57-19:01). Does what the launcher's guard does on a normal exit: the game's copy is kept
in the run folder as soak__<name>, the player's original is restored, and each is verified by sha256. Copies only;
nothing is deleted.

Usage: python -I tests/one-offs/thinking/e10_restore_autosaves.py <run folder> <save games folder>
"""
import hashlib
import shutil
import sys
from pathlib import Path


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(run, saves):
    guard, live = Path(run) / "autosave-guard", Path(saves)
    for g in sorted(guard.glob("autosave*.ck3")):
        cur = live / g.name
        if cur.exists() and sha(cur) == sha(g):
            print(f"{g.name}: already the player's (unchanged)")
            continue
        if cur.exists():
            kept = Path(run) / f"soak__{g.name}"
            shutil.copy2(cur, kept)
            assert sha(kept) == sha(cur), f"{g.name}: the kept copy differs"
        shutil.copy2(g, cur)
        ok = sha(cur) == sha(g)
        print(f"{g.name}: the game's copy kept as soak__{g.name}; the player's restored; sha256 match {ok}")
        assert ok


if __name__ == "__main__":
    main(*sys.argv[1:3])
