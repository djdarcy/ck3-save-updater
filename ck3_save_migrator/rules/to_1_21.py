"""The rules of the to_1_21 pack: decision C's pre-load pass (patch day, OPEN-QUESTIONS Q261117-04).

The save stays stamped 1.20, so the player's first load in 1.21 converts it. Before that load, these rules write what
the game's own conversion would lose and keep when it is already there. The loop measured both on 2026-11-17 by
loading the results in 1.21.0 and saving (private/data/runs/2026-11-17__19-50-08__s6-wonders-resave and
…19-55-56__s7-roads120-resave):
- R33 the wonders (carry_1_21.carry_wonders): 133 of 134 kept by the conversion, each in its slot with its building;
- R34 the roads (roads.transplant_roads from the 1.21 reference): 4,201 of 4,201 kept, tiers intact.
"""
from __future__ import annotations

from pathlib import Path

from ..savefile import CK3Save, read_save

_EMPTY_ROADS = b"roads={\n\tdatabase={\n\t}\n}\n"


def r33_wonders(save: CK3Save, ctx, rule):
    """Each holding's built wonder, great work and duchy-capital building, written as its 1.21 district."""
    from ..carry_1_21 import carry_wonders
    from ..host_rules import load
    if ctx.game_dir is None or not (Path(ctx.game_dir) / "common" / "districts").is_dir():
        return rule.result(extra={"skipped": f"no 1.21 game data at {ctx.game_dir}"})
    r = carry_wonders(save.gamestate, load(str(ctx.game_dir)))
    if r.carried:
        save.set_gamestate(r.gamestate)
    return rule.result(matched=len(r.carried) + len(r.unmapped) + len(r.skipped), edited=len(r.carried),
                       extra={"carried": len(r.carried),
                              "unmapped": sorted({b for _, b, _ in r.unmapped}),
                              "refused": sorted({b for _, b, _ in r.skipped})})


def r41_districts(save: CK3Save, ctx, rule):
    """The save's own regular buildings, written as 1.21 regular districts before the game converts it (phase one of
    the built-state carry; the same rule body as R42, which works from the witness after the conversion)."""
    import collections
    import re
    from ..carry_1_21 import carry_districts, load_successors
    from ..district_lint import Facts, province_facts
    from ..host_rules import load
    if ctx.game_dir is None or not (Path(ctx.game_dir) / "common" / "districts").is_dir():
        return rule.result(extra={"skipped": f"no 1.21 game data at {ctx.game_dir}"})
    host = load(str(ctx.game_dir))
    g = save.gamestate
    # a 1.20 save has no province sizes yet; the conversion sets every province to size 1, two regular slots (R40
    # raises sizes after the load, in phase two)
    # and its county capitals are 1.21's (the map moved some: province 3204 lost its capital, and its walls with it)
    facts = {k: Facts(v.place, 1) for k, v in province_facts(g, str(ctx.game_dir), capitals="game").items()}
    r = carry_districts(g, host, g, facts, load_successors(), tier_policy="raise", insert=True)
    if r.written:
        save.set_gamestate(r.gamestate)
    # the route from an old save fed a 1.21 reference: provinces the transplant copied keep the reference's own
    # districts, which the down-shaper stripped (R41 on the K7 route; 3,814 holdings on v17's chain)
    from ..carry_1_21 import carry_reference_districts
    t = ctx.state.get("transplant")
    down = getattr(t, "down", None)
    copied = []
    if down is not None and getattr(down, "copied", None):
        g = save.gamestate
        rc = carry_reference_districts(g, getattr(down, "ref", None) or t.ref, host, facts, down.copied)
        copied = rc.written
        if rc.written:
            save.set_gamestate(rc.gamestate)
        r.refused.extend(rc.refused)
        r.dropped.extend(rc.dropped)
    fam = lambda k: re.sub(r"_\d+$", "", k)   # noqa: E731
    return rule.result(matched=len(r.written) + len(copied) + len(r.open) + len(r.refused) + len(r.dropped),
                       edited=len(r.written) + len(copied),
                       extra={"districts": len(r.written), "buildings": sum(len(k) for _, _, k, _ in r.written),
                              "copied_provinces_districts": len(copied),
                              "open": dict(collections.Counter(fam(k) for _, k, _ in r.open).most_common()),
                              "refused": dict(collections.Counter(fam(k) for _, k, _ in r.refused).most_common()),
                              "dropped": dict(collections.Counter(w for _, _, w in r.dropped).most_common())})


def r48_duchy_capitals(save: CK3Save, ctx, rule):
    """The save's own duchy-capital buildings, written as 1.21 duchy-capital districts before the game converts it
    (S3's phase one, goal 2026-11-19__22-43-27; the same carry as R45, which works from the witness after the
    conversion). The facts come from the 1.20 save itself: holders, de jure chain, governments, the province's culture."""
    from ..carry_1_21 import carry_duchy_capitals
    from ..district_lint import province_facts, stage_two_facts
    from ..host_rules import load
    if ctx.game_dir is None or not (Path(ctx.game_dir) / "common" / "districts").is_dir():
        return rule.result(extra={"skipped": f"no 1.21 game data at {ctx.game_dir}"})
    g, game = save.gamestate, str(ctx.game_dir)
    facts = stage_two_facts(g, game, province_facts(g, game, capitals="game"))
    r = carry_duchy_capitals(g, load(game), g, facts)
    if r.written:
        save.set_gamestate(r.gamestate)
    return rule.result(matched=len(r.written) + len(r.named), edited=len(r.written),
                       extra={"written": sorted(f"{p} {k} -> {d}" for p, k, d, _, _ in r.written),
                              "named": sorted(f"{p} {k}: {w}" for p, k, w in r.named)})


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


def r50_new_duchies(save: CK3Save, ctx, rule):
    """The duchies 1.21 added, with the campaign's counties a fresh 1.21 game puts in them, before the game converts the
    save (goal 2026-11-20__16-02-08, S4; DWP 2026-11-20__21-28-20, addenda 22:26 and 23:54).

    The game's 1.21 conversion never creates a title the old save lacks, so 1.21's new duchies (Artois, Liège, Passau,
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
    t = transplant_of(save, ctx)
    ref_keys = t.title_keys()
    save_keys = {k.decode() for k in TR.keyed(save.gamestate, TITLES)}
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
    if not want:
        return rule.result(extra={"new_duchies": 0})
    t.add("title", want, "R50")
    moving = t.newduchy_plan()
    asker = ctx.state.get("asker") or Asker()
    a = asker.ask("duchies", f"{len(want)} duchies 1.21 added, with {len(moving)} of your counties a new 1.21 game "
                             f"puts in them (without them the game's conversion leaves those duchies out)")
    names = sorted(ref_keys[i] for i in want)
    if a == "l":
        return rule.result(matched=len(want), extra={"new_duchies": names, "answer": "left: the game's conversion "
                                                     "leaves these duchies out"})
    ep = t.edits()
    ep.apply_to(save)
    rep = t.report.as_dict()
    return rule.result(matched=len(want), edited=len(ep.edits),
                       extra={"new_duchies": names, "counties_to_new_duchies": rep["counties_to_new_duchies"],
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
