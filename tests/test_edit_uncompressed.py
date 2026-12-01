"""The editor reads every save kind the shared reader reads (row E63 of the emerging track, 2026-11-30).

The game writes an uncompressed save (header kind 00, "Text") when its saves are not compressed, and every console
``save`` under debug mode is one. ``savefile.parse_save`` has read that kind since 0.5.34 and written it as kind 02
since 0.6.37, but the editor's own reader table (0.5.7) listed kind 02 alone, so ``ck3update edit`` refused the
game's own save and called it "a binary save".

Prediction, written before the fix: on the tree as it was, every test here but the binary refusal fails at
``open_context`` with that message; with the table following the shared reader, the edit runs, the copy is a kind 02
save with the gamestate changed only where the edit changed it, and ``revert`` gives the original's gamestate back
byte for byte.

Every file is under ``tmp_path``; a refusal that stopped refusing would write there and nowhere else."""

from __future__ import annotations

from pathlib import Path

import pytest

from ck3_save_migrator import cli
from ck3_save_migrator import edit as E
from ck3_save_migrator import savefile as sf
from tests.fixtures.make_ck3 import DEFAULT_BODY, DEFAULT_META, build_ck3

MANAGER = b"ironman_manager={\n\tironman=yes\n\tdate=987.10.27\n\tsave_game=\"Iron\"\n}\n"
IRON_META = DEFAULT_META.replace(b"\tironman=no\n", b"\tironman=yes\n")
GAMESTATE = IRON_META + DEFAULT_BODY + MANAGER
FLIPPED = GAMESTATE.replace(b"\tironman=yes\n", b"\tironman=no\n")


@pytest.fixture(autouse=True)
def no_terminal(monkeypatch):
    monkeypatch.setattr(cli, "interactive", lambda: False)


def text_save(tmp_path: Path, name: str = "Console.ck3") -> Path:
    """A kind 00 save as the game writes it: the header, then the whole gamestate as plain text, no zip."""
    p = tmp_path / name
    p.write_bytes(b"SAV01007d3b0037" + f"{len(IRON_META):08x}".encode("ascii") + b"\n" + GAMESTATE)
    return p


def test_the_fixture_is_an_uncompressed_save_the_shared_reader_reads(tmp_path):
    save = sf.read_save(text_save(tmp_path))
    assert save.header.kind == sf.KIND_TEXT and save.gamestate == GAMESTATE


def test_an_uncompressed_save_is_edited_and_the_copy_is_written_compressed(tmp_path, capsys):
    p = text_save(tmp_path)
    before = p.read_bytes()
    assert cli.main(["edit", str(p), "ironman-off"]) == 0
    said = capsys.readouterr()
    out = sf.read_save(p.with_name("Console__ironman-off.ck3"))
    assert out.header.kind == sf.KIND_UNIFIED_TEXT          # a kind the game loads
    assert out.gamestate == FLIPPED                          # the edit's two places and nothing else
    assert p.read_bytes() == before                          # the input is never touched
    assert "written compressed" in said.out + said.err       # the command says the kind differs from the input's


def test_a_compressed_save_gets_no_line_about_compression(tmp_path, capsys):
    p = tmp_path / "Zip.ck3"
    p.write_bytes(build_ck3(meta=IRON_META, body=DEFAULT_BODY + MANAGER))
    assert cli.main(["edit", str(p), "ironman-off", "--dry-run"]) == 0
    said = capsys.readouterr()
    assert "written compressed" not in said.out + said.err


def test_a_dry_run_on_an_uncompressed_save_plans_and_writes_nothing(tmp_path, capsys):
    p = text_save(tmp_path)
    assert cli.main(["edit", str(p), "ironman-off", "--dry-run"]) == 0
    assert "nothing written" in capsys.readouterr().out
    assert sorted(f.name for f in tmp_path.iterdir()) == ["Console.ck3"]


def test_revert_gives_back_the_uncompressed_originals_gamestate(tmp_path):
    p = text_save(tmp_path)
    assert cli.main(["edit", str(p), "ironman-off"]) == 0
    out = p.with_name("Console__ironman-off.ck3")
    assert cli.main(["edit", str(out), "revert"]) == 0
    assert sf.read_save(out.with_name("Console__ironman-off__revert.ck3")).gamestate == GAMESTATE


def test_in_place_keeps_the_uncompressed_original_as_the_backup(tmp_path):
    p = text_save(tmp_path)
    before = p.read_bytes()
    assert cli.main(["edit", str(p), "ironman-off", "--in-place", "--yes"]) == 0
    assert p.with_name("Console.bak.ck3").read_bytes() == before
    now = sf.read_save(p)
    assert now.header.kind == sf.KIND_UNIFIED_TEXT and now.gamestate == FLIPPED


def test_the_editor_reads_every_kind_the_shared_reader_reads():
    """One list, not two: a kind the shared reader learns is a kind the editor opens."""
    assert set(sf.SUPPORTED_KINDS | sf.TEXT_KINDS) <= set(E.READERS)


@pytest.mark.parametrize("kind", [1, 3, 5])
def test_a_binary_save_keeps_its_message(tmp_path, capsys, kind):
    p = tmp_path / "Bin.ck3"
    p.write_bytes(build_ck3(kind=kind))
    assert cli.main(["edit", str(p), "ironman-off"]) == 1
    err = capsys.readouterr().err
    assert "binary save" in err and f"header kind {kind:02x}" in err and sf.KIND_NAMES[kind] in err


def test_an_unreadable_text_kind_is_not_called_binary(tmp_path, capsys):
    """Kind 04 (SplitText) is text the tool has no reader for: the message names the kind and does not say binary."""
    p = tmp_path / "Split.ck3"
    p.write_bytes(build_ck3(kind=4))
    assert cli.main(["edit", str(p), "ironman-off"]) == 1
    err = capsys.readouterr().err
    assert "header kind 04" in err and "SplitText" in err and "binary" not in err
