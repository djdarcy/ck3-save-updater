"""X1 and X1b (goal 2026-11-22__18-03-08): the transplant's one title reader, and a real save's required sections.
Synthetic gamestates only."""
from __future__ import annotations

import pytest

from ck3_save_migrator import gamestate as gs
from ck3_save_migrator.transplant import WINDOW_PLANNERS, TitleView, Transplant
from ck3_save_migrator import translate as T

TITLES = "landed_titles/landed_titles"
WITH = (b'living={\n}\nlanded_titles={\n\tlanded_titles={\n\t\t7={\n\tkey="c_x"\n\tholder=42\n\tde_jure_liege=9\n'
        b'\tcapital_barony=yes\n\t\t}\n\t}\n}\n')
EMPTY = b'living={\n}\nlanded_titles={\n\tlanded_titles={\n\t}\n}\n'
ABSENT = b'living={\n}\n'


def test_the_view_reads_a_titles_fields_and_none_for_an_unknown_id():
    v = TitleView(WITH, dict(T.entries(WITH, TITLES)))
    assert (v.holder(7), v.de_jure(7), v.de_facto(7), v.capital_barony(7)) == (42, 9, None, True)
    assert (v.holder(8), v.de_jure(8), v.capital_barony(8)) == (None, None, False)


def test_a_field_beyond_the_window_is_not_read():
    # the planners' window, kept from before X1: a field past it is invisible, as it always was
    far = WITH.replace(b"\tholder=42\n", b"\tpad=" + b"x" * WINDOW_PLANNERS + b"\n\tholder=42\n")
    assert TitleView(far, dict(T.entries(far, TITLES))).holder(7) is None


def test_an_absent_title_section_is_told_from_an_empty_one():
    for data, present in ((EMPTY, True), (ABSENT, False)):
        t = Transplant(data, WITH)
        assert dict(T.entries(data, TITLES)) == {}            # the old reader cannot tell them apart
        assert t.save_titles().present is present


def test_a_real_save_missing_a_required_section_fails_naming_it():
    with pytest.raises(gs.GamestateError, match="landed_titles/landed_titles"):
        Transplant(ABSENT, WITH).require("save")
    Transplant(EMPTY, WITH).require("save")                   # present, if empty: allowed


def test_transplant_of_asks_only_a_save_read_from_a_file(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from ck3_save_migrator.rules import transplant_1_20 as TP
    monkeypatch.setattr(TP, "reference_gamestate", lambda ctx: WITH)      # the reference is not under test
    transplant_of = TP.transplant_of
    for source, raises in ((None, False), (tmp_path / "a.ck3", True)):
        save = SimpleNamespace(gamestate=ABSENT, source=source)
        ctx = SimpleNamespace(state={}, reference=None, game_dir=None)
        if raises:
            with pytest.raises(gs.GamestateError, match="has no landed_titles"):
                transplant_of(save, ctx)
        else:
            transplant_of(save, ctx)
