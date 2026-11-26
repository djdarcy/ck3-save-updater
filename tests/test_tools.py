"""The ``tools`` add-on: ``ck3update tools list | run <name> [args...] | path <name>``, and the one runner it shares
with a run patch's ``tool =``.

A tool runs as ``[python, <script>] + args`` (``tools.script_command``), as a file, never with ``-m``, from the
caller's folder, with its exit code; nothing is written anywhere, and dazzlecmd-lib is not involved. Every script a
test runs is one it wrote into its own temporary folder: nothing runs from the repository's tests/one-offs (the last
test only lists them, which reads their docstrings with ``ast``).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from ck3_save_migrator import savefile as sf
from ck3_save_migrator import tools
from tests.test_patches_run import a_save, run_rule
from tests.test_patches_run_tool import TOOL, tool_pack

ROOT = Path(__file__).resolve().parents[1]

ECHO = '"""Print the arguments given.\n\nThe second line is not the description."""\nimport sys\n' \
       "print(sys.argv[1:])\nsys.stdout.flush()\nsys.exit(3)\n"
WHERE = "import os\nprint(os.getcwd())\nprint(__name__)\n"

# a meta-path finder that makes every import of dazzlecmd_lib fail, put in place before the command runs
NO_LIB = """
import sys
class NoLib:
    def find_spec(self, name, path=None, target=None):
        if name == "dazzlecmd_lib" or name.startswith("dazzlecmd_lib."):
            raise ImportError("dazzlecmd_lib is made unimportable for this test")
        return None
sys.meta_path.insert(0, NoLib())
from ck3_save_migrator import cli
code = cli.main(sys.argv[1:])
assert "dazzlecmd_lib" not in sys.modules
sys.exit(code)
"""


def cli(*args: str, cwd: Path = ROOT, env: dict | None = None, no_lib: bool = False) -> subprocess.CompletedProcess:
    full = {k: v for k, v in os.environ.items() if k != "CK3SM_SCRIPTS_DIR"}
    # the project folder on the path, so the command runs from any folder without the package being installed
    full["PYTHONPATH"] = os.pathsep.join(p for p in (str(ROOT), os.environ.get("PYTHONPATH", "")) if p)
    full.update(env or {})
    head = ["-c", NO_LIB] if no_lib else ["-m", "ck3_save_migrator"]
    return subprocess.run([sys.executable, *head, *args], cwd=cwd, capture_output=True, env=full)


@pytest.fixture
def scripts(tmp_path) -> Path:
    d = tmp_path / "scripts"
    d.mkdir()
    (d / "echo_args.py").write_text(ECHO, encoding="utf-8")
    (d / "no_doc.py").write_text("print('hello')\n", encoding="utf-8")
    (d / "where.py").write_text(WHERE, encoding="utf-8")
    (d / "notes.txt").write_text("not a tool\n", encoding="utf-8")
    (d / "sub").mkdir()
    (d / "sub" / "nested.py").write_text('"""Not a tool: in a subfolder."""\n', encoding="utf-8")
    return d


def snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in sorted(folder.rglob("*"))}


def run_tools(scripts: Path, *rest: str, **kw):
    return cli("tools", "--scripts-dir", str(scripts), *rest, **kw)


def sections(stdout: bytes) -> dict[str, list[str]]:
    """`tools list --dev` output as {"toolbox": [row, ...], "scripts": [row, ...]}, rows without their indent."""
    out: dict[str, list[str]] = {}
    current = None
    for line in stdout.decode().splitlines():
        if not line.startswith("  "):
            current = line.split(" ", 1)[0]
            out[current] = []
        else:
            out[current].append(line[2:])
    return out


TOOLBOX_NAMES = [t.name for t in tools.toolbox_tools()]


# --------------------------------------------------------------------------- list and path
def test_list_shows_each_script_with_the_first_docstring_line(scripts):
    r = run_tools(scripts, "list", "--dev")
    assert r.returncode == 0, r.stderr
    rows = [line.split(None, 1) for line in sections(r.stdout)["scripts"]]
    assert rows == [["echo_args", "Print the arguments given."], ["no_doc"], ["where"]]


def test_list_never_runs_or_imports_a_script(tmp_path):
    d = tmp_path / "scripts"
    d.mkdir()
    marker = tmp_path / "ran"
    (d / "loud.py").write_text(f'"""Loud."""\nopen({str(marker)!r}, "w").write("x")\nraise SystemExit(9)\n',
                               encoding="utf-8")
    r = run_tools(d, "list", "--dev")
    assert r.returncode == 0 and sections(r.stdout)["scripts"][0].split() == ["loud", "Loud."]
    assert not marker.exists()


# --------------------------------------------------------------------------- the toolbox by default, the scripts with --dev
def test_list_shows_the_toolbox_by_default_and_counts_the_scripts_it_hides(scripts):
    """djdarcy, 2026-11-24: the general tools for players by default, every script behind --dev or an environment
    variable. The toolbox is every module of the package's toolbox with a main(); helper modules are not tools."""
    r = run_tools(scripts, "list")
    assert r.returncode == 0, r.stderr
    names = [line.split(None, 1)[0] for line in r.stdout.decode().splitlines()]
    assert names == TOOLBOX_NAMES
    assert {"record", "holders"} <= set(names) and not {"holdings", "saves", "__init__"} & set(names)
    assert not r.stdout.decode().startswith(("record:", "holders:"))             # no name repeated in the text
    assert "3 scripts" in r.stderr.decode() and "--dev" in r.stderr.decode()


@pytest.mark.parametrize("how", [("list", "--dev"), ("list",)])
def test_dev_and_the_environment_switch_list_the_scripts_too(scripts, how):
    env = {} if "--dev" in how else {"CK3UPDATE_TOOLS_ALL": "1"}
    got = sections(run_tools(scripts, *how, env=env).stdout)
    assert [r.split()[0] for r in got["toolbox"]] == TOOLBOX_NAMES
    assert [r.split()[0] for r in got["scripts"]] == ["echo_args", "no_doc", "where"]


@pytest.mark.parametrize("value", ["0", "", "no"])
def test_the_environment_switch_off_lists_the_toolbox_only(scripts, value):
    r = run_tools(scripts, "list", env={"CK3UPDATE_TOOLS_ALL": value})
    assert [line.split()[0] for line in r.stdout.decode().splitlines()] == TOOLBOX_NAMES


def test_a_toolbox_tool_runs_as_its_module_and_its_help_is_its_own(scripts, monkeypatch, capsys):
    started = []

    class Done:
        returncode = 4
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: started.append(cmd) or Done())
    assert main("tools", "--scripts-dir", str(scripts), "run", "record", "--help") == 4
    assert started == [[sys.executable, "-m", "ck3_save_migrator.toolbox.record", "--help"]]
    assert main("tools", "path", "record") == 0
    assert Path(capsys.readouterr().out.strip()) == tools.toolbox_folder() / "record.py"


def test_a_name_both_kinds_have_is_the_toolboxs_and_list_says_so(scripts, monkeypatch):
    (scripts / "record.py").write_text('"""A script named like a toolbox tool."""\n', encoding="utf-8")
    rows = sections(run_tools(scripts, "list", "--dev").stdout)["scripts"]
    assert any(r.startswith("record") and "toolbox tool has this name" in r for r in rows)
    started = []

    class Done:
        returncode = 0
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: started.append(cmd) or Done())
    assert main("tools", "--scripts-dir", str(scripts), "run", "record") == 0
    assert started[0][1:3] == ["-m", "ck3_save_migrator.toolbox.record"]


def test_path_prints_the_script_path(scripts):
    r = run_tools(scripts, "path", "echo_args")
    assert r.returncode == 0 and Path(r.stdout.decode().strip()) == (scripts / "echo_args.py").resolve()


@pytest.mark.parametrize("verb", ["run", "path"])
def test_an_unknown_tool_exits_2_naming_it(scripts, verb):
    r = run_tools(scripts, verb, "nope")
    assert r.returncode == 2 and "'nope'" in r.stderr.decode()


def test_the_scripts_folder_comes_from_the_environment(scripts):
    r = cli("tools", "list", "--dev", env={"CK3SM_SCRIPTS_DIR": str(scripts)})
    assert r.returncode == 0 and sections(r.stdout)["scripts"][0].split()[0] == "echo_args"


def test_a_missing_scripts_folder_is_named(tmp_path):
    r = run_tools(tmp_path / "absent", "list", "--dev")
    assert r.returncode == 2 and "absent" in r.stderr.decode()


def test_with_no_scripts_folder_the_toolbox_still_lists_and_dev_says_why_not_more():
    """An installed package has no tests/one-offs: the toolbox lists and runs; --dev names what is missing."""
    env = {k: v for k, v in os.environ.items() if k not in ("CK3SM_SCRIPTS_DIR", "CK3UPDATE_TOOLS_ALL")}
    got = {}
    for argv in (["tools", "list"], ["tools", "list", "--dev"], ["tools", "path", "nope"]):
        probe = ("import sys; from ck3_save_migrator import cli, tools; tools.checkout_scripts_dir = lambda: None; "
                 f"sys.exit(cli.main({argv!r}))")
        r = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, capture_output=True, text=True, env=env)
        got[argv[-1]] = r
    assert got["list"].returncode == 0 and got["list"].stdout.split()[0] == TOOLBOX_NAMES[0]
    assert got["list"].stderr == ""                                         # nothing hidden, nothing to say
    assert got["--dev"].returncode == 2 and "no scripts folder" in got["--dev"].stderr
    assert "--scripts-dir" in got["--dev"].stderr
    assert got["nope"].returncode == 2 and "no scripts folder" in got["nope"].stderr


# --------------------------------------------------------------------------- run
def test_run_is_the_script_run_directly(scripts, tmp_path):
    # every argument but -h / --help reaches the script unchanged, options included (those two print the script's
    # docstring and start nothing since 2026-11-24: the tests at the end of this file)
    args = ["a", "b c", "--flag=1", "-v", "-q", "--show", "x"]
    direct = subprocess.run([sys.executable, str(scripts / "echo_args.py"), *args], capture_output=True, cwd=tmp_path)
    via = run_tools(scripts, "run", "echo_args", *args, cwd=tmp_path)
    assert direct.returncode == 3
    assert (via.stdout, via.returncode) == (direct.stdout, direct.returncode)


def test_run_runs_from_the_callers_folder(scripts, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    out = run_tools(scripts, "run", "where", cwd=work).stdout.decode().splitlines()
    assert Path(out[0]).resolve() == work.resolve()


def test_a_script_in_a_folder_with_an_init_py_still_runs_as_a_file(scripts):
    (scripts / "__init__.py").write_text("raise SystemExit('imported as a package')\n", encoding="utf-8")
    r = run_tools(scripts, "run", "where")
    assert r.returncode == 0, r.stderr
    assert r.stdout.decode().splitlines()[-1] == "__main__"


def test_run_needs_no_dazzlecmd_lib_and_writes_nothing(scripts, tmp_path):
    work, home = tmp_path / "work", tmp_path / "home"
    work.mkdir()
    home.mkdir()
    # a home and cache of their own, so a write to the user's cache or config folders would show up here
    env = {"HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(home), "LOCALAPPDATA": str(home / "local"),
           "XDG_CONFIG_HOME": str(home / ".config"), "XDG_CACHE_HOME": str(home / ".cache")}
    before = snapshot(tmp_path)
    r = run_tools(scripts, "run", "echo_args", "x", cwd=work, env=env, no_lib=True)
    assert r.returncode == 3, r.stderr
    assert r.stdout.decode().strip() == "['x']"
    assert snapshot(tmp_path) == before                       # no cache folder, nothing beside the scripts


# --------------------------------------------------------------------------- one command builder
def test_tools_run_and_a_tool_run_patch_build_their_command_with_the_same_function(tmp_path, monkeypatch):
    calls = []
    real = tools.script_command

    def recording(script, args):
        calls.append(Path(script).name)
        return real(script, args)
    monkeypatch.setattr(tools, "script_command", recording)
    monkeypatch.chdir(tmp_path)
    pack = tool_pack(tmp_path, TOOL)                     # a tool = "edit_save" run patch
    save = sf.read_save(a_save(tmp_path))
    assert run_rule(pack, save, {"scripts_dir": str(tmp_path / "scripts")}).edited == 1
    (tmp_path / "scripts" / "quiet.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    assert tools.run(tmp_path / "scripts", "quiet", []) == 0
    assert calls == ["edit_save.py", "quiet.py"]


def test_the_command_is_python_then_the_script_then_the_arguments(tmp_path):
    (tmp_path / "__init__.py").write_text("", encoding="utf-8")
    assert tools.script_command(tmp_path / "x.py", ["a", 1]) == [sys.executable, str(tmp_path / "x.py"), "a", "1"]


# --------------------------------------------------------------------------- the repository's one-offs, listed only
def test_list_over_the_repository_one_offs_has_one_tool_per_py_file():
    r = cli("tools", "list", "--dev")
    assert r.returncode == 0, r.stderr
    names = [line.split(None, 1)[0] for line in sections(r.stdout)["scripts"]]
    assert names == sorted(p.stem for p in (ROOT / "tests" / "one-offs").glob("*.py"))


# --------------------------------------------------------------------------- a tool cannot act on the game by accident
# 2026-11-07: `close_game.py --help` took `--help` as its output folder and posted WM_CLOSE to a running game. The
# same was reachable as `ck3update tools run close_game -h`. Every test below runs in this process with the spawn
# replaced, so none of them is ABLE to start a script, whatever the code under test does: a test of "this is refused"
# must not be able to do the thing when the refusal fails.
ACTS = ('"""Close the running game.\n\nUsage: acts.py <out dir>"""\n# ck3update-tools: acts-on-game\n'
        "raise SystemExit('this script must never run in a test')\n")
ONE_OFFS = ROOT / "tests" / "one-offs"


class Spawned(AssertionError):
    """A test reached the point of starting a process."""


@pytest.fixture
def no_spawn(monkeypatch):
    """Any attempt to start a process raises, and is recorded."""
    calls = []

    def refuse(*a, **kw):
        calls.append(a[0] if a else kw.get("args"))
        raise Spawned(f"a process was about to start: {calls[-1]}")
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(os, "system", refuse)
    return calls


@pytest.fixture
def acting(scripts) -> Path:
    (scripts / "acts.py").write_text(ACTS, encoding="utf-8")
    return scripts


def main(*args: str) -> int:
    from ck3_save_migrator import cli as command
    return command.main(list(args))


@pytest.mark.parametrize("flag", ["-h", "--help"])
@pytest.mark.parametrize("name", ["acts", "echo_args"])
def test_help_on_any_tool_prints_its_docstring_and_starts_nothing(acting, no_spawn, capsys, name, flag):
    assert main("tools", "--scripts-dir", str(acting), "run", name, flag) == 0
    out = capsys.readouterr().out
    assert no_spawn == []
    assert ("Usage: acts.py <out dir>" if name == "acts" else "The second line is not the description.") in out


OWN_HELP = '"""A tool with a parser of its own."""\nimport argparse\nargparse.ArgumentParser().parse_args()\n'


def test_help_reaches_a_tool_that_parses_its_own_arguments(acting, monkeypatch, capsys):
    """A tool's help is the tool's (djdarcy, 2026-11-24): only a script that reads sys.argv by hand has --help
    answered for it. One that acts on the game still starts nothing, help included, until it is allowed to."""
    (acting / "own.py").write_text(OWN_HELP, encoding="utf-8")
    (acting / "own_acts.py").write_text(OWN_HELP + "# ck3update-tools: acts-on-game\n", encoding="utf-8")
    started = []

    class Done:
        returncode = 0
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: started.append(cmd[1:]) or Done())
    assert main("tools", "--scripts-dir", str(acting), "run", "own", "--help") == 0
    assert started == [[str((acting / "own.py").resolve()), "--help"]]
    assert main("tools", "--scripts-dir", str(acting), "run", "own_acts", "--help") == 0
    assert len(started) == 1 and "A tool with a parser of its own." in capsys.readouterr().out
    assert main("tools", "--scripts-dir", str(acting), "run", "--acts-on-game", "own_acts", "--help") == 0
    assert started[1] == [str((acting / "own_acts.py").resolve()), "--help"]


def test_help_anywhere_among_the_arguments_starts_nothing(acting, no_spawn):
    assert main("tools", "--scripts-dir", str(acting), "run", "echo_args", "some-folder", "--help") == 0
    assert no_spawn == []


def test_help_on_the_repositorys_close_game_starts_nothing(no_spawn, monkeypatch, capsys):
    """The incident itself, over the real folder: only the file's docstring is read."""
    monkeypatch.delenv("CK3SM_SCRIPTS_DIR", raising=False)
    assert main("tools", "--scripts-dir", str(ONE_OFFS), "run", "close_game", "-h") == 0
    assert no_spawn == [] and "WM_CLOSE" in capsys.readouterr().out


def test_a_tool_that_acts_on_the_game_is_refused_without_the_flag(acting, no_spawn, capsys):
    assert main("tools", "--scripts-dir", str(acting), "run", "acts", "out") == 2
    assert no_spawn == []
    assert "--acts-on-game" in capsys.readouterr().err


def test_with_the_flag_it_runs_as_any_tool_does(acting, monkeypatch):
    started = []

    class Done:
        returncode = 7
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: started.append(cmd) or Done())
    assert main("tools", "--scripts-dir", str(acting), "run", "--acts-on-game", "acts", "out") == 7
    assert started == [[sys.executable, str((acting / "acts.py").resolve()), "out"]]


def test_the_flag_is_not_needed_and_changes_nothing_for_other_tools(acting, monkeypatch):
    started = []

    class Done:
        returncode = 0
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: started.append(cmd) or Done())
    assert main("tools", "--scripts-dir", str(acting), "run", "echo_args", "a") == 0
    assert started == [[sys.executable, str((acting / "echo_args.py").resolve()), "a"]]


def test_list_marks_a_tool_that_acts_on_the_game(acting):
    lines = sections(run_tools(acting, "list", "--dev").stdout)["scripts"]
    assert [ln for ln in lines if ln.startswith("acts ")] == [
        "acts       [acts on the game: run needs --acts-on-game] Close the running game."]
    assert [ln for ln in lines if "acts on the game" in ln and not ln.startswith("acts ")] == []


# what a script does when it acts on the game, on a running game's process, or on the player's game folder
ACTING_CALLS = (r"PostMessageW?\(|SendInput|keybd_event|mouse_event|SetForegroundWindow|SuspendThread|"
                r"\bcdb\b.*-pv|Popen\(|pdx_settings\.txt|dlc_load\.json")
# a script that names one of those and does none of it says so: `# ck3update-tools: no-game-action (<why>)`
DECLARED_NOT = r"^#\s*ck3update-tools:\s*no-game-action\b"


def test_every_repository_one_off_that_acts_on_the_game_is_marked():
    """The marker travels with the script, so a new script that acts on the game and is not marked would be offered
    by ``tools run`` unguarded. Any one-off whose source names an acting call, or imports a marked sibling, carries
    the marker or says why it needs none."""
    import re
    marked = {p.stem for p in ONE_OFFS.glob("*.py") if tools.acts_on_game(p)}
    assert {"close_game", "game_ui", "launch_load_test", "console_cmd", "make_reference_save"} <= marked
    assert not {"section_head", "inspect_save", "diff_saves"} & marked           # the control: readers are not marked
    unmarked = []
    for p in sorted(ONE_OFFS.glob("*.py")):
        text = p.read_text(encoding="utf-8", errors="replace")
        siblings = set(re.findall(r"^\s*(?:import|from)\s+(\w+)", text, re.M)) & marked
        if ((re.search(ACTING_CALLS, text) or siblings) and p.stem not in marked
                and not re.search(DECLARED_NOT, text, re.M)):
            unmarked.append(p.name)
    assert unmarked == []
