"""Write ck3_save_migrator/known_titles/created_at_load.json: the titles a game version creates by itself when it loads
a save this tool wrote, measured as the titles in the game's re-save that the tool's output lacked (E23, 2026-11-23).

Run: python -I tests/one-offs/make_created_at_load.py <version> <output> <the game's re-save of it> [<output> <re-save> ...]

Each pair adds what the re-save has and the output lacks; the version's entry is their union, sorted, with the pairs
named. The 1.20 entry (d_knights_hospitaller) is kept as transplant_1_20.ENGINE_CREATED measured it (2026-10-31).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.rules.transplant_1_20 import ENGINE_CREATED  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

_KEY = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"key=\"?([^\"\s]+)\"?")
OUT = Path(__file__).resolve().parents[2] / "ck3_save_migrator" / "known_titles" / "created_at_load.json"


def keys(path: str) -> set[str]:
    g = read_save(path).gamestate
    b = gs.locate(g, "landed_titles/landed_titles")
    return {m.group(1).decode() for e in gs.iter_entries(g, *b.body) if e.key and e.key.isdigit()
            for m in [_KEY.search(g, e.open, min(e.close, e.open + 4096))] if m}


def main(version: str, *pairs: str) -> None:
    created, sources = set(), []
    for out, resave in zip(pairs[::2], pairs[1::2]):
        new = {k for k in keys(resave) - keys(out) if not k.startswith("x_")}
        created |= new
        sources.append({"output": Path(out).name, "re-save": Path(resave).name, "created": len(new)})
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else {}
    data.setdefault("1.20", {"titles": sorted(ENGINE_CREATED),
                             "measured": "the game's own saves of the migrated founding campaign, 2026-10-31"})
    data[version] = {"titles": sorted(created), "measured": sources}
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{version}: {len(created)} titles from {len(sources)} pair(s) -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1], *sys.argv[2:])
