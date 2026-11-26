"""The lost-land unit (R55): the player's pressed claim on land his realm lost, written on both sides of the claim as a
game-written save keeps it (lint's "a claim is written on both sides"). The layout below is a game-written save's:
entries at column 0, the character's claims inside ``alive_data``, the title's claimants as a list of ids."""
from ck3_save_migrator import lint
from ck3_save_migrator.lost_land import pressed_claims


def save(player_claims: str = "", title_claims: dict | None = None, alive=True) -> bytes:
    title_claims = title_claims or {}
    titles = "".join(f"{i}={{\n\tkey={k}\n" + (f"\tclaim={{ {title_claims[i]} }}\n" if i in title_claims else "")
                     + "\tholder=9\n}\n" for i, k in ((10, "c_lost"), (11, "c_other"), (12, "c_third")))
    claims = f"\t\tclaim={{ {player_claims}}}\n" if player_claims else ""
    alive_data = f"\talive_data={{\n\t\thealth=4.0\n{claims}\t}}\n" if alive else ""
    return ("played_character={\n\tcharacter=7\n}\nlanded_titles={\nlanded_titles={\n" + titles + "}\n}\n"
            "living={\n7={\n\tfirst_name=\"Flann\"\n" + alive_data + "}\n9={\n\tfirst_name=\"Other\"\n}\n}\n").encode()


def claims_both_sides(g: bytes) -> tuple[dict, list]:
    rep = lint.LintReport() if hasattr(lint, "LintReport") else None
    lint.check_claims(g, rep)
    return rep.stats["claims"], [f for f in rep.findings if f.check == "a claim is written on both sides"]


def test_a_new_claim_is_written_on_both_sides_and_lint_finds_nothing_half_written():
    for g in (save(), save("{\n\t\t\t\ttitle=11\n\t\t\t}\n ", {11: "7"})):   # no claims yet; one already
        r = pressed_claims(g, 7, [10, 12])
        assert r.added == [10, 12] and not r.already and not r.not_written
        out = r.gamestate
        assert out.count(b"pressed=yes") == 2
        stats, bad = claims_both_sides(out)
        assert stats["on the characters"] == stats["on the titles"] == (3 if b"title=11" in g else 2)
        assert not any(f.items for f in bad)


def test_a_title_he_already_claims_is_left_alone_and_a_missing_title_writes_neither_side():
    g = save("{\n\t\t\t\ttitle=10\n\t\t\t}\n ", {10: "7"})
    r = pressed_claims(g, 7, [10, 99])
    assert r.already == [10] and r.not_written == [(99, "no such title")] and not r.added
    assert r.gamestate == g                                    # nothing to write, so nothing written


def test_a_player_who_is_not_among_the_living_gets_no_claim():
    r = pressed_claims(save(), 5, [10])
    assert not r.added and r.not_written and r.gamestate == save()
