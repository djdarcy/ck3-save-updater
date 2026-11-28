"""<The question this probe asks, as a question, in one line.>

Copy this file, rename it, and replace this docstring. Keep its four parts, because a probe is read long after it is
run:

QUESTION   what is asked, and of which saves.
PREDICTION what you expect, written BEFORE the first run (a number, a yes or no), and what would prove it wrong.
CONTROL    a case whose answer is already known, read the same way; if the control comes out wrong, the probe is
           wrong, not the save.
RESULT     filled in after the run: what came out, the date, and where the output was kept.

Before writing a probe, ask whether a tool already answers it: ``ck3update tools list`` (record, holders, census,
relations), ``ck3update lint``, and tests/one-offs/INDEX.md, which lists every probe by the question it asks.

Read-only. Usage (saves as the toolbox takes them: ``label=path``, a bare path, or ``@name`` from a saves file):

    python -I tests/one-offs/_template.py before=Old.ck3 after=New.ck3 [--saves-file FILE]

As written, it shows the template works: it prints each save's date and version, how many titles it holds, and the
player (or, with --title KEY, that title's holder) in each.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))    # the repository, so -I still finds the package

from ck3_save_migrator.land import Land                          # noqa: E402  titles, holders, the realm: read once
from ck3_save_migrator.toolbox import saves as S                 # noqa: E402  the one way to open a save


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("saves", nargs="+", help="label=path, a path, or @name; oldest first")
    ap.add_argument("--saves-file", help="a TOML file of [saves] name = path (default: $CK3_SAVES_FILE)")
    ap.add_argument("--title", help="a title key to look up in each save (default: none; the player is shown)")
    a = ap.parse_args(argv)
    try:
        opened = [S.open_save(label, path) for label, path in S.parse(a.saves, S.read_names(a.saves_file))]
    except S.SavesError as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 2

    rows = []
    for save in opened:                                          # save.gamestate is bytes; never print it whole
        land = Land(save.gamestate)
        who = land.holder_of(a.title.encode()) if a.title else land.player
        rows.append([save.label, save.date or "?", save.version or "?", str(len(land.by_key)),
                     land.who(who) if who else "-"])
    print(S.table(["save", "date", "version", "titles", f"holder of {a.title}" if a.title else "player"], rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
