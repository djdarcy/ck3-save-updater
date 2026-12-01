"""An edit's optional switch: ``[params.<name>] type = "flag"`` (the director's contract line, 2026-11-30).

A flag is given as ``--<name-with-dashes>`` with no value, is false when absent, is never filled by a positional
value, and reaches the edit as a boolean. It is additive: an edit that declares none parses, runs and reports as
before. A flag named like an option of ``ck3update edit`` itself is refused when the pack loads.

Prediction, written before the first run: on the tree as it was, the patch model refuses ``type = "flag"`` ("type
must be one of character, number, text"), so every test that loads the flagged pack fails there; the two tests of
an edit without a flag pass on both trees (guards: they pin that nothing changed for such an edit).

Every file is under ``tmp_path`` or the test's own packs folder."""

from __future__ import annotations

import pytest

from ck3_save_migrator import cli
from ck3_save_migrator import edit as E
from ck3_save_migrator import userpacks as U
from ck3_save_migrator.patches import model as M
from ck3_save_migrator.savefile import read_save
from tests.fixtures.make_ck3 import build_ck3
from tests.test_edit_player_packs import GOLD_BODY, SET_GOLD, gold_pack, write

FLAGGED = SET_GOLD.replace('id = "G1"', 'id = "G2"').replace('name = "set-gold"', 'name = "set-gold-loud"').replace(
    '[[edit]]', '[params.say_so]\ntype = "flag"\nhelp = "also say it"\n\n[[edit]]')
assert "say_so" in FLAGGED


def flagged_pack():
    folder = U.packs_dir() / "flags"
    write(folder / "pack.toml", 'format = 2\nid = "flags"\ntitle = "flags"\norder = ["G2"]\n')
    write(folder / "G2-gold" / "patch.toml", FLAGGED)
    return folder


@pytest.fixture(autouse=True)
def no_terminal(monkeypatch):
    monkeypatch.setattr(cli, "interactive", lambda: False)


@pytest.fixture
def save(tmp_path):
    p = tmp_path / "Camp.ck3"
    p.write_bytes(build_ck3(body=GOLD_BODY))
    return p


def params_of(save, name: str) -> dict:
    return E.read_ledger(save.with_name(f"Camp__{name}.ck3"))["entries"][0]["params"]


def test_a_flag_given_is_true_and_reaches_the_ledger(save):
    flagged_pack()
    assert cli.main(["edit", str(save), "set-gold-loud", "10", "5000", "--say-so"]) == 0
    assert params_of(save, "set-gold-loud") == {"who": 10, "amount": 5000, "say_so": True}


def test_a_flag_absent_is_false(save):
    flagged_pack()
    assert cli.main(["edit", str(save), "set-gold-loud", "10", "5000"]) == 0
    assert params_of(save, "set-gold-loud") == {"who": 10, "amount": 5000, "say_so": False}


def test_a_flag_may_come_before_the_values_and_among_the_commands_own_options(save):
    flagged_pack()
    assert cli.main(["edit", str(save), "set-gold-loud", "--say-so", "10", "--dry-run", "5000"]) == 0
    assert not save.with_name("Camp__set-gold-loud.ck3").exists()          # --dry-run was still the command's


def test_a_positional_value_never_fills_a_flag(save, capsys):
    flagged_pack()
    assert cli.main(["edit", str(save), "set-gold-loud", "10", "5000", "yes"]) == 1
    err = capsys.readouterr().err
    assert "takes 2 value(s) (who, amount)" in err and "not understood: yes" in err


def test_help_shows_a_flag_as_optional(save):
    flagged_pack()
    lines = E.help_lines(E.find_edit("set-gold-loud"))
    assert any(line.endswith("set-gold-loud <who> <amount> [--say-so]") for line in lines)
    assert "  option    : --say-so (optional) -- also say it" in lines


def test_an_edit_made_with_a_flag_can_be_reverted(save):
    flagged_pack()
    assert cli.main(["edit", str(save), "set-gold-loud", "10", "5000", "--say-so"]) == 0
    out = save.with_name("Camp__set-gold-loud.ck3")
    assert cli.main(["edit", str(out), "revert"]) == 0
    assert read_save(out.with_name("Camp__set-gold-loud__revert.ck3")).gamestate == read_save(save).gamestate


@pytest.mark.parametrize("name", ["dry_run", "yes", "in_place", "bak", "no_bak", "dangerous", "output", "o", "v"])
def test_a_flag_named_like_the_commands_own_option_is_refused_at_load(name):
    with pytest.raises(M.PatchError) as exc:
        M._params({"params": {name: {"type": "flag"}}}, "pack/patch.toml")
    assert "an option of `ck3update edit` itself" in str(exc.value) and f"[params.{name}]" in str(exc.value)


def test_a_value_may_still_be_named_like_an_option():
    """Only a flag collides: a value is always written with its value after it, as before."""
    assert M._params({"params": {"output": {"type": "text"}}}, "x") == (("output", "text", ""),)


# ---- additive: an edit that declares no flag is as it was (guards; green on both trees) ----
def test_a_players_edit_without_a_flag_parses_and_reports_as_before(save, capsys):
    gold_pack()
    e = E.find_edit("set-gold")
    assert E.parse_params(e, ["--who", "10", "5000"]) == {"who": "10", "amount": "5000"}
    assert E.help_lines(e)[3] == "  usage     : ck3update edit <save> set-gold <who> <amount>"
    assert cli.main(["edit", str(save), "set-gold", "10"]) == 1
    assert "set-gold needs amount: ck3update edit <save> set-gold <who> <amount>" in capsys.readouterr().err
    assert cli.main(["edit", str(save), "set-gold", "10", "5000"]) == 0
    assert params_of(save, "set-gold") == {"who": 10, "amount": 5000}


def test_a_built_in_edit_without_a_flag_parses_and_reports_as_before():
    e = E.find_edit("acknowledge-child")
    assert E.parse_params(e, ["1", "2", "honest"]) == {"child": "1", "father": "2", "past": "honest"}
    lines = E.help_lines(e)
    assert lines[3] == "  usage     : ck3update edit <save> acknowledge-child <child> <father> <past>"
    assert [line.split(":")[0].strip() for line in lines[4:7]] == ["value", "value", "value"]
    with pytest.raises(E.EditError) as exc:
        E.parse_params(e, ["1", "2", "honest", "extra"])
    assert str(exc.value) == ("acknowledge-child takes 3 value(s) (child, father, past); not understood: extra")
