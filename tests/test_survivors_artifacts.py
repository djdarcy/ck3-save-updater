"""The artifact reader's two guards: an owner that is not a number, and a commented-out line in the game's files.

Written for the surviving mutants of the v0.6.192 sweep (M66, M69), from the contracts in artifacts.py's docstring
and the repair-artifacts design (2026-11-29__19-26-17, the reader by braces and the template check): an artifact's
``owner=`` is a character id, and a position is recorded only where one was read; the game's script files are read
with their comments removed, so a commented line says nothing.

Nothing here writes a save: ``copy_entry`` returns the entry's bytes, and the templates folder is under ``tmp_path``
(rule 1b).
"""
from __future__ import annotations

from pathlib import Path

from ck3_save_migrator import artifacts as A
from tests.test_edit_repair_artifacts import art
from tests.test_translate import gamestate


def db(entries: str) -> bytes:
    return gamestate(extra="artifacts={\n\tartifacts={\n" + entries + "\t}\n}\n")


def test_an_artifact_whose_owner_is_not_an_id_is_read_as_ownerless_and_keeps_no_owner_position():
    """CONSEQUENCE: 7 (safety) -- an owner position is recorded only where the owner was read as a character id.

    ``copy_entry`` overwrites the bytes the position names: a position taken from a value that is not an id points
    at a word the copy then replaces with a character id, and the entry it writes is not the one it read.
    """
    g = db(art(1, "none", "10", "60") + art(2, 40, "10", "60"))
    arts = A.artifacts(g)
    assert (arts[1].owner, arts[1].owner_at) == (None, None)
    assert arts[2].owner == 40 and arts[2].owner_at is not None          # the control: an id does carry its position

    copied = A.copy_entry(g, arts[1], 9, 500)
    assert b"owner=none" in copied and b"owner=500" not in copied        # nothing was overwritten
    assert copied.lstrip().startswith(b"9={")
    # the control again: a numeric owner is the one thing a copy does change
    assert b"owner=500" in A.copy_entry(g, arts[2], 9, 500)


def test_a_commented_out_can_repair_no_does_not_forbid_repair(tmp_path: Path):
    """CONSEQUENCE: 5 (behaviour) -- the game's template files are read with their comments stripped.

    A template whose refusal is commented out is one the game will repair, so skipping it refuses a repair the game
    allows; the line number reported is still the line in the file as it stands.
    """
    d = tmp_path / "game" / "common" / "artifacts" / "templates"
    d.mkdir(parents=True)
    (d / "00_templates.txt").write_text(
        "banner_template = {\n"
        "\t# can_repair = { always = no }\n"                             # a comment inside the body counts for nothing
        "\tcan_repair = { is_ai = no }\n"
        "}\n"
        "head_template = {\n"
        "\tcan_repair = { always = no }\n"
        "}\n", encoding="utf-8")
    assert A.repair_forbidden(tmp_path / "game") == {
        "head_template": "common/artifacts/templates/00_templates.txt:5"}
