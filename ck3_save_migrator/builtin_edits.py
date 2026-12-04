"""The code of the built-in edits (the shipped ``edits`` pack names these functions in its ``script =`` fields).

An edit's function plans and never writes: ``plan(ctx, params) -> (changes, what)``. ``ctx`` is the door's
:class:`~ck3_save_migrator.edit.EditContext` (the gamestate, the save's date and version, the character index).
``params`` holds the edit's values as the door resolved them (a ``character`` is the character's id, a ``number``
an int). ``changes`` is a list of :class:`~ck3_save_migrator.edit.Change`; an empty list means there is nothing to
do, and ``what`` says why. ``what`` is otherwise one line naming what the edit touches.

Design: 2026-11-06__21-37-30__dev-workflow-process__save-edits-front-door.md (addendum 2026-11-09 02:51, U7, U9).
"""

from __future__ import annotations

import re

from .edit import Change, EditError
from .savefile import meta_block_end

# --------------------------------------------------------------------------- set-sex
SEXES = {"male": False, "m": False, "female": True, "f": True}
_FEMALE_LINE = re.compile(rb"(?m)^\tfemale=yes\r?\n")
_AFTER = (re.compile(rb"(?m)^\tbirth=[^\n]*\n"), re.compile(rb"(?m)^\tfirst_name=[^\n]*\n"))


def set_sex(ctx, params: dict):
    """A character's sex is one line of their entry: ``female=yes`` present or absent, at depth 1, where the game
    writes it (after ``birth``). Nothing else of theirs changes; the game recomputes heirs by itself (finding F13)."""
    sex = str(params["sex"]).strip().lower()
    if sex not in SEXES:
        raise EditError(f"set-sex: the sex is male or female, not {params['sex']!r}")
    female = SEXES[sex]
    gamestate, ix = ctx.gamestate, ctx.characters
    c = ix.character(int(params["who"]))
    if c is None:
        raise EditError(f"set-sex: no living character has the id {params['who']}")
    if c.female == female:
        return [], f"{c.id} {c.first_name} is already {'female' if female else 'male'}"
    what = " ".join(ix.describe(c).split())
    body = gamestate[c.open:c.close]
    if not female:
        m = _FEMALE_LINE.search(body)
        return [Change(c.open + m.start(), m.group(0), b"")], what
    m = next((m for m in (rx.search(body) for rx in _AFTER) if m), None)
    at = c.open + (m.end() if m else body.index(b"\n") + 1)
    newline = b"\r\n" if gamestate[at - 2:at] == b"\r\n" else b"\n"
    return [Change(at, b"", b"\tfemale=yes" + newline)], what


# --------------------------------------------------------------------------- ironman-off
_IRONMAN_YES = re.compile(rb"(?m)^\tironman=(yes)\r?$")     # depth 1 of its block
_IRONMAN_MANAGER = re.compile(rb"(?m)^ironman_manager=\{\r?$")
_TOP_CLOSE = re.compile(rb"(?m)^\}")


def ironman_off(ctx, params: dict):
    """``ironman=yes`` to ``no`` in the two places a text save keeps it: the ``meta_data`` block (whose plaintext
    copy before the zip is re-derived on write, so it follows) and the top-level ``ironman_manager`` block."""
    gamestate = ctx.gamestate
    changes, where = [], []
    meta_end = meta_block_end(gamestate)
    m = _IRONMAN_YES.search(gamestate, 0, meta_end)
    if m:
        changes.append(Change(m.start(1), b"yes", b"no"))
        where.append("meta_data")
    mm = _IRONMAN_MANAGER.search(gamestate, meta_end)
    if mm:
        close = _TOP_CLOSE.search(gamestate, mm.end())
        m2 = _IRONMAN_YES.search(gamestate, mm.end(), close.start() if close else len(gamestate))
        if m2:
            changes.append(Change(m2.start(1), b"yes", b"no"))
            where.append("ironman_manager")
    what = "ironman=yes -> no in " + " and ".join(where) if where else "ironman is already off"
    return changes, what


# --------------------------------------------------------------------------- queued events
def _event(ctx, number: int, name: str):
    """The queued event a player named by its number, or the refusal that says how to find one."""
    events = ctx.events
    if not 1 <= number <= len(events):
        raise EditError(f"{name}: this save has {len(events)} queued events, numbered from 1; "
                        "`ck3update edit <save> events <character>` lists a character's with their numbers")
    return events[number - 1]


def _about(ctx, e) -> str:
    """One line naming an event: its number, date, name, and whose it is."""
    who = ""
    if e.root_type == "char" and e.root is not None:
        who = f" for {e.root} {ctx.characters.first_names.get(e.root, '?')}"
    return f"#{e.number} {e.label} on {e.date or '?'}{who}"


def events_view(ctx, params: dict) -> list[str]:
    """The queued events about one character, soonest first, each with the number the other event edits take."""
    from .events import events_of
    who = int(params["who"])
    c = ctx.characters.character(who)
    found = events_of(ctx.gamestate, who)
    head = " ".join(ctx.characters.describe(c).split()) if c else str(who)
    if not found:
        return [head, "  no queued events"]
    return [head] + ["  " + e.line(role) for e, role in found] + \
           [f"  {len(found)} of the save's {len(ctx.events)} queued events"]


def event_show(ctx, params: dict) -> list[str]:
    """One queued event as the save holds it."""
    e = _event(ctx, int(params["number"]), "event-show")
    text = ctx.gamestate[e.start:e.end].decode("utf-8", "replace").expandtabs(4)
    return [_about(ctx, e)] + ["  " + ln for ln in text.splitlines()]


def event_remove(ctx, params: dict):
    """Take one queued event out of the save: its whole block, and the blank line the game leaves after it."""
    e = _event(ctx, int(params["number"]), "event-remove")
    g, end = ctx.gamestate, e.end
    for blank in (b"\r\n", b"\n"):
        if g[end:end + len(blank)] == blank:
            end += len(blank)
            break
    return [Change(e.start, g[e.start:end], b"")], "remove " + _about(ctx, e)


def event_reroll(ctx, params: dict):
    """Give one queued event a new seed, so it rolls again when it fires (finding F16). The new seed is derived
    from the old one: the same reroll of the same save gives the same seed, and a second reroll another."""
    from .events import new_seed
    e = _event(ctx, int(params["number"]), "event-reroll")
    if e.seed is None:
        return [], f"{_about(ctx, e)} has no seed"
    a, b = e.seed_at
    seed = new_seed(e.seed)
    return [Change(a, ctx.gamestate[a:b], str(seed).encode())], f"{_about(ctx, e)}: seed {e.seed} -> {seed}"


def event_schedule(ctx, params: dict):
    """Queue an event for a living character on a date: one new block, placed before the first queued event with
    a later date. The event must be one the game defines (its own events, or those of the Workshop mods the save
    lists); the date may not be before the save's own."""
    from .events import EVENT_NAME, date_key, event_block, event_defined, scheduled_seed
    from .lint import workshop_mod_dirs
    who, name, date = int(params["who"]), str(params["event"]).strip(), str(params["date"]).strip()
    c = ctx.characters.character(who)
    if c is None:
        raise EditError(f"event-schedule: no living character has the id {who}")
    if not EVENT_NAME.fullmatch(name):
        raise EditError(f"event-schedule: an event is named namespace.number, such as child_personality.4000; "
                        f"not {name!r}")
    d = date_key(date)
    if not re.fullmatch(r"\d+\.\d+\.\d+", date) or not (1 <= d[1] <= 12 and 1 <= d[2] <= 31):
        raise EditError(f"event-schedule: the date is year.month.day, such as 987.11.5; not {date!r}")
    if ctx.date and d < ctx.date:
        raise EditError(f"event-schedule: {date} is before the save's date, {'.'.join(map(str, ctx.date))}")
    if not ctx.dangerous:
        if ctx.game_dir is None:
            raise EditError("event-schedule: the game folder was not found, so the event cannot be checked "
                            "(set CK3_GAME_DIR, or pass --dangerous to schedule it unchecked)")
        if event_defined(name, ctx.game_dir, workshop_mod_dirs(ctx.save.meta, ctx.game_dir)) is None:
            raise EditError(f"event-schedule: no event {name} in the game's events or in the Workshop mods the "
                            "save lists (--dangerous schedules it anyway, for an event of a mod kept elsewhere)")
    events, g = ctx.events, ctx.gamestate
    if not events:
        raise EditError("event-schedule: this save has no queued events to place a new one among")
    newline = b"\r\n" if b"\r\n" in g[events[0].start:events[0].end] else b"\n"
    block = event_block(name, who, scheduled_seed(ctx.seed, who, name, d), ".".join(map(str, d)), newline)
    gap = g[events[0].end:events[1].start] if len(events) > 1 else b""       # what the save puts between two blocks
    later = next((e for e in events if date_key(e.date) > d), None)
    change = Change(later.start, b"", block + gap) if later else Change(events[-1].end, b"", gap + block)
    what = f"queue {name} on {'.'.join(map(str, d))} for " + " ".join(ctx.characters.describe(c).split())
    return [change], what


# --------------------------------------------------------------------------- artifacts
def artifacts_view(ctx, params: dict) -> list[str]:
    """The artifacts a character holds: id, type and name, in the order of their inventory."""
    from .artifacts import artifacts, held_by
    who = int(params["who"])
    c = ctx.characters.character(who)
    if c is None:
        raise EditError(f"artifacts: no living character has the id {who}")
    known = artifacts(ctx.gamestate)
    held = held_by(ctx.gamestate, c.open, c.close)
    head = " ".join(ctx.characters.describe(c).split())
    if not held:
        return [head, "  holds no artifacts"]
    rows = []
    for i in held:
        a = known.get(i)
        rows.append(f"  {i:<10} {(a.type if a else '') or '-':<22} "
                    f"{a.name if a else '(not in the artifacts database)'}")
    return [head] + rows + [f"  {len(held)} artifacts, of the save's {len(known)}"]


def give_artifact(ctx, params: dict):
    """Give a character a copy of an artifact the save already holds: the entry copied under the next free id with
    the character as its owner, and that id added to the character's inventory (finding F17). The original and its
    owner are untouched."""
    from .artifacts import artifacts, copy_entry, inventory_list, next_id
    who, source = int(params["who"]), int(params["artifact"])
    c = ctx.characters.character(who)
    if c is None:
        raise EditError(f"give-artifact: no living character has the id {who}")
    g = ctx.gamestate
    known = artifacts(g)
    art = known.get(source)
    if art is None:
        raise EditError(f"give-artifact: the save has no artifact {source}; `ck3update edit <save> artifacts "
                        "<character>` lists a character's with their ids")
    span = inventory_list(g, c.open, c.close)
    if span is None:
        raise EditError(f"give-artifact: {c.id} {c.first_name} has no inventory in this save (they have never "
                        "held an artifact), and the tool cannot make one yet")
    new = next_id(known)
    newline = b"\r\n" if b"\r\n" in g[art.start:art.end] else b"\n"
    entry = Change(art.end, b"", newline + copy_entry(g, art, new, who))
    listed = Change(span[1], b"", str(new).encode() + b" ")
    what = (f'a copy of {source} "{art.name}"{f" ({art.type})" if art.type else ""} as {new} for '
            + " ".join(ctx.characters.describe(c).split()))
    return [entry, listed], what


# --------------------------------------------------------------------------- repair-artifacts
# An artifact's record holds durability=<n> and its own max_durability=<n> (every artifact of the saves read carries
# both); full is that stored maximum, not the rarity's default. The repair writes the maximum's digits over the
# durability's, and nothing else of the record. Design: 2026-11-29__19-26-17__dev-workflow-process__the-repair-
# artifacts-edit.md (section 3; the investigation 2026-11-29__19-22-54).
def _amount(text: str):
    from decimal import Decimal, InvalidOperation
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def repair_artifacts(ctx, params: dict):
    """Restore the durability of every artifact a scope's holders hold to that artifact's own maximum. An artifact
    already at or above its maximum is left alone; nothing is ever written above the maximum. An artifact whose
    template the game will not repair is skipped and counted, unless ``--dangerous``."""
    from .artifacts import artifacts, repair_forbidden
    from .holder_scope import ScopeError, resolve
    g = ctx.gamestate
    try:
        scope = resolve(g, ctx.characters, str(params["scope"]))
    except ScopeError as exc:
        raise EditError(f"repair-artifacts: {exc}") from None
    arts = sorted((a for a in artifacts(g).values() if scope.holds(a.owner)), key=lambda a: a.start)
    worn, full, unread = [], 0, 0
    for a in arts:
        now, top = _amount(a.durability), _amount(a.max_durability)
        if now is None or top is None or a.durability_at is None or a.max_at is None:
            unread += 1
        elif now < top:
            worn.append((a, now, top))
        else:
            full += 1
    templated = [x for x in worn if x[0].template]
    forbidden: dict[str, str] = {}
    unchecked = False
    if templated:
        if ctx.game_dir is not None:
            forbidden = repair_forbidden(ctx.game_dir)
        elif not ctx.dangerous:
            raise EditError("repair-artifacts: the game folder was not found, so the artifacts' templates cannot be "
                            "checked for ones the game will not repair (set CK3_GAME_DIR, or pass --dangerous to "
                            "repair them unchecked)")
        else:
            unchecked = True
    changes, skipped, forced, restored = [], 0, 0, 0
    gained = 0
    for a, now, top in worn:
        if a.template in forbidden:
            if not ctx.dangerous:
                skipped += 1
                continue
            forced += 1
        s, e = a.durability_at
        changes.append(Change(s, g[s:e], a.max_durability.encode()))
        restored += 1
        gained += top - now
    # one meaning across scopes (the director, 2026-12-04): who is in the scope, and of them who holds an artifact.
    # `all` used to print the holders alone, which made it look smaller than `realm`.
    holding = len({a.owner for a in arts if a.owner is not None})
    if scope.holders is None:
        people = f"everyone in the save, of whom {holding:,} hold{'s' if holding == 1 else ''} an artifact"
    elif len(scope.holders) == holding:
        people = f"{holding:,} holder{'' if holding == 1 else 's'} in scope"
    else:
        people = (f"{len(scope.holders):,} {'person' if len(scope.holders) == 1 else 'people'} in scope, of whom "
                  f"{holding:,} hold{'s' if holding == 1 else ''} an artifact")
    parts = [people, f"{len(arts):,} artifacts",
             f"{restored:,} restored to full (+{f'{gained.normalize():,f}' if restored else '0'} durability)",
             f"{full:,} already full", f"{skipped:,} skipped (the game will not repair their template)"]
    if forced:
        parts.append(f"{forced:,} whose template the game will not repair restored anyway (--dangerous)")
    if unchecked:
        parts.append("templates not checked: no game folder (--dangerous)")
    if unread:
        parts.append(f"{unread:,} with no durability or maximum to read, left alone")
    return changes, f"{scope.label}: " + "; ".join(parts)


# --------------------------------------------------------------------------- acknowledge-child
# The state the game itself writes for "the husband's son in law, another man's in blood" (1,351 characters in the
# founding campaign): the legal father lists the child, the child's own `real_father=` names the real one, and the
# child carries no bastard-family trait. Design: 2026-11-15__04-13-46__dev-workflow-process__acknowledge-child-*.md
BASTARD_TRAITS = ("bastard", "wild_oat", "legitimized_bastard", "disputed_heritage")   # remove_all_bastard_traits
PARENTAGE_SECRETS = ("secret_unmarried_illegitimate_child", "secret_disputed_heritage")
PASTS = ("honest", "clean")
_FAMILY = re.compile(rb"(?m)^\tfamily_data=\{\r?\n")
_FAMILY_END = re.compile(rb"(?m)^\t\}")
_CHILDREN = re.compile(rb"(?m)^\t\tchild=\{([^}\n]*)\}")          # these lists sit on one line in a save
_SPOUSES = re.compile(rb"(?m)^\t\t(?:primary_spouse|spouse)=(\d+)|^\t\tformer_spouses=\{([^}\n]*)\}")
_TRAITS = re.compile(rb"(?m)^\ttraits=\{([^}\n]*)\}")
_BIRTH = re.compile(rb"(?m)^\tbirth=([\d.]+)")
_ID_LIST = re.compile(rb"(?m)^\t+(?:secrets|targeting_secrets)=\{([^}\n]*)\}")


def _entry_of(ix, cid: int):
    return ix.living.get(cid) or ix.dead.get(cid)


def _family(g: bytes, e):
    """The span of a character's family_data block body, or None."""
    m = _FAMILY.search(g, e.open, e.close)
    if not m:
        return None
    end = _FAMILY_END.search(g, m.end(), e.close)
    return (m.end(), end.start()) if end else None


def _list_text(ids) -> bytes:
    return b"{ " + b" ".join(str(i).encode() for i in ids) + b" }" if ids else b"{ }"


def _birth_key(g: bytes, e) -> tuple:
    m = _BIRTH.search(g, e.open, e.close) if e else None
    return tuple(int(x) for x in m.group(1).split(b".")) if m else (99999,)


def _parentage_secrets(g: bytes, child: int) -> list:
    """(id, entry, type) of each parentage secret whose target is the child."""
    from . import gamestate as gs
    try:
        db = gs.locate(g, "secrets/secrets")
    except gs.GamestateError:
        return []
    out = []
    target = re.compile(rb"target=\{\s*type=char\s*identity=" + str(child).encode() + rb"\s")
    for e in gs.iter_entries(g, *db.body):
        body = g[e.open:e.close]
        t = re.search(rb'(?m)^\t+type="(secret_[a-z_]+)"', body)
        if t and t.group(1).decode() in PARENTAGE_SECRETS and target.search(body):
            out.append((e.key.decode(), e, t.group(1).decode(), e.open + t.start(1), e.open + t.end(1)))
    return out


def _remove_secret(g: bytes, sid: str, entry) -> list:
    """The changes that take one secret out of the save: its entry, the knowledge records of who knows it, and its
    id in every character's `secrets={ }` or `targeting_secrets={ }` list. Any other mention of the id is refused,
    since removing the entry would leave it pointing at nothing."""
    from . import gamestate as gs
    s, e = gs.removal_span(g, entry.start, entry.end)
    changes, covered = [Change(s, g[s:e], b"")], [(entry.start, entry.end)]
    try:
        known = gs.locate(g, "secrets/known_secrets")
        rx = re.compile(rb"(?m)^\t+secret=" + sid.encode() + rb"\r?$")
        for c in gs.iter_children(g, known.open + 1, known.close):
            if c.block is not None and rx.search(g, c.block.open, c.block.close):
                a, b = gs.removal_span(g, c.start, c.block.end)
                changes.append(Change(a, g[a:b], b""))
                covered.append((c.start, c.block.end))
    except gs.GamestateError:
        pass
    for m in re.finditer(rb"(?<![\w.])" + sid.encode() + rb"(?![\w.])", g):
        p = m.start()
        if any(a <= p < b for a, b in covered):
            continue
        line_start = g.rfind(b"\n", 0, p) + 1
        lm = _ID_LIST.match(g, line_start)
        if not lm or not (lm.start(1) <= p < lm.end(1)):
            context = g[line_start:g.find(b"\n", p)].decode("utf-8", "replace").strip()[:80]
            raise EditError(f"acknowledge-child: the secret {sid} is also named in a place the tool does not know "
                            f"({context!r}), so it cannot be removed safely; use honest instead")
        ids = [x for x in g[lm.start(1):lm.end(1)].split() if x != sid.encode()]
        if ids:
            changes.append(Change(lm.start(1), g[lm.start(1):lm.end(1)], b" " + b" ".join(ids) + b" "))
        else:
            a, b = gs.removal_span(g, lm.start(), lm.end())
            changes.append(Change(a, g[a:b], b""))
    return changes


def acknowledge_child(ctx, params: dict):
    """A man takes a child of his wife (or former wife) as his own in law: the child joins his `child={ }` list in
    birth order and loses every bastard-family trait; `real_father` is kept. The parentage secret becomes the game's
    "disputed heritage" secret (`honest`), or is removed with every mention of it (`clean`)."""
    from .translate import traits_lookup
    past = str(params["past"]).strip().lower()
    if past not in PASTS:
        raise EditError(f"acknowledge-child: the past is honest (the truth stays a secret that can be found out) "
                        f"or clean (no secret is left), not {params['past']!r}")
    g, ix = ctx.gamestate, ctx.characters
    child, father = ix.character(int(params["child"])), ix.character(int(params["father"]))
    if child is None:
        raise EditError(f"acknowledge-child: no living character has the id {params['child']}")
    if father is None:
        raise EditError(f"acknowledge-child: no living character has the id {params['father']}")
    if father.female:
        raise EditError(f"acknowledge-child: {father.id} {father.first_name} is a woman; a save records a child's "
                        "real mother only, so only a legal father can be set")
    if father.id == child.id:
        raise EditError("acknowledge-child: a character cannot be their own father")
    if child.father is not None and child.father != father.id:
        raise EditError(f"acknowledge-child: {child.id} {child.first_name} already has a legal father, "
                        f"{child.father} {ix.first_names.get(child.father, '?')}; this edit does not move a child "
                        "from one father to another")
    if child.mother is None:
        raise EditError(f"acknowledge-child: no mother of {child.id} {child.first_name} is recorded, so there is "
                        "no wife whose child this could be")
    me = _entry_of(ix, child.mother)
    fam = _family(g, me) if me else None
    spouses = set()
    if fam:
        for m in _SPOUSES.finditer(g, fam[0], fam[1]):
            spouses |= {int(m.group(1))} if m.group(1) else {int(x) for x in m.group(2).split()}
    note = ""
    if father.id not in spouses:
        if not ctx.dangerous:
            raise EditError(f"acknowledge-child: {father.id} {father.first_name} is not a husband or former husband "
                            f"of the child's mother, {child.mother} {ix.first_names.get(child.mother, '?')}; "
                            "--dangerous allows it")
        note = "; not the mother's husband (--dangerous)"
    changes, parts = [], []
    if child.father is None:
        fe = _entry_of(ix, father.id)
        ffam = _family(g, fe)
        if ffam is None:
            raise EditError(f"acknowledge-child: {father.id} {father.first_name} has no family block in this save, "
                            "and the tool does not make one yet")
        cm = _CHILDREN.search(g, ffam[0], ffam[1])
        if cm:
            kids = [int(x) for x in cm.group(1).split()]
            mine = _birth_key(g, _entry_of(ix, child.id))
            at = sum(1 for k in kids if _birth_key(g, _entry_of(ix, k)) <= mine)
            new = kids[:at] + [child.id] + kids[at:]
            span = (cm.start(1) - 1, cm.end(1) + 1)          # the braces and what is between them
            changes.append(Change(span[0], g[span[0]:span[1]], _list_text(new)))
        else:
            nl = b"\r\n" if g[ffam[1] - 2:ffam[1]] == b"\r\n" else b"\n"
            changes.append(Change(ffam[1], b"", b"\t\tchild=" + _list_text([child.id]) + nl))
        parts.append(f"{father.id} {father.first_name} lists him as a child")
    names = traits_lookup(g)
    drop = {str(i).encode() for i, n in enumerate(names) if n in BASTARD_TRAITS}
    ce = _entry_of(ix, child.id)
    tm = _TRAITS.search(g, ce.open, ce.close)
    if tm:
        have = tm.group(1).split()
        gone = [names[int(x)] for x in have if x in drop]
        if gone:
            keep = [x for x in have if x not in drop]
            changes.append(Change(tm.start(1) - 1, g[tm.start(1) - 1:tm.end(1) + 1],
                                  b"{ " + b" ".join(keep) + b" }" if keep else b"{ }"))
            parts.append("traits removed: " + ", ".join(gone))
    for sid, entry, kind, a, b in _parentage_secrets(g, child.id):
        if past == "clean":
            changes += _remove_secret(g, sid, entry)
            parts.append(f"secret {sid} ({kind}) removed")
        elif kind != "secret_disputed_heritage":
            changes.append(Change(a, g[a:b], b"secret_disputed_heritage"))
            parts.append(f"secret {sid} becomes secret_disputed_heritage")
    real = re.search(rb"(?m)^\t\treal_father=(\d+)", g[ce.open:ce.close])
    who = " ".join(ix.describe(child).split())
    if not changes:
        return [], f"{child.id} {child.first_name} is already {father.first_name}'s child in law, with nothing to " \
                   "remove"
    keep_real = f"real father {int(real.group(1))} {ix.first_names.get(int(real.group(1)), '?')} kept" if real \
        else "no real father recorded"
    return changes, f"{who}: " + "; ".join(parts + [keep_real]) + note


# --------------------------------------------------------------------------- set-eminent-holy-sites
# The game's own rule (common/decisions/50_holy_site_decisions.txt:33-38, elevate_holy_site_decision): a site must
# already be one of the faith's holy sites, and a faith has 1 to 3 eminent ones (defines FAITH_EMINENT_HOLY_SITES_MIN /
# _MAX_DEFAULT, 00_defines.txt:920-927). In a save, holy_sites={} lists every site and eminent_holy_sites={} the subset
# (all 104 faiths of the founding campaign). Design: 2026-11-16__15-00-12__dev-workflow-process__three-faith-edits-...
EMINENT_MIN, EMINENT_MAX = 1, 3
_RULE_HOLY = "game/common/decisions/50_holy_site_decisions.txt:33-38"


def _faith_entry(g: bytes, faith_id: str):
    from . import gamestate as gs
    db = gs.locate(g, "faiths/database")
    return next(e for e in gs.iter_entries(g, db.open + 1, db.close) if e.key == faith_id.encode())


def set_eminent_holy_sites(ctx, params: dict):
    """A faith's eminent holy sites: 1 to 3 of its own holy sites, as the head of faith may choose in play. Only the
    faith's ``eminent_holy_sites={}`` changes; the sites' own faith lists do not record eminence."""
    from . import faith_lookup as FL
    from .names import book, parse_list
    g, bk = ctx.gamestate, book(ctx.game_dir)
    try:
        faith = FL.find_faith(g, str(params["faith"]), book=bk)
        table = FL.holy_sites(g)
        # "Bodh Gaya, Jerusalem, Iona" or "jerusalem rome iona"; a name two sites share is settled by the faith's own
        want = [it.value for it in parse_list(str(params["sites"]), resolve=lambda s: FL.find_holy_site(
            g, s, table, book=bk, prefer=faith.holy_sites))]
    except LookupError as e:
        raise EditError(f"set-eminent-holy-sites: {e}") from None
    label = lambda ids: ", ".join(f"{FL.holy_site_name(table.get(i, '?'), bk)} ({i})" for i in ids) or "none"
    problems = []
    if len(set(want)) != len(want):
        problems.append("a site is named twice")
    stray = [i for i in want if i not in faith.holy_sites]
    if stray:
        problems.append(f"{label(stray)} {'is' if len(stray) == 1 else 'are'} not among the faith's holy sites "
                        f"({label(faith.holy_sites)}); the game makes only a faith's own holy site eminent ({_RULE_HOLY})")
    if not EMINENT_MIN <= len(set(want)) <= EMINENT_MAX:
        problems.append(f"a faith has {EMINENT_MIN} to {EMINENT_MAX} eminent holy sites, not {len(set(want))} "
                        "(game/common/defines/00_defines.txt:920-927)")
    if problems and not ctx.dangerous:
        raise EditError("set-eminent-holy-sites: " + "; ".join(problems) + " (--dangerous writes it anyway)")
    name = faith.name or faith.tag or faith.id
    if want == faith.eminent:
        return [], f"faith {faith.id} {name}: eminent holy sites are already {label(want)}"
    e = _faith_entry(g, faith.id)
    body = g[e.open:e.close]
    new = b"eminent_holy_sites={ " + b" ".join(i.encode() for i in want) + b" }"
    m = re.search(rb"(?m)^\t+(eminent_holy_sites=\{[^}\n]*\})", body)
    if m:
        change = Change(e.open + m.start(1), m.group(1), new)
    else:                                   # after holy_sites, where the game writes it
        h = re.search(rb"(?m)^(\t+)holy_sites=\{[^}\n]*\}(\r?\n)", body)
        if h is None:
            raise EditError(f"set-eminent-holy-sites: faith {faith.id} has no holy_sites line to place it after")
        change = Change(e.open + h.end(), b"", h.group(1) + new + h.group(2))
    forced = f" (forced: {'; '.join(problems)})" if problems else ""
    return [change], f"faith {faith.id} {name}: eminent holy sites {label(faith.eminent)} -> {label(want)}{forced}"


# --------------------------------------------------------------------------- set-faith
# A character's faith is one depth-1 line of their entry, rite=<rite id> (every living and dead character of the v16
# golden has exactly one, 44,553 + 38,925, measured 2026-11-16); the rite names its faith, the faith its religion.
# Design: 2026-11-16__15-00-12__dev-workflow-process__three-faith-edits-eminent-sites-doctrines-set-faith.md
_RITE_LINE = re.compile(rb"(?m)^\trite=(\d+)\r?$")


def _rite_label(r, faiths: dict, bk=None) -> str:
    """A rite as a player knows it: the name the game shows (Shafi'i) with a game folder, else its type (shafii); a
    custom faith's own rite (source=fallback, rite 152 of Way of Scarcity in v16) has no name, type or tag, and is
    known by its faith."""
    from .faith_lookup import rite_name
    own = rite_name(r, bk)
    if own:
        return f"{own} ({r.id})"
    f = faiths.get(r.faith)
    return f"{(f.name or f.tag) if f else 'faith ' + str(r.faith)}'s own rite ({r.id})"


def _faith_label(faiths: dict, fid) -> str:
    f = faiths.get(fid)
    return f"{(f.name or f.tag) if f else '?'} ({fid})"


def set_faith(ctx, params: dict):
    """A character's rite, as a conversion in play would set it: the target is a rite (by number, key or name) or a
    faith, which means its main rite. Only the character's ``rite=`` line changes; titles, holy orders and faith heads
    stay as they are. A dead character is changed only under ``--dangerous``."""
    from . import faith_lookup as FL
    from .characters import CharacterError, resolve_character
    g, ix = ctx.gamestate, ctx.characters
    who = " ".join(str(params["who"]).split())
    dead = False
    try:
        c = resolve_character(g, who, ix)
        cid, entry, first = c.id, ix.living[c.id], ix.shown(c.first_name)
    except CharacterError as exc:
        if not (who.isdigit() and int(who) in ix.dead):
            raise EditError(f"set-faith: {exc}") from None
        cid, entry, dead = int(who), ix.dead[int(who)], True
        first = ix.shown(ix.first_names.get(cid, "")) or "?"
        if not ctx.dangerous:
            raise EditError(f"set-faith: {cid} {first} is dead; the game converts only the living "
                            "(--dangerous changes the dead character's record anyway)")
    rites, faiths, bk = FL.rites(g), FL.faiths(g), ix.book
    target = str(params["target"]).strip()
    try:
        rite = FL.find_rite(g, target, rites, book=bk)
        how = ""
    except LookupError as rite_err:
        try:
            faith = FL.find_faith(g, target, faiths, book=bk)
        except LookupError as faith_err:
            raise EditError(f"set-faith: {target!r} is neither a rite nor a faith ({rite_err}; {faith_err})") from None
        if faith.main_rite not in rites:
            raise EditError(f"set-faith: faith {faith.id} {faith.name or faith.tag} names no main rite in this save")
        rite, how = rites[faith.main_rite], f", the main rite of {_faith_label(faiths, faith.id)}"
    body = g[entry.open:entry.close]
    m = _RITE_LINE.search(body)
    if m is None:
        raise EditError(f"set-faith: {cid} {first} has no rite= line to change")
    old = rites.get(m.group(1).decode())
    old_text = _rite_label(old, faiths, bk) if old else m.group(1).decode()
    if m.group(1).decode() == rite.id:
        return [], f"{cid} {first} already follows {_rite_label(rite, faiths, bk)}"
    notes = []
    if old is None or old.faith != rite.faith:
        notes.append(f"faith {_faith_label(faiths, old.faith if old else None)} -> {_faith_label(faiths, rite.faith)}: "
                     "under a same-faith succession law this can change who inherits from them and whom they inherit")
    notes.append("titles, holy orders and faith heads are unchanged")
    if dead:
        notes.append("dead: forced")
    what = f"{cid} {first}: rite {old_text} -> {_rite_label(rite, faiths, bk)}{how}; " + "; ".join(notes)
    return [Change(entry.open + m.start(1), m.group(1), rite.id.encode())], what


# --------------------------------------------------------------------------- set-doctrines
# A 1.20 faith keeps its tenets and doctrines twice, as `tenet=` / `doctrine=` lines of the faith entry (3 tabs) and
# of its main rite's data={} (4 tabs); Way of Scarcity's 24 lines are the same set in both (measured on v16). The rules
# come from the game's files (faith_rules.py). Design: 2026-11-16__15-00-12__dev-workflow-process__three-faith-edits-...


def _faith_lines(g: bytes, start: int, end: int, tabs: int) -> list:
    """(start, end, kind, key, newline) of each tenet=/doctrine= line at exactly `tabs` tabs in g[start:end]."""
    rx = re.compile(rb"(?m)^" + b"\t" * tabs + rb"(tenet|doctrine)=(\S+)(\r?\n)")
    return [(m.start(), m.end(), m.group(1).decode(), m.group(2).decode(), m.group(3)) for m in rx.finditer(g, start, end)]


def _religion_tag(g: bytes, religion_id: str | None) -> str | None:
    from . import gamestate as gs
    try:
        db = gs.locate(g, "religion/religions")
    except gs.GamestateError:
        return None
    for e in gs.iter_entries(g, db.open + 1, db.close):
        if e.key == str(religion_id).encode():
            m = re.search(rb'(?m)\btag="?([\w]+)"?', g[e.open:e.close])
            return m.group(1).decode() if m else None
    return None


def _rewrite(g: bytes, lines: list, replaced: dict, removed: set, adds: list, indent: bytes) -> list:
    """The Changes that make one location's lines say the new set: a replaced key rewritten in place, a removed key's
    line dropped, and each key still to add written after the last line of its kind (or the last line)."""
    keys_here = {k for *_, k, _ in lines}
    new = {i: g[s:e] for i, (s, e, *_r) in enumerate(lines)}
    todo = [k for k in adds if k not in keys_here]
    for i, (s, e, kind, key, nl) in enumerate(lines):
        if key in replaced:
            to = replaced[key]
            new[i] = b"" if to in keys_here else indent + (b"tenet=" if to.startswith("tenet_") else b"doctrine=") \
                + to.encode() + nl
            todo = [k for k in todo if k != to]
        elif key in removed:
            new[i] = b""
    for k in [v for old, v in replaced.items() if old not in keys_here and v not in keys_here]:
        if k not in todo:
            todo.append(k)
    if todo and lines:
        for k in todo:
            kind = "tenet" if k.startswith("tenet_") else "doctrine"
            same = [i for i, ln in enumerate(lines) if ln[2] == kind]
            at = same[-1] if same else len(lines) - 1
            new[at] = new[at] + indent + f"{kind}={k}".encode() + lines[at][4]
    return [Change(s, g[s:e], new[i]) for i, (s, e, *_r) in enumerate(lines) if new[i] != g[s:e]]


def set_doctrines(ctx, params: dict):
    """A faith's tenets and doctrines, as a reformation in play would set them: `+key` adds (a doctrine replaces its
    group's current one), `-key` removes. The faith's lines and its main rite's data change together. What the game
    refuses is refused, naming its rule; ``--dangerous`` writes it anyway."""
    from . import faith_lookup as FL
    from . import faith_rules
    from . import gamestate as gs
    g = ctx.gamestate
    if ctx.game_dir is None:
        raise EditError("set-doctrines: the game's own files are needed to know its rules; set CK3_GAME_DIR to the "
                        "game's 'game' folder")
    rules = faith_rules.load(str(ctx.game_dir))
    from .names import book, parse_list
    bk = book(ctx.game_dir)
    try:
        faith = FL.find_faith(g, str(params["faith"]), book=bk)
    except LookupError as e:
        raise EditError(f"set-doctrines: {e}") from None
    nm = lambda k: (bk.display(f"{k}_name") if bk else None) or k        # "Christian Syncretism", else the key
    gn = lambda grp: (bk.display(f"{grp}_name") if bk else None) or grp  # "Pilgrimage Attitude", else the key
    adds, removes = [], []
    try:   # "+doctrine_x -tenet_y", "-Jewish Syncretism, +Christian Syncretism", "+Pilgrimage Attitude: Encouraged"
        items = parse_list(str(params["changes"]), modifiers=True)
    except LookupError as e:
        raise EditError(f"set-doctrines: {e}") from None
    for it in items:
        try:
            key = faith_rules.find_belief(rules, it.text, bk)
        except LookupError as e:
            if not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)+", it.text):   # a game key has an underscore; a name
                raise EditError(f"set-doctrines: {e}") from None          # ("Encouraged") keeps its refusal
            key = it.text            # a key the game does not define: refused below as such, or forced
        (removes if it.sign == "-" else adds).append(key)
    if not adds and not removes:
        raise EditError("set-doctrines: name a change: +key adds a tenet or doctrine, -key removes one")
    fe = _faith_entry(g, faith.id)
    flines = _faith_lines(g, fe.open, fe.close, 3)
    rlines, rite_id = [], faith.main_rite
    if rite_id:
        db = gs.locate(g, "rites/database")
        re_ = next((e for e in gs.iter_entries(g, db.open + 1, db.close) if e.key == rite_id.encode()), None)
        rlines = _faith_lines(g, re_.open, re_.close, 4) if re_ else []
    have = [k for *_, k, _ in flines] + [k for *_, k, _ in rlines if k not in {x[3] for x in flines}]
    missing = [k for k in removes if k not in have]
    if missing:
        raise EditError(f"set-doctrines: faith {faith.id} does not have {', '.join(missing)}")
    adds = [k for k in adds if k not in have]
    if not adds and not removes:
        return [], f"faith {faith.id} {faith.name or faith.tag}: already has everything named"
    tag = _religion_tag(g, faith.religion)
    locked = FL.religion_doctrines(g, faith.religion)
    problems, replaced, done = [], {}, []
    is_tenet = lambda k: k in rules.tenets or k.startswith("tenet_")
    for k in adds:
        if k not in rules.doctrines and k not in rules.tenets:
            problems.append(f"{k} is not a doctrine or tenet the game defines")
        if k in rules.doctrines:
            grp = rules.doctrines[k].group
            current = [h for h in have if h in rules.doctrines and rules.doctrines[h].group == grp]
            for c in current:
                replaced[c] = k
            done.append(f"{gn(grp)}: {', '.join(nm(c) for c in current) or 'empty'} -> {nm(k)}")
    gone_tenets = [k for k in removes if is_tenet(k)]
    new_tenets = [k for k in adds if is_tenet(k)]
    for old, new in zip(gone_tenets, new_tenets):
        replaced[old] = new
        done.append(f"tenet {nm(old)} -> {nm(new)}")
    done += [f"tenet {nm(k)} removed" for k in gone_tenets[len(new_tenets):]]
    done += [f"tenet {nm(k)} added" for k in new_tenets[len(gone_tenets):]]
    removed = set(removes) | set(replaced)
    for k in removes:
        if k in rules.doctrines and k not in replaced:
            grp = rules.doctrines[k].group
            done.append(f"{gn(grp)}: {nm(k)} removed")
            if rules.group_must_be_filled(grp):
                first = rules.group_members(grp)[0].key
                problems.append(f"removing {k} leaves {grp} ({rules.group_category.get(grp)}) with no doctrine, which a "
                                f"faith does not choose in play; the game most likely reads it as the group's first, "
                                f"{first} ({rules.doctrines[first].where})")
    for k in sorted(removed & locked):
        where = rules.religion_defaults.get(tag or "", {}).get(k, "game/common/religion/religion_types")
        problems.append(f"{k} is carried by every faith of {tag or faith.religion} and is not a faith's to drop ({where})")
    final_tenets = [h for h in have if is_tenet(h) and h not in removed] + new_tenets
    if gone_tenets or new_tenets:
        if len(final_tenets) != rules.tenets_cap:
            problems.append(f"a faith holds {rules.tenets_cap} tenets, not {len(final_tenets)} ({rules.cap_where})")
        for trig, (members, where) in sorted(rules.unique_sets.items()):
            both = sorted(set(final_tenets) & members)
            if len(both) > 1:
                problems.append(f"a faith may hold only one of {', '.join(both)} ({trig}, {where})")
        for k in new_tenets:
            t = rules.tenets.get(k)
            if t and tag in t.closed_to:
                problems.append(f"{k} cannot be chosen by a faith of {tag} ({t.where})")
    if problems and not ctx.dangerous:
        raise EditError("set-doctrines: " + "; ".join(problems) + " (--dangerous writes it anyway)")
    changes = _rewrite(g, flines, replaced, removed, adds, b"\t\t\t")
    changes += _rewrite(g, rlines, replaced, removed, adds, b"\t\t\t\t")
    rites = FL.rites(g)
    others = sorted((r.id for r in rites.values() if r.faith == faith.id and r.id != rite_id), key=int)
    where = f"faith {faith.id} {faith.name or faith.tag}" + (f" and its main rite {rite_id}" if rlines else "")
    notes = [f"rites {', '.join(others)} keep their own" if others else ""]
    notes.append("the game's other conditions on choosing these in play are not checked")
    if problems:
        notes.append(f"forced: {'; '.join(problems)}")
    return changes, f"{where}: " + "; ".join(done) + "; " + "; ".join(n for n in notes if n)


# --------------------------------------------------------------------------- set-house
# How a save records a house (measured 2026-11-30 on a pair of game-written saves twelve days apart, between which a
# cadet house was founded, and on a fresh 1.21 game): membership is the character's own ``dynasty_house=`` and nothing
# else; a house records its head and its dynasty and never its members, a dynasty neither its houses nor its members.
# But a character's ``culture=`` is written only where it differs from the house head's and is restored from the head
# on load (cultures.py, E10), so a change of house alone would hand the character the new head's culture. The game
# itself wrote the founder's culture (and, in the layout before ``rite=``, his faith) when he left his head's house;
# this edit does the same. In the ``rite=`` layout every character carries a rite of their own, so faith needs
# nothing. Design: 2026-11-30__19-19-28__dev-workflow-process__the-set-house-edit.md, addendum A.
_HOUSE_LINE = re.compile(rb"(?m)^\tdynasty_house=(\d+)\r?$")
_FAITH_LINE = re.compile(rb"(?m)^\tfaith=(\d+)\r?$")
_ANY_RITE = re.compile(rb"(?m)^\trite=\d+\r?$")
_HEAD_OF = re.compile(rb"(?m)^\t*head_of_house=(\d+)")
_SUCCESSION = re.compile(rb"(?m)^\t\tsuccession=\{\s*(\d+)")
# game 1.21.1 marks a character whose house is the mother's: on the one save it wrote, 4,559 of 4,559 whose house is
# the mother's and not the father's carry it, 0 of 42,597 in the father's (measured 2026-12-04)
_FROM_MOTHER = re.compile(rb"(?m)^\thouse_from_mother=yes\r?\n")
_BEFORE_FROM_MOTHER = re.compile(rb"(?m)^\t(?:birth|female|was_playable)=[^\n]*\n")
_KIN = {"mother": ("mother",), "father": ("father",),
        "mother's mother": ("mother", "mother"), "mother's father": ("mother", "father"),
        "father's mother": ("father", "mother"), "father's father": ("father", "father")}
_SOURCES = ('mother, father, "mother\'s mother", "mother\'s father", "father\'s mother", "father\'s father", '
            '"of <character>" or "house <name or id>"')


def _line_start(g: bytes, at: int) -> int:
    return g.rfind(b"\n", 0, at) + 1


def _dynasty_names(g: bytes, ix) -> dict[int, str]:
    from . import translate as T
    out = {}
    for did, e in T.entries(g, "dynasties/dynasties"):
        # a dynasty's key= is its history id ("661"), not a name: only localized_name= or name= names it
        m = re.search(rb'(?m)^\t*(?:localized_name|name)="?([^"\r\n]*)"?', g[e.open:e.close])
        out[int(did)] = ix.shown(m.group(1).decode("utf-8", "replace")) if m else ""
    return out


def _kin(g: bytes, ix, cid: int, her: str) -> dict[int, str]:
    """A character's own kin, living or dead, each with what they are to her ("her father", "her sister"): parents,
    grandparents, spouses and former spouses, siblings (anyone who shares a parent) and children. Read from the
    parents' ``child={ }`` lists and her own ``family_data``; the nearest relation names someone found twice."""
    def is_female(k: int) -> bool:
        e = _entry_of(ix, k)
        return bool(e and _FEMALE_LINE.search(g, e.open, e.close))

    def kids(k: int) -> list[int]:
        e = _entry_of(ix, k)
        fam = _family(g, e) if e else None
        m = _CHILDREN.search(g, fam[0], fam[1]) if fam else None
        return [int(x) for x in m.group(1).split() if x.isdigit()] if m else []

    out: dict[int, str] = {}

    def add(k: int | None, what: str) -> None:
        if k is not None and k != cid and k not in out:
            out[k] = what

    father, mother = ix.parents.get(cid, (None, None))
    add(father, f"{her} father")
    add(mother, f"{her} mother")
    e = _entry_of(ix, cid)
    fam = _family(g, e) if e else None
    if fam:
        for m in _SPOUSES.finditer(g, fam[0], fam[1]):
            for k in ([int(m.group(1))] if m.group(1) else [int(x) for x in m.group(2).split() if x.isdigit()]):
                add(k, f"{her} {'wife' if is_female(k) else 'husband'}" + ("" if m.group(1) else " (former)"))
    for k in kids(cid):
        add(k, f"{her} {'daughter' if is_female(k) else 'son'}")
    for parent in (father, mother):
        for k in (kids(parent) if parent is not None else []):
            add(k, f"{her} {'sister' if is_female(k) else 'brother'}")
    for parent, side in ((father, "father's"), (mother, "mother's")):
        if parent is not None:
            gf, gm = ix.parents.get(parent, (None, None))
            add(gf, f"{her} {side} father")
            add(gm, f"{her} {side} mother")
    return out


def set_house(ctx, params: dict):
    """One character joins another house, as if born into it: their ``dynasty_house=`` changes, and their culture
    (and faith, in a save from before ``rite=``) is written where they had left it to the head of the house they
    leave, so they keep both. Nothing of the house or the dynasty is written: a save records neither's members. The
    head of a house is refused. Children move only with ``with_children``."""
    from . import holder_scope as H
    from .characters import CharacterError, resolve_character, resolve_dead_character
    from .cultures import Cultures
    g, ix = ctx.gamestate, ctx.characters
    c = ix.character(int(params["who"]))
    if c is None:
        raise EditError(f"set-house: no living character has the id {params['who']}")
    first = ix.shown(c.first_name)
    she, her = ("she", "her") if c.female else ("he", "his")
    source = " ".join(str(params["source"]).replace("’", "'").split())
    low = source.lower()

    def name_of(cid: int) -> str:
        return f"{cid} {ix.shown(ix.first_names.get(cid, '')) or '?'}"

    def house_of(cid: int) -> int | None:
        e = _entry_of(ix, cid)
        m = _HOUSE_LINE.search(g, e.open, e.close) if e else None
        return int(m.group(1)) if m else None

    # ---- the house to join
    if low in _KIN:
        person, said = c.id, f"{first}'s"
        for hop in _KIN[low]:
            father, mother = ix.parents.get(person, (None, None))
            nxt = mother if hop == "mother" else father
            if nxt is None:
                raise EditError(f"set-house: this save records no {hop} of {name_of(person)}")
            person = nxt
        via = f"the house of {her} {low}, {name_of(person)}"
    elif low.startswith("of ") and source[3:].strip():
        who = source[3:].strip()
        dead = ""
        # A name is looked for among the character's own kin first (the director's ruling, 2026-12-04: "of Tylze"
        # took an unrelated living Tylze, not Litava's father). One relative of that name is taken and the plan says
        # who they are to her; several relatives of that name are refused with the list. An id is always exact.
        kin = {} if who.isdigit() else _kin(g, ix, c.id, her)
        index: dict = {}
        for k in kin:
            for form in ix._forms(ix.first_names.get(k, "")):
                index.setdefault(form, []).append(k)
        related = ix._find(who, index, lambda k: ix.character(k) or ix.dead_character(k)) if index else []
        if len(related) > 1:
            rows = "\n".join(f"  {kin[r.id]}: {' '.join(ix.describe(r).split())}" for r in related)
            raise EditError(f"set-house: {who!r} names {len(related)} of {her} relatives; give the id:\n{rows}")
        try:
            if related:
                person = related[0].id
                via = f"the house of {kin[person]}, {name_of(person)}{' (dead)' if related[0].dead else ''}"
            else:
                person = resolve_character(g, who, ix).id
        except CharacterError as living_exc:
            n_dead = len(ix.find_dead(who))
            if not ix.find(who):                    # nobody living answers: the dead kept whole may (a grandmother)
                try:
                    person, dead = resolve_dead_character(g, who, ix).id, " (dead)"
                except CharacterError as dead_exc:
                    if n_dead:
                        raise EditError(f"set-house: {dead_exc}") from None
                    raise EditError(f"set-house: {living_exc}; no dead character answers to it either") from None
            else:                                   # several living answer: that is the list to choose from
                also = (f"\n{n_dead} dead character{'' if n_dead == 1 else 's'} also answer{'s' if n_dead == 1 else ''}"
                        " to it: give the id, or narrow by the house or a parent so that no living one answers")
                raise EditError(f"set-house: {living_exc}{also if n_dead else ''}") from None
        if not related:
            via = f"the house of {name_of(person)}{dead}"
    elif low.startswith("house ") and source[6:].strip():
        person, via = None, ""
        try:
            new = H.find_house(g, ix, source[6:])
        except H.ScopeError as exc:
            raise EditError(f"set-house: {exc}") from None
    else:
        raise EditError(f"set-house: {source!r} is not a house to take; the source is one of {_SOURCES}")
    if person is not None:
        new = house_of(person)
        if new is None:
            raise EditError(f"set-house: {name_of(person)} belongs to no house")

    table, dynasties = H.houses(g, ix), _dynasty_names(g, ix)

    def house_text(hid: int) -> str:
        d, n = table.get(hid, (None, ""))
        return f"house {hid}{(' ' + n) if n else ''} (dynasty {d if d is not None else '?'}" \
               f"{(' ' + dynasties[d]) if d in dynasties and dynasties[d] else ''})"

    if new not in table:
        raise EditError(f"set-house: house {new} is not in this save's houses")
    old = house_of(c.id)
    if old is None:
        raise EditError(f"set-house: {c.id} {first} belongs to no house; giving a house to someone who has none is "
                        "not built yet (this edit moves a member from one house to another)")
    if old == new:
        return [], f"{c.id} {first} is already of {house_text(new)}" + (f", {via}" if via else "")

    heads = {}
    from . import translate as T
    for hid, e in T.entries(g, "dynasties/dynasty_house"):
        m = _HEAD_OF.search(g, e.open, e.close)
        if m:
            heads[int(hid)] = int(m.group(1))
    if heads.get(old) == c.id:
        raise EditError(f"set-house: {c.id} {first} is the head of {house_text(old)}; the game would have to name "
                        "another head for it, and this edit does not choose one")

    cu = Cultures(g)
    old_layout = _ANY_RITE.search(g) is None      # before rite=: a character's faith= is left to the head too

    def own(cid: int | None, pattern) -> bytes | None:
        e = _entry_of(ix, cid) if cid is not None else None
        m = pattern.search(g, e.open, e.close) if e else None
        return m.group(1) if m else None

    marked = _FROM_MOTHER.search(g) is not None   # the layout 1.21.1 writes: decided by the save, never its version
    movers = {c.id}                               # whose house is `new` after the edit (a child's mother may be one)

    def from_mother(cid: int, e) -> tuple[list, str]:
        """``house_from_mother=yes``, as the game itself has it (the director's addendum B, 2026-12-04): written
        when the new house is the mother's and not the father's, removed when it is not the mother's, left as it is
        when both parents are of the new house (the houses cannot say which parent it came from). Only on a save
        where someone carries the mark."""
        if not marked:
            return [], ""
        father, mother = ix.parents.get(cid, (None, None))

        def after(p):
            return None if p is None else new if p in movers else house_of(p)

        has = _FROM_MOTHER.search(g, e.open, e.close)
        if after(mother) == new:
            if after(father) == new or has:
                return [], ""
            ends = [m.end() for m in _BEFORE_FROM_MOTHER.finditer(g, e.open, e.close)]
            if not ends:
                return [], "house_from_mother not written: the entry has no birth line to place it after"
            at = max(ends)
            nl = b"\r\n" if g[at - 2:at] == b"\r\n" else b"\n"
            return [Change(at, b"", b"\thouse_from_mother=yes" + nl)], \
                "house_from_mother=yes written (the game marks a character of the mother's house so)"
        if has:
            return [Change(has.start(), has.group(0), b"")], \
                "house_from_mother removed (the new house is not the mother's)"
        return [], ""

    def move(cid: int) -> tuple[list, list[str]]:
        """The changes that put one living character in the new house, and what was written to keep them as they
        are: their culture (and faith in the old layout) where they had none of their own."""
        e = ix.living[cid]
        hm = _HOUSE_LINE.search(g, e.open, e.close)
        changes = [Change(hm.start(1), hm.group(1), str(new).encode())]
        nl = b"\r\n" if g[hm.end():hm.end() + 2] == b"\r\n" else b"\n"
        kept, lines = [], b""
        culture, how, _ = cu.of(cu.living[str(cid).encode()])
        if how != "own":
            if culture is None:
                kept.append(f"culture not written: it does not resolve today ({how})")
            elif cu.head_culture(str(new).encode()) != culture:
                lines += b"\tculture=" + culture + nl
                kept.append(f"culture {culture.decode()} written")
        faith_line = _FAITH_LINE.search(g, e.open, e.close)
        if old_layout and faith_line is None:
            faith = own(heads.get(old), _FAITH_LINE)
            if faith is None:
                kept.append("faith not written: the head of the house left has none recorded")
            elif own(heads.get(new), _FAITH_LINE) != faith:
                lines += b"\tfaith=" + faith + nl
                kept.append(f"faith {faith.decode()} written")
        if lines:
            # the game's order is culture, then faith or rite, then dynasty_house
            rite = _ANY_RITE.search(g, e.open, e.close)
            anchor = faith_line or rite
            at = _line_start(g, anchor.start()) if anchor and b"culture=" in lines and b"faith=" not in lines \
                else _line_start(g, hm.start())
            changes.append(Change(at, b"", lines))
        mark, said = from_mother(cid, e)
        if mark and mark[0].before == b"" and len(changes) > 1 and changes[1].offset == mark[0].offset:
            # the mark and the culture line land at one place: one insertion, the mark first (the game's order)
            changes[1] = Change(mark[0].offset, b"", mark[0].after + changes[1].after)
        else:
            changes += mark
        if said:
            marks.append((cid, said))
        return changes, kept

    marks: list = []
    changes, kept = move(c.id)
    parts = [f"{c.id} {first}: {house_text(old)} -> {house_text(new)}" + (f", {via}" if via else "")]
    d_old, d_new = table[old][0], table[new][0]
    if d_old != d_new:
        parts.append(f"this changes {her} dynasty from {d_old}{(' ' + dynasties.get(d_old, '')).rstrip()} to "
                     f"{d_new}{(' ' + dynasties.get(d_new, '')).rstrip()}")
    if kept:
        parts.append("; ".join(kept) + f", so {she} keeps what {she} has today (without this {she} would take the "
                     "new house head's)")
    parts += [said for cid, said in marks if cid == c.id]
    # ---- the player's heir
    try:
        player = H._player(g)
    except H.ScopeError:
        player = None
    pe = ix.living.get(player) if player is not None else None
    sm = _SUCCESSION.search(g, pe.open, pe.close) if pe else None
    if sm and int(sm.group(1)) == c.id:
        pd = table.get(house_of(player) or -1, (None, ""))[0]
        parts.append(f"{she} is the player's heir: the game continues at succession only if the heir is of the "
                     f"player's dynasty ({pd}); after this edit {she} "
                     f"{'is' if d_new == pd else 'is NOT'} of it")
    # ---- children
    fam = _family(g, ix.living[c.id])
    cm = _CHILDREN.search(g, fam[0], fam[1]) if fam else None
    kids = [int(x) for x in cm.group(1).split()] if cm else []
    moved, stay, left_marked = [], [], []
    for k in kids:
        kh = house_of(k)
        label = f"{name_of(k)} (house {kh if kh is not None else '-'}{'' if k in ix.living else ', dead'})"
        if params.get("with_children") and k in ix.living and kh == old and heads.get(old) != k:
            kc, kk = move(k)
            kk = kk + [said for cid, said in marks if cid == k]
            changes += kc
            moved.append(label + (f" [{'; '.join(kk)}]" if kk else ""))
        else:
            stay.append(label)
            ke = ix.living.get(k)
            if marked and ke is not None and kh == old and ix.parents.get(k, (None, None))[1] == c.id \
                    and _FROM_MOTHER.search(g, ke.open, ke.close):
                left_marked.append(name_of(k))
    if left_marked:
        # the director, 2026-12-04: said in the plan until a load shows what the game does with such a child
        parts.append(f"{', '.join(left_marked)}: their house came from {her}; they stay in it; the game's own saves "
                     f"have no such case; --with-children moves them with {her}")
    if moved:
        parts.append(f"moved with {her}: " + ", ".join(moved))
    if stay:
        parts.append(f"{her} children not moved: " + ", ".join(stay)
                     + ("" if params.get("with_children") else
                        " (the game's own change of house takes the children along; --with-children moves those "
                        f"of {her} old house)"))
    elif not kids:
        parts.append(f"{she} has no children recorded")
    parts.append("the marriage record, titles and the two houses' own records are unchanged")
    return changes, "; ".join(parts)
