"""The historical-people stops, recounted after E43: the script-named people with both shapes of id.

The people design (2026-11-24__11-54-09__dev-workflow-process__historys-people-saints-and-the-religion-rules-clears.md,
addendum 2026-11-25 21:55) gave four stops for djdarcy's choice of default: narrow, the people the game's scripts
name (105 lacked); middle, plus the authored kin of people the campaign has (+22); wide, plus the authored rulers
the campaign lacks (+534); widest, every authored person the campaign lacks (3,532). The narrow stop was counted
with a letter-first pattern for `character:<id>`, which E43 found missed every numeric id (766 named ids, not 461;
261 present in the reference, not 134). The lead confirmed that was a slip. Every stop above is cumulative, so all
four are recounted here.

The lacked people come from toolbox.census (alive in the reference, with a history id the campaign does not hold).
The script-named ids are every distinct `character:<id>` in the game's common/ and events/, an id of letters, digits
and underscores (both shapes). Prints each stop's size and what it adds over the one before, and the script-named
counts beside them.

PREDICTION (before the first run): narrow about 105 + 127 numeric = ~230 lacked; middle +~20; wide +~500; widest about
3,532 (the census itself is unchanged by E43).
CONTROL: the census's own lacked total must equal the design's 3,532 on the same two saves (the census is not what
E43 touched); and with the letter-first pattern the narrow stop must give the design's 105.

Read-only. Usage: python -I tests/one-offs/thinking/history_people_stops_recount.py <reference.ck3> <campaign.ck3>
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.toolbox.arenas import game_dir  # noqa: E402
from ck3_save_migrator.toolbox.census import census  # noqa: E402


def script_named(gd: Path, pattern: str) -> set[str]:
    rx = re.compile(pattern)
    out = set()
    for sub in ("common", "events"):
        for f in (gd / sub).rglob("*.txt"):
            out.update(m.group(1) for m in rx.finditer(f.read_text(encoding="utf-8-sig", errors="replace")))
    return out


def main():
    gd = Path(game_dir(None))
    ver = (gd.parent / "launcher" / "launcher-settings.json")
    vtxt = re.search(r'"rawVersion"\s*:\s*"([^"]+)"', ver.read_text(encoding="utf-8")) if ver.is_file() else None
    ref, camp = read_save(sys.argv[1]).gamestate, read_save(sys.argv[2]).gamestate
    c, rl, cl = census(ref, camp)
    camp_hist = set(cl.values())
    lacked = c.lacked
    both = script_named(gd, r"character:([A-Za-z0-9_]+)")
    letters = script_named(gd, r"character:([A-Za-z][A-Za-z0-9_]*)")
    print(f"game {vtxt.group(1) if vtxt else '?'}; script-named ids: {len(both)} (letter-first {len(letters)}, "
          f"numeric or other {len(both - letters)})")
    print(f"census: {c.alive:,} alive in the reference with a history id; the campaign has {c.has:,}; "
          f"lacked {len(lacked):,} (the design's control: 3,532)")

    def has_kin(f) -> bool:                      # a child or spouse the campaign has, by history id
        return any(rl.get(k) in camp_hist for k in f.kin if rl.get(k))

    # The design's narrow stop counts the script-named people in the reference's lookup whom the campaign lacks,
    # alive or dead in the reference (E43: of the 134 letter-first ones, 5 are alive; the design's "105 lacked of
    # 134" counts all of them). The other stops add alive people (the census's lacked list). Stops are sets of
    # history ids, so the dead script-named and the alive lacked are one population.
    alive_lacked = {h: f for r, h, f in lacked}
    for label, named in (("both shapes", both), ("letter-first only (the old count)", letters)):
        in_ref = {h for h in rl.values() if h in named}
        narrow = in_ref - camp_hist
        narrow_alive = narrow & set(alive_lacked)
        middle = narrow | {h for h, f in alive_lacked.items() if has_kin(f)}
        wide = middle | {h for h, f in alive_lacked.items() if f.landed}
        widest = wide | set(alive_lacked)
        print(f"\n{label}: script-named in the reference {len(in_ref)}, of them lacked by the campaign {len(narrow)} "
              f"({len(narrow_alive)} alive in the reference)")
        prev = 0
        for name, s in (("narrow", narrow), ("middle", middle), ("wide", wide), ("widest", widest)):
            print(f"  {name:7s} {len(s):6,}  (+{len(s) - prev:,})")
            prev = len(s)


if __name__ == "__main__":
    main()
