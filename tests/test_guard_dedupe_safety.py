"""tests/one-offs/guard_dedupe.py never walks, moves or deletes through a link (the deleting one-offs read, note
2026-11-25 22:08: Python 3.12's os.walk descends a junction even with followlinks=False).

Everything lives in tmp_path, the delete is stubbed (it records and removes nothing), and the runs, store and R:
folders are pointed at tmp_path before main() runs. So the test cannot delete a real file even if the guard under
test is broken.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="junctions are a Windows feature")


def load():
    spec = importlib.util.spec_from_file_location("guard_dedupe", ROOT / "tests" / "one-offs" / "guard_dedupe.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def junction(link: Path, target: Path) -> None:
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


def build(tmp_path, monkeypatch, with_junction: bool):
    """runs/a/autosave-guard holds two copies of one content; with_junction: runs/b is a junction to outside/, whose
    autosave-guard holds a third copy. R: holds the content, as check-r requires. The delete is stubbed (it records
    and removes nothing); the store and the moves are inside tmp_path."""
    runs, outside, r_runs = tmp_path / "runs", tmp_path / "outside", tmp_path / "R" / "runs"
    for d in (runs / "a" / "autosave-guard", outside / "autosave-guard", r_runs / "a" / "autosave-guard"):
        d.mkdir(parents=True)
    for p in (runs / "a" / "autosave-guard" / "x.ck3", runs / "a" / "autosave-guard" / "y.ck3",
              outside / "autosave-guard" / "z.ck3", r_runs / "a" / "autosave-guard" / "x.ck3"):
        p.write_bytes(b"same content")
    if with_junction:
        junction(runs / "b", outside)
    mod = load()
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(mod, "RUNS", runs)
    monkeypatch.setattr(mod, "STORE", tmp_path / "store")
    monkeypatch.setattr(mod, "R_RUNS", r_runs)
    removed = []
    monkeypatch.setattr(os, "remove", lambda p: removed.append(Path(p)))
    return mod, runs, outside, removed


@pytest.fixture
def tree(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch, with_junction=True)


@pytest.fixture
def plain(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch, with_junction=False)


def test_a_junction_under_the_runs_folder_stops_the_walk(tree):
    """The safedel session, 2026-11-26: never skip a part quietly; a link anywhere stops the run, naming it."""
    mod, runs, outside, _ = tree
    assert mod.linked(runs / "b") and not mod.linked(runs / "a")     # os.lstat, so it runs on Python 3.11 too (E48)
    with pytest.raises(mod.Linked, match=r"1 linked path"):
        mod.guard_files()


def test_the_runs_folder_itself_a_junction_stops_the_walk(tmp_path, monkeypatch):
    mod, runs, outside, removed = build(tmp_path, monkeypatch, with_junction=False)
    junction(tmp_path / "runs_link", runs)
    monkeypatch.setattr(mod, "RUNS", tmp_path / "runs_link")
    with pytest.raises(mod.Linked, match="is itself a link"):
        mod.guard_files()


def test_an_unreadable_path_counts_as_linked(tmp_path):
    """When lstat fails, the walk refuses the path rather than treating it as a plain folder."""
    assert load().linked(tmp_path / "does-not-exist")


def test_docs_guard_and_guard_dedupe_share_one_linked():
    """The two scripts cannot share a module without a new import, so the body is written twice; this pins it."""
    import inspect
    spec = importlib.util.spec_from_file_location("docs_guard_x", ROOT / "tests" / "one-offs" / "docs_guard.py")
    docs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(docs)
    assert inspect.getsource(docs.linked) == inspect.getsource(load().linked)


def test_apply_with_a_junction_present_moves_and_deletes_nothing(tree, monkeypatch, capsys):
    mod, runs, outside, removed = tree
    monkeypatch.setattr(sys, "argv", ["guard_dedupe.py", "apply"])
    assert mod.main() == 1
    out = capsys.readouterr().out
    assert "STOP:" in out and "nothing was moved or deleted" in out
    assert removed == []
    assert (outside / "autosave-guard" / "z.ck3").read_bytes() == b"same content"      # never touched
    assert sorted(p.name for p in (runs / "a" / "autosave-guard").iterdir()) == ["x.ck3", "y.ck3"]   # nothing moved
    assert not (runs.parent / "store").exists()


def test_apply_without_links_dedupes_inside_the_runs_folder(plain, monkeypatch):
    mod, runs, outside, removed = plain
    monkeypatch.setattr(sys, "argv", ["guard_dedupe.py", "apply"])
    assert mod.main() == 0
    assert removed and all(runs in p.parents for p in removed)
    assert (outside / "autosave-guard" / "z.ck3").read_bytes() == b"same content"


def test_the_stops_are_explicit_not_asserts():
    """An assert vanishes under python -O; the script's safety stops must not."""
    source = (ROOT / "tests" / "one-offs" / "guard_dedupe.py").read_text(encoding="utf-8")
    assert "\n            assert " not in source and "STOP:" in source
