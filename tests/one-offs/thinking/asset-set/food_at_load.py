"""Food supply per holding, read from a save the game wrote (the director's addendum C, 2026-12-04, item 1).

    python -I -X utf8 tests/one-offs/thinking/asset-set/food_at_load.py <game-written gamestate or .ck3> [--provinces 20,28]

For each province with a holding: the holding district's main building, its ``fulfilled_trade_good_needs`` list (one
entry per ``trade_good_need`` block of the building's 1.21 definition, in order), and from the entries whose block
carries ``food_supply_add``: food supplied = instances filled x that add. Against it the level's food requirement
(``province_size_level_N_food_requirement``). Known answer: Galway (province 20) in the grow probe's loaded save reads
"Food Supply 0/350" in the game's tooltip (djdarcy's screenshot, 2026-12-04).

Read-only. Writes nothing.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.script_values import script_values  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")


def _block(text: str, i: int) -> int:
    """Index just past the brace block opening at text[i] == '{'."""
    depth = 0
    for j in range(i, len(text)):
        c = text[j]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return j + 1
    return len(text)


def building_needs(game: Path, sv: dict) -> dict[str, list[tuple[float, str]]]:
    """building -> per trade_good_need block, in order: (food_supply_add or 0, category)."""
    out: dict[str, list[tuple[float, str]]] = {}
    for f in sorted((game / "common" / "buildings").rglob("*.txt")):
        text = re.sub(r"#[^\n]*", "", f.read_text(encoding="utf-8-sig", errors="replace"))
        for m in re.finditer(r"^([A-Za-z0-9_]+)\s*=\s*\{", text, re.M):
            end = _block(text, m.end() - 1)
            body = text[m.end():end]
            needs = []
            for n in re.finditer(r"\btrade_good_need\s*=\s*\{", body):
                nb = body[n.end():_block(body, n.end() - 1)]
                fa = re.search(r"food_supply_add\s*=\s*([A-Za-z0-9_.\-]+)", nb)
                add = 0.0
                if fa:
                    v = fa.group(1)
                    add = float(v) if re.fullmatch(r"-?[\d.]+", v) else float(sv.get(v, 0))
                cat = re.search(r"trade_good_category\s*=\s*(\w+)", nb)
                # A block gated on ``rite_parameter = X`` applies only to a holding whose rite has X; the save still
                # lists it, and lists it as filled when the good is there (E67: Galway read 350/350 where the game
                # shows 175/350). This probe does not read rites: it leaves every such block out and says so.
                if re.search(r"(?<!not_)\brite_parameter\s*=", nb):
                    add = 0.0
                needs.append((add, cat.group(1) if cat else "?"))
            out[m.group(1)] = needs
    return out


def read(path: Path) -> bytes:
    if path.suffix == ".ck3":
        from ck3_save_migrator.savefile import read_save
        return read_save(path).gamestate
    return path.read_bytes()


def main(argv: list[str]) -> int:
    g = read(Path(argv[0]))
    only = None
    if "--provinces" in argv:
        only = set(argv[argv.index("--provinces") + 1].split(","))
    sv = script_values(GAME)
    needs = building_needs(GAME, sv)
    food_req = {lv: sv[f"province_size_level_{lv}_food_requirement"] for lv in range(11)}

    # districts: id -> first building id
    d0 = g.find(b"\ndistricts={")
    b0 = g.find(b"\nbuildings={", d0)
    b1 = g.find(b"\n}\n", b0)
    dist = {int(m.group(1)): int(m.group(2)) for m in
            re.finditer(rb"\n\t\t(\d+)=\{\n\t\t\tbuildings=\{ (\d+)", g[d0:b0])}
    # buildings: id -> (type, [instances])
    bld = {}
    for m in re.finditer(rb"\n\t\t(\d+)=\{\n\t\t\ttype=(\w+)", g[b0:b1]):
        bld[int(m.group(1))] = (m.group(2).decode(), b0 + m.end())
    rows = []
    for e in gs.iter_entries(g, *gs.locate(g, "provinces").body):
        if only and e.key.decode() not in only:
            continue
        body = g[e.open:e.close]
        hd = re.search(rb"holding_district=(\d+)", body)
        lv = re.search(rb"province_size_level=(\d+)", body)
        if not hd or not lv:
            continue
        bid = dist.get(int(hd.group(1)))
        if bid is None or bid not in bld:
            continue
        btype, at = bld[bid]
        nxt = g.find(b"\n\t\t}\n", at)
        inst = [int(x) for x in re.findall(rb"trade_good_fullfilment_instances=(\d+)", g[at:nxt])]
        defs = needs.get(btype, [])
        food = sum(i * add for i, (add, _) in zip(inst, defs))
        level = int(lv.group(1))
        size = re.search(rb"province_size_value=([\d.]+)", body)
        rows.append((int(e.key), btype, level, float(size.group(1)) if size else 0.0, food, food_req[level],
                     len(inst), len(defs)))
    if only:
        for r in rows:
            print("province %d %s level %d size %g food %g/%g (save lists %d needs, definition %d)" % r)
        return 0
    fed = sum(1 for r in rows if r[4] >= r[5])
    part = sum(1 for r in rows if 0 < r[4] < r[5])
    mism = sum(1 for r in rows if r[6] != r[7])
    print(f"{len(rows)} holdings; fed {fed}, part fed {part}, no food {len(rows) - fed - part}; "
          f"need-list length differs from the definition in {mism}")
    by = {}
    for r in rows:
        k = by.setdefault(r[2], [0, 0, 0])
        k[0] += 1
        k[1] += r[4] >= r[5]
        k[2] += r[4] > 0
    for lv in sorted(by):
        print(f"  level {lv}: {by[lv][0]} holdings, fed {by[lv][1]}, some food {by[lv][2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
