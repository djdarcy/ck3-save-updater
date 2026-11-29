"""Does `toolbox.probe` write the same saves as galway_all_districts.py did? (unit 1, the known answer.)

The lead's script wrote variants A to G of Galway (province 20) from golden121_route_faces_edits_v0.6.137 on
2026-11-27 and 28 (the saves are kept in the game's save folder, only read here). This rebuilds each with the tool,
from the same input, in one pass, and compares gamestates with the kept variant:
  A  the four districts            B  A + regular_district_slot_limit=4      C  A's districts in reverse order
  D  A + size 350                  E  A + size 450                           F  A + size 550
  G  F + outer_walls_2 and manor_hunting_grounds_2 written as met, each need's own fills (2)
PREDICTION (written before the first run): A, B, D, E, F and G byte-equal; C differs only in which id each district
got (the script reversed A's id list; the tool hands ids out in the order given), so C is compared by what --read
prints, with the ids taken out.
CONTROL: A against B must differ (the slot limit line), or the comparison is not looking.

Read-only on the inputs; writes the rebuilt saves to the folder given. Usage:
    python -I tests/one-offs/thinking/probe_tool_known_answer.py <scratch folder>
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.toolbox import probe as P  # noqa: E402

SAVES = Path.home() / "Documents" / "Paradox Interactive" / "Crusader Kings III" / "save games"
SRC = SAVES / "MIGRATE_TEST__golden121_route_faces_edits_v0.6.137.ck3"
D4 = ["villages_district:pb_villages_02:turbary_common_2", "manor_houses_district:pb_manor_houses_02:manor_hunting_grounds_2",
      "walls_district:pb_walls_02:outer_walls_2", "port_district:pb_port_02:wharf_2"]
VARIANTS = {"A": [], "B": ["--slot-limit", "4"], "C": None, "D": ["--size", "350"], "E": ["--size", "450"],
            "F": ["--size", "550"], "G": ["--size", "550", "--met", "outer_walls_2,manor_hunting_grounds_2"]}

scratch = Path(sys.argv[1])
results = {}
for v, extra in VARIANTS.items():
    dist = list(reversed(D4)) if extra is None else D4
    args = [str(SRC), "--province", "20", "--to", str(scratch), "--name", f"known_{v}", "--force"]
    args += [x for d in dist for x in ("--district", d)] + (extra or [])
    assert P.main(args) == 0
    mine = read_save(scratch / f"{P.PREFIX}known_{v}.ck3").gamestate
    kept = read_save(SAVES / f"MIGRATE_TEST__probe_galway_all_districts_{v}_v0.6.137.ck3").gamestate
    if mine == kept:
        results[v] = "byte-equal"
    else:
        # the ids out: in the "district N:" lines and in the districts list itself
        strip = lambda g: [re.sub(r"\d+", "#", ln) if ln.startswith("  districts:")   # noqa: E731
                           else re.sub(r"district \d+", "district #", ln) for ln in P.read(g, 20)]
        results[v] = ("same holding by --read (ids differ)" if strip(mine) == strip(kept)
                      else f"DIFFERS ({len(mine) - len(kept):+d} bytes)")
a = read_save(scratch / f"{P.PREFIX}known_A.ck3").gamestate
b = read_save(scratch / f"{P.PREFIX}known_B.ck3").gamestate
print("control, A against B:", "differ (good)" if a != b else "EQUAL: the comparison is not looking")
for v, r in results.items():
    print(f"  {v}: {r}")
