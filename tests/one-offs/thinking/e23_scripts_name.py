"""E23: of the titles a fresh game has and our output lacks, how many do the game's own scripts name? (The 1.20 step's
decision of 2026-10-27 rested on this read: 252 of 323 missing titular titles were named by the scripts, so missing
titles are an error; lint.check_reference_titles' docstring.)

Run: python -I tests/one-offs/thinking/e23_scripts_name.py <game folder> <reference save> <output save> [<re-save>]

Reads every title-like word (b_/c_/d_/k_/h_/e_ plus name) in the game's common/ (outside landed_titles, the definitions
themselves), events/, gui/ and English localization. For the titles the output lacks: how many are named there, by
class (created by the game at load when a re-save is given; held or unheld, with or without de jure vassals, in the
fresh game). Read-only.
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

_KEY = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"key=\"?([^\"\s]+)\"?")
_HOLDER = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"holder=(\d+)")
_DJ = re.compile(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"de_jure_liege=(\d+)")


def titles(path):
    """key -> (held, has de jure vassals) for every titled entry."""
    g = read_save(path).gamestate
    b = gs.locate(g, "landed_titles/landed_titles")
    keys, held, parent = {}, {}, {}
    for e in gs.iter_entries(g, *b.body):
        if e.key and e.key.isdigit():
            body = g[e.open:min(e.close, e.open + 4096)]
            if m := _KEY.search(body):
                keys[e.key] = m.group(1).decode()
                held[e.key] = bool(_HOLDER.search(body))
                if d := _DJ.search(body):
                    parent[e.key] = d.group(1)
    has_kids = set(parent.values())
    return {k: (held[i], i in has_kids) for i, k in keys.items()}


def script_words(game: Path) -> set[str]:
    words = set()
    # scripts only: every title has its name in localization, so a localization hit says nothing (first run, 22:5x)
    for sub in ("common", "events"):
        for f in (game / sub).rglob("*"):
            if f.is_file() and f.suffix in (".txt", ".gui", ".yml") and "landed_titles" not in f.parts:
                words.update(re.findall(r"\b[bcdkhe]_[\w-]+", f.read_text(encoding="utf-8-sig", errors="replace")))
    return words


def main(game, ref_p, out_p, resave_p=None):
    ref, out = titles(ref_p), titles(out_p)
    created = set(titles(resave_p)) if resave_p else set()
    words = script_words(Path(game))
    missing = [k for k in ref if not k.startswith("x_") and k not in out]
    cls = Counter()
    named = Counter()
    examples = {}
    for k in missing:
        held, kids = ref[k]
        c = ("created by the game at load" if k in created else
             ("held" if held else "unheld") + ("; has vassals" if kids else "; no vassals"))
        cls[c] += 1
        if k in words:
            named[c] += 1
            examples.setdefault(c, []).append(k)
    print(f"missing from the output: {len(missing)}")
    for c, n in cls.most_common():
        print(f"  {c}: {n}; named by the game's scripts: {named[c]}  e.g. {examples.get(c, [])[:8]}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
