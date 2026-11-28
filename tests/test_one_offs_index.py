"""scripts/one_offs_index.py: the index lists every one-off, by its question, and hides none.

A made-up folder holds each case: a script with a row, one with none, a row whose script is gone, a group the groups
table lacks. And one cheap check on the real folder: every script in tests/one-offs appears in the index it builds.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("one_offs_index", ROOT / "scripts" / "one_offs_index.py")
IX = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(IX)

QUESTIONS = ("path\tquestion\tgroup\tanswered by\tacts\n"
             "tests/one-offs/who.py\tWho holds what?\twho holds what across saves\tholders\t\n"
             "tests/one-offs/thinking/drive.py\tMake/Do: drive the game.\tdrive the game\t\tyes\n"
             "tests/one-offs/odd.py\tAn odd one?\ta group nobody listed\t\t\n"
             "tests/one-offs/gone.py\tGone?\twho holds what across saves\t\t\n")
GROUPS = ("group\tkind\tverdict\thome\n"
          "who holds what across saves\tcompare things across saves\tbuilt\ttools run holders\n"
          "drive the game\tthe record of an investigation\telsewhere\tck3update soak\n")


@pytest.fixture
def repo(tmp_path):
    f = tmp_path / "tests" / "one-offs"
    (f / "thinking").mkdir(parents=True)
    for p in ("who.py", "thinking/drive.py", "odd.py"):
        (f / p).write_text('"""x"""\n', encoding="utf-8")
    (f / "new.py").write_text('"""A brand new probe asks this.\n\nMore."""\n', encoding="utf-8")
    (f / "INDEX-questions.tsv").write_text(QUESTIONS, encoding="utf-8")
    (f / "INDEX-groups.tsv").write_text(GROUPS, encoding="utf-8")
    return tmp_path


def test_every_script_is_listed_and_nothing_is_hidden(repo):
    text = IX.build(repo / "tests" / "one-offs")
    assert "4 scripts." in text
    assert "### who holds what across saves (1)\n\n**built**: tools run holders" in text
    assert "- `tests/one-offs/who.py` -- Who holds what? _(answered by holders)_" in text
    assert "- `tests/one-offs/thinking/drive.py` -- Make/Do: drive the game. _(acts)_" in text
    assert "## Not yet given a question (1)" in text and "`tests/one-offs/new.py` -- A brand new probe asks this." in text
    assert "## Rows whose script is gone (1)" in text and "- `tests/one-offs/gone.py`" in text
    assert "## Groups not in INDEX-groups.tsv" in text and "a group nobody listed: `tests/one-offs/odd.py`" in text
    assert text.index("## Compare things across saves") < text.index("## The record of an investigation")


def test_check_says_whether_the_index_is_current(repo, capsys):
    assert IX.main(["--root", str(repo), "--check"]) == 1
    assert IX.main(["--root", str(repo)]) == 0
    assert IX.main(["--root", str(repo), "--check"]) == 0
    (repo / "tests" / "one-offs" / "another.py").write_text('"""Another."""\n', encoding="utf-8")
    assert IX.main(["--root", str(repo), "--check"]) == 1          # a new script makes it stale
    assert "out of date" in capsys.readouterr().out


def test_the_real_folder_lists_every_script():
    folder = ROOT / "tests" / "one-offs"
    text = IX.build(folder)
    missing = [p.relative_to(ROOT).as_posix() for p in folder.rglob("*.py") if "__pycache__" not in p.parts
               and f"`{p.relative_to(ROOT).as_posix()}`" not in text]
    assert missing == []
