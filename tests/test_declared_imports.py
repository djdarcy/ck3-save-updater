"""Every package a test imports is declared by the project, or the test skips without it (E66's class).

E66 (2026-12-04): CI on the new main stopped at collection because tests/test_game_ui_console.py imported PIL at module
level, and Pillow is in neither the project's dependencies nor its dev extra. The suite passed here only because this
machine has more installed than the project declares. This test closes that class: a test module that imports a
top-level package which is neither in the standard library, nor the project's own code, nor declared in
pyproject.toml (``[project] dependencies`` or the ``dev`` extra), nor guarded in that module by
``pytest.importorskip("<package>")``, fails, naming the module, the line and the package.

The declared set is read from pyproject.toml itself, so there is no second list to drift. A distribution's import name
is its name lower-cased with ``-`` as ``_`` (``dazzle-filekit`` -> ``dazzle_filekit``); a distribution whose import
name differs (Pillow -> PIL) would need a row in IMPORT_NAMES. Imports inside functions count too: they fail in CI just
the same, only later.

Known answers: the PIL import of test_game_ui_console.py without its guard is reported, and with the guard it is not
(the two fixed-text tests below; on the real file, the version at 3846d26 is red and the generalist's fix is green,
measured 2026-12-04).
"""
from __future__ import annotations

import ast
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPORT_NAMES = {"pillow": "PIL", "pyyaml": "yaml", "pytest-cov": "pytest_cov"}


def declared(pyproject: Path) -> set[str]:
    """The import names of the distributions pyproject.toml declares: [project] dependencies and the dev extra."""
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    project = data.get("project", {})
    specs = list(project.get("dependencies", [])) + list(project.get("optional-dependencies", {}).get("dev", []))
    out = set()
    for spec in specs:
        name = spec.split(";")[0].strip()
        for stop in "<>=!~[ ":
            name = name.split(stop)[0]
        name = name.strip().lower()
        out.add(IMPORT_NAMES.get(name, name.replace("-", "_")))
    return out


def local_names(root: Path) -> set[str]:
    """The project's own importable names: the package, and every script a test may load by path."""
    names = {"ck3_save_migrator", "tests"}
    for folder in ("tests", "scripts"):
        names |= {p.stem for p in (root / folder).rglob("*.py")}
    return names


def undeclared_imports(source: str, allowed: set[str]) -> list[tuple[int, str]]:
    """(line, package) for each import of a top-level package not in ``allowed`` and not guarded in the same source by
    ``pytest.importorskip("<package>")`` (or ``importorskip("<package>.x")``)."""
    tree = ast.parse(source)
    guarded = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "importorskip"
                and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            guarded.add(node.args[0].value.split(".")[0])
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots = [(node.lineno, a.name.split(".")[0]) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            roots = [(node.lineno, node.module.split(".")[0])]
        else:
            continue
        for line, pkg in roots:
            if (pkg not in allowed and pkg not in sys.stdlib_module_names and pkg not in guarded
                    and not pkg.startswith("_")):
                found.append((line, pkg))
    return sorted(found)


def allowed_names() -> set[str]:
    return declared(ROOT / "pyproject.toml") | local_names(ROOT)


def test_no_test_imports_an_undeclared_unguarded_package():
    allowed = allowed_names()
    bad = []
    for f in sorted((ROOT / "tests").glob("*.py")):
        for line, pkg in undeclared_imports(f.read_text(encoding="utf-8", errors="replace"), allowed):
            bad.append(f"{f.name}:{line} imports {pkg}, which pyproject.toml does not declare (guard it with "
                       f"pytest.importorskip(\"{pkg}\") or declare it)")
    assert bad == []


PIL_BEFORE = 'import pytest\nfrom PIL import Image\n\ndef test_x():\n    assert Image\n'
PIL_AFTER = 'import pytest\npytest.importorskip("PIL")\nfrom PIL import Image  # noqa: E402\n'


def test_the_pil_case_is_reported_before_its_guard_and_not_after():
    allowed = allowed_names()
    assert undeclared_imports(PIL_BEFORE, allowed) == [(2, "PIL")]
    assert undeclared_imports(PIL_AFTER, allowed) == []
    assert undeclared_imports("import pytest\nnp = pytest.importorskip('numpy')\nimport numpy\n", allowed) == []


def test_the_declared_set_comes_from_pyproject(tmp_path):
    p = tmp_path / "pyproject.toml"
    p.write_text('[project]\nname = "x"\ndependencies = ["dazzle-filekit>=0.5.3", "Pillow; sys_platform==\'win32\'"]\n'
                 '[project.optional-dependencies]\ndev = ["pytest>=7.0.0", "pytest-cov>=4.0.0"]\n'
                 'other = ["requests"]\n', encoding="utf-8")
    assert declared(p) == {"dazzle_filekit", "PIL", "pytest", "pytest_cov"}      # not the "other" extra
    allowed = declared(p) | {"ck3_save_migrator"}
    assert undeclared_imports("import requests\ndef f():\n    import yaml\n", allowed) == [(1, "requests"), (3, "yaml")]
