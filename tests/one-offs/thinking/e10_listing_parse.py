"""E10 S2: read what e10_list_culture_null.txt made the game log, and compare it with a save on disk.

The game writes, per listed object, a debug.log line "... line: 19: E10 CHAR" (or 25: E10 COUNTY) followed by the
scope line, e.g. "Bhima Silara of  (Internal ID 68823) weak (Character - 68823)!" or "Zhang Family (Internal ID:
21042 - Internal Key: x_c_nf_1394) weak (Landed_title - 21042)!".

Usage: python -I tests/one-offs/thinking/e10_listing_parse.py <debug.log> [<save.ck3>]
With a save: for each listed character, its culture field, whether that culture lacks fascination_marker, and its
role (ruler / courtier with an employer / other); for counties, the keys (map counties c_* only).
"""
import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

# two forms seen: "(Internal ID 68823) weak (Character - 68823)" and, for history characters, "(Internal ID: 110857 -
# Historical ID 217207) weak (Character - 110857)" (the first parse missed the second form: every id read as "?")
CHAR = re.compile(r"weak \(Character - (\d+)\)")
HIST = re.compile(r"Historical ID (\w+)\)")
TITLE = re.compile(r"Internal Key: ([A-Za-z0-9_]+)\) weak \(Landed_title")


HISTS = []


def parse(path):
    lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    chars, counties = [], []
    for i, ln in enumerate(lines):
        if ln.endswith("E10 CHAR"):
            m = CHAR.search(lines[i + 1]) if i + 1 < len(lines) else None
            h = HIST.search(lines[i + 1]) if i + 1 < len(lines) else None
            chars.append(m.group(1) if m else "?")
            HISTS.append(h.group(1) if h else None)
        elif ln.endswith("E10 COUNTY"):
            m = TITLE.search(lines[i + 1]) if i + 1 < len(lines) else None
            counties.append(m.group(1) if m else "?")
    return chars, counties


def main(log, save=None):
    chars, counties = parse(log)
    mapc = [c for c in counties if c.startswith("c_")]
    ids = sorted(int(c) for c in chars if c.isdigit())
    print(f"{log}: characters listed {len(chars)} (with a Historical ID: {sum(1 for h in HISTS if h)}; internal ids "
          f"{ids[:1]}..{ids[-1:]}); titles listed {len(counties)}, of them map counties (c_*) {len(mapc)}: {mapc[:12]}")
    print(f"  historical ids e.g. {[h for h in HISTS if h][:8]}")
    if not save or not chars:
        return
    from ck3_save_migrator import gamestate as gs
    from ck3_save_migrator.savefile import read_save
    g = read_save(save).gamestate
    cults = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "culture_manager/cultures").body)
             if e.key}
    nomark = {k for k, b in cults.items() if b"fascination_marker=" not in b}
    living = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "living").body) if e.key}
    holders = set()
    for e in gs.iter_entries(g, *gs.locate(g, "landed_titles/landed_titles").body):
        holders.update(re.findall(rb"\n\tholder=(\d+)", g[e.open:e.close])[-1:])
    kinds, roles = collections.Counter(), collections.Counter()
    for c in chars:
        b = living.get(c.encode())
        if b is None:
            kinds["not in living"] += 1
            continue
        m = re.search(rb"\n\tculture=(\d+)", b)
        kinds["no culture field" if not m else "culture lacks marker" if m.group(1) in nomark
              else "culture not in db" if m.group(1) not in cults else "culture fine on disk"] += 1
        roles["ruler" if c.encode() in holders else "courtier" if b"employer=" in b else "other"] += 1
    print(f"  on disk ({Path(save).name}): {dict(kinds)}; roles {dict(roles)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
