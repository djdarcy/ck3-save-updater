"""B3, the land check (``ck3_save_migrator/land.py``; goal 2026-11-22__18-03-08, the S5 design's unit 6.4): the
player's realm read by holder, a realm title that ends up outside the realm named, and the fate at the game's load
of each barony the update left behind."""
from __future__ import annotations

import json

from ck3_save_migrator import cli
from ck3_save_migrator import land as L
from tests.fixtures.make_ck3 import DEFAULT_META, build_ck3
from tests.test_translate import char, gamestate, title


def ruler(i: int, *titles: int, capital: int | None = None) -> str:
    cap = f"\t\trealm_capital={capital}\n" if capital is not None else ""
    return char(i, f"\tlanded_data={{\n\t\tdomain={{ {' '.join(map(str, titles))} }}\n{cap}\t}}\n")


def contracts(*pairs: tuple[int, int]) -> str:
    body = "".join(f"{n}={{\n\tvassal={v}\n\tliege={lg}\n}}\n" for n, (v, lg) in enumerate(pairs))
    return f"vassal_contracts={{\n\tactive={{\n{body}\t}}\n}}\n"


def world(*, c_a_holder: int = 41, extra_titles: str = "", extra_living: str = "", extra_pairs=()) -> bytes:
    """The player 40 holds k_k and c_cap; 41 holds c_a by a contract with him; 42 holds c_b with no contract, his
    primary title's de facto liege being k_k (the E15 shape); 99 holds c_far and answers to nobody."""
    titles = (title(0, "k_k", "\tholder=40\n") + title(1, "c_cap", "\tholder=40\n\tde_facto_liege=0\n")
              + title(2, "c_a", f"\tholder={c_a_holder}\n\tde_facto_liege=0\n")
              + title(3, "c_b", "\tholder=42\n\tde_facto_liege=0\n") + title(4, "c_far", "\tholder=99\n")
              + extra_titles)
    living = (ruler(40, 0, 1) + ruler(41, 2) + ruler(42, 3) + ruler(99, 4) + extra_living)
    return gamestate(living=living, titles=titles,
                     extra=contracts((41, 40), *extra_pairs) + "currently_played_characters={ 40 }\n")


def test_the_realm_goes_by_contract_and_by_the_primary_titles_liege():
    """A vassal is in the realm by a contract with the player, or with no contract when his primary title's de facto
    liege is the player's (a fresh 1.21 save writes many so: E15). A ruler under neither is outside."""
    assert L.Land(world()).realm() == {b"40", b"41", b"42"}


def test_a_realm_county_given_to_someone_outside_the_realm_is_named_and_nothing_else():
    """The goal's synthetic check: moving a realm county's holder out of the realm shows 1, named. Unchanged land,
    land the realm gains, and a realm title that becomes unheld are not counted."""
    before = L.Land(world())
    assert L.land_lost(before, L.Land(world())) == []
    assert L.land_lost(before, L.Land(world(c_a_holder=99))) == [
        {"title": "c_a", "held by": "P41 (41)", "now held by": "P99 (99)"}]
    unheld = world().replace(b"\tholder=41\n", b"")
    assert L.land_lost(before, L.Land(unheld)) == []


def test_a_realm_title_that_no_longer_exists_is_named_with_where_its_land_went():
    """The second way land is lost (the director, 2026-11-24; E33: the game deletes every title it does not define,
    so b_dassel vanished at the 1.21 conversion and land_lost could not see it). A title whose successor its holder
    keeps was renamed, not lost, and is left out."""
    baron = ruler(43, 5) + ruler(44, 6)
    before = L.Land(world(extra_titles=title(5, "b_old", "\tholder=43\n") + title(6, "b_y", "\tholder=44\n"),
                          extra_living=baron, extra_pairs=((43, 40), (44, 40))))
    after_g = world(extra_titles=title(6, "b_y", "\tholder=44\n"), extra_living=baron, extra_pairs=((43, 40), (44, 40)))
    gone = L.titles_gone(before, L.Land(after_g))
    assert [(x["title"], x["held by"]) for x in gone] == [("b_old", "P43 (43)")]
    assert gone[0]["land now"].startswith("not followed")
    assert L.titles_gone(before, L.Land(after_g), {"b_old": ["b_y"]})[0]["land now"] == ["b_y: P44 (44)"]
    kept = after_g.replace(b"\tholder=44\n", b"\tholder=43\n")              # his successor: a rename, not a loss
    renamed: list = []
    assert L.titles_gone(before, L.Land(kept), {"b_old": ["b_y"]}, renamed) == [] and renamed == ["b_old"]


def test_a_realm_holder_left_with_nothing_is_named_whoever_took_his_land():
    """The third way (the director, 2026-11-24; E20: 50 barons unlanded by the conversion): a living realm member
    who held land and holds none now, even when a realm member took it. A dead holder, and someone holding only a
    runtime x_ title, are treated accordingly."""
    before = L.Land(world(extra_titles=title(5, "b_x", "\tholder=43\n"), extra_living=ruler(43, 5),
                          extra_pairs=((43, 40),)))
    taken = world(extra_titles=title(5, "b_x", "\tholder=41\n"), extra_living=ruler(43), extra_pairs=((43, 40),))
    assert [x["who"] for x in L.holders_left_with_nothing(before, L.Land(taken))] == ["P43 (43)"]
    dead = world(extra_titles=title(5, "b_x", "\tholder=41\n"))                 # 43 is not among the living
    assert L.holders_left_with_nothing(before, L.Land(dead)) == []
    camp = world(extra_titles=title(5, "b_x", "\tholder=41\n") + title(9, "x_d_camp", "\tholder=43\n"),
                 extra_living=ruler(43, 9), extra_pairs=((43, 40),))
    assert [x["who"] for x in L.holders_left_with_nothing(before, L.Land(camp))] == ["P43 (43)"]


def test_each_left_barony_is_given_its_fate_at_the_load():
    """From R17's ``reparent_left`` rows: a ``mixed`` barony goes to its county's holder unless it is its holder's
    realm capital; a ``capital`` barony goes to its county's holder; a "goes with its county" row is the game's to
    decide; a barony its county's holder already holds is in none. A barony going to someone outside the realm is
    marked so."""
    barons = (ruler(43, 5, capital=1)            # b_m1 is not his realm capital (title 1 is)
              + ruler(44, 6, capital=6) + ruler(45, 7) + ruler(46, 8))
    g = world(extra_titles=(title(5, "b_m1", "\tholder=43\n") + title(6, "b_m2", "\tholder=44\n")
                            + title(7, "b_cap", "\tholder=45\n") + title(8, "b_g", "\tholder=46\n")
                            + title(9, "b_own", "\tholder=41\n") + title(10, "b_out", "\tholder=45\n")),
              extra_living=barons, extra_pairs=((43, 40), (44, 40), (45, 40), (46, 40)))
    rows = [{"barony": "b_m1", "case": "mixed", "county in 1.20": "c_a"},
            {"barony": "b_m2", "case": "mixed", "county in 1.20": "c_a"},
            {"barony": "b_cap", "case": "capital", "county in 1.20": "c_a"},
            {"barony": "b_g", "case": "goes with its county", "county in 1.20": "c_a"},
            {"barony": "b_own", "case": "mixed", "county in 1.20": "c_a"},
            {"barony": "b_out", "case": "capital", "county in 1.20": "c_far"}]
    res = L.baronies_at_load(L.Land(g), rows)
    moved = {x["barony"]: (x["gets"], x["leaves the realm"]) for x in res["change_hands"]}
    assert moved == {"b_m1": ("P41 (41)", False), "b_cap": ("P41 (41)", False), "b_out": ("P99 (99)", True)}
    assert [(x["barony"], x["why"]) for x in res["stay"]] == [("b_m2", "its holder's realm capital")]
    assert [x["barony"] for x in res["game_decides"]] == ["b_g"]


def test_the_top_liege_follows_contracts_then_the_primary_titles_liege():
    """2026-11-29 (the border-forts gate): a vassal's liege is the one his contract names, else the holder of his
    primary title's de facto liege; the top liege is where the chain ends."""
    land = L.Land(world())
    assert land.top_liege(b"41") == b"40"          # by contract
    assert land.top_liege(b"42") == b"40"          # by c_b's de facto liege, k_k
    assert land.top_liege(b"40") == b"40" and land.top_liege(b"99") == b"99"


def test_a_mixed_barony_already_filed_under_its_map_county_stays_with_its_holder():
    """Addendum S (0.6.177): R56 files a mixed barony under the county the map gives it, and the game keeps a barony
    so filed with its holder (the loads of 2026-11-29). The land check no longer predicts it changes hands."""
    g = world(extra_titles=(title(5, "b_m1", "\tholder=43\n\tde_facto_liege=1\n")
                            + title(6, "b_m3", "\tholder=44\n")),
              extra_living=ruler(43, 5, capital=99) + ruler(44, 6, capital=99), extra_pairs=((43, 40), (44, 40)))
    county = next(T.decode() for T, i in L.Land(g).by_key.items() if i == b"1")
    rows = [{"barony": "b_m1", "case": "mixed", "county in 1.20": county},
            {"barony": "b_m3", "case": "mixed", "county in 1.20": county}]
    res = L.baronies_at_load(L.Land(g), rows)
    assert [(x["barony"], x["why"]) for x in res["stay"]] == [
        ("b_m1", "filed under its map county; the game keeps it with its holder")]
    assert [x["barony"] for x in res["change_hands"]] == ["b_m3"]       # still under its old county: the game moves it


def test_the_repair_pass_checks_the_land_against_the_witness_not_its_already_converted_input(tmp_path):
    """E20 (2026-11-23): in the repair pass the input is the game's own re-save, after the conversion took the land,
    so the input as "before" reports no loss. The witness (the campaign as the player last saw it) is the "before"
    when one is given and dated as the save; otherwise the input is, and the report says which it was."""
    from types import SimpleNamespace
    witness, resave = tmp_path / "w.ck3", tmp_path / "resave.ck3"
    witness.write_bytes(build_ck3(meta=DEFAULT_META, body=world()))
    resave.write_bytes(build_ck3(meta=DEFAULT_META, body=world(c_a_holder=99)))    # the conversion took c_a
    from ck3_save_migrator.savefile import read_save
    save = read_save(resave)
    ctx = SimpleNamespace(witness=witness, state={})
    before, said = cli.land_before(save, save.gamestate, ctx)
    assert said == "the witness (w.ck3)"
    rep = L.land_check(before, save.gamestate)
    assert [x["title"] for x in rep["realm_titles_held_outside"]] == ["c_a"]
    # no witness: the input, and nothing is lost between the input and the output
    before, said = cli.land_before(save, save.gamestate, SimpleNamespace(witness=None, state={}))
    assert said == "this update's input" and L.land_check(before, save.gamestate)["realm_titles_held_outside"] == []
    # a witness of another date (played on since): the input, since its differences are play, not the conversion
    other = tmp_path / "w2.ck3"
    other.write_bytes(build_ck3(meta=DEFAULT_META.replace(b"meta_date=987.10.27", b"meta_date=990.1.1"),
                                body=world()))
    assert cli.land_before(save, save.gamestate, SimpleNamespace(witness=other, state={}))[1] == \
        "this update's input"


def test_lint_before_names_a_realm_title_lost_at_the_load_and_keeps_lints_exit_code(tmp_path, capsys):
    """``lint SAVE --before OUTPUT``: the same check on a save the game wrote back. It names the title in the
    output and in the JSON, and leaves lint's exit code as it was."""
    before, after = tmp_path / "out.ck3", tmp_path / "resave.ck3"
    before.write_bytes(build_ck3(meta=DEFAULT_META, body=world()))
    after.write_bytes(build_ck3(meta=DEFAULT_META, body=world(c_a_holder=99)))
    plain = cli.main(["lint", str(after), "--reference", "none", "--no-keys"])
    capsys.readouterr()
    j = tmp_path / "l.json"
    code = cli.main(["lint", str(after), "--reference", "none", "--no-keys", "--before", str(before),
                     "--json", str(j)])
    out = capsys.readouterr().out
    assert code == plain
    assert "1 title(s) held outside the realm" in out and "c_a: held by P41 (41), now by P99 (99)" in out
    assert json.loads(j.read_text(encoding="utf-8"))["land_check"]["realm_titles_held_outside"][0]["title"] == "c_a"
