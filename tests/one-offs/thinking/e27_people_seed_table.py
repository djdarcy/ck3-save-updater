"""The history's-people design, build step 1 (the director, 2026-11-24): a read-only table that decides the risk of
each seed before anything is built.

Against a campaign save and a fresh reference of the same version:
1. the saints (faiths' `saints={ ids }`) and the people the game's scripts name (`character:<history id>` in the
   game's common/ and events/), matched by history id through each save's `character_lookup`;
2. the seed set: those the reference has, the campaign lacks, and who died before the campaign's `bookmark_date`;
   the overlap between the two sources;
3. for each seed, what it refers to (dynasty, house, culture, rite, relatives, provinces) and whether the campaign
   has it (a joined id, or an identity space); the one-hop family that a closure would pull;
4. history ids the campaign's lookup names whose character the save no longer has (pruned);
5. the reference's holy-site artifacts by name and site, against the campaign's character-held artifacts of the
   same name (the relics rule's rows).

Run: python -I tests/one-offs/thinking/e27_people_seed_table.py <campaign save> <fresh reference> "<game folder>"
Read-only.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ck3_save_migrator import idschema as S  # noqa: E402
from ck3_save_migrator import translate as TR  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.transplant import FAMILY, Transplant  # noqa: E402
from e27_script_named_people import lookup, script_named, section  # noqa: E402

DATE = re.compile(rb"dead_data=\{\s*date=(-?[\d.]+)")


def date_t(s: str) -> tuple:
    neg = s.startswith("-")
    parts = [int(x) for x in s.lstrip("-").split(".")]
    return (-parts[0] if neg else parts[0], *parts[1:])


def main(save_p: str, ref_p: str, game_dir: str) -> None:
    save, ref = read_save(save_p).gamestate, read_save(ref_p).gamestate
    game = Path(game_dir) / "game" if (Path(game_dir) / "game").is_dir() else Path(game_dir)
    start = date_t(re.search(rb"\nbookmark_date=([\d.]+)", save).group(1).decode())
    lk_s, lk_r = lookup(save), lookup(ref)
    rev_r = {v: k for k, v in lk_r.items()}
    t = Transplant(save, ref)

    def death(cid):
        got = t.character(cid)
        if got is None:
            return None
        m = DATE.search(ref, got[1].open, got[1].close)
        return date_t(m.group(1).decode()) if m else None

    saints = set()
    for m in re.finditer(rb"\n\t\t\tsaints=\{([\d\s]*)\}", section(ref, b"faiths")):
        saints |= {int(x) for x in m.group(1).split()}
    named = {lk_r[h] for h in script_named(game) if h in lk_r}
    print(f"campaign start {start}; saints in the reference {len(saints)}; script-named people in it {len(named)}")
    groups = {}
    for label, ids in (("saints", saints), ("script-named", named)):
        missing = {c for c in ids if rev_r.get(c) not in lk_s}
        dead_before = {c for c in missing if (d := death(c)) is not None and d < start}
        groups[label] = dead_before
        print(f"{label}: {len(ids)}; the campaign lacks {len(missing)}; of those dead before its start {len(dead_before)}")
    both = groups["saints"] & groups["script-named"]
    seeds = groups["saints"] | groups["script-named"]
    print(f"overlap {len(both)}; the seed set {len(seeds)}")

    refs_missing: dict[str, Counter] = defaultdict(Counter)
    family = set()
    for c in seeds:
        kind, e = t.character(c)
        for path, rsp, v in t.references(kind, c, e):
            if rsp is None:
                continue
            if rsp in S.IDENTITY:
                state = "identity space"
            elif rsp == "character":
                state = "in the campaign" if v in t.tr.spaces["character"].join else "not in the campaign"
                if path in FAMILY or path.startswith("family_data/child"):
                    if v not in t.tr.spaces["character"].join and v not in seeds:
                        family.add(v)
            else:
                state = "in the campaign" if v in t.tr.spaces[rsp].join else "not in the campaign"
            refs_missing[rsp][state] += 1
    print("what the seeds refer to (space: joined to the campaign / not / identity):")
    for rsp, c in sorted(refs_missing.items()):
        print(f"  {rsp}: {dict(c)}")
    print(f"one-hop family a closure would pull (not in the campaign, not seeds): {len(family)}")

    lv = section(save, b"living") + section(save, b"dead_unprunable")
    have = {int(x) for x in re.findall(rb"\n(\d+)=\{", lv)}
    pruned = [h for h, cid in lk_s.items() if cid not in have]
    print(f"campaign lookup entries whose character the save no longer has (pruned): {len(pruned)}")

    def artifacts(g):
        out = []
        for i, e in dict(TR.entries(g, "artifacts/artifacts")).items():
            b = g[e.open:e.close]
            n = re.search(rb'\n\t+name="([^"]+)"', b)
            hs = re.search(rb"\n\t+holy_site_owner=(\d+)", b)
            ow = re.search(rb"\n\t+owner=(\d+)", b)
            out.append((n.group(1).decode() if n else "?", int(hs.group(1)) if hs else None,
                        int(ow.group(1)) if ow else None))
        return out
    site_type = {}
    hsb = section(ref, b"religion")
    for m in re.finditer(rb"\n\t\t(\d+)=\{\n\t\t\tholy_site_type=([a-z_]+)", hsb):
        site_type[int(m.group(1))] = m.group(2).decode()
    ra, sa = artifacts(ref), artifacts(save)
    at_sites = [(n, site_type.get(s, s)) for n, s, _ in ra if s is not None]
    held = Counter(n for n, s, o in sa if o is not None)
    clash = [(n, st) for n, st in at_sites if held.get(n)]
    print(f"reference holy-site artifacts {len(at_sites)}; whose name a campaign character holds: {len(clash)}")
    for n, st in clash:
        print(f"  {n} at {st} (the campaign holds {held[n]})")


if __name__ == "__main__":
    main(*sys.argv[1:4])
