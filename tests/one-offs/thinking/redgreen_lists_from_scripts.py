"""Turn the red-green one-offs' mutant tables into mutant lists for tests/harness/redgreen.py.

Each red-green script holds its mutants as Python literals in one of a dozen shapes. This reads them AS DATA: the
script is parsed, and only its top-level constant assignments are evaluated (strings, lists, dicts, f-strings and
``Path(...)`` joins). No function of the script is called and the script is never run, so nothing is mutated.

For every mutant the anchor is counted in today's source. One that occurs exactly once goes into the list; any other
count goes into a ``[[stale]]`` table (the harness ignores it), with the count, so the list still runs.

PREDICTION (before the run): 24 scripts convert (r25_redgreen.py patches a module in memory and has no text mutants);
about 390 mutants; some anchors are stale, since the source moved on after each audit.

Usage: python -I tests/one-offs/thinking/redgreen_lists_from_scripts.py [--write]
Without --write it only prints the counts. With it, it writes tests/harness/mutants/<topic>.toml (never roads.toml,
which was written by hand as the first known answer).
"""
import ast
import json
import pathlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "tests" / "harness" / "mutants"
PKG = "ck3_save_migrator"

# what each script runs, where the script does not hold it in a constant this reader can use
SELECT = {
    "redgreen_dna_renames": ["tests/test_dna_renames.py"],
    "redgreen_docs_guard": ["tests/test_docs_guard.py"],
    "redgreen_eminent": ["tests/test_edit_eminent.py"],
    "redgreen_field_baseline": ["tests/test_field_baseline.py"],
    "redgreen_lint_fields": ["tests/test_lint_fields.py"],
    "redgreen_savefile": ["tests/test_savefile.py"],
}
FLAGS = {"-q", "-p", "no:cacheprovider", "no:asyncio", "-x", "-rf", "--no-header", "--tb=line"}
ALLOWED_CALLS = {"Path", "resolve"}


def constants(path: Path) -> dict:
    """The script's top-level constant assignments, evaluated; anything that calls more than Path() is left out."""
    tree = ast.parse(path.read_bytes())
    ns = {"Path": Path, "pathlib": pathlib, "__file__": str(path)}
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)):
            continue
        calls = [c for c in ast.walk(node.value) if isinstance(c, ast.Call)]
        names = {c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", "?") for c in calls}
        if names - ALLOWED_CALLS:
            continue
        try:
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
        except Exception as e:                                  # a constant built from one that was left out
            print(f"  ({path.name}: {node.targets[0].id} not read: {type(e).__name__})")
    return ns


def rel(f) -> str:
    """A mutant's file as a path relative to the repository."""
    p = Path(f)
    if p.is_absolute():
        return p.resolve().relative_to(ROOT).as_posix()
    if (ROOT / p).is_file():
        return p.as_posix()
    if (ROOT / PKG / p).is_file():
        return (Path(PKG) / p).as_posix()
    raise ValueError(f"cannot place {f}")


def plain(sel) -> list[str]:
    sel = sel.split() if isinstance(sel, str) else list(sel)
    return [s for s in sel if s not in FLAGS]


def one_file(ns: dict):
    if Path(ns["__file__"]).stem == "redgreen_savefile":         # its target is named inside its main()
        return "ck3_save_migrator/savefile.py"
    for k in ("SRC", "TARGET", "REFMOD"):
        if k in ns:
            return ns[k]
    raise ValueError("no single source constant")


def rows(stem: str, ns: dict) -> list[tuple]:
    """(name, file, old, new, select or None) for every mutant of one script."""
    out = []
    by_file = ns.get("TESTS") if isinstance(ns.get("TESTS"), dict) else None
    if stem in SELECT:
        default = SELECT[stem]
    elif stem == "redgreen_field_coverage":
        default = ["tests/test_savediff_keys.py", "-k", ns["SELECT"]]
    elif by_file is None and (ns.get("SEL") or ns.get("TESTS")):
        default = plain(ns.get("SEL") or ns.get("TESTS"))
    else:
        default = None
    if "SUITES" in ns:                                           # {suite: (module, test, [(name, old, new)])}
        for suite, (module, test, muts) in ns["SUITES"].items():
            out += [(f"{suite}: {n}", module, o, w, [test], []) for n, o, w in muts]
        return out, None
    if "SLICES" in ns:                                           # {slice: (tests, {name: (file, old, new)})}
        for sl, (tests, muts) in ns["SLICES"].items():
            out += [(f"{sl}: {n}", f, o, w, plain(tests), []) for n, (f, o, w) in muts.items()]
        return out, None
    table = ns.get("MUTANTS") or ns.get("MUTATIONS") or ns.get("REVERTS")
    if table is None:
        raise ValueError("no mutant table")
    items = list(table.items()) if isinstance(table, dict) else [(t[0], t[1:]) for t in table]
    for name, v in items:
        v = tuple(v) if isinstance(v, (list, tuple)) else (v,)
        more = []
        if v and all(isinstance(x, tuple) and len(x) == 2 for x in v) and isinstance(table.get(name) if isinstance(table, dict) else None, list):
            (o, w), f, sel = v[0], one_file(ns), None            # {name: [(old, new), ...]}: the rest are "also"
            more = list(v[1:])
        elif len(v) == 1 and isinstance(v[0], tuple):            # {name: [(old, new)]}
            (o, w), f, sel = v[0], one_file(ns), None
        elif len(v) == 2 and isinstance(v[1], list):             # {name: (file, [(old, new)])}
            f, ((o, w),), sel = v[0], v[1], None
        elif len(v) == 2:                                        # (old, new)
            (o, w), f, sel = v, one_file(ns), None
        elif len(v) == 3:                                        # (file, old, new)
            f, o, w = v
            sel = None
        elif len(v) == 4:                                        # (file, old, new, tests)
            f, o, w, sel = v
        else:
            raise ValueError(f"{name}: a shape of {len(v)}")
        if by_file is not None:                                  # redgreen_translate: the tests go by file
            sel = [by_file[f]]
        out.append((name, f, o, w, plain(sel) if sel else None, more))
    return out, default


def lit(s: str) -> str:
    """A TOML string: literal when it can be, so anchors read as they are in the source."""
    if "'" not in s and "\n" not in s and "\r" not in s and "\t" not in s and s.isprintable():
        return f"'{s}'"
    return json.dumps(s, ensure_ascii=False)


def arr(xs) -> str:
    return "[" + ", ".join(json.dumps(x, ensure_ascii=False) for x in xs) + "]"


def main() -> int:
    write = "--write" in sys.argv[1:]
    scripts = sorted(list((ROOT / "tests" / "one-offs").glob("redgreen*.py"))
                     + list((ROOT / "tests" / "one-offs" / "thinking").glob("redgreen_*.py")))
    scripts = [s for s in scripts if s.name not in ("redgreen_lists_from_scripts.py", "redgreen_roads.py")]
    total = live = stale = 0
    for script in scripts:
        ns = constants(script)
        muts, default = rows(script.stem, ns)
        topic = script.stem.removeprefix("redgreen_") if script.stem != "redgreen" else "core"
        lines = [f"# From {script.relative_to(ROOT).as_posix()} (its mutant table, read as data).", ""]
        if default:
            lines += [f"select = {arr(default)}", ""]
        n_live = n_stale = 0
        seen = set()
        for name, f, old, new, sel, more in muts:
            total += 1
            try:
                path = rel(f)
                text = (ROOT / path).read_bytes().decode("utf-8").replace("\r\n", "\n")
                found = text.count(old)
                if found == 1 and any(text.count(o2) != 1 for o2, _ in more):
                    found = 0
            except (ValueError, OSError):
                path, found = str(f), -1
            while name in seen:
                name += " (again)"
            seen.add(name)
            head = "[[mutant]]" if found == 1 else "[[stale]]"
            n_live += found == 1
            n_stale += found != 1
            lines += [head, f"name = {lit(name)}", f"file = {lit(path)}", f"old = {lit(old)}", f"new = {lit(new)}"]
            if sel and sel != default:
                lines.append(f"select = {arr(sel)}")
            if more:
                lines.append("also = [" + ", ".join(
                    "{old = " + json.dumps(o2, ensure_ascii=False) + ", new = " + json.dumps(n2, ensure_ascii=False) + "}"
                    for o2, n2 in more) + "]")
            if found != 1:
                lines.append(f"found = {found}          # times the anchor occurs today (-1: the file is gone)")
            lines.append("")
        live += n_live
        stale += n_stale
        print(f"{topic:22} {n_live:4} live {n_stale:4} stale   <- {script.name}")
        if write and n_live:
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / f"{topic}.toml").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"\n{len(scripts)} scripts; {total} mutants: {live} live, {stale} stale{'; written' if write else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
