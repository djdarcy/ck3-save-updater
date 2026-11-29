"""The settlement function (ck3_save_migrator.settlement; the settlement design 2026-11-25__13-59-10, addendum G,
approved by djdarcy 2026-11-25 20:54). Unit 2 of the build: the function alone, called by nothing yet.

- The 55 real arenas (tests/fixtures/settlement_arenas.json, built by land by the simulation under
  tests/one-offs/thinking/settlement-poc/, each with the outcome the simulation reached by its own code) come out the
  same: the step that decided each, and who holds it.
- Its properties hold over generated arenas: order does not matter; new land changes nothing; more land never makes a
  participant lose; nobody of the earlier save ends with fewer holdings; nobody answers to someone of his own tier or
  lower; no required part is ever given in a swap.
- The module knows no game: no title prefix, no tier letter, no game word, no import from the package."""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pytest

from ck3_save_migrator import settlement as S

FIXTURES = Path(__file__).parent / "fixtures" / "settlement_arenas.json"


def arena_of(row: dict) -> S.Arena:
    people = {int(k): S.Person(int(k), v["tier"], v["liege"], v["side"], v["holds_above"], v["primary_is_arena"],
                               v["in_earlier"], v["from_above"], tuple(v["nearby"]))
              for k, v in row["people"].items()}
    parts = tuple(S.Part(p["id"], p["holder"], p["under"], p["required"]) for p in row["parts"])
    return S.Arena(row["id"], row["tier"], parts, people)


def rows() -> list[dict]:
    return json.loads(FIXTURES.read_text(encoding="utf-8"))["arenas"]


def test_the_55_real_arenas_come_out_as_the_simulation_settled_them():
    steps, wrong = {}, []
    for row in rows():
        out = S.settle(arena_of(row))
        exp = row["expected"]
        steps.setdefault(row["path"], {}).setdefault(out.step, 0)
        steps[row["path"]][out.step] += 1
        if out.step != exp["step"] or (exp["step"] != "one" and out.holder != exp["holder"]):
            wrong.append(f"{row['path']} {row['id']}: {out.step} holder {out.holder}; expected {exp}")
    assert not wrong, "\n".join(wrong)
    # the route on the adapter's arenas (before = the 1.8.1 save): c_civitas_castelli and c_szczecinek are swaps
    # E51 (the capital followed by land): c_jiuquan's swap and c_yuanzhou's promotion fall away, since in each the
    # winner already held the campaign's capital (renamed b_dongting; b_pingxiang, the land of b_maowun)
    assert steps["route"] == {"a": 5, "b": 9, "c": 15, "won": 2}
    # the 1.20 path, with each county's capital as E47 and E51 rule it: 11 "inherited" arenas were the file-order
    # premise's (their count holds the campaign's capital); c_provence (b_toulon), c_konstanz (b_sankt_gallen),
    # c_soana (b_orbetello) and c_segni (b_palestrina, the land of b_tivoli) are won outright: no swap
    assert steps["1.20"] == {"b": 3, "c": 1, "won": 4, "c barred": 1, "one": 4}


def test_the_worked_cases():
    by = {(r["path"], r["id"]): r for r in rows()}
    for path in ("route", "1.20"):                      # c_gaeta: Mael-Dubh wins; Vacho raised under Flann
        out = S.settle(arena_of(by[(path, "c_gaeta")]))
        assert (out.winner, out.holder, out.liege, out.step) == (33577949, 75607, 54099, "c"), path
        assert (75607, 1, 2) in out.ranks
    out = S.settle(arena_of(by[("route", "c_vianden")]))  # c_vianden: Julienne; Jacques to b_diekirch
    assert out.holder == 33596804 and out.exchanges == [(33579071, "b_vianden", "b_diekirch")]
    out = S.settle(arena_of(by[("1.20", "c_viennois")]))  # Ekkehard keeps his primary; Mael-Bresail nearby
    # nearby is b_valence: b_monteil is c_valentinois's capital in the campaign (E47), and a capital is never given
    assert out.holder == 53601 and out.step == "c barred" and out.exchanges == [(16849651, "b_vienne", "b_valence")]


def test_a_tie_on_the_four_rungs_goes_by_held_land_then_by_territory_then_is_refused():
    # djdarcy, 2026-11-28: the rungs first; then held land ("affecting the fewest existing people"); then territory.
    # Stablo's shape on the route: one part each; 33596804's has a person on it (b_saint_hubert, 50497), 50349595's
    # is empty (b_la_roche); the required part is new land
    def stablo(territory_j=0, territory_p=1, saint_hubert=50497):
        people = {33596804: S.Person(33596804, 3, territory=territory_j),
                  50349595: S.Person(50349595, 2, territory=territory_p)}
        if saint_hubert is not None:
            people[saint_hubert] = S.Person(saint_hubert, 1, liege=33596804)
        parts = (S.Part("b_stavelot", None, None, True), S.Part("b_la_roche", None, 50349595),
                 S.Part("b_saint_hubert", saint_hubert, 33596804))
        return S.Arena("c_stavelot", 2, parts, people)

    out = S.settle(stablo())
    assert (out.step, out.holder) == ("won", 33596804)            # held land, though territory favours 50349595
    assert "held land" in out.reasons[0]
    out = S.settle(stablo(saint_hubert=None))                      # nobody sits on either part: territory decides
    assert (out.step, out.holder) == ("won", 50349595) and "territory" in out.reasons[0]
    out = S.settle(stablo(saint_hubert=None, territory_j=1))       # a tie through every step: refused, as before
    assert out.step == "refusal" and out.holder is None
    # a part held from above is not "held land" (its holder is the realm's own higher lord): 33596804 keeps one
    # empty part beside it, so land still ties 1 to 1, held land 0 to 0, and territory decides
    a = stablo()
    people = dict(a.people)
    people[50497] = S.Person(50497, 4, from_above=True)
    parts = a.parts + (S.Part("b_bastogne", None, 33596804),)
    out = S.settle(S.Arena(a.id, a.tier, parts, people))
    assert (out.step, out.holder) == ("won", 50349595) and "territory" in out.reasons[0]


def test_only_the_default_mode_is_built():
    a = arena_of(rows()[0])
    with pytest.raises(NotImplementedError):
        S.settle(a, mode="strict")
    with pytest.raises(ValueError):
        S.settle(a, mode="nonsense")


# ---- properties over generated arenas -------------------------------------------------------------------------

def generated(rng: random.Random) -> S.Arena:
    """An arena of tier 2: two to four participants one tier up (tier 2 or 3), each holding some of its parts
    himself or through a baron of his (tier 1); one part required; some new land."""
    pids = list(range(10, 10 + rng.randint(2, 4)))
    top = 90
    people = {top: S.Person(top, 4)}
    for p in pids:
        people[p] = S.Person(p, rng.choice((2, 3)), liege=top, side=rng.choice((0, 0, 0, 1, 2)),
                             holds_above=rng.random() < 0.15, primary_is_arena=rng.random() < 0.1,
                             nearby=("near_" + str(p),) if rng.random() < 0.5 else ())
    parts, baron = [], 100
    for i in range(rng.randint(2, 6)):
        under = rng.choice(pids + [None])
        if under is not None and rng.random() < 0.5:
            holder = baron
            people[baron] = S.Person(baron, 1, liege=under, in_earlier=rng.random() < 0.8,
                                     nearby=("near_" + str(baron),) if rng.random() < 0.3 else ())
            baron += 1
        else:
            holder = under
        parts.append(S.Part(f"p{i}", holder, under, required=(i == 0)))
    return S.Arena("x", 2, tuple(parts), people)


def cases(n=400):
    rng = random.Random(20261125)
    return [generated(rng) for _ in range(n)]


def test_order_does_not_matter():
    rng = random.Random(7)
    for a in cases():
        first = S.settle(a)
        for _ in range(3):
            parts = list(a.parts)
            rng.shuffle(parts)
            people = dict(rng.sample(list(a.people.items()), len(a.people)))
            again = S.settle(S.Arena(a.id, a.tier, tuple(parts), people))
            assert (again.winner, again.holder, again.liege, again.step) == \
                   (first.winner, first.holder, first.liege, first.step)


def test_new_land_changes_nothing():
    for a in cases():
        first = S.settle(a)
        more = S.Arena(a.id, a.tier, a.parts + (S.Part("new", None, None),), a.people)
        again = S.settle(more)
        assert (again.winner, again.holder, again.step) == (first.winner, first.holder, first.step)


def test_more_land_never_makes_a_participant_lose():
    for a in cases():
        first = S.settle(a)
        if first.winner is None:
            continue
        for i, p in enumerate(a.parts):
            if p.under not in (None, first.winner) and not p.required:
                parts = list(a.parts)
                parts[i] = S.Part(p.id, p.holder, first.winner, p.required)
                again = S.settle(S.Arena(a.id, a.tier, tuple(parts), a.people))
                assert again.winner == first.winner
                break


def test_nobody_of_the_earlier_save_ends_with_fewer_holdings():
    for a in cases():
        out = S.settle(a)
        if out.step == "c barred" and not out.exchanges:
            continue                                    # left in place and named: he keeps what he had
        lost = [int(p) for p in S.holdings_kept(a, out)]
        assert not [p for p in lost if a.people.get(p, S.Person(p, 0)).in_earlier], (out.reasons, lost)


def test_nobody_answers_to_someone_of_his_own_tier_or_lower():
    for a in cases():
        out = S.settle(a)
        if out.liege is not None:
            assert a.people[out.liege].tier > a.tier, out.reasons


def test_no_required_part_is_given_in_a_swap():
    required = {"p0"}
    for a in cases():
        out = S.settle(a)
        assert not [got for _, _, got in out.exchanges if got in required], out.reasons


def test_the_module_knows_no_game():
    src = Path(S.__file__).read_text(encoding="utf-8")
    assert not re.search(r"\b[bcdkeh]_[a-z]", src)
    assert not re.search(r"(?i)\b(county|counties|barony|baronies|duchy|kingdom|empire|ck3|crusader)\b", src)
    assert not re.search(r"^\s*(from|import)\s+(ck3_save_migrator|\.)", src, re.M)
