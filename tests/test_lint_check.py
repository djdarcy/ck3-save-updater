"""``lint --check NAME``: run only the named checks, list the rest as skipped, and leave the full lint as it was.

The question the option answers is "what does this one check say about this save?", asked by 13 one-off scripts that
re-wrote a lint check by hand (the questions pass, 2026-11-27). The tests hold three promises: the named checks find
exactly what the full lint finds for them; a check not run is said, so a short report is never read as a clean one;
and an unknown name is refused before the save is read.
"""
from __future__ import annotations

import inspect
import json
import re

import pytest

from ck3_save_migrator import cli
from ck3_save_migrator import lint as L

COMPANIES_BAD = (b"landed_titles={\n\tdynamic_templates={ { key=\"x_mc_0\" tier=duchy dyn=yes } }\n\tlanded_titles={\n"
                 b"10={\n\tkey=x_mc_0\n\tmercenary=0\n}\n11={\n\tkey=x_mc_1821\n\tmercenary=1\n}\n\t}\n}\n"
                 b"mercenary_company_manager={\n\tmercenary_companies={\n"
                 b"\t\t0={\n\t\t\ttitle=10\n\t\t}\n\t\t1={\n\t\t\ttitle=11\n\t\t}\n\t\t4={\n\t\t\ttitle=99\n\t\t}\n\t}\n}\n"
                 b"living={\n1={\n\tfirst_name=\"A\"\n}\n}\n"
                 b"units={\n\t100={\n\t\ttype=army\n\t\towner=1\n\t\tarmy=201\n\t}\n}\n"      # an army that does not exist
                 b"armies={\n\tregiments={\n\t}\n\tarmy_regiments={\n\t}\n\tarmies={\n\t}\n}\n")


@pytest.fixture(autouse=True)
def _no_carried_fields_check(monkeypatch):
    monkeypatch.setattr(L, "check_reference_fields", lambda *a, **k: None)


def as_rows(rep: L.LintReport) -> list[tuple]:
    return [(f.check, f.severity, f.count, tuple(f.items or f.examples)) for f in rep.findings]


def test_every_check_lint_runs_can_be_named_and_nothing_else():
    names = L.checks_available()
    called = re.findall(r"\bcheck_(\w+)\(", inspect.getsource(L.lint_gamestate))
    assert names == list(dict.fromkeys(called))                       # in lint's own order, each once
    assert all(callable(getattr(L, f"check_{n}")) for n in names)
    assert {"structure", "companies", "armies", "contracts", "claims", "realms", "keys", "families"} <= set(names)
    assert "available" not in names and "names" not in names           # the helper is not a check


@pytest.mark.parametrize("only", [{"companies"}, {"armies"}, {"companies", "armies"}, {"structure", "ids"}])
def test_the_named_checks_find_exactly_what_the_full_lint_finds_for_them(only):
    full = L.lint_gamestate(COMPANIES_BAD, keys=False)
    part = L.lint_gamestate(COMPANIES_BAD, keys=False, only=only)
    alone = L.LintReport()                                             # each named check run by itself, the reference
    for name in L.checks_available():
        if name in only:
            getattr(L, f"check_{name}")(*((COMPANIES_BAD, alone, L.SectionIndex(COMPANIES_BAD))
                                          if name not in ("structure",) else (COMPANIES_BAD, alone)))
    assert as_rows(part) == as_rows(alone)
    assert set(as_rows(part)) <= set(as_rows(full))
    if only == {"companies"}:
        assert {f.check for f in part.findings} >= {"a mercenary company's title exists"}     # the fixture's fault


def test_a_check_not_run_is_said_so_a_quiet_report_is_not_read_as_clean():
    part = L.lint_gamestate(COMPANIES_BAD, keys=False, only={"structure"})
    skipped = [s for s in part.skipped if s.endswith("not asked for (--check)")]
    assert len(skipped) == len(L.checks_available()) - 1
    assert "companies: not asked for (--check)" in skipped
    assert "unknown keys and reject families: not requested" not in part.skipped    # said once, not twice
    assert L.lint_gamestate(COMPANIES_BAD, keys=False).skipped.count("unknown keys and reject families: not requested") == 1


@pytest.mark.parametrize("only, ran", [({"companies"}, []), ({"keys"}, ["keys"]), ({"families"}, ["families"]),
                                       ({"keys", "families", "ids"}, ["keys", "families"])])
def test_the_game_data_checks_run_only_when_named(monkeypatch, only, ran):
    calls = []
    monkeypatch.setattr(L, "check_keys", lambda *a, **k: calls.append("keys"))
    monkeypatch.setattr(L, "check_families", lambda *a, **k: calls.append("families"))
    rep = L.lint_gamestate(COMPANIES_BAD, known=({b"x"}, ["test words"]), only=only)
    assert calls == ran
    assert ("game_data" in rep.stats) == bool(ran)                     # the game data is not even consulted otherwise
    full = []
    monkeypatch.setattr(L, "check_keys", lambda *a, **k: full.append("keys"))
    monkeypatch.setattr(L, "check_families", lambda *a, **k: full.append("families"))
    L.lint_gamestate(COMPANIES_BAD, known=({b"x"}, ["test words"]))
    assert full == ["keys", "families"]                                 # the full lint still runs both


def test_an_unknown_check_is_refused_with_the_list():
    with pytest.raises(ValueError, match=r"no lint check named bogus; the checks: structure, ids"):
        L.lint_gamestate(COMPANIES_BAD, keys=False, only={"bogus", "companies"})


def test_without_only_the_full_lint_is_unchanged():
    assert as_rows(L.lint_gamestate(COMPANIES_BAD, keys=False, only=None)) == as_rows(
        L.lint_gamestate(COMPANIES_BAD, keys=False))


def test_the_command_lists_checks_and_refuses_an_unknown_one_before_reading_the_save(capsys, monkeypatch, tmp_path):
    assert cli.main(["lint", "--list-checks"]) == 0
    assert capsys.readouterr().out.split() == L.checks_available()
    monkeypatch.setattr(cli, "read_save_logged", lambda *a, **k: pytest.fail("the save was read"))
    with pytest.raises(SystemExit, match="no lint check named bogus; the checks: structure"):
        cli.main(["lint", str(tmp_path / "nothing.ck3"), "--check", "companies,bogus"])
    with pytest.raises(SystemExit, match="needs a save"):
        cli.main(["lint"])


def test_the_command_runs_the_named_checks_and_writes_them(tmp_path, monkeypatch, capsys):
    from tests.fixtures.make_ck3 import build_ck3
    save = tmp_path / "s.ck3"
    save.write_bytes(build_ck3(meta=b'meta_data={\n\tversion="1.20.1.2"\n}\n', body=COMPANIES_BAD))
    loaded = []
    monkeypatch.setattr(cli, "load_game_data", lambda *a, **k: loaded.append(1) or pytest.fail("game data loaded"))
    out = tmp_path / "r.json"
    cli.main(["lint", str(save), "--check", "companies", "--check", "armies", "--game-dir", "none",
              "--reference", "none", "--json", str(out)])
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert {f["check"] for f in rep["findings"]} == {f.check for f in L.lint_gamestate(
        COMPANIES_BAD, keys=False, only={"companies", "armies"}).findings}
    assert "contracts: not asked for (--check)" in rep["skipped"] and loaded == []
