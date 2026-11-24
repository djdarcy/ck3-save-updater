"""E31 (2026-11-24, URGENT): does a 1.21 rule write an identity-space id (faith, rite, religion, holy_site,
organization, province) taken from the 1.21 reference into a save whose ids for that space differ?

`idschema.IDENTITY` declares those spaces the same in the save and the reference, which holds on the 1.8 route
(its religion rules copy the databases whole from the reference it transplants from) and not for a 1.20 save
against a 1.21 reference (8 of 103 faith ids agree). This builds R50's transplant plan the way the rule does on a
1.20 save against the 1.21 reference (the duchies 1.21 added that have counties and a de jure kingdom in the save,
plus B4's redrawn counties), closes it, and lists every reference from a carried entry into an identity space:
the space, the path in the entry, how many, examples, and whether the referenced id names the same thing in both
saves (by the entry's key, `tag=`, or `name=`).

Run: python -I tests/one-offs/thinking/e31_identity_refs_in_carry.py <1.20 save> <1.21 reference>
Read-only.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import idschema as S  # noqa: E402
from ck3_save_migrator import translate as TR  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.transplant import TITLES, Transplant  # noqa: E402

NAME = re.compile(rb"\n\t*(?:tag|name|key)=\"?([^\"\s]+)\"?")


def names(g: bytes, space: str) -> dict[int, str]:
    out = {}
    for sec in S.SPACES.get(space, ()):
        for i, e in TR.entries(g, sec).items():
            m = NAME.search(g, e.open, min(e.close, e.open + 2000))
            out[i] = m.group(1).decode() if m else "?"
    return out


def main(save_p: str, ref_p: str) -> None:
    save, ref = read_save(save_p).gamestate, read_save(ref_p).gamestate
    t = Transplant(save, ref)
    ref_keys = t.title_keys()
    save_keys = {k.decode() for k in TR.keyed(save, TITLES)}
    want = set()
    for i, k in ref_keys.items():
        if not k.startswith("d_") or k in save_keys:
            continue
        b = t.ref[t.entries(TITLES)[i].open:t.entries(TITLES)[i].close]
        v = re.search(rb"\n\tde_jure_vassals=\{([^}]*)\}", b)
        lg = re.search(rb"\n\tde_jure_liege=(\d+)", b)
        counties = [ref_keys.get(int(x), "") for x in (v.group(1).split() if v else [])]
        if lg and ref_keys.get(int(lg.group(1)), "") in save_keys and any(c in save_keys for c in counties):
            want.add(i)
    t.redrawn_plan()
    t.add("title", want, "R50")
    t.newduchy_plan()
    t.close()
    carried = {sp: set(ids) for sp, ids in t.carry.items() if ids}
    print("carried:", {sp: len(ids) for sp, ids in carried.items()})
    hits: dict[tuple[str, str], list] = defaultdict(list)
    for sp, ids in carried.items():
        for i in ids:
            got = t._entry(sp, i)
            if got is None:
                continue
            kind, e = got
            for path, rsp, v in t.references(kind, i, e):
                if rsp in S.IDENTITY:
                    hits[(rsp, f"{sp}:{path}")].append(v)
    if not hits:
        print("NO reference from a carried entry into an identity space.")
        return
    for space in sorted({s for s, _ in hits}):
        sn, rn = names(save, space), names(ref, space)
        for (s, where), vs in sorted(hits.items()):
            if s != space:
                continue
            c = Counter(vs)
            same = sum(n for v, n in c.items() if sn.get(v) == rn.get(v) and v in sn)
            print(f"{space} via {where}: {len(vs)} refs, {len(c)} distinct ids; same name in both saves for {same} "
                  f"refs; e.g. " + ", ".join(f"{v} (save {sn.get(v, '-')}, ref {rn.get(v, '-')})"
                                             for v, _ in c.most_common(5)))


if __name__ == "__main__":
    main(*sys.argv[1:3])
