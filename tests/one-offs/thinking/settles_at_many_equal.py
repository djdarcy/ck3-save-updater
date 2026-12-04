"""Is settles_at_many the same as the committed per-call settles_at, and how fast is it? (next-d, the lead's speed unit
for grow's report: 560 grown holdings ran over ten minutes per call.)

The old form is the module as committed at a git revision (loaded from `git show`, so the comparison is against the
code that was measured, not the rewritten one). For a seeded random sample of provinces with a holding in the save,
it compares every field of the two Baselines; then it times the new form over N provinces.

PREDICTION (written before the first run): every sampled Baseline equal; the per-call form about 10 s a province
(profiled: title_facts 3.8 s, Realms 2.4 s); the batch about 10 s to build the index and well under a millisecond a
province after it, so 600 provinces in about 12 s.
CONTROL: Galway (province 20) on the probe save galway_all_districts_A: 400 fed, level 4, 3 slots, in both forms.

Read-only. Usage: python -I tests/one-offs/thinking/settles_at_many_equal.py <save.ck3> [--rev e78776d] [--sample 30]
                  [--time 600]
"""
import argparse
import dataclasses
import random
import re
import subprocess
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import province_baseline as NEW  # noqa: E402
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.mapdata import barony_provinces, water_neighbours  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.toolbox.arenas import game_dir  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("save")
ap.add_argument("--rev", default="e78776d")
ap.add_argument("--sample", type=int, default=30)
ap.add_argument("--time", type=int, default=600)
a = ap.parse_args()

src = subprocess.run(["git", "-C", str(ROOT), "show", f"{a.rev}:ck3_save_migrator/province_baseline.py"],
                     capture_output=True, text=True, check=True).stdout
OLD = types.ModuleType("ck3_save_migrator.province_baseline_old")
OLD.__package__ = "ck3_save_migrator"
sys.modules[OLD.__name__] = OLD                       # dataclasses look their module up by name
exec(compile(src, f"province_baseline@{a.rev}", "exec"), OLD.__dict__)

gd = Path(game_dir(None))
water, bar = water_neighbours(gd), barony_provinces(gd)
g = read_save(a.save).gamestate
held = [p for p, e in T.entries(g, "provinces") if re.search(rb"\n\t\tholding=\{\s*\n\t+type=", g[e.open:e.close])]
sample = sorted(random.Random(7).sample(held, min(a.sample, len(held))))
if 20 in held and 20 not in sample:
    sample.insert(0, 20)

t = time.perf_counter()
old = {p: OLD.settles_at(g, gd, p, water=water, baronies=bar) for p in sample}
t_old = time.perf_counter() - t
t = time.perf_counter()
new = NEW.settles_at_many(g, gd, sample, water=water, baronies=bar)
t_new = time.perf_counter() - t

diff = [p for p in sample if dataclasses.asdict(old[p]) != dataclasses.asdict(new[p])]
print(f"{len(sample)} provinces: old per-call {t_old:.1f}s ({t_old / len(sample):.1f}s each), "
      f"new batch {t_new:.1f}s; differing: {len(diff)} {diff[:5]}")
if 20 in new:
    b = new[20]
    print(f"control, province 20: fed {b.fed:g}, level {b.level}, {b.slots} slots (old: {old[20].fed:g}, "
          f"{old[20].level}, {old[20].slots})")

many = held[:a.time]
t = time.perf_counter()
ix = NEW.SaveIndex(g)
t_ix = time.perf_counter() - t
t = time.perf_counter()
NEW.settles_at_many(g, gd, many, water=water, baronies=bar, index=ix)
t_many = time.perf_counter() - t
print(f"timing: index {t_ix:.1f}s once, then {len(many)} provinces in {t_many:.2f}s "
      f"({1000 * t_many / max(1, len(many)):.2f} ms each)")
