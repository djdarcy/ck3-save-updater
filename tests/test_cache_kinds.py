"""`ck3update cache where` and `cache clear [kind ...]`: every kind of file the tool keeps between runs is shown and
can be removed, all at once or one kind at a time (cachekinds.py).

2026-11-25: `where` counted only the block indexes and said "0 cached index(es)" with two remembered files in the
folder, and `clear` left the toolbox's files behind. Every test runs in the test's own cache folder (conftest sets
CK3UPDATE_CACHE_DIR), so no test can reach the player's.
"""
from __future__ import annotations

import os

import pytest

from ck3_save_migrator import cachekinds as CK
from ck3_save_migrator import cli
from ck3_save_migrator import lint as L
from ck3_save_migrator import plancache
from ck3_save_migrator.patches import blockindex as BI
from ck3_save_migrator.toolbox import holdings


@pytest.fixture
def full(tmp_path):
    """One file of each kind, written where each kind's own module writes it, and one stranger in each folder."""
    base = CK.cache_dir()
    made = {
        "indexes": base / "ab12-v1.idx",
        "plans": plancache.cache_dir() / "cd34.json",
        "lint": base / "coverage-ef56-0001.json",
        "toolbox": holdings.folder() / "holdings-0789-aaaa.json",
    }
    for p in made.values():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 1000)
    strangers = [base / "notes.txt", holdings.folder() / "mine.json"]
    for p in strangers:
        p.write_text("not the tool's", encoding="utf-8")
    return made, strangers


def where(capsys) -> dict[str, int]:
    assert cli.main(["cache", "where"]) == 0
    out = capsys.readouterr().out
    return {k.label: int(ln.split(k.label)[1].split()[0]) for k in CK.KINDS for ln in out.splitlines() if k.label in ln}


def test_where_shows_every_kind_with_its_count(full, capsys):
    assert where(capsys) == {"save block maps": 1, "plan verdicts": 1, "lint reference counts": 1,
                             "toolbox save readings": 1}


def test_clear_one_kind_leaves_the_others(full, capsys):
    made, strangers = full
    assert cli.main(["cache", "clear", "lint"]) == 0
    assert "removed 1 file(s)" in capsys.readouterr().out
    assert not made["lint"].exists() and all(made[k].exists() for k in ("indexes", "plans", "toolbox"))
    assert cli.main(["cache", "clear", "toolbox", "plans"]) == 0
    assert made["indexes"].exists() and not made["toolbox"].exists() and not made["plans"].exists()


def test_clear_with_no_kind_removes_every_kind_and_nothing_else(full, capsys):
    made, strangers = full
    assert cli.main(["cache", "clear"]) == 0
    out = capsys.readouterr().out
    assert "removed 4 file(s)" in out
    assert not any(p.exists() for p in made.values()) and all(p.exists() for p in strangers)


def test_an_unknown_kind_is_refused_and_nothing_is_removed(full, capsys):
    made, _ = full
    assert cli.main(["cache", "clear", "everything"]) == 2
    assert "no cache kind named everything" in capsys.readouterr().err
    assert all(p.exists() for p in made.values())


@pytest.mark.skipif(os.name == "nt" and not hasattr(os, "symlink"), reason="no symlinks")
def test_a_link_in_the_cache_folder_is_never_followed_or_removed(tmp_path, capsys):
    outside = tmp_path / "outside.idx"
    outside.write_bytes(b"keep")
    link = CK.cache_dir() / "linked.idx"
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("this account cannot create symlinks")
    cli.main(["cache", "clear"])
    assert outside.read_bytes() == b"keep" and link.is_symlink()


def test_every_file_a_kinds_own_module_writes_is_on_the_list(tmp_path, monkeypatch):
    """The list is by name pattern, so a module that starts writing a new kind of file must be added to it. Each
    writer here writes for real, into the test's own cache folder."""
    from ck3_save_migrator import config
    from tests.fixtures.make_ck3 import DEFAULT_META, build_ck3
    from tests.test_land import world
    from tests.test_lint_fields import REF, faith, save
    monkeypatch.setattr(config, "index_cache_on", lambda path=None: True)
    BI.forget()
    BI.index_for(b"a={\n\tb={ 1 }\n}\n")
    L.check_reference_fields(save(*(faith(i) for i in range(30))), L.LintReport(), REF)
    p = tmp_path / "s.ck3"
    p.write_bytes(build_ck3(meta=DEFAULT_META, body=world()))
    holdings.load("s", p)
    written = {q for q in CK.cache_dir().rglob("*") if q.is_file()}
    listed = {q for k in CK.KINDS for q in CK.files(k)}
    assert written and written <= listed, sorted(str(q) for q in written - listed)
