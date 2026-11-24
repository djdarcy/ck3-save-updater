"""Write ck3_save_migrator/game_data/created_at_load/vanilla_<version>/titles.txt and its manifest.toml: the titles a
game version creates by itself when it loads a save this tool wrote, measured as the titles in the game's re-save that
the tool's output lacked (E23, 2026-11-23). Until the data-folders move (2026-11-24) this wrote one JSON keyed by
version line, `known_titles/created_at_load.json`.

Run: python -I tests/one-offs/make_created_at_load.py <version> <output> <the game's re-save of it> [<output> <re-save> ...]
  <version> is the game build that made the re-saves, e.g. 1.21.0.3; lint matches it by its line (1.21).

Each pair adds what the re-save has and the output lacks; the build's list is their union, sorted, one title per line,
with the pairs named in the manifest. The 1.20 list (d_knights_hospitaller) is kept as transplant_1_20.ENGINE_CREATED
measured it (2026-10-31).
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
OUT = Path(__file__).resolve().parents[2] / "ck3_save_migrator" / "game_data" / "created_at_load"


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
    d = OUT / f"vanilla_{version}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "titles.txt").write_text("".join(t + "\n" for t in sorted(created)), encoding="utf-8", newline="\n")
    line = ".".join(version.split(".")[:2])
    (d / "manifest.toml").write_text(
        "# What this build folder holds and where it came from; the rule is in game_data/README.md.\n"
        f'kind = "created_at_load"\nbuild = "vanilla_{version}"\nfiles = ["titles.txt"]\nobtained = "measured"\n'
        f"source = {json.dumps(json.dumps(sources))}\nscript = \"tests/one-offs/make_created_at_load.py\"\n"
        f'game_line = "{line}"\n# one save\'s measurement: another campaign may see the game create a different set\n',
        encoding="utf-8", newline="\n")
    if not (OUT / "vanilla_1.20.1.2" / "titles.txt").is_file():          # the 1.20 list, as ENGINE_CREATED holds it
        print("note: no 1.20 list; ENGINE_CREATED is lint's fallback:", sorted(ENGINE_CREATED))
    print(f"{version}: {len(created)} titles from {len(sources)} pair(s) -> {d}")


if __name__ == "__main__":
    main(sys.argv[1], *sys.argv[2:])
