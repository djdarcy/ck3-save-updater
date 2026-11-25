"""Kind (b)'s poc, stage 1 (the 19:51 design's addendum A.1; E33 kind (b), E19): does the game keep a county we create
before its load? One county of each kind the measurement found, created by the transplant restricted to its id (added
to R50's carry, nothing else changed), with the holder and liege the transplant's own planners give it:

  c_embrunais  subdivision of c_forcalquier (Alpais, in the realm); the game puts it in d_provence, a fresh game in
               d_dauphine
  c_artois     mixed (1 barony from c_lille, Rorgon, in the realm; 3 new); the game keeps d_flanders, fresh d_artois
  c_bormio     new land (2 new baronies, no parent); the game puts it in d_tyrol, fresh d_upper_lombardy
  c_bandava    mixed, outside the realm (c_grobin, Traidenis)

Run (writes the update's output; read it, then load it guarded):
  python -I tests/one-offs/thinking/kindb_poc_four_counties.py update <the 1.20 save> --reference <1.21 ref> ... -o <out>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import transplant as TP  # noqa: E402
from ck3_save_migrator.cli import main  # noqa: E402

KEYS = ("c_embrunais", "c_artois", "c_bormio", "c_bandava")
_add = TP.Transplant.add
done = []


def add(self, space, ids, rule):
    if rule == "R50" and space == "title" and not done:
        by_key = {k: i for i, k in self.title_keys().items()}
        extra = {by_key[k] for k in KEYS if k in by_key}
        print(f"[kindb-poc] R50 carries {len(set(ids))} titles; adding {len(extra)}: "
              f"{sorted(k for k in KEYS if k in by_key)}", flush=True)
        ids = set(ids) | extra
        done.append(extra)
    return _add(self, space, ids, rule)


TP.Transplant.add = add
rc = main(sys.argv[1:])
if not done:
    print("[kindb-poc] R50 never added titles: nothing was created", flush=True)
sys.exit(rc)
