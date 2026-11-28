"""record: one record's fields across saves, oldest first, the fields that differ marked.

    python -m ck3_save_migrator.toolbox.record orig=Old.ck3 ours=New.ck3 --char 50353947
    python -m ck3_save_migrator.toolbox.record a.ck3 b.ck3 c.ck3 --title k_vladimir
    python -m ck3_save_migrator.toolbox.record a.ck3 b.ck3 --path vassal_contracts/database --id 4312
    python -m ck3_save_migrator.toolbox.record a.ck3 b.ck3 --kind culture_manager/cultures --join culture_template,name

``--kind DATABASE`` asks it of every entry of a database at once: the entries are joined across the saves (by the
first of the ``--join`` fields each carries, else by its key), and for each save and the next it prints how many are
in both, how many in only one, and per field how many joined entries differ, with examples. ``--where FIELD=VALUE``
keeps only matching entries. A join key held by more than one entry in a save is counted and left out, never
resolved by picking one.

The question it answers is "where along the line did this change, and was it already so in the original?": the
first read of any report that a migrated save looks wrong (2026-11-24, E34: written by hand, six saves, 14 minutes).

For each save it prints the homes it searched and how many entries each holds (so a "not found" can be read against
what was searched), and where the record was found (a character may be in ``living``, ``dead_unprunable`` or
``characters/dead_prunable``), then one table: a row per field, a column per save. When a record occurs more than once
in a save (a key held twice in one home is a fault in the save), a WARNING line says so and every occurrence gets its
own column, ``label#1``, ``label#2``: never only the first or the last. A row is marked ``*`` when the columns do not
all agree.

How it is tested against a wrong "not found", the worst fault it can have (it is believed): entries are found by the
grammar (``key={ ... }`` at the home's depth, by counting braces), never by an indentation or a key shape read from
one entry; the tests hold homes with entries at column 0 and indented side by side, keyed by numbers and by words,
with a duplicated key, in both the 1.20 and the 1.21 title layout (tests/test_toolbox_record.py). A field that is a block is shown one level down (``landed_data.domain``); a long value is
cut, with its length and a short tag so two long values that differ still show as different. ``-`` means the save
has no such field; ``(not found)`` in the heading row means the save has no such record.

Read-only. Any game version: the reading assumes no current save (the 2022 saves of the founding campaign are 1.5.1).
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass, field

from .. import gamestate as gs
from . import saves as S

CHARACTER_HOMES = ("living", "dead_unprunable", "characters/dead_prunable", "characters/dead_unprunable")
_FIRST_NAME = re.compile(rb'\n\t+first_name="([^"]*)"')
ABSENT = "-"

# How a record is found, and why this way (2026-11-25, three misses in one day, each a "not found" for a record that
# was there, which is the worst fault this tool can have, because it is believed): a home's entries are read by the
# grammar, `key={ ... }` at the home's own depth by counting braces (gamestate.iter_entries), never by an indentation
# or a key shape remembered from the home's first entry. Entries may sit at column 0 or indented in the same home
# (the carry appends reference rows unindented), be keyed by a number or a word, and a key may occur more than once
# in one home (a fault in a save, which must be shown, never hidden). Every occurrence is returned.


@dataclass
class Found:
    """Where a record was looked for and what was there: every occurrence, and how many entries each home holds,
    so a "not found" can be read against the size of what was searched."""
    hits: list = field(default_factory=list)      # (home path, Block), in file order, every occurrence
    homes: dict = field(default_factory=dict)     # home path -> number of entries it holds (absent home: not listed)


def _block(g: bytes, path: str) -> gs.Block | None:
    try:
        return gs.locate(g, path)
    except (gs.GamestateError, KeyError, ValueError):
        return None


def _entries(g: bytes, home: gs.Block) -> list[gs.Block]:
    return list(gs.iter_entries(g, *home.body))


def look(g: bytes, paths, match) -> Found:
    """Every entry of the homes at ``paths`` for which ``match(g, entry)`` holds."""
    out = Found()
    for path in paths:
        home = _block(g, path)
        if home is None:
            continue
        ents = _entries(g, home)
        out.homes[path] = len(ents)
        out.hits += [(path, e) for e in ents if match(g, e)]
    return out


def by_key(key: str):
    k = key.encode()
    return lambda g, e: e.key == k


def by_title_key(key: str):
    """A title entry whose own `key` field (a direct child, not one deeper) is ``key``."""
    k = key.encode()

    def match(g, e):
        if k not in g[e.open:e.close]:                # cheap filter before reading the entry's children
            return False
        return any(c.key == b"key" and g[c.value_start:c.value_end].strip(b'"') == k
                   for c in gs.iter_children(g, *e.body))
    return match


def find_character(g: bytes, cid: str) -> Found:
    return look(g, CHARACTER_HOMES, by_key(cid))


def find_title(g: bytes, key: str) -> Found:
    """A title by its number in the save, or by its key (``k_vladimir``)."""
    return look(g, ("landed_titles/landed_titles",), by_key(key) if key.isdigit() else by_title_key(key))


def find_by_path(g: bytes, path: str, key: str) -> Found:
    return look(g, (path,), by_key(key))


def name_of(g: bytes, cid: str) -> str | None:
    """A character's first name, from his first record (``None`` when he has none, or none is named)."""
    hits = find_character(g, cid).hits if cid.isdigit() else []
    if not hits:
        return None
    blk = hits[0][1]
    m = _FIRST_NAME.search(g, blk.open, blk.close)
    return m.group(1).decode("utf-8", "replace") if m else None


# ----------------------------------------------------------------------------- the record as fields
def _text(g: bytes, a: int, b: int) -> str:
    return " ".join(g[a:b].decode("utf-8", "replace").split())


def fields(g: bytes, block: gs.Block, depth: int = 2, prefix: str = "") -> dict[str, str]:
    """``field -> value`` of a record. A field that is a block of ``key=value`` children is opened one level
    (``landed_data.domain``) down to ``depth``; a list, or a block at the last level, is one value. A field that
    repeats (``spouse=``) keeps every value, joined by `` | ``."""
    out: dict[str, list[str]] = {}
    for c in gs.iter_children(g, *block.body):
        if c.key is None:
            out.setdefault(prefix + "(list)", []).append(_text(g, c.value_start, c.value_end))
            continue
        name = prefix + c.key.decode("utf-8", "replace")
        keyed = c.block is not None and any(k.key for k in gs.iter_children(g, *c.block.body))
        if keyed and depth > 1:
            for k, v in fields(g, c.block, depth - 1, name + ".").items():
                out.setdefault(k, []).append(v)
        else:
            out.setdefault(name, []).append(_text(g, c.value_start, c.value_end))
    return {k: " | ".join(v) for k, v in out.items()}


def shown(value: str, width: int) -> str:
    """A value cut to ``width``; a cut value says its length and a tag of the whole, so differences stay visible."""
    if len(value) <= width:
        return value
    tail = f"... ({len(value):,} chars, #{hashlib.sha1(value.encode()).hexdigest()[:6]})"
    return value[:max(8, width - len(tail))] + tail


# ----------------------------------------------------------------------------- a whole kind of record
# `--kind` asks of a whole database what `--path --id` asks of one entry: every entry of the database in each save,
# joined across the saves, and per field how many joined entries differ (the questions pass of 2026-11-27: cultures,
# faiths, schemes and the rest, each re-written by hand). Entries are read by the grammar, as above; a join key held
# by more than one entry in a save is counted and left out of the comparison, never resolved by picking one.

def _plain(value: str) -> str:
    """A value with its quotes off, so a change of quoting is not counted as a change."""
    return " ".join(part.strip('"') for part in value.split())


def kind_rows(g: bytes, path: str, join: list[str], where: dict[str, str]) -> tuple[dict, int, int, int]:
    """(join key -> the entry's fields, entries read, entries left out by --where, join keys held twice). The join
    key is the first of ``join``'s fields an entry carries (``name:`` + the field when it is not the first), else
    the entry's own key."""
    home = _block(g, path)
    rows: dict[str, dict] = {}
    twice: set[str] = set()
    read = filtered = 0
    for e in _entries(g, home) if home is not None else []:
        read += 1
        f = {k: _plain(v) for k, v in fields(g, e).items()}
        if any(f.get(k) != v for k, v in where.items()):
            filtered += 1
            continue
        key = next((name if i == 0 else f"{field_}:{name}" for i, field_ in enumerate(join)
                    if (name := f.get(field_))), None) if join else None
        key = key or ("#" + e.key.decode("utf-8", "replace") if e.key else f"@{e.start}")
        if key in rows or key in twice:
            twice.add(key)
            rows.pop(key, None)
            continue
        rows[key] = f
    return rows, read, filtered, len(twice)


def compare_kind(a: dict, b: dict, wanted: list[str]) -> tuple[list, list, list, dict]:
    """(only in a, only in b, in both, field -> [(key, a's value, b's value)] for the joined entries that differ)."""
    both = sorted(set(a) & set(b))
    names = sorted({k for key in both for k in (*a[key], *b[key])})
    if wanted:
        names = [k for k in names if any(k == w or k.startswith(w + ".") for w in wanted)]
    diffs = {}
    for k in names:
        d = [(key, a[key].get(k, ABSENT), b[key].get(k, ABSENT)) for key in both if a[key].get(k) != b[key].get(k)]
        if d:
            diffs[k] = d
    return sorted(set(a) - set(b)), sorted(set(b) - set(a)), both, diffs


def main_kind(a, named: list[tuple[str, Path]], wanted: list[str]) -> int:
    join = [j.strip() for j in (a.join or "").split(",") if j.strip()]
    where = {}
    for spec in a.where or []:
        k, sep, v = spec.partition("=")
        if not sep or not k.strip():
            print(f"ERROR: --where takes FIELD=VALUE, not {spec!r}", file=sys.stderr)
            return 2
        where[k.strip()] = v.strip().strip('"')
    labels, tables = [], []
    for label, path in named:
        try:
            save = S.open_save(label, path)
        except S.SavesError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        rows, read, filtered, twice = kind_rows(save.gamestate, a.kind, join, where)
        print(f"{label}: {path}\n    game {save.version or '?'}, date {save.date or '?'}; {a.kind}: {read:,} entries"
              + (f", {filtered:,} left out by --where" if filtered else "")
              + (f"; WARNING: {twice:,} join key(s) held by more than one entry, left out" if twice else ""))
        labels.append(label)
        tables.append(rows)
        del save
    if not any(tables):
        print(f"\n{a.kind}: no entries in any of the {len(labels)} save(s)")
        return 1
    print(f"\njoined by {', '.join(join) + ', else ' if join else ''}the entry's key")
    for i in range(len(tables) - 1):
        only_a, only_b, both, diffs = compare_kind(tables[i], tables[i + 1], wanted)
        print(f"\n== {labels[i]} -> {labels[i + 1]}: {len(both):,} in both, {len(only_a):,} only in {labels[i]}, "
              f"{len(only_b):,} only in {labels[i + 1]}")
        for k, d in sorted(diffs.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            ex = "; ".join(f"{key}: {shown(x, a.width // 2)} -> {shown(y, a.width // 2)}" for key, x, y in d[:a.examples])
            print(f"  {k}: {len(d):,} of {len(both):,} differ  e.g. {ex}")
        if not diffs:
            print("  no field differs")
    return 0


# ----------------------------------------------------------------------------- the command
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="record", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=S.__doc__)
    ap.add_argument("saves", nargs="+", metavar="[label=]save", help="the saves, oldest first")
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--char", metavar="ID", help="a character, by its number")
    which.add_argument("--title", metavar="KEY", help="a title, by its key (k_vladimir) or its number")
    which.add_argument("--path", metavar="DATABASE", help="any database, by its path (vassal_contracts/database)")
    which.add_argument("--county", metavar="KEY", help="a county's own record (county_manager/counties), by its "
                                                        "title key: development, culture, faith, control")
    which.add_argument("--kind", metavar="DATABASE",
                       help="every entry of a database (culture_manager/cultures), joined across the saves; per "
                            "field, how many differ between each save and the next")
    ap.add_argument("--id", help="with --path: the entry's key (a number, or a word such as a title key)")
    ap.add_argument("--join", metavar="FIELD[,FIELD...]",
                    help="with --kind: join entries by the first of these fields they carry (culture_template,name); "
                         "default: the entry's key, which is right only when the saves share their ids")
    ap.add_argument("--where", action="append", metavar="FIELD=VALUE",
                    help="with --kind: only entries whose field has this value (repeatable)")
    ap.add_argument("--examples", type=int, default=2, help="with --kind: examples per differing field (default 2)")
    ap.add_argument("--fields", metavar="NAME[,...]",
                    help="only these fields (a block's name takes its parts: --fields landed_data takes "
                         "landed_data.domain and the rest)")
    ap.add_argument("--changed", action="store_true", help="only the fields that differ")
    ap.add_argument("--width", type=int, default=44, help="cut a value after this many characters (default 44)")
    ap.add_argument("--raw", action="store_true", help="also print the record whole, as each save has it")
    ap.add_argument("--saves-file", "--saves", dest="saves_file", metavar="FILE", help="names for @name (see below)")
    a = ap.parse_args(argv)
    if a.path and not a.id:
        ap.error("--path needs --id")
    if a.county:
        a.path, a.id = "county_manager/counties", a.county
    wanted = [f.strip() for f in (a.fields or "").split(",") if f.strip()]

    if (a.join or a.where) and not a.kind:
        ap.error("--join and --where go with --kind")
    try:
        named = S.parse(a.saves, S.read_names(a.saves_file))
    except S.SavesError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if a.kind:
        return main_kind(a, named, wanted)
    what = f"character {a.char}" if a.char else f"title {a.title}" if a.title else f"{a.path} entry {a.id}"
    labels, places, tables, raws = [], [], [], []
    for label, path in named:
        try:
            save = S.open_save(label, path)
        except S.SavesError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        g = save.gamestate
        found = (find_character(g, a.char) if a.char else find_title(g, a.title) if a.title
                 else find_by_path(g, a.path, a.id))
        searched = ", ".join(f"{p} ({n:,} entries)" for p, n in found.homes.items()) or "no such home in this save"
        print(f"{label}: {path}\n    game {save.version or '?'}, date {save.date or '?'}; searched {searched}")
        if not found.hits:
            print("    (not found)")
        elif len(found.hits) > 1:
            print(f"    WARNING: found {len(found.hits)} times; every occurrence is shown, in file order "
                  f"({label}#1, {label}#2, ...). A key held twice in one home is a fault in the save.")
        for n, (home, blk) in enumerate(found.hits or [(None, None)], 1):
            col = label if len(found.hits) <= 1 else f"{label}#{n}"
            if blk is not None:
                print(f"    {col}: in {home} at offset {blk.start:,}, {blk.end - blk.start:,} bytes")
            labels.append(col)
            places.append(home or "(not found)")
            table = fields(g, blk) if blk is not None else None
            if table and a.title and table.get("holder", "").isdigit():
                who = name_of(g, table["holder"])        # the holder's name beside the number, from this save
                if who:
                    table["holder"] = f"{table['holder']} ({who})"
            if table is not None and wanted:
                table = {k: v for k, v in table.items() if any(k == w or k.startswith(w + ".") for w in wanted)}
            tables.append(table)
            raws.append(g[blk.start:blk.end].decode("utf-8", "replace") if blk is not None else "")
        del save, g                                   # one gamestate in memory at a time (they are 200 MB and more)
    if not any(t is not None for t in tables):
        print(f"\n{what}: not found in any of the {len(labels)} save(s)")
        return 1

    names: list[str] = []
    for t in tables:
        for k in t or ():
            if k not in names:
                names.append(k)
    rows, marks = [["(found in)", *places]], [len(set(places)) > 1]
    for k in names:
        vals = [ABSENT if t is None or k not in t else t[k] for t in tables]
        differs = len(set(vals)) > 1
        if a.changed and not differs:
            continue
        rows.append([k, *[shown(v, a.width) for v in vals]])
        marks.append(differs)
    print(f"\n{what}: {sum(marks)} of {len(names) + 1} row(s) differ across the {len(labels)} column(s)"
          + (" (only those shown)" if a.changed else "") + "\n")
    print(S.table(["field", *labels], rows, marks))
    if a.raw:
        for label, raw in zip(labels, raws):
            print(f"\n===== {label}\n{raw or '(not found)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
