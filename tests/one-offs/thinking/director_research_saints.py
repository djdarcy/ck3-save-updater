"""Saints: who are a new game's saints, which faiths hold them, and do those people exist in a migrated save?

Read-only. For the fresh 1.21 save:
  - every faith whose block carries `saints={ ids }`: the faith's own id, its tag, and the ids;
  - for each saint id: the character's block (name, birth, death date, traits head), wherever it is filed.
Then, for a migrated save (the route output's re-save) and the game-converted control: is there a character
with the same first name and birth date (the only identity a save carries across worlds)?

Known-answer: 57 saints in the fresh save across 22 faiths (baselines.build_baseline's count).

Run: python -X utf8 <this file>     (from the repository root)
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.getcwd())
from ck3_save_migrator.savefile import read_save  # noqa: E402

SG = r"C:\Users\Extreme\Documents\Paradox Interactive\Crusader Kings III\save games"
FRESH = r"private\data\originals\reference-1.21\ref_1_21_987_10_27.ck3"
OTHERS = [
    ("the game-converted control", SG + r"\MIGRATE_TEST__ref_1_20_conv.ck3"),
    ("the route output, re-saved by the game", r"private\data\b4\b1_route_resave_input.ck3"),
    ("our 1.20 output (v17)", SG + r"\MIGRATE_TEST__v17.ck3"),
]


def load(path):
    return max((m.data for m in read_save(path).members), key=len)


def block_at(data, brace):
    depth, j = 0, brace
    while j < len(data):
        c = data[j]
        if c == 123:
            depth += 1
        elif c == 125:
            depth -= 1
            if depth == 0:
                return data[brace:j + 1]
        j += 1
    return data[brace:]


def character(data, cid):
    """The block `<cid>={ first_name=... }` at one tab or none, wherever characters are filed."""
    for m in re.finditer(rb"(?m)^\t?" + str(cid).encode() + rb"=\{\s*\n\t{1,2}first_name=", data):
        return block_at(data, data.index(b"{", m.start()))
    return None


def ident(b):
    name = re.search(rb'first_name="([^"]*)"', b)
    birth = re.search(rb"birth=(\d+\.\d+\.\d+)", b)
    death = re.search(rb"dead_data=\{[^}]*?date=(\d+\.\d+\.\d+)", b, re.S)
    faith = re.search(rb"\bfaith=(\d+)", b)
    return (name.group(1).decode("utf-8", "replace") if name else "?",
            birth.group(1).decode() if birth else "?",
            death.group(1).decode() if death else "alive?",
            faith.group(1).decode() if faith else "-")


fresh = load(FRESH)
# faiths that carry a saints list: walk back from each `saints={` to the enclosing `<id>={` at two tabs
saints_by_faith = collections.OrderedDict()
nested = 0
for m in re.finditer(rb"(?m)^\t+saints=\{", fresh):
    body = block_at(fresh, fresh.index(b"{", m.start()))
    if b"{" in body[1:]:
        nested += 1
        if nested == 1:
            print("a saints block with nested braces, shown raw:", body[:300])
        continue
    ids = [int(x) for x in body[1:-1].split()]
    # the faith id: nearest preceding line of the form "\t\t<digits>={"; the tag is written after the list
    fm = None
    for fm in re.finditer(rb"(?m)^\t\t(\d+)=\{", fresh[max(0, m.start() - 60000):m.start()]):
        pass
    fid = fm.group(1).decode() if fm else "?"
    t = re.search(rb'\btag="?([a-z_0-9]+)"?', fresh[m.end():m.end() + 2000])
    tag = t.group(1).decode() if t else None
    saints_by_faith[(fid, tag)] = ids
print(f"saints blocks with nested braces (not lists of ids): {nested}")
total = sum(len(v) for v in saints_by_faith.values())
distinct = sorted({i for v in saints_by_faith.values() for i in v})
print(f"fresh 1.21: {len(saints_by_faith)} faiths carry a saints list; {total} list entries; {len(distinct)} distinct people")
for (fid, tag), ids in saints_by_faith.items():
    print(f"  faith {fid} ({tag}): {len(ids)} saint(s)")

people = {}
missing = 0
for cid in distinct:
    b = character(fresh, cid)
    if b is None:
        missing += 1
        continue
    people[cid] = ident(b)
print(f"\ncharacter blocks found for {len(people)} of {len(distinct)} (not found: {missing})")
for cid, (name, birth, death, faith) in list(people.items())[:60]:
    print(f"  {cid:>6}  {name:22} born {birth:12} died {death:12} faith {faith}")

if people:
    b = character(fresh, next(iter(people)))
    print("\nthe first saint's block, head:")
    print("   " + b[:700].decode("utf-8", "replace").replace("\n", "\n   "))

for label, path in OTHERS:
    if not os.path.exists(path):
        print("MISSING", label)
        continue
    data = load(path)
    found = 0
    examples = []
    for cid, (name, birth, death, _f) in people.items():
        pat = rb'first_name="' + re.escape(name.encode("utf-8")) + rb'"\s*\n\t+birth=' + re.escape(birth.encode())
        if re.search(pat, data):
            found += 1
        elif len(examples) < 5:
            examples.append(f"{name} (born {birth})")
    lists = re.findall(rb"(?m)^\t+saints=\{([^}]*)\}", data)
    print(f"\n{label}: {found} of {len(people)} of the fresh game's saints exist as characters (same name and "
          f"birth date); saints lists in this save: {len(lists)}, holding {sum(len(x.split()) for x in lists)} ids"
          + (f"; absent e.g. {examples}" if examples else ""))
