"""scripts/checks.py: a unit's read-only checks run on the built outputs, each against its expected result.

No test here starts a process: a check's command is handed to a function the test gives, which answers with what the
command would print. The arms are a small arms.toml, read the way identity.py reads it.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("checks_script", ROOT / "scripts" / "checks.py")
checks = importlib.util.module_from_spec(spec)
sys.modules["checks_script"] = checks               # dataclasses look their module up by name
spec.loader.exec_module(checks)


class Commands:
    """Stands in for the checks' processes: each command's output is looked up by its first word after python."""

    def __init__(self, answers: dict[str, tuple[str, int]]):
        self.answers, self.calls = answers, []

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        out, code = next((v for k, v in self.answers.items() if k in " ".join(argv)), ("", 0))

        class Done:
            stdout, stderr, returncode = out, "", code
        return Done()


@pytest.fixture
def box(tmp_path):
    records, work = tmp_path / "records", tmp_path / "work"
    records.mkdir()
    (tmp_path / "old.ck3").write_text("x", encoding="utf-8")
    (tmp_path / "ref.ck3").write_text("x", encoding="utf-8")
    (records / "arms.toml").write_text(
        f'reference = "{(tmp_path / "ref.ck3").as_posix()}"\n'
        f'[arm.route]\ninput = "{(tmp_path / "old.ck3").as_posix()}"\n', encoding="utf-8")

    def run(text: str, *args: str, answers=None):
        f = tmp_path / "unit.toml"
        f.write_text(text, encoding="utf-8")
        cmds = Commands(answers or {})
        code = checks.main([str(f), "--records", str(records), "--dir", str(work), *args], spawn=cmds)
        return code, cmds
    return tmp_path, work, run


ARENAS = ('[[check]]\nname = "arenas"\nrun = "{python} -m ck3_save_migrator tools run arenas {route.input} {route} '
          '--old-version 1.8.1"\nexpect = ["432 arenas", "won 84"]\n')


def test_a_check_gets_the_arms_paths_and_passes_when_its_expected_text_appears(box, capsys):
    tmp, work, run = box
    code, cmds = run(ARENAS, answers={"arenas": ("432 arenas, 345 agree; won 84, refusal 1\n", 0)})
    assert code == 0
    (argv,) = cmds.calls
    assert argv[0] == sys.executable and argv[-4:] == [str(tmp / "old.ck3"), str(work / "out" / "tree" / "route.ck3"),
                                                        "--old-version", "1.8.1"]
    assert capsys.readouterr().out.splitlines() == ["PASS  arenas", "1 of 1 passed"]


def test_a_diff_names_what_was_missing_and_shows_the_output(box, capsys):
    tmp, work, run = box
    text = ARENAS + ('[[check]]\nname = "lint"\nrun = ["{python}", "-m", "ck3_save_migrator", "lint", "{route}"]\n'
                     'expect_re = ["0 error\\\\(s\\\\)"]\nexit = 0\n')
    code, _ = run(text, answers={"arenas": ("432 arenas; won 83\n", 0), "lint": ("lint: 18 error(s)\n", 4)})
    assert code == 1
    out = capsys.readouterr().out
    assert "DIFF  arenas\n      expected 'won 84'\n    | 432 arenas; won 83" in out
    assert "expected a match for /0 error\\(s\\)/" in out and "expected exit 0, got 4" in out
    assert out.rstrip().endswith("0 of 2 passed; 2 DIFF")


def test_names_from_the_file_and_the_command_line_and_the_build_tag(box, capsys):
    tmp, work, run = box
    text = ('[vars]\norig = "data/the original.ck3"\n[[check]]\nname = "x"\n'
            'run = "{python} probe.py {orig} {route} {who}"\nexpect = []\n')
    code, cmds = run(text, "--var", "who=me", "--tag", "4a7132d")
    assert code == 0
    assert cmds.calls[0][-3:] == [str(checks.REPO / "data/the original.ck3"),
                                  str(work / "out" / "4a7132d" / "route.ck3"), "me"]


def test_a_name_nobody_defined_or_a_bad_file_is_refused_before_anything_runs(box, capsys):
    tmp, work, run = box
    code, cmds = run('[[check]]\nname = "x"\nrun = "{python} probe.py {v18}"\n')
    assert code == 2 and cmds.calls == [] and "{v18} is not defined" in capsys.readouterr().err
    for bad in ('[[check]]\nname = "x"\n', '[[check]]\nname = "x"\nrun = "a"\nexpected = ["typo"]\n', 'x = 1\n'):
        code, cmds = run(bad)
        assert code == 2 and cmds.calls == []


def test_only_and_list(box, capsys):
    tmp, work, run = box
    text = ARENAS + '[[check]]\nname = "relations"\nrun = "{python} r.py {route}"\nexpect = ["31"]\n'
    code, cmds = run(text, "--only", "relat", answers={"r.py": ("31 dropped\n", 0)})
    assert code == 0 and len(cmds.calls) == 1 and "PASS  relations" in capsys.readouterr().out
    code, cmds = run(text, "--list")
    assert code == 0 and cmds.calls == [] and "arenas" in capsys.readouterr().out
