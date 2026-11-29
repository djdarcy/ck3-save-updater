"""scripts/identity_bisect.py: which commit of a batch changed an arm's output.

No git and no process: the grouping is given an export and a source hash that the test writes, and the search a
probe that answers from a list. result_at is given identity's record in a temporary folder.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("identity_bisect", ROOT / "scripts" / "identity_bisect.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


def test_commits_with_the_same_package_source_are_one_state(tmp_path):
    source = {"c1": "A", "c2": "A", "c3": "B", "c4": "B", "c5": "A"}       # c5 reverts to A: a state of its own
    got = B.states(list(source), tmp_path, export=lambda c, f: (c, Path(c)), tree=lambda root: source[str(root)])
    assert got == [("c1", "A", ["c2"]), ("c3", "B", ["c4"]), ("c5", "A", [])]


def search(shas, base="base", every=False):
    calls = []

    def probe(i):
        calls.append(i)
        return shas[i]
    first, seen = B.bisect(base, [(f"s{i}", "", []) for i in range(len(shas))], probe, every)
    return first, calls


def test_the_search_finds_the_first_state_that_differs_and_runs_few():
    shas = ["base"] * 5 + ["new"] * 3
    first, calls = search(shas)
    assert first == 5 and len(calls) <= 4 and len(set(calls)) == len(calls)      # each state run at most once
    assert search(["new"] * 4)[0] == 0
    assert search(["base"] * 4) == (None, [3])                                  # nothing changed: one run, the last


def test_every_state_runs_with_all_and_finds_the_first():
    first, calls = search(["base", "x", "base", "y"], every=True)
    assert first == 1 and calls == [0, 1]
    first, calls = search(["base", "base"], every=True)
    assert first is None and calls == [0, 1]


def test_a_remembered_run_is_answered_from_identitys_record_and_a_new_one_is_added(tmp_path, monkeypatch):
    arm = B.I.Arm("route", tmp_path / "in.ck3", None, ())
    arm.input.write_text("x", encoding="utf-8")
    key = B.I.run_key(arm, "SRC", None)
    (tmp_path / "runs.json").write_text(json.dumps({key: {"sha": "aaaa"}}), encoding="utf-8")
    ran = []
    assert B.result_at("c1", "SRC", arm, tmp_path, spawn=None, run=lambda *a: ran.append(a)) == ("aaaa", True, "")
    assert ran == []
    monkeypatch.setattr(B.I, "export", lambda c, f: (c, tmp_path))

    def run(arm, root, folder, tag, wrap, spawn):
        return B.I.Result(arm.name, sha="bbbb", exit=0, log=tmp_path / "x.log")
    assert B.result_at("c2", "SRC2", arm, tmp_path, spawn=None, run=run) == ("bbbb", False, "")
    runs = json.loads((tmp_path / "runs.json").read_text(encoding="utf-8"))
    assert runs[key]["sha"] == "aaaa" and runs[B.I.run_key(arm, "SRC2", None)]["sha"] == "bbbb"
