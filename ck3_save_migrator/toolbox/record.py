"""record: one record's fields across saves, oldest first, the fields that differ marked.

    python -m ck3_save_migrator.toolbox.record orig=Old.ck3 ours=New.ck3 --char 50353947
    python -m ck3_save_migrator.toolbox.record a.ck3 b.ck3 c.ck3 --title k_vladimir
    python -m ck3_save_migrator.toolbox.record a.ck3 b.ck3 --path vassal_contracts/database --id 4312

The question it answers is "where along the line did this change, and was it already so in the original?": the
first read of any report that a migrated save looks wrong (2026-11-24, E34: written by hand, six saves, 14 minutes).

For each save it prints where the record was found (a character may be in ``living``, ``dead_unprunable`` or
``characters/dead_prunable``), then one table: a row per field, a column per save. A row is marked ``*`` when the
saves do not all agree. A field that is a block is shown one level down (``landed_data.domain``); a long value is
cut, with its length and a short tag so two long values that differ still show as different. ``-`` means the save
has no such field; ``(not found)`` in the heading row means the save has no such record.

Read-only. Any game version: the reading assumes no current save (the 2022 saves of the founding campaign are 1.5.1).
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys

from .. import gamestate as gs
from . import saves as S

CHARACTER_HOMES = ("living", "dead_unprunable", "characters/dead_prunable", "characters/dead_unprunable")
# an entry's indentation may be none at all: the game writes landed_titles/landed_titles' entries at column 0
# (2026-11-25: every --title lookup said "(not found)" while this read required a tab)
_FIRST_ENTRY = re.compile(rb"\n(\t*)\d+=\{")
ABSENT = "-"


# ----------------------------------------------------------------------------- finding the record
def _block(g: bytes, path: str) -> gs.Block | None:
    try:
        return gs.locate(g, path)
    except (gs.GamestateError, KeyError, ValueError):
        return None


def entry(g: bytes, home: gs.Block, key: bytes) -> gs.Block | None:
    """The direct entry ``key={...}`` of ``home``. The indentation is taken from the home's own first entry, never
    assumed (a save written by another version nests a level deeper), so an id that also appears deeper inside
    someone else's record is not mistaken for the entry."""
    first = _FIRST_ENTRY.search(g, home.open, home.close)
    if not first:
        return None
    m = re.compile(rb"\n" + first.group(1) + re.escape(key) + rb"=\{").search(g, home.open, home.close)
    if not m:
        return None
    op = m.end() - 1
    return gs.Block(key, m.start() + 1 + len(first.group(1)), op, gs.match_brace(g, op))


def find_character(g: bytes, cid: str) -> tuple[str, gs.Block] | None:
    for path in CHARACTER_HOMES:
        home = _block(g, path)
        hit = entry(g, home, cid.encode()) if home else None
        if hit:
            return path, hit
    return None


def find_title(g: bytes, key: str) -> tuple[str, gs.Block] | None:
    """A title by its key (``k_vladimir``) or by its number in the save."""
    home = _block(g, "landed_titles/landed_titles")
    if not home:
        return None
    if key.isdigit():
        hit = entry(g, home, key.encode())
        return ("landed_titles/landed_titles", hit) if hit else None
    # 1.21 writes `type=title_type_x\tkey=c_y` on one line, where 1.20 wrote `key=` alone: gamestate's prefix
    # reads both layouts (S10, 2026-11-18)
    m = re.compile(rb"\n\t+" + gs.TITLE_KEY_PREFIX + rb"key=\"?" + re.escape(key.encode()) + rb"\"?\s").search(
        g, home.open, home.close)
    if not m:
        return None
    # the entry that holds this key line: the last entry opening before it at the home's own indentation
    first = _FIRST_ENTRY.search(g, home.open, home.close)
    opens = list(re.compile(rb"\n" + first.group(1) + rb"(\d+)=\{").finditer(g, max(home.open, m.start() - 4000), m.start()))
    if not opens:
        return None
    o = opens[-1]
    op = o.end() - 1
    return f"landed_titles/landed_titles/{o.group(1).decode()}", gs.Block(o.group(1), o.start() + 1, op, gs.match_brace(g, op))


def find_by_path(g: bytes, path: str, key: str) -> tuple[str, gs.Block] | None:
    home = _block(g, path)
    hit = entry(g, home, key.encode()) if home else None
    return (path, hit) if hit else None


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


# ----------------------------------------------------------------------------- the command
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="record", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=S.__doc__)
    ap.add_argument("saves", nargs="+", metavar="[label=]save", help="the saves, oldest first")
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--char", metavar="ID", help="a character, by its number")
    which.add_argument("--title", metavar="KEY", help="a title, by its key (k_vladimir) or its number")
    which.add_argument("--path", metavar="DATABASE", help="any database, by its path (vassal_contracts/database)")
    ap.add_argument("--id", help="with --path: the entry's key")
    ap.add_argument("--changed", action="store_true", help="only the fields that differ")
    ap.add_argument("--width", type=int, default=44, help="cut a value after this many characters (default 44)")
    ap.add_argument("--raw", action="store_true", help="also print the record whole, as each save has it")
    ap.add_argument("--saves-file", "--saves", dest="saves_file", metavar="FILE", help="names for @name (see below)")
    a = ap.parse_args(argv)
    if a.path and not a.id:
        ap.error("--path needs --id")

    try:
        named = S.parse(a.saves, S.read_names(a.saves_file))
    except S.SavesError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    what = f"character {a.char}" if a.char else f"title {a.title}" if a.title else f"{a.path} entry {a.id}"
    labels, places, tables, raws = [], [], [], []
    for label, path in named:
        try:
            save = S.open_save(label, path)
        except S.SavesError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        g = save.gamestate
        hit = (find_character(g, a.char) if a.char else find_title(g, a.title) if a.title
               else find_by_path(g, a.path, a.id))
        print(f"{label}: {path}\n    game {save.version or '?'}, date {save.date or '?'}; "
              + (f"in {hit[0]}, {hit[1].end - hit[1].start:,} bytes" if hit else "(not found)"))
        labels.append(label)
        places.append(hit[0] if hit else "(not found)")
        tables.append(fields(g, hit[1]) if hit else None)
        raws.append(g[hit[1].start:hit[1].end].decode("utf-8", "replace") if hit else "")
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
    print(f"\n{what}: {sum(marks)} of {len(names) + 1} row(s) differ across the {len(labels)} save(s)"
          + (" (only those shown)" if a.changed else "") + "\n")
    print(S.table(["field", *labels], rows, marks))
    if a.raw:
        for label, raw in zip(labels, raws):
            print(f"\n===== {label}\n{raw or '(not found)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
