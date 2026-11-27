"""Run patches: a separate program run over the save, as it is.

The engine writes the current save with ``savefile.write_save`` (the same bytes ``migrate -o`` writes) to a temporary
``@@input@@``, runs the patch's ``command`` as its own process from the caller's working directory, reads
``@@output@@`` back with ``read_save``, and puts its gamestate in place. A non-zero exit, no output file, or a
command still running after ``run.timeout`` seconds (default 600, then it is stopped) fails closed: nothing of that
patch is applied, and the result carries the exit code and the last lines of stderr. The program's output goes to
files in the temporary folder, not into memory.

Variables in ``command`` (``@@name@@``): the ``RuleContext`` fields, ``python`` (the running interpreter),
``input``, ``output``, and the caller's own (``--var name=value``, ``--vars file.toml``). An element that is exactly
``"@@name@@"`` for a list variable becomes one argument per item. ``needs`` names variables the caller must give.

``tool = "<name>"`` with ``args = [...]`` stands for ``command = ["@@python@@", "<scripts folder>/<name>.py",
*args]``: the script in the tools add-on's scripts folder (``tool_script``), run by the same interpreter. It needs
no dazzlecmd-lib. A script that acts on the game (its source has the line ``# ck3update-tools: acts-on-game``, as
``tools run`` reads it) runs only when the patch says ``acts_on_game = true`` in ``[run]``; otherwise the patch is
refused before anything is written.
"""

from __future__ import annotations

import dataclasses
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .. import savefile as sf
from .model import RUN_TIMEOUT, TEMPLATE, Patch, PatchError

STDERR_LINES = 20


def context_values(ctx) -> dict:
    """The ``RuleContext`` fields as template values (``state`` excepted)."""
    return {f.name: getattr(ctx, f.name) for f in dataclasses.fields(ctx) if f.name != "state"}


def expand(command, values: dict, where: str) -> list[str]:
    """``command`` with every ``@@name@@`` filled; a whole-element list variable becomes several arguments."""
    out: list[str] = []
    for part in command:
        whole = TEMPLATE.fullmatch(part)
        if whole and isinstance(values.get(whole.group(1)), (list, tuple)):
            out += [str(x) for x in values[whole.group(1)]]
            continue

        def sub(m):
            name = m.group(1)
            if name not in values or values[name] is None:
                raise PatchError(f"{where}: run.command uses @@{name}@@, which has no value (give it with "
                                 f"--var {name}=...)")
            v = values[name]
            if isinstance(v, (list, tuple)):
                raise PatchError(f"{where}: @@{name}@@ is a list; write it as a whole element, \"@@{name}@@\"")
            return str(v)
        out.append(TEMPLATE.sub(sub, part))
    return out


def patch_vars(patch_id: str, user_vars: dict) -> dict:
    """The variables one patch sees: the bare ones (``--var name=value``), then its own qualified ones
    (``--var <patch id>.<name>=value``), which win; another patch's qualified ones are left out."""
    bare = {k: v for k, v in user_vars.items() if "." not in k}
    own = {k.split(".", 1)[1]: v for k, v in user_vars.items() if "." in k and k.split(".", 1)[0] == patch_id}
    return {**bare, **own}


def _run(cmd, stdout, stderr, timeout) -> int:
    """Run ``cmd`` and return its exit code; on timeout stop the whole process tree, wait for it, and raise
    ``subprocess.TimeoutExpired``.

    ``subprocess.run`` kills only the process it started. In a Windows venv that is the launcher
    (``Scripts\\python.exe``); the real interpreter runs as its child, outlives it for a moment and still holds the
    output files, so removing the temporary folder failed with WinError 32 (E49, the tools worker, 2026-11-27: 10 of
    30 runs in a 3.12 venv, 0 of 20 outside one). ``taskkill /T`` ends the tree; elsewhere the process is killed as
    before."""
    p = subprocess.Popen(cmd, stdout=stdout, stderr=stderr)
    try:
        return p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        p.kill()
        p.wait()
        raise


def run_patch(save, patch: Patch, ctx, rule, user_vars: dict):
    """Apply a run patch to ``save`` (a ``CK3Save``); returns the rule result."""
    values = {**context_values(ctx), **patch_vars(patch.id, user_vars), "python": sys.executable}
    missing = [n for n in patch.run["needs"] if values.get(n) in (None, "")]
    if missing:
        raise PatchError(f"{patch.source}: run.needs {', '.join(missing)}, which the caller did not give "
                         f"(--var {missing[0]}=... or --vars <file.toml>)")
    script = tool_script(patch, values) if patch.run.get("tool") else None    # refused before anything is written
    with tempfile.TemporaryDirectory(prefix="ck3sm-run-") as tmp:
        inp, outp = Path(tmp) / "input.ck3", Path(tmp) / "output.ck3"
        sf.write_save(_detached(save), inp)
        values.update(input=str(inp), output=str(outp))
        if script is not None:
            from .. import tools               # the one command builder, shared with `tools run`
            cmd = tools.script_command(script, expand(patch.run["args"], values, patch.source))
        else:
            cmd = expand(patch.run["command"], values, patch.source)
        timeout = patch.run.get("timeout", RUN_TIMEOUT)
        out_log, err_log = Path(tmp) / "stdout.txt", Path(tmp) / "stderr.txt"
        # the program's output goes to files, never into memory: a chatty program cannot exhaust it
        with out_log.open("wb") as so, err_log.open("wb") as se:
            try:
                code = _run(cmd, so, se, timeout)
                why = f"exit code {code}" if code != 0 else None
            except subprocess.TimeoutExpired:
                code, why = None, f"it did not finish within {timeout:g} seconds (run.timeout) and was stopped"
        tail = _tail(err_log)
        if why is None and not outp.is_file():
            why = "no output file was written"
        if why is not None:
            return rule.result(extra={"failed": f"{patch.source}: the command failed ({why}); nothing applied",
                                      "exit_code": code, "stderr": tail})
        new = sf.read_save(outp)
    before = save.gamestate
    save.set_gamestate(new.gamestate)
    changed = new.gamestate != before
    return rule.result(matched=1, edited=int(changed), extra={"exit_code": 0, "stderr": tail})


def run_done_command(patch: Patch, save_file: Path, values: dict) -> tuple[str, str]:
    """(verdict, detail) from a run patch's ``done_command``: the program is given ``@@input@@``, a temporary copy
    of ``save_file`` (the save itself is never handed to it), and runs under the patch's timeout. Exit 0: "done";
    any other exit: "needed"; not finished in time, or not startable: "unknown". The caller decides whether the
    program may run at all (a trusted pack, or --allow-run)."""
    import shutil
    timeout = patch.run.get("timeout", RUN_TIMEOUT)
    with tempfile.TemporaryDirectory(prefix="ck3sm-done-") as tmp:
        copy = Path(tmp) / "input.ck3"
        shutil.copyfile(save_file, copy)
        cmd = expand(patch.run["done_command"], {**values, "python": sys.executable, "input": str(copy)},
                     patch.source)
        try:
            code = _run(cmd, subprocess.DEVNULL, subprocess.DEVNULL, timeout)
        except subprocess.TimeoutExpired:
            return "unknown", f"done_command did not finish within {timeout:g} seconds"
        except OSError as exc:
            return "unknown", f"done_command could not start ({exc})"
    return ("done", "done_command says it is done (exit 0)") if code == 0 else \
        ("needed", f"done_command says it is needed (exit {code})")


def _tail(path: Path, lines: int = STDERR_LINES, window: int = 64 * 1024) -> list[str]:
    """The last ``lines`` lines of a log file, reading only its last ``window`` bytes."""
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - window))
        data = f.read()
    text = data.decode("utf-8", "replace").splitlines()
    if size > window and text:
        text = text[1:]                 # the first line read is probably cut
    return text[-lines:]


def tool_script(patch: Patch, values: dict) -> Path:
    """``<scripts folder>/<tool>.py`` for a ``tool =`` run patch. The folder: the ``scripts_dir`` variable, else the
    tools add-on's lookup (``CK3SM_SCRIPTS_DIR``, else the source checkout's ``tests/one-offs``)."""
    from .. import tools
    name = patch.run["tool"]
    folder = tools.scripts_dir(str(values["scripts_dir"]) if values.get("scripts_dir") else None)
    if folder is None:
        raise PatchError(f"{patch.source}: run.tool {name!r} needs a scripts folder, and none is set: give "
                         "--var scripts_dir=<folder> or set CK3SM_SCRIPTS_DIR")
    script = folder / f"{name}.py"
    if not script.is_file():
        raise PatchError(f"{patch.source}: run.tool {name!r}: no script {script} (the scripts folder is {folder})")
    if tools.acts_on_game(script) and not patch.run.get("acts_on_game"):
        # the same gate as `tools run` (the director, 2026-11-24): a script that acts on the game says so in its own
        # source, and a patch may name it only by saying so too; refused before anything is written or started
        raise PatchError(f"{patch.source}: run.tool {name!r} acts on the game (its source says so: "
                         f"`# ck3update-tools: acts-on-game`); a patch may run it only with `acts_on_game = true` in "
                         f"its [run] table")
    return script.resolve()


def _detached(save):
    """A copy of ``save`` that is not tied to its input file, so writing it to a temporary path is never refused
    as writing over the input."""
    return dataclasses.replace(save, source=None, members=[dataclasses.replace(m) for m in save.members])
