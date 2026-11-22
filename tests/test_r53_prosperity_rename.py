"""R53 (goal 2026-11-22__13-02-34, S1): a culture's development innovations become 1.21's prosperity innovations,
with their progress and fascination, before the game converts the save; an existing prosperity entry is never
overwritten. Synthetic saves only."""
from __future__ import annotations

from ck3_save_migrator.carry_1_21 import rename_development_innovations
from tests.test_translate import gamestate


def _culture(i: int, innovations: str, marker: str | None) -> str:
    m = f"\t\t\tfascination_marker=\"{marker}\"\n" if marker else ""
    return (f"{i}={{\n\t\t\tculture_template=\"x{i}\"\n\t\t\tculture_innovation={{ {innovations} }}\n{m}"
            f"\t\t\tname=\"x{i}\"\n}}\n")


def _inn(key: str, progress: str | None = None) -> str:
    p = f"\n\t\t\t\t\tprogress={progress}" if progress else ""
    return f"{{\n\t\t\t\t\ttype={key}{p}\n\t\t\t\t}}\n"


def test_development_becomes_prosperity_with_its_progress_and_marker():
    g = gamestate(cultures=_culture(0, _inn("innovation_development_01", "100") + _inn("innovation_development_02",
                                                                                         "27.8"),
                                    "innovation_development_02"))
    r = rename_development_innovations(g)
    assert dict(r.renamed) == {"development_01 -> prosperity_01": 1, "development_02 -> prosperity_02": 1}
    assert r.markers == 1 and r.kept_existing == 0
    assert b"type=innovation_prosperity_01\n\t\t\t\t\tprogress=100" in r.gamestate
    assert b"type=innovation_prosperity_02\n\t\t\t\t\tprogress=27.8" in r.gamestate
    assert b'fascination_marker="innovation_prosperity_02"' in r.gamestate
    assert b"innovation_development_0" not in r.gamestate


def test_an_existing_prosperity_entry_is_never_overwritten():
    g = gamestate(cultures=_culture(0, _inn("innovation_development_01", "40") + _inn("innovation_prosperity_01", "90"),
                                    None))
    r = rename_development_innovations(g)
    assert r.kept_existing == 1 and not r.renamed
    assert b"type=innovation_prosperity_01\n\t\t\t\t\tprogress=90" in r.gamestate
    assert b"type=innovation_development_01\n\t\t\t\t\tprogress=40" in r.gamestate     # left for the game to drop


def test_a_save_without_development_keys_is_left_byte_identical():
    g = gamestate(cultures=_culture(0, _inn("innovation_prosperity_01", "100"), "innovation_bannus"))
    r = rename_development_innovations(g)
    assert r.gamestate == g and not r.renamed and r.markers == 0
