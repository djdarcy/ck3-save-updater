"""E27 / E29 (2026-11-24): the county modifiers a new game's start script gives (``add_county_modifier`` in
``common/on_action/game_start.txt``), and how many instances of each kind every save carries.

Measured 2026-11-24 on the 1.21 game: 14 kinds (the breadbaskets granary_of_hindustan 26, granary_of_the_south 20,
bounty_of_the_nile 13, granary_of_the_mediterranean 8: +50% cereals production, some +20 size baseline;
backwater_county 26, a penalty). Instances: fresh 1.21 202 (13 kinds); the game-converted control 96; our route
re-save 34; our 1.20 output 0. They are applied to map places, so a migrated save can be given them by rule.

Run: python -I tests/one-offs/thinking/e27_start_county_modifiers.py "<game folder>" <label>=<save> [...]
Read-only.
"""
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.savefile import read_save  # noqa: E402


def start_modifiers(game: Path) -> Counter:
    txt = (game / "common" / "on_action" / "game_start.txt").read_text(encoding="utf-8-sig")
    names = Counter(re.findall(r"add_county_modifier\s*=\s*\{[^{}]*?modifier\s*=\s*([a-z0-9_]+)", txt, re.S))
    names.update(re.findall(r"add_county_modifier\s*=\s*([a-z0-9_]+)\s", txt))
    return names


GATE = re.compile(r"(has_[a-z0-9_]*dlc[a-z_]*\s*=\s*\w+|has_dlc_feature\s*=\s*\w+|current_date\s*[<>=]+\s*[\d.]+|"
                  r"game_start_date\s*[<>=]+\s*[\d.]+|has_game_rule\s*=\s*\w+)")


def gates(game: Path) -> dict[str, Counter]:
    """For each modifier, the gates written in the 800 characters before each call (an approximation of the
    enclosing limit blocks, good enough to sort DLC, date and rule gates)."""
    txt = (game / "common" / "on_action" / "game_start.txt").read_text(encoding="utf-8-sig")
    out: dict[str, Counter] = {}
    for m in re.finditer(r"add_county_modifier\s*=\s*(?:\{[^{}]*?modifier\s*=\s*)?([a-z0-9_]+)", txt, re.S):
        out.setdefault(m.group(1), Counter()).update(set(re.sub(r"\s+", "", x)
                                                          for x in GATE.findall(txt[max(0, m.start() - 800):m.start()])))
    return out


TIMED = re.compile(rb"\n\t\t(c_[\w\-']+)=\{(?:(?!\n\t\t\}).)*?modifier=\"?([a-z0-9_]+)\"?\s*expiration_date=([\d.]+)", re.S)


def instances(g: bytes, names) -> dict[str, list[tuple[str, str]]]:
    """modifier -> [(county key, expiration date)], read from each county's timed modifiers."""
    out: dict[str, list] = {k: [] for k in names}
    # the game indents a county's entry two tabs; the transplant writes a copied county at column 0
    # ("\nc_jiangning={", seen 2026-11-24): both are read
    for blk in re.finditer(rb"\n(?:\t\t)?(c_[\w\-']+)=\{(.*?)\n\t\t\}", g, re.S):
        for mm in re.finditer(rb'modifier="?([a-z0-9_]+)"?\s*expiration_date=([\d.]+)', blk.group(2)):
            k = mm.group(1).decode()
            if k in out:
                out[k].append((blk.group(1).decode(), mm.group(2).decode()))
    return out


def main(game_dir: str, *saves: str) -> None:
    game = Path(game_dir) / "game" if (Path(game_dir) / "game").is_dir() else Path(game_dir)
    names = start_modifiers(game)
    gs_ = gates(game)
    print(f"{len(names)} kinds the start script adds:")
    for k, n in names.most_common():
        print(f"  {k} x{n}; gates: {', '.join(f'{g} x{c}' for g, c in gs_.get(k, Counter()).most_common(3)) or '-'}")
    first = None
    for arg in saves:
        label, path = arg.split("=", 1)
        inst = instances(read_save(path).gamestate, names)
        total = sum(len(v) for v in inst.values())
        perm = sum(1 for v in inst.values() for _, e in v if e.startswith("9999"))
        print(f"\n{label}: {sum(1 for v in inst.values() if v)} of {len(names)} kinds, {total} instances, "
              f"{perm} permanent (9999.1.1)")
        for k, v in sorted(inst.items(), key=lambda x: -len(x[1])):
            if v:
                exp = Counter("permanent" if e.startswith("9999") else "dated" for _, e in v)
                extra = ""
                if first is not None:
                    extra = f"; counties the first save has with it and this one lacks: {len({c for c, _ in first[k]} - {c for c, _ in v})}"
                print(f"  {k}: {len(v)} ({dict(exp)}){extra}")
        if first is None:
            first = inst


if __name__ == "__main__":
    main(sys.argv[1], *sys.argv[2:])
