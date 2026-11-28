"""Red-green audit on a copy: break one behaviour at a time, expect the tests to go red, and never touch the real tree.

A test written after its code has never been seen to fail. This harness shows that it can: for each *mutant* (one
anchored piece of source text replaced by another) it runs a pytest selection and reports RED (the tests noticed) or
GREEN (the mutant survived, so the tests pin nothing there).

**Everything happens in a temporary copy of the repository.** The harness has no code path that writes inside the
real tree: every write goes through ``_inside``, which refuses a path that does not resolve under the copy. So a
killed run, a crashed run or a wrong anchor leaves the real source exactly as it was. (A mutant switches a guard off;
whatever that guard prevented can then happen. The tests a mutant runs must therefore be safe by their own stubs,
whatever the code under test does. The harness adds a time limit, and stops a hung run's whole process tree.)

The copy holds the files git tracks, and the untracked files git would add; so nothing ignored (data, build output)
is copied, and a linked file (a symlink, a junction, any reparse point) is skipped and counted, never followed.

A mutant list is a TOML file::

    select = ["tests/test_roads.py"]          # pytest arguments; "-q -x -p no:cacheprovider" is added
    timeout = 600                             # seconds per run (optional)

    [[mutant]]
    name = "route links kept"
    file = "ck3_save_migrator/roads.py"       # relative to the repository
    old = '''        body, n = _ROUTES.subn(b"", body)'''
    new = '''        n = 0'''
    expect = "red"                            # optional; "green" marks a mutant known to survive, with the reason
                                              # in its name
    select = ["tests/test_roads.py::test_x"]  # optional; this mutant's own selection in place of the list's
    also = [{old = "...", new = "..."}]       # optional; further pieces of the same mutant (file = the mutant's
                                              # unless given)

``old`` must occur exactly once in the file. Usage::

    python tests/harness/redgreen.py tests/harness/mutants/roads.toml [--only NAME] [--root DIR] [--json FILE]

Exit 0 when every mutant ended as expected, 1 when one did not, 2 when the audit could not be run (the selection is
not green on the unchanged copy, an anchor is missing, a target is outside the copy).

Standard library only, and nothing imported from the project it audits, so the file can be copied to another project
as it is.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

MARKER = ".redgreen-copy"          # written into every copy; only a folder holding it is ever removed
DEFAULT_TIMEOUT = 600
BASE_ARGS = ["-q", "-x", "-p", "no:cacheprovider"]      # -x: one failure is enough to call a mutant red


class AuditError(Exception):
    """The audit cannot be run as asked; nothing was mutated."""


@dataclasses.dataclass(frozen=True)
class Mutant:
    name: str
    file: str
    old: str
    new: str
    expect: str = "red"
    select: tuple[str, ...] | None = None      # this mutant's own pytest arguments, when not the list's
    also: tuple[tuple[str, str, str], ...] = ()    # further (file, old, new) pieces of the same mutant


@dataclasses.dataclass
class Verdict:
    name: str
    colour: str                    # "red", "green" or "hung"
    expect: str
    detail: str

    @property
    def as_expected(self) -> bool:
        return self.colour == self.expect or (self.expect == "red" and self.colour == "hung")


# --------------------------------------------------------------------------------------------------- the mutant list

def read_list(path: Path) -> tuple[list[Mutant], list[str], int]:
    """A mutant list file: its mutants, its pytest selection and its time limit."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))

    def selection(value) -> bool:
        return isinstance(value, list) and bool(value) and all(isinstance(s, str) for s in value)

    select = data.get("select", [])
    if select and not selection(select):
        raise AuditError(f"{path}: select = [...] must name what pytest runs")
    timeout = data.get("timeout", DEFAULT_TIMEOUT)
    if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
        raise AuditError(f"{path}: timeout must be a positive number of seconds")
    mutants, seen = [], set()
    for i, m in enumerate(data.get("mutant", []), 1):
        missing = [k for k in ("name", "file", "old", "new") if not isinstance(m.get(k), str)]
        if missing:
            raise AuditError(f"{path}: mutant {i} lacks {', '.join(missing)}")
        expect = m.get("expect", "red")
        if expect not in ("red", "green"):
            raise AuditError(f"{path}: mutant {m['name']!r}: expect is \"red\" or \"green\"")
        if m["name"] in seen:
            raise AuditError(f"{path}: two mutants are named {m['name']!r}")
        if m["old"] == m["new"]:
            raise AuditError(f"{path}: mutant {m['name']!r} changes nothing")
        own = m.get("select")
        if own is not None and not selection(own):
            raise AuditError(f"{path}: mutant {m['name']!r}: select = [...] must name what pytest runs")
        if own is None and not select:
            raise AuditError(f"{path}: select = [...] must name what pytest runs (for the list, or for mutant {m['name']!r})")
        also = []
        for piece in m.get("also", []):
            if not isinstance(piece, dict) or not all(isinstance(piece.get(k), str) for k in ("old", "new")):
                raise AuditError(f"{path}: mutant {m['name']!r}: each also = {{old, new[, file]}}")
            also.append((piece.get("file", m["file"]), piece["old"], piece["new"]))
        seen.add(m["name"])
        mutants.append(Mutant(m["name"], m["file"], m["old"], m["new"], expect, tuple(own) if own else None,
                              tuple(also)))
    if not mutants:
        raise AuditError(f"{path}: no [[mutant]]")
    return mutants, select, timeout


# -------------------------------------------------------------------------------------------------------- the copy

def linked(p: Path) -> bool:
    """A symlink, a junction or any other reparse point; and a path that cannot be read. Never followed."""
    try:
        st = os.lstat(p)
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def tracked_files(root: Path) -> list[str]:
    """The files git tracks under ``root`` and the untracked ones it would add, as relative paths."""
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                           capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        raise AuditError(f"cannot list the files of {root} with git: {e}") from None
    return [f for f in r.stdout.decode("utf-8", "surrogateescape").split("\0") if f]


def make_copy(root: Path, dest: Path, files: list[str] | None = None) -> tuple[Path, int]:
    """Copy ``files`` (default: what git knows) from ``root`` into a new folder under ``dest``. Returns the copy and
    how many linked or vanished paths were left out. A path with a linked folder anywhere above it is left out too."""
    root = Path(root).resolve()
    copy = Path(tempfile.mkdtemp(prefix="redgreen-", dir=dest))
    (copy / MARKER).write_text(str(root), encoding="utf-8")
    skipped = 0
    linked_dirs: dict[Path, bool] = {}
    for rel in files if files is not None else tracked_files(root):
        src = root / rel
        above, bad = src.parent, False
        while above != root and root in above.parents:
            if above not in linked_dirs:
                linked_dirs[above] = linked(above)
            if linked_dirs[above]:
                bad = True
                break
            above = above.parent
        if bad or linked(src) or not src.is_file():
            skipped += 1
            continue
        out = _inside(copy, copy / rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, out)
    return copy, skipped


def _inside(copy: Path, path: Path) -> Path:
    """``path``, resolved, if it lies under the copy; refused otherwise. Every write the harness makes passes here."""
    copy_r, path_r = Path(copy).resolve(), Path(path).resolve()
    if path_r != copy_r and copy_r not in path_r.parents:
        raise AuditError(f"refused: {path} is outside the copy {copy}")
    if not (copy_r / MARKER).is_file():
        raise AuditError(f"refused: {copy} is not a copy this harness made")
    return path_r


def remove_copy(copy: Path) -> None:
    """Remove a copy this harness made; anything else is refused."""
    copy = Path(copy).resolve()
    if not (copy / MARKER).is_file() or linked(copy):
        raise AuditError(f"refused: {copy} is not a copy this harness made")
    shutil.rmtree(copy, ignore_errors=True)


# --------------------------------------------------------------------------------------------------------- running

def _stop_tree(proc: subprocess.Popen) -> None:
    """Stop a run and everything it started (a venv's python.exe is a launcher with the real interpreter under it)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass
    proc.wait()


def run_pytest(copy: Path, select: list[str], timeout: int) -> tuple[int | None, str]:
    """Run the selection inside the copy. Returns pytest's exit code (None when it ran past the limit) and its last
    printed line."""
    env = dict(os.environ, PYTHONPATH=str(copy), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.Popen([sys.executable, "-m", "pytest", *BASE_ARGS, *select], cwd=copy, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                            start_new_session=(os.name != "nt"))
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _stop_tree(proc)
        return None, f"no result within {timeout} s; stopped"
    lines = [ln for ln in out.splitlines() if ln.strip()]
    return proc.returncode, (lines[-1] if lines else "(no output)")


def imported_from(copy: Path, package: str) -> Path | None:
    """Where ``package`` is imported from inside the copy (None if it cannot be imported)."""
    env = dict(os.environ, PYTHONPATH=str(copy), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", f"import {package}, sys; sys.stdout.write({package}.__file__)"],
                       cwd=copy, env=env, capture_output=True, text=True)
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 and r.stdout.strip() else None


def check_imports(copy: Path, mutants: list[Mutant]) -> None:
    """A mutant in a package proves nothing if the tests import that package from somewhere else (an editable
    install of the real tree): refuse unless each mutated package is imported from the copy."""
    copy_r = Path(copy).resolve()
    for package in sorted({Path(m.file).parts[0] for m in mutants if (copy / Path(m.file).parts[0] / "__init__.py").is_file()}):
        where = imported_from(copy, package)
        if where is None or copy_r not in where.parents:
            raise AuditError(f"inside the copy, {package} is imported from {where}, not from the copy; "
                             "the mutants would not be what the tests run")


def _fit_newlines(piece: str, text: str) -> str:
    """A list is written with plain newlines; a file checked out with CRLF line ends is matched in its own form."""
    if "\r\n" in text and "\r\n" not in piece:
        return piece.replace("\n", "\r\n")
    return piece


def audit(copy: Path, mutants: list[Mutant], select: list[str], timeout: int = DEFAULT_TIMEOUT,
          runner=run_pytest, say=print) -> list[Verdict]:
    """Apply each mutant in the copy, run the selection, restore the file in the copy. The copy must first pass
    unchanged, every anchor must occur exactly once, and every target must lie in the copy: all checked before the
    first mutant is applied."""
    plan = []
    for m in mutants:
        before: dict[Path, str] = {}                # each file this mutant touches: as it is, and mutated
        after: dict[Path, str] = {}
        for file, old, new in ((m.file, m.old, m.new), *m.also):
            target = _inside(copy, Path(copy) / file)
            if not target.is_file():
                raise AuditError(f"{m.name}: {file} is not in the copy")
            if target not in before:
                before[target] = after[target] = target.read_bytes().decode("utf-8")
            text = after[target]
            old, new = _fit_newlines(old, text), _fit_newlines(new, text)
            if text.count(old) != 1:
                raise AuditError(f"{m.name}: the anchor occurs {text.count(old)} times in {file}, not once")
            after[target] = text.replace(old, new)
        plan.append((m, before, after))
    for chosen in dict.fromkeys(tuple(m.select or select) for m in mutants):      # each selection once, in order
        code, tail = runner(copy, list(chosen), timeout)
        if code != 0:
            raise AuditError(f"the selection is not green on the unchanged copy (exit {code}): "
                             f"{' '.join(chosen)}: {tail}")
        say(f"unchanged: GREEN -- {tail}")
    verdicts = []
    for m, before, after in plan:
        try:
            for target, mutated in after.items():
                _inside(copy, target).write_bytes(mutated.encode("utf-8"))
            code, tail = runner(copy, list(m.select or select), timeout)
        finally:
            for target, text in before.items():
                _inside(copy, target).write_bytes(text.encode("utf-8"))
        if code is None:
            colour = "hung"
        elif code in (1, 2):
            colour = "red"
        elif code == 0:
            colour = "green"
        else:
            raise AuditError(f"{m.name}: pytest could not run the selection (exit {code}): {tail}")
        v = Verdict(m.name, colour, m.expect, tail)
        verdicts.append(v)
        label = {"red": "RED", "green": "GREEN (survived)", "hung": "HUNG (stopped)"}[colour]
        say(f"{m.name}: {label}{'' if v.as_expected else '  <-- expected ' + m.expect.upper()} -- {tail}")
    return verdicts


def run_list(list_file: Path, root: Path, only: list[str] | None = None, keep: bool = False, say=print) -> list[Verdict]:
    """Read a mutant list, make the copy, audit, remove the copy."""
    mutants, select, timeout = read_list(list_file)
    if only:
        unknown = [n for n in only if n not in {m.name for m in mutants}]
        if unknown:
            raise AuditError(f"no mutant named {', '.join(map(repr, unknown))} in {list_file}")
        mutants = [m for m in mutants if m.name in only]
    copy, skipped = make_copy(root, Path(tempfile.gettempdir()))
    try:
        say(f"copy: {copy}" + (f" ({skipped} linked or missing path(s) left out)" if skipped else ""))
        check_imports(copy, mutants)
        return audit(copy, mutants, select, timeout, say=say)
    finally:
        if keep:
            say(f"kept: {copy}")
        else:
            remove_copy(copy)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Red-green audit on a copy of the repository; the real tree is never written.")
    ap.add_argument("list", type=Path, help="a mutant list (TOML)")
    ap.add_argument("--root", type=Path, default=None, help="the repository (default: the one this file is in)")
    ap.add_argument("--only", action="append", metavar="NAME", help="run only this mutant (repeatable)")
    ap.add_argument("--keep", action="store_true", help="keep the copy afterwards, and print where it is")
    ap.add_argument("--json", type=Path, metavar="FILE", help="also write the verdicts as JSON")
    a = ap.parse_args(argv)
    root = a.root or Path(__file__).resolve().parents[2]
    try:
        verdicts = run_list(a.list, root, a.only, a.keep)
    except AuditError as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 2
    if a.json:
        a.json.write_text(json.dumps([dataclasses.asdict(v) | {"as_expected": v.as_expected} for v in verdicts],
                                     indent=2), encoding="utf-8")
    wrong = [v for v in verdicts if not v.as_expected]
    print(f"{len(verdicts)} mutant(s): {sum(v.colour == 'red' for v in verdicts)} red, "
          f"{sum(v.colour == 'green' for v in verdicts)} green, {sum(v.colour == 'hung' for v in verdicts)} hung; "
          f"{'all as expected' if not wrong else str(len(wrong)) + ' not as expected'}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
