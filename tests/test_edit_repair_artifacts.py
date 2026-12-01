"""The repair-artifacts edit (E14): every artifact a scope's holders hold, below its own stored maximum, gets exactly
that maximum as its durability; nothing else of the record changes, a full artifact is untouched, nothing goes above
the maximum, and a template the game will not repair is skipped and counted unless --dangerous. The scopes (all,
outside, realm, mine, a character, house, dynasty) each pick the holders they name.

Design: 2026-11-29__19-26-17__dev-workflow-process__the-repair-artifacts-edit.md (section 4, items 2, 3, 4, 6).
Every save here is written under tmp_path; the game folder is a tmp folder or none (conftest)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ck3_save_migrator import artifacts as A
from ck3_save_migrator import cli
from ck3_save_migrator import edit as E
from ck3_save_migrator.savefile import read_save
from tests.fixtures.make_ck3 import DEFAULT_META, build_ck3
from tests.test_translate import char, gamestate, title

FORBIDDEN = "mpo_severed_head_template"


def art(i: int, owner: int | None, dur: str, top: str, *, template: str = "", col0: bool = False,
        holy: bool = False) -> str:
    """One artifact entry; its history holds an owner= and a type= of its own, deeper, which must never be read."""
    lines = [f'\t\t\tname="A{i}"', "\t\t\ttype=wall_big", f"\t\t\tdurability={dur}", f"\t\t\tmax_durability={top}",
             "\t\t\thistory={", "\t\t\t\tentries={ {", "\t\t\t\t\t\ttype=created", "\t\t\t\t\t\towner=77",
             "\t\t\t\t\t}", " }", "\t\t\t}", "\t\t\trarity=common"]
    lines += [f"\t\t\towner={owner}"] if owner is not None else []
    lines += ["\t\t\tholy_site_owner=5"] if holy else []
    lines += [f"\t\t\ttemplate={template}"] if template else []
    return ("" if col0 else "\t\t") + f"{i}={{\n" + "\n".join(lines) + "\n\t\t}\n"


# id: (owner, durability, its own maximum, template, written at column 0, an enshrined relic)
ARTS = {
    1: (40, "30.5", "60", "", False, False),        # the player's, worn
    2: (40, "75", "75", "", False, False),          # the player's, full
    3: (41, "10", "40", "", False, False),          # a realm vassal's, with a script-set maximum of 40
    4: (50, "59.99", "60", "", False, False),       # a courtier of the player's
    5: (51, "1", "100", "", False, False),          # a courtier of the vassal's
    6: (52, "20", "60", "", False, False),          # a guest at the player's court: outside
    7: (99, "5", "150", "", False, False),          # an independent ruler's: outside
    8: (98, "7", "60", FORBIDDEN, False, False),    # his courtier's severed head: the game will not repair it
    9: (30, "3", "60", "", False, False),           # a dead character's: only `all`
    10: (None, "50", "100", "", False, True),       # an enshrined relic, no owner: only `all`
    11: (40, "12", "60", "", True, False),          # the player's, its head at column 0 (E61's shape)
    12: (99, "160", "150", "", False, False),       # above its maximum: never touched
}


def person(i: int, house: int, *, domain: tuple = (), employer: int | None = None, host: int | None = None) -> str:
    body = f"\tdynasty_house={house}\n"
    if domain:
        body += f"\tlanded_data={{\n\t\tdomain={{ {' '.join(map(str, domain))} }}\n\t}}\n"
    if employer is not None:
        body += f"\tcourt_data={{\n\t\temployer={employer}\n\t\tjoin_court_date=980.1.1\n\t}}\n"
    if host is not None:
        body += f"\tcourt_data={{\n\t\thost={host}\n\t}}\n"
    return char(i, body)


def world(restored=(), extra: dict | None = None) -> bytes:
    """The player 40 holds k_k; 41 holds c_a by a contract with him; 50 and 51 are employed at their courts; 52 is a
    guest at 40's court; 99 holds c_far and answers to nobody, 98 is his courtier; 30 is dead. Houses 7 and 8 are of
    dynasty 1, house 9 of dynasty 2. ``restored`` artifacts are written at their maximum, as the edit should leave
    them."""
    living = (person(40, 7, domain=(0,)) + person(41, 7, domain=(1,)) + person(50, 8, employer=40)
              + person(51, 9, employer=41) + person(52, 9, host=40) + person(99, 8, domain=(2,))
              + person(98, 9, employer=99))
    titles = (title(0, "k_k", "\tholder=40\n") + title(1, "c_a", "\tholder=41\n\tde_facto_liege=0\n")
              + title(2, "c_far", "\tholder=99\n"))
    houses = ('7={\n\tname="dynn_Alpha"\n\tdynasty=1\n}\n8={\n\tlocalized_name="Beta"\n\tdynasty=1\n}\n'
              '9={\n\tname="dynn_Gamma"\n\tdynasty=2\n}\n')
    entries = "".join(art(i, o, top if i in restored else d, top, template=t, col0=c, holy=h)
                      for i, (o, d, top, t, c, h) in {**ARTS, **(extra or {})}.items())
    extra_text = ("vassal_contracts={\n\tactive={\n0={\n\tvassal=41\n\tliege=40\n}\n\t}\n}\n"
                  "currently_played_characters={ 40 }\n" + "artifacts={\n\tartifacts={\n" + entries + "\t}\n}\n")
    return gamestate(living=living, dead=char(30, "\tdynasty_house=7\n"), titles=titles, houses=houses,
                     extra=extra_text)


@pytest.fixture(autouse=True)
def no_terminal(monkeypatch):
    monkeypatch.setattr(cli, "interactive", lambda: False)


@pytest.fixture
def save(tmp_path) -> Path:
    p = tmp_path / "Camp.ck3"
    p.write_bytes(build_ck3(body=world()))
    return p


@pytest.fixture
def game(tmp_path, monkeypatch) -> Path:
    """A game folder whose templates forbid repair of one (and allow another, conditionally)."""
    root = tmp_path / "game"
    d = root / "common" / "artifacts" / "templates"
    d.mkdir(parents=True)
    (d / "00_event_templates.txt").write_text(
        "# can_repair = { always = no } in a comment counts for nothing\n"
        "house_banner_template = {\n\tcan_repair = {\n\t\tis_ai = no\n\t}\n}\n"
        f"{FORBIDDEN} = {{\n\tcan_equip = {{ always = yes }}\n\tcan_repair = {{\n\t\talways = no\n\t}}\n}}\n",
        encoding="utf-8")
    monkeypatch.setattr(E.EditContext, "game_dir", property(lambda self: root))
    return root


def others(save: Path) -> list[str]:
    return sorted(f.name for f in save.parent.iterdir() if f.is_file() and f.name != save.name)


def planned_ids(save: Path, scope: str, *, dangerous: bool = False) -> set[int]:
    """The ids of the artifacts the edit would restore, read back from the gamestate it plans."""
    p = E.plan_edit(save, "repair-artifacts", [scope], dangerous=dangerous)
    before, after = A.artifacts(p.ctx.gamestate), A.artifacts(p.result)
    return {i for i in before if before[i].durability != after[i].durability}


# --------------------------------------------------------------------------- the repair itself
def test_restores_to_the_stored_maximum_and_changes_nothing_else(save):
    """The player's two worn artifacts take their own maximum, byte for byte; everything else of the save, the full
    one and the history's owner= included, is as it was."""
    assert cli.main(["edit", str(save), "repair-artifacts", "mine"]) == 0
    got = read_save(save.with_name("Camp__repair-artifacts.ck3")).gamestate
    assert got == DEFAULT_META + world(restored={1, 11})


def test_a_full_artifact_is_untouched_and_nothing_goes_above_the_maximum(save, game):
    """2 is at its maximum and 12 above it: neither is written. Every value the edit writes is the artifact's own
    maximum (a script-set 40 for 3, not the rarity's 60)."""
    p = E.plan_edit(save, "repair-artifacts", ["all"])
    after = A.artifacts(p.result)
    assert after[2].durability == "75" and after[12].durability == "160"
    assert {c.after for c in p.changes} <= {b"60", b"40", b"100", b"150"} and after[3].durability == "40"
    assert all(after[i].durability == after[i].max_durability for i in (1, 3, 4, 5, 6, 7, 9, 10, 11))
    assert "2 already full" in p.what


def test_the_target_line_counts_holders_artifacts_restored_full_and_skipped(save, game):
    p = E.plan_edit(save, "repair-artifacts", ["realm"])
    assert p.what == ("the realm of 40 P40 (2 rulers and their courtiers): 4 holders in scope; 6 artifacts; "
                      "5 restored to full (+206.51 durability); 1 already full; 0 skipped (the game will not repair "
                      "their template)")


# --------------------------------------------------------------------------- the scopes
@pytest.mark.parametrize("scope, ids", [
    ("mine", {1, 11}),
    ("realm", {1, 3, 4, 5, 11}),                 # rulers 40, 41 and their courtiers 50, 51; not the guest 52
    ("outside", {6, 7}),                         # 52, 99, 98 (8 is skipped); not the dead 30, not the relic
    ("all", {1, 3, 4, 5, 6, 7, 9, 10, 11}),      # the dead's and the ownerless relic's too
    ("41", {3}),                                 # one character, by id
    ("P51", {5}),                                # one character, by name
    ("house 7", {1, 3, 11}),                     # 40 and 41
    ("house 50", {4, 7}),                        # no house 50: the house of character 50 (house 8: 50 and 99)
    ("dynasty 1", {1, 3, 4, 7, 11}),             # houses 7 and 8
    ("dynasty P51", {5, 6}),                     # 51's house 9, dynasty 2: 51, 52 and 98 (whose 8 is skipped)
])
def test_each_scope_picks_its_holders(save, game, scope, ids):
    assert planned_ids(save, scope) == ids


def test_a_wrong_scope_word_names_the_valid_ones_and_writes_nothing(save, capsys):
    assert cli.main(["edit", str(save), "repair-artifacts", "realms"]) == 1
    err = capsys.readouterr().err
    assert "no living character answers to 'realms'" in err
    assert "a scope is one of: all, outside, realm, mine, <character>, house <character | id>" in err
    assert cli.main(["edit", str(save), "repair-artifacts", "house"]) == 1
    assert "'house' needs a character or an id" in capsys.readouterr().err
    assert others(save) == []


# --------------------------------------------------------------------------- templates the game will not repair
def test_a_forbidden_template_is_skipped_and_counted_unless_dangerous(save, game):
    p = E.plan_edit(save, "repair-artifacts", ["outside"])
    assert A.artifacts(p.result)[8].durability == "7" and "1 skipped (the game will not repair" in p.what
    assert A.repair_forbidden(game) == {FORBIDDEN: "common/artifacts/templates/00_event_templates.txt:7"}
    assert planned_ids(save, "outside", dangerous=True) == {6, 7, 8}
    forced = E.plan_edit(save, "repair-artifacts", ["outside"], dangerous=True)
    assert "0 skipped" in forced.what and "1 whose template the game will not repair restored anyway" in forced.what


def test_without_the_game_folder_templated_artifacts_need_dangerous(save, capsys):
    """conftest: no game folder. A scope with no templated worn artifact runs; one with one is refused, and runs
    unchecked under --dangerous, saying so."""
    assert planned_ids(save, "mine") == {1, 11}
    assert cli.main(["edit", str(save), "repair-artifacts", "outside", "--dry-run"]) == 1
    assert "the game folder was not found" in capsys.readouterr().err
    p = E.plan_edit(save, "repair-artifacts", ["outside"], dangerous=True)
    assert "templates not checked" in p.what and A.artifacts(p.result)[8].durability == "60"


# --------------------------------------------------------------------------- the door: dry run, revert, output
def test_dry_run_writes_nothing(save, capsys):
    assert cli.main(["edit", str(save), "repair-artifacts", "mine", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "change at" in out and "dry run: nothing written" in out and others(save) == []


def test_revert_restores_the_old_values(save, game):
    assert cli.main(["edit", str(save), "repair-artifacts", "all"]) == 0
    edited = save.with_name("Camp__repair-artifacts.ck3")
    led = json.loads(E.ledger_path(edited).read_text(encoding="utf-8"))
    assert led["entries"][0]["params"] == {"scope": "all"} and len(led["entries"][0]["changes"]) == 9
    assert cli.main(["edit", str(edited), "revert"]) == 0
    back = read_save(edited.with_name("Camp__repair-artifacts__revert.ck3")).gamestate
    assert back == read_save(save).gamestate


def test_at_most_ten_change_lines_unless_verbose(tmp_path, capsys):
    """Fourteen worn artifacts of the player's: ten lines and the rest counted; -v shows all fourteen."""
    more = {100 + i: (40, "1", "60", "", False, False) for i in range(12)}
    p = tmp_path / "Many.ck3"
    p.write_bytes(build_ck3(body=world(extra=more)))
    assert cli.main(["edit", str(p), "repair-artifacts", "mine", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert out.count("change at") == 10 and "... 4 more with -v" in out
    assert cli.main(["-v", "edit", str(p), "repair-artifacts", "mine", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert out.count("change at") == 14 and "more with -v" not in out
