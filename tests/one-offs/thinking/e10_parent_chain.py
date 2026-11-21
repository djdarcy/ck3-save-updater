"""E10, account P (goal 2026-11-21__15-06-39): does a culture-less, unlinked character's parent chain end in a culture?

A character resolves if it carries `culture=` or a `character_lookup` link; else if a parent resolves (recursively).
Parents are found by reversing every character's `family_data` child list (living and dead sections).

Prediction (written first): nearly all of the fresh game's 2,209 resolve; most of ours' 14,095 do not.

Usage: python -I tests/one-offs/thinking/e10_parent_chain.py <save.ck3> [...]
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402

sys.setrecursionlimit(10000)
for p in sys.argv[1:]:
    g = read_save(p).gamestate
    cl = gs.locate(g, "character_lookup")
    linked = {sid for _, sid in re.findall(rb"([0-9A-Za-z_]+)=(\d+)", g[cl.body[0]:cl.body[1]])}
    chars = {}
    for sec in ("living", "dead_unprunable", "characters/dead_prunable"):
        try:
            for e in gs.iter_entries(g, *gs.locate(g, sec).body):
                if e.key:
                    chars[e.key] = g[e.open:e.close]
        except Exception:
            pass
    parents = {}
    for k, b in chars.items():
        fd = re.search(rb"family_data=\{", b)
        if not fd:
            continue
        body = b[fd.end():gs.match_brace(b, fd.end() - 1)]
        c = re.search(rb"child=\{([^}]*)\}", body)
        for ch in (c.group(1).split() if c else []):
            parents.setdefault(ch, []).append(k)
    memo = {}

    def res(k, depth=0):
        if k in memo:
            return memo[k]
        b = chars.get(k)
        if b is None:
            return False
        if re.search(rb"\n\tculture=\d+", b) or k in linked:
            memo[k] = True
            return True
        if depth > 40:
            return False
        memo[k] = False
        r = any(res(q, depth + 1) for q in parents.get(k, []))
        memo[k] = r
        return r

    living = [e.key for e in gs.iter_entries(g, *gs.locate(g, "living").body) if e.key]
    cless = [k for k in living if not re.search(rb"\n\tculture=\d+", chars[k]) and k not in linked]
    ok = sum(1 for k in cless if res(k))
    noparent = sum(1 for k in cless if not parents.get(k))
    holders = set()
    for e in gs.iter_entries(g, *gs.locate(g, "landed_titles/landed_titles").body):
        holders.update(re.findall(rb"\n\tholder=(\d+)", g[e.open:e.close])[-1:])
    bad = [k for k in cless if not res(k)]
    print(f"{Path(p).name[:40]}: culture-less unlinked living {len(cless)}; parent chain resolves {ok}; "
          f"no recorded parent {noparent}; characters known {len(chars)}; unresolved {len(bad)}, of them rulers "
          f"{sum(1 for k in bad if k in holders)}; e.g. {[k.decode() for k in bad[:5]]}")
