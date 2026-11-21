"""E10 probe, repair option A (goal v2, S2/S3): write `culture=` on each living character that has none and belongs
to a house with no `head_of_house` -- the set the game itself listed (82 in ours and in the conversion, 0 fresh).
A PROBE: the values for characters with no determined source are provisional.

Source order: a parent's culture (the save determines it); else the character's 1.21 history culture, mapped to the
save's culture of that template (the files determine it); else the employer's culture; else the commonest culture
among the house's living members; else the save's commonest. Inserted before `rite=`, where the game writes it.

Prediction (written first): the listing on the probe names 0 characters; a soak logs culture-trigger errors near 0
(under 100) where ours logged 11,000-15,000.

Usage: python -I tests/one-offs/thinking/e10_probe_house_culture.py <game_dir> <in.ck3> <out.ck3>
"""
import collections
import glob
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator import gamestate as gs, translate  # noqa: E402
from ck3_save_migrator.savefile import read_save, write_save  # noqa: E402

CULT = re.compile(rb"\n\tculture=(\d+)")


def history_cultures(game):
    out = {}
    for f in glob.glob(game + "/history/characters/*.txt"):
        t = open(f, encoding="utf-8-sig", errors="replace").read()
        for m in re.finditer(r"(?m)^([0-9A-Za-z_]+)\s*=\s*\{", t):
            c = re.search(r'\n\s*culture\s*=\s*"?([a-z_]+)', t[m.end():m.end() + 1500])
            out[m.group(1)] = c.group(1) if c else None
    return out


def main(game, src, out):
    H = history_cultures(game)
    save = read_save(src)
    g = save.gamestate
    rev = {str(v).encode(): h for h, v in translate.character_lookup(g).items()}
    tmpl = {}
    for e in gs.iter_entries(g, *gs.locate(g, "culture_manager/cultures").body):
        t = re.search(rb'culture_template="([^"]+)"', g[e.open:e.close])
        if t:
            tmpl.setdefault(t.group(1).decode(), e.key)
    houses = {e.key: g[e.open:e.close] for e in gs.iter_entries(g, *gs.locate(g, "dynasties/dynasty_house").body)
              if e.key}
    chars, spans = {}, {}
    for sec in ("living", "dead_unprunable", "characters/dead_prunable"):
        for e in gs.iter_entries(g, *gs.locate(g, sec).body):
            if e.key:
                chars[e.key] = g[e.open:e.close]
                if sec == "living":
                    spans[e.key] = e.open
    par, members = {}, collections.defaultdict(list)
    for k, b in chars.items():
        c = re.search(rb"child=\{([^}]*)\}", b)
        for ch in (c.group(1).split() if c else []):
            par.setdefault(ch, []).append(k)
        h = re.search(rb"\n\tdynasty_house=(\d+)", b)
        if h and k in spans:
            members[h.group(1)].append(k)
    common = collections.Counter(m for b in chars.values() for m in CULT.findall(b)).most_common(1)[0][0]
    edits, how = [], collections.Counter()
    for k, o in spans.items():
        b = chars[k]
        h = re.search(rb"\n\tdynasty_house=(\d+)", b)
        if CULT.search(b) or not h or b"head_of_house=" in houses.get(h.group(1), b""):
            continue
        val = kind = None
        pc = [m.group(1) for m in (CULT.search(chars.get(q, b"")) for q in par.get(k, [])) if m]
        if pc:
            val, kind = pc[0], "parent"
        elif H.get(rev.get(k)) in tmpl:
            val, kind = tmpl[H[rev[k]]], "history"
        else:
            emp = re.search(rb"\n\t\temployer=(\d+)", b)
            ec = CULT.search(chars.get(emp.group(1), b"")) if emp else None
            hc = collections.Counter(m.group(1) for m in (CULT.search(chars[q]) for q in members[h.group(1)]) if m)
            if ec:
                val, kind = ec.group(1), "employer"
            elif hc:
                val, kind = hc.most_common(1)[0][0], "house members"
            else:
                val, kind = common, "save commonest"
        r = b.find(b"\n\trite=")
        edits.append((o + (r if r >= 0 else b.find(b"\n", 1)), b"\n\tculture=" + val))
        how[kind] += 1
    for at, ins in sorted(edits, reverse=True):
        save.replace_range(at, at, ins)
    res = write_save(save, out)
    print(f"wrote {out}: {len(edits)} characters given a culture, by source {dict(how)}; sha256 {res.sha256[:16]}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
