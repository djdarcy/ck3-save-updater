"""B4, the redrawn borders (goal 2026-11-22__18-03-08; the S5 design's 7.1): a standing check on the game's own
saves, which no hand-written fixture can stand in for.

1.21 redrew five counties between duchies that 1.20 already had. A fresh 1.20 game through ``redrawn_plan`` moves
exactly those five, so every player's 1.20 save carries them (measured 2026-11-23; the design had predicted 0). A
fresh 1.21 game moves none. Skipped where the project's reference saves are absent.
"""
from pathlib import Path

import pytest

from ck3_save_migrator.savefile import read_save
from ck3_save_migrator.transplant import Transplant

REF = Path("private/data/originals")
R20, R21 = REF / "reference-1.20/ref_1_20_987_10_27.ck3", REF / "reference-1.21/ref_1_21_987_10_27.ck3"
pytestmark = [pytest.mark.skipif(not (R20.exists() and R21.exists()), reason="needs the 1.20 and 1.21 references"),
              pytest.mark.slow]

FIVE = {"c_canavese: d_savoie -> d_piedmonte", "c_ingolstadt: d_bavaria -> d_nordgau",
        "c_mantua: d_emilia -> d_lombardia", "c_parma: d_lombardia -> d_emilia", "c_tortona: d_lombardia -> d_emilia"}


def moves(save: Path, ref: Path) -> set[str]:
    t = Transplant(read_save(save).gamestate, read_save(ref).gamestate)
    sv = t.save_titles()
    return {f"{t.save_title_key(s)}: {t.save_title_key(sv.de_jure(s))} -> {t.save_title_key(d)}"
            for s, (d, _) in t.redrawn_plan().items()}


def test_a_fresh_1_20_game_moves_exactly_the_five_counties_1_21_redrew_and_a_fresh_1_21_game_none():
    assert moves(R20, R21) == FIVE
    assert moves(R21, R21) == set()
