"""tests/harness/redgreen.py: the red-green audit never writes to the real tree, and says RED and GREEN truly.

Every "real tree" here is a small made-up project under tmp_path, hashed before and after. The harness is loaded by
path (it is a tool beside the tests, not part of the package).
"""
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
from dataclasses import replace as dataclass_replace
from pathlib import Path

import pytest

HARNESS = Path(__file__).parent / "harness" / "redgreen.py"
_spec = importlib.util.spec_from_file_location("harness_redgreen", HARNESS)
rg = importlib.util.module_from_spec(_spec)
sys.modules["harness_redgreen"] = rg
_spec.loader.exec_module(rg)

MODULE = '''def clamp(x):
    if x < 0:
        return 0
    return x


def label(x):
    return "n=" + str(x)
'''
TEST = '''from thing import clamp, label


def test_clamp_floors_at_zero():
    assert clamp(-5) == 0


def test_label_is_text():
    assert isinstance(label(3), str)
'''
FILES = ["thing.py", "test_thing.py"]


def hashes(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


@pytest.fixture
def project(tmp_path):
    """A made-up project (the "real tree") and a folder for copies."""
    root = tmp_path / "real"
    root.mkdir()
    (root / "thing.py").write_text(MODULE, encoding="utf-8")
    (root / "test_thing.py").write_text(TEST, encoding="utf-8")
    dest = tmp_path / "copies"
    dest.mkdir()
    return root, dest


RED = rg.Mutant("no floor", "thing.py", "    if x < 0:\n        return 0\n", "")
GREEN = rg.Mutant("label wording", "thing.py", '"n=" + str(x)', '"N=" + str(x)', expect="green")


def test_a_caught_mutant_is_red_a_surviving_one_green_and_the_real_tree_is_untouched(project):
    root, dest = project
    before = hashes(root)
    copy, skipped = rg.make_copy(root, dest, FILES)
    lines = []
    verdicts = rg.audit(copy, [RED, GREEN], ["test_thing.py"], say=lines.append)
    assert [(v.name, v.colour, v.as_expected) for v in verdicts] == [("no floor", "red", True),
                                                                     ("label wording", "green", True)]
    assert skipped == 0 and lines[0].startswith("unchanged: GREEN")
    assert hashes(root) == before
    assert (copy / "thing.py").read_text(encoding="utf-8") == MODULE          # each mutant is undone in the copy


def test_a_surviving_mutant_expected_red_is_reported_as_not_expected(project):
    root, dest = project
    copy, _ = rg.make_copy(root, dest, FILES)
    lines = []
    (v,) = rg.audit(copy, [rg.Mutant("label wording", "thing.py", '"n="', '"N="')], ["test_thing.py"], say=lines.append)
    assert v.colour == "green" and not v.as_expected
    assert "expected RED" in lines[-1]


def test_a_run_killed_part_way_leaves_the_real_tree_and_the_copy_as_they_were(project):
    root, dest = project
    before = hashes(root)
    copy, _ = rg.make_copy(root, dest, FILES)
    calls = []

    def killed(copy_, select, timeout):
        calls.append((copy_ / "thing.py").read_text(encoding="utf-8"))
        if len(calls) == 2:                               # the first call is the unchanged run
            raise KeyboardInterrupt
        return 0, "ok"

    with pytest.raises(KeyboardInterrupt):
        rg.audit(copy, [RED, GREEN], ["test_thing.py"], runner=killed, say=lambda s: None)
    assert calls[1] != MODULE                             # the mutant really was in place when the run died
    assert hashes(root) == before
    assert (copy / "thing.py").read_text(encoding="utf-8") == MODULE


@pytest.mark.parametrize("target", ["../real/thing.py", "../outside.py"])
def test_a_target_outside_the_copy_is_refused_before_anything_is_written(project, target):
    root, dest = project
    (dest / "outside.py").write_text(MODULE, encoding="utf-8")
    before, outside = hashes(root), (dest / "outside.py").read_bytes()
    copy, _ = rg.make_copy(root, dest, FILES)
    ran = []
    with pytest.raises(rg.AuditError, match="outside the copy"):
        rg.audit(copy, [RED, rg.Mutant("escape", target, "    if x < 0:", "    if False:")], ["test_thing.py"],
                 runner=lambda *a: ran.append(a) or (0, "ok"), say=lambda s: None)
    assert ran == []                                       # refused before the first run, and before the first mutant
    assert hashes(root) == before and (dest / "outside.py").read_bytes() == outside


@pytest.mark.parametrize("old, times", [("    return nothing_like_this", 0), ("return", 3)])
def test_an_anchor_that_is_not_found_exactly_once_stops_the_audit(project, old, times):
    root, dest = project
    copy, _ = rg.make_copy(root, dest, FILES)
    ran = []
    with pytest.raises(rg.AuditError, match=f"occurs {times} times"):
        rg.audit(copy, [rg.Mutant("vague", "thing.py", old, "pass")], ["test_thing.py"],
                 runner=lambda *a: ran.append(a) or (0, "ok"), say=lambda s: None)
    assert ran == []


@pytest.mark.parametrize("line_end", [b"\n", b"\r\n"])
def test_an_anchor_over_several_lines_matches_a_file_in_either_line_ending(project, line_end):
    root, dest = project
    (root / "thing.py").write_bytes(MODULE.encode().replace(b"\n", line_end))
    copy, _ = rg.make_copy(root, dest, FILES)
    seen = []

    def look(copy_, select, timeout):
        seen.append((copy_ / "thing.py").read_bytes())
        return (0, "ok") if len(seen) == 1 else (1, "1 failed")

    (v,) = rg.audit(copy, [rg.Mutant("no floor", "thing.py", "    if x < 0:\n        return 0\n", "    pass\n")],
                    ["test_thing.py"], runner=look, say=lambda s: None)
    assert v.colour == "red"
    assert seen[1] == MODULE.replace("    if x < 0:\n        return 0\n", "    pass\n").encode().replace(b"\n", line_end)
    assert (copy / "thing.py").read_bytes() == seen[0]


def test_a_mutant_with_its_own_selection_runs_that_one_and_each_selection_is_checked_unchanged_first(project):
    root, dest = project
    copy, _ = rg.make_copy(root, dest, FILES)
    ran = []

    def note(copy_, select, timeout):
        ran.append((tuple(select), (copy_ / "thing.py").read_text(encoding="utf-8") == MODULE))
        return (0, "ok") if ran[-1][1] else (1, "1 failed")

    own = rg.Mutant("label wording", "thing.py", '"n="', '"N="', select=("test_thing.py::test_label_is_text",))
    verdicts = rg.audit(copy, [RED, own, RED], ["test_thing.py"], runner=note, say=lambda s: None)
    assert [v.colour for v in verdicts] == ["red", "red", "red"]
    assert ran == [(("test_thing.py",), True), (("test_thing.py::test_label_is_text",), True),     # unchanged, once each
                   (("test_thing.py",), False), (("test_thing.py::test_label_is_text",), False),
                   (("test_thing.py",), False)]


def test_a_mutant_of_several_pieces_is_applied_whole_and_undone_whole(project):
    root, dest = project
    copy, _ = rg.make_copy(root, dest, FILES)
    seen = []

    def look(copy_, select, timeout):
        seen.append(((copy_ / "thing.py").read_text(encoding="utf-8"), (copy_ / "test_thing.py").read_text(encoding="utf-8")))
        return (0, "ok") if len(seen) == 1 else (1, "1 failed")

    m = rg.Mutant("three pieces", "thing.py", "    if x < 0:", "    if x < -1:",
                  also=(("thing.py", '"n="', '"N="'), ("test_thing.py", "clamp(-5) == 0", "clamp(-5) == 1")))
    rg.audit(copy, [m], ["test_thing.py"], runner=look, say=lambda s: None)
    mutated, mutated_test = seen[1]
    assert "if x < -1:" in mutated and '"N="' in mutated and "clamp(-5) == 1" in mutated_test
    assert ((copy / "thing.py").read_text(encoding="utf-8"), (copy / "test_thing.py").read_text(encoding="utf-8")) == seen[0]
    with pytest.raises(rg.AuditError, match="three pieces: the anchor occurs 0 times"):       # a later piece is checked too
        rg.audit(copy, [dataclass_replace(m, also=(("thing.py", "no such text", "x"),))], ["test_thing.py"],
                 runner=lambda *a: pytest.fail("ran"), say=lambda s: None)


def test_a_selection_that_fails_unchanged_stops_the_audit(project):
    root, dest = project
    copy, _ = rg.make_copy(root, dest, FILES)
    with pytest.raises(rg.AuditError, match="not green on the unchanged copy"):
        rg.audit(copy, [RED], ["test_thing.py"], runner=lambda *a: (1, "1 failed"), say=lambda s: None)
    assert (copy / "thing.py").read_text(encoding="utf-8") == MODULE


def test_a_run_past_its_time_limit_counts_as_noticed_and_a_broken_selection_stops(project):
    root, dest = project
    copy, _ = rg.make_copy(root, dest, FILES)
    answers = iter([(0, "ok"), (None, "no result within 1 s; stopped")])
    (v,) = rg.audit(copy, [RED], ["test_thing.py"], runner=lambda *a: next(answers), say=lambda s: None)
    assert v.colour == "hung" and v.as_expected
    answers = iter([(0, "ok"), (4, "usage error")])
    with pytest.raises(rg.AuditError, match="could not run the selection"):
        rg.audit(copy, [RED], ["test_thing.py"], runner=lambda *a: next(answers), say=lambda s: None)


def test_a_real_run_past_its_time_limit_is_stopped(project):
    root, dest = project
    (root / "test_slow.py").write_text("import time\n\n\ndef test_sleeps():\n    time.sleep(60)\n", encoding="utf-8")
    copy, _ = rg.make_copy(root, dest, FILES + ["test_slow.py"])
    code, tail = rg.run_pytest(copy, ["test_slow.py"], timeout=3)
    assert code is None and "stopped" in tail


def test_only_a_folder_the_harness_made_is_written_to_or_removed(project, monkeypatch):
    root, dest = project
    before = hashes(root)
    monkeypatch.setattr(shutil, "rmtree", lambda *a, **k: pytest.fail("rmtree was reached"))
    with pytest.raises(rg.AuditError, match="not a copy this harness made"):
        rg.remove_copy(root)
    with pytest.raises(rg.AuditError, match="not a copy this harness made"):
        rg.audit(root, [RED], ["test_thing.py"], runner=lambda *a: pytest.fail("ran"), say=lambda s: None)
    assert hashes(root) == before


def test_the_copy_holds_what_git_knows_and_leaves_out_ignored_and_linked_paths(project):
    root, dest = project
    (root / ".gitignore").write_text("data/\n", encoding="utf-8")
    (root / "data").mkdir()
    (root / "data" / "big.bin").write_bytes(b"x" * 10)
    elsewhere = dest.parent / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "secret.py").write_text("SECRET = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    listed = rg.tracked_files(root)
    assert sorted(listed) == [".gitignore", "test_thing.py", "thing.py"]
    try:                                                    # a linked folder inside the tree, pointing outside it
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(elsewhere), str(root / "linked"))
        else:
            os.symlink(elsewhere, root / "linked", target_is_directory=True)
    except OSError:
        pytest.skip("cannot make a link here")
    copy, skipped = rg.make_copy(root, dest, listed + ["linked/secret.py", "gone.py"])
    assert skipped == 2
    assert sorted(p.name for p in copy.iterdir()) == [".gitignore", rg.MARKER, "test_thing.py", "thing.py"]
    assert (elsewhere / "secret.py").read_text(encoding="utf-8") == "SECRET = 1\n"


def test_mutants_in_a_package_imported_from_elsewhere_are_refused(project, monkeypatch):
    root, dest = project
    (root / "pkg").mkdir()
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "core.py").write_text(MODULE, encoding="utf-8")
    copy, _ = rg.make_copy(root, dest, FILES + ["pkg/__init__.py", "pkg/core.py"])
    m = [rg.Mutant("in a package", "pkg/core.py", "    if x < 0:", "    if False:")]
    rg.check_imports(copy, m)                                # imported from the copy: accepted
    monkeypatch.setattr(rg, "imported_from", lambda c, p: root / "pkg" / "__init__.py")
    with pytest.raises(rg.AuditError, match="not from the copy"):
        rg.check_imports(copy, m)
    rg.check_imports(copy, [RED])                            # a file outside any package needs no such proof


def test_a_mutant_list_is_read_and_a_malformed_one_refused(tmp_path):
    good = tmp_path / "good.toml"
    good.write_text('select = ["tests/test_x.py"]\ntimeout = 30\n\n[[mutant]]\nname = "a"\nfile = "x.py"\n'
                    "old = 'if a:'\nnew = 'if False:'\n\n[[mutant]]\nname = \"b\"\nfile = \"x.py\"\n"
                    "old = 'r\"\\w+\"'\nnew = ''\nexpect = \"green\"\n", encoding="utf-8")
    mutants, select, timeout = rg.read_list(good)
    assert (select, timeout) == (["tests/test_x.py"], 30)
    own = tmp_path / "own.toml"                               # no list selection: every mutant brings its own
    own.write_text('[[mutant]]\nname = "a"\nfile = "x.py"\nold = "p"\nnew = "q"\nselect = ["t.py::test_a"]\n',
                   encoding="utf-8")
    assert rg.read_list(own)[0] == [rg.Mutant("a", "x.py", "p", "q", "red", ("t.py::test_a",))]
    assert mutants == [rg.Mutant("a", "x.py", "if a:", "if False:"), rg.Mutant("b", "x.py", 'r"\\w+"', "", "green")]
    head = 'select = ["t"]\n'
    one = '[[mutant]]\nname = "a"\nfile = "x.py"\nold = "p"\nnew = "q"\n'
    for text, why in [(one, "select"), (head, "no \\[\\[mutant\\]\\]"), (head + one + one, "two mutants are named"),
                      (head + one.replace('new = "q"', 'new = "p"'), "changes nothing"),
                      (head + one + 'expect = "blue"\n', "expect is"), (head + "timeout = 0\n" + one, "timeout"),
                      (head + one.replace('file = "x.py"\n', ""), "lacks file")]:
        bad = tmp_path / "bad.toml"
        bad.write_text(text, encoding="utf-8")
        with pytest.raises(rg.AuditError, match=why):
            rg.read_list(bad)


def test_the_command_reports_and_exits_by_outcome(project, tmp_path, capsys):
    root, dest = project
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    before = hashes(root)
    lst = tmp_path / "thing.toml"
    lst.write_text('select = ["test_thing.py"]\n\n[[mutant]]\nname = "no floor"\nfile = "thing.py"\n'
                   "old = '    if x < 0:'\nnew = '    if False:'\n\n[[mutant]]\nname = \"label wording\"\n"
                   "file = \"thing.py\"\nold = '\"n=\"'\nnew = '\"N=\"'\n", encoding="utf-8")
    report = tmp_path / "out.json"
    assert rg.main([str(lst), "--root", str(root), "--json", str(report)]) == 1       # one mutant survived
    out = capsys.readouterr().out
    assert "no floor: RED" in out and "label wording: GREEN (survived)  <-- expected RED" in out
    assert "2 mutant(s): 1 red, 1 green, 0 hung; 1 not as expected" in out
    assert '"as_expected": false' in report.read_text(encoding="utf-8")
    assert rg.main([str(lst), "--root", str(root), "--only", "no floor"]) == 0
    assert rg.main([str(lst), "--root", str(root), "--only", "nobody"]) == 2
    assert "no mutant named" in capsys.readouterr().err
    assert hashes(root) == before
    assert not any(p.name.startswith("redgreen-") and (p / rg.MARKER).is_file()
                   and (p / rg.MARKER).read_text(encoding="utf-8") == str(root.resolve())
                   for p in Path(rg.tempfile.gettempdir()).iterdir())                 # its copies were removed
