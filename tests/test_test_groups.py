"""The test groups (djdarcy and the director, 2026-11-22): the fast set is ``pytest -m "not slow"``; the conftest
guard fails an unmarked slow test; tests/which_slow.py maps a change to the slow tests it needs."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import which_slow as W                                    # noqa: E402


def test_only_a_direct_change_suggests_a_slow_test():
    # djdarcy 2026-11-22: direct coverage runs the campaign test; an incidental change waits for the push
    assert W.suggest(["ck3_save_migrator/packs/repair_1_21/R46-resource-districts-from-witness/patch.toml"]) == (
        ["tests/test_resource_districts.py"], [])
    assert W.suggest(["ck3_save_migrator/patches/engine.py"]) == (["tests/test_patches_equivalence.py"], [])
    assert W.suggest(["tests/test_innovations.py"]) == (["tests/test_innovations.py"], [])
    # a file holding several behaviours: offered to choose from, not run by default
    assert W.suggest(["ck3_save_migrator/carry_1_21.py"]) == ([], ["tests/test_resource_districts.py",
                                                                  "tests/test_duchy_capitals.py",
                                                                  "tests/test_innovations.py"])
    # incidental: a reader every rule passes through, the R53 pack, the CLI
    for f in ("ck3_save_migrator/transplant.py", "ck3_save_migrator/packs/to_1_21/R53-prosperity-rename/patch.toml",
              "ck3_save_migrator/cli.py", "README.md"):
        assert W.suggest([f]) == ([], []), f


def test_every_marked_slow_test_file_is_in_the_table_and_every_table_path_exists():
    marked = sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "tests").glob("test_*.py")
                    if "mark.slow" in p.read_text(encoding="utf-8") and p.name != "test_test_groups.py")
    assert marked == sorted(W.SLOW_FILES)
    for _what, sources in W.COVERS.values():
        for src in sources:
            base = ROOT / src.rstrip("-")
            assert base.exists() or any(base.parent.glob(base.name + "*")), src


class _Report:
    def __init__(self, when: str, duration: float):
        self.when, self.duration, self.outcome, self.longrepr = when, duration, "passed", None

    @property
    def passed(self) -> bool:
        return self.outcome == "passed"


class _Item:
    nodeid = "tests/test_x.py::test_x"

    def __init__(self, slow: bool):
        self._slow = slow

    def get_closest_marker(self, name):
        return object() if (name == "slow" and self._slow) else None


def _through_guard(item, rep) -> _Report:
    """Drive the conftest's hookwrapper as pytest does: run it to its yield, hand it the report, let it finish."""
    from tests import conftest

    class _Outcome:
        def get_result(self):
            return rep
    gen = conftest.pytest_runtest_makereport(item, None)
    next(gen)
    try:
        gen.send(_Outcome())
    except StopIteration:
        pass
    return rep


@pytest.mark.parametrize("when", ["setup", "call"])
def test_the_guard_fails_an_unmarked_slow_test_and_leaves_marked_or_quick_ones(when):
    from tests import conftest
    over, under = conftest.SLOW_LIMIT_S + 1, conftest.SLOW_LIMIT_S - 1
    rep = _through_guard(_Item(slow=False), _Report(when, over))
    assert rep.outcome == "failed" and "without @pytest.mark.slow" in rep.longrepr and "test_x" in rep.longrepr
    assert _through_guard(_Item(slow=True), _Report(when, over)).outcome == "passed"
    assert _through_guard(_Item(slow=False), _Report(when, under)).outcome == "passed"
    assert _through_guard(_Item(slow=False), _Report("teardown", over)).outcome == "passed"
