"""Build the asset-carry set's JSON from asset_set_families.py's measure: one cell per 1.20 building family, its
account by the class it falls in, then the /set script's check. The classes and their accounts are the lead's reading
of the table, the proposal and the rules (2026-11-29); each says what it rests on.

python -I -X utf8 tests/one-offs/thinking/asset-set/build_asset_set.py <families.json> <out.json> <subject>
"""
from __future__ import annotations

import json
import subprocess
import sys

HOLDING = {"castle", "city", "temple", "tribe", "temple_citadel", "nomadic_camp", "herder_camp"}
MAPPED = {"pastures", "cereal_fields", "ramparts", "outposts", "farm_estates"}
WONDER = {"pam_abbey_of_st_gall", "pam_lateran_basilica", "pam_palais_de_papes", "pam_reims_cathedral",
          "great_project_cathedral"}
DUCHY = {"royal_forest", "march", "blacksmiths", "jousting_lists"}
sys.path.insert(0, __file__.replace("\\", "/").rsplit("/tests/", 1)[0])
from ck3_save_migrator.carry_1_21 import RESOURCE_FAMILIES  # noqa: E402

# The families R46 carries are the code's own list, never typed here (E68, 2026-12-04: this file listed ten by hand
# where carry_1_21.RESOURCE_FAMILIES holds four, and the set said "handled" for six that nothing carries).
RESOURCE = set(RESOURCE_FAMILIES)
RESOURCE_KIND_NOT_CARRIED = {"wind_furnace", "windmills", "qanats", "murex_farm", "spice_plantation",
                             "hillside_grazing"} - RESOURCE      # resource-type by the proposal; no rule carries them
QUESTION = {"guild_halls": "Q1", "regimental_grounds": "Q2", "tax_assessor": "Q3", "market_villages": "Q4",
            "hill_farms": "Q5", "stilted_granaries": "Q6", "breweries": "Q7", "smiths": "Q8", "warrior_lodges": "Q9",
            "megalith": "Q10"}


def account(x: dict) -> tuple[str, str, str]:
    f, n = x["family"], x["seen"]
    s, q = x["shipped"], x["with_proposal"]
    if f in HOLDING:
        return ("handled", "R44 (carry_holding_tiers, the repair pass with a witness)",
                "the holding's own line; the carry skips it. On the route alone (no repair pass) the game's "
                "conversion resets tiers above 1")
    if f in MAPPED:
        return ("handled", "the successor table's row -> carry_districts (R41/R42)",
                f"{s['written']} of {n} written; {s['refused']} refused by the game's rules ({s['why'][0][0] if s['why'] else '-'})")
    if f in WONDER:
        return "handled", "R33/R35 (carry_wonders)", "same key, its wonder district found"
    if f == "temple_in_jerusalem":
        return ("unhandled", "the wonder lookup misses temple_in_jerusalem_01 (H5 of the 11-25 proposal)",
                "reopens when wonder_district finds it inside dome_of_the_rock_01_district")
    if f in DUCHY:
        return "handled", "R45/R48 (carry_duchy_capitals)", "same key in a duchy-capital district"
    if f in RESOURCE:
        return ("handled", "R46 (carry_resource_districts, the repair pass) into the province's resource slot",
                "Q11 open: also a regular row? On the route alone (no repair pass) not carried")
    if f in RESOURCE_KIND_NOT_CARRIED:
        return ("unhandled", "carried by nothing: not in carry_1_21.RESOURCE_FAMILIES, and no row in the table (E68)",
                f"reopens when R46 gains the family or the table a row; {n} in the campaign. The 1.21 buildings the "
                "proposal names for these need district levels R46 never writes")
    if f in QUESTION:
        return ("unhandled", f"no pick yet: the proposal's {QUESTION[f]}, a card on the review page v4",
                f"reopens when djdarcy answers {QUESTION[f]}; {n} in the campaign")
    if not x["table"] and x["proposal_pick"]:
        w = (f"with the proposal's row: {q['written']} written, {q['kept_locked']} kept though culture-locked, "
             f"{q['refused']} refused ({q['why'][0][0] if q['why'] else '-'})") if n else "none in the campaign"
        return ("unhandled", f"the table's row waits on djdarcy's review card (proposal: {x['confidence'] or '?'})",
                f"reopens when he answers its card; {w}")
    return "unknown", "", ""


def main(src: str, out: str, subject: str) -> int:
    fams = json.loads(open(src, encoding="utf-8").read())
    cells, rows = [], []
    for x in fams:
        acc, by, note = account(x)
        cells.append({"values": {"family": x["family"]}, "account": acc, "by": by, "note": note})
        rows.append((x["family"], x["seen"], acc, by, note))
    table = {"subject": subject, "dimensions": [{"name": "family", "values": [x["family"] for x in fams]}],
             "impossible": [], "classes": [], "cells": cells, "gap_line": ""}
    c = {k: sum(1 for x in cells if x["account"] == k) for k in ("unknown", "unhandled", "impossible")}
    table["gap_line"] = (f"gaps: {c['unknown']} unknown of {len(cells)} cells (0 classes) -- unhandled "
                         f"{c['unhandled']}, impossible {c['impossible']}; dimensions checked: 1 (family, read off "
                         f"the campaign and the table); suspected and not named: the holding's main-building tier "
                         f"under the district level ceiling (decision 3 of the proposal); family: finite; "
                         f"subject: {subject}")
    open(out, "w", encoding="utf-8").write(json.dumps(table, indent=1))
    chk = subprocess.run([sys.executable, r"C:/Users/Extreme/.claude/skills/set/set_table.py", "check", out],
                         capture_output=True, text=True)
    print(chk.stdout.strip() or chk.stderr.strip())
    for r in rows:
        print("\t".join(str(v) for v in r))
    return chk.returncode


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
