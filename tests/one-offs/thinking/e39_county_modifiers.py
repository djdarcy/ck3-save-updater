"""E39, the modifiers half (the director, 2026-11-25): every modifier on the campaign's county records, by kind.

For each modifier key found in county_manager/counties of a save: how many counties carry it, timed or not, where
the game's files define it (common/modifiers) and what adds it (a grep of common/ and events/ for add_county_modifier
or the key), whether it reads as tied to a person's present task (council or court task modifiers), and whether its
effects are flat amounts or shares (a field ending in _mult / _percent / _factor reads as a share).

    python -I tests/one-offs/thinking/e39_county_modifiers.py <save> [only these counties, comma-separated]
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")


def modifier_defs() -> dict[str, tuple[str, str]]:
    """key -> (file, body) from common/modifiers."""
    out = {}
    for f in (GAME / "common" / "modifiers").glob("*.txt"):
        text = f.read_text(encoding="utf-8-sig", errors="replace")
        for m in re.finditer(r"(?m)^([A-Za-z0-9_]+)\s*=\s*\{", text):
            depth, i = 0, m.end() - 1
            for j in range(i, len(text)):
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                    if depth == 0:
                        out.setdefault(m.group(1), (f.name, text[i:j + 1]))
                        break
    return out


def adders(keys: set[str]) -> dict[str, list[str]]:
    out = defaultdict(list)
    pat = re.compile(r"\b(" + "|".join(map(re.escape, sorted(keys))) + r")\b") if keys else None
    if pat is None:
        return out
    for sub in ("common", "events"):
        for f in (GAME / sub).rglob("*.txt"):
            if "modifiers" in f.parts and f.parent.name == "modifiers":
                continue
            try:
                text = f.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            for m in pat.finditer(text):
                rel = str(f.relative_to(GAME))
                if rel not in out[m.group(1)]:
                    out[m.group(1)].append(rel)
    return out


def main(path: str, only: str | None) -> None:
    g = read_save(path).gamestate
    cm = gs.locate(g, "county_manager/counties")
    body = g[cm.open:cm.close]
    want = set(only.split(",")) if only else None
    seen: Counter = Counter()
    timed: Counter = Counter()
    where = defaultdict(list)
    for m in re.finditer(rb"\n\t*(c_[\w\-']+)=\{", body):
        c = m.group(1).decode()
        if want and c not in want:
            continue
        s = cm.open + m.end() - 1
        rec = g[s + 1:gs.match_brace(g, s)]
        for mm in re.finditer(rb"modifier=\{([^{}]*)\}", rec):
            blk = mm.group(1)
            k = re.search(rb'modifier="?([\w]+)"?', blk)
            if not k:
                continue
            key = k.group(1).decode()
            seen[key] += 1
            if re.search(rb"expiration_date=|days=|years=", blk):
                timed[key] += 1
            if len(where[key]) < 4:
                where[key].append(c)
    defs = modifier_defs()
    add = adders(set(seen))
    print(f"{len(seen)} modifier keys on {path}{' (only ' + only + ')' if only else ''}\n")
    print("| modifier | counties | timed | defined in | effects | flat/share | task-tied? | added by (first 3) |")
    print("|---|---|---|---|---|---|---|---|")
    for key, n in seen.most_common():
        f, b = defs.get(key, ("-", ""))
        eff = re.findall(r"\b([a-z_]+)\s*=\s*-?[\d.]+", b)
        share = any(e.endswith(("_mult", "_percent", "_factor")) for e in eff)
        flat = any(not e.endswith(("_mult", "_percent", "_factor")) for e in eff)
        kind = "share" if share and not flat else "flat" if flat and not share else "both" if eff else "-"
        task = "yes" if re.search(r"task|councillor|marshal|steward|chancellor|spymaster|court_chaplain", key) \
            else "no"
        print(f"| {key} | {n} ({', '.join(where[key])}) | {timed[key]} | {f} | {', '.join(sorted(set(eff)))[:80]} "
              f"| {kind} | {task} | {'; '.join(add.get(key, [])[:3])} |")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
