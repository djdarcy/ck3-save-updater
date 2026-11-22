"""Move one identified row's block from the emerging track to its __old file, whole (rule 8: nothing is deleted).

The emerging skill: an identified row's block leaves the open rows and one line goes to Moved on; the block is kept in
EMERGING-TRACK__old.md, created with a heading if absent. A mechanical move of ~25 lines between two files.

Usage: python -I tests/one-offs/thinking/e10_move_track_block.py <track.md> <row id, e.g. E10>
"""
import sys
from pathlib import Path


def main(track, rid):
    p = Path(track)
    old = p.with_name(p.stem + "__old.md")
    lines = p.read_text(encoding="utf-8").split("\n")
    start = next(i for i, ln in enumerate(lines) if ln.startswith(f"### {rid} |"))
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith(("### ", "## ")))
    block = lines[start:end]
    while block and not block[-1].strip():
        block.pop()
    rest = lines[:start] + lines[end:]
    head = "" if old.exists() else ("# EMERGING-TRACK -- the blocks of rows that left the open list\n\n"
                                    "Kept whole, so a row that returns can be read as it was. One line per row stays "
                                    "in the track's Moved on table.\n")
    with old.open("a", encoding="utf-8") as f:
        f.write(head + "\n" + "\n".join(block) + "\n")
    p.write_text("\n".join(rest), encoding="utf-8")
    print(f"moved {rid}: {len(block)} lines to {old.name}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
