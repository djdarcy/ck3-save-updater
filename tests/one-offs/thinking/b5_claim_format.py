"""B5 step 1: how a game-written save stores a claim, read from both sides (the director's addendum A.4).

Run: python -I tests/one-offs/thinking/b5_claim_format.py <gamestate>

Reads the character side (living/<id>/alive_data claim={ { title=N [pressed=yes] } }) and the title side
(landed_titles/landed_titles/<id> claim={ <char> <char> }), and checks the two agree: every (character, title)
pair on one side is on the other. Prints counts and the first disagreements. Read-only.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402

_CHAR_CLAIM = re.compile(rb"\n\t+claim=\{\s*((?:\{[^{}]*\}\s*)+)\}")
_ONE = re.compile(rb"\{([^{}]*)\}")
_TITLE = re.compile(rb"title=(\d+)")
_PRESSED = re.compile(rb"pressed=yes")
_TITLE_LIST = re.compile(rb"\n\tclaim=\{([\d\s]*)\}")


def main(path):
    g = Path(path).read_bytes()
    char_side, pressed = set(), 0
    for e in gs.iter_entries(g, *gs.locate(g, "living").body):
        if not (e.key and e.key.isdigit()):
            continue
        m = _CHAR_CLAIM.search(g, e.open, e.close)
        if m:
            for one in _ONE.finditer(m.group(1)):
                t = _TITLE.search(one.group(1))
                if t:
                    char_side.add((e.key, t.group(1)))
                    pressed += bool(_PRESSED.search(one.group(1)))
    title_side = set()
    for e in gs.iter_entries(g, *gs.locate(g, "landed_titles/landed_titles").body):
        if not (e.key and e.key.isdigit()):
            continue
        m = _TITLE_LIST.search(g, e.open, e.close)
        if m:
            for c in m.group(1).split():
                title_side.add((c, e.key))
    print(f"character side: {len(char_side)} claims ({pressed} pressed)")
    print(f"title side: {len(title_side)} claimant entries")
    print(f"on both: {len(char_side & title_side)}; character only: {len(char_side - title_side)}; "
          f"title only: {len(title_side - char_side)}")
    for label, s in (("character only", char_side - title_side), ("title only", title_side - char_side)):
        for c, t in sorted(s)[:5]:
            print(f"  {label}: character {c.decode()} title {t.decode()}")


if __name__ == "__main__":
    main(sys.argv[1])
