"""Does the databases tool count what the director's script counted, and does an independent count agree?

The tooling goal's slice 4 known answer. The director's script (thinking/director_measure_databases_fresh_vs_converted.py)
counted each database with baselines.build_baseline(min_entries=1). The tool counts with savediff's database_paths and
field_coverage directly. Two checks:
1. the tool's counts equal build_baseline's on every database of every save (the script's method);
2. one database counted a third way, by the package's gamestate reader: ``living``'s numbered entries.

PREDICTION: check 1 equal on all four saves; check 2 equal for living in all four.
CONTROL: the two saves of the script's known answer that live in the Documents folder (conv121, ours120) are left out:
this goal keeps that folder out of reach; the four under private/data are used.

Read-only. Usage: python -I tests/one-offs/thinking/databases_known_answer.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.baselines import build_baseline  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.toolbox.databases import counts  # noqa: E402

SAVES = [
    ("fresh121", "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"),
    ("route_rs", "private/data/b4/b1_route_resave_input.ck3"),
    ("path_rs", "private/data/b4/b4_v17_resave_input.ck3"),
    ("orig18", "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"),
]
ok = True
for label, path in SAVES:
    g = read_save(path).gamestate
    tool = counts(g, 1)
    base = {k: v["entries"] for k, v in build_baseline(g, min_entries=1)["databases"].items()}
    living = sum(1 for e in gs.iter_entries(g, *gs.find_section(g, "living").body) if e.key and e.key.isdigit())
    same = tool == base
    ok &= same and tool.get("living") == living
    diff = sorted(set(tool.items()) ^ set(base.items()))[:6]
    print(f"{label}: {len(tool)} databases; equal to build_baseline: {same}{'' if same else ' ' + str(diff)}; "
          f"living tool={tool.get('living')} reader={living}")
print("ALL AGREE" if ok else "DISAGREEMENT")
sys.exit(0 if ok else 1)
