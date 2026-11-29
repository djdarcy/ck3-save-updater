"""probe: a copy of a save with one province changed for a game probe -- districts, a size, a slot limit, met needs.

    python -m ck3_save_migrator.toolbox.probe OUT.ck3 --province 20 --to DIR --name galway_A \\
        --district villages_district:pb_villages_02:turbary_common_2 \\
        --district manor_houses_district:pb_manor_houses_02:manor_hunting_grounds_2
    python -m ck3_save_migrator.toolbox.probe OUT.ck3 --province 20 --to DIR --name galway_G \\
        --district ... --size 550 --met outer_walls_2,manor_hunting_grounds_2
    python -m ck3_save_migrator.toolbox.probe --read SAVE.ck3 --province 20      what the province holds, in any save

The question it serves: "does the game keep this?" Write a state into one province of an updated save, load it, save
from the game, and --read what the game kept (2026-11-27 to 28, the buildings design: Galway's four districts over its
two slots, the order, the size that gives more slots, needs written as met; galway_all_districts.py wrote each of
those by hand, and is what this generalises).

  --district TYPE:PRIMARY[:BUILDING...]
            a regular district on the province's holding, in the order given: its type, its primary building, and
            any buildings in it. Written in the shape the update's own district carry writes (carry_1_21): new
            building and district rows at the end of their databases, ids by the low 24 bits (the generation byte of
            1.21 ids), the holding's districts list after its type line. A holding that has districts already is
            refused: the probe adds, it never replaces.
  --slot-limit N
            regular_district_slot_limit=N beside the districts (the game sets its own at load; this asks whether a
            written one is kept).
  --size VALUE
            province_size_value=VALUE and province_size_level=VALUE // 100 (1.21's cutoffs are 100 a level), replaced
            where the province has them, else written before fort_level as a game-written save has them.
  --met BUILDING[,BUILDING...]
            those buildings, among the ones --district writes, with every trade-good need written as completely met,
            in the game's own shape; one entry per need in the building's definition, each filled as many times as
            its can_be_filled_multiple_times allows (--fills N for another count). Needs the game folder.

The output is a new file, ``MIGRATE_TEST__probe_<name>.ck3`` under --to; the input is only read, and an existing output
is refused unless --force. --read prints the province's holding, its size, and each district with its buildings and
their met needs, for any save: ours before loading, or the game's own after.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .. import gamestate as gs
from .. import translate as T

PREFIX = "MIGRATE_TEST__probe_"


class ProbeError(Exception):
    pass


@dataclass
class District:
    type: str
    primary: str
    buildings: list[str] = field(default_factory=list)

    @classmethod
    def parse(cls, spec: str) -> "District":
        parts = [p.strip() for p in spec.split(":")]
        if len(parts) < 2 or not all(parts):
            raise ProbeError(f"--district {spec!r}: give TYPE:PRIMARY[:BUILDING...]")
        return cls(parts[0], parts[1], parts[2:])


def _next_index(g: bytes, path: str) -> int:
    from ..carry_1_21 import _next_index as nxt          # the carry's rule: 1 + the highest low-24 index
    return nxt(g, path)


def _line_start(g: bytes, pos: int) -> int:
    return g.rfind(b"\n", 0, pos) + 1


def met_block(ind: str, needs: list[int]) -> str:
    """The game's own shape for a building's met needs (a 1.21 save writes ``fulfilled_trade_good_needs={ { ... } }``
    with the state and the count on one line, tab-separated), one item per need, each filled ``n`` times."""
    items = "".join("{\n" + ind + "\t\tfulfilled_trade_good_needs=completely_met_building_need" + ind
                    + "\t\ttrade_good_fullfilment_instances=" + str(n) + "\n" + ind + "\t}\n " for n in needs)
    return ind + "fulfilled_trade_good_needs={ " + items + "}\n"


def building_needs(game_dir: Path, names: set[str]) -> dict[str, list[int]]:
    """building -> the fill count of each trade_good_need in its definition (can_be_filled_multiple_times, default 1),
    read from the game's common/buildings by the grammar; a building with no need maps to []."""
    from ..gamediff import entries, tokens
    out: dict[str, list[int]] = {}
    for f in sorted((game_dir / "common" / "buildings").rglob("*.txt")):
        t = tokens(f.read_bytes())
        for key, v, j in entries(t):
            name = key.decode("utf-8", "replace")
            if name not in names or t[v] != b"{":
                continue
            fills: list[int] = []

            def walk(s, e):
                for k, vv, jj in entries(t, s, e):
                    if t[vv] != b"{" or k == b"assets":
                        continue
                    if k == b"trade_good_need":
                        f_ = {k2: t[v2] for k2, v2, _ in entries(t, vv + 1, jj) if t[v2] != b"{"}
                        raw = f_.get(b"can_be_filled_multiple_times", b"1").decode()
                        fills.append(int(raw) if raw.isdigit() else 1)
                    else:
                        walk(vv + 1, jj)
            walk(v + 1, j)
            out[name] = fills
    return out


def write(g: bytes, province: int, districts: list[District], slot_limit: int | None = None,
          size: int | None = None, met: dict[str, list[int]] | None = None) -> bytes:
    """``g`` with ``province`` changed as asked. ``met``: building -> the fill count of each of its needs."""
    met = met or {}
    provs = dict(T.entries(g, "provinces"))
    if province not in provs:
        raise ProbeError(f"province {province} is not in this save")
    prov = provs[province]
    body = g[prov.open:prov.close]
    edits: list[tuple[int, int, str]] = []                     # (start, end, text), applied from the end
    if districts:
        hold = re.search(rb"\n\t\tholding=\{", body)
        if not hold:
            raise ProbeError(f"province {province} has no holding")
        h_end = gs.match_brace(g, prov.open + hold.end() - 1)
        hb = g[prov.open + hold.end():h_end]
        if re.search(rb"\bdistricts=\{", hb):
            raise ProbeError(f"province {province}'s holding has districts already; the probe adds, it never replaces")
        tl = re.search(rb'\n(\t+)type="?\w+"?\n', hb)
        if not tl:
            raise ProbeError(f"province {province}'s holding has no type line")
        missing = set(met) - {b for d in districts for b in d.buildings}
        if missing:
            raise ProbeError(f"--met names building(s) no --district writes: {', '.join(sorted(missing))}")
        ind = tl.group(1).decode()
        d_next, b_next = _next_index(g, "districts/database"), _next_index(g, "buildings/database")
        dtext, btext, dids = [], [], []
        for d in districts:
            ids = []
            for k in [d.primary] + d.buildings:
                ids.append(str(b_next))
                needs = met.get(k) if k in d.buildings else None
                btext.append(f"\t\t{b_next}={{\n\t\t\ttype={k}\n" + (met_block("\t\t\t", needs) if needs else "")
                             + "\t\t}\n")
                b_next += 1
            dtext.append(f"\t\t{d_next}={{\n\t\t\tbuildings={{ {' '.join(ids)} }}\n\t\t\ttype={d.type}\n"
                         f"\t\t\towner={province}\n\t\t}}\n")
            dids.append(str(d_next))
            d_next += 1
        at = prov.open + hold.end() + tl.end()
        edits.append((at, at, f"{ind}districts={{ {' '.join(dids)} }}\n"
                              + (f"{ind}regular_district_slot_limit={slot_limit}\n" if slot_limit is not None else "")))
        for path, text in (("districts/database", dtext), ("buildings/database", btext)):
            try:
                close = gs.locate(g, path).close
            except gs.GamestateError:
                raise ProbeError(f"this save has no {path}: not a 1.21-layout save") from None
            edits.append((_line_start(g, close), _line_start(g, close), "".join(text)))
    elif slot_limit is not None or met:
        raise ProbeError("--slot-limit and --met go with --district")
    if size is not None:
        v = re.search(rb"\bprovince_size_value=[\d.]+", body)
        lv = re.search(rb"\bprovince_size_level=\d+", body)
        if v and lv:
            edits.append((prov.open + v.start(), prov.open + v.end(), f"province_size_value={size}"))
            edits.append((prov.open + lv.start(), prov.open + lv.end(), f"province_size_level={size // 100}"))
        else:
            f = re.search(rb"\n(\t+)fort_level=", body)
            if not f:
                raise ProbeError(f"province {province} has no size and no fort_level line to write one beside")
            ind = f.group(1).decode()
            at = prov.open + f.start() + 1
            edits.append((at, at, f"{ind}province_size_value={size}\n{ind}province_size_level={size // 100}\n"))
    out = g
    for start, end, text in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        out = out[:start] + text.encode() + out[end:]
    return out


def read(g: bytes, province: int) -> list[str]:
    """What ``province`` holds: its holding's fields, its size, and each district with its buildings (a building's
    met needs as met/total, with the fills)."""
    provs = dict(T.entries(g, "provinces"))
    if province not in provs:
        return [f"province {province} is not in this save"]
    prov = provs[province]
    body = g[prov.open:prov.close]
    hold = re.search(rb"\n\t\tholding=\{", body)
    hb = g[prov.open + hold.end():gs.match_brace(g, prov.open + hold.end() - 1)] if hold else b""
    lines = [f"province {province}:"]
    for key in ("type", "districts", "regular_district_slot_limit", "holding_district", "resource_district"):
        m = re.search(rb"\n\t+" + key.encode() + rb"=(\{[^}]*\}|\S+)", hb)
        lines.append(f"  {key}: {m.group(1).decode() if m else '-'}")
    for key in ("province_size_value", "province_size_level"):
        m = re.search(rb"\b" + key.encode() + rb"=(\S+)", body)
        lines.append(f"  {key}: {m.group(1).decode() if m else '-'}")
    dd = dict(T.entries(g, "districts/database")) if b"\ndistricts={" in g else {}
    bd = dict(T.entries(g, "buildings/database")) if b"\nbuildings={" in g else {}
    ids = re.findall(rb"\d+", b" ".join(re.findall(rb"(?:holding_district|resource_district)=(\d+)", hb)
                                        + re.findall(rb"\bdistricts=\{([^}]*)\}", hb)))
    for d in ids:
        e = dd.get(int(d))
        if e is None:
            continue
        db = g[e.open:e.close]
        typ = re.search(rb"type=\"?(\w+)", db)
        blds = []
        bl = re.search(rb"buildings=\{([^}]*)\}", db)
        for bi in re.findall(rb"\d+", bl.group(1) if bl else b""):
            be = bd.get(int(bi))
            if be is None:
                continue
            bb = g[be.open:be.close]
            name = re.search(rb"type=\"?(\w+)", bb).group(1).decode()
            states = re.findall(rb"fulfilled_trade_good_needs=(\w+)\s+trade_good_fullfilment_instances=(\d+)", bb)
            if states:
                ok = sum(s == b"completely_met_building_need" for s, _ in states)
                name += f" (needs met {ok}/{len(states)}, fills {','.join(n.decode() for _, n in states)})"
            blds.append(name)
        lines.append(f"  district {int(d)}: {typ.group(1).decode() if typ else '?'}: {', '.join(blds) or '-'}")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="probe", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 2)[2])
    ap.add_argument("save", nargs="?", help="the save to copy (only read)")
    ap.add_argument("--read", metavar="SAVE", help="print what the province holds in SAVE, and stop")
    ap.add_argument("--province", type=int, required=True, help="the province id (Galway is 20)")
    ap.add_argument("--to", metavar="DIR", help="the folder the probe save is written to")
    ap.add_argument("--name", help=f"the probe's name: the file is {PREFIX}<name>.ck3")
    ap.add_argument("--district", action="append", default=[], metavar="TYPE:PRIMARY[:BUILDING...]")
    ap.add_argument("--slot-limit", type=int, metavar="N")
    ap.add_argument("--size", type=int, metavar="VALUE")
    ap.add_argument("--met", metavar="BUILDING[,...]", help="buildings written with every need met")
    ap.add_argument("--fills", type=int, metavar="N", help="with --met: fill each need N times, not the definition's")
    ap.add_argument("--game-dir", help="the game folder (default: --game-dir, $CK3_GAME_DIR, then discovery)")
    ap.add_argument("--force", action="store_true", help="replace an existing probe save of that name")
    a = ap.parse_args(argv)
    from ..savefile import read_save, write_save
    if a.read:
        for line in read(read_save(a.read).gamestate, a.province):
            print(line)
        return 0
    if not (a.save and a.to and a.name):
        ap.error("give the save, --to and --name (or --read SAVE)")
    if not (a.district or a.size is not None):
        ap.error("nothing to write: give --district and/or --size")
    out = Path(a.to) / f"{PREFIX}{a.name}.ck3"
    if out.exists() and not a.force:
        print(f"ERROR: {out} exists (--force to replace it)", file=sys.stderr)
        return 2
    if Path(a.save).resolve() == out.resolve():
        print("ERROR: the probe is never written over its input", file=sys.stderr)
        return 2
    try:
        districts = [District.parse(s) for s in a.district]
        met: dict[str, list[int]] = {}
        if a.met:
            names = {m.strip() for m in a.met.split(",") if m.strip()}
            from .arenas import game_dir                       # --game-dir, $CK3_GAME_DIR, then discovery
            gd = game_dir(a.game_dir)
            if gd is None:
                raise ProbeError("no game folder found (give --game-dir)")
            needs = building_needs(Path(gd), names)         # how many needs each has; --fills changes only the count
            unknown = names - set(needs)
            if unknown:
                raise ProbeError(f"--met: no such building in the game: {', '.join(sorted(unknown))}")
            met = {n: ([a.fills] * len(needs[n]) if a.fills is not None else needs[n]) for n in names}
            empty = [n for n, v in met.items() if not v]
            if empty:
                raise ProbeError(f"--met: no trade-good need in the definition of {', '.join(sorted(empty))}")
        save = read_save(a.save)
        save.set_gamestate(write(save.gamestate, a.province, districts, a.slot_limit, a.size, met))
    except ProbeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    res = write_save(save, out, force=a.force)        # write_save refuses an existing output itself, and the input
    print(f"wrote {out}  sha256 {res.sha256[:16]}")
    for line in read(save.gamestate, a.province):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
