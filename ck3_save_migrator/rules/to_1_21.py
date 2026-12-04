"""The rules of the to_1_21 pack: decision C's pre-load pass (patch day, OPEN-QUESTIONS Q261117-04).

The save stays stamped 1.20, so the player's first load in 1.21 converts it. Before that load, these rules write what
the game's own conversion would lose and keep when it is already there. The loop measured both on 2026-11-17 by
loading the results in 1.21.0 and saving (private/data/runs/2026-11-17__19-50-08__s6-wonders-resave and
…19-55-56__s7-roads120-resave):
- R33 the wonders (carry_1_21.carry_wonders): 133 of 134 kept by the conversion, each in its slot with its building;
- R34 the roads (roads.transplant_roads from the 1.21 reference): 4,201 of 4,201 kept, tiers intact.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..savefile import CK3Save, read_save

_EMPTY_ROADS = b"roads={\n\tdatabase={\n\t}\n}\n"


# Three pairs of rules carry the same 1.20 buildings into 1.21 districts, once in each phase: R33, R41 and R48 read
# the save's own buildings before the game converts it (phase one); R35, R42 and R45 read the witness, the player's
# last 1.20 save, and write into a save the game already converted (phase two). Each pair has one body below, and
# the source is its argument: ``witness`` None is phase one. What else differs between the phases follows from that,
# and is said where it happens. The phase-two rules keep their date guard (repair_1_21._same_date) in front.

def _no_districts(ctx) -> bool:
    return ctx.game_dir is None or not (Path(ctx.game_dir) / "common" / "districts").is_dir()


def carry_wonders_rule(save: CK3Save, ctx, rule, witness: bytes | None):
    """R33 and R35: each holding's built wonder, great work and duchy-capital building, written as its 1.21 district,
    from the save itself (``witness`` None) or from the witness."""
    from ..carry_1_21 import carry_wonders
    from ..host_rules import load
    if _no_districts(ctx):
        return rule.result(extra={"skipped": f"no 1.21 game data at {ctx.game_dir}"})
    r = carry_wonders(save.gamestate, load(str(ctx.game_dir)), witness=witness)
    if r.carried:
        save.set_gamestate(r.gamestate)
    return rule.result(matched=len(r.carried) + len(r.unmapped) + len(r.skipped), edited=len(r.carried),
                       extra={"carried": len(r.carried),
                              "unmapped": sorted({b for _, b, _ in r.unmapped}),
                              "refused": sorted({b for _, b, _ in r.skipped})})


def carry_districts_rule(save: CK3Save, ctx, rule, witness: bytes | None):
    """R41 and R42: the regular buildings, written as 1.21 regular districts where the game's rules allow them, from
    the save itself before the conversion (``witness`` None) or from the witness into the districts the conversion left
    empty; every building not written is named (open, refused, dropped)."""
    import collections
    import re
    from ..carry_1_21 import carry_districts, load_successors
    from ..district_lint import Facts, province_facts, stage_two_facts
    from ..host_rules import load
    if _no_districts(ctx):
        return rule.result(extra={"skipped": f"no 1.21 game data at {ctx.game_dir}"})
    host = load(str(ctx.game_dir))
    g, game = save.gamestate, str(ctx.game_dir)
    before = witness is None
    # the holder's government, the culture's innovations and the province's buildings (stage_two_facts, as R45/R48
    # have them): without them every tribal row was skipped and every row behind an innovation refused (S2 step 1,
    # 2026-11-29; the 2026-11-25 successor proposal's decision 2b)
    if before:
        # a 1.20 save has no province sizes yet; the conversion sets every province to size 1, two regular slots (R40
        # raises sizes after the load, in phase two)
        # and its county capitals are 1.21's (the map moved some: province 3204 lost its capital, and its walls with
        # it); the districts do not exist yet, so they are inserted
        facts = stage_two_facts(g, game, {k: Facts(v.place, 1)
                                          for k, v in province_facts(g, game, capitals="game").items()})
    else:
        # the converted save has its sizes and capitals, and the districts the conversion left empty. "raise": the
        # district's primary goes to the level its buildings need (the recommended answer; djdarcy's choice between
        # raise and cap is pending, HOLD 2026-11-19 13:49)
        facts = stage_two_facts(g, game, province_facts(g, game))
    source, table = (g if before else witness), load_successors()
    # district_rank=invested: districts ordered by what their old buildings cost to build up, from the 1.20 costs
    # the tool ships (a player who has updated no longer has the 1.20 files); without them, by the sum of old tiers
    from ..building_costs import invested, shipped_costs
    costs = shipped_costs()
    spent = invested(costs) if costs else None

    def carry(answer):
        return carry_districts(g, host, source, facts, table, tier_policy="raise", insert=before,
                               lost_buildings=answer, invested=spent)
    # the lost_buildings question: grow is run first, so the question can say what it would do; strict re-runs
    from ..choices import Asker
    r = carry("grow")
    asker = ctx.state.get("asker") or Asker()
    answer = _lost_buildings_answer(asker, r.grown)
    if answer == "strict":
        r = carry("strict")
    if r.written:
        save.set_gamestate(r.gamestate)
    copied = []
    if before:
        # the route from an old save fed a 1.21 reference: provinces the transplant copied keep the reference's own
        # districts, which the down-shaper stripped (R41 on the K7 route; 3,814 holdings on v17's chain)
        from ..carry_1_21 import carry_reference_districts
        t = ctx.state.get("transplant")
        down = getattr(t, "down", None)
        if down is not None and getattr(down, "copied", None):
            g = save.gamestate
            rc = carry_reference_districts(g, getattr(down, "ref", None) or t.ref, host, facts, down.copied)
            copied = rc.written
            if rc.written:
                save.set_gamestate(rc.gamestate)
            r.refused.extend(rc.refused)
            r.dropped.extend(rc.dropped)
    fam = lambda k: re.sub(r"_\d+$", "", k)   # noqa: E731
    extra = {"districts": len(r.written), "buildings": sum(len(k) for _, _, k, _ in r.written),
             "lost_buildings": answer, **_grown_report(save.gamestate, game, r.grown)}
    if before:
        extra["copied_provinces_districts"] = len(copied)
    # each building named, not only counted (docs/rules.md: "named in the report with the reason"; CHANGELOG 0.6.182:
    # the kept-though-locked ones "named"), capped with a count (2026-12-04)
    extra["kept_though_culture_locked"] = _named([f"{p}: {o} -> {k} (kept; the culture could not build it new)"
                                                  for p, o, k in r.kept_locked])
    extra["refused_named"] = _named([f"{p}: {o}: {w}" for p, o, w in r.refused])
    extra.update({"open": dict(collections.Counter(fam(k) for _, k, _ in r.open).most_common()),
                  "refused": dict(collections.Counter(fam(k) for _, k, _ in r.refused).most_common()),
                  "dropped": dict(collections.Counter(w for _, _, w in r.dropped).most_common())})
    return rule.result(matched=len(r.written) + len(copied) + len(r.open) + len(r.refused) + len(r.dropped),
                       edited=len(r.written) + len(copied), extra=extra)


def _lost_buildings_answer(asker, grown: list) -> str:
    """The lost_buildings answer: asked (with grow's counts in the header) when a holding grew; an answer given in
    advance (--auto) holds whether or not one did, since strict also means each old building's first replacement only
    and nothing kept though culture-locked (2026-12-04: before, strict was consulted only when grow raised a
    holding). With no answer and nothing grown there is nothing to ask: grow, the default, stands."""
    if not grown and "lost_buildings" not in getattr(asker, "auto", {}):
        return "grow"
    header = (f"{len(grown)} holding(s) carry more districts than their settlement size gives room for; grow raises "
              f"their size by {sum(b - a for _, _, a, b, _ in grown)} level(s) in all.")
    return "grow" if asker.ask("lost_buildings", f"{len(grown)} holding(s)", header=header) == "g" else "strict"


NAMED_CAP = 40                # report lines naming single buildings: at most this many, then a count of the rest


def _named(rows: list[str]) -> list[str]:
    return rows[:NAMED_CAP] + ([f"... and {len(rows) - NAMED_CAP} more"] if len(rows) > NAMED_CAP else [])


SIZE_MONTHLY_CHANGE = 0.2     # common/defines NProvince PROVINCE_SIZE_BASE_MONTHLY_CHANGE: points a month toward the
#                               baseline (never under 0.1 once off it; modifiers can change it)


def _settles(b, n: int, level: int, value: int) -> str:
    """The report's settle point for a grown holding (the director, 2026-11-29: the settle point is for the report,
    not the write): the baseline with everything carried and fed (province_baseline.settles_at_many), the districts
    that hold there, and when the first of the others goes inactive at the base rate. Fed, since food depends on play.
    ``b`` is the province's Baseline, or the exception raised computing it."""
    if isinstance(b, Exception) or b is None:      # a report line must never stop the update
        return f"settle point not computed ({type(b).__name__})"
    # Both settle points on every line (the director's addendum C, 2026-12-04: never the fed figure alone; the proof
    # load showed Galway at baseline 20 with no food and 205 with half). Which one a holding reaches depends on its
    # market in play, which no update can know: the line gives the two ends and the food the written level asks.
    holds = min(n, b.slots)
    fed = (f"settles at {b.fed:.0f} fed (level {b.level}, {b.slots} slots): "
           + (f"all {n} districts hold" if holds >= n else f"{holds} of {n} districts hold"))
    if b.unfed_level is None:
        unfed = f"unfed it {b.unfed_settles or 'falls further'}"
    else:
        uh = min(n, b.unfed_slots)
        unfed = (f"unfed it {b.unfed_settles}: "
                 + (f"all {n} districts hold" if uh >= n else f"{uh} of {n} districts hold"))
    # how long a fall takes is the same for every holding (grow_note, in the report's header)
    return f"{fed}; {unfed}"


def _grown_report(g: bytes, game: str, grown: list) -> dict:
    """The report's lines for lost_buildings=grow: the holdings grown and the levels raised, in the player's realm and
    elsewhere (land.Land's realm, the barony's holder), and one line per holding."""
    if not grown:
        return {"grown": 0}
    from ..land import Land
    from ..mapdata import barony_provinces, water_neighbours
    land = Land(g)
    realm = land.realm()
    baronies = barony_provinces(Path(game))
    water = water_neighbours(Path(game))
    prov_barony = {str(p): b for b, p in baronies.items()}
    from ..province_baseline import settles_at_many
    try:                                           # the save indexed once for every grown holding (next-d)
        base = settles_at_many(g, Path(game), [int(x[0]) for x in grown], water=water, baronies=baronies)
    except Exception as exc:                       # a report line must never stop the update
        base = {int(x[0]): exc for x in grown}
    try:                                           # the food each size level asks, and what a missing point costs
        from ..province_baseline import game_facts
        from ..script_values import script_values
        food = game_facts(Path(game)).food
        opinion = abs(script_values(Path(game)).get("below_food_requirement_popular_opinion", 0.0))
    except Exception:
        food, opinion = {}, 0.0
    rows, split = [], {"realm": [0, 0], "elsewhere": [0, 0]}
    for pid, n, old, new, value in grown:
        b = prov_barony.get(pid, "")
        h = land.holder_of(b.encode()) if b else None
        side = "realm" if h in realm else "elsewhere"
        split[side][0] += 1
        split[side][1] += new - old
        asks = f", which asks {food[new]:g} food" if new in food else ""
        rows.append(f"{b or pid} ({pid}, {land.who(h)}, {side}): {n} districts; size level {old} -> {new} "
                    f"(written {value}{asks}); {_settles(base.get(int(pid)), n, new, value)}")
    # every size is written GROW_BAND_OFFSET above its level's floor and drifts at one listed rate, so the time before
    # a holding past its settle point loses a district is the same for all: said once (the director, 2026-12-04)
    from ..carry_1_21 import GROW_BAND_OFFSET
    years = round(GROW_BAND_OFFSET / SIZE_MONTHLY_CHANGE / 12)
    return {"grow_note": (f"A raised settlement keeps all its districts for about {years} years at the game's listed "
                          f"rate, if nothing changes; where it settles below its raised level, it then loses one "
                          f"district for each level it falls, the last in its list first. Where a settlement settles "
                          f"depends on its food: each line gives the settle point with its food met and with none. "
                          f"Food comes from the holding's market (cereals and meat), and each missing point lowers "
                          f"the settle point by one"
                          + (f" and costs {opinion:g} popular opinion." if opinion else ".")),
            "grown": len(grown), "levels_raised": sum(new - old for _, _, old, new, _ in grown),
            "grown_in_realm": split["realm"][0], "levels_raised_in_realm": split["realm"][1],
            "grown_elsewhere": split["elsewhere"][0], "levels_raised_elsewhere": split["elsewhere"][1],
            "grown_holdings": rows}


def carry_duchy_capitals_rule(save: CK3Save, ctx, rule, witness: bytes | None):
    """R48 and R45: the duchy-capital buildings, written as 1.21 duchy-capital districts where the province may hold
    one, from the save itself before the conversion (``witness`` None) or from the witness. The facts (holders, de
    jure chain, governments, the province's culture) come from the save being written."""
    from ..carry_1_21 import carry_duchy_capitals
    from ..district_lint import province_facts, stage_two_facts
    from ..host_rules import load
    if _no_districts(ctx):
        return rule.result(extra={"skipped": f"no 1.21 game data at {ctx.game_dir}"})
    g, game = save.gamestate, str(ctx.game_dir)
    before = witness is None
    # before the conversion the county capitals are 1.21's (as in R41); after it, the save's own
    facts = stage_two_facts(g, game, province_facts(g, game, capitals="game") if before else province_facts(g, game))
    r = carry_duchy_capitals(g, load(game), g if before else witness, facts)
    if r.written:
        save.set_gamestate(r.gamestate)
    written = [f"{p} {k} -> {d}" for p, k, d, _, _ in r.written]
    named = [f"{p} {k}: {w}" for p, k, w in r.named]
    if before:            # R48 has always reported its lists sorted and R45 in the carry's order; kept as they were
        written, named = sorted(written), sorted(named)
    return rule.result(matched=len(r.written) + len(r.named), edited=len(r.written),
                       extra={"written": written, "named": named})


def r33_wonders(save: CK3Save, ctx, rule):
    """Each holding's built wonder, great work and duchy-capital building, written as its 1.21 district (the same
    body as R35, which works from the witness after the conversion)."""
    return carry_wonders_rule(save, ctx, rule, None)


def r41_districts(save: CK3Save, ctx, rule):
    """The save's own regular buildings, written as 1.21 regular districts before the game converts it (phase one of
    the built-state carry; the same rule body as R42, which works from the witness after the conversion)."""
    return carry_districts_rule(save, ctx, rule, None)


def r48_duchy_capitals(save: CK3Save, ctx, rule):
    """The save's own duchy-capital buildings, written as 1.21 duchy-capital districts before the game converts it
    (S3's phase one, goal 2026-11-19__22-43-27; the same carry as R45, which works from the witness after the
    conversion). The facts come from the 1.20 save itself: holders, de jure chain, governments, the province's culture."""
    return carry_duchy_capitals_rule(save, ctx, rule, None)


def r53_prosperity_rename(save: CK3Save, ctx, rule):
    """Carry every culture's development innovations to the prosperity innovations 1.21 renamed them to, before the
    game converts the save (goal 2026-11-22__13-02-34, S1; the director's ruling, OPEN-LOOPS 2026-11-21 19:25).

    1.21 renamed ``innovation_development_01``-``_04`` to ``innovation_prosperity_01``-``_04`` (same era, group, icon
    and effect key). The game's conversion drops the old keys, so a carried culture loses its progress: on the
    founding campaign ``_01`` was done in 190 cultures and part-way in 67, and 21 cultures were fascinated by one; after
    the game's conversion, none. Each key is renamed in place with its progress, and the fascination marker with it;
    a ``prosperity`` entry already present is never overwritten. Needs nothing but the save."""
    from ..carry_1_21 import rename_development_innovations
    r = rename_development_innovations(save.gamestate)
    if r.renamed or r.markers:
        save.set_gamestate(r.gamestate)
    return rule.result(matched=sum(r.renamed.values()) + r.markers + r.kept_existing,
                       edited=sum(r.renamed.values()) + r.markers,
                       extra={"renamed": dict(r.renamed), "fascination markers renamed": r.markers,
                              "prosperity entries already there, kept": r.kept_existing,
                              "markers now on a finished innovation": r.marker_on_finished})


def _carved_by_the_rule(t, county: str, cap_holder: int, save_id: dict, sv) -> int:
    """The settlement rule's say on a carved county's count (unit 4, the 1.20 path's created counties): when its
    step (a) gives the county to a winner other than the capital's holder, the exchange names the capital's holder
    giving the capital, and the winner holds the barony offered, the county is the winner's; holdings_plan's swap
    then gives him the capital and the capital's holder the barony offered (c_vianden: Julienne count with
    b_vianden, Jacques takes b_diekirch; djdarcy's ruling, the settlement DWP). Otherwise the capital's holder (J)."""
    arenas = t.settle_arenas() if hasattr(t, "settle_arenas") else None
    a = arenas.get(county) if arenas else None
    if a is None:
        return cap_holder
    from .. import settlement as SR
    from ..transplant import arena_move
    cap = next((p for p in a.parts if p.required), None)
    if cap is None:
        return cap_holder

    def held_by(key):
        s = save_id.get(key)
        return sv.holder(s) if s is not None else None

    al = SR.settle(a)
    if al.step == "won":
        return al.holder if carved_won(a, al, cap_holder) else cap_holder
    return al.holder if arena_move(al, cap_holder, held_by(cap.id), cap.id, held_by) is not None else cap_holder


def _won_by_the_rule(t, county: str) -> int | None:
    """The holder the settlement rule gives a carved county that no campaign person holds a barony of (the 1.20
    path's 16: all of their baronies unheld, the land under a campaign lord's control): its "won" winner, on
    carved_won's conditions; None when the rule says otherwise (the game makes the county then, as before)."""
    arenas = t.settle_arenas() if hasattr(t, "settle_arenas") else None
    a = arenas.get(county) if arenas else None
    if a is None:
        return None
    from .. import settlement as SR
    al = SR.settle(a)
    return al.holder if al.step == "won" and carved_won(a, al, None) else None


def _decided_on(t, county: str) -> str:
    """The rung that decided a county the rule created, in the rule's own words ("more of the land", "the required
    part's land" ...), or "the only participant"."""
    from .. import settlement as SR
    a = t.settle_arenas().get(county)
    al = SR.settle(a)
    others = sorted((r for p, r in al.rungs.items() if p != al.holder), reverse=True)
    return SR._why(al.rungs[al.holder], others[0] if others else None)


def carved_won(a, al, row_holder: int) -> bool:
    """The settlement's "won" for a carved county another campaign person would get (c_bogen, c_echternach on the
    1.20 path), on the director's two conditions (2026-11-27): (1) the winner wins on the land or the title above,
    not on the capital's land alone -- the rung that separates him from the strongest other is not the last; (2)
    nobody holds fewer of the county's parts than before (the rule's own invariant, holdings_kept)."""
    from .. import settlement as SR
    if al.holder in (None, row_holder) or not al.rungs:
        return False
    top = al.rungs.get(al.holder)
    others = sorted((r for p, r in al.rungs.items() if p != al.holder), reverse=True)
    if top is None:
        return False
    if others:
        first = next((i for i, (x, y) in enumerate(zip(top, others[0])) if x != y), None)
        # condition (1) protects a sitting holder: with nobody in the county (``row_holder`` None), a win on the
        # capital's land is the designed tie-break (djdarcy, the settlement DWP addendum A; the director 2026-11-28:
        # c_andechs to 33580113). The tie steps after it (held land, territory; djdarcy 2026-11-28) are weaker still
        if first is None or (first >= SR.CAPITAL_RUNG and row_holder is not None):
            return False
    return not SR.holdings_kept(a, al)


def carved_counties(t, game_dir: Path, exclude: set[str],
                    kind_a: dict[str, int] | None = None) -> tuple[list[dict], dict[int, int]]:
    """E33 kind (b) (the we-create design, addenda J to P.7): counties 1.21 carved from counties that still exist,
    for which a campaign person holds a barony. Each gets one row {key, holder, successors=[county]} for
    holdings_plan, as kind (a)'s rows: the holder of its capital barony (J); else, when the capital is unheld or new
    land, the campaign holder of the county a held barony of it sat in (L). A county with no campaign-held barony is
    left to the game (the 19: the second stage). ``exclude`` holds the keys kind (a) already gives (R54's
    successors). Returns the rows and {ref county id: holder} for Transplant.carved. A county two campaign holders
    would both take is refused here, by name (P.4: never resolved to nobody)."""
    from .. import deadtitles as D
    parent, _ = D.title_tree(game_dir / "common" / "landed_titles")
    baronies: dict[str, list[str]] = {}
    for k, p in parent.items():                      # file order: the first barony under a county is its capital
        if k.startswith("b_") and p and p.startswith("c_"):
            baronies.setdefault(p, []).append(k)
    by_key = {k: i for i, k in t.title_keys().items()}
    sv = t.save_titles()
    save_id = {t.save_title_key(s): s for s in sv.ids()}
    rows, carved = [], {}
    created_by_rule: dict[str, str] = {}             # county -> the rung that decided it (the report)
    ledger = getattr(t, "claims", None)
    for c, bs in baronies.items():
        if c in save_id or c not in by_key:
            continue
        if c in exclude:
            # the claim ledger (observe only): kind (a) gives this county; record whom the carved step would have
            # given it to, its capital's holder, when that is someone else (c_gaeta: Flann by kind (a), Vacho here)
            cap0 = save_id.get(bs[0])
            h0 = sv.holder(cap0) if cap0 is not None else None
            if ledger is not None and kind_a and c in kind_a and h0 is not None:
                ledger.claim("holder", c, kind_a[c], "R54 kind (a)", "a removed title's successor, to its holder")
                ledger.claim("holder", c, h0, "R50 carved (excluded)", "its capital's holder", wins="first")
            continue
        cap = save_id.get(bs[0])
        h = sv.holder(cap) if cap is not None else None
        if h is not None:
            # the larger claim (djdarcy's rule 7, the director's R): when the old county's count holds more of the new
            # county's baronies than the capital's holder, the county would be his and an exchange is owed; that is
            # designed and not built (0 such on the founding campaign), so the update names it and does not guess
            old = sv.holder(sv.de_jure(cap)) if sv.de_jure(cap) is not None else None
            if old is not None and old != h:
                held = [sv.holder(save_id[b]) for b in bs if b in save_id]
                if held.count(old) > held.count(h):
                    raise ValueError(f"carved county {c}: the old county's count {old} holds more of it "
                                     f"({held.count(old)}) than the capital's holder {h} ({held.count(h)}); the "
                                     f"exchange this needs is not built")
        if h is None:
            held = [save_id[b] for b in bs[1:] if b in save_id and sv.holder(save_id[b]) is not None]
            # the county the capital's land was carved from; only when the capital is new land (absent from the
            # save), the county a held barony sat in (P.5; c_bogen, 2026-11-25: its capital's county and its baron's
            # county have different holders, and the capital's decides)
            olds = ({sv.de_jure(cap)} if cap is not None else {sv.de_jure(s) for s in held}) - {None}
            holders = {sv.holder(o) for o in olds} - {None}
            if not held or not holders:
                # no campaign-held barony: "we create" for the 19's population (the director, 2026-11-27): the
                # settlement rule's winner by the land under his control, else left to the game as before
                h = _won_by_the_rule(t, c)
                if h is None:
                    continue
                holders = {h}
                created_by_rule[c] = _decided_on(t, c)
            if len(holders) > 1:
                raise ValueError(f"carved county {c}: the counties its land came from have different campaign "
                                 f"holders ({sorted(holders)}); refusing to choose")
            h = next(iter(holders))
        before = h
        h = _carved_by_the_rule(t, c, h, save_id, sv)
        # the county the land was carved from: its record (development, control, culture, faith) is the new county's
        # starting record (E38 / GAME-BUGS #20: the game's own creation starts at 0 and loses it for good)
        src = sv.de_jure(cap) if cap is not None else next(
            (sv.de_jure(save_id[b]) for b in bs[1:] if b in save_id and sv.holder(save_id[b]) is not None), None)
        over = (f"created by the settlement rule: nobody held a barony of it; decided on {created_by_rule[c]}"
                if c in created_by_rule else None)
        if h != before and before is not None:  # the rule's winner over the holder J or P.5 named; what he keeps
            kept = [b for b in bs if b in save_id and sv.holder(save_id[b]) == before]
            over = f"by the settlement rule over {before}, who keeps {', '.join(kept) if kept else 'no barony here'}"
        rows.append({"key": bs[0], "holder": h, "successors": [c], "id": cap, "old_liege_key": None,
                     "parent": t.save_title_key(src) if src is not None else None, "settled_over": over})
        carved[by_key[c]] = h
    return rows, carved


def carved_title_dates(g: bytes, rows: list[dict]) -> bytes:
    """Each carved county's title dated the save's date, with a last history line of that date naming its holder (the
    director's compare, 2026-11-25: the carried entry kept the reference's ``date`` (963.1.1 for c_vianden, the day
    the reference's holder took it) and its history stopped there, so Jacques would show holding Vianden since 963 with
    no entry; an existing county ends its history with its holder at the title's date, and the game's own creation
    dates it at the save's date)."""
    from .. import gamestate as gs
    from .. import translate as T
    m = re.search(rb"\n\tmeta_date=([\d.]+)", g[:4096])
    if not m:
        return g
    day = m.group(1)
    want = {row["successors"][0] for row in rows}
    ep = gs.EditPass()
    for i, e in T.entries(g, "landed_titles/landed_titles"):
        k = T._depth0(g, e, T._KEY)
        if not k or k.decode() not in want:
            continue
        b = g[e.open:e.close]
        h = re.search(rb"\n\tholder=(\d+)", b)
        if not h:
            continue
        d = re.search(rb"\n\tdate=([\d.]+)", b)
        if d:
            ep.add(gs.Edit(e.open + d.start(1), e.open + d.end(1), day, "R50", f"{k.decode()} dated {day.decode()}"))
        hist = re.search(rb"\n\thistory=\{([^}]*)\}", b)
        line = day + b"=" + h.group(1)
        if hist:
            at = e.open + hist.end(1)
            ep.add(gs.Edit(at, at, b" " + line + b" ", "R50", f"{k.decode()} history: its holder"))
        elif h:
            at = e.open + h.end()
            ep.add(gs.Edit(at, at, b"\n\thistory={ " + line + b" }", "R50", f"{k.decode()} history: its holder"))
    return ep.apply(g) if ep.edits else g


# the county record's lived values, in the order a game-written save writes them (county_fertility, the nomad
# fertility, last; E39's ruling 2026-11-25: copied as a level)
_COUNTY_FIELDS = ("development", "development_progress", "prosperity", "prosperity_progress", "county_control",
                  "culture", "rite", "county_fertility")
_LEVELS_BEFORE_MODIFIERS = 4                         # development .. prosperity_progress come before timed modifiers


def _county_record_spans(g: bytes):
    """county_manager/counties's block, and a finder for one county's record at any indentation (the carry writes
    its records at column 0, a game-written save at two tabs): key -> (line start, open brace, close brace)."""
    from .. import gamestate as gs
    cm = gs.locate(g, "county_manager/counties")
    body = g[cm.open:cm.close]

    def record(key: str):
        m = re.search(rb"\n\t*" + re.escape(key.encode()) + rb"=\{", body)
        if not m:
            return None
        s = cm.open + m.end() - 1
        return cm.open + m.start() + 1, s, gs.match_brace(g, s)
    return cm, record


def _record_text(key: str, rec: bytes, modifiers: list[bytes] = ()) -> str:
    """A county record for ``key`` from the lived values of another record ``rec`` (its body), with the timed
    modifier blocks given placed where a game-written save puts them (after the development fields)."""
    lines = ""
    for n, f in enumerate(_COUNTY_FIELDS):
        if n == _LEVELS_BEFORE_MODIFIERS:
            lines += "".join("\t\t\t" + m.decode().strip() + "\n" for m in modifiers)
        v = re.search(rb"\n\t*" + f.encode() + rb"=([^\n]*)", rec)
        if v:
            lines += "\t\t\t" + f + "=" + v.group(1).decode() + "\n"
    return f"\t\t{key}={{\n{lines}\t\t}}\n"


def _put_records(g: bytes, cm, record, texts: dict[str, str], why: str):
    """Write each county's record text: a record already there (at any indentation) is REPLACED whole with its line,
    never left beside the new one (the director, 2026-11-25: c_vianden had two records; no game-written save has a
    county key twice); the rest are added before the section's closing line. Returns an EditPass's edits list."""
    from .. import gamestate as gs
    edits, add = [], []
    for c, text in texts.items():
        own = record(c)
        if own is not None:
            line_start = g.rfind(b"\n", cm.open, own[0]) + 1
            end = own[2] + 1
            end = end + 1 if g[end:end + 1] == b"\n" else end
            edits.append(gs.Edit(line_start, end, text.encode(), "R50", f"{c}: {why}"))
        else:
            add.append(text)
    if add:
        at = g.rfind(b"\n", cm.open, cm.close) + 1    # the start of the closing brace's line, before its indent
        edits.append(gs.Edit(at, at, "".join(add).encode(), "R50", why))
    return edits


def carved_county_records(g: bytes, rows: list[dict]) -> bytes:
    """Each carved county's record in county_manager/counties, copied from the county its land was carved from
    (the fields above, as the save writes them; the parent's timed modifiers stay its own). A record the carry
    already brought for it (the reference's, written at column 0) is REPLACED, never left beside the new one (the
    director, 2026-11-25: c_vianden had two records, the reference's and the parent's; no game-written save has a
    county key twice). E38 / GAME-BUGS #20: without this the game creates an empty record at its load (prosperity
    0, control 25), and 77 of 80 were still at 0 five game years later."""
    from .. import gamestate as gs
    cm, record = _county_record_spans(g)
    texts = {}
    for row in rows:
        c, p = row["successors"][0], row.get("parent")
        src = record(p) if p else None
        if src is not None:
            texts[c] = _record_text(c, g[src[1] + 1:src[2]])
    ep = gs.EditPass()
    for e in _put_records(g, cm, record, texts, "record from the county its land was carved from"):
        ep.add(e)
    return ep.apply(g) if ep.edits else g


def county_modifier_kinds(game_dir: Path | None) -> tuple[set[str], dict[str, str]]:
    """The game's county modifiers: (task-tied keys, key -> "flat" | "share" | "both" | "-"). Task-tied is read from
    the file that defines the modifier (common/modifiers/*task*, *councillor*: a councillor's or a councillor
    spouse's task; E39's read, 2026-11-25: a test on the key's name missed spouse_encouraged_growth_modifier). An
    effect field ending in _mult, _percent or _factor is a share; any other number is a flat amount per county."""
    tied, kinds = set(), {}
    if game_dir is None or not (game_dir / "common" / "modifiers").is_dir():
        return tied, kinds
    for f in sorted((game_dir / "common" / "modifiers").glob("*.txt")):
        text = f.read_text(encoding="utf-8-sig", errors="replace")
        task = bool(re.search(r"task|councillor", f.name))
        for m in re.finditer(r"(?m)^([A-Za-z0-9_]+)\s*=\s*\{", text):
            depth, end = 0, len(text)
            for j in range(m.end() - 1, len(text)):
                depth += {"{": 1, "}": -1}.get(text[j], 0)
                if depth == 0:
                    end = j
                    break
            eff = re.findall(r"\b([a-z_]+)\s*=\s*-?[\d.]+", text[m.end():end])
            share = any(e.endswith(("_mult", "_percent", "_factor")) for e in eff)
            flat = any(not e.endswith(("_mult", "_percent", "_factor")) for e in eff)
            kinds.setdefault(m.group(1), "both" if share and flat else "share" if share else "flat" if flat else "-")
            if task:
                tied.add(m.group(1))
    return tied, kinds


def split_county_records(g: bytes, removed: dict, tied: set[str], kinds: dict[str, str]) -> tuple[bytes, list[str]]:
    """E39 (the director's contract, 2026-11-25, from djdarcy's direction: "the development should mirror the original
    ... as they were originally the same county"): a county 1.21 removes hands its lived state to its land.

    ``removed``: {removed county: {"record": its record's body in the input, "new": successors new to the save,
    "kept": successors the save keeps, "capital": its old capital barony, "capital_in": the county holding that
    barony now, or None}}. Each NEW successor takes the removed county's levels and timed modifiers (expiry kept),
    replacing the record the carry brought. A kept successor keeps its own record. A task-tied modifier (``tied``)
    follows the old capital barony into whichever county holds it now, a kept one included (added beside its own,
    not when it already carries the key); with the barony gone it is dropped and named. ``council_tasks`` is never
    copied. Returns the gamestate and one report line per removed county, plus the flat modifiers copied to more
    than one county (each counts once per county until it expires)."""
    from .. import gamestate as gs
    cm, record = _county_record_spans(g)
    texts, lines, flat_many = {}, [], []
    for key, d in sorted(removed.items()):
        rec = d["record"]
        mods = [m.group(0) for m in re.finditer(rb"timed_modifier=\{[^{}]*\}", rec)]
        name = lambda m: re.search(rb'modifier="?(\w+)"?', m).group(1).decode()           # noqa: E731
        expiry = lambda m: (re.search(rb"expiration_date=([\d.]+)", m) or re.search(rb"()", m)).group(1).decode()  # noqa
        land = [m for m in mods if name(m) not in tied]
        for c in d["new"]:
            texts[c] = _record_text(c, rec, land)
        vals = {f: v.group(1).decode() for f in _COUNTY_FIELDS
                if (v := re.search(rb"\n\t*" + f.encode() + rb"=([^\n]*)", rec))}
        said = ", ".join(f"{f.replace('_', ' ')} {v}" for f, v in vals.items())
        line = f"{key}: {', '.join(d['new']) or 'no successor new to the save'} took {said or 'no record'}"
        if land and d["new"]:
            line += f"; modifiers copied: {', '.join(name(m) for m in land)}"
            n = len(d["new"])
            flat_many += [f"{name(m)} ({kinds.get(name(m))}): {n} counties from {key}, until {expiry(m)}"
                          for m in land if n > 1 and kinds.get(name(m)) in ("flat", "both")]
        for m in (m for m in mods if name(m) in tied):
            to = d.get("capital_in")
            if to is None:
                line += f"; {name(m)} (a task's, to {expiry(m)}) dropped: its capital {d.get('capital')} is gone"
            elif to in d["new"]:
                texts[to] = _record_text(to, rec, land + [m])
                line += f"; {name(m)} (a task's) to {to}, which holds its capital {d.get('capital')}"
            else:
                own = texts.get(to)
                cur = own.encode() if own is not None else None
                if cur is None:
                    sp = record(to)
                    cur = g[sp[0]:sp[2] + 1] if sp is not None else None
                if cur is None:
                    line += f"; {name(m)} (a task's, to {expiry(m)}) dropped: {to} has no record"
                elif re.search(rb'modifier="?' + re.escape(name(m).encode()) + rb'"?\s', cur):
                    line += f"; {name(m)} (a task's) not added to {to}: it already carries it"
                else:
                    # where a game-written save puts timed modifiers: after the last one, else after the development
                    # fields, else first; the record's own lines are kept as they are
                    at = max((x.end() for x in re.finditer(rb"timed_modifier=\{[^{}]*\}\n", cur)), default=None)
                    if at is None:
                        dv = list(re.finditer(rb"\n\t*(?:development|development_progress|prosperity|"
                                              rb"prosperity_progress)=[^\n]*\n", cur))
                        at = dv[-1].end() if dv else cur.index(b"{") + 2
                    body = cur[:at] + b"\t\t\t" + m.strip() + b"\n" + cur[at:]
                    body = b"\t\t" + body.lstrip()                 # written at the save's own indentation
                    texts[to] = body.decode() if body.endswith(b"\n") else body.decode() + "\n"
                    line += f"; {name(m)} (a task's) added to {to}, which holds its capital {d.get('capital')}"
        for c in d.get("kept", []):
            line += f"; {c} keeps its own record"
        lines.append(line)
    ep = gs.EditPass()
    for e in _put_records(g, cm, record, texts, "record from the removed county its land was"):
        ep.add(e)
    return (ep.apply(g) if ep.edits else g), lines + [f"flat modifier copied to more than one county: {x}"
                                                       for x in flat_many]


def r50_new_duchies(save: CK3Save, ctx, rule):
    """The duchies 1.21 added, with the campaign's counties a fresh 1.21 game puts in them, before the game converts the
    save (goal 2026-11-20__16-02-08, S4; DWP 2026-11-20__21-28-20, addenda 22:26 and 23:54).

    The game's 1.21 conversion never creates a duchy the old save lacks (it does create 1.21's new counties, 80 on the
    founding campaign, and leaves some in the wrong duchy and some vassal counts without a liege, measured 2026-11-23;
    R14-R17 create missing counties themselves on the way to 1.20), so 1.21's new duchies (Artois, Liège, Passau,
    Upper Lombardy and seven more on the founding campaign) are missing, their counties stay in the old duchies, and
    there is no market for them (902 against a fresh game's 922). The game builds a market at its conversion for each
    duchy that has counties then (measured 2026-11-20: 911 after the 1.20 side's fix). This adds each 1.21 duchy the
    save lacks that has counties in the reference and a de jure kingdom the save has, through the transplant (ids,
    coat of arms; nothing else it references comes along), unheld as a fresh game has it, and moves the campaign's
    counties into it (the transplant's S4). Asked as the `duchies` question; `l` or `--auto all=newgame` leaves them.
    """
    import re
    from .. import translate as TR
    from ..choices import Asker
    from ..transplant import TITLES
    from .transplant_1_20 import transplant_of, transplant_refusal
    if ctx.reference is None:
        return rule.result(extra={"skipped": "needs a 1.21 reference save (the duchies come from it)"})
    if why := transplant_refusal(save, ctx):
        return rule.result(extra={"skipped": why})
    cached = ctx.state.get("transplant")
    # the route's R14-R17 plan, made on the save before R17 wrote: its offsets point into older bytes, so R50 never
    # edits with it (2026-11-23: with B4's redrawn counties in the stale plan, R50 spliced its edits at the old offsets
    # into the route's output). Its reference side is unchanged, so it still says which duchies the save lacks
    stale = cached is not None and cached.save is not save.gamestate
    t = cached if stale else transplant_of(save, ctx)
    ref_keys = t.title_keys()
    save_keys = {k.decode() for k in TR.keyed(save.gamestate, TITLES)}
    # R54 (the dead-title rule for 1.21, E33): a held title it removed because 1.21 split or redrew its land has its
    # successors given to the holder (Transplant.holdings_plan, as R14 does on the 1.20 step); the successors the
    # save lacks are carried here, as the new duchies are
    kept = ctx.state.get("r15_kept", [])
    if kept and not stale:
        t.r15_kept = kept
        # R54's two maps and its save before the removals: the settlement rule's arenas for the successors (unit 4,
        # consumer 2), as R14 hands them over on the 1.20 step
        t.settle_maps, t.settle_before = ctx.state.get("settle_maps"), ctx.state.get("settle_before")
    succ = {s for row in kept for s in row["successors"]}
    want = {i for i, k in ref_keys.items() if k in succ and k not in save_keys} if kept and not stale else set()
    for i, k in ref_keys.items():
        if not k.startswith("d_") or k in save_keys:
            continue
        b = t.ref[t.entries(TITLES)[i].open:t.entries(TITLES)[i].close]
        v = re.search(rb"\n\tde_jure_vassals=\{([^}]*)\}", b)
        lg = re.search(rb"\n\tde_jure_liege=(\d+)", b)
        counties = [ref_keys.get(int(x), "") for x in (v.group(1).split() if v else [])]
        if lg and ref_keys.get(int(lg.group(1)), "") in save_keys and any(c in save_keys for c in counties):
            want.add(i)
    if stale:
        if not want:
            # R17 wrote this reference's new duchies and redrawn counties, or the player declined them (the duchies
            # question is asked once): nothing is left, and no fresh plan is built (the route's speed, v0.4.31)
            return rule.result(extra={"new_duchies": 0})
        # something to do after all: plan afresh on this save. The route's plan goes back afterwards: R41 reads its
        # down-shaper's copied provinces
        del ctx.state["transplant"]
        try:
            t = transplant_of(save, ctx)
        finally:
            ctx.state["transplant"] = cached
    # E33 kind (b): counties 1.21 carved from ones that still exist, given to their campaign holder before any plan is
    # asked for (rows beside kind (a)'s; the we-create design, addenda J to P.7)
    rows, carved = ([], {})
    if ctx.game_dir is not None:
        # kind (a)'s successors from the run's state, not only the carrier's: on the stale-plan branch a fresh carrier
        # is built without r15_kept (the refactor review's inference, 2026-11-25)
        done_by_a = {s for row in list(kept) + list(t.r15_kept) for s in row["successors"]}
        holder_by_a = {s: row["holder"] for row in list(kept) + list(t.r15_kept) for s in row["successors"]}
        rows, carved = carved_counties(t, ctx.game_dir, done_by_a, holder_by_a)
    if carved:
        t.carved.update(carved)
        t.r15_kept = list(t.r15_kept) + rows
    redrawn = t.redrawn_plan()                       # B4: counties whose duchy 1.21 redrew, into one the save has
    if not want and not redrawn and not carved:
        return rule.result(extra={"new_duchies": 0})
    if want:
        t.add("title", want, "R50")
    if carved:
        t.add("title", set(carved), "R50 carved")
    moving = t.newduchy_plan()
    asker = ctx.state.get("asker") or Asker()
    also = (f"; and {len(redrawn)} of your counties into the duchy a new 1.21 game puts them in, which your save "
            f"already has" if redrawn else "")
    a = asker.ask("duchies", f"{len(want)} duchies 1.21 added, with {len(moving)} of your counties a new 1.21 game "
                             f"puts in them (without them the game's conversion leaves those duchies out){also}")
    names = sorted(ref_keys[i] for i in want)
    if a == "l":
        return rule.result(matched=len(want), extra={"new_duchies": names, "answer": "left: the game's conversion "
                                                     "leaves these duchies out",
                                                     "carved_counties": f"{len(carved)} not created (the duchies "
                                                     "answer leaves R50's edit pass out; the game creates them empty)"
                                                     if carved else []})
    ep = t.edits()
    ep.apply_to(save)
    if rows:                                         # kind (b): each carved county starts from its parent's record,
        save.set_gamestate(carved_title_dates(carved_county_records(save.gamestate, rows), rows))   # dated today
    # E39: a county 1.21 removed hands its record to its successors new to the save that are in the output now (R54
    # kept the records before it removed them); lint compares each successor with its predecessor afterwards
    split_lines = []
    removed = ctx.state.get("removed_county_records") or {}
    if removed:
        out_keys = {k.decode() for k in TR.keyed(save.gamestate, TITLES)}
        present = {k: dict(d, new=[c for c in d["new"] if c in out_keys]) for k, d in removed.items()}
        tied, kinds = county_modifier_kinds(ctx.game_dir)
        g2, split_lines = split_county_records(save.gamestate, present, tied, kinds)
        save.set_gamestate(g2)
        split_lines += [f"{c}: not in the output, so the game creates it at its load (from {k})"
                        for k, d in removed.items() for c in d["new"] if c not in out_keys]
        ctx.state["successor_levels"] = {
            c: (k, {f: v.group(1).decode() for f in ("development", "county_fertility")
                    if (v := re.search(rb"\n\t*" + f.encode() + rb"=([\d.]+)", d["record"]))})
            for k, d in present.items() for c in d["new"]}
    rep = t.report.as_dict()
    # B2: every barony R50's edit pass moves to another county, named (the S5 design's unit 6.1: R50 reports what it
    # does; it does not do less). Read from the one list of title moves (X2) the edit pass itself follows
    keys = t.title_keys()

    def _new_key(new, ref):              # the new parent: a campaign title, or a reference id (a pair for 1c moves)
        if new is not None:
            return t.save_title_key(new)
        return keys.get(ref[1] if isinstance(ref, tuple) else ref, "?")
    baronies_moved = sorted(
        f"{t.save_title_key(s)}: {t.save_title_key(old) if old is not None else '-'} -> {_new_key(new, ref)}"
        for _kind, s, old, new, ref in t.title_moves() if t.save_title_key(s).startswith("b_"))
    # kind (b), one line per carved county (K's obligation 3): who holds it, its capital, his liege, and whose record
    # it starts from; without it the game would create the county empty at its load (GAME-BUGS #20)
    given = t.holdings_plan()["titles"] if carved else {}
    carved_lines = []
    for row in rows:
        c = row["successors"][0]
        r = next((i for i, k in keys.items() if k == c), None)
        lg = given.get(r, (None, None, None))[1] if r is not None else None
        carved_lines.append(f"{c}: count {row['holder']} (capital {row['key']}), liege "
                            f"{t.output_title_key(lg) if lg is not None else 'none'}, record from "
                            f"{row.get('parent') or '-'}" + (f"; {row['settled_over']}" if row.get("settled_over")
                                                             else ""))
    return rule.result(matched=len(want), edited=len(ep.edits),
                       extra={"new_duchies": names, "counties_to_new_duchies": rep["counties_to_new_duchies"],
                              "duchy_holders": rep["duchy_holders"], "baronies_moved": baronies_moved,
                              "reparent_left": rep["reparent_left"],      # B3: the land check reads it, as R17's
                              "counties_redrawn": rep["counties_redrawn"],  # B4
                              "carved_counties": sorted(carved_lines),     # E33 kind (b)
                              "removed_counties": split_lines,             # E39
                              "claim_conflicts": rep["claim_conflicts"],   # the claim ledger (observe only)
                              "contracts_dropped": rep["contracts_dropped"],  # E56: vassal holds no title
                              "inserted": rep["inserted"]})


def r34_roads(save: CK3Save, ctx, rule):
    """The 1.21 reference's roads, into a save that has none (a 1.20 save gets an empty roads database first)."""
    from ..roads import defined_road_types, transplant_roads
    if ctx.reference is None:
        return rule.result(extra={"skipped": "needs a 1.21 reference save (the roads come from it)"})
    if ctx.game_dir is None:
        return rule.result(extra={"skipped": "needs the game folder (the road types it defines)"})
    from .religion_1_20 import reference_gamestate
    ref = reference_gamestate(ctx)                  # read once per run, cached in ctx.state
    g = save.gamestate
    if b"\nroads={" not in g and not g.startswith(b"roads={"):
        g = g + _EMPTY_ROADS
    r = transplant_roads(g, ref, defined_road_types(Path(ctx.game_dir)))
    if r.why_not is not None:
        return rule.result(extra={"skipped": r.why_not})
    save.set_gamestate(r.gamestate)
    return rule.result(matched=r.carried + len(r.skipped_undefined), edited=r.carried,
                       extra={"carried": r.carried, "undefined": r.skipped_undefined, "route_links_dropped": r.links_dropped})


def r56_one_capital_flag(save: CK3Save, ctx, rule):
    """Exactly one capital flag per held county, on the capital the settlement rule decides (E51; the settlement
    design's addendum N, the director, 2026-11-27). The game keeps a save's single flag at load and fills a missing
    one from the map, giving the capital to the count: whoever else held it loses it. The update left counties with
    no flag (the carried ones), two, or a stale one. Last in the pack, so it sees every title the update wrote.

    The rule's capitals come from the dead-title rule's two maps and its save before the removals (this run's R15 or
    R54); without them (a save already on the target map) only what the save itself shows is used: a single flag
    stays, a missing one goes to the county's first barony in the game's file order."""
    from ..capital_flags import capitals_to_counts, one_flag_per_county
    from ..settlement_ck3 import rule_capitals
    if ctx.game_dir is None:
        return rule.result(extra={"skipped": "needs --game-dir (the target map's baronies, in file order)"})
    new_lt = Path(ctx.game_dir) / "common" / "landed_titles"
    maps, before = ctx.state.get("settle_maps"), ctx.state.get("settle_before")
    if maps is not None and maps[0] is not None and before is not None:
        caps, order = rule_capitals(before, maps[0], maps[1])
    else:
        caps, order = rule_capitals(save.gamestate, new_lt, new_lt)
        caps = {}
    r = one_flag_per_county(save.gamestate, order, caps)
    edits = len(r.added) + len(r.moved) + len(r.cleared)
    if edits:
        save.set_gamestate(r.gamestate)
    held_by_another = [x for x in r.not_counts if " held by None," not in x]
    # the capital to the count where its holder keeps other land (the reference rulers' capitals; unit 4 (2))
    gv = capitals_to_counts(save.gamestate, held_by_another)
    if gv.given:
        save.set_gamestate(gv.gamestate)
        edits += len(gv.given)
    held_by_another = gv.left
    # addenda K and L (the settlement DWP; the director's scope, 2026-11-28): baronies whose county's count is neither
    # their holder nor above him, settled on the written output, where the holders and lieges are final
    from .. import translate as T
    from ..foreign_baronies import settle as settle_foreign
    from .transplant_1_20 import _lock_step
    bkeys = bchars = None
    if before is not None:
        bkeys = {k.decode() for k in T.keyed(before, "landed_titles/landed_titles")}
        bchars = {i for kind in ("living", "dead_unprunable") for i, _e in T.entries(before, kind)}
    from .. import deadtitles as D
    map_parent = D.title_tree(new_lt)[0]                # the target map: each barony's county (addendum R)
    from ..foreign_baronies import HOLDER_KEEPS_FILED_BARONY
    fb = settle_foreign(save.gamestate, bkeys, bchars, map_parent,
                        mixed_ladder=not HOLDER_KEEPS_FILED_BARONY.get("1.21", False))
    if fb.ladder or fb.reparented:
        save.set_gamestate(fb.gamestate)
        edits += sum(len(r["baronies"]) for r in fb.ladder) + len(fb.reparented)
    bound = {}
    if fb.new_holders or fb.lone:
        # the one contract writer: a new holder gets a contract to his county's count ("title only"); a lone baron's
        # contract follows his barony's county ("disagree"), or is written when he has none
        bound = _lock_step(save, ctx, characters=fb.new_holders | {r["baron"] for r in fb.lone},
                           only={"title only", "disagree"}, tag="R56")
        edits += sum(bound.values())
    no_holding, unheld = capitals_without_holding(save.gamestate, Path(ctx.game_dir),
                                                  [x for x in r.not_counts if " held by None," in x])
    return rule.result(matched=r.counties, edited=edits, extra={
        "flag_added": len(r.added), "flag_moved": r.moved, "second_flag_cleared": r.cleared,
        "capital_held_by_another": held_by_another,
        "capital_held_by_another_note": (
            "the game gives a flagged capital to the count at its first load, so each holder named here loses that "
            "barony; these are left because the holder holds nothing else, and taking it would leave him landless "
            "(the settlement's displacement, to come)"
        ) if held_by_another else None,
        "capital_given_to_count": gv.given,
        "capital_no_holding_yet": len(no_holding),
        "capital_no_holding_yet_note": (
            "the capital has no holding yet: the game builds one and gives it to the count at load (in a save the game "
            "writes, a barony is held exactly when it has a holding; witness b_soest in the proof load of 2026-11-26)"
        ) if no_holding else None,
        "capital_unheld": unheld,
        "family_ladder": fb.ladder,                 # addenda K and L: a new barony kept in its outside ruler's family
        "lone_barons": fb.lone,                     # addendum K: he stays, as the county's count's vassal
        "mixed_baronies_reparented": fb.reparented,  # addendum R: filed under the map's county
        "baronies_across_counties": fb.kept,
        "baronies_across_counties_note": (
            "a barony held across counties, as in your save; the game keeps it") if fb.kept else None,
        "contracts_bound": bound,
        "left_to_the_game": r.left})


def capitals_without_holding(g: bytes, game_dir: Path, unheld: list[str]) -> tuple[list[str], list[str]]:
    """R56's unheld capitals, split: those whose province has no holding (left to the game, which builds one and gives
    it to the count at load: the director, 2026-11-28, position (b); E53) and those that have a holding and nobody
    holding the barony (a case the rule owes an answer to; none in a game-written save). ``unheld``: R56's lines
    "c_x: b_y held by None, the count is M"."""
    from ..mapdata import barony_provinces
    from .. import translate as T
    bp = barony_provinces(game_dir)
    prov = dict(T.entries(g, "provinces"))

    def has_holding(barony: str) -> bool:
        e = prov.get(bp.get(barony))
        return e is not None and re.search(rb"holding=\{\s*type=", g[e.open:e.close]) is not None

    no_holding, other = [], []
    for line in unheld:
        b = line.split(": ", 1)[1].split(" ", 1)[0]
        (other if has_holding(b) else no_holding).append(line)
    return no_holding, other
