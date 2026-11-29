"""scripts/identity.py: the byte-identity check run after every unit (`update` on fixed saves, hashes against the
last accepted).

No test here starts the tool: an arm's process is a function the test gives (it writes the output file the way a
change in the package would change it), and the saves are small text files. The one real process is the
``import ck3_save_migrator`` probe, pointed at a package folder the test wrote.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("identity_script", ROOT / "scripts" / "identity.py")
identity = importlib.util.module_from_spec(spec)
sys.modules["identity_script"] = identity           # dataclasses look their module up by name
spec.loader.exec_module(identity)

GAMESTATE = "meta_data={\n\tv=1\n}\nliving={\n\t1={ %s }\n}\ndead={\n}\n"


class Tool:
    """Stands in for the tool's process: the output depends on the package's one "rule" file, as the real one does
    on the package's source."""

    note = "7 change hands"
    code = 0

    def __init__(self):
        self.calls = []

    def __call__(self, cmd, cwd, env, stdout, stderr):
        self.calls.append(cmd)
        rule = (Path(env["PYTHONPATH"]) / "ck3_save_migrator" / "rule.txt").read_text(encoding="utf-8")
        Path(cmd[cmd.index("-o") + 1]).write_text(GAMESTATE % rule, encoding="utf-8")
        stdout.write(f"  R1   one-rule: {rule}\n  R2   another: unchanged\n  land check: {self.note}\n"
                     f"wrote {cmd[cmd.index('-o') + 1]} in {len(self.calls)}.2s\n".encode())

        class Done:
            returncode = self.code
        return Done()


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A repository of one package file, an arms folder with two arms, and the tool's stand-in."""
    repo = tmp_path / "repo"
    (repo / "ck3_save_migrator").mkdir(parents=True)
    (repo / "ck3_save_migrator" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "ck3_save_migrator" / "rule.txt").write_text("alpha", encoding="utf-8")
    folder = tmp_path / "identity"
    folder.mkdir()
    for name in ("old.ck3", "new.ck3", "ref.ck3"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    (folder / "arms.toml").write_text(
        f'reference = "{(tmp_path / "ref.ck3").as_posix()}"\nargs = ["--auto", "all"]\n'
        f'[arm.route]\ninput = "{(tmp_path / "old.ck3").as_posix()}"\n'
        f'[arm.v17]\ninput = "{(tmp_path / "new.ck3").as_posix()}"\n', encoding="utf-8")
    monkeypatch.setattr(identity, "REPO", repo)
    monkeypatch.setattr(identity, "git", lambda *a: "" if a[0] == "status" else "abc12345")
    tool = Tool()

    def run(*args: str) -> int:
        # the records (arms.toml, known.json) in `folder`, the work (outputs, runs) in its own folder beside them
        return identity.main(["--records", str(folder), "--dir", str(folder / "work"), *args], spawn=tool,
                             read=lambda p: Path(p).read_bytes())
    return repo, folder, tool, run


def test_a_first_run_has_no_known_sha_and_accept_records_it_with_its_reason(box, capsys):
    repo, folder, tool, run = box
    assert run() == 1 and len(tool.calls) == 2
    assert capsys.readouterr().out.count("no known sha yet") == 2
    assert run("--accept", "the first pair") == 0
    known = json.loads((folder / "known.json").read_text(encoding="utf-8"))
    # the accepted results are kept with the records (in git), the large files with the work
    assert not (folder / "work" / "known.json").exists() and (folder / "work" / "runs.json").is_file()
    assert all(Path(v[-1]["log"]).is_relative_to(folder / "work") for v in known.values())
    assert [(k, v[-1]["why"], v[-1]["commit"]) for k, v in sorted(known.items())] == [
        ("route", "the first pair", "abc12345"), ("v17", "the first pair", "abc12345")]


def test_the_command_is_update_on_the_arms_input_with_its_reference_and_arguments(box, tmp_path):
    repo, folder, tool, run = box
    run("route")
    (cmd,) = tool.calls
    assert cmd[1:3] == ["-m", "ck3_save_migrator"]
    assert cmd[3:9] == ["update", str(tmp_path / "old.ck3"), "--reference", str(tmp_path / "ref.ck3"), "--auto", "all"]
    assert cmd[9] == "-o" and Path(cmd[10]).is_relative_to(folder)      # the output is under the folder, nowhere else


def test_an_unchanged_package_answers_from_the_record_and_starts_nothing(box, capsys):
    repo, folder, tool, run = box
    run("--accept", "first")
    capsys.readouterr()
    assert run() == 0 and len(tool.calls) == 2                           # the two runs of the accept, and no more
    out = capsys.readouterr().out
    assert out.count("remembered") == 2 and out.count("same as known (abc12345: first)") == 2
    assert run("--fresh") == 0 and len(tool.calls) == 4


def test_a_changed_package_runs_again_and_a_changed_output_is_reported_never_accepted(box, capsys):
    repo, folder, tool, run = box
    run("--accept", "first")
    before = (folder / "known.json").read_bytes()
    (repo / "ck3_save_migrator" / "rule.txt").write_text("beta", encoding="utf-8")
    capsys.readouterr()
    assert run() == 1 and len(tool.calls) == 4
    out = capsys.readouterr().out
    assert out.count("differs: now ") == 2 and "known " in out
    assert "-   R1   one-rule: alpha" in out and "+   R1   one-rule: beta" in out and "another" not in out
    assert "section living: differs" in out and "section dead" not in out and "section meta_data" not in out
    assert (folder / "known.json").read_bytes() == before               # reported, never repaired


def test_a_change_in_what_the_tool_prints_is_seen_when_the_save_is_the_same(box, capsys):
    """v0.6.101: the land check's line changed and both saves stayed byte-identical. Times and paths in the output
    differ from run to run and are not a change (the stand-in prints both)."""
    repo, folder, tool, run = box
    run("--accept", "first")
    assert run("--fresh") == 0                                           # another time, the same words: same
    tool.note = "9 change hands"
    capsys.readouterr()
    assert run("--fresh", "route") == 1
    out = capsys.readouterr().out
    assert "the save is the same as known, what the tool printed differs" in out
    assert "-   land check: 7 change hands" in out and "+   land check: 9 change hands" in out
    assert "section" not in out
    # a new error with a new exit code is a difference too, and the error is printed beside the hash every time
    run("--accept", "nine change hands")
    tool.note, tool.code = "9 change hands\nERROR  82 characters have no culture", 4
    capsys.readouterr()
    assert run("--fresh", "route") == 1
    out = capsys.readouterr().out
    assert "the tool's exit code differs: now 4, known 0" in out and "exit 4: ERROR  82 characters have no culture" in out


def test_another_tree_is_run_from_that_tree_and_cannot_be_accepted(box, tmp_path, capsys):
    repo, folder, tool, run = box
    run("--accept", "first")
    copy = tmp_path / "copy"
    (copy / "ck3_save_migrator").mkdir(parents=True)
    (copy / "ck3_save_migrator" / "__init__.py").write_text("", encoding="utf-8")
    (copy / "ck3_save_migrator" / "rule.txt").write_text("one byte flipped", encoding="utf-8")
    capsys.readouterr()
    assert run("route", "--tree", str(copy)) == 1
    assert "differs: now " in capsys.readouterr().out
    with pytest.raises(SystemExit):
        run("--tree", str(copy), "--accept", "no")


def test_a_run_is_refused_when_the_package_would_come_from_somewhere_else(box, monkeypatch, capsys):
    repo, folder, tool, run = box
    monkeypatch.setattr(identity, "imported_from", lambda root, env: str(ROOT / "ck3_save_migrator" / "__init__.py"))
    assert run() == 2 and tool.calls == []
    assert capsys.readouterr().out.count("REFUSED") == 2


def test_a_missing_input_is_named_and_nothing_starts(box, tmp_path, capsys):
    repo, folder, tool, run = box
    (tmp_path / "old.ck3").unlink()
    assert run("route") == 2 and tool.calls == []
    assert "missing input" in capsys.readouterr().out


def test_which_changes_need_the_pair(tmp_path):
    """The rule, on a package written here (the real tree changes under a test while other sessions work in it:
    this test failed once that way, 2026-11-25). A probe, a doc, a test and the version file cannot change what an
    update writes; a rule, a module the update imports, and a file the rule does not know can."""
    pkg = tmp_path / "ck3_save_migrator"
    files = {
        "__init__.py": "", "_version.py": "V = 1\n",
        "cli.py": "from . import transplant\nfrom .patches import run\n\ndef cmd_tools():\n    from . import tools\n",
        "transplant.py": "from .savefile import read_save\n", "savefile.py": "", "tools.py": "",
        "patches/__init__.py": "", "patches/run.py": "from .. import tools\n",
        "rules/to_1_21.py": "", "toolbox/__init__.py": "", "toolbox/record.py": "from .. import savefile\n",
        "nobody_imports_me.py": "", "also_unused/__init__.py": "",
    }
    for rel, text in files.items():
        (pkg / rel).parent.mkdir(parents=True, exist_ok=True)
        (pkg / rel).write_text(text, encoding="utf-8")
    reached = identity.imported_modules(tmp_path)
    assert reached == {"cli.py", "__init__.py", "transplant.py", "savefile.py", "tools.py", "patches/__init__.py",
                       "patches/run.py"}
    needed = lambda *changed: identity.needed_report(list(changed), tmp_path)[0]     # noqa: E731
    assert not needed("tests/one-offs/thinking/some_probe.py", "docs/tools.md", "CHANGELOG.md", "tests/test_land.py")
    assert not needed("ck3_save_migrator/_version.py")
    assert needed("ck3_save_migrator/rules/to_1_21.py")               # loaded by name at run time
    assert needed("ck3_save_migrator/transplant.py")                  # reached by the import walk from cli.py
    assert needed("ck3_save_migrator/nobody_imports_me.py") and needed("pyproject.toml")     # unknown: needed
    # believed unused, and the walk agrees: the toolbox. A module only a function-level import reaches, through
    # another module too (a run patch's `tool =`): tools.py is needed
    assert not needed("ck3_save_migrator/toolbox/record.py")
    assert needed("ck3_save_migrator/tools.py")
    # the remembered key follows the rule: the version file and the toolbox do not move it, a rule does
    before = identity.tree_sha(tmp_path)
    (pkg / "_version.py").write_text("V = 2\n", encoding="utf-8")
    (pkg / "toolbox" / "new_tool.py").write_text("x = 1\n", encoding="utf-8")
    assert identity.tree_sha(tmp_path) == before
    (pkg / "rules" / "to_1_21.py").write_text("x = 1\n", encoding="utf-8")
    assert identity.tree_sha(tmp_path) != before


def test_top_sections_splits_at_column_zero_keys_and_numbers_a_repeated_key():
    s = identity.top_sections(b"SAV01\nmeta={\n\ta=1\n}\nx=1\nx=2\n")
    assert list(s) == ["(head)", "meta", "x", "x#2"] and s["x#2"] == b"x=2\n" and s["meta"] == b"meta={\n\ta=1\n}\n"


def test_checks_run_on_the_outputs_just_built_and_their_diff_is_the_exit(box, tmp_path, capsys):
    repo, folder, tool, _ = box
    unit = tmp_path / "unit.toml"
    unit.write_text('[[check]]\nname = "the output exists"\nrun = ["{python}", "probe.py", "{route}"]\n'
                    'expect = ["alpha"]\n', encoding="utf-8")
    seen = []

    def check(argv, **kw):
        seen.append(argv)

        class Done:
            stdout, stderr, returncode = Path(argv[-1]).read_text(encoding="utf-8"), "", 0
        return Done()

    def go(*args):
        return identity.main(["--records", str(folder), "--dir", str(folder / "work"), "route", *args],
                             spawn=tool, read=lambda p: Path(p).read_bytes(), check_spawn=check)
    go("--accept", "x")                                     # a first run, accepted, so the arm is "same" below
    assert seen == []                                       # no checks without --checks
    assert go("--checks", str(unit)) == 0
    assert seen[-1][-1] == str(folder / "work" / "out" / "tree" / "route.ck3")   # the build this run made
    assert "PASS  the output exists" in capsys.readouterr().out
    unit.write_text(unit.read_text(encoding="utf-8").replace("alpha", "beta"), encoding="utf-8")
    assert go("--checks", str(unit)) == 1 and "DIFF  the output exists" in capsys.readouterr().out


def test_a_build_runs_without_lint_apart_from_the_pair_and_records_nothing(box, tmp_path, capsys):
    repo, folder, tool, run = box
    run("--accept", "the pair")
    runs_before = (folder / "work" / "runs.json").read_bytes()
    known_before = (folder / "known.json").read_bytes()
    unit = tmp_path / "unit.toml"
    unit.write_text('[[check]]\nname = "built"\nrun = ["{python}", "probe.py", "{route}"]\nexpect = ["alpha"]\n',
                    encoding="utf-8")
    seen = []

    def check(argv, **kw):
        seen.append(argv)

        class Done:
            stdout, stderr, returncode = Path(argv[-1]).read_text(encoding="utf-8"), "", 0
        return Done()

    code = identity.main(["--records", str(folder), "--dir", str(folder / "work"), "route", "--build", "--checks",
                          str(unit)], spawn=tool, read=lambda p: Path(p).read_bytes(), check_spawn=check)
    assert code == 0
    cmd = tool.calls[-1]
    assert cmd[-3] == "--no-lint" and Path(cmd[-1]) == folder / "work" / "out" / "tree-build" / "route.ck3"
    assert seen[-1][-1] == str(folder / "work" / "out" / "tree-build" / "route.ck3")    # checks read the build
    out = capsys.readouterr().out
    assert "PASS  built" in out and "same as known" not in out and "differs" not in out  # no verdict
    assert (folder / "work" / "runs.json").read_bytes() == runs_before                    # no record
    assert (folder / "known.json").read_bytes() == known_before
    assert (folder / "work" / "out" / "tree" / "route.ck3").is_file()                    # the pair's output untouched
    with pytest.raises(SystemExit, match="never the accepted pair"):
        run("--build", "--accept", "no")
