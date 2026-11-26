"""The ``tools`` add-on: list and run the toolbox, and a folder of standalone scripts exactly as they are.

Two kinds of tool (djdarcy, 2026-11-24: "make the general ones available to users and the rest through perhaps a
--dev flag or something similar or an envirnoment variable available so ALL the tools are exposed"):

- **the toolbox**: every module of ``ck3_save_migrator.toolbox`` that defines ``main`` (read with ``ast``, so the
  list follows the package with no list kept by hand). These ship with the package, read saves and write nothing
  unless told where, and are what ``tools list`` shows by default. One runs as ``[python, -m, <module>] + args``.
- **the scripts**: each ``*.py`` file in the scripts folder (not recursive), named by its file's stem. ``tools
  list`` shows them only with ``--dev`` or ``CK3UPDATE_TOOLS_ALL=1``; ``tools run`` and ``tools path`` find one by
  name either way. A script runs as its own process, ``[python, <script>] + args`` (``script_command``): always a
  file, never with ``-m``, whatever else the folder holds (an ``__init__.py`` included). A run patch's ``tool =``
  builds its command with the same ``script_command``.

Either kind is described by the first line of its module docstring, read with ``ast`` (nothing is imported or run to
list it); runs from the caller's working directory, with the caller's input and output; and its exit code is the
command's. Nothing is copied, rewritten or written anywhere. A name both kinds have is the toolbox's.

The scripts folder: ``--scripts-dir``, else ``CK3SM_SCRIPTS_DIR``, else the ``tests/one-offs`` folder of the source
checkout the package is running from. The toolbox needs none.

Two things ``run`` does before it starts anything (2026-11-07: ``close_game.py --help`` took ``--help`` as its output
folder and posted a close message to a running game; most of the scripts read ``sys.argv`` by hand and know no
``--help``):

- ``-h`` or ``--help`` reaches a script that has an argument parser of its own, like any other argument: a tool's
  help is the tool's. For a script that reads its arguments by hand, it prints the script's docstring, read from
  the file, and starts nothing;
- a script that acts on the game (it drives the game's window, touches a running game's process, or writes the
  player's game folder) says so in its own source, on a line ``# ck3update-tools: acts-on-game``, and runs only when
  the caller says ``--acts-on-game``. The marker is in the script so it travels with it; a test keeps the
  repository's scripts marked.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path

DIST = "ck3-save-updater"      # the distribution (pip) name
ACTS_ON_GAME = re.compile(rb"^#[ \t]*ck3update-tools:[ \t]*acts-on-game\b", re.M)
ACTS_FLAG = "--acts-on-game"
HELP_FLAGS = ("-h", "--help")
TOOLBOX = "ck3_save_migrator.toolbox"
DEV_FLAG = "--dev"
ALL_ENV = "CK3UPDATE_TOOLS_ALL"     # set to 1 (true, yes): `tools list` shows the scripts too, as --dev does


class ToolsError(Exception):
    """A tools request that cannot be carried out (exit code 2)."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    path: Path
    acts_on_game: bool = False
    module: str = ""        # a toolbox tool's module (run with -m); "" for a script (run as a file)


def checkout_scripts_dir() -> Path | None:
    """``tests/one-offs`` of the source checkout this package runs from, when it does (an installed wheel has
    none)."""
    root = Path(__file__).resolve().parents[1]
    project = root / "pyproject.toml"
    folder = root / "tests" / "one-offs"
    if folder.is_dir() and project.is_file() and f'name = "{DIST}"' in project.read_text(encoding="utf-8"):
        return folder
    return None


def scripts_dir(explicit: str | None = None) -> Path | None:
    """The scripts folder: ``explicit``, else ``CK3SM_SCRIPTS_DIR``, else the source checkout's ``tests/one-offs``."""
    given = explicit or os.environ.get("CK3SM_SCRIPTS_DIR")
    if given:
        return Path(given)
    return checkout_scripts_dir()


def docstring(path: Path) -> str:
    """A script's module docstring, read without importing it; "" when it has none or cannot be parsed."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)     # a script's own escapes are its business
            doc = ast.get_docstring(ast.parse(path.read_bytes(), filename=str(path)))
    except (SyntaxError, ValueError, UnicodeDecodeError, OSError):
        return ""
    return doc.strip() if doc else ""


def description(path: Path) -> str:
    """The first line of a script's module docstring, read without importing it; "" when it has none."""
    doc = docstring(path)
    return doc.splitlines()[0].strip() if doc else ""


def acts_on_game(path: Path) -> bool:
    """Whether the script's own source carries the ``# ck3update-tools: acts-on-game`` line."""
    try:
        return bool(ACTS_ON_GAME.search(path.read_bytes()))
    except OSError:
        return False


_PARSERS = {"argparse", "optparse", "click", "typer"}


def parses_arguments(path: Path) -> bool:
    """Whether the script uses an argument parser of its own (it imports argparse, optparse, click or typer),
    read from its source. Such a script answers ``--help`` itself; one that reads ``sys.argv`` by hand does not
    know the option and would take it as an input."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(path.read_bytes(), filename=str(path))
    except (SyntaxError, ValueError, OSError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] in _PARSERS for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in _PARSERS:
            return True
    return False


def list_tools(folder: Path) -> list[Tool]:
    """One tool per ``*.py`` file directly in ``folder``, sorted by name."""
    if not folder.is_dir():
        raise ToolsError(f"the scripts folder does not exist: {folder}")
    return [Tool(p.stem, description(p), p.resolve(), acts_on_game(p))
            for p in sorted(folder.glob("*.py")) if p.is_file()]


def defines_main(path: Path) -> bool:
    """Whether the module's source defines a top-level ``main``, read without importing it."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(path.read_bytes(), filename=str(path))
    except (SyntaxError, ValueError, OSError):
        return False
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "main" for n in tree.body)


def toolbox_folder() -> Path:
    """The toolbox package's folder, found beside this module (nothing imported)."""
    return Path(__file__).resolve().parent / "toolbox"


def toolbox_tools(folder: Path | None = None) -> list[Tool]:
    """One tool per toolbox module that defines ``main``, sorted by name; helper modules (no ``main``) and
    ``__init__`` are not tools."""
    folder = folder or toolbox_folder()
    found = []
    for p in sorted(folder.glob("*.py")):
        if p.is_file() and not p.stem.startswith("_") and defines_main(p):
            text = description(p)
            text = text[len(p.stem) + 2:] if text.startswith(f"{p.stem}: ") else text   # "record: one record's ..."
            found.append(Tool(p.stem, text, p, False, f"{TOOLBOX}.{p.stem}"))
    return found


def dev_requested(flag: bool = False, env=None) -> bool:
    """``--dev`` given, or ``CK3UPDATE_TOOLS_ALL`` set to 1, true or yes."""
    value = (os.environ if env is None else env).get(ALL_ENV, "")
    return flag or value.strip().lower() in ("1", "true", "yes")


def help_text(tool: Tool) -> str:
    """What ``run <name> --help`` prints instead of starting the script: its docstring and where it is."""
    lines = [docstring(tool.path) or f"{tool.name} has no docstring.", "", f"script: {tool.path}"]
    if tool.acts_on_game:
        lines.append(f"It acts on the game: `tools run {ACTS_FLAG} {tool.name} ...` to run it.")
    else:
        lines.append("It reads its arguments by hand and has no --help of its own, so its docstring is shown.")
    lines.append("Nothing was run.")
    return "\n".join(lines)


def find(folder: Path | None, name: str) -> Tool:
    """The tool ``name``: the toolbox's when it has one by that name, else the scripts folder's (``folder`` may be
    None when there is none)."""
    for t in toolbox_tools():
        if t.name == name:
            return t
    if folder is None:
        raise ToolsError(f"no toolbox tool named {name!r}, and no scripts folder to look in (give --scripts-dir "
                         f"<folder> or set CK3SM_SCRIPTS_DIR; `tools list` shows the toolbox)")
    for t in list_tools(folder):
        if t.name == name:
            return t
    raise ToolsError(f"no tool named {name!r} in the toolbox or in {folder} (no {name}.py there; "
                     f"`tools list {DEV_FLAG}` shows them all)")


def script_command(script: Path, args) -> list[str]:
    """The command that runs one script: the running Python, the script's path, then ``args``. Always a file,
    never ``-m``."""
    return [sys.executable, str(script), *[str(a) for a in args]]


def tool_command(tool: Tool, args) -> list[str]:
    """The command that runs ``tool``: a toolbox module with ``-m``, a script as a file (``script_command``)."""
    if tool.module:
        return [sys.executable, "-m", tool.module, *[str(a) for a in args]]
    return script_command(tool.path, args)


def run_script(script: Path, args, *, cwd=None, **kw) -> int:
    """Run ``script`` with ``args`` as its own process (from ``cwd``, by default the caller's folder, with the
    caller's input and output unless ``kw`` says otherwise); its exit code."""
    return subprocess.run(script_command(script, args), cwd=cwd, **kw).returncode


def run_tool(tool: Tool, args, *, cwd=None, **kw) -> int:
    """Run ``tool`` with ``args`` as its own process, as ``run_script`` does; its exit code."""
    return subprocess.run(tool_command(tool, args), cwd=cwd, **kw).returncode


def run(folder: Path | None, name: str, args: list[str], *, allow_acts_on_game: bool = False, out=print) -> int:
    """Run tool ``name`` with ``args``; its exit code.

    ``-h`` or ``--help`` among ``args`` belongs to the tool when the tool can answer it: a script with an argument
    parser of its own gets it like any other argument. For a script that reads its arguments by hand, and for one
    that acts on the game and was not allowed to, nothing is started: the script's docstring goes to ``out`` and
    the code is 0. A script that acts on the game is refused (``ToolsError``) unless ``allow_acts_on_game``."""
    tool = find(folder, name)
    blocked = tool.acts_on_game and not allow_acts_on_game
    if any(a in HELP_FLAGS for a in args) and (blocked or not parses_arguments(tool.path)):
        out(help_text(tool))
        return 0
    if blocked:
        raise ToolsError(f"{name} acts on the game (its source says so), so it runs only when asked: "
                         f"tools run {ACTS_FLAG} {name} ...  (`tools run {name} --help` prints what it does)")
    return run_tool(tool, args)
