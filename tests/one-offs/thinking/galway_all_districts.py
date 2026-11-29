"""Probe (djdarcy, 2026-11-27): does CK3 1.21 keep more regular districts on a holding than its slots allow?

"can we try adding all those extra districts to our county even though the game seems to put the cap right now at 3
... see if we can make a version that brings in ALL the missing districts ... I'm curious to see if the game even
supports that."

Takes one of our outputs and gives Galway (province 20) four regular districts, each with the 1.21 counterpart of a
building Galway had in 1.20 (E42), at level 2 as in 1.20, on a level-2 district (the carry's "raise" policy):

  villages_district      pb_villages_02      turbary_common_2         (peat_quarries_02)
  manor_houses_district  pb_manor_houses_02  manor_hunting_grounds_2  (hunting_grounds_02; needs villages: present)
  walls_district         pb_walls_02         outer_walls_2            (curtain_walls_02; county capital only)
  port_district          pb_port_02          wharf_2                  (common_tradeport_02; needs urban housing: absent)

The game gives Galway 2 regular slots (`regular_district_slot_limit=2` in its own save after loading our output).
Variant A writes the four districts only (our output never writes the limit; the game sets it). Variant B also writes
`regular_district_slot_limit=4`. Neither changes anything else: the 1.20 buildings stay in the holding (the game
drops them at load, as it does today), and Galway's castle stays castle_01.

What to look for in the game: Galway's holding view (how many district slots, which districts, which buildings, at
which level); then, after a save from the game, `python -I tests/one-offs/thinking/galway_all_districts.py --read
<game-written save>` prints what the game kept.

Usage:
  python -I galway_all_districts.py <our output.ck3> <out_dir> [--tag v0.6.137]
  python -I galway_all_districts.py --read <save.ck3>
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save, write_save  # noqa: E402

PROVINCE = 20
PLAN = [("villages_district", "pb_villages_02", "turbary_common_2"),
        ("manor_houses_district", "pb_manor_houses_02", "manor_hunting_grounds_2"),
        ("walls_district", "pb_walls_02", "outer_walls_2"),
        ("port_district", "pb_port_02", "wharf_2")]


def line_start(g: bytes, pos: int) -> int:
    return g.rfind(b"\n", 0, pos) + 1


def build(src: Path, out_dir: Path, tag: str) -> None:
    save = read_save(src)
    g = save.gamestate
    prov = dict(T.entries(g, "provinces"))[PROVINCE]
    body = g[prov.open:prov.close]
    if b"districts=" in body:
        raise SystemExit("Galway already has districts in this save; the probe expects none")
    m = re.search(rb'\n(\t+)type="?castle_holding"?\n', body)
    if not m:
        raise SystemExit("Galway's holding is not a castle in this save")
    ind = m.group(1).decode()
    d_next = max(i for i, _ in T.entries(g, "districts/database")) + 1
    b_next = max(i for i, _ in T.entries(g, "buildings/database")) + 1
    dtext, btext, dids = [], [], []
    for k, (district, primary, building) in enumerate(PLAN):
        nd, pb, kb = d_next + k, b_next + 2 * k, b_next + 2 * k + 1
        dids.append(str(nd))
        dtext.append(f"\t\t{nd}={{\n\t\t\tbuildings={{ {pb} {kb} }}\n\t\t\ttype={district}\n\t\t\towner={PROVINCE}\n\t\t}}\n")
        btext.append(f"\t\t{pb}={{\n\t\t\ttype={primary}\n\t\t}}\n\t\t{kb}={{\n\t\t\ttype={building}\n\t\t}}\n")
    ddb, bdb = gs.locate(g, "districts/database"), gs.locate(g, "buildings/database")
    at_holding = prov.open + m.end()
    for variant, extra in (("A", ""), ("B", f"{ind}regular_district_slot_limit={len(PLAN)}\n")):
        inserts = sorted([(at_holding, f"{ind}districts={{ {' '.join(dids)} }}\n{extra}"),
                          (line_start(g, ddb.close), "".join(dtext)),
                          (line_start(g, bdb.close), "".join(btext))], reverse=True)
        new = g
        for pos, text in inserts:
            new = new[:pos] + text.encode() + new[pos:]
        save2 = read_save(src)
        save2.set_gamestate(new)
        out = out_dir / f"MIGRATE_TEST__probe_galway_all_districts_{variant}_{tag}.ck3"
        res = write_save(save2, out)
        print(f"{variant}: {out.name}  sha256 {res.sha256[:16]}  districts {', '.join(dids)}"
              f"{'  + slot limit ' + str(len(PLAN)) if extra else ''}")
    read(None, g_override=None, quiet=True)


def sized(src_a: Path, out_dir: Path, tag: str, variant: str, value: int) -> None:
    """Variant A with Galway's size written as ``value`` (level = value // 100), the four districts in A's order:
    E is 450 (level 5, district_slot_add +3, so 4 slots: every district active in the stock game, if the game keeps
    a written size)."""
    save = read_save(src_a)
    g = save.gamestate
    prov = dict(T.entries(g, "provinces"))[PROVINCE]
    body = g[prov.open:prov.close]
    if b"province_size_" in body or b"districts=" not in body:
        raise SystemExit("give variant A (districts, no size)")
    f = re.search(rb"\n(\t+)fort_level=", body)
    ind = f.group(1)
    size = ind + f"province_size_value={value}\n".encode() + ind + f"province_size_level={value // 100}\n".encode()
    save.set_gamestate(g[:prov.open] + body[:f.start() + 1] + size + body[f.start() + 1:] + g[prov.close:])
    out = out_dir / f"MIGRATE_TEST__probe_galway_all_districts_{variant}_{tag}.ck3"
    res = write_save(save, out)
    print(f"{variant}: {out.name}  sha256 {res.sha256[:16]}  size {value} (level {value // 100})")


NEEDS_MET = {"outer_walls_2": 1, "manor_hunting_grounds_2": 2}   # the definitions' trade_good_need count (1.21.0.3)


def stocked(src: Path, out_dir: Path, tag: str, variant: str, fills: int = 2) -> None:
    """The director's stocking probe (2026-11-28, addendum A of the buildings design): ``src`` (variant F) with
    Galway's walls (outer_walls_2: one need, stone, can_be_filled_multiple_times 2) and manor hunting grounds
    (manor_hunting_grounds_2: two needs, each fillable twice) written as completely met, in the game's own shape
    (a game-written save: ``fulfilled_trade_good_needs={ { fulfilled_trade_good_needs=<state>
    trade_good_fullfilment_instances=<n> } ... }``). The save is stamped 1.20, so the game's conversion runs at load:
    a need gone at load may be the conversion's doing, not 1.21's recomputation."""
    save = read_save(src)
    g = save.gamestate
    prov = dict(T.entries(g, "provinces"))[PROVINCE]
    ids = re.findall(rb"\d+", re.search(rb"districts=\{([^}]*)\}", g[prov.open:prov.close]).group(1))
    dd, bd = dict(T.entries(g, "districts/database")), dict(T.entries(g, "buildings/database"))
    targets = []
    for d in ids:
        e = dd[int(d)]
        for bi in re.findall(rb"\d+", re.search(rb"buildings=\{([^}]*)\}", g[e.open:e.close]).group(1)):
            be = bd[int(bi)]
            m = re.search(rb"\n(\t+)type=\"?(\w+)\"?\n", g[be.open:be.close])
            if m and m.group(2).decode() in NEEDS_MET:
                targets.append((be.open + m.end(), m.group(1), NEEDS_MET[m.group(2).decode()], m.group(2).decode()))
    if len(targets) != len(NEEDS_MET):
        raise SystemExit(f"expected {sorted(NEEDS_MET)} in Galway's districts, found {[t[3] for t in targets]}")
    new = g
    for pos, ind, n, _ in sorted(targets, reverse=True):
        items = "".join("{\n" + ind.decode() + "\t\tfulfilled_trade_good_needs=completely_met_building_need"
                        + ind.decode() + "\t\ttrade_good_fullfilment_instances=" + str(fills) + "\n"
                        + ind.decode() + "\t}\n " for _ in range(n))
        block = ind.decode() + "fulfilled_trade_good_needs={ " + items + "}\n"
        new = new[:pos] + block.encode() + new[pos:]
    save.set_gamestate(new)
    out = out_dir / f"MIGRATE_TEST__probe_galway_all_districts_{variant}_{tag}.ck3"
    res = write_save(save, out)
    print(f"{variant}: {out.name}  sha256 {res.sha256[:16]}  met: {', '.join(t[3] for t in targets)} ({fills} fills)")


def variants(src_a: Path, out_dir: Path, tag: str) -> None:
    """The director's two measurements (2026-11-27), from variant A:
    C: the four districts in reverse order -- does the game activate by list order?
    D: Galway's size raised to level 3 (value 350; cutoffs 100 per level, district_slot_add +2 at level 3), so
       3 slots -- does the 3rd district become active when the slot count grows?"""
    save = read_save(src_a)
    g = save.gamestate
    prov = dict(T.entries(g, "provinces"))[PROVINCE]
    body = g[prov.open:prov.close]
    m = re.search(rb"(\n\t+districts=\{ )([\d ]+)( \})", body)
    if not m:
        raise SystemExit("no districts list on Galway: give variant A")
    ids = m.group(2).split()
    # C: reverse the list
    c_body = body[:m.start(2)] + b" ".join(reversed(ids)) + body[m.end(2):]
    # D: same order, size level 3, written beside fort_level as a game-written save has them
    f = re.search(rb"\n(\t+)fort_level=", body)
    ind = f.group(1)
    size = ind + b"province_size_value=350\n" + ind + b"province_size_level=3\n"
    d_body = body[:f.start() + 1] + size + body[f.start() + 1:] if b"province_size_" not in body else None
    if d_body is None:
        raise SystemExit("Galway already has a size in this save; the probe expects none")
    for variant, new_body in (("C", c_body), ("D", d_body)):
        save2 = read_save(src_a)
        save2.set_gamestate(g[:prov.open] + new_body + g[prov.close:])
        out = out_dir / f"MIGRATE_TEST__probe_galway_all_districts_{variant}_{tag}.ck3"
        res = write_save(save2, out)
        print(f"{variant}: {out.name}  sha256 {res.sha256[:16]}")


def read(path: str | None, g_override=None, quiet=False) -> None:
    if path is None:
        return
    g = read_save(path).gamestate
    prov = dict(T.entries(g, "provinces"))[PROVINCE]
    body = g[prov.open:prov.close]
    hold = re.search(rb"holding=\{(.*?)\n\t\t\}", body, re.S)
    print("Galway's holding:")
    for key in (rb"type", rb"districts", rb"regular_district_slot_limit", rb"holding_district", rb"resource_district",
                rb"income"):
        mm = re.search(rb"\n\t+" + key + rb"=(\{[^}]*\}|\S+)", hold.group(1) if hold else body)
        print(f"  {key.decode()}: {mm.group(1).decode() if mm else '-'}")
    dd, bd = dict(T.entries(g, "districts/database")), dict(T.entries(g, "buildings/database"))
    ids = re.findall(rb"\d+", b" ".join(re.findall(rb"(?:holding_district|resource_district)=(\d+)", body) +
                                        re.findall(rb"districts=\{([^}]*)\}", body)))
    for d in ids:
        e = dd.get(int(d))
        if e is None:
            continue
        db = g[e.open:e.close]
        typ = re.search(rb"type=\"?(\w+)", db).group(1).decode()
        blds = []
        for bi in re.findall(rb"\d+", re.search(rb"buildings=\{([^}]*)\}", db).group(1)):
            be = bd.get(int(bi))
            if be is not None:
                blds.append(re.search(rb"type=\"?(\w+)", g[be.open:be.close]).group(1).decode())
        print(f"  district {int(d)}: {typ}: {', '.join(blds)}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--read"]:
        read(a[1])
    elif a[:1] == ["--stocked"]:   # --stocked <variant F> <out_dir> <letter> [--tag T]
        tag = a[a.index("--tag") + 1] if "--tag" in a else "probe"
        stocked(Path(a[1]), Path(a[2]), tag, a[3])
    elif a[:1] == ["--sized"]:     # --sized <variant A> <out_dir> <letter> <value> [--tag T]
        tag = a[a.index("--tag") + 1] if "--tag" in a else "probe"
        sized(Path(a[1]), Path(a[2]), tag, a[3], int(a[4]))
    elif a[:1] == ["--variants"]:
        tag = a[a.index("--tag") + 1] if "--tag" in a else "probe"
        variants(Path(a[1]), Path(a[2]), tag)
    elif len(a) >= 2:
        tag = a[a.index("--tag") + 1] if "--tag" in a else "probe"
        build(Path(a[0]), Path(a[1]), tag)
    else:
        print(__doc__)
