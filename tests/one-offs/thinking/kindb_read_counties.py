"""Kind (b)'s poc, the read (2026-11-24): for each county named, in each save given: holder (and his liege), de jure
duchy, its baronies with their holders, whether the holder is in the player's realm. Run it on our poc output and on
the game's re-save of it; the pass for each county is "the game keeps the county, its holder, its liege and its
baronies" (design 2026-11-23__19-51-46, A.1).

Run: python -I tests/one-offs/thinking/kindb_read_counties.py <key,key,...> <label>=<save> [<label>=<save> ...]
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

TITLES = "landed_titles/landed_titles"
FIELD = {f: re.compile(rb"\n\t" + f.encode() + rb"=(\d+)") for f in ("de_jure_liege", "holder")}

keys = sys.argv[1].split(",")
for arg in sys.argv[2:]:
    label, path = arg.split("=", 1)
    g = read_save(path).gamestate
    land = Land(g)
    realm = land.realm()
    ent = dict(T.entries(g, TITLES))
    key_of, field = {}, {}
    for i, e in ent.items():
        k = T._depth0(g, e, T._KEY)
        key_of[i] = k.decode() if k else "?"
        head = g[e.open:min(e.close, e.open + 4096)]
        field[i] = {f: (int(m.group(1)) if (m := rx.search(head)) else None) for f, rx in FIELD.items()}
    id_of = {k: i for i, k in key_of.items()}
    print(f"== {label}")
    for k in keys:
        i = id_of.get(k)
        if i is None:
            print(f"  {k}: (absent)")
            continue
        h = field[i]["holder"]
        hb = str(h).encode() if h is not None else None
        lieges = sorted(land.lieges.get(hb) or ()) if hb else []
        dj = field[i]["de_jure_liege"]
        bar = [(key_of[b], land.who(str(field[b]["holder"]).encode()) if field[b]["holder"] is not None else "-")
               for b, f in field.items() if f["de_jure_liege"] == i]
        print(f"  {k}: holder {land.who(hb) if hb else '(unheld)'}"
              f"{' [realm]' if hb in realm else ''}; liege {', '.join(land.who(x) for x in lieges) or 'none'}; "
              f"de jure {key_of.get(dj, '-') if dj is not None else 'none'}; baronies {bar}")
