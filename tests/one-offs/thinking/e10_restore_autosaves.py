"""Put the player's autosaves back from a run's autosave guard, after a game left open past the launcher overwrote them
(2026-11-21, run e10-repaired-soak1: the game stayed open 45 minutes after the launcher stopped waiting, and wrote
autosave.ck3, _1 and _2 at 18:57-19:01). Does what the launcher's guard does on a normal exit: the game's copy is kept
in the run folder as soak__<name>, the player's original is restored, and each is verified by sha256. Copies only;
nothing is deleted.

Since 2026-11-22 a guard folder holds a MANIFEST.json and each content is kept once in the store
(ck3_save_migrator.guard_store); this reads the manifest, or an older guard folder's own copies, and restores each
through guard_store.restore, which checks the copy's sha256 before writing.

Usage: python -I tests/one-offs/thinking/e10_restore_autosaves.py <run folder> <save games folder>
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))          # python -I: the package from the project
from ck3_save_migrator import guard_store                               # noqa: E402

sha = guard_store.sha256


def main(run, saves):
    guard, live = Path(run) / "autosave-guard", Path(saves)
    for name, (h, source) in sorted(guard_store.read(guard).items()):
        cur = live / name
        if cur.exists() and sha(cur) == h:
            print(f"{name}: already the player's (unchanged)")
            continue
        kept = cur.exists()
        if kept:
            shutil.copy2(cur, Path(run) / f"soak__{name}")
            assert sha(Path(run) / f"soak__{name}") == sha(cur), f"{name}: the kept copy differs"
        ok = guard_store.restore(source, h, cur)
        print(f"{name}: {'the game copy kept as soak__' + name + '; ' if kept else ''}the player's restored from "
              f"{source}; sha256 match {ok}")
        assert ok


if __name__ == "__main__":
    main(*sys.argv[1:3])
