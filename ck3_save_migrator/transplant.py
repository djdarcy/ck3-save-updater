"""The transplant engine: copy objects from a reference gamestate into a save, through R13 (translate.py).

Rules R14 (new titles), R15 (dead titles) and R16 (people) PLAN into one ``Transplant``: they name the reference
titles, provinces and people to bring. ``close()`` then carries what those objects need (houses, dynasties,
cultures without a join, coats of arms, council tasks, court positions, vassal contracts, memories, artifacts,
regiments, ai strategies) to a fixpoint, and ``edits()`` writes everything in one pass. Planning before writing
is required by the edge policy: a reference is kept only when its target exists in the output, and that is
known only once every rule has planned (a title written alone would lose the holder R16 brings).

What the write does, proven by the Unit 2 proof-of-concept (a transplanted realm loads; the same without the
offset crashes the game):

* every copied entry is rewritten by ``translate.rewrite_entry`` with ``keep`` = the edge policy, and inserted at
  the start of the closing brace's line of its section, so entries start at column 0 as the game writes them;
* SEAMS: a new title whose de jure liege is a title the save already has is appended to that parent's
  ``de_jure_vassals`` (the parent's own entry is otherwise untouched). The other direction is not stitched: a new
  title's de facto liege, or a de jure child, that is an existing title is dropped and counted, because the
  campaign's own titles keep the campaign's structure (design G10);
* COUNTERS: ``coat_of_arms/next_id`` is raised above the copied coats (the engine allocates coats from it);
* LOOKUPS: trait names the save lacks are appended to ``traits_lookup``; copied history characters get their
  ``character_lookup`` entries.

The engine allocates new objects into the lowest free slots, including the gaps between copied slots (Unit 2
months run), so nothing may assume the copied indices are contiguous, and no reference may dangle.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from . import gamestate as gs
from . import idschema as S
from . import translate as T

CHARACTER_KINDS = ("living", "dead_unprunable")
# per-object kinds carried with a copied person or title: space -> the reference database kind
CARRIED: dict[str, str] = {
    "house": "dynasties/dynasty_house", "dynasty": "dynasties/dynasties", "culture": "culture_manager/cultures",
    "council_task": "council_task_manager/active", "court_position": "court_positions/database",
    "vassal_contract": "vassal_contracts/database", "memory": "character_memory_manager/database",
    "artifact": "artifacts/artifacts", "coat_of_arms": "coat_of_arms/coat_of_arms_manager_database",
    "regiment": "armies/regiments",
    "story": "stories/active", "mercenary": "mercenary_company_manager/mercenary_companies",
    # 1.20 systems the save does not have yet (their spaces are absent, so their ids carry over unchanged)
    "domicile": "domiciles/database", "clerical_region": "clerical_region_manager/database",
    "tax_slot": "tax_slot_manager/database", "diarchy": "diarchies/database",
    "holy_order": "holy_orders/holy_orders",
    # China's system state (Unit 5b): the situations, their sub-regions and participant groups
    "situation": "situation_manager/database", "situation_sub_region": "situation_sub_region_manager/database",
    "situation_group": "situation_participant_group_manager/database",
}
# anonymous pair lists carried when BOTH people are copied (a campaign person never gains a relation the
# reference's history invented)
# entries carried because they point at a carried owner (nothing points at them):
# space -> (kind, owner field, the owner's space)
OWNED: dict[str, tuple[str, bytes, str]] = {
    "regiment": ("armies/regiments", b"owner", "character"),       # a copied ruler's men-at-arms
    "story": ("stories/active", b"owner", "character"),            # a copied person's story (Tai migrations, ...)
    # djdarcy 2026-10-26: the new regions get the companies the 1.20 game has; a company sits in a county and
    # brings its runtime x_ title and its regiments (below)
    "mercenary": ("mercenary_company_manager/mercenary_companies", b"county", "title"),
}
PAIR_LISTS = {"relations/active_relations": (b"first", b"second"), "opinions/active_opinions": (b"owner", b"target")}
# carried from any copied object; the rest (council tasks, contracts, ...) only from a copied person
CARRIED_FROM_ANY = frozenset({"house", "dynasty", "culture", "coat_of_arms", "regiment", "domicile",
                              "clerical_region", "holy_order", "situation", "situation_sub_region",
                              "situation_group"})
# objects that bind characters: carried only when every named party is in the output
REQUIRED: dict[str, tuple[str, ...]] = {"vassal_contract": ("liege", "vassal"), "council_task": ("court_owner",)}
# the relatives a copied ruler or courtier brings (design: spouse, child, real father; one hop)
FAMILY = ("family_data/spouse", "family_data/primary_spouse", "family_data/child/*", "family_data/real_father",
          "family_data/former_spouses/*", "family_data/betrothed", "family_data/concubine",
          "family_data/concubinist")
TITLES = "landed_titles/landed_titles"
COUNTIES = "county_manager/counties"
# the lists of objects the game made from its own definitions at game start (ascending ids; measured 2026-10-26 in
# the reference and the campaign: neither is positional, the reference lists 0..n-1): a carried object the
# reference lists is listed in the output too (census defects 5-7)
REGISTRIES: dict[str, str] = {"culture_manager/template_cultures": "culture", "dynasties/static_dynasties": "dynasty",
                              "dynasties/static_dynasty_houses": "house"}
NAME_MAP = "coat_of_arms/coat_of_arms_manager_name_map"
DYNAMIC_TEMPLATES = "landed_titles/dynamic_templates"           # the registry of runtime (x_) title keys
_TEMPLATE = re.compile(rb'\{\s*key="?([^"\s}]+)"?([^{}]*)\}')   # one entry: { key="x_mc_0" tier=duchy dyn=yes }
REPARENTED = frozenset({"unheld barony", "same holder", "baron only", "carved county"})   # the 1c cases re-parented
# x_mc_6 -> (x_mc_, 6); x_12 -> (x_, 12); 1.21's families have two parts: x_d_mc_0 -> (x_d_mc_, 0), x_c_nomad_553
_RUNTIME_KEY = re.compile(rb"^(x_(?:[a-z]+_)*)(\d+)$")
_PAIR = re.compile(rb"(?m)^[ \t]*([^\s={}]+)=(\d+)[ \t]*$")    # a whole-line key=number pair (name map)
_CLAIM_LIST = re.compile(rb"\n\t+claim=\{\s*((?:\{[^{}]*\}\s*)+)\}")   # a character's claims (lint.check_claims)
_CLAIM_ONE_TITLE = re.compile(rb"\{[^{}]*?\btitle=(\d+)[^{}]*\}")
_TITLE_CLAIMANTS = re.compile(rb"\n\tclaim=\{([\d\s]*)\}")             # a title's claimant list


@dataclass
class Report:
    planned: Counter = field(default_factory=Counter)          # what each rule asked for: (rule, kind) -> n
    inserted: Counter = field(default_factory=Counter)         # save section -> entries written
    seams: int = 0                                             # new children appended to an existing parent
    seam_parents: int = 0
    rewrite: T.RewriteReport = field(default_factory=T.RewriteReport)
    coa_next_id: tuple[int | None, int | None] = (None, None)
    traits_appended: int = 0
    character_lookup_added: int = 0
    sections_created: list[str] = field(default_factory=list)
    not_carried: Counter = field(default_factory=Counter)      # space -> objects left out for a missing party
    owner_carried: Counter = field(default_factory=Counter)    # space -> objects carried for their carried owner
    runtime_keys_renamed: dict = field(default_factory=dict)   # carried x_ title key -> the free key it took
    registered: Counter = field(default_factory=Counter)       # registry list -> carried ids appended
    name_map_added: Counter = field(default_factory=Counter)   # "title" / "other" -> coat name-map pairs appended
    reparent_cases: Counter = field(default_factory=Counter)   # step 1c: moved campaign baronies by case
    reparent_left: list = field(default_factory=list)          # the cases not re-parented, named
    contracts_moved: int = 0                                   # baron-only vassals now bound to the 1.20 holder
    provinces_filled: int = 0                                  # ruling B: empty campaign provinces given a holding
    settled: list = field(default_factory=list)                # step 1c-bis: one row per settled barony
    settled_landless_rulers: list = field(default_factory=list)  # displaced copied rulers left with no title
    kept_by_holder: list = field(default_factory=list)         # R15 held titles: successors given to the holder
    kept_relinked: list = field(default_factory=list)          # lieges and contracts re-pointed so realms agree
    kept_skipped: list = field(default_factory=list)           # successors not given (not carried, settled, contested)
    orphans_reparented: list = field(default_factory=list)     # S3: "<title> -> <its 1.20 de jure parent>"
    counties_to_new_duchies: list = field(default_factory=list)  # S4: "<county> -> <the new duchy it joins>"
    duchy_holders: list = field(default_factory=list)            # B1: "<new duchy> -> <its old duke> (from ...)"
    counties_redrawn: list = field(default_factory=list)         # B4: "<county>: <old duchy> -> <the fresh game's>"
    claim_seams: int = 0                                       # E22: copied claimants added to campaign titles' lists
    expansion_orders: list[str] = field(default_factory=list)  # holy orders added onto campaign land
    collisions: Counter = field(default_factory=Counter)       # space -> copied slots already used by the save
    leases_added: list[str] = field(default_factory=list)      # "<campaign title key> -> <order title key>"
    attached: list = field(default_factory=list)               # copied rulers given a campaign liege (attach_plan)
    attach_independent: list = field(default_factory=list)     # 1.20 liege in the player's realm, land not: kept out
    attach_skipped: list = field(default_factory=list)         # no campaign ruler above him: 1.20's placement stands
    contracts_created: int = 0                                 # contracts written for rulers 1.20 had independent
    # E56 (the reattach design, addendum D (1), (2)): carried contracts not written because their vassal holds no
    # title after every plan: {"contract", "vassal", "liege", "why"} (output ids)
    contracts_dropped: list = field(default_factory=list)
    # E10 (2026-11-21): copied people whose omitted culture ("same as my house's head") would not resolve to the same
    # culture in the output: "written" (made explicit), "no source" (the reference head has none), "not carried"
    # (the reference head's culture is neither in the save nor carried; left for a question, never defaulted)
    culture_kept: Counter = field(default_factory=Counter)
    # the claim ledger (Claims below): every second, different claim on one title, holder, liege or court, by whom
    claim_conflicts: list = field(default_factory=list)

    def as_dict(self) -> dict:
        r = self.rewrite
        return {"planned": {f"{a} {b}": n for (a, b), n in self.planned.items()},
                "inserted": dict(self.inserted), "sections_created": self.sections_created,
                "not_carried": dict(self.not_carried), "owner_carried": dict(self.owner_carried),
                "runtime_keys_renamed": self.runtime_keys_renamed,
                "registered": dict(self.registered), "name_map_added": dict(self.name_map_added),
                "reparent_cases": dict(self.reparent_cases), "reparent_left": self.reparent_left,
                "contracts_moved": self.contracts_moved, "provinces_filled": self.provinces_filled,
                "settled": self.settled, "settled_landless_rulers": self.settled_landless_rulers,
                "kept_by_holder": self.kept_by_holder, "kept_skipped": self.kept_skipped,
                "kept_relinked": self.kept_relinked,
                "attached": self.attached, "attach_independent": self.attach_independent,
                "attach_skipped": self.attach_skipped, "contracts_created": self.contracts_created,
                "contracts_dropped": self.contracts_dropped,
                "orphans_reparented": self.orphans_reparented,
                "counties_to_new_duchies": self.counties_to_new_duchies,
                "duchy_holders": self.duchy_holders,
                "counties_redrawn": self.counties_redrawn,
                "collisions": sum(self.collisions.values()), "collisions_by_space": dict(self.collisions),
                "expansion_content_added": {"holy_orders": self.expansion_orders, "leases": self.leases_added},
                "seams": self.seams, "seam_parents": self.seam_parents, "claim_seams": self.claim_seams,
                "coa_next_id": list(self.coa_next_id), "traits_appended": self.traits_appended,
                "character_lookup_added": self.character_lookup_added,
                "culture_kept": dict(self.culture_kept),
                "claim_conflicts": self.claim_conflicts,
                "translated": dict(r.translated), "dropped_total": sum(r.dropped.values()),
                "dropped": {f"{k} | {p}": n for (k, p), n in r.dropped.most_common()},
                "unlisted": {f"{k} | {p}": n for (k, p), n in r.unlisted.items()},
                "unknown_types": dict(r.unknown_types), "to_pruned": dict(r.to_pruned)}


class Claims:
    """The claim ledger, observing only (the settlement design's build step 1; the refactor review of 2026-11-25,
    row 1). Each planner and each merge in ``Transplant.edits`` says what it wants for a title, a contract or a
    person: ``claim(kind, what, value, by, why, wins)``. The first claim is kept. A later claim with a different value
    becomes one row in the report's ``claim_conflicts``, naming both claimants and which one the code lets win today
    (``wins``: "first", "last", or a phrase). Nothing here changes what is written: the planners still decide by the
    order they write in. A conflict seen once is recorded once."""

    def __init__(self, conflicts: list):
        self.first: dict = {}
        self.conflicts = conflicts
        self._seen: set = set()

    def claim(self, kind: str, what, value, by: str, why: str = "", wins: str = "first") -> None:
        key = (kind, what)
        if key not in self.first:
            self.first[key] = (value, by, why)
            return
        v, b, w = self.first[key]
        if v == value:
            return
        sig = (kind, what, repr(v), repr(value), b, by)
        if sig in self._seen:
            return
        self._seen.add(sig)
        self.conflicts.append({"kind": kind, "what": what, "first": {"value": v, "by": b, "why": w},
                               "second": {"value": value, "by": by, "why": why}, "wins": wins})


def contract_entry(cid: int, vassal, liege, date: str, group: bytes | None) -> str:
    """A vassal contract as the update writes it, up to and including its closing brace (no newline after).

    The fields are declared in contracts.CONTRACTS["vassal contract (transplant, title lock-step)"]: vassal, liege,
    the save's date, the default obligation levels, and the government's contract group when known.
    liege_dynasty_date is left to the game, which fills it in on load. Used by the transplant (R14-R17) and by the
    title lock-step (rules/transplant_1_20.py), which wrote the same entry each on their own until 0.5.22."""
    return (f"{cid}={{\n\t\t\tvassal={vassal}\n\t\t\tliege={liege}\n\t\t\tdate={date}\n\t\t\tlevels={{ 1 }}\n"
            + (f"\t\t\tcontract_group={group.decode()}\n" if group else "") + "\t\t}")


def _set_employer(text: bytes, employer: int) -> bytes:
    """A rewritten character entry, placed in ``employer``'s court (an employer it had is replaced)."""
    emp = f"employer={employer}".encode()
    m = re.search(rb"\n(\t+)employer=\d+", text)
    if m:
        return text[:m.start()] + b"\n" + m.group(1) + emp + text[m.end():]
    m = re.search(rb"\n\tcourt_data=\{\n", text)
    if m:
        return text[:m.end()] + b"\t\t" + emp + b"\n" + text[m.end():]
    close = text.rstrip().rfind(b"}")
    return text[:close] + b"\tcourt_data={\n\t\t" + emp + b"\n\t}\n" + text[close:]


def _landed_list(text: bytes, key: bytes) -> re.Match | None:
    """The ``landed_data/<key>={ ... }`` list of a character entry (never a same-named list elsewhere)."""
    ld = re.search(rb"\n\tlanded_data=\{", text)
    if not ld:
        return None
    return re.compile(rb"\n(\t\t)" + key + rb"=\{([^}]*)\}").search(text, ld.end())


def _edit_landed_list(text: bytes, key: bytes, add=(), drop=frozenset()) -> bytes:
    """A character entry with ids added to and removed from its ``landed_data/<key>`` list, the list made when
    absent (a liege lists his vassals' contracts there: ``landed_data/vassal_contracts``)."""
    m = _landed_list(text, key)
    if m:
        have = m.group(2).split()
        ids = [x for x in have if int(x) not in drop] + [str(a).encode() for a in add if str(a).encode() not in have]
        return text[:m.start()] + b"\n" + m.group(1) + key + b"={ " + b" ".join(ids) + b" }" + text[m.end():]
    ld = re.search(rb"\n\tlanded_data=\{\n", text)
    if not add:
        return text
    if not ld:                  # a character with no landed_data (a landless campaign holder regaining land, R15)
        close = text.rstrip().rfind(b"}")
        if close < 0:
            return text
        return text[:close] + b"\tlanded_data={\n\t\t" + key + b"={ " + b" ".join(str(a).encode() for a in add) + \
            b" }\n\t}\n" + text[close:]
    return text[:ld.end()] + b"\t\t" + key + b"={ " + b" ".join(str(a).encode() for a in add) + b" }\n" + \
        text[ld.end():]


TIER_RANK = {"b": 1, "c": 2, "d": 3, "k": 4, "e": 5}


def _primary_first(text: bytes, key_of) -> bytes:
    """A character entry whose ``landed_data/domain`` starts with its highest-tier title.

    The first domain entry is the ruler's primary title. 1.20, making a ruler independent, gives each other title
    the primary as liege when the primary outranks it, else the primary's own liege, and never moves a barony off
    its county; so a count whose primary title is his barony gets his county made its own liege, and the game's
    "which kingdom" routine then loops forever (the 987.11.8 freeze of 2026-10-27, decompiled in the vault). A
    domain whose first title has no tier letter (a runtime ``x_`` title) is left as it is: the campaign's own saves
    carry one, and the game keeps it."""
    m = _landed_list(text, b"domain")
    if not m:
        return text
    ids = m.group(2).split()
    ranks = [TIER_RANK.get(key_of(int(x))[:1], 0) for x in ids]
    if not ids or ranks[0] == 0 or ranks[0] >= max(ranks):
        return text
    top = ranks.index(max(ranks))
    ids = [ids[top]] + ids[:top] + ids[top + 1:]
    return text[:m.start()] + b"\n" + m.group(1) + b"domain={ " + b" ".join(ids) + b" }" + text[m.end():]


def _set_landed_scalar(text: bytes, key: bytes, value: int | None) -> bytes:
    """A character entry with ``landed_data/<key>`` set to ``value``, or the line removed when ``value`` is None."""
    ld = re.search(rb"\n\tlanded_data=\{\n", text)
    if not ld:
        return text
    m = re.compile(rb"\n\t\t" + key + rb"=\d+").search(text, ld.start())
    if m:
        return text[:m.start()] + (b"\n\t\t" + key + b"=" + str(value).encode() if value is not None else b"") + \
            text[m.end():]
    if value is None:
        return text
    return text[:ld.end()] + b"\t\t" + key + b"=" + str(value).encode() + b"\n" + text[ld.end():]


def _set_title_field(text: bytes, key: bytes, value: int | None) -> bytes:
    """A title entry with its depth-1 ``<key>=`` set to ``value`` (inserted after ``key=``), or removed (None)."""
    m = re.search(rb"\n\t" + key + rb"=\d+", text)
    if m:
        return text[:m.start()] + (b"\n\t" + key + b"=" + str(value).encode() if value is not None else b"") + \
            text[m.end():]
    if value is None:
        return text
    k = re.search(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"key=[^\n]*", text)
    at = k.end() if k else text.find(b"\n")
    return text[:at] + b"\n\t" + key + b"=" + str(value).encode() + text[at:]


# How far into a title's entry a reader looks for its own fields (X1b, the director's decision 2026-11-22 18:19).
# Three windows are in use, each kept as it was: the planners read the first 4,096 bytes (TitleView); reparent_plan's
# capital check reads 2,048; the three editors that rewrite a field in place search the whole entry (None). X1b
# measured the 4,096 question (v0.6.62, `1d59fbc`): no title field lies beyond the window.
WINDOW_PLANNERS = 4096
WINDOW_CAPITAL_CHECK = 2048
WINDOW_WHOLE = None
_MAX_DUCHIES = 2        # the game's MAX_DUCHIES_BEFORE_PENALTY (common/defines/00_defines.txt), for a king or above
# the sections the transplant reads from a real save and from the reference; a save read from a file must have them
REQUIRED_SECTIONS = (TITLES, "living")
_VIEW_FIELDS =(re.compile(rb"\n\tholder=(\d+)"), re.compile(rb"\n\tde_jure_liege=(\d+)"),
                re.compile(rb"\n\tde_facto_liege=(\d+)"))


class TitleView:
    """One reader of each title's own fields: holder, de jure liege, de facto liege, capital barony (goal
    2026-11-22__18-03-08, X1; the refactor note's row 1). The transplant's planners each read these with their own
    copy of the same regex; they now read through this. The fields are read exactly as before, a field at one tab
    within the entry's first 4,096 bytes, so the output does not change. Built lazily per title and cached with the
    transplant's other caches. A title id with no entry reads as all None.

    The realm is not computed here: a game-written save omits ``de_facto_liege`` on many vassal-held counties (track
    row E15), so a realm test must go by holder, which needs characters; that is the caller's."""

    def __init__(self, data: bytes, entries: dict[int, gs.Block], present: bool = True,
                 window: int = WINDOW_PLANNERS):
        self._data, self._entries, self._window = data, entries, window
        self.present = present              # False: the save has no title section at all (not merely an empty one)
        self._rows: dict[int, tuple] = {}

    def _row(self, i: int) -> tuple:
        r = self._rows.get(i)
        if r is None:
            e = self._entries.get(i)
            if e is None:
                r = (None, None, None, False)
            else:
                b = self._data[e.open:min(e.close, e.open + self._window)]
                r = tuple(int(m.group(1)) if (m := rx.search(b)) else None for rx in _VIEW_FIELDS) \
                    + (b"\n\tcapital_barony=yes" in b,)
            self._rows[i] = r
        return r

    def ids(self):
        return self._entries.keys()

    def holder(self, i: int) -> int | None:
        return self._row(i)[0]

    def de_jure(self, i: int) -> int | None:
        return self._row(i)[1]

    def de_facto(self, i: int) -> int | None:
        return self._row(i)[2]

    def capital_barony(self, i: int) -> bool:
        return self._row(i)[3]


def capital_baron_ladder(al, plan_count: int, cap_baron: int, primary) -> tuple[tuple | None, str | None]:
    """Unit 4, consumer (1a): what the settlement rule's allocation ``al`` (settlement.Allocation) does for a county
    whose capital's baron the settling plan would leave landless at the new count's court.

    Taken only where the rule agrees with the plan on the contest (its winner is the plan's count) and on the capital
    (its required part's holder is this baron), and only for the ladder's steps (b) (count under the winner) and (c)
    (count under the nearest ruler above who outranks a count) whose liege holds a title to be liege by. Returns
    ((new count, his liege's primary title, step), None) when taken; (None, why) when the rule says (b) or (c) and is
    not taken; (None, None) for any other step (the swap (a) is consumer (1b)). ``primary``: character -> his primary
    title, or None."""
    if al.step not in ("b", "c"):
        return None, None
    lp = primary(al.liege) if al.liege is not None else None
    if al.winner == plan_count and al.holder == cap_baron and lp is not None:
        return (cap_baron, lp, al.step), None
    return None, (f"the settlement's ({al.step}) not taken: its winner {al.winner}, its capital holder {al.holder} "
                  f"and its liege's title {lp} against this plan's count {plan_count} and baron {cap_baron}")


def capital_baron_swap(al, plan_count: int, cap_baron: int, cap_key: str, held_by) -> tuple[str | None, str | None]:
    """Unit 4, consumer (1b): the settlement rule's step (a), a swap inside the county, for the capital's baron the
    settling plan would leave landless: he gives the capital to the winner and takes a barony the winner holds in the
    county (the rule picks it: closest, never a capital). Taken only where the rule's winner is the plan's count, its
    exchange names this baron giving this capital, and the barony he takes is held by the winner in the save
    (``held_by``: barony key -> holder, or None). Returns (the barony he takes, None) when taken; (None, why) when
    the rule says (a) and is not taken; (None, None) for any other step."""
    if al.step != "a":
        return None, None
    got = next((g for p, gave, g in al.exchanges if p == cap_baron and gave == cap_key), None)
    if al.winner == plan_count and got is not None and held_by(got) == plan_count:
        return got, None
    return None, (f"the settlement's (a) not taken: its winner {al.winner}, its exchange {al.exchanges} and the "
                  f"holder of the barony offered ({held_by(got) if got is not None else 'none offered'}) against this "
                  f"plan's count {plan_count} and baron {cap_baron} on {cap_key}")


def settle_winner(arenas: dict | None, county: str) -> int | None:
    """The settlement rule's winner for a county's arena, or None (no arena, or the rule names nobody)."""
    if not arenas or county not in arenas:
        return None
    from . import settlement as SR
    return SR.settle(arenas[county]).winner


def capital_class(ref_flagged: bool, rule_capital: str | None, barony: str) -> str:
    """A lone baron's moved barony (the 1.20 step's "baron only" case): "capital" when it is its county's capital,
    else "baron only". Ruling A (director 2026-10-26): the game gives a county's capital barony to the county's
    holder, so a lone baron cannot keep a capital; it is named. Capital first (E51, the director 2026-11-27): the
    capital is the rule's (the campaign's, followed by land), not the reference's flag: a barony the reference flags
    but the rule does not take for its county's capital moves with its holder kept, like any other (b_yichun:
    c_yuanzhou's capital is b_pingxiang; b_marka: c_jilib's is b_jilib). ``rule_capital`` None: no rule capital for
    the county, so the reference's flag stands."""
    if not ref_flagged:
        return "baron only"
    return "capital" if rule_capital in (None, barony) else "baron only"


def arena_promotion(al, county_holder: int | None, cap_holder: int | None, primary, county: int) -> int | None:
    """Unit 4, (i), the general arena consumer's (b)/(c): the liege's primary title when the rule makes the capital's
    holder count of a county the save already holds, else None. Taken only where the rule's winner holds the county
    in the save, its new holder holds the capital in the save and is not the winner, and the liege the rule names
    holds a primary title other than this county (``primary``: character -> his primary title save id, or None)."""
    if al.step not in ("b", "c") or al.liege is None:
        return None
    lt = primary(al.liege)
    if al.winner == county_holder and al.holder == cap_holder and al.holder != al.winner \
            and lt is not None and lt != county:
        return lt
    return None


def arena_exchange(al, county_holder: int | None, cap_holder: int | None, cap_key: str, held_by) -> str | None:
    """Unit 4, (i), the general arena consumer's swap: the barony the capital's holder takes when the rule's count
    keeps the county and its exchange has that holder give the capital (c_viennois, "c barred"), else None. Taken
    only where the rule's holder holds the county in the save, someone else holds the capital, the exchange names
    that holder giving this capital, and the count holds the barony offered (``held_by``: key -> holder, or None)."""
    if al.holder is None or al.holder != county_holder or cap_holder in (None, al.holder):
        return None
    got = next((g for p, gave, g in al.exchanges if p == cap_holder and gave == cap_key), None)
    return got if got is not None and held_by(got) == al.holder else None


def arena_move(al, county_holder: int | None, cap_holder: int | None, cap_key: str, held_by) -> str | None:
    """Unit 4, (i), the general arena consumer's (a) where the county itself moves: the barony the old count takes
    when the rule gives the county and its capital to its winner, else None (c_vianden on the 1.20 path: Julienne
    count with b_vianden, Jacques takes b_diekirch; djdarcy's ruling, the settlement DWP). Taken only where the rule
    says (a), its holder is not the county's holder in the save, the county's holder holds the capital, the exchange
    names him giving this capital, and the winner holds the barony offered (``held_by``: key -> holder, or None)."""
    if al.step != "a" or al.holder is None or county_holder in (None, al.holder) or cap_holder != county_holder:
        return None
    got = next((g for p, gave, g in al.exchanges if p == cap_holder and gave == cap_key), None)
    return got if got is not None and held_by(got) == al.holder else None


def arena_won(al, campaign_chars, ref_holder_out: int | None) -> int | None:
    """Unit 4, (4), the route's "won": the campaign lord who takes a copied county the settlement rule gives him by
    the land his realm controlled, else None (the director 2026-11-28; djdarcy "all of them", the settlement DWP
    addendum I). Taken only where the rule says "won", its holder is a campaign character (``campaign_chars``), and
    he is not the reference's holder himself (``ref_holder_out``: the reference holder's id in the output when he is
    kept as one character, else None)."""
    if al.step != "won" or al.holder is None or al.holder not in campaign_chars:
        return None
    return None if ref_holder_out == al.holder else al.holder


def titles_kept(mine: list[int], lost: set[int], given_to: dict[int, int], me: int, translate) -> list[int]:
    """E56: the titles a copied character still holds after every plan: of ``mine`` (the carried titles of his
    reference domain, reference ids), those not among ``lost`` (output ids a plan took from him) and not given by a
    plan to someone else (``given_to``: reference title -> new holder; ``me``: his output id). Empty: a contract
    that binds him as a vassal binds nothing (the director's reattach design, addendum D)."""
    return [t for t in mine if translate(t) not in lost and given_to.get(t, me) == me]


def settle_won_over(arenas: dict | None, county: str, plan_count: int, campaign_chars) -> tuple[int, str] | None:
    """Unit 4, the director's addendum O (2026-11-28): (the rule's winner, the rung that decided it) where the
    settling plan would give a county to ``plan_count`` but the rule says another campaign lord won it, on the
    c_bogen / c_echternach ruling (carved_won, with the plan's count as the one who sits there); else None.
    c_grosseto on the route: Cnes 57365, c_orbetello's count, over 60575."""
    if not arenas or county not in arenas:
        return None
    from . import settlement as SR
    from .rules.to_1_21 import carved_won
    a = arenas[county]
    al = SR.settle(a)
    if al.step != "won" or al.holder in (None, plan_count) or al.holder not in campaign_chars:
        return None
    if not carved_won(a, al, plan_count):
        return None
    others = sorted((r for p, r in al.rungs.items() if p != al.holder), reverse=True)
    return al.holder, SR._why(al.rungs[al.holder], others[0] if others else None)


def successor_ladder(al, plan_holder: int, cap_holder: int | None) -> tuple[tuple | None, str | None]:
    """Unit 4, consumer (2): the settlement rule's (b) or (c) for a removed title's successor county, which
    holdings_plan would give whole to the removed title's holder. The rule gives it instead to the holder of its
    capital, as count under the winner (b) or under the nearest ruler above who outranks a count (c) (c_gaeta: Vacho
    under Flann, djdarcy's ruling, the settlement DWP addendum G).

    Taken only where the rule's new holder is the one who holds the county's capital (``cap_holder``, from the
    arena) and the plan's holder is the rule's winner or the liege it names, so the plan's holder still stands over
    the county. Returns ((new holder, his liege, step), None) when taken; (None, why) when the rule gives the county
    to someone else and this is not taken; (None, None) when the rule agrees with the plan or says another step."""
    if al.step not in ("b", "c") or al.holder in (None, plan_holder):
        return None, None
    if al.holder == cap_holder and al.liege is not None and plan_holder in (al.winner, al.liege):
        return (al.holder, al.liege, al.step), None
    return None, (f"the settlement's ({al.step}) not taken: its holder {al.holder}, liege {al.liege} and winner "
                  f"{al.winner} against the plan's holder {plan_holder} and the capital's holder {cap_holder}")


class Transplant:
    """A plan of reference objects to copy into a save, and the one write that carries it out."""

    def __init__(self, save: bytes, ref: bytes, tr: T.Translator | None = None):
        self.save, self.ref = save, ref
        self.tr = tr or T.Translator.build(save, ref)
        self.carry: dict[str, set[int]] = defaultdict(set)     # space -> reference ids to copy
        self.employer: dict[int, int] = {}       # reference character -> SAVE character whose court they join
        self.expansion_orders = False             # carry holy orders that lease campaign land (R14's flag)
        # set when the reference is newer than the shape the output is stamped with (a 1.21 reference into a 1.20
        # save, goal F2): every copied row is shaped to 1.20 as it is rendered (downshape.py)
        self.down = None                          # a downshape.Provinces, or None
        self.shaped = None                        # its downshape.Shaped counts
        # step 1c ruling B (R14's plan): campaign provinces with no holding whose 1.20 barony is carried; their
        # entry is replaced by the reference's (holding, buildings, levy, garrison)
        self.fill_provinces: set[int] = set()
        # held titles R15 removed because 1.20 split or redrew their land (R15 records them, R14 hands them over):
        # rows {key, holder, successors, old_liege_key}; their successors go to the holder (holdings_plan)
        self.r15_kept: list[dict] = []
        # R15's two maps (old, new), handed over by R14: the settlement rule builds its arenas by land from them
        # (unit 4, the settlement DWP 2026-11-25__13-59-10); None leaves the settling plan as it was
        self.settle_maps: tuple | None = None
        self.settle_before: bytes | None = None   # the save before R15's removals, the arenas' "before" (R14 sets it)
        self.report = Report()
        self.claims = Claims(self.report.claim_conflicts)
        self._ent: dict[str, dict[int, gs.Block]] = {}
        self._refs: dict[tuple[str, int], list] = {}
        self._closed = False
        self._declined_new_duchies = False      # the player's "leave" to the duchies question (decline_new_duchies)
        # E33 kind (b), the 1.21 step (we-create design, addenda J to P.7): a county 1.21 carved from one that still
        # exists, ref county id -> the campaign holder its row gives it (the capital barony's holder, else the
        # holder of the county the land was carved from). Set by R50 before any plan is asked for; settle_plan
        # leaves these counties to the rows (ruling (ii), P.4) and reparent_plan moves their baronies to them.
        self.carved: dict[int, int] = {}

    # -- reference lookups --------------------------------------------------
    def entries(self, kind: str) -> dict[int, gs.Block]:
        if kind not in self._ent:
            self._ent[kind] = dict(T.entries(self.ref, kind))
        return self._ent[kind]

    @staticmethod
    def _has(data: bytes, path: str) -> bool:
        try:
            gs.locate(data, path)
            return True
        except gs.GamestateError:
            return False

    def ref_titles(self) -> TitleView:
        """The reference's titles, read once (X1). ``present`` tells an absent section from an empty one (X1b)."""
        if "_ref_view" not in self._ent:
            self._ent["_ref_view"] = TitleView(self.ref, self.entries(TITLES), self._has(self.ref, TITLES))
        return self._ent["_ref_view"]

    def save_titles(self) -> TitleView:
        """The campaign's titles, read once (X1). ``present`` as for ``ref_titles``."""
        if "_save_view" not in self._ent:
            self._ent["_save_view"] = TitleView(self.save, dict(T.entries(self.save, TITLES)),
                                                self._has(self.save, TITLES))
        return self._ent["_save_view"]

    def require(self, side: str, sections=REQUIRED_SECTIONS) -> None:
        """Fail, naming the section, when a save read from a file lacks one the transplant reads (X1b). An absent
        section and an empty one read the same through ``T.entries`` (both {}), so the caller that knows it holds a
        real save asks here; synthetic test saves, built in memory, are not asked."""
        data = self.save if side == "save" else self.ref
        missing = [p for p in sections if not self._has(data, p)]
        if missing:
            raise gs.GamestateError(f"the {side} has no {', '.join(missing)} section: not a whole save, or not one "
                                    "this tool can read")

    def _cultures(self, side: str):
        """The culture index (cultures.Cultures) of the reference or the save, built once per transplant."""
        key = f"_cultures_{side}"
        if key not in self._ent:
            from .cultures import LIVING_AND_UNPRUNABLE, Cultures
            self._ent[key] = Cultures(self.ref if side == "ref" else self.save, heads_from=LIVING_AND_UNPRUNABLE)
        return self._ent[key]

    def character(self, i: int) -> tuple[str, gs.Block] | None:
        for kind in ("living", "dead_unprunable"):
            e = self.entries(kind).get(i)
            if e is not None:
                return kind, e
        return None

    def _keep_culture(self, kind: str, e: gs.Block, text: bytes) -> bytes:
        """A copied person keeps the culture it had in the reference (E10, 2026-11-21; the Director's decision 3).

        The game writes a living character's ``culture=`` only when it differs from the culture of the head of the
        character's house, and restores it from that head on load (no exception in five saves the game wrote:
        fresh 1.21 start and end, fresh 1.20, the 1.8 original). A copied person with no ``culture=`` joins our
        house of the same key, which may have no head (the campaign never founded it) or a head of another culture:
        the game then logs "culture trigger [ Failed context switch ]" for it from the first month (82 people on the
        founding campaign, about 3,000 errors a game year), or silently gives it the wrong culture (11). Such a
        person gets the reference head's culture written explicitly, mapped into the output. A culture that is
        neither in the save nor carried is left unwritten and counted, never replaced by a guess.
        """
        if kind != "living" or re.search(rb"\n\tculture=\d+", text):
            return text
        src = self.ref[e.start:e.end]
        hm = re.search(rb"\n\tdynasty_house=(\d+)", src)
        if hm is None:
            return text
        rh = int(hm.group(1))
        # the culture rule is cultures.Cultures (X6); a head is looked up among the living and dead_unprunable,
        # on both sides, as the transplant always has
        ref_cu, save_cu = self._cultures("ref"), self._cultures("save")
        cul = ref_cu.head_culture(hm.group(1))
        if cul is None:
            self.report.culture_kept["no source"] += 1
            return text
        rc = int(cul)
        cs, hs = self.tr.spaces["culture"], self.tr.spaces["house"]
        if rc not in cs.join and rc not in self.carry.get("culture", set()):
            self.report.culture_kept["not carried"] += 1
            return text
        want = cs.translate(rc)
        if rh in hs.join:                       # our house of the same key: does its head carry that culture?
            got = save_cu.head_culture(str(hs.join[rh]).encode())
            if got is not None and int(got) == want:
                return text
        elif int(ref_cu.heads[hm.group(1)]) in self.carry["character"]:
            return text                         # a carried house whose head comes too: resolves as in the reference
        r = text.find(b"\n\trite=")
        at = r if r >= 0 else text.find(b"\n", 1)
        self.report.culture_kept["written"] += 1
        return text[:at] + b"\n\tculture=" + str(want).encode() + text[at:]

    def references(self, kind: str, i: int, e: gs.Block):
        k = (kind, i)
        if k not in self._refs:
            self._refs[k] = list(T.references(self.ref, e, kind))
        return self._refs[k]

    def county_records(self) -> dict[str, gs.Block]:
        """The reference's county_manager records, by county title key."""
        if "_counties" not in self._ent:
            try:
                b = gs.locate(self.ref, COUNTIES)
                self._ent["_counties"] = {e.key.decode(): e for e in gs.iter_entries(self.ref, *b.body) if e.key}
            except gs.GamestateError:
                self._ent["_counties"] = {}
        return self._ent["_counties"]

    def title_keys(self) -> dict[int, str]:
        """reference title id -> key."""
        if "_tkeys" not in self._ent:
            self._ent["_tkeys"] = {i: (k.decode() if (k := T._depth0(self.ref, e, T._KEY)) else "?")
                                   for i, e in self.entries(TITLES).items()}
        return self._ent["_tkeys"]

    def save_title_key(self, save_id: int) -> str:
        if "_skeys" not in self._ent:
            self._ent["_skeys"] = {i: k.decode() for k, i in T.keyed(self.save, TITLES).items()}
        return self._ent["_skeys"].get(save_id, "")

    def output_title_key(self, out_id: int) -> str:
        """The key of a title by its id in the output: a campaign title's own key, else the key of the reference
        title that translates to that id (a copied title)."""
        k = self.save_title_key(out_id)
        if k:
            return k
        if "_okeys" not in self._ent:
            m = self.tr.spaces["title"]
            self._ent["_okeys"] = {m.translate(r): key for r, key in self.title_keys().items()}
        return self._ent["_okeys"].get(out_id, "")

    def holy_order_titles(self) -> dict[int, tuple[int | None, list[int]]]:
        """reference holy order id -> (its own title, the titles it leases)."""
        out = {}
        for i, e in self.entries("holy_orders/holy_orders").items():
            own, leased = None, []
            for path, sp, v in self.references("holy_orders/holy_orders", i, e):
                if path == "title":
                    own = v
                elif path == "titles/*":
                    leased.append(v)
            out[i] = (own, leased)
        return out

    def title_holders(self, titles) -> dict[int, int]:
        """reference title id -> its holder (a reference character id), for the given titles."""
        out = {}
        view = self.ref_titles()
        for t in titles:
            h = view.holder(t)
            if h is not None and h != T.NONE:
                out[t] = h
        return out

    def people_closure(self, holders: set[int]) -> dict[str, set[int]]:
        """The people a set of rulers brings (design R16): the rulers, their courtiers (employer = a ruler), and
        the close family of both, one hop, living or dead (spouses, children, real father, and parents found
        through the parents' child lists). Joined (history) characters are left to the campaign by ``add``."""
        employer: dict[int, list[int]] = defaultdict(list)
        parents: dict[int, list[int]] = defaultdict(list)
        for kind in CHARACTER_KINDS:
            for i, e in self.entries(kind).items():
                for path, _, v in self.references(kind, i, e):
                    if path in ("court_data/employer", "court_data/host"):     # courtiers, and guests at court
                        employer[v].append(i)
                    elif path == "family_data/child/*":
                        parents[v].append(i)
        rulers = {h for h in holders if self.character(h) is not None}
        courtiers = {c for h in rulers for c in employer[h]} - rulers
        core = rulers | courtiers
        family = set()
        for x in core:
            kind, e = self.character(x)
            family |= {v for path, _, v in self.references(kind, x, e) if path in FAMILY}
            family |= set(parents[x])
        family = {f for f in family - core if self.character(f) is not None}
        return {"rulers": rulers, "courtiers": courtiers, "family": family}

    # -- planning -----------------------------------------------------------
    # the plans that read ``self.carry``: a plan asked for before an ``add`` was built on the old carry set
    _CARRY_PLANS = ("_reparent", "_reparent_head", "_orphans", "_redrawn", "_newduchy", "_settle", "_holdings",
                    "_attach", "_duchy_holders", "_moves", "_title_moves", "_moved_titles")

    def add(self, space: str, ids, rule: str) -> None:
        ids = set(ids) - set(self.tr.spaces[space].join)        # a joined object is the campaign's already
        new = ids - self.carry[space]
        self.carry[space] |= ids
        self.report.planned[(rule, space)] += len(ids)
        self._closed = False
        # the director's inference, measured 2026-11-24: R50 asks for redrawn_plan (which builds reparent_plan's
        # cache) before it adds its 29 titles, and the cached plan then skipped the 2 baronies whose new county R50
        # carries (b_gaeta, b_montalcino); recomputed after the add they move. Drop the plans when the set grows.
        if new:
            for k in self._CARRY_PLANS:
                self._ent.pop(k, None)

    def close(self) -> None:
        """Carry what the planned objects need, to a fixpoint."""
        frontier = [(sp, i) for sp in ("character", "title", "province") for i in self.carry[sp]]
        frontier += [("province", p) for p in sorted(self.fill_provinces)]     # their regiments come too
        frontier += [(sp, i) for sp in CARRIED for i in self.carry[sp]]
        seen = set(frontier)

        def forward(frontier):
            while frontier:
                sp, i = frontier.pop()
                got = self._entry(sp, i)
                if got is None:
                    continue
                kind, e = got
                for _, rsp, v in self.references(kind, i, e):
                    if rsp not in CARRIED or v in self.tr.spaces[rsp].join or (rsp, v) in seen:
                        continue
                    if rsp not in CARRIED_FROM_ANY and sp != "character":
                        continue
                    if v in self.entries(CARRIED[rsp]):
                        self.carry[rsp].add(v)
                        seen.add((rsp, v))
                        frontier.append((rsp, v))

        forward(frontier)
        before = {sp: set(ids) for sp, ids in self.carry.items()}
        # owner back-references (R16's closure amended 2026-10-26): an entry that points at a carried owner while
        # nothing points at it comes too, e.g. a copied ruler's men-at-arms (regiment owner=<character>, measured:
        # 3,626 of the reference's 16,519 regiments, every value a living character)
        company_titles: list[int] = []
        for sp, (kind, fld, owner_sp) in OWNED.items():
            join = self.tr.spaces[sp].join
            for i, e in self.entries(kind).items():
                if i in self.carry[sp] or i in join:
                    continue
                text = self.ref[e.start:min(e.end, e.start + 2000)]
                m = re.search(rb"[\n\t]" + fld + rb"=(\d+)", text)
                if not (m and int(m.group(1)) in self.carry[owner_sp]):
                    continue
                self.carry[sp].add(i)
                self.report.owner_carried[sp] += 1
                if sp == "mercenary":           # the company's own x_ title and its regiments come with it
                    t = re.search(rb"[\n\t]title=(\d+)", text)
                    if t:
                        self.carry["title"].add(int(t.group(1)))
                        company_titles.append(int(t.group(1)))
                    r = re.search(rb"[\n\t]regiments=\{([^}]*)\}", text)
                    for rid in (r.group(1).split() if r else []):
                        self.carry["regiment"].add(int(rid))
        # a company's captain holds its x_ title and leads it: carried as R16 carries a ruler (the captain, the
        # court, close family). Without them the title is unheld and every trigger on the company's leader fails
        # (soak 2026-10-26 03:42: "mercenary_company_leader [Failed context switch]" 2,543 in five minutes)
        if company_titles:
            cj = set(self.tr.spaces["character"].join)
            people = self.people_closure(set(self.title_holders(company_titles).values()))
            for group, label in (("rulers", "captain"), ("courtiers", "company court"), ("family", "company family")):
                new = people[group] - cj - self.carry["character"]
                self.carry["character"] |= new
                if new:
                    self.report.owner_carried[label] += len(new)
        # what the owner pass added has forward references of its own (an x_ title's holder, ...): follow them
        added = [(sp, i) for sp, ids in self.carry.items() for i in ids - before.get(sp, set())
                 if sp in ("character", "title", "province") or sp in CARRIED]
        seen.update(added)
        forward(added)
        self.carry["ai"] = {p for p in self.carry["character"] if p in self.entries("ai/ai_strategies")}
        # an object that binds two parties is carried only when both are in the output (a vassal contract
        # carried with its liege but without its vassal binds nobody); the references to it are then dropped
        for sp, fields in REQUIRED.items():
            kind = CARRIED[sp]
            for i in list(self.carry[sp]):
                refs = {p: v for p, rsp, v in self.references(kind, i, self.entries(kind)[i]) if rsp == "character"}
                if not all(f in refs and self.keep("character", refs[f]) for f in fields):
                    self.carry[sp].discard(i)
                    self.report.not_carried[sp] += 1
        # a holy order comes only with its own title and every title it leases: one that leases campaign land
        # would plant the reference's institution in the campaign's world
        join = self.tr.spaces["title"].join
        for i, (own, leased) in self.holy_order_titles().items():
            if i not in self.carry["holy_order"]:
                continue
            ok = own in self.carry["title"] and all(t in self.carry["title"] or (self.expansion_orders and t in join)
                                                    for t in leased)
            if not ok:
                self.carry["holy_order"].discard(i)
                self.report.not_carried["holy_order"] += 1
            elif any(t in join for t in leased):
                self.report.expansion_orders.append(self.title_keys().get(own, str(own)))
        self._closed = True

    def _entry(self, sp: str, i: int):
        if sp == "character":
            return self.character(i)
        kind = {"title": TITLES, "province": "provinces"}.get(sp) or CARRIED.get(sp)
        e = self.entries(kind).get(i) if kind else None
        return (kind, e) if e is not None else None

    # -- step 1c: campaign baronies 1.20 put in another county -------------
    def reparent_plan(self) -> dict[int, tuple[int | None, tuple[str, int] | None, str]]:
        """Campaign baronies whose 1.20 county (the reference's de jure liege) is not their county in the save:
        save barony id -> (save county now, the 1.20 county as ("save", id) or ("ref", id), case). Cases:
        ``unheld barony``, ``same holder`` and ``baron only`` are re-parented (director 2026-10-26 04:45: the
        baron keeps the barony as a vassal of the 1.20 county's holder); ``mixed`` (the holder also holds titles
        outside that county, so two lieges would be needed) and ``county not in output`` are left and named.
        Measured on the engine's re-save: without this, the engine re-seats every such barony under its 1.20
        county and gives it to that county's holder or to no one (145 baronies on the old output)."""
        if "_reparent" in self._ent:
            return self._ent["_reparent"]
        tm = self.tr.spaces["title"]
        to_save = tm.join                                            # reference title id -> save title id
        from_save = {s: r for r, s in to_save.items()}
        head = {}
        sv = self.save_titles()
        for i, e in sv._entries.items():
            k = re.search(rb"\n\t" + gs.TITLE_KEY_PREFIX + rb"key=\"?([\w\-']+)", self.save[e.open:min(e.close, e.open + 4096)])
            head[i] = (k.group(1).decode() if k else "", sv.holder(i), sv.de_jure(i))
        rv = self.ref_titles()
        ref_dj = {r: rv.de_jure(r) for r in rv.ids() if rv.de_jure(r) is not None}

        def county_1_20(s: int) -> tuple[str, int] | None:
            """The 1.20 county of a save barony, in output terms; None when 1.20 does not know the barony."""
            r = from_save.get(s)
            c = ref_dj.get(r) if r is not None else None
            if c is None:
                return None
            return ("save", to_save[c]) if c in to_save else ("ref", c)

        moved = {}
        for s, (k, h, dj) in head.items():
            if not k.startswith("b_"):
                continue
            want = county_1_20(s)
            if want is None or want == ("save", dj):
                continue
            moved[s] = want
        held: dict[int, list[int]] = defaultdict(list)
        for s, (_, h, _) in head.items():
            if h is not None:
                held[h].append(s)
        out = {}
        for s, want in moved.items():
            _, h, dj = head[s]
            if want[0] == "ref" and want[1] not in self.carry["title"]:
                case = "county not in output"
            elif h is None:
                case = "unheld barony"
            elif self.county_holder(want, head) == h:
                case = "same holder"
            elif all(head[t][0].startswith("b_") and (moved.get(t) or ("save", head[t][2])) == want
                     for t in held[h]):
                case = "baron only"
            else:
                case = "mixed"
            # ruling A (director 2026-10-26 13:3x): the game gives a county's capital barony to the county's holder
            # (re-save of e2e_1c4: 11 of 18 such baronies lost, 18 of 18 non-capitals kept), so a lone baron cannot
            # keep a capital; named, like the mixed cases
            if case == "baron only":
                r = from_save.get(s)
                re_ = self.entries(TITLES).get(r) if r is not None else None
                flagged = re_ is not None and bool(re.search(rb"\n\tcapital_barony=yes", self.ref[re_.open:min(
                    re_.close, re_.open + WINDOW_CAPITAL_CHECK)]))
                rc = self.rule_capitals() if flagged else {}
                ck = self.title_keys().get(want[1], "") if want[0] == "ref" else self.save_title_key(want[1])
                case = capital_class(flagged, rc.get(ck) if rc else None, head[s][0])
            # kind (b) (P.7): every held barony 1.21 puts in a carved county moves there with its holder kept (J/L's
            # rule 3); ruling A and "mixed" were written for the 1.20 step and stay there
            if want[0] == "ref" and want[1] in self.carved and case in ("capital", "mixed"):
                case = "carved county"
            out[s] = (dj, want, case)
        self._ent["_reparent"] = out
        self._ent["_reparent_head"] = head
        return out

    def county_holder(self, want: tuple[str, int], head: dict | None = None) -> int | None:
        """The output holder of a 1.20 county given as ("save", id) or ("ref", id), as an output character id."""
        head = head if head is not None else self._ent.get("_reparent_head", {})
        if want[0] == "save":
            return head.get(want[1], (None, None, None))[1]
        if want[1] in self.carved:                                  # kind (b): the row's holder, not the reference's
            return self.carved[want[1]]
        h = self.ref_titles().holder(want[1])
        if h is None or not self.keep("character", h, "holder"):
            return None
        return self.tr.spaces["character"].translate(h)

    def contract_moves(self) -> list[tuple[int, int, int, int]]:
        """Step 1c, baron-only cases: (contract id, contract's save entry start, old liege, new liege) for each
        baron whose contract moves to the 1.20 county's holder (output ids). Measured on the engine's re-save of
        e2e_1c3: moving the contract's ``liege=`` alone is not enough; a liege lists his vassals' contracts in
        ``landed_data/vassal_contracts``, and a contract the new liege does not list is deleted on load."""
        if "_moves" in self._ent:
            return self._ent["_moves"]
        plan = self.reparent_plan()
        head = self._ent["_reparent_head"]
        settled = self.settled_baronies()
        settle = self.settle_plan()
        new_liege = {}
        for row in self.arena_plan():               # unit 4, (i): the promoted baron serves the liege the rule names
            new_liege[row["baron"]] = row["liege"]
        for _k, _cap_s, giver, _got_s, count in self.arena_swaps():   # (i), the swap: the giver serves the count
            new_liege[giver] = count
        for row in self.arena_moves():              # (i), (a) moving the county: the old count serves the winner
            new_liege[row["giver"]] = row["holder"]
        for b, (_, want, case) in plan.items():
            if b in settled:                        # 1c-bis: the county came to the campaign
                c, fate = settled[b]
                d = settle[c]
                if fate in ("vassal", "swap"):          # a swapped capital baron stays the new count's vassal
                    new_liege[head[b][1]] = d["new"]
                elif fate == "count" and (d["branch"].startswith("family") or d.get("settled_by") in ("b", "c")):
                    lt = d["liege_title"]
                    lh = head.get(lt, ("", None, None))[1] if lt is not None else None
                    if lh is not None and lh != head[b][1]:
                        new_liege[head[b][1]] = lh
                continue                            # "landless": the contract is removed, not moved
            if case == "baron only":
                x = self.county_holder(want, head)
                # addendum K: the county's holder after the plans, not the reference's: R15 hands a successor county
                # back to its holder (c_yuanzhou to 33578931: b_yichun's baron served 110904, the reference's count)
                if want[0] == "ref":
                    x = next((h for r, (h, _lg, _c) in self.holdings_plan()["titles"].items() if r == want[1]), x)
                if x is not None and x != head[b][1]:
                    new_liege[head[b][1]] = x
        out = []
        for path in ("vassal_contracts/database", "vassal_contracts/active"):
            try:
                ents = T.entries(self.save, path)
            except T.TranslationError:
                continue
            for i, e in ents:
                body = self.save[e.open:e.close]
                v = re.search(rb"\n\t+vassal=(\d+)", body)
                lg = re.search(rb"\n\t+liege=(\d+)", body)
                if v and lg and int(v.group(1)) in new_liege and int(lg.group(1)) != new_liege[int(v.group(1))]:
                    out.append((i, e.open, int(lg.group(1)), new_liege[int(v.group(1))]))
        self._ent["_moves"] = out
        return out

    # -- step 1c-bis: a moved campaign barony under a copied county ---------
    def _save_chars(self) -> dict[int, gs.Block]:
        if "_save_chars" not in self._ent:
            out = {}
            for sec in CHARACTER_KINDS:
                try:
                    blk = gs.locate(self.save, sec)
                except gs.GamestateError:
                    continue
                for e in gs.iter_entries(self.save, blk.open + 1, blk.close):
                    if e.key is not None and e.key.isdigit():
                        out.setdefault(int(e.key), e)
            self._ent["_save_chars"] = out
        return self._ent["_save_chars"]

    def _family(self) -> callable:
        """The family test (djdarcy 2026-10-26): a character whose house or dynasty is the player's, or whose
        spouse's (current or former) is. ``family_test.py`` also follows descent from the dynasty's founder; the
        save names no founder generically, so that branch is not tested here (both family barons on the founding
        save match by their own house)."""
        chars = self._save_chars()
        hd = {}
        for i, e in T.entries(self.save, "dynasties/dynasty_house"):
            m = re.search(rb"\n\t*dynasty=(\d+)", self.save[e.start:min(e.end, e.start + 2000)])
            hd[i] = int(m.group(1)) if m else None

        def body(c):
            e = chars.get(c)
            return self.save[e.start:e.end] if e is not None else b""

        def kin(c):
            m = re.search(rb"\n\tdynasty_house=(\d+)", body(c))
            h = int(m.group(1)) if m else None
            return h, hd.get(h)

        pm = re.search(rb"currently_played_characters=\{\s*(\d+)", self.save)
        player = int(pm.group(1)) if pm else None
        ph, pd = kin(player) if player is not None else (None, None)

        def spouses(c):
            out = []
            for f in (b"spouse", b"primary_spouse", b"former_spouses"):
                for m in re.finditer(rb"\n\t+" + f + rb"=(?:\{([^}]*)\}|(\d+))", body(c)):
                    out += [int(x) for x in (m.group(1) or m.group(2)).split() if x.isdigit()]
            return out

        def family(c):
            if player is None or (ph is None and pd is None):
                return ""
            for who in [c] + spouses(c):
                h, d = kin(who)
                if (h is not None and h == ph) or (d is not None and d == pd):
                    return "own house or dynasty" if who == c else "spouse's house or dynasty"
            return ""
        return family

    def rule_capitals(self) -> dict[str, str]:
        """county key -> its capital by the rule (settlement_ck3.rule_capitals), from R15's two maps and the save before
        its removals; empty when R14 handed no maps over. The same function R56 writes the flags from."""
        if "_rule_capitals" not in self._ent:
            caps: dict[str, str] = {}
            if self.settle_maps is not None and self.settle_maps[0] is not None:
                from . import settlement_ck3 as SA
                caps = SA.rule_capitals(self.settle_before if self.settle_before is not None else self.save,
                                        self.settle_maps[0], self.settle_maps[1])[0]
            self._ent["_rule_capitals"] = caps
        return self._ent["_rule_capitals"]

    def settle_arenas(self) -> dict:
        """county key -> the settlement rule's arena by land (settlement_ck3.arenas), from R15's two maps and the save
        before R15's removals (unit 4); empty when R14 handed no maps over. Built once per transplant: settle_plan
        (consumer 1) and holdings_plan (consumer 2) read the same arenas."""
        if "_settle_arenas" not in self._ent:
            arenas = {}
            if self.settle_maps is not None and self.settle_maps[0] is not None:
                from . import settlement_ck3 as SA
                before = self.settle_before if self.settle_before is not None else self.save
                arenas = {a.id: a for a in SA.arenas(before, self.settle_maps[0], self.settle_maps[1])}
                # and the inherited ones: an existing county whose capital an earlier update left with another
                # (the director's addendum H, finding 2; c_lxj_fengzhou on the 1.20 path), settled the same way
                for a in SA.arenas(before, self.settle_maps[0], self.settle_maps[1], inherited=True):
                    arenas.setdefault(a.id, a)
            self._ent["_settle_arenas"] = arenas
        return self._ent["_settle_arenas"]

    def arena_plan(self) -> list[dict]:
        """Unit 4, (i), the general arena consumer, its first step: a county the campaign already holds, that no
        other plan touches, whose capital (by the rule) a campaign baron holds. The settlement's (b) or (c) makes
        that baron its count, under the winner (b) or the nearest ruler above who outranks a count (c)
        (c_venaissin: 59988 under 33580778; the director's known answers, 2026-11-27). Taken only where the rule's
        winner is the county's holder in the save, its new holder holds the capital in the save, and the liege it
        names holds a title. Rows: {"county": save id, "key", "baron", "winner", "liege": character,
        "liege_title": save id, "step"}."""
        if "_arena_plan" in self._ent:
            return self._ent["_arena_plan"]
        out: list[dict] = []
        self._ent["_arena_plan"] = out
        sv, save_of = self.save_titles(), self._save_of()
        chars = self._save_chars()

        def primary(c):
            e = chars.get(c)
            m = re.search(rb"\n\t\tdomain=\{\s*(\d+)", self.save[e.start:e.end]) if e is not None else None
            return int(m.group(1)) if m else None

        for k, c, cap, al in self._arena_settled():
            lt = arena_promotion(al, sv.holder(c), sv.holder(save_of[cap.id]), primary, c)
            if lt is not None:
                out.append({"county": c, "key": k, "baron": al.holder, "winner": al.winner, "liege": al.liege,
                            "liege_title": lt, "step": al.step})
        return out

    def _save_of(self) -> dict[str, int]:
        """Title key -> save id, over the transplant's save."""
        if "_save_of" not in self._ent:
            sv = self.save_titles()
            self._ent["_save_of"] = {self.save_title_key(i): i for i in sv.ids()}
        return self._ent["_save_of"]

    def _arena_settled(self) -> list[tuple]:
        """The general arena consumer's population: (key, county save id, the arena's capital part, the allocation)
        for every arena whose county the save holds and no other plan touches (the settling plan's counties, R15's
        kept successors), with a capital the save has. Read once; arena_plan and arena_swaps take their cases from
        it."""
        if "_arena_settled" in self._ent:
            return self._ent["_arena_settled"]
        out: list[tuple] = []
        self._ent["_arena_settled"] = out
        arenas = self.settle_arenas()
        if not arenas:
            return out
        from . import settlement as SR
        sv, save_of = self.save_titles(), self._save_of()
        settled_keys = {self.title_keys().get(c, "") for c in self.settle_plan()}
        kept_keys = {s for row in self.r15_kept for s in row["successors"]}
        for k, a in sorted(arenas.items()):
            c = save_of.get(k)
            if c is None or k in settled_keys or k in kept_keys or sv.holder(c) is None:
                continue
            cap = next((p for p in a.parts if p.required), None)
            if cap is None or cap.id not in save_of:
                continue
            out.append((k, c, cap, SR.settle(a)))
        return out

    def arena_moves(self) -> list[dict]:
        """Unit 4, (i), the general arena consumer, (a) where the county moves: the rule gives the county and its
        capital to its winner, and the old count, who held both, takes the barony the rule offers, as the winner's
        vassal (c_vianden on the 1.20 path). Rows: {"county", "key", "holder": the winner, "giver": the old count,
        "liege_title": the winner's primary title, "swap": (key, capital save id, giver, offered save id, winner)}."""
        if "_arena_moves" in self._ent:
            return self._ent["_arena_moves"]
        out: list[dict] = []
        self._ent["_arena_moves"] = out
        sv, save_of = self.save_titles(), self._save_of()
        chars = self._save_chars()

        def held_by(key):
            s = save_of.get(key)
            return sv.holder(s) if s is not None else None

        def primary(c):
            e = chars.get(c)
            m = re.search(rb"\n\t\tdomain=\{\s*(\d+)", self.save[e.start:e.end]) if e is not None else None
            return int(m.group(1)) if m else None

        for k, c, cap, al in self._arena_settled():
            cap_s = save_of[cap.id]
            got = arena_move(al, sv.holder(c), sv.holder(cap_s), cap.id, held_by)
            if got is None:
                continue
            lt = primary(al.holder)
            out.append({"county": c, "key": k, "holder": al.holder, "giver": sv.holder(c),
                        "liege_title": lt if lt != c else None,
                        "swap": (k, cap_s, sv.holder(c), save_of[got], al.holder)})
        return out

    def arena_swaps(self) -> list[tuple]:
        """Unit 4, (i), the general arena consumer, the swap: a county whose count keeps it by the rule, while
        another holds its capital; the rule's exchange has that holder give the capital to the count and take a
        barony the count holds there (c_viennois, "c barred": 16849651 gives b_vienne to 53601 and takes b_valence;
        the director's known answer, 2026-11-27). Taken only where the rule's holder is the county's holder in the
        save, the exchange's giver holds the capital in the save, and the count holds the barony offered. Rows as
        holdings_plan's swaps: (county key, capital save id, giver, offered save id, count), so one writer serves
        both."""
        if "_arena_swaps" in self._ent:
            return self._ent["_arena_swaps"]
        out: list[tuple] = []
        self._ent["_arena_swaps"] = out
        sv, save_of = self.save_titles(), self._save_of()
        promoted = {row["county"] for row in self.arena_plan()}
        def held_by(key):
            s = save_of.get(key)
            return sv.holder(s) if s is not None else None

        for k, c, cap, al in self._arena_settled():
            if c in promoted:
                continue
            cap_s = save_of[cap.id]
            giver = sv.holder(cap_s)
            got = arena_exchange(al, sv.holder(c), giver, cap.id, held_by)
            if got is not None:
                out.append((k, cap_s, giver, save_of[got], al.holder))
        return out

    def settle_plan(self) -> dict[int, dict]:
        """Step 1c-bis (transplant DWP 16:45 addendum; director rulings 2026-10-26 17:3x). For each COPIED county
        a moved campaign barony belongs to in 1.20: the county goes to the campaign. A baron of the player's
        family is promoted to its count; otherwise the holder of the barony's old county takes it and the baron
        stays his vassal (a baron who IS the old count simply gains the county). A capital barony goes with the
        county: a carried capital held by the displaced ruler, or a campaign capital whose baron is not the new
        count (that baron becomes landless at the new count's court: no built barony is free in these counties).
        The displaced copied ruler loses the county; landless if he holds nothing else, at the new holder's
        court. Copied barons in the county stay barons, vassals of the new holder.
        ref county id -> {"new", "branch", "liege_title", "x", "baronies": {save barony: fate}, "capital",
        "carried_vassals"}."""
        if "_settle" in self._ent:
            return self._ent["_settle"]
        plan = self.reparent_plan()
        head = self._ent["_reparent_head"]
        tm, cm = self.tr.spaces["title"], self.tr.spaces["character"]
        family = self._family()
        sv = self.save_titles()
        sdf = {i: sv.de_facto(i) for i in sv.ids() if sv.de_facto(i) is not None}
        chars = self._save_chars()

        def primary(c):
            e = chars.get(c)
            m = re.search(rb"\n\t\tdomain=\{\s*(\d+)", self.save[e.start:e.end]) if e is not None else None
            return int(m.group(1)) if m else None

        def liege_title(w):
            """The de facto liege title of a county a campaign lord takes: his primary title when it outranks a
            county, else his primary county's own de facto liege (a count's new county sits where his old one does)."""
            p = primary(w)
            if p is None:
                return None
            return sdf.get(p) if self.save_title_key(p)[:2] in ("c_", "b_") else p

        rv = self.ref_titles()
        ref_field = {r: (rv.de_jure(r), rv.holder(r), rv.capital_barony(r)) for r in rv.ids()}
        # unit 4, consumer (1): the settlement rule's arenas by land, from R15's two maps; a county whose capital's
        # baron this plan would leave landless takes the rule's ladder instead (see the loop)
        arenas = self.settle_arenas()
        kept_for = {s: row["holder"] for row in self.r15_kept for s in row["successors"]}   # successor key -> holder
        stepped_aside: list[str] = []
        self._ent["_settle_stepped_aside"] = stepped_aside
        by_county: dict[int, list[int]] = defaultdict(list)
        for s, (old, want, case) in plan.items():
            if want[0] != "ref" or want[1] not in self.carry["title"] or case not in ("baron only", "capital",
                                                                                      "mixed"):
                continue
            if want[1] in self.carved:                  # kind (b): the rows give carved counties (ruling (ii), P.4)
                continue
            if self.county_holder(want, head) is None:
                continue
            by_county[want[1]].append(s)
        from . import settlement as SR

        def row(c, x, new, branch, liege, fates, olds, settled_by, settle_note, swaps):
            """A settled county's row: the carried capital the displaced copied ruler held, his copied vassals'
            contracts (to the new holder), and the baronies of the county he keeps."""
            cap_ref = next((r for r, (dj, hh, cap) in ref_field.items() if dj == c and cap), None)
            carried_cap = cap_ref if cap_ref is not None and cap_ref not in tm.join and \
                ref_field[cap_ref][1] == x else None
            # copied barons of the county other than the displaced ruler: their contracts go to the new holder
            vassals = {ref_field[r][1] for r, (dj, hh, cap) in ref_field.items()
                       if dj == c and hh is not None and hh != x and r not in tm.join}
            contracts = []
            for i in self.carry["vassal_contract"]:
                b = self.ref[self.entries(CARRIED["vassal_contract"])[i].start:
                             self.entries(CARRIED["vassal_contract"])[i].end]
                v = re.search(rb"\n\t+vassal=(\d+)", b)
                lg = re.search(rb"\n\t+liege=(\d+)", b)
                if v and lg and int(v.group(1)) in vassals and int(lg.group(1)) == x:
                    contracts.append(i)
            # the displaced ruler's own other baronies in the county stay his (director 2026-10-26 18:0x: the game
            # leaves them with him on load; "we keep the new players"); named
            x_kept = sorted(r for r, (dj, hh, cap) in ref_field.items()
                            if dj == c and hh == x and r != carried_cap and r not in tm.join)
            return {"new": new, "branch": branch, "liege_title": liege, "x": x, "baronies": fates,
                    "capital": carried_cap, "carried_contracts": sorted(contracts), "x_kept": x_kept,
                    "old_county": next(iter(olds)) if len(olds) == 1 else None,
                    "settled_by": settled_by, "settle_note": settle_note, "swaps": swaps}

        out = {}
        for c, baronies in sorted(by_county.items()):
            x = ref_field[c][1]
            barons = {s: head[s][1] for s in baronies}
            olds = {plan[s][0] for s in baronies}
            old_counts = {head[o][1] for o in olds if o is not None}
            fam = [h for s, h in sorted(barons.items()) if family(h)]
            capital_save = next((s for s in baronies if ref_field.get(self._ref_of(s), (0, 0, False))[2]), None)
            if fam:
                # the family baron holding the capital first, else the first by barony
                new = barons[capital_save] if capital_save is not None and barons[capital_save] in fam else fam[0]
                branch = f"family baron promoted ({family(new)})"
                h = next(iter(old_counts)) if len(old_counts) == 1 else None
                p = primary(h) if h is not None else None
                liege = p if p is not None and head.get(p, ("",))[0][:1] in ("d", "k", "e") else \
                    sdf.get(next(iter(olds)) if len(olds) == 1 else None)
            elif len(old_counts) == 1:
                new = next(iter(old_counts))
                branch = "the old count takes it" + (" (a moved barony of his own came too)"
                                                     if new in barons.values() else "")
                liege = sdf.get(next(iter(olds)))
            else:
                # several old counts (unit 4 (3), c_verdun: b_verdun from c_bar, 50042's, and b_grandpre from
                # c_rethel, 16837032's): the settlement rule's winner, when he is one of them, takes the plan's count;
                # the ladder below then makes the capital's baron count under him (b) or raises him (c). Otherwise
                # left as 1c names it, as before.
                win = settle_winner(arenas, self.title_keys().get(c, ""))
                if win is None or win not in old_counts:
                    continue
                new = win
                branch = "the settlement's winner among the old counts"
                liege = sdf.get(next(o for o in olds if o is not None and head[o][1] == new))
            # the director (2026-11-28, the settlement DWP addendum O): where the rule says another campaign lord won
            # the county, the c_bogen / c_echternach ruling (carved_won: he wins on more than the capital's land
            # alone, and nobody holds fewer of its parts) gives it to him; the plan's count keeps what he held there
            # as he holds it ("liege": his contract stays, so his own realm does not move under the winner)
            plan_count, won_over = new, settle_won_over(arenas, self.title_keys().get(c, ""), new, chars)
            if won_over is not None:
                new, why = won_over
                branch = f"the settlement's won ({why}): the rule's winner over this plan's count {plan_count}"
                liege = liege_title(new)
            fates = {}
            for s, h in barons.items():
                if h == new:
                    fates[s] = "count"
                elif won_over is not None:          # nobody loses a part (carved_won's second condition)
                    fates[s] = "liege" if h == plan_count else "vassal"
                elif s == capital_save:
                    fates[s] = "landless"
                else:
                    fates[s] = "vassal"
            # unit 4, consumer (1a): the settlement rule's ladder (the settlement DWP, addendum G) for the capital's
            # baron instead of "landless at the new count's court" (E45: the route's 31 dropped contracts). Taken only
            # where the rule agrees with this plan on the contest (its winner is this plan's count) and on the
            # capital (its required part's holder is this baron); anything else stays as it was and is named.
            # (b): the baron becomes count, his liege the winner; (c): count under the nearest ruler above who
            # outranks a count. The winner keeps any barony of his in the county ("liege": his contract stays).
            # The swap (a) is consumer (1b).
            settled_by, settle_note, swaps = None, None, {}
            if won_over is not None:
                e = chars.get(plan_count)
                m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.save[e.start:e.end]) if e is not None else None
                kept = [k for k in (self.save_title_key(int(t)) for t in (m.group(1).split() if m else []))
                        if k[:2] in ("c_", "d_", "k_", "e_")]
                settled_by = "won"
                settle_note = f"{plan_count} keeps his titles from before the update: {', '.join(kept) or 'none'}"
            ckey = self.title_keys().get(c, "")
            if capital_save is not None and fates.get(capital_save) == "landless" and arenas and ckey not in arenas:
                settle_note = "the settlement rule has no arena by land for this county; the capital's baron is left " \
                              "as before"
            if capital_save is not None and fates.get(capital_save) == "landless" and ckey in arenas:
                from . import settlement as SR
                cap_baron = barons[capital_save]
                al = SR.settle(arenas[ckey])
                taken, settle_note = capital_baron_ladder(al, new, cap_baron, primary)
                rule_cap = next((p.id for p in arenas[ckey].parts if p.required), None)
                if rule_cap is not None and rule_cap != head[capital_save][0] and al.step in ("won", "one"):
                    # E51 (addendum N): the county's capital is another barony, the campaign's by land, and the rule
                    # needs no hand-over; this baron's barony is no capital, so he keeps it as the count's vassal
                    # (c_jiuquan: b_dongting is the count's own; c_yuanzhou: b_pingxiang, the land of b_maowun)
                    fates[capital_save], settled_by = "vassal", "kept"
                    if al.holder != new and kept_for.get(ckey) == al.holder:
                        # capital first (the director, 2026-11-27): the rule gives the county outright to the holder
                        # of its capital, and he is the removed title's holder R15 kept it for; this plan does not
                        # pre-empt him with another count: holdings_plan hands the county back (c_yuanzhou: b_pingxiang
                        # is the land of b_maowun, c_maowun's capital, 33578931's)
                        stepped_aside.append(ckey)
                        continue
                    if al.holder != new:
                        settle_note = (f"the settlement gives the county to {al.holder}, who holds its capital "
                                       f"{rule_cap}; this plan's count is {new}")
                if al.step == "a":                      # consumer (1b): the swap inside the county
                    by_key = {v[0]: k for k, v in head.items()}
                    got, settle_note = capital_baron_swap(
                        al, new, cap_baron, head[capital_save][0],
                        lambda key: head[by_key[key]][1] if key in by_key else None)
                    if got is not None:
                        fates[capital_save], settled_by = "swap", "a"
                        swaps[capital_save] = by_key[got]
                if taken is not None:
                    winner, (new, liege, settled_by) = new, taken
                    branch = (f"the settlement's ({settled_by}): the capital's baron made count under "
                              f"{'the winner' if settled_by == 'b' else 'the nearest ruler above'}")
                    fates = {s: ("count" if h == new else "liege" if h == winner else "vassal")
                             for s, h in barons.items()}
            out[c] = row(c, x, new, branch, liege, fates, olds, settled_by, settle_note, swaps)
        # unit 4 (4), the route's "won" (the director, 2026-11-28; djdarcy "all of them", addendum I): a copied county
        # no campaign barony was moved into, which the settlement rule gives "won" to a campaign lord by the land his
        # realm controlled; the displaced copied ruler is handled as above (loses the county; landless -> the new
        # holder's court)
        for c in sorted(self.carry["title"]):
            ckey = self.title_keys().get(c, "")
            if c in out or c in self.carved or not ckey.startswith("c_") or not arenas or ckey not in arenas:
                continue
            if ckey in kept_for:
                continue        # a removed title's successor R15 keeps for its holder (c_soana: Cnes; c_segni: Flann)
            x = ref_field.get(c, (None, None, None))[1]
            if x is None:
                continue
            ref_out = self.tr.spaces["character"].translate(x) if self.keep("character", x, "holder") else None
            won = arena_won(SR.settle(arenas[ckey]), chars, ref_out)
            if won is None:
                continue
            out[c] = row(c, x, won, "the settlement's won: the land his realm controlled", liege_title(won), {},
                         set(), "won", None, {})
        self._ent["_settle"] = out
        return out

    def holdings_plan(self) -> dict:
        """djdarcy 2026-10-27 (~06:30): "any titles that were in play that are still existent in the game that were
        present in our original game should be upgraded if possible so the correct holder still has their title."
        For each held title R15 removed because 1.20 split or redrew its land (``self.r15_kept``), its successors
        -- carried from the reference -- go to the campaign holder instead of the reference's holder, with the
        county's capital barony when the displaced ruler held it. Lieges follow the game's convention (see
        ``_primary_first``): the holder's primary is his highest title; a title below it takes the primary as de
        facto liege, a title at or above it takes the primary's own liege; a barony keeps its county. The displaced
        ruler's vassal contracts for land under a regained title move to the holder; a displaced ruler left with
        nothing joins the holder's court. The holder's own titles whose liege R15 stripped point at his primary.
        Returns {"titles": {ref id: (holder, liege out id | None, set_liege)}, "x_drop": {ref char: {out ids}},
        "x_new": {ref char: holder}, "contracts": {ref contract: (holder, ref char)}, "holders": {holder:
        {"dom_add": [out ids], "liege_fix": {save title: out liege | None}}}}."""
        if "_holdings" in self._ent:
            return self._ent["_holdings"]
        out = {"titles": {}, "x_drop": defaultdict(set), "x_new": {}, "contracts": {}, "holders": {},
               "repoint": {}, "contract_moves": {}, "relinked": []}
        self._ent["_holdings"] = out
        if not self.r15_kept:
            return out
        tm = self.tr.spaces["title"]
        keys = self.title_keys()
        by_key = {k: i for i, k in keys.items()}
        settled = set(self.settle_plan())
        rv = self.ref_titles()                     # ref title -> (de jure, holder, capital barony?, de facto)
        ref = {r: (rv.de_jure(r), rv.holder(r), rv.capital_barony(r), rv.de_facto(r)) for r in rv.ids()}
        claims, src = defaultdict(set), {}
        for row in self.r15_kept:
            for s in row["successors"]:
                r = by_key.get(s)
                why = ("not in the reference" if r is None else "not carried" if r not in self.carry["title"]
                       else "settled by the redrawn-county rule" if r in settled else None)
                if why == "settled by the redrawn-county rule":   # the ledger: settle_plan pre-empts the held title
                    sp = self.settle_plan()[r]
                    self.claims.claim("holder", s, sp["new"], "settle_plan", "the 1.20 step's settled county",
                                      wins="first")
                    self.claims.claim("holder", s, row["holder"], "holdings_plan",
                                      f"R15's held titles, from {row['key']}", wins="first")
                if why:
                    self.report.kept_skipped.append({"title": s, "from": row["key"], "why": why})
                    continue
                claims[r].add(row["holder"])
                src.setdefault(r, row)
        regained: dict[int, int] = {}
        for r, hs in claims.items():
            if len(hs) > 1:
                for h in sorted(hs):                    # the ledger: every claimant named; none wins (skipped)
                    self.claims.claim("holder", keys[r], h, "holdings_plan", f"R15's held titles, from "
                                      f"{src[r]['key']}", wins="none: skipped, the reference's holder stays")
                self.report.kept_skipped.append({"title": keys[r], "from": src[r]["key"],
                                                 "why": f"claimed by {len(hs)} campaign holders"})
                continue
            regained[r] = next(iter(hs))
        # unit 4, consumer (2): the settlement rule for each successor county with an arena. (b)/(c): the county goes
        # to the holder of its capital, under the liege the rule names (forced below, in place of the contract walk);
        # (a): the plan's holder keeps it and swaps baronies with the capital's baron (written on the save side)
        forced: dict[int, int] = {}                   # new holder -> the liege the rule names
        out["swaps"] = []                             # (county key, capital save id, baron, offered save id, holder)
        out["ladder_capitals"] = set()                # campaign capitals whose holder the ladder made the count
        arenas = self.settle_arenas()
        if arenas:
            from . import settlement as SR
            save_of = {self.save_title_key(i): i for i in self.save_titles().ids()}
            sholder = self.save_titles().holder
            for r, h in sorted(regained.items()):
                k = keys[r]
                if not k.startswith("c_") or k not in arenas:
                    continue
                a = arenas[k]
                cap = next((p for p in a.parts if p.required), None)
                al = SR.settle(a)
                if al.step == "a":
                    continue                          # the swap: after the capital loop below
                taken, note = successor_ladder(al, h, cap.holder if cap is not None else None)
                if taken is not None:
                    regained[r], forced[taken[0]] = taken[0], taken[1]
                    if cap is not None and cap.id in save_of:
                        # a successor county takes its capital barony with it: its holder is now the count, so the
                        # barony is re-parented by the one list of moves (title_moves, "1c"), not left for the game
                        # (c_gaeta on the 1.20 path: b_gaeta stayed de jure under c_capua, 2026-11-27)
                        out["ladder_capitals"].add(save_of[cap.id])
                    out["relinked"].append({"holder": taken[0], "title": k, "liege": None, "why": (
                        f"the settlement's ({taken[2]}): the county goes to its capital's holder under {taken[1]}, "
                        f"not whole to {h} (from {src[r]['key']})")})
                elif note:
                    self.report.kept_skipped.append({"title": k, "from": src[r]["key"], "why": note})
        for r, h in list(regained.items()):         # a count holds his county's capital barony
            if keys[r].startswith("c_"):
                cap = next((c for c, f in ref.items() if f[0] == r and f[2]), None)
                if cap is not None and cap not in regained and cap in self.carry["title"] and cap not in settled \
                        and ref[cap][1] == ref[r][1]:
                    regained[cap], src[cap] = h, src[r]
        # consumer (2), (a): the swap, after the loop above, since the barony the settlement offers may be a carried
        # reference barony that loop just gave the count (c_soana: b_orbetello, the reference's capital, while the
        # campaign's flagged capital b_soana stays the capital by E47 and is the baron's). The capital (a campaign
        # barony) goes to the count on the save side; the offered barony goes to the baron: on the save side when it is
        # a campaign barony, by its plan holder when it is carried
        if arenas:
            for r, h in sorted(regained.items()):
                k = keys[r]
                if not k.startswith("c_") or k not in arenas:
                    continue
                a = arenas[k]
                cap = next((p for p in a.parts if p.required), None)
                al = SR.settle(a)
                if al.step != "a" or cap is None or cap.holder in (None, h):
                    continue
                # consumer (2b): a capital R15 removed and holdings_plan hands back to its baron (a held barony that
                # moved county: c_soana's b_soana, c_segni's b_segni) is swapped in ``regained`` itself
                cap_ref = by_key.get(cap.id)
                carried_cap = cap.id not in save_of and cap_ref in regained and regained[cap_ref] == cap.holder
                if not carried_cap and (cap.id not in save_of or sholder(save_of[cap.id]) != cap.holder):
                    # named, never silent: the swap is done only with the capital as a campaign barony its baron holds
                    # (consumer 2b reads the carried case: c_soana, c_segni on the founding campaign)
                    self.report.kept_skipped.append({"title": k, "from": src[r]["key"], "why": (
                        f"the settlement's (a) not taken: the capital {cap.id} is "
                        f"{'not a campaign barony here (carried)' if cap.id not in save_of else 'held by ' + str(sholder(save_of[cap.id]))}"
                        f", not by the baron {cap.holder}")})
                    continue

                def offered(key):
                    if key in save_of:
                        return sholder(save_of[key])
                    return regained.get(by_key.get(key))
                got, note = capital_baron_swap(al, h, cap.holder, cap.id, offered)
                if got is None:
                    if note:
                        self.report.kept_skipped.append({"title": k, "from": src[r]["key"], "why": note})
                    continue
                cap_s = None
                if carried_cap:
                    regained[cap_ref] = h                       # the carried capital: the count holds it
                else:
                    cap_s = save_of[cap.id]
                if got in save_of:
                    out["swaps"].append((k, cap_s, cap.holder, save_of[got], h))
                else:
                    regained[by_key[got]] = cap.holder          # the carried barony: the baron holds it
                    out["swaps"].append((k, cap_s, cap.holder, None, h))
        chars = self._save_chars()
        sv = self.save_titles()
        sdf: dict[int, int | None] = {i: sv.de_facto(i) for i in sv.ids()}
        sdh: dict[int, int | None] = {i: sv.holder(i) for i in sv.ids()}     # save title -> its holder
        save_id_of = {self.save_title_key(i): i for i in sdf}
        svc: dict[int, tuple[int, int, str]] = {}                # vassal (save char) -> (contract, liege, section)
        for path in ("vassal_contracts/active", "vassal_contracts/database"):
            try:
                for i, e in T.entries(self.save, path):
                    b = self.save[e.open:e.close]
                    v, lg = re.search(rb"\n\t+vassal=(\d+)", b), re.search(rb"\n\t+liege=(\d+)", b)
                    if v and lg:
                        svc.setdefault(int(v.group(1)), (i, int(lg.group(1)), path))
            except T.TranslationError:
                continue
        for _k, _cap_s, baron, _got_s, holder in out["swaps"]:    # consumer (2), (a): the baron serves the count
            ct = svc.get(baron)
            if ct is not None and ct[1] != holder:
                out["contract_moves"][ct[0]] = (ct[1], holder, ct[2])
        settle = self.settle_plan()
        rank = lambda k: TIER_RANK.get(k[:1], 0)                 # noqa: E731
        by_holder: dict[int, list[int]] = defaultdict(list)
        for r, h in regained.items():
            by_holder[h].append(r)
        info: dict[int, dict] = {}                               # holder -> his realm after the hand-back
        for h, rs in sorted(by_holder.items()):
            e = chars.get(h)
            dom = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.save[e.start:e.end]) if e is not None else None
            existing = [int(x) for x in dom.group(1).split()] if dom else []
            order = {r: (src[r]["successors"].index(keys[r]) if keys[r] in src[r]["successors"] else 99) for r in rs}
            rs = sorted(rs, key=lambda r: (-rank(keys[r]), order[r], r))
            items = [("save", s, self.save_title_key(s)) for s in existing] + [("ref", r, keys[r]) for r in rs]
            top = max(rank(k) for _, _, k in items)
            prim = next(it for it in items if rank(it[2]) == top)
            info[h] = {"rs": rs, "existing": existing, "top": top, "prim": prim, "prim_key": prim[2],
                       "prim_out": prim[1] if prim[0] == "save" else tm.translate(prim[1])}

        def primary_of(c: int) -> tuple[int | None, str]:
            """A campaign character's primary title after the hand-back: (output id, key)."""
            if c in info:
                return info[c]["prim_out"], info[c]["prim_key"]
            ce = chars.get(c)
            d = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.save[ce.start:ce.end]) if ce is not None else None
            first = int(d.group(1).split()[0]) if d and d.group(1).split() else None
            return (first, self.save_title_key(first)) if first is not None else (None, "")

        def final_holder(r: int) -> int | None:
            """Who holds a reference title after the plans, when that is a campaign character (else None)."""
            if r in regained:
                return regained[r]
            if r in settle:
                return settle[r]["new"]
            j = tm.join.get(r)
            return sdh.get(j) if j is not None else None

        for h, d in info.items():
            rs, existing, top, prim, prim_out = d["rs"], d["existing"], d["top"], d["prim"], d["prim_out"]
            rows = sorted({row["key"]: row for row in (src[r] for r in rs)}.values(), key=lambda row: -rank(row["key"]))
            fallback = next((save_id_of[row["old_liege_key"]] for row in rows
                             if row["old_liege_key"] in save_id_of), None)
            if prim[0] == "save":
                plg = sdf.get(prim[1]) if sdf.get(prim[1]) is not None else fallback
            else:
                old = existing[0] if existing else None
                plg = sdf[old] if old is not None and sdf.get(old) is not None else fallback
            # the realm must agree with the contract (play5 2026-10-27: a count handed his county back with no liege
            # while his contract still bound him, and a baron under a county now held by another, crashed 989.1.1):
            # a ruler bound by a contract takes a title of that liege as his primary's liege; a baron's contract
            # follows his county's holder, since a barony's liege is always its county
            ct = svc.get(h)
            # also when his liege's title ranks no higher than his new one (Folco: his barony's liege is Francois's
            # county, so plg agreed with the contract and the walk below never ran, 2026-11-25)
            low = plg is not None and rank(self.save_title_key(plg) or keys.get(plg, "")) <= top
            if h in forced:
                # consumer (2): the settlement names his liege (the winner, or the nearest ruler above who outranks a
                # count); his primary takes that liege's primary, and his contract moves to him
                lp, lk = primary_of(forced[h])
                if lp is not None:
                    plg = lp
                    if ct is not None and ct[1] != forced[h]:
                        out["contract_moves"][ct[0]] = (ct[1], forced[h], ct[2])
                    out["relinked"].append({"holder": h, "title": prim[2], "liege": lk,
                                            "why": "the liege the settlement names"})
            elif ct is not None and top > TIER_RANK["b"] and (plg is None or sdh.get(plg) != ct[1] or low):
                # the nearest ruler above him whose rank is above his new title's (the director, P.4: a count cannot
                # serve a count, 0 such on any save read): his contract's liege, else that liege's liege, and so on;
                # when it is not his own liege, his contract moves with it, so the realm agrees with the contract
                lg, seen, found = ct[1], set(), None
                while lg is not None and lg not in seen:
                    seen.add(lg)
                    lp, lk = primary_of(lg)
                    if lp is not None and rank(lk) > top:
                        found = (lg, lp, lk)
                        break
                    nxt = svc.get(lg)
                    lg = nxt[1] if nxt is not None else None
                if found is not None:
                    lg, lp, lk = found
                    out["relinked"].append({"holder": h, "title": prim[2], "liege": lk,
                                            "why": "his contract's liege" if lg == ct[1]
                                            else f"his contract's liege {ct[1]} ranks no higher; the next above"})
                    plg = lp
                    if lg != ct[1]:
                        out["contract_moves"][ct[0]] = (ct[1], lg, ct[2])
                else:
                    self.report.kept_skipped.append({"title": prim[2], "from": src[rs[0]]["key"],
                                                     "why": f"contract liege {ct[1]} holds nothing above it"})
            if ct is not None and top == TIER_RANK["b"] and prim[0] == "ref" and ref[prim[1]][0] is not None:
                ch = final_holder(ref[prim[1]][0])
                if ch is not None and ch not in (ct[1], h):
                    out["contract_moves"][ct[0]] = (ct[1], ch, ct[2])
                    out["relinked"].append({"holder": h, "title": prim[2], "liege": keys.get(ref[prim[1]][0]),
                                            "why": f"contract moved from {ct[1]} to the county's holder {ch}"})
                elif ch is None:
                    self.report.kept_skipped.append({"title": prim[2], "from": src[rs[0]]["key"],
                                                     "why": "its county's holder is not a campaign character"})
            liege_for = lambda k: prim_out if rank(k) < top else plg      # noqa: E731
            for r in rs:
                if keys[r].startswith("b_"):
                    out["titles"][r] = (h, None, False)
                else:
                    out["titles"][r] = (h, plg if (prim[0] == "ref" and r == prim[1]) else liege_for(keys[r]), True)
                x = ref[r][1]
                if x is not None and x in self.carry["character"]:
                    out["x_drop"][x].add(tm.translate(r))
                    out["x_new"].setdefault(x, h)
                self.report.kept_by_holder.append({
                    "title": keys[r], "from": src[r]["key"], "holder": h,
                    "displaced": self.tr.spaces["character"].translate(x) if x is not None else None,
                    "liege": None if out["titles"][r][1] is None else self.output_title_key(out["titles"][r][1])})
            fix = {}
            for s in existing:
                k = self.save_title_key(s)
                if k.startswith("b_"):
                    continue
                if prim[0] == "save" and s == prim[1]:
                    if sdf.get(s) is None and plg is not None:
                        fix[s] = plg                    # his primary lost its liege to R15
                    continue
                want = liege_for(k)
                if want is not None and (sdf.get(s) is None or (prim[0] == "ref" and s == (existing[0] if existing
                                                                                         else None))):
                    fix[s] = want                       # stripped by R15, or his old primary under the new one
            out["holders"][h] = {"dom_add": [tm.translate(r) for r in rs], "liege_fix": fix}
        # the displaced ruler's vassals under a regained title: their contracts move to the holder
        regained_from: dict[int, dict[int, int]] = defaultdict(dict)      # ref char -> {ref title: holder}
        for r, h in regained.items():
            if ref[r][1] is not None:
                regained_from[ref[r][1]][r] = h
        titles_of: dict[int, list[int]] = defaultdict(list)
        for t, f in ref.items():
            if f[1] is not None:
                titles_of[f[1]].append(t)
        vc = self.entries(CARRIED["vassal_contract"]) if self.carry["vassal_contract"] else {}
        for i in sorted(self.carry["vassal_contract"]):
            b = self.ref[vc[i].start:vc[i].end]
            v, lg = re.search(rb"\n\t+vassal=(\d+)", b), re.search(rb"\n\t+liege=(\d+)", b)
            if not (v and lg) or int(lg.group(1)) not in regained_from:
                continue
            got = regained_from[int(lg.group(1))]
            h = next((got[ref[t][3]] for t in titles_of.get(int(v.group(1)), []) if ref[t][3] in got), None)
            if h is not None:
                out["contracts"][i] = (h, int(lg.group(1)))
        # the displaced ruler keeps the titles he still has, but one whose de facto liege was a title of his now
        # handed back would make him a vassal of its new holder with no contract (play5: c_tiande under d_langshan):
        # it takes the liege above, past every handed-back title, so his own contract still describes him
        for x in sorted(out["x_drop"]):
            for t in titles_of.get(x, []):
                lg = ref[t][3]
                if t in regained or t in settle or lg not in regained or t not in self.carry["title"] \
                        or keys.get(t, "").startswith("b_"):
                    continue
                while lg is not None and lg in regained:
                    lg = ref[lg][3]
                if lg is not None and not (lg in self.carry["title"] or lg in tm.join):
                    lg = None
                out["repoint"][t] = tm.translate(lg) if lg is not None else None
                out["relinked"].append({"holder": self.tr.spaces["character"].translate(x), "title": keys.get(t),
                                        "liege": keys.get(lg) if lg is not None else None,
                                        "why": "its liege title was handed back"})
        self.report.kept_relinked = out["relinked"]
        return out

    def attach_plan(self) -> dict:
        """Where a copied ruler's lands put him (djdarcy 2026-11-05, transplant DWP addenda 13:07 to 13:50).

        1. A ruler whose capital county, or most of whose counties, 1.20 carved from land the player's realm held
           joins the player's realm: his liege is the campaign ruler who controlled that land, the nearest one
           above count tier over his capital's land (else over the land most of his counties came from).
        2. Otherwise 1.20's placement stands: where his 1.20 liege is a title the campaign holds, he becomes the
           vassal of its campaign holder, unless that title is in the player's realm while his land was not (the
           player gains no one he never controlled: he stays independent, as Ruling 3 left him).
        3. A ruler whose highest title is not below his would-be liege's primary keeps 1.20's placement.
        Titles R15's hand-back or the redrawn-county rule give to the campaign are not his, and are left out.

        Returns {"rulers": {ref char: row}, "titles": {ref title: out liege title}, "contracts": {ref contract:
        liege}, "create": {ref char: (liege, contract_group)}, "old_drop": {ref char: {out contract ids}}}."""
        if "_attach" in self._ent:
            return self._ent["_attach"]
        out = {"rulers": {}, "titles": {}, "contracts": {}, "create": {}, "old_drop": defaultdict(set)}
        self._ent["_attach"] = out
        tm, km = self.tr.spaces["title"], self.tr.spaces["vassal_contract"]
        keys = self.title_keys()
        rank = lambda k: TIER_RANK.get(k[:1], 0)                 # noqa: E731
        ref, rcap = {}, {}                                        # ref title -> (de jure, holder, de facto); seat
        for r, e in self.entries(TITLES).items():
            b = self.ref[e.open:min(e.close, e.open + 4096)]
            ref[r] = tuple(int(m.group(1)) if (m := re.search(rb"\n\t" + f + rb"=(\d+)", b)) else None
                           for f in (b"de_jure_liege", b"holder", b"de_facto_liege"))
            m = re.search(rb"\n\tcapital=(\d+)", b)
            if m:
                rcap[r] = int(m.group(1))
        sv = {}                                                   # save title -> (de jure, holder, de facto)
        for i, e in T.entries(self.save, TITLES):
            b = self.save[e.open:min(e.close, e.open + 4096)]
            sv[i] = tuple(int(m.group(1)) if (m := re.search(rb"\n\t" + f + rb"=(\d+)", b)) else None
                          for f in (b"de_jure_liege", b"holder", b"de_facto_liege"))
        pm = re.search(rb"currently_played_characters=\{\s*(\d+)", self.save)
        player = int(pm.group(1)) if pm else None

        def chain(i):
            seen, k, up = {i}, sv.get(i, (None,) * 3)[2], []
            while k is not None and k not in seen:
                up.append(k)
                seen.add(k)
                k = sv.get(k, (None,) * 3)[2]
            return up

        def players(i):                                      # the title's realm is the player's
            top = (chain(i) or [i])[-1]
            return player is not None and sv.get(top, (None,) * 3)[1] == player

        def land_liege(c):                                   # nearest title above count tier over a save county
            return next((k for k in chain(c) if rank(self.save_title_key(k)) > TIER_RANK["c"]), None)

        chars = self._save_chars()

        def primary(c):                                      # a campaign character's primary title (save id)
            e = chars.get(c)
            d = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.save[e.start:e.end]) if e is not None else None
            ids = d.group(1).split() if d else []
            return int(ids[0]) if ids else None

        def held_rank(c):                                    # a campaign character's highest title tier (his
            e = chars.get(c)                                 # first-listed may be a runtime x_ title: the player's
            d = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.save[e.start:e.end]) if e is not None else None
            return max((rank(self.save_title_key(int(i))) for i in (d.group(1).split() if d else [])), default=0)

        def ruler_over(c, top):                              # the first title over a save county whose holder
            for k in ([c] + chain(c)) if c is not None else []:   # outranks a ruler of tier ``top``
                h = sv.get(k, (None,) * 3)[1]
                if h is not None and primary(h) is not None and held_rank(h) > top:
                    return k
            return None

        hp, settle = self.holdings_plan(), self.settle_plan()
        taken = set(hp["titles"]) | set(settle) | {d["capital"] for d in settle.values() if d["capital"] is not None}
        holds: dict[int, list[int]] = defaultdict(list)
        for r, (_, h, _) in ref.items():
            if h is not None and h in self.carry["character"] and r in self.carry["title"] and r not in taken \
                    and r not in tm.join:
                holds[h].append(r)
        rvc = {}                                                  # ref vassal -> (ref contract, ref liege)
        vents = self.entries(CARRIED["vassal_contract"])
        groups: dict[bytes, Counter] = defaultdict(Counter)       # government -> contract groups of its vassals
        govt = {}

        def government(x):
            if x not in govt:
                ch = self.character(x)
                m = re.search(rb'\n\t+government="?(\w+)', self.ref[ch[1].start:ch[1].end]) if ch else None
                govt[x] = m.group(1) if m else b""
            return govt[x]
        ref_pairs: set[tuple[bytes, bytes]] = set()               # (vassal government, liege government) 1.20 writes
        for i, e in vents.items():
            b = self.ref[e.start:e.end]
            v, lg = re.search(rb"\n\t+vassal=(\d+)", b), re.search(rb"\n\t+liege=(\d+)", b)
            if v and lg:
                rvc[int(v.group(1))] = (i, int(lg.group(1)))
                ref_pairs.add((government(int(v.group(1))), government(int(lg.group(1)))))
                g = re.search(rb"\n\t+contract_group=(\w+)", b)
                if g:
                    groups[government(int(v.group(1)))][g.group(1)] += 1
        iso = self.isolated_governments(getattr(self, "game_dir", None))
        nfg = self.noble_family_governments(getattr(self, "game_dir", None))

        def save_gov(c):
            e = chars.get(c)
            m = re.search(rb'\n\t+government="?(\w+)', self.save[e.start:e.end]) if e is not None else None
            return m.group(1) if m else b""

        def still_rules(c):                                  # a copied ruler's titles kept in the output
            return holds.get(c, [])

        for x, rs in sorted(holds.items()):
            top = max(rank(keys[r]) for r in rs)
            if top <= TIER_RANK["b"]:
                continue                                  # a baron's liege is his county
            counties = [r for r in rs if keys[r].startswith("c_")]
            land = {}
            for c in counties:                            # the campaign county the land came from, if anyone held it
                olds = {sv[tm.join[b]][0] for b, f in ref.items() if f[0] == c and b in tm.join and tm.join[b] in sv}
                held = sorted(o for o in olds - {None} if sv.get(o, (None,) * 3)[1] is not None)
                land[c] = held[0] if held else None
            ch = self.character(x)
            rc = re.search(rb"\n\t\trealm_capital=(\d+)", self.ref[ch[1].start:ch[1].end]) if ch else None
            cap = ref.get(int(rc.group(1)), (None,) * 3)[0] if rc else None
            mine = [c for c in counties if land[c] is not None and players(land[c])]
            row = {"ruler": self.tr.spaces["character"].translate(x), "titles": sorted(keys[r] for r in rs)}
            tops = [r for r in rs if rank(keys[r]) == top]
            if not counties:
                # a landless title (By God Alone's ecclesiastical seats, the Byzantine noble families): no land to
                # test, and 1.20 makes none independent (0 of 32, djdarcy 14:03). 1.20's own liege at its
                # campaign holder; where nobody holds it, the ruler over the land its seat county stands on
                df = next((ref[r][2] for r in tops if ref[r][2] is not None), None)
                if df is None:
                    continue                              # 1.20 makes it independent (a holy order): it stays so
                # his own office (1.20's Patriarch holds k_orthodox and d_et_constantinople): no outside liege, so
                # the land his seat stands on decides (djdarcy 2026-11-05: Constantinople "would be me")
                lt = None if ref.get(df, (None,) * 3)[1] == x else tm.join.get(df)
                why = "landless: 1.20's liege, at its campaign holder"
                if lt is None or ruler_over(lt, top) != lt:         # nobody holds it, or its holder is not above
                    seat = next((rcap[r] for r in tops if r in rcap), None)
                    lt = ruler_over(tm.join.get(seat) if seat is not None else None, top)
                    why = "landless: the ruler over its seat's land"
                if lt is None:
                    row.update(liege=None, why="landless, and nobody in the campaign holds its liege or its seat")
                    self.report.attach_skipped.append(row)
                    continue
            elif mine and (cap in mine or 2 * len(mine) > len(counties)):
                basis = cap if cap in mine else Counter(land_liege(land[c]) for c in mine).most_common(1)[0][0]
                lt = land_liege(land[basis]) if basis in land else basis
                why = "capital on the player's land" if cap in mine else "most counties on the player's land"
            else:
                df = next((ref[r][2] for r in rs if rank(keys[r]) == top and ref[r][2] is not None), None)
                if df is None or df not in tm.join:
                    continue                              # 1.20 has him independent, or under a copied ruler
                lt = tm.join[df]
                if players(lt):
                    row.update(liege=None, why="1.20 liege is in the player's realm, his land was not: independent")
                    self.report.attach_independent.append(row)
                    continue
                why = "1.20 liege is a campaign title"
            liege = sv.get(lt, (None,) * 3)[1] if lt is not None else None
            lp = primary(liege) if liege is not None else None
            lgov = save_gov(liege) if liege is not None else b""
            if not counties and government(x) in nfg and lgov not in nfg:
                # a noble family's title (d_nf_) is a house's standing inside an administrative empire, with no land:
                # 1.20 keeps its 4 held ones under the Byzantine emperor. The game itself destroys a family title
                # whose holder's top liege keeps no noble families (admin_change_government_effect), and makes new
                # ones on demand when a realm that does appoints (create_noble_family_effect). Under a feudal liege
                # ours stuck to their dead heads (play10, Bardas Phokas 990.3.23). djdarcy 2026-11-05: leave them
                # unattached; no land or tax is lost
                row.update(liege=None, why="a noble family needs a realm with noble families above it; none here")
                self.report.attach_skipped.append(row)
                continue
            if government(x) in iso or lgov in iso:                # the game's hard rule (common/governments)
                row.update(liege=None, why="a holy order, mercenary or adventurer is never a vassal or a liege")
                self.report.attach_skipped.append(row)
                continue
            # a pairing 1.20 never writes (herders under a tribal king): where his 1.20 liege still rules in the
            # output, he stays that liege's vassal, as 1.20 has him (djdarcy 2026-11-05 on Kara Khoja's herders)
            vc0 = rvc.get(x)
            if not why.endswith("player's land") and vc0 is not None and (government(x), lgov) not in ref_pairs:
                kept = [r for r in still_rules(vc0[1])]
                if kept and vc0[0] in self.carry["vassal_contract"]:
                    best = max(kept, key=lambda r: rank(keys[r]))
                    if rank(keys[best]) > top:
                        row.update(liege=self.tr.spaces["character"].translate(vc0[1]), liege_title=keys[best],
                                   why=f"stays with his 1.20 liege: 1.20 never puts {government(x).decode()} under "
                                       f"{lgov.decode()}")
                        out["rulers"][x] = row
                        for r in rs:
                            if rank(keys[r]) == top:
                                out["titles"][r] = tm.translate(best)
                        self.report.attached.append(row)
                        continue
            if liege is None or lp is None or held_rank(liege) <= top:
                row.update(liege=None, why=f"{why}, but no campaign ruler above him there (stays as 1.20 has him)")
                self.report.attach_skipped.append(row)
                continue
            row.update(liege=liege, liege_title=self.save_title_key(lp), why=why)
            out["rulers"][x] = row
            for r in rs:
                if rank(keys[r]) == top:
                    out["titles"][r] = lp
            vc = rvc.get(x)
            if vc is not None and vc[0] in self.carry["vassal_contract"]:
                out["contracts"][vc[0]] = liege
                if vc[1] in self.carry["character"]:
                    out["old_drop"][vc[1]].add(km.translate(vc[0]))
            else:
                g = groups.get(government(x))
                out["create"][x] = (liege, g.most_common(1)[0][0] if g else None)
            self.report.attached.append(row)
        return out

    @staticmethod
    def governments_with(game_dir, pattern: bytes) -> set[bytes] | None:
        """Governments whose definition in the game's common/governments matches ``pattern``; None when the
        folder is not there to read."""
        base = Path(game_dir) / "common" / "governments" if game_dir else None
        if base is None or not base.is_dir():
            return None
        out: set[bytes] = set()
        for f in sorted(base.glob("*.txt")):
            t = re.sub(rb"#[^\n]*", b"", f.read_bytes().removeprefix(b"\xef\xbb\xbf"))
            for m in re.finditer(rb"(?m)^(\w+_government)\s*=\s*\{", t):
                try:
                    body = t[m.end() - 1:gs.match_brace(t, m.end() - 1)]
                except gs.GamestateError:
                    continue
                if re.search(pattern, body):
                    out.add(m.group(1))
        return out

    @staticmethod
    def isolated_governments(game_dir) -> set[bytes]:
        """Governments that can never be a vassal or a liege (``cannot_be_vassal_or_liege`` in the game's
        common/governments: holy orders, mercenaries, landless adventurers in 1.20.1.2)."""
        return Transplant.governments_with(game_dir, rb"cannot_be_vassal_or_liege") or set()

    # 1.20.1.2's governments with ``noble_families = yes``, for when the game folder is not given
    NOBLE_FAMILY_GOVERNMENTS = frozenset({b"administrative_government", b"celestial_government",
                                          b"steppe_admin_government", b"meritocratic_government",
                                          b"japan_administrative_government", b"japan_feudal_government"})

    @staticmethod
    def noble_family_governments(game_dir) -> frozenset[bytes]:
        """Governments that keep noble families (``noble_families = yes``). The game destroys a family title
        whose holder's top liege has none of these, "to make sure it doesn't linger"
        (``admin_change_government_effect``, common/scripted_effects/07_dlc_ep3_scripted_effects.txt)."""
        found = Transplant.governments_with(game_dir, rb"\bnoble_families\s*=\s*yes")
        return frozenset(found) if found is not None else Transplant.NOBLE_FAMILY_GOVERNMENTS

    def kept_scope_remap(self) -> dict[int, tuple[int, str]]:
        """Old save id of each held title R15 removed -> (output id of its successor, old key): the successor its
        holder regained in the hand-back, else the first successor the output has. For re-pointing stored scopes
        that named the old title (``_remap_kept_scopes`` in R17)."""
        out: dict[int, tuple[int, str]] = {}
        if not self.r15_kept:
            return out
        tm = self.tr.spaces["title"]
        by_key = {k: i for i, k in self.title_keys().items()}
        regained = self.holdings_plan()["titles"]
        for row in self.r15_kept:
            if row.get("id") is None:
                continue
            refs = [by_key.get(s) for s in row["successors"]]
            pick = next((r for r in refs if r is not None and r in regained), None)
            if pick is None:
                pick = next((r for r in refs if r is not None and (r in self.carry["title"] or r in tm.join)), None)
            if pick is not None:
                out[int(row["id"])] = (tm.translate(pick), row["key"])
        return out

    def _ref_of(self, save_title: int) -> int | None:
        if "_from_save" not in self._ent:
            self._ent["_from_save"] = {s: r for r, s in self.tr.spaces["title"].join.items()}
        return self._ent["_from_save"].get(save_title)

    def orphan_plan(self) -> dict[tuple[str, int], int]:
        """S3 (director 2026-10-26 00:45): a title with no de jure parent in the output whose 1.20 counterpart has
        one gets it, from the reference's own tree (the map's data, a carry). ("save", id) or ("ref", id) -> the
        reference id of the parent; only parents present in the output (campaign or copied) are used."""
        if "_orphans" in self._ent:
            return self._ent["_orphans"]
        tm = self.tr.spaces["title"]
        rv = self.ref_titles()
        ref_dj = {r: rv.de_jure(r) for r in rv.ids() if rv.de_jure(r) is not None}
        present = lambda p: p in tm.join or p in self.carry["title"]  # noqa: E731
        out = {}
        for s, e in T.entries(self.save, TITLES):
            r = self._ref_of(s)
            if r is None or r not in ref_dj or not present(ref_dj[r]):
                continue
            if self.reparent_plan().get(s) is not None:
                continue                                # a moved barony: 1c's
            if not re.search(rb"\n\tde_jure_liege=\d+", self.save[e.open:min(e.close, e.open + 4096)]):
                out[("save", s)] = ref_dj[r]
        # measured 2026-10-26 on e2e_1c8: all 22 orphans are campaign titles whose 1.8.1 parent R15 removed (two of
        # them renamed by R15, d_orkhon and k_bale); a copied title keeps the reference's parent through rewrite
        self._ent["_orphans"] = out
        return out

    def duchy_holders(self) -> dict[int, dict]:
        """B1 (the consolidate goal; the S5 design's held reading, addendum A1; djdarcy 2026-11-22): a duchy this
        transplant adds goes to the realm ruler who held the old duchy that all its campaign counties were in, when
        each of those counties was held by him or his vassals (its de facto chain reaches a title he holds). Anywhere
        else the new duchy stays unheld, as before. A duke given one over the two-duchy limit still gets it, and the
        report says so (djdarcy: give Sudovia to Sisuile and report it).

        ref duchy -> {"holder": save character, "liege": save title or None (the old duchy's de facto liege, the same
        holder's), "old": the save's old duchy, "duchies": how many duchies the holder has afterwards}. A broken de
        facto chain (a game-written save leaves the field off many vassal-held counties, track row E15) is followed
        once through the holder of its top."""
        if "_duchy_holders" in self._ent:
            return self._ent["_duchy_holders"]
        out: dict[int, dict] = {}
        self._ent["_duchy_holders"] = out
        sv = self.save_titles()
        held: dict[int, set[int]] = defaultdict(set)
        for i in sv.ids():
            h = sv.holder(i)
            if h is not None:
                held[h].add(i)
        pm = re.search(rb"currently_played_characters=\{\s*(\d+)", self.save)
        player = int(pm.group(1)) if pm else None

        def chain(i):
            up, seen, k = [i], {i}, sv.de_facto(i)
            while k is not None and k not in seen:
                up.append(k)
                seen.add(k)
                k = sv.de_facto(k)
            return up

        def reaches(i, h, again=True):           # a title held by h on i's de facto chain
            ch = chain(i)
            if any(sv.holder(k) == h for k in ch):
                return True
            top = sv.holder(ch[-1])
            return again and top is not None and any(reaches(t, h, False) for t in held.get(top, ()) if t != ch[-1])

        by_duchy: dict[int, list[int]] = defaultdict(list)
        for c, d in self.newduchy_plan().items():
            by_duchy[d].append(c)
        given: Counter = Counter()
        for d, cs in sorted(by_duchy.items()):
            olds = {sv.de_jure(c) for c in cs}
            if len(olds) != 1 or None in olds:
                continue                          # its counties came from more than one old duchy
            od = olds.pop()
            h = sv.holder(od)
            if h is None or player is None or not reaches(od, player) or not all(reaches(c, h) for c in cs):
                continue
            out[d] = {"holder": h, "liege": sv.de_facto(od), "old": od}
            given[h] += 1
        for info in out.values():
            h = info["holder"]
            keys = [self.save_title_key(t) for t in held.get(h, ())]
            info["duchies"] = sum(k.startswith("d_") for k in keys) + given[h]
            # the game's limit counts for a king or above only (MAX_DUCHIES_BEFORE_PENALTY = 2, common/defines/
            # 00_defines.txt; "If you're a duke, they don't care"; the S5 design's addendum A2)
            info["over_limit"] = info["duchies"] > _MAX_DUCHIES and any(k[:2] in ("k_", "e_", "h_") for k in keys)
        return out

    def newduchy_plan(self) -> dict[int, int]:
        """S4 (djdarcy 2026-11-20: "yes we can do the fix for the 9"; DWP 2026-11-20__21-28-20, addendum 22:26): a
        campaign county whose reference de jure duchy is a title this transplant adds (a duchy new since the save's
        version) moves into it, so the new duchy has its counties, and a market in 1.21, as a fresh game has them.
        save county id -> reference duchy id. A county whose reference duchy the campaign already had keeps the
        campaign's structure (G10): that is the campaign's own de jure (c_langres in d_bar). Measured 2026-11-20 on
        the founding campaign: 54 counties into 27 new duchies, 9 of which held none."""
        if self._declined_new_duchies:
            return {}
        if "_newduchy" in self._ent:
            return self._ent["_newduchy"]
        tm = self.tr.spaces["title"]
        keys = self.title_keys()
        rv = self.ref_titles()
        ref_dj = {r: rv.de_jure(r) for r in rv.ids()
                  if keys.get(r, "").startswith("c_") and rv.de_jure(r) is not None}
        orphans = self.orphan_plan()
        out = {}
        for s, e in T.entries(self.save, TITLES):
            r = self._ref_of(s)
            if r is None or r not in ref_dj or ("save", s) in orphans:
                continue
            p = ref_dj[r]
            if p in tm.join or p not in self.carry["title"]:
                continue                                # the parent is the campaign's own, or not added
            if re.search(rb"\n\tde_jure_liege=\d+", self.save[e.open:min(e.close, e.open + 4096)]):
                out[s] = p
        self._ent["_newduchy"] = out
        return out

    def redrawn_plan(self) -> dict[int, tuple[int, int]]:
        """B4 (the S5 design's 7.1, as addendum A8 words it: one rule): a campaign county takes the fresh game's
        duchy when that duchy exists in the save and differs from the county's own. save county id -> (save duchy
        id, reference duchy id). It is ``newduchy_plan``'s other half: that one moves a county into a duchy the
        transplant adds, this one into a duchy the campaign already has, which G10 had left as the campaign drew it.
        An orphan (S3 gives it a parent) and a county with no de jure liege in the save are not moved. Predicted on
        the founding campaign (the S5 design, M2): 6 on the 1.8 route; about 60 on the v17 1.20 save, 38 of them
        steppe counties an older version of the tool left in their 1.20 duchies."""
        if self._declined_new_duchies:
            return {}
        if "_redrawn" in self._ent:
            return self._ent["_redrawn"]
        tm = self.tr.spaces["title"]
        rv, sv = self.ref_titles(), self.save_titles()
        orphans = self.orphan_plan()
        out = {}
        for s in sv.ids():
            if not self.save_title_key(s).startswith("c_") or ("save", s) in orphans:
                continue
            r = self._ref_of(s)
            p = rv.de_jure(r) if r is not None else None
            if p is None or p not in tm.join:
                continue
            d, cur = tm.join[p], sv.de_jure(s)
            if cur is not None and cur != d and self.save_title_key(d).startswith("d_"):
                out[s] = (d, p)
        self._ent["_redrawn"] = out
        return out

    def decline_new_duchies(self) -> None:
        """The player answered "leave" to the ``duchies`` question: no campaign county moves into a new duchy (S4),
        nor into the fresh game's duchy when the campaign already has it (B4). Replaces R14's write into the private
        cache (X2). A flag, not an empty cache, so a later ``add`` that drops the plans cannot bring the moves back."""
        self._declined_new_duchies = True
        self._ent["_newduchy"] = {}
        self._ent["_redrawn"] = {}
        self._ent.pop("_title_moves", None)
        self._ent.pop("_moved_titles", None)

    def moved_titles(self) -> set[int]:
        """The save titles ``title_moves`` re-parents (X2)."""
        if "_moved_titles" not in self._ent:
            self.title_moves()
        return self._ent["_moved_titles"]

    def title_moves(self) -> list[tuple]:
        """Every campaign title the transplant re-parents, in one list (goal 2026-11-22__18-03-08, X2; the refactor
        note's row 2). Each is (kind, save title, old save parent or None, new save parent or None, new parent).
        The new save parent is None when the new parent is a copied title, which lists the title itself (``keep``).
        The order is the one the child lists were always built in: S3 orphans by key, then 1c baronies, then S4
        counties; B4's redrawn counties (S7) come last. ``keep``, ``_seams`` and ``_reparent`` read this list instead
        of the plans each."""
        if "_title_moves" in self._ent:
            return self._ent["_title_moves"]
        tm = self.tr.spaces["title"]
        out = []
        for (side, s), p in sorted(self.orphan_plan().items()):
            if side == "save":
                out.append(("S3", s, None, tm.join[p] if p in tm.join else None, p))
        for b, (old, want, case) in sorted(self.reparent_plan().items()):
            if self.reparented(b):
                out.append(("1c", b, old, want[1] if want[0] == "save" else None, want))
        newduchy = self.newduchy_plan()
        if newduchy:
            sv = self.save_titles()
            for s, p in sorted(newduchy.items()):
                out.append(("S4", s, sv.de_jure(s), None, p))
        redrawn = self.redrawn_plan()
        if redrawn:
            sv = self.save_titles()
            for s, (d, p) in sorted(redrawn.items()):
                out.append(("S7", s, sv.de_jure(s), d, p))
        self._ent["_title_moves"] = out
        self._ent["_moved_titles"] = {m[1] for m in out}
        return out

    def reparented(self, s: int) -> bool:
        """Is campaign barony ``s`` moved to its 1.20 county: a 1c case, or one step 1c-bis settles."""
        case = self.reparent_plan().get(s, (None, None, ""))[2]
        return case in REPARENTED or s in self.settled_baronies() \
            or s in self.holdings_plan().get("ladder_capitals", ())      # consumer (2a): a successor's capital

    def settled_baronies(self) -> dict[int, tuple[int, str]]:
        """save barony id -> (ref county id, fate) for every barony step 1c-bis settles."""
        return {s: (c, fate) for c, d in self.settle_plan().items() for s, fate in d["baronies"].items()}

    def _out_title(self, want: tuple[str, int]) -> int:
        return want[1] if want[0] == "save" else self.tr.spaces["title"].translate(want[1])

    # -- the edge policy ----------------------------------------------------
    def keep(self, space: str, v: int, path: str = "") -> bool:
        m = self.tr.spaces[space]
        if space in S.IDENTITY:
            return True
        if v in m.join:
            if space == "title" and path.startswith("de_jure_vassals") and m.join[v] in self.moved_titles():
                return True             # a re-parented campaign title (1c, S3 or S4) is listed by its new parent
            if space == "title" and path == "de_facto_liege" and self.save_title_key(m.join[v]).startswith("c_"):
                return True             # a new barony in an existing county: the engine requires de facto = de jure
            if space == "title" and (path == "de_facto_liege" or path.startswith("de_jure_vassals")):
                return False            # campaign titles keep the campaign's structure (only the seam joins)
            if space == "title" and path in ("landed_data/domain/*", "landed_data/realm_capital",
                                             "dead_data/domain/*"):
                return False            # a copied ruler never holds a campaign title: the campaign's holder does
            return v not in m.join_pruned
        return v in self.carry[space]

    # -- the write ----------------------------------------------------------
    def edits(self) -> gs.EditPass:
        """Every edit of the transplant, against the save's gamestate, as one EditPass (rule "transplant")."""
        if not self._closed:
            self.close()
        ep = gs.EditPass()
        rep = self.report
        payload: dict[str, list[bytes]] = defaultdict(list)

        def rewrite(kind, e):
            text = T.rewrite_entry(self.ref, e, kind, self.tr, rep.rewrite, self.keep)
            if self.down is not None:                   # a 1.21 reference into a 1.20 save: shape the row (F2)
                from . import downshape as D
                if kind == TITLES:
                    text = D.title(text, self.shaped)
                elif kind == COUNTIES:
                    text = D.county_record(text, self.shaped)
                elif kind in CHARACTER_KINDS:
                    text = D.character(text, self.shaped)
                elif kind == "domiciles/database":
                    text = D.domicile(text, self.shaped)
                elif kind == "provinces":
                    text = self.down.province(e.key.decode() if e.key else "", text, self.shaped)
            return text

        cm = self.tr.spaces["character"]
        tmap, kmap = self.tr.spaces["title"], self.tr.spaces["vassal_contract"]
        gains: dict[int, list[int]] = defaultdict(list)          # copied liege (output id) -> contracts it gains
        for cid, _, _, x in self.contract_moves():
            gains[x].append(cid)
        # step 1c-bis, the copied side: the displaced ruler loses the county (and its carried capital) and those
        # barons' contracts; with nothing left he goes to the new holder's court (R16's employer path)
        settle = self.settle_plan()
        x_drop: dict[int, set[int]] = defaultdict(set)           # copied ruler (ref) -> titles (output ids) lost
        x_vc: dict[int, set[int]] = defaultdict(set)             # copied ruler (ref) -> contracts (output ids) lost
        x_new: dict[int, int] = {}
        title_set: dict[int, tuple[int, int | None, bool]] = {}  # ref title -> (new holder, de facto liege, county?)
        contract_liege: dict[int, int] = {}                      # ref contract -> new liege (save id)
        # the claim ledger (observe only): each write below is also a claim; the values and the order are unchanged,
        # so a later claim with a different value is the one today's write order lets win ("last") or not ("first")
        cl = self.claims
        tk = lambda r: self.title_keys().get(r, str(r))          # noqa: E731
        for c, d in settle.items():
            x = d["x"]
            x_drop[x].add(tmap.translate(c))
            title_set[c] = (d["new"], d["liege_title"], True)
            cl.claim("holder", tk(c), d["new"], "settle_plan", "the 1.20 step's settled county", wins="last")
            if d["capital"] is not None:
                x_drop[x].add(tmap.translate(d["capital"]))
                title_set[d["capital"]] = (d["new"], None, False)
                cl.claim("holder", tk(d["capital"]), d["new"], "settle_plan", "the settled county's capital",
                         wins="last")
            x_vc[x] |= {kmap.translate(i) for i in d["carried_contracts"]}
            for i in d["carried_contracts"]:
                contract_liege[i] = d["new"]
                cl.claim("contract liege", i, d["new"], "settle_plan", "a carried contract", wins="last")
            x_new.setdefault(x, d["new"])
            cl.claim("court", x, d["new"], "settle_plan", "the displaced ruler", wins="first")
        # R15's held titles (djdarcy 2026-10-27): the successors go to the campaign holder, through the same path
        hp = self.holdings_plan()
        for r, (holder, liege, set_liege) in hp["titles"].items():
            title_set[r] = (holder, liege, set_liege)
            cl.claim("holder", tk(r), holder, "holdings_plan", "R15's held titles", wins="last")
        # B1: a new duchy goes to its old duke (duchy_holders), answering to what his old duchy answered to
        for d, info in self.duchy_holders().items():
            title_set[d] = (info["holder"], info["liege"], True)
            cl.claim("holder", tk(d), info["holder"], "duchy_holders", "B1: the new duchy's old duke", wins="last")
        for x, lost in hp["x_drop"].items():
            x_drop[x] |= lost
            x_new.setdefault(x, hp["x_new"][x])
            cl.claim("court", x, hp["x_new"][x], "holdings_plan", "the displaced ruler", wins="first")
        for i, (holder, x) in hp["contracts"].items():
            contract_liege[i] = holder
            cl.claim("contract liege", i, holder, "holdings_plan", "a contract under a regained title", wins="last")
            x_vc[x].add(kmap.translate(i))
        # where a copied ruler's lands put him (attach_plan): his contract binds him to his campaign liege
        at = self.attach_plan()
        attach_gains: dict[int, list[int]] = defaultdict(list)   # campaign liege -> contracts (output ids) gained
        for i, liege in at["contracts"].items():
            contract_liege[i] = liege
            cl.claim("contract liege", i, liege, "attach_plan", "his campaign liege", wins="last")
            attach_gains[liege].append(kmap.translate(i))
        for x, lost in x_drop.items():
            ch = self.character(x)
            m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.ref[ch[1].start:ch[1].end]) if ch else None
            # "held" is what the output writes for him: the carried titles of his reference domain. A title joined to
            # the campaign's keeps the campaign's holder, and one not carried is not in the output (unit 4 (4): 110729,
            # the reference's Khazar ruler, lists the campaign's own empire; 117642, 117662 and 117691, 1.21 nomads,
            # list an uncarried x_c_nomad_* title beside the county they lose)
            held = {tmap.translate(int(t)) for t in (m.group(1).split() if m else []) if int(t) in self.carry["title"]}
            if held <= lost and x in self.employer:          # R16's court stands; the landless one is not written
                cl.claim("court", x, self.employer[x], "R16 (the people plan)", "his court", wins="first")
                cl.claim("court", x, x_new[x], "settle_plan / holdings_plan", "left with nothing", wins="first")
            if held <= lost and x not in self.employer:
                self.employer[x] = x_new[x]
                self.report.settled_landless_rulers.append(cm.translate(x))
        # E56 (the director's reattach design, addendum D (1), (2)): a carried contract binds its vassal to his liege
        # by what he holds; when he holds no title after every plan has run, it is not written and his liege's list
        # drops it. A game-written save has none (0 of 2,644 in the fresh 1.21 save); the game keeps them at load.
        # His titles: the carried ones of his reference domain (a joined title is the campaign's), less those a plan
        # gave away (x_drop; title_set's other holders, B1's duchies among them). It covers (2): a ruler a plan left
        # landless loses the contract where he is the vassal, as x_vc drops those where he is the liege.
        vents = self.entries(CARRIED["vassal_contract"]) if self.carry["vassal_contract"] else {}
        given_to = {r: h for r, (h, _lg, _c) in title_set.items()}
        gained = {h for h, _lg, _c in title_set.values()}
        dead_vc: dict[int, set[int]] = defaultdict(set)          # copied liege (ref) -> carried contracts (output) dead
        dead: set[int] = set()                                   # ref contract ids not written
        for i in sorted(self.carry["vassal_contract"]):
            b = self.ref[vents[i].start:vents[i].end]
            v = re.search(rb"\n\t+vassal=(\d+)", b)
            lg = re.search(rb"\n\t+liege=(\d+)", b)
            if not v:
                continue
            vid = int(v.group(1))
            if vid in cm.join or cm.translate(vid) in gained:
                continue                                         # a campaign person, or a plan gives him a title
            ch = self.character(vid)
            m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.ref[ch[1].start:ch[1].end]) if ch else None
            mine = [int(t) for t in (m.group(1).split() if m else []) if int(t) in self.carry["title"]]
            if titles_kept(mine, x_drop.get(vid, set()), given_to, cm.translate(vid), tmap.translate):
                continue
            dead.add(i)
            liege = int(lg.group(1)) if lg else None
            if liege is not None:
                dead_vc[liege].add(kmap.translate(i))
                # with no title and no contract he would be at no court: his liege's, or the court his liege went to
                # when the liege holds nothing either (route: 114391, 110570, 114819)
                if vid not in self.employer:
                    lch = self.character(liege)
                    lm = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.ref[lch[1].start:lch[1].end]) if lch else None
                    lmine = [int(t) for t in (lm.group(1).split() if lm else []) if int(t) in self.carry["title"]]
                    landed = liege in cm.join or cm.translate(liege) in gained or titles_kept(
                        lmine, x_drop.get(liege, set()), given_to, cm.translate(liege), tmap.translate)
                    self.employer[vid] = cm.translate(liege) if landed or liege not in self.employer \
                        else self.employer[liege]
            self.report.contracts_dropped.append({
                "contract": kmap.translate(i), "vassal": cm.translate(vid),
                "liege": cm.translate(liege) if liege is not None else None,
                "why": "every title he held is the campaign's (joined)" if not mine else
                       "every title he held went to another (a plan)"})
        self._ent["_dead_vc"] = dead
        dead_out = {kmap.translate(i) for i in dead}
        for lst in attach_gains.values():
            lst[:] = [c for c in lst if c not in dead_out]
        for p in sorted(self.carry["character"]):
            kind, e = self.character(p)
            text = self._keep_culture(kind, e, rewrite(kind, e))
            if p in self.employer:
                text = _set_employer(text, self.employer[p])
            if p in dead_vc:                        # E56: a contract whose vassal holds nothing leaves his list
                text = _edit_landed_list(text, b"vassal_contracts", drop=dead_vc[p])
            if p in at["old_drop"]:                 # a vassal attach_plan gave a campaign liege leaves his list
                text = _edit_landed_list(text, b"vassal_contracts", drop=at["old_drop"][p])
            if cm.translate(p) in gains:            # step 1c: a campaign baron's contract, now this ruler's
                text = _edit_landed_list(text, b"vassal_contracts", add=gains.pop(cm.translate(p)))
            if p in x_drop:
                text = _edit_landed_list(text, b"domain", drop=x_drop[p])
                text = _edit_landed_list(text, b"vassal_contracts", drop=x_vc[p])
                rc = re.search(rb"\n\t\trealm_capital=(\d+)", text)
                if rc and int(rc.group(1)) in x_drop[p]:
                    left = re.search(rb"\n\t\tdomain=\{([^}]*)\}", text)
                    ids = left.group(1).split() if left else []
                    text = _set_landed_scalar(text, b"realm_capital", int(ids[0]) if ids else None)
            payload[kind].append(text)
        self._ent["_gains_left"] = gains            # lieges that are campaign people: edited in place (_reparent)
        for p in sorted(self.carry["ai"]):
            payload["ai/ai_strategies"].append(rewrite("ai/ai_strategies", self.entries("ai/ai_strategies")[p]))
        # runtime titles (x_mc_6, x_x_12) are numbered per save, so a carried one may reuse a key the campaign has:
        # it takes the next free number of its prefix (e2e 2026-10-26: x_mc_6 named both 12116 and 30389)
        used = set(T.keyed(self.save, TITLES))
        nxt: dict[bytes, int] = {}
        for k in used:
            m = _RUNTIME_KEY.match(k)
            if m:
                nxt[m.group(1)] = max(nxt.get(m.group(1), 0), int(m.group(2)) + 1)
        for t in sorted(self.carry["title"]):
            text = rewrite(TITLES, self.entries(TITLES)[t])
            # the ledger: a title liege claimed by more than one of the three writers below (the first that applies
            # wins, as the if/elif order has it)
            if t in title_set and title_set[t][2]:
                cl.claim("title liege", tk(t), title_set[t][1], "title_set", "the holder's liege")
            if t in at["titles"]:
                cl.claim("title liege", tk(t), at["titles"][t], "attach_plan", "his campaign liege")
            if t in hp["repoint"]:
                cl.claim("title liege", tk(t), hp["repoint"][t], "holdings_plan repoint", "a handed-back liege")
            if t in title_set:                      # 1c-bis and R15's held titles: the title comes to the campaign
                holder, liege, set_liege = title_set[t]
                text = _set_title_field(text, b"holder", holder)
                if set_liege:                       # never on a barony: its de facto liege is its county
                    text = _set_title_field(text, b"de_facto_liege", liege)
            elif t in at["titles"]:                 # attach_plan: his top titles answer to his campaign liege
                text = _set_title_field(text, b"de_facto_liege", at["titles"][t])
            elif t in hp["repoint"]:                # a displaced ruler's title whose liege was handed back
                text = _set_title_field(text, b"de_facto_liege", hp["repoint"][t])
            k = self.title_keys().get(t, "").encode()
            m = _RUNTIME_KEY.match(k)
            if self.down is not None and m and m.group(1) == b"x_d_mc_":
                # 1.21 names mercenary companies x_d_mc_N; a 1.20-stamped save takes the campaign's own family,
                # the shape the game's 1.20 conversion keeps (v17: 679 x_mc_N, 167 of them carried in 1.20)
                new = b"x_mc_" + str(nxt.get(b"x_mc_", 1)).encode()
                nxt[b"x_mc_"] = nxt.get(b"x_mc_", 1) + 1
                text = re.sub(rb'([\n\t]key=)"?' + re.escape(k) + rb'"?(?=\s)', lambda x: x.group(1) + new, text, count=1)
                rep.runtime_keys_renamed[k.decode()] = new.decode()
                self.shaped.add("company titles renamed")
                k = new
            elif m and k in used:
                new = m.group(1) + str(nxt.get(m.group(1), 1)).encode()
                nxt[m.group(1)] = nxt.get(m.group(1), 1) + 1
                text = re.sub(rb'([\n\t]key=)"?' + re.escape(k) + rb'"?(?=\s)', lambda x: x.group(1) + new, text, count=1)
                rep.runtime_keys_renamed[k.decode()] = new.decode()
                k = new
            used.add(k)
            payload[TITLES].append(text)
        # a database keyed BY a copied record: every carried county brings its county_manager record (R16's
        # closure amended 2026-10-26: forward references, databases keyed by a copied record, owner back-references)
        records = self.county_records()
        for t in sorted(self.carry["title"]):
            e = records.get(self.title_keys().get(t, ""))
            if e is not None:
                payload[COUNTIES].append(rewrite(COUNTIES, e))
        for pv in sorted(self.carry["province"]):
            payload["provinces"].append(rewrite("provinces", self.entries("provinces")[pv]))
        if self.fill_provinces:                     # ruling B: the campaign's empty entry becomes the reference's
            for pv, e in T.entries(self.save, "provinces"):
                if pv in self.fill_provinces:
                    ep.add(gs.Edit(e.start, e.end, rewrite("provinces", self.entries("provinces")[pv]),
                                   "transplant", "1c province holding"))
                    rep.provinces_filled += 1
        for sp, kind in CARRIED.items():
            for i in sorted(self.carry[sp]):
                if sp == "vassal_contract" and i in self._ent.get("_dead_vc", ()):
                    continue                                    # E56: its vassal holds no title
                text = rewrite(kind, self.entries(kind)[i])
                if sp == "vassal_contract" and i in contract_liege:     # 1c-bis: a copied baron's new liege
                    text = re.sub(rb"(\n\t+liege=)\d+", lambda m: m.group(1) + str(contract_liege[i]).encode(),
                                  text, count=1)
                payload[kind].append(text)
        # a ruler 1.20 had independent has no contract: write one, in the shape of the save's own (vassal, liege,
        # date, levels, and the contract group 1.20 gives vassals of his government)
        if at["create"]:
            vkind = CARRIED["vassal_contract"]
            used = {kmap.translate(i) for i in self.carry["vassal_contract"]}
            for path in ("vassal_contracts/active", "vassal_contracts/database"):
                try:
                    used |= {i for i, _ in T.entries(self.save, path)}
                except T.TranslationError:
                    continue
            # an id is a slot index plus a generation in the top byte (translate.index / generation): a new
            # contract takes a slot no contract uses. "Largest id + 1" shared slot 1723 onwards with campaign
            # contracts of generation 0, and the game crashed at ck3+0x2ab8862 (s15, s17, 2026-11-05)
            nxt = max((T.index(i) for i in used), default=0) + 1
            dm = re.search(rb"(?m)^date=([\d.]+)", self.save)
            date = dm.group(1).decode() if dm else "1.1.1"
            for x, (liege, group) in sorted(at["create"].items()):
                payload[vkind].append(contract_entry(nxt, cm.translate(x), liege, date, group).encode())
                attach_gains[liege].append(nxt)
                rep.contracts_created += 1
                nxt += 1
        self._ent["_attach_gains"] = attach_gains
        created = []
        for kind, items in payload.items():
            body = b"".join(x + b"\n" for x in items)
            try:
                sec = self._target(kind)
            except T.TranslationError:
                created.append((kind, body))       # a 1.20 system the save has never had: the section is new
                rep.inserted[kind] += len(items)
                continue
            at = self.save.rfind(b"\n", 0, sec.close) + 1
            ep.add(gs.Edit(at, at, body, "transplant", kind))
            rep.inserted[self._target_name(kind)] += len(items)
        for kind, body in created:
            parts = kind.split("/")
            text = body
            for depth, name in reversed(list(enumerate(parts))):
                text = b"\t" * depth + name.encode() + b"={\n" + text + b"\t" * depth + b"}\n"
            end = len(self.save)
            ep.add(gs.Edit(end, end, text, "transplant", f"new section {kind}"))
            rep.sections_created.append(kind)

        self._seams(ep)
        self._claim_seams(ep)
        self._reparent(ep)
        self._leases(ep)
        self._pairs(ep)
        self._events(ep)
        self._counters_and_lookups(ep)
        self._registries(ep)
        self._register_runtime_titles(ep)
        self._collisions()
        return ep

    def _registries(self, ep: gs.EditPass) -> None:
        """The game-start lists (REGISTRIES) and the coat name map gain the carried objects the reference lists.
        A save without the list is left alone; a name-map key the campaign has keeps the campaign's coat."""
        for path, sp in REGISTRIES.items():
            try:
                rb_, sb = gs.locate(self.ref, path), gs.locate(self.save, path)
            except gs.GamestateError:
                continue
            m = self.tr.spaces[sp]
            listed = {int(x) for x in self.ref[rb_.open + 1:rb_.close].split()}
            have = {int(x) for x in self.save[sb.open + 1:sb.close].split()}
            adds = sorted(m.translate(i) for i in self.carry[sp] & listed if i not in m.join)
            adds = [i for i in adds if i not in have]
            if adds:
                ep.add(gs.Edit(sb.close, sb.close, (" ".join(map(str, adds)) + " ").encode(), "transplant", path))
                self.report.registered[path] = len(adds)
        try:
            rn, sn = gs.locate(self.ref, NAME_MAP), gs.locate(self.save, NAME_MAP)
        except gs.GamestateError:
            return
        coa = self.tr.spaces["coat_of_arms"]
        have = {k for k, _ in _PAIR.findall(self.save[sn.open + 1:sn.close])}
        titles = {k.encode() for k in self.title_keys().values()}
        lines = []
        for k, v in _PAIR.findall(self.ref[rn.open + 1:rn.close]):
            c = int(v)
            if c not in self.carry["coat_of_arms"] or c in coa.join:
                continue
            k = self.report.runtime_keys_renamed.get(k.decode(), k.decode()).encode()
            if k in have:
                continue
            lines.append(b"\t\t" + k + b"=" + str(coa.translate(c)).encode() + b"\n")
            self.report.name_map_added["title" if k in titles else "other"] += 1
        if lines:
            at = self.save.rfind(b"\n", 0, sn.close) + 1
            ep.add(gs.Edit(at, at, b"".join(lines), "transplant", NAME_MAP))

    def _register_runtime_titles(self, ep: gs.EditPass) -> None:
        """Every carried runtime (x_) title is registered in landed_titles/dynamic_templates, with the reference's own
        entry for it (tier and the rest) under the key the title has in the output. 1.20 rejects an unregistered x_
        key at load ("... is not a valid title template") and destroys the title in play; a mercenary company left
        pointing at it then crashes the yearly company pass (2026-10-27: 167 carried company titles, 134 destroyed
        within a year). A key the save already registers is left alone."""
        try:
            rdt, sdt = gs.locate(self.ref, DYNAMIC_TEMPLATES), gs.locate(self.save, DYNAMIC_TEMPLATES)
        except gs.GamestateError:
            return
        ref_entry = {m.group(1): m.group(2).strip() for m in _TEMPLATE.finditer(self.ref, rdt.open, rdt.close)}
        have = {m.group(1) for m in _TEMPLATE.finditer(self.save, sdt.open, sdt.close)}
        keys = self.title_keys()
        adds = []
        for i in sorted(self.carry["title"] - set(self.tr.spaces["title"].join)):
            rkey = keys.get(i, "")
            if not rkey.startswith("x_"):
                continue
            okey = self.report.runtime_keys_renamed.get(rkey, rkey).encode()
            rest = ref_entry.get(rkey.encode())
            if okey in have or rest is None:
                continue
            adds.append(b'{ key="' + okey + b'" ' + rest + b" } ")
            have.add(okey)
        if adds:
            ep.add(gs.Edit(sdt.close, sdt.close, b" ".join(adds), "transplant", DYNAMIC_TEMPLATES))
            self.report.registered[DYNAMIC_TEMPLATES] = len(adds)

    def _collisions(self) -> None:
        """A11.4, measured rather than assumed: per space, copied (not joined) objects whose translated slot index
        is already a slot of the save's own objects. Must be 0."""
        for sp, ids in self.carry.items():
            if sp in ("ai",) or sp in S.IDENTITY or sp not in self.tr.spaces:
                continue
            m = self.tr.spaces[sp]
            own = {i & T.LOW for i in T.space_ids(self.save, sp)}
            hit = sum(1 for i in ids if i not in m.join and (m.translate(i) & T.LOW) in own)
            self.report.collisions[sp] = hit

    def _pairs(self, ep: gs.EditPass) -> None:
        """Relations and opinions between two copied people, appended to the save's lists."""
        copied = self.carry["character"]
        for kind, (a, b) in PAIR_LISTS.items():
            try:
                rblk, sblk = gs.locate(self.ref, kind), gs.locate(self.save, kind)
            except gs.GamestateError:
                continue
            items = []
            for e in gs.iter_entries(self.ref, *rblk.body):
                if e.key is not None:
                    continue
                body = self.ref[e.open:min(e.close, e.open + 600)]
                ma = re.search(rb"\n\t+" + a + rb"=(\d+)", body)
                mb = re.search(rb"\n\t+" + b + rb"=(\d+)", body)
                if ma and mb and int(ma.group(1)) in copied and int(mb.group(1)) in copied:
                    items.append(T.rewrite_entry(self.ref, e, kind, self.tr, self.report.rewrite, self.keep))
            if items:
                ep.add(gs.Edit(sblk.close, sblk.close, b"".join(b" " + x + b"\n" for x in items), "transplant", kind))
                self.report.inserted[kind] += len(items)

    def _events(self, ep: gs.EditPass) -> None:
        """Queued events (``triggered_event``) of copied people whose every reference is in the output."""
        copied = self.carry["character"]
        out = []
        for sec in gs.find_sections(self.ref, "triggered_event"):
            refs = list(T.references(self.ref, sec, "triggered_event"))
            if not any(sp == "character" and v in copied for _, sp, v in refs):
                continue
            if all(self.keep(sp, v, p) for p, sp, v in refs):
                out.append(T.rewrite_entry(self.ref, sec, "triggered_event", self.tr, self.report.rewrite,
                                           self.keep))
            else:
                self.report.not_carried["triggered_event"] += 1
        if out:
            end = len(self.save)
            ep.add(gs.Edit(end, end, b"".join(x + b"\n" for x in out), "transplant", "triggered_event"))
            self.report.inserted["triggered_event"] += len(out)

    def _leases(self, ep: gs.EditPass) -> None:
        """A carried holy order that leases a campaign title: the campaign title gets ``lessee=<the order's
        title>``, the link 1.20 writes on a leased title, unless it is already leased."""
        join = self.tr.spaces["title"].join
        tm = self.tr.spaces["title"]
        wanted: dict[int, int] = {}                                 # save title id -> translated order title id
        for i, (own, leased) in self.holy_order_titles().items():
            if i in self.carry["holy_order"] and own is not None:
                for t in leased:
                    if t in join:
                        wanted.setdefault(join[t], tm.translate(own))
        if not wanted:
            return
        for sid, e in T.entries(self.save, TITLES):
            if sid not in wanted:
                continue
            if re.search(rb"\n\tlessee=", self.save[e.open:min(e.close, e.open + 8192)]):
                continue                                            # the campaign's own lease stands
            at = self.save.rfind(b"\n", 0, e.close) + 1
            ep.add(gs.Edit(at, at, f"\tlessee={wanted[sid]}\n".encode(), "transplant", "lease"))
            order_key = next((k for i, k in self.title_keys().items() if tm.translate(i) == wanted[sid]), "?")
            self.report.leases_added.append(f"{self.save_title_key(sid)} -> {order_key}")

    def _target_name(self, kind: str) -> str:
        if kind in self._ent.get("_targets", {}):
            return self._ent["_targets"][kind][0]
        space = S.KIND_SPACE.get(kind)
        names = [kind] + [s for s in S.SPACES.get(space, ()) if s != kind]
        for name in names:
            try:
                blk = gs.locate(self.save, name)
            except gs.GamestateError:
                continue
            self._ent.setdefault("_targets", {})[kind] = (name, blk)
            return name
        raise T.TranslationError(f"the save has no section for {kind!r}")

    def _target(self, kind: str) -> gs.Block:
        self._target_name(kind)
        return self._ent["_targets"][kind][1]

    def _seams(self, ep: gs.EditPass) -> None:
        """Append each copied title whose de jure liege is an existing title to that parent's list; and (step 1c)
        move each re-parented campaign barony from its old county's list to its 1.20 county's, when that county
        is a campaign title (a copied county lists it already: ``keep``). One rewrite per parent list."""
        tm = self.tr.spaces["title"]
        children: dict[int, list[int]] = defaultdict(list)       # save parent id -> ids appended
        removed: dict[int, set[int]] = defaultdict(set)          # save parent id -> ids taken out
        rv = self.ref_titles()
        for t in sorted(self.carry["title"]):
            p = rv.de_jure(t)
            if p is not None and p in tm.join:
                children[tm.join[p]].append(tm.translate(t))
                self.report.seams += 1
        # the campaign's own re-parented titles (X2: one list): each leaves its old parent's list where it had one,
        # and joins its new parent's list when that parent is a campaign title (a copied parent lists it: ``keep``)
        for kind, s, old, new, _ in self.title_moves():
            if old is not None:
                removed[old].add(s)
            if new is not None:
                children[new].append(s)
        parents = set(children) | set(removed)
        if not parents:
            return
        blocks = {i: e for i, e in T.entries(self.save, TITLES) if i in parents}
        for parent in sorted(parents):
            e = blocks.get(parent)
            if e is None:
                continue
            kids, gone = children.get(parent, []), removed.get(parent, set())
            lst = next((c for c in gs.iter_children(self.save, *e.body)
                        if c.key == b"de_jure_vassals" and c.block is not None), None)
            if lst is not None:
                have = [int(x) for x in self.save[lst.block.open + 1:lst.block.close].split() if x.isdigit()]
                ids = [x for x in have if x not in gone] + [k for k in kids if k not in have]
                if not gone:            # only appends: insert at the close, the campaign's text untouched
                    add = " ".join(str(k) for k in kids if k not in have).encode()
                    if add:
                        ep.add(gs.Edit(lst.block.close, lst.block.close, add + b" ", "transplant", "seam"))
                else:
                    ep.add(gs.Edit(lst.block.open + 1, lst.block.close,
                                   (" " + " ".join(map(str, ids)) + " ").encode(), "transplant", "seam"))
            elif kids:
                at = self.save.rfind(b"\n", 0, e.close) + 1
                ep.add(gs.Edit(at, at, b"\tde_jure_vassals={ " + " ".join(map(str, kids)).encode() + b" }\n",
                               "transplant", "seam"))
            if children.get(parent):
                self.report.seam_parents += 1

    def _claim_seams(self, ep: gs.EditPass) -> None:
        """A copied character's claims on CAMPAIGN titles reach those titles' claimant lists too. A claim is written
        twice, on the claimant (``claim={ { title=N } }``) and in the title's ``claim`` list; a copied character
        brings his side from the reference, but a campaign title's row is the campaign's, so he was never in its list
        (E22, 2026-11-23: 437 one-sided claims on the v17 line, 784 on the route, 0 in the 1.8 original; the game
        keeps them as written). A copied title brings its own list from the reference, already in step."""
        cm, tm = self.tr.spaces["character"], self.tr.spaces["title"]
        ents = self.entries("living")
        add: dict[int, list[int]] = defaultdict(list)            # campaign title (save id) -> claimants (output ids)
        for i in sorted(self.carry["character"]):
            if i in cm.join or (e := ents.get(i)) is None:
                continue
            if m := _CLAIM_LIST.search(self.ref, e.open, e.close):
                for t in _CLAIM_ONE_TITLE.finditer(m.group(1)):
                    if (r := int(t.group(1))) in tm.join:
                        add[tm.join[r]].append(cm.translate(i))
        if not add:
            return
        blocks = {i: e for i, e in T.entries(self.save, TITLES) if i in add}
        for s in sorted(add):
            if (e := blocks.get(s)) is None:
                continue
            m = _TITLE_CLAIMANTS.search(self.save, e.open, e.close)
            have = set(m.group(1).split()) if m else set()
            new = [str(c) for c in dict.fromkeys(add[s]) if str(c).encode() not in have]
            if not new:
                continue
            if m:                                   # append inside the title's list, the campaign's text untouched
                ep.add(gs.Edit(m.end() - 1, m.end() - 1, (" ".join(new) + " ").encode(), "transplant", "claim seam"))
            else:                                   # the title had no claimants: a list after its opening line
                at = self.save.find(b"\n", e.open) + 1
                ep.add(gs.Edit(at, at, b"\tclaim={ " + " ".join(new).encode() + b" }\n", "transplant", "claim seam"))
            self.report.claim_seams += len(new)

    def _name_mirror_cases(self, head: dict) -> None:
        """The mirror of the mixed case (director 2026-10-26 15:5x): a copied barony inside a CAMPAIGN county,
        held by a copied ruler who also holds land outside that county, goes with its county to the campaign
        holder on load (re-save of e2e_1c5: 4, the Chinese emperor's baronies in campaign counties). Named."""
        tm = self.tr.spaces["title"]
        rv = self.ref_titles()
        ref_dj = {r: rv.de_jure(r) for r in rv.ids() if rv.de_jure(r) is not None}
        ref_holder = {r: rv.holder(r) for r in rv.ids() if rv.holder(r) is not None}
        held: dict[int, list[int]] = defaultdict(list)
        for r, h in ref_holder.items():
            held[h].append(r)
        keys = self.title_keys()
        for r in sorted(self.carry["title"]):
            k = keys.get(r, "")
            c, h = ref_dj.get(r), ref_holder.get(r)
            if not k.startswith("b_") or c not in tm.join or h is None or not self.keep("character", h, "holder"):
                continue
            x = head.get(tm.join[c], (None, None, None))[1]           # the campaign county's holder
            if x is None or x == self.tr.spaces["character"].translate(h):
                continue
            if all(keys.get(t, "").startswith("b_") and ref_dj.get(t) == c for t in held[h]):
                continue                                              # a lone baron: not this case
            self.report.reparent_cases["goes with its county"] += 1
            self.report.reparent_left.append({
                "barony": k, "county now": self.save_title_key(tm.join[c]), "county in 1.20": self.save_title_key(
                    tm.join[c]), "holder": self.tr.spaces["character"].translate(h), "case": "goes with its county",
                "reason": f"goes with its 1.20 county to the campaign holder {x}", "goes to": x})

    def _reparent(self, ep: gs.EditPass) -> None:
        """Step 1c: each re-parented barony points at its 1.20 county (de jure and de facto, as the engine
        requires of a barony); a baron-only holder's contract binds them to that county's holder."""
        plan = self.reparent_plan()
        head = self._ent["_reparent_head"]
        rep = self.report
        stitles = dict(T.entries(self.save, TITLES)) if plan else {}
        settled = self.settled_baronies()
        for b, (old, want, case) in sorted(plan.items()):
            rep.reparent_cases["settled (1c-bis)" if b in settled else case] += 1
            if not self.reparented(b):
                rep.reparent_left.append({"barony": head[b][0], "county now": self.save_title_key(old) if old
                                          else None, "county in 1.20": self.title_keys().get(want[1], "")
                                          if want[0] == "ref" else self.save_title_key(want[1]),
                                          "holder": head[b][1], "case": case,
                                          "reason": {"capital": "capital of its 1.20 county (the county's "
                                                                "holder always holds it)",
                                                     "mixed": "the holder also holds land outside the 1.20 "
                                                              "county; one person cannot have two lieges. R56 files "
                                                              "it under that county afterwards, and the holder keeps "
                                                              "it (addendum S)"
                                                     }.get(case, case),
                                          # a mixed barony stays with its holder since 0.6.177 (R56); the county's
                                          # holder before the plans named the wrong lord besides (b_couvin)
                                          "goes to": None if case == "mixed" else self.county_holder(want, head)})
                continue
            new = str(self._out_title(want)).encode()
            e = stitles[b]
            for fld in (b"de_jure_liege", b"de_facto_liege"):
                m = re.search(rb"\n\t" + fld + rb"=(\d+)", self.save[e.open:e.close])
                if m:
                    ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), new, "transplant", "1c " + fld.decode()))
                else:
                    at = self.save.rfind(b"\n", 0, e.close) + 1
                    ep.add(gs.Edit(at, at, b"\t" + fld + b"=" + new + b"\n", "transplant", "1c " + fld.decode()))
        # S3: an orphan campaign title gets its 1.20 de jure parent
        tmo = self.tr.spaces["title"]
        moves = self.title_moves()
        for kind, s, _, _, p in moves:
            if kind != "S3":
                continue
            e = stitles.get(s) if stitles else dict(T.entries(self.save, TITLES)).get(s)
            if e is None:
                continue
            at = self.save.rfind(b"\n", 0, e.close) + 1
            new_p = tmo.join[p] if p in tmo.join else tmo.translate(p)
            ep.add(gs.Edit(at, at, f"\tde_jure_liege={new_p}\n".encode(), "transplant", "S3 de jure parent"))
            rep.orphans_reparented.append(f"{self.save_title_key(s)} -> {self.title_keys().get(p, '')}")
        # S4: a campaign county moving into a new duchy points at it
        s4 = [(s, p) for kind, s, _, _, p in moves if kind == "S4"]
        if s4 and not stitles:
            stitles = dict(T.entries(self.save, TITLES))
        for s, p in s4:
            e = stitles[s]
            m = re.search(rb"\n\tde_jure_liege=(\d+)", self.save[e.open:min(e.close, e.open + 4096)])
            ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), str(tmo.translate(p)).encode(), "transplant",
                           "S4 new-duchy de jure"))
            rep.counties_to_new_duchies.append(f"{self.save_title_key(s)} -> {self.title_keys().get(p, '')}")
        # B4: a campaign county takes the fresh game's duchy where the campaign already has it (S7); the report marks
        # each that moves into a duchy held outside the player's realm (the realm by holder: land.Land, E15)
        s7 = [(s, old, d) for kind, s, old, d, _ in moves if kind == "S7"]
        if s7:
            from .land import Land
            if not stitles:
                stitles = dict(T.entries(self.save, TITLES))
            realm, sv = Land(self.save).realm(), self.save_titles()
            for s, old, d in s7:
                e = stitles[s]
                m = re.search(rb"\n\tde_jure_liege=(\d+)", self.save[e.open:min(e.close, e.open + 4096)])
                if m is None:
                    continue
                ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), str(d).encode(), "transplant",
                               "S7 redrawn de jure"))
                h = sv.holder(d)
                outside = "; the duchy is held outside the realm" if h is not None and str(h).encode() not in realm \
                    else ""
                rep.counties_redrawn.append(f"{self.save_title_key(s)}: {self.save_title_key(old)} -> "
                                            f"{self.save_title_key(d)}{outside}")
        self._name_mirror_cases(head)
        # campaign characters' entries, each edited once: contract lists, domains, court (1c and 1c-bis)
        ops: dict[int, dict] = defaultdict(lambda: {"vc_drop": set(), "vc_add": [], "dom_drop": set(),
                                                    "dom_add": [], "employer": None})
        for cid, start, old, new in self.contract_moves():
            close = gs.match_brace(self.save, start)
            lg = re.search(rb"\n\t+liege=(\d+)", self.save[start:close])
            ep.add(gs.Edit(start + lg.start(1), start + lg.end(1), str(new).encode(), "transplant", "1c contract"))
            ops[old]["vc_drop"].add(cid)
            rep.contracts_moved += 1
        for x, cids in self._ent.get("_gains_left", {}).items():
            ops[x]["vc_add"].extend(cids)
        for x, cids in self._ent.get("_attach_gains", {}).items():   # attach_plan: campaign lieges gain vassals
            ops[x]["vc_add"].extend(cids)
        self._settle_save_side(ep, stitles, head, ops)
        self._kept_save_side(ep, ops)
        self._arena_save_side(ep, stitles, ops)
        for d, info in self.duchy_holders().items():  # B1: the new duchy joins its duke's domain, and is reported
            ops[info["holder"]]["dom_add"].append(tmo.translate(d))
            limit = f"; over the duchy limit: holds {info['duchies']} duchies" if info["over_limit"] else ""
            rep.duchy_holders.append(f"{self.title_keys().get(d, '')} -> {info['holder']} (from "
                                     f"{self.save_title_key(info['old'])}){limit}")
        chars = self._save_chars()
        self._titleless_campaign_contracts(ep, chars, ops)
        for c, op in ops.items():
            ent = chars.get(c)
            if ent is None:
                continue
            text = self.save[ent.start:ent.end]
            new = _edit_landed_list(text, b"vassal_contracts", add=op["vc_add"], drop=op["vc_drop"])
            if op["dom_add"] or op["dom_drop"]:
                new = _edit_landed_list(new, b"domain", add=op["dom_add"], drop=op["dom_drop"])
                new = _primary_first(new, self.output_title_key)      # a promoted baron's county is his primary
                rc = re.search(rb"\n\t\trealm_capital=(\d+)", new)
                left = re.search(rb"\n\t\tdomain=\{([^}]*)\}", new)
                ids = left.group(1).split() if left else []
                if rc and int(rc.group(1)) in op["dom_drop"]:
                    new = _set_landed_scalar(new, b"realm_capital", int(ids[0]) if ids else None)
            if op["employer"] is not None:
                new = _set_employer(new, op["employer"])
            if new != text:
                ep.add(gs.Edit(ent.start, ent.end, new, "transplant", "1c character"))

    def _titleless_campaign_contracts(self, ep: gs.EditPass, chars: dict, ops: dict) -> None:
        """E56 (the director's reattach design, addendum D (5)): a contract the campaign's own save already carries
        whose vassal holds no title, after this update's domain edits, is removed and named, as the claim seams are
        written: the 1.20 path's 18 (v17, an older version of this tool's output; the 1.8.1 original has none). The
        liege's list drops it. A vassal with no court goes to his liege's when the liege holds land; otherwise he is
        named as at no court. Contracts another step already moves or removes are left to that step."""
        rep = self.report
        taken = {cid for cid, _s, _o, _n in self.contract_moves()} | {i for op in ops.values() for i in op["vc_drop"]}

        def domain_after(c: int) -> list[bytes]:
            ent = chars.get(c)
            m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.save[ent.start:ent.end]) if ent is not None else None
            op = ops.get(c)
            ids = [t for t in (m.group(1).split() if m else []) if op is None or int(t) not in op["dom_drop"]]
            return ids + ([str(t).encode() for t in op["dom_add"]] if op is not None else [])

        for path in ("vassal_contracts/active", "vassal_contracts/database"):
            try:
                ents = T.entries(self.save, path)
            except T.TranslationError:
                continue
            for i, e in ents:
                if i in taken:
                    continue
                body = self.save[e.open:e.close]
                v = re.search(rb"\n\t+vassal=(\d+)", body)
                lg = re.search(rb"\n\t+liege=(\d+)", body)
                if not v or int(v.group(1)) not in chars or domain_after(int(v.group(1))):
                    continue
                vid, liege = int(v.group(1)), int(lg.group(1)) if lg else None
                a, b = gs.removal_span(self.save, e.start, e.end)
                ep.add(gs.Edit(a, b, b"", "transplant", "E56 titleless vassal's contract removed"))
                went = chars.get(vid)
                has_court = re.search(rb"\n\t+employer=\d+", self.save[went.start:went.end]) is not None
                court = None
                if liege is not None:
                    ops[liege]["vc_drop"].add(i)
                    if not has_court and domain_after(liege):
                        ops[vid]["employer"] = court = liege
                rep.contracts_dropped.append({
                    "contract": i, "vassal": vid, "liege": liege,
                    "why": "the campaign's own contract; the vassal holds no title" + (
                        f"; to {court}'s court" if court is not None else
                        "" if has_court else "; he holds nothing and serves no court, as in your save; the game "
                        "treats him as a wanderer (a fresh 1.21 save has 4,457 such)")})

    def _write_swaps(self, ep: gs.EditPass, stitles: dict, ops: dict, rows, label: str, step: str) -> None:
        """The settlement's swap, on the save side, for holdings_plan's swaps and the arena consumer's alike: the
        capital to the county's holder, the barony the rule offers to the capital's holder; the two domains; a report
        row. A None id is a carried barony whose holder another plan already set (consumer 2b), left alone here.
        Rows: (county key, capital save id, giver, offered save id, holder)."""
        for k, cap_s, baron, got_s, holder in rows:
            for t, h in tuple(x for x in ((cap_s, holder), (got_s, baron)) if x[0] is not None):
                e = stitles.get(t)
                m = re.search(rb"\n\tholder=(\d+)", self.save[e.open:e.close]) if e is not None else None
                if m:
                    ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), str(h).encode(), "transplant", label))
            if cap_s is not None:
                ops[baron]["dom_drop"].add(cap_s)
                ops[holder]["dom_add"].append(cap_s)
            if got_s is not None:
                ops[baron]["dom_add"].append(got_s)
                ops[holder]["dom_drop"].add(got_s)
            self.report.kept_relinked.append({"holder": baron, "title": k, "liege": None, "why": (
                f"the settlement's {step}: gives the county's capital to {holder} and takes the barony it offers")})

    def _arena_save_side(self, ep: gs.EditPass, stitles: dict, ops: dict) -> None:
        """Unit 4, (i), the save side of ``arena_plan``: the county's holder becomes the capital's baron, the county
        joins his domain (his primary, by the ops pass) and leaves the winner's, and its de facto liege is the title
        of the liege the rule names. His contract follows by ``contract_moves``. Report rows."""
        for row in self.arena_plan():
            e = stitles.get(row["county"])
            if e is None:
                continue
            body = self.save[e.open:e.close]
            m = re.search(rb"\n\tholder=(\d+)", body)
            if m is None:
                continue
            ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), str(row["baron"]).encode(), "transplant",
                           "arena: the capital's holder is count"))
            df = re.search(rb"\n\tde_facto_liege=(\d+)", body)
            if df is not None:
                ep.add(gs.Edit(e.open + df.start(1), e.open + df.end(1), str(row["liege_title"]).encode(),
                               "transplant", "arena: de facto liege"))
            else:
                at = self.save.rfind(b"\n", 0, e.close) + 1
                ep.add(gs.Edit(at, at, f"\tde_facto_liege={row['liege_title']}\n".encode(), "transplant",
                               "arena: de facto liege"))
            ops[row["winner"]]["dom_drop"].add(row["county"])
            ops[row["baron"]]["dom_add"].append(row["county"])
            self.report.kept_relinked.append({
                "holder": row["baron"], "title": row["key"], "liege": self.save_title_key(row["liege_title"]),
                "why": f"the settlement's ({row['step']}): the capital's holder becomes count under {row['liege']}; "
                       f"{row['winner']} keeps his other titles"})
        # the swap: the count keeps the county, the capital's holder gives it to him for a barony the rule offers
        self._write_swaps(ep, stitles, ops, self.arena_swaps(), "arena: settlement swap", "exchange")
        # (a) moving the county: the county to the winner (holder, de facto liege, domains), then the same swap
        for row in self.arena_moves():
            e = stitles.get(row["county"])
            body = self.save[e.open:e.close] if e is not None else b""
            m = re.search(rb"\n\tholder=(\d+)", body)
            if m is None:
                continue
            ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), str(row["holder"]).encode(), "transplant",
                           "arena: the county to the winner"))
            if row["liege_title"] is not None:
                df = re.search(rb"\n\tde_facto_liege=(\d+)", body)
                if df is not None:
                    ep.add(gs.Edit(e.open + df.start(1), e.open + df.end(1), str(row["liege_title"]).encode(),
                                   "transplant", "arena: de facto liege"))
                else:
                    at = self.save.rfind(b"\n", 0, e.close) + 1
                    ep.add(gs.Edit(at, at, f"\tde_facto_liege={row['liege_title']}\n".encode(), "transplant",
                                   "arena: de facto liege"))
            ops[row["giver"]]["dom_drop"].add(row["county"])
            ops[row["holder"]]["dom_add"].append(row["county"])
            self.report.kept_relinked.append({
                "holder": row["holder"], "title": row["key"],
                "liege": self.save_title_key(row["liege_title"]) if row["liege_title"] is not None else None,
                "why": f"the settlement's (a): the county and its capital to its winner; {row['giver']} takes the "
                       f"barony it offers, as his vassal"})
        self._write_swaps(ep, stitles, ops, [r["swap"] for r in self.arena_moves()], "arena: settlement swap",
                          "(a)")

    def _kept_save_side(self, ep: gs.EditPass, ops: dict) -> None:
        """R15's held titles, the campaign side: the holder gains the regained titles in his domain (primary first,
        by the ops pass) and the moved contracts in his list; his own titles whose de facto liege R15 stripped, or
        his old primary under a new one, point where holdings_plan says."""
        hp = self.holdings_plan()
        if not hp["holders"]:
            return
        km = self.tr.spaces["vassal_contract"]
        for h, d in hp["holders"].items():
            ops[h]["dom_add"].extend(d["dom_add"])
        for i, (h, _x) in hp["contracts"].items():
            ops[h]["vc_add"].append(km.translate(i))
        for i, (old, new, path) in sorted(hp["contract_moves"].items()):   # a baron's contract follows his county
            e = dict(T.entries(self.save, path)).get(i)
            m = re.search(rb"(\n\t+liege=)(\d+)", self.save[e.open:e.close]) if e is not None else None
            if m is None:
                continue
            ep.add(gs.Edit(e.open + m.start(2), e.open + m.end(2), str(new).encode(), "transplant",
                           "R15 kept: contract liege"))
            ops[old]["vc_drop"].add(i)
            ops[new]["vc_add"].append(i)
        stitles = dict(T.entries(self.save, TITLES))
        # consumer (2), (a): the swap inside a successor county: the capital to the county's holder, the barony the
        # settlement offers to the capital's baron (his contract follows by contract_moves above)
        self._write_swaps(ep, stitles, ops, hp.get("swaps", []), "R15 kept: settlement swap", "(a)")
        for h, d in hp["holders"].items():
            for s, liege in sorted(d["liege_fix"].items()):
                e = stitles.get(s)
                if e is None:
                    continue
                m = re.search(rb"\n\tde_facto_liege=(\d+)", self.save[e.open:e.close])
                if m and liege is not None:
                    ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), str(liege).encode(), "transplant",
                                   "R15 kept: de facto liege"))
                elif m is None and liege is not None:
                    at = self.save.rfind(b"\n", 0, e.close) + 1
                    ep.add(gs.Edit(at, at, f"\tde_facto_liege={liege}\n".encode(), "transplant",
                                   "R15 kept: de facto liege"))
        for op in ops.values():
            op["dom_add"] = list(dict.fromkeys(op["dom_add"]))

    def _settle_save_side(self, ep: gs.EditPass, stitles: dict, head: dict, ops: dict) -> None:
        """Step 1c-bis, the campaign side: the new holder gains the county (and a carried capital, and a capital a
        landless baron gives up) in his domain and the copied barons' contracts in his list; a capital baron who
        is not the new count gives his barony to him, loses his contract and goes to his court. Report rows."""
        settle = self.settle_plan()
        if not settle:
            return
        rep = self.report
        tm, km = self.tr.spaces["title"], self.tr.spaces["vassal_contract"]
        contracts = {}
        for path in ("vassal_contracts/database", "vassal_contracts/active"):
            try:
                for i, e in T.entries(self.save, path):
                    v = re.search(rb"\n\t+vassal=(\d+)", self.save[e.open:e.close])
                    lg = re.search(rb"\n\t+liege=(\d+)", self.save[e.open:e.close])
                    if v:
                        contracts[int(v.group(1))] = (i, e, int(lg.group(1)) if lg else None)
            except T.TranslationError:
                continue
        for c, d in settle.items():
            new, c_out = d["new"], tm.translate(c)
            ops[new]["dom_add"].append(c_out)
            if d["capital"] is not None:
                ops[new]["dom_add"].append(tm.translate(d["capital"]))
            ops[new]["vc_add"].extend(km.translate(i) for i in d["carried_contracts"])
            for s, fate in sorted(d["baronies"].items()):
                baron = head[s][1]
                if fate == "landless":
                    e = stitles[s]
                    m = re.search(rb"\n\tholder=(\d+)", self.save[e.open:e.close])
                    if m:
                        ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), str(new).encode(), "transplant",
                                       "1c-bis capital holder"))
                    ops[baron]["dom_drop"].add(s)
                    ops[new]["dom_add"].append(s)
                    ops[baron]["employer"] = new
                    ct = contracts.get(baron)
                    if ct is not None:
                        i, ce, lg = ct
                        a, b = gs.removal_span(self.save, ce.start, ce.end)
                        ep.add(gs.Edit(a, b, b"", "transplant", "1c-bis contract removed"))
                        if lg is not None:
                            ops[lg]["vc_drop"].add(i)
                elif fate == "swap":
                    # consumer (1b): the capital goes to the new count, the barony the rule offers goes to the baron;
                    # his contract stays and follows the county's count (contract_moves)
                    x_s = d["swaps"][s]
                    for t, h in ((s, new), (x_s, baron)):
                        e = stitles[t]
                        m = re.search(rb"\n\tholder=(\d+)", self.save[e.open:e.close])
                        if m:
                            ep.add(gs.Edit(e.open + m.start(1), e.open + m.end(1), str(h).encode(), "transplant",
                                           "1c-bis swap"))
                    ops[baron]["dom_drop"].add(s)
                    ops[new]["dom_add"].append(s)
                    ops[new]["dom_drop"].add(x_s)
                    ops[baron]["dom_add"].append(x_s)
                elif fate == "count" and baron != (head.get(d["old_county"], ("", None, None))[1]):
                    ops[baron]["dom_add"].append(c_out)          # a promoted family baron (already added if new)
                rep.settled.append({
                    "barony": head[s][0], "old county": self.save_title_key(d["old_county"]) if d["old_county"]
                    else None, "old count": head.get(d["old_county"], ("", None, None))[1],
                    "new county": self.title_keys().get(c, ""), "old holder": self.tr.spaces["character"]
                    .translate(d["x"]), "new holder": new, "branch": d["branch"], "baron": baron,
                    "settlement": "; ".join(x for x in (d.get("settled_by"), d.get("settle_note")) if x) or None,
                    "baron's fate": {"count": "holds the county", "vassal": f"keeps the barony, vassal of {new}",
                                     "liege": (f"keeps the barony as he holds it; his own realm does not move "
                                               f"under {new}") if d["branch"].startswith("the settlement's won (")
                                     else f"keeps the barony; the county's count, {new}, is his vassal",
                                     "swap": f"gives the capital to {new} and takes "
                                             f"{head.get(d['swaps'].get(s), ('?',))[0]} from him, as his vassal",
                                     "landless": f"landless at {new}'s court: capital of the county; no built "
                                                 "barony free in it"}[fate]})
            for r in d["x_kept"]:
                rep.settled.append({
                    "barony": self.title_keys().get(r, ""), "old county": None, "old count": None,
                    "new county": self.title_keys().get(c, ""), "old holder": self.tr.spaces["character"]
                    .translate(d["x"]), "new holder": self.tr.spaces["character"].translate(d["x"]),
                    "branch": d["branch"], "baron": self.tr.spaces["character"].translate(d["x"]),
                    "baron's fate": "held by the displaced ruler, left with him"})
        # de-duplicate: a promoted baron is also "new"
        for op in ops.values():
            op["dom_add"] = list(dict.fromkeys(op["dom_add"]))

    def _counters_and_lookups(self, ep: gs.EditPass) -> None:
        rep = self.report
        coa = self.tr.spaces["coat_of_arms"]
        if self.carry["coat_of_arms"]:
            blk = gs.locate(self.save, "coat_of_arms")
            hits = T._depth0_scalars(self.save, blk, "next_id")
            new = self.tr.coa_next_id([coa.translate(i) for i in self.carry["coat_of_arms"]])
            if hits:
                c = hits[-1]
                ep.add(gs.Edit(c.value_start, c.value_end, str(new).encode(), "transplant", "coat next_id"))
            else:
                at = self.save.rfind(b"\n", 0, blk.close) + 1
                ep.add(gs.Edit(at, at, f"\tnext_id={new}\n".encode(), "transplant", "coat next_id"))
            rep.coa_next_id = (self.tr.save_coa_next_id, new)
        if self.tr.new_traits and self.carry["character"]:
            tl = gs.find_section(self.save, "traits_lookup")
            ep.add(gs.Edit(tl.close, tl.close, (" ".join(self.tr.new_traits) + " ").encode(), "transplant",
                           "traits"))
            rep.traits_appended = len(self.tr.new_traits)
        rl = T.character_lookup(self.ref)
        cm = self.tr.spaces["character"]
        adds = [f"\t{h}={cm.translate(c)}\n" for h, c in sorted(rl.items()) if c in self.carry["character"]]
        if adds:
            cl = gs.find_section(self.save, "character_lookup")
            at = self.save.rfind(b"\n", 0, cl.close) + 1
            ep.add(gs.Edit(at, at, "".join(adds).encode(), "transplant", "character_lookup"))
            rep.character_lookup_added = len(adds)
