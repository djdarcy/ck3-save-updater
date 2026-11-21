"""E10 probe (goal 2026-11-21__15-06-39): write `culture=` on the characters whose culture cannot resolve, to test
account P in the game. A PROBE ONLY: the culture value is provisional and nothing here ships.

A living character resolves when it carries `culture=`, has a `character_lookup` link, or a parent resolves
(recursively). Each unresolved one gets a provisional culture: its spouse's, else its employer's, else its house
head's, else the save's most common culture. The value is inserted before the entry's `rite=` line, where the game
writes it.

Prediction (written first, design 15:05 addendum): with these written, the soak's bare culture-trigger errors fall from
about 3,400 a game year to under 10% of that.

Usage: python -I tests/one-offs/thinking/e10_probe_save.py <in.ck3> <out.ck3>
"""
import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs, translate  # noqa: E402
from ck3_save_migrator.savefile import read_save, write_save  # noqa: E402

CULT = re.compile(rb"\n\tculture=(\d+)")


def main(src, out):
    save = read_save(src)
    g = save.gamestate
    linked = {str(v).encode() for v in translate.character_lookup(g).values()}
    chars, spans = {}, {}
    for sec in ("living", "dead_unprunable", "dead_prunable"):
        try:
            for e in gs.iter_entries(g, *gs.locate(g, sec).body):
                if e.key:
                    chars[e.key] = g[e.open:e.close]
                    if sec == "living":
                        spans[e.key] = (e.open, e.close)
        except Exception:
            pass
    parents = {}
    for k, b in chars.items():
        fd = re.search(rb"family_data=\{", b)
        if fd:
            body = b[fd.end():gs.match_brace(b, fd.end() - 1)]
            c = re.search(rb"child=\{([^}]*)\}", body)
            for ch in (c.group(1).split() if c else []):
                parents.setdefault(ch, []).append(k)
    memo = {}

    def culture_of(k, depth=0):
        """The culture id a character resolves to, or None; b'linked' when only a lookup link supplies it."""
        if k in memo:
            return memo[k]
        b = chars.get(k)
        if b is None:
            return None
        m = CULT.search(b)
        if m:
            memo[k] = m.group(1)
            return memo[k]
        if k in linked:
            memo[k] = b"linked"
            return memo[k]
        memo[k] = None
        if depth < 40:
            for q in parents.get(k, []):
                r = culture_of(q, depth + 1)
                if r:
                    memo[k] = r
                    break
        return memo[k]

    common = collections.Counter(m for b in chars.values() for m in CULT.findall(b)).most_common(1)[0][0]
    houses = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "dynasties/dynasty_house").body) if e.key}
    edits, how = [], collections.Counter()
    for k, (o, c) in spans.items():
        b = chars[k]
        if CULT.search(b) or culture_of(k):
            continue
        val, src_kind = None, None
        for kind, rx, pool in (("spouse", rb"\n\t\tprimary_spouse=(\d+)", None),
                               ("employer", rb"\n\t\temployer=(\d+)", None)):
            m = re.search(rx, b)
            if m:
                r = culture_of(m.group(1))
                if r and r != b"linked":
                    val, src_kind = r, kind
                    break
        if val is None:
            h = re.search(rb"\n\tdynasty_house=(\d+)", b)
            hh = re.search(rb"\n\thead_of_house=(\d+)", houses.get(h.group(1), b"")) if h else None
            r = culture_of(hh.group(1)) if hh else None
            if r and r != b"linked":
                val, src_kind = r, "house head"
        if val is None:
            val, src_kind = common, "most common"
        rite = b.find(b"\n\trite=")
        at = o + (rite if rite >= 0 else b.find(b"\n", 1))
        edits.append((at, b"\n\tculture=" + val))
        how[src_kind] += 1
    for at, ins in sorted(edits, reverse=True):
        save.replace_range(at, at, ins)
    res = write_save(save, out)
    print(f"wrote {out}: {len(edits)} characters given a provisional culture, by source {dict(how)}; "
          f"sha256 {res.sha256[:16]}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
