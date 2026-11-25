"""Kind (b), the director's count (addendum G of the we-create design, 2026-11-24): every county the game created at its
conversion of our R54 output, read in its re-save. For each: who holds it; the holders of the held baronies inside it;
is the county's holder that barony holder; his liege before (our output, by person) and after; in the player's realm
before and after; its de jure duchy against the one 1.21's own files give (common/landed_titles nesting).

Run: python -I tests/one-offs/thinking/kindb_count_all_created.py <our output> <the game's re-save> <1.21 game folder>
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import deadtitles as D  # noqa: E402
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

TITLES = "landed_titles/landed_titles"
RX = {f: re.compile(rb"\n\t" + f.encode() + rb"=(\d+)") for f in ("de_jure_liege", "holder")}


def table(g: bytes):
    key_of, field = {}, {}
    for i, e in T.entries(g, TITLES):
        k = T._depth0(g, e, T._KEY)
        key_of[i] = k.decode() if k else "?"
        body = g[e.open:e.close]                       # bounded by the entry itself (the 4 KB window misled twice)
        field[i] = {f: (int(m.group(1)) if (m := rx.search(body)) else None) for f, rx in RX.items()}
    return key_of, field


out_g, re_g = (read_save(p).gamestate for p in sys.argv[1:3])
parent, _ = D.title_tree(Path(sys.argv[3]) / "common" / "landed_titles")
out_land, re_land = Land(out_g), Land(re_g)
out_realm, re_realm = out_land.realm(), re_land.realm()
out_key_of, out_field = table(out_g)
out_keys = set(out_key_of.values())
out_id = {k: i for i, k in out_key_of.items()}
key_of, field = table(re_g)


def holder_before(b: int):
    """The barony's holder in OUR output, before the load (19:2x correction: reading it in the re-save let the game's
    own reassignment feed the count; c_castellane's b_digne, Agnes's before, Pernelle's after)."""
    o = out_id.get(key_of[b])
    return out_field[o]["holder"] if o is not None else None
created = sorted(i for i, k in key_of.items() if k.startswith("c_") and k not in out_keys)
tally, odd = Counter(), []
for i in created:
    k = key_of[i]
    h = field[i]["holder"]
    hb = str(h).encode() if h is not None else None
    inside = [b for b, f in field.items() if f["de_jure_liege"] == i]
    held = {holder_before(b) for b in inside if holder_before(b) is not None}
    for b in inside:
        hb0, hb1 = holder_before(b), field[b]["holder"]
        if hb0 is not None and hb1 != hb0:
            tally["baronies taken at load"] += 1
            odd.append(f"  {key_of[b]} (in {k}): {out_land.who(str(hb0).encode())} -> "
                       f"{re_land.who(str(hb1).encode()) if hb1 else '(unheld)'} at load")
    rule = "no held barony" if not held else ("one barony holder" if len(held) == 1 else "two or more holders")
    match = h in held if held else None
    lg_after = sorted(re_land.lieges.get(hb) or ()) if hb else []
    lg_before = sorted(out_land.lieges.get(hb) or ()) if hb else []
    in_b, in_a = (hb in out_realm) if hb else None, (hb in re_realm) if hb else None
    dj = field[i]["de_jure_liege"]
    duchy, want = key_of.get(dj) if dj is not None else None, parent.get(k)
    tally[rule] += 1
    tally[f"holder is the barony holder: {match}"] += 1
    tally[f"liege kept: {lg_before == lg_after}"] += 1
    tally[f"realm before {in_b} after {in_a}"] += 1
    tally[f"duchy as 1.21's files: {duchy == want}"] += 1
    if rule != "one barony holder" or match is False or lg_before != lg_after or in_b != in_a:
        odd.append(f"  {k}: {rule}; holder {re_land.who(hb) if hb else '(unheld)'}; barony holders {sorted(held)}; "
                   f"liege {lg_before} -> {lg_after}; realm {in_b} -> {in_a}; duchy {duchy} (files {want})")
print(f"created by the game: {len(created)} counties")
for t, n in sorted(tally.items()):
    print(f"  {t}: {n}")
print("by name, every county outside 'one barony holder, kept, liege and realm unchanged':")
print("\n".join(odd) or "  (none)")
print("duchy faults:", sorted(f"{key_of[i]} in {key_of.get(field[i]['de_jure_liege'])} (files {parent.get(key_of[i])})"
                             for i in created if key_of.get(field[i]["de_jure_liege"]) != parent.get(key_of[i])))
