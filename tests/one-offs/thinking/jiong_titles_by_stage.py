"""djdarcy's question (2026-11-24): Grand Chancellor Jiong of Song (106125 in the running game) holds 399 titles. Did our
tool give them, or the game? Count, in each save given, the titles every character named Jiong holds, by tier, and
how many of them each save's 1.20 reference also gives him.

Run: python -I tests/one-offs/thinking/jiong_titles_by_stage.py <label>=<save> [<label>=<save> ...]
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

NAME = sys.argv[1] if not sys.argv[1].count("=") else "Jiong"
for arg in sys.argv[1:]:
    if "=" not in arg:
        continue
    label, path = arg.split("=", 1)
    land = Land(read_save(path).gamestate)
    held: dict[bytes, list[str]] = {}
    for t, f in land.realms.titles.items():
        k = f[b"key"]
        if k:
            h = land.holder_of(k)
            if h is not None:
                held.setdefault(h, []).append(k.decode())
    top = sorted(held.items(), key=lambda kv: -len(kv[1]))
    print(f"== {label}: the most titles held: " +
          "; ".join(f"{land.who(c)} {len(ks)}" for c, ks in top[:4]))
    for c, ks in top:
        if land.who(c).startswith(NAME):
            tiers = Counter(k.split("_", 1)[0] for k in ks)
            print(f"  {land.who(c)}: {len(ks)} titles {dict(sorted(tiers.items()))}; e.g. {sorted(ks)[:6]}")
