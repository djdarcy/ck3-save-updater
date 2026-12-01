"""The artifacts a save holds, and who holds them.

An artifact is an entry of the ``artifacts={ artifacts={ ... } }`` database, keyed by its id, with an ``owner=``::

    artifacts={
    	artifacts={
    		21={
    			name="Pugyel Dynasty Banner"
    			type="wall_big"
    			...
    			owner=33569272
    		}

and its id stands in the owner's inventory, inside the owner's character entry::

    		inventory={
    			owner=33569272
    			equipped={ ... }
    			artifacts={ 20 21 72 }
    		}

An id is ``(generation << 24) | slot`` (finding F14). A copied artifact under the next free slot at generation 0,
with its id added to the owner's inventory list, loads and survives the game's own re-save (finding F17).

**Entries are found by their braces, not their indentation.** One of our writers put 55 entries of the founding
campaign's 1.20 save at column 0 (``4836={`` with no tabs before it), and a reader that looked for two tabs missed
them all (EMERGING-TRACK E61). An entry's own fields are read at its depth 1: the text between its nested blocks, so
a ``type=`` or ``owner=`` inside ``history`` or ``visuals`` is never taken for the entry's own.

An artifact's ``durability=`` wears down by one a year (less with an antiquarian) and the artifact is gone at zero;
its own ``max_durability=`` is what full means, since a script may give it another maximum than its rarity's default.

Design: 2026-11-06__21-37-30__dev-workflow-process__save-edits-front-door.md (addendum 2026-11-09 02:51, U16);
2026-11-29__19-26-17__dev-workflow-process__the-repair-artifacts-edit.md (the reader by braces, the template check).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import gamestate as gs

SLOT_MASK = 0xFFFFFF
_HEAD = re.compile(rb"[ \t]*(\d+)=\{")          # an entry's head, at whatever indentation (column 0 included)
# an entry's own scalar fields, searched only in the text between its nested blocks (its depth 1)
_FIELD = re.compile(rb'(?m)^[ \t]*(owner|name|type|template|durability|max_durability)=("[^"\r\n]*"|[^\s{}"]+)')
_INVENTORY = re.compile(rb"(?m)^\t\tinventory=\{")
_LIST = re.compile(rb"(?m)^\t\t\tartifacts=\{([^}]*)\}")


@dataclass(frozen=True)
class Artifact:
    id: int
    start: int                      # the entry, from its line's start (its indentation included) to just past its "}"
    end: int
    name: str
    type: str                       # "" when the entry names none (770 of play14's 4,702 do not)
    owner: int | None
    owner_at: tuple[int, int] | None    # where the owner's digits are in the gamestate
    durability: str = ""            # as the save writes it ("31.66"), "" when the entry has none
    durability_at: tuple[int, int] | None = None
    max_durability: str = ""        # the artifact's own maximum ("60"), "" when the entry has none
    max_at: tuple[int, int] | None = None
    template: str = ""              # its scripted template ("mpo_severed_head_template"), "" when none


def _depth1(g: bytes, open_: int, close: int):
    """The spans of a block's body that lie at its depth 1: the text between its nested blocks."""
    pos = open_ + 1
    for child in gs.iter_entries(g, open_ + 1, close):
        yield pos, child.start
        pos = child.end
    yield pos, close


def _unquote(v: bytes) -> str:
    return (v[1:-1] if v[:1] == b'"' and v[-1:] == b'"' else v).decode("utf-8", "replace")


def artifacts(g: bytes) -> dict[int, Artifact]:
    """Every artifact of the save, by id: each entry of the database found by counting braces, so an entry the
    save writes at any indentation is seen. Empty when the save has no artifacts database."""
    try:
        db = gs.locate(g, "artifacts/artifacts")
    except gs.GamestateError:
        return {}
    out = {}
    for e in gs.iter_entries(g, db.open + 1, db.close):
        if not e.key or not e.key.isdigit():
            continue
        line = g.rfind(b"\n", 0, e.start) + 1
        start = line if not g[line:e.start].strip() else e.start      # keep the entry's own indentation
        fields: dict[bytes, tuple[bytes, int, int]] = {}
        for a, b in _depth1(g, e.open, e.close):
            for m in _FIELD.finditer(g, a, b):
                fields.setdefault(m.group(1), (m.group(2), m.start(2), m.end(2)))   # the first, as before

        def text(key: bytes, default: str = "") -> str:
            return _unquote(fields[key][0]) if key in fields else default

        def at(key: bytes) -> tuple[int, int] | None:
            return (fields[key][1], fields[key][2]) if key in fields else None

        owner = fields.get(b"owner")
        out[int(e.key)] = Artifact(
            int(e.key), start, e.end, text(b"name", "?"), text(b"type"),
            int(owner[0]) if owner and owner[0].isdigit() else None,
            at(b"owner") if owner and owner[0].isdigit() else None,
            text(b"durability"), at(b"durability"), text(b"max_durability"), at(b"max_durability"),
            text(b"template"))
    return out


def next_id(ids) -> int:
    """The id a new artifact takes: the slot after the highest in use, at generation 0 (F14, F17)."""
    return max((i & SLOT_MASK for i in ids), default=-1) + 1


_TEMPLATE_HEAD = re.compile(r"(?m)^([\w.\-]+)\s*=\s*\{")
_NO_REPAIR = re.compile(r"\bcan_repair\s*=\s*\{\s*always\s*=\s*no\s*\}")
TEMPLATES_DIR = ("common", "artifacts", "templates")


@lru_cache(maxsize=4)
def _repair_forbidden(templates_dir: str) -> dict[str, str]:
    out: dict[str, str] = {}
    folder = Path(templates_dir)
    for path in sorted(folder.glob("*.txt")) if folder.is_dir() else []:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        text = re.sub(r"#[^\n]*", "", text)                     # comments go; line numbers stay
        heads = [(m.start(), m.group(1)) for m in _TEMPLATE_HEAD.finditer(text)]
        for i, (pos, key) in enumerate(heads):
            body = text[pos:heads[i + 1][0] if i + 1 < len(heads) else len(text)]
            if _NO_REPAIR.search(body):
                out[key] = f"{'/'.join(TEMPLATES_DIR)}/{path.name}:{text.count(chr(10), 0, pos) + 1}"
    return out


def repair_forbidden(game_dir) -> dict[str, str]:
    """The artifact templates the game will not repair (``can_repair = { always = no }``: two severed heads and the
    Holy Myron ampulla in 1.20 and 1.21), each with the file and line that says so. Read from the game's
    ``common/artifacts/templates``; empty when that folder is not there."""
    return dict(_repair_forbidden(str(Path(game_dir).joinpath(*TEMPLATES_DIR))))


def inventory_list(g: bytes, open_: int, close: int) -> tuple[int, int] | None:
    """Where the ids of a character's inventory list are (the text between ``artifacts={`` and ``}``), given the
    character entry's braces; None when the character has no inventory block."""
    inv = _INVENTORY.search(g, open_, close)
    if not inv:
        return None
    lst = _LIST.search(g, inv.end(), close)
    return (lst.start(1), lst.end(1)) if lst else None


def held_by(g: bytes, open_: int, close: int) -> list[int]:
    """The ids in a character's inventory list, in the save's order."""
    span = inventory_list(g, open_, close)
    return [int(x) for x in g[span[0]:span[1]].split() if x.isdigit()] if span else []


def copy_entry(g: bytes, art: Artifact, new: int, owner: int) -> bytes:
    """The artifact's entry under a new id and owner, otherwise byte for byte."""
    body = g[art.start:art.end]
    if art.owner_at:                    # the entry's own owner (later in the body than the id, so first)
        a, b = art.owner_at[0] - art.start, art.owner_at[1] - art.start
        body = body[:a] + str(owner).encode() + body[b:]
    head = _HEAD.match(body)
    return body[:head.start(1)] + str(new).encode() + body[head.end(1):]
