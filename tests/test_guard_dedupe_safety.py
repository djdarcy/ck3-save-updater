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


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """runs/a/autosave-guard holds two copies of one content; runs/b is a junction to outside/, whose
    autosave-guard holds a third copy. R: holds the content, as check-r requires."""
    runs, outside, r_runs = tmp_path / "runs", tmp_path / "outside", tmp_path / "R" / "runs"
    for d in (runs / "a" / "autosave-guard", outside / "autosave-guard", r_runs / "a" / "autosave-guard"):
        d.mkdir(parents=True)
    for p in (runs / "a" / "autosave-guard" / "x.ck3", runs / "a" / "autosave-guard" / "y.ck3",
              outside / "autosave-guard" / "z.ck3", r_runs / "a" / "autosave-guard" / "x.ck3"):
        p.write_bytes(b"same content")
    junction(runs / "b", outside)
    mod = load()
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(mod, "RUNS", runs)
    monkeypatch.setattr(mod, "STORE", tmp_path / "store")
    monkeypatch.setattr(mod, "R_RUNS", r_runs)
    removed = []
    monkeypatch.setattr(os, "remove", lambda p: removed.append(Path(p)))
    return mod, runs, outside, removed


def test_the_walk_prunes_a_junction(tree):
    mod, runs, outside, _ = tree
    assert (runs / "b").is_junction()
    assert [p.name for p in mod.guard_files()] == ["x.ck3", "y.ck3"]


def test_apply_moves_and_deletes_only_inside_the_runs_folder(tree, monkeypatch):
    mod, runs, outside, removed = tree
    monkeypatch.setattr(sys, "argv", ["guard_dedupe.py", "apply"])
    assert mod.main() == 0
    assert (outside / "autosave-guard" / "z.ck3").read_bytes() == b"same content"      # never touched
    assert removed and all(runs in p.parents and "outside" not in p.parts for p in removed)


def test_the_stops_are_explicit_not_asserts():
    """An assert vanishes under python -O; the script's safety stops must not."""
    source = (ROOT / "tests" / "one-offs" / "guard_dedupe.py").read_text(encoding="utf-8")
    assert "\n            assert " not in source and "STOP:" in source
