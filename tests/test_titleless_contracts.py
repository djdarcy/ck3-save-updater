"""E56, the director's reattach design, addendum D (5): a contract the campaign's own save carries whose vassal holds
no title after the update's domain edits is removed, its liege's list drops it, and it is named. A vassal with no court
goes to his liege's when the liege holds land; otherwise he is named as at no court. A contract another step already
moves or removes is left to that step. (The 1.20 path's 18: v17 carries them; a game-written save has none.)"""
from collections import defaultdict
from types import SimpleNamespace

from ck3_save_migrator import gamestate as gs
from ck3_save_migrator import translate as T
from ck3_save_migrator.transplant import Transplant
from tests.test_translate import char, gamestate


def landed(domain: str, contracts: str = "", employer: str = "") -> str:
    vc = f"\t\tvassal_contracts={{ {contracts} }}\n" if contracts else ""
    emp = f"\tcourt_data={{\n\t\temployer={employer}\n\t}}\n" if employer else ""
    return f"\tlanded_data={{\n\t\tdomain={{ {domain} }}\n{vc}\t}}\n{emp}"


def contract(i: int, vassal: int, liege: int) -> str:
    return f"{i}={{\n\tvassal={vassal}\n\tliege={liege}\n}}\n"


SAVE = gamestate(
    living=char(1, landed("10", "100 101 102 103")) + char(2, landed("", employer="9"))
    + char(3, landed("")) + char(4, landed("11")) + char(5, landed("")) + char(6, landed(""))
    + char(7, landed("")) + char(9, landed("12")),
    extra="vassal_contracts={\n\tactive={\n" + contract(100, 2, 1) + contract(101, 3, 1) + contract(102, 4, 1)
    + contract(103, 7, 1) + contract(104, 5, 6) + "\t}\n}\n",
)


def run(moved=(), dropped_by_other=None):
    ops = defaultdict(lambda: {"vc_drop": set(), "vc_add": [], "dom_drop": set(), "dom_add": [], "employer": None})
    if dropped_by_other:
        ops[1]["vc_drop"].add(dropped_by_other)
    me = SimpleNamespace(save=SAVE, report=SimpleNamespace(contracts_dropped=[]),
                         contract_moves=lambda: [(c, 0, 0, 0) for c in moved])
    ep = gs.EditPass()
    Transplant._titleless_campaign_contracts(me, ep, dict(T.entries(SAVE, "living")), ops)
    out = ep.apply(SAVE)
    left = {i for i, _ in T.entries(out, "vassal_contracts/active")}
    return left, ops, {r["contract"]: r for r in me.report.contracts_dropped}


def test_a_campaign_contract_whose_vassal_holds_nothing_is_removed_and_named():
    left, ops, named = run()
    assert left == {102}                                 # 4 holds title 11: his contract stays
    assert {100, 101, 103} <= ops[1]["vc_drop"]          # the liege's list drops them
    assert ops[6]["vc_drop"] == {104}
    assert set(named) == {100, 101, 103, 104}
    assert ops[2]["employer"] is None                    # 2 already serves at 9's court
    assert ops[3]["employer"] == 1 and "to 1's court" in named[101]["why"]     # no court: his landed liege's
    assert ops[5]["employer"] is None and "serves no court" in named[104]["why"]   # his liege 6 holds nothing


def test_a_title_the_update_gives_keeps_the_contract_and_one_it_takes_removes_it():
    ops = defaultdict(lambda: {"vc_drop": set(), "vc_add": [], "dom_drop": set(), "dom_add": [], "employer": None})
    ops[7]["dom_add"].append(13)                         # the update gives 7 a title: his contract stays
    ops[4]["dom_drop"].add(11)                           # the update takes 4's only title: his goes
    me = SimpleNamespace(save=SAVE, report=SimpleNamespace(contracts_dropped=[]), contract_moves=lambda: [])
    ep = gs.EditPass()
    Transplant._titleless_campaign_contracts(me, ep, dict(T.entries(SAVE, "living")), ops)
    named = {r["contract"] for r in me.report.contracts_dropped}
    assert 103 not in named and 102 in named


def test_a_contract_another_step_moves_or_removes_is_left_to_it():
    left, _ops, named = run(moved=(100,), dropped_by_other=101)
    assert {100, 101} <= left and 100 not in named and 101 not in named
