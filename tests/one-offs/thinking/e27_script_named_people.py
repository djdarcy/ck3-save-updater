"""E27 / djdarcy's historical-people ruling (2026-11-24): which historical people do the game's scripts name, and
which of them does each save hold?

A save maps history ids to its own character ids in the top-level ``character_lookup`` section (found 2026-11-24:
fresh 1.21 32,505 ids; fresh 1.20 27,478; the game's conversion keeps all of them; our outputs about 12,000; the
1.8.1 original 9,485). So no matching by name and birth date is needed: a history person is in a save when its id is
in that save's lookup and points at a character the save has (living or dead).

The names the scripts use: ``character:<history id>`` in the game's ``common/`` and ``events/``. For each save:
how many of those it holds; the lookup's size; and, per missing person, whether the fresh game has them living or
dead (the dead are history for every campaign; djdarcy's exception covers people of the campaign's own time).

Run: python -I tests/one-offs/thinking/e27_script_named_people.py "<game folder>" <label>=<save> [...]
Read-only.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.savefile import read_save  # noqa: E402

NAMED = re.compile(r"character:([A-Za-z][A-Za-z0-9_]*)")


def script_named(game: Path) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for top in ("common", "events"):
        for f in (game / top).rglob("*.txt"):
            for m in NAMED.finditer(f.read_text(encoding="utf-8-sig", errors="replace")):
                out.setdefault(m.group(1), set()).add(str(f.relative_to(game)).replace("\\", "/"))
    return out


def section(g: bytes, key: bytes) -> bytes:
    i = g.find(b"\n" + key + b"={")
    if i < 0:
        return b""
    depth, j = 0, g.index(b"{", i)
    for k in range(j, len(g)):
        if g[k] == 123:
            depth += 1
        elif g[k] == 125:
            depth -= 1
            if depth == 0:
                return g[j:k + 1]
    return g[j:]


def lookup(g: bytes) -> dict[str, int]:
    return {k.decode(): int(v) for k, v in re.findall(rb"\n\t([^\s=]+)=(\d+)", section(g, b"character_lookup"))}


def char_ids(g: bytes, key: bytes) -> set[int]:
    # character entries sit at no indent inside living={ } and dead_unprunable={ } ("\n28259={")
    return {int(x) for x in re.findall(rb"\n(\d+)=\{", section(g, key))}


def main(game_dir: str, *saves: str) -> None:
    game = Path(game_dir) / "game" if (Path(game_dir) / "game").is_dir() else Path(game_dir)
    named = script_named(game)
    rows = []
    for arg in saves:
        label, path = arg.split("=", 1)
        g = read_save(path).gamestate
        lk = lookup(g)
        living, dead = char_ids(g, b"living"), char_ids(g, b"dead_unprunable")
        held = {h: ("living" if lk[h] in living else "dead" if lk[h] in dead else "lookup only")
                for h in named if h in lk}
        rows.append((label, len(lk), held))
    real = {h for _, _, held in rows for h in held}             # names that are people in at least one save
    print(f"script-named character ids: {len(named)}; of them people in some save's lookup: {len(real)}")
    print("| save | lookup size | script-named people held | living | dead | lookup only |")
    print("|---|---|---|---|---|---|")
    for label, n, held in rows:
        vals = list(held.values())
        print(f"| {label} | {n:,} | {len(held)} of {len(real)} | {vals.count('living')} | {vals.count('dead')} | "
              f"{vals.count('lookup only')} |")
    if rows:
        fresh = rows[0][2]
        for label, _, held in rows[1:]:
            missing = sorted(h for h in fresh if h not in held)
            dead_m = [h for h in missing if fresh[h] == "dead"]
            print(f"\n{label}: lacks {len(missing)} the first save has ({len(dead_m)} of them dead there); e.g. "
                  + ", ".join(f"{h} ({fresh[h]}; {sorted(named[h])[0]})" for h in missing[:8]))


if __name__ == "__main__":
    main(sys.argv[1], *sys.argv[2:])
