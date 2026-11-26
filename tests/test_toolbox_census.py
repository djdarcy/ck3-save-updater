"""The toolbox's ``census``: the reference's history characters a campaign lacks, joined by history id.

Small saves written here. The trap the tool exists to get right: a history id is text, so ``han_17`` is not the
person ``17`` (the census one-off of 2026-11-25 read ``(\\d+)=(\\d+)`` and joined them; the package had fixed the same
mistake in translate.character_lookup on 2026-10-26). The run on the real saves is in the census note's addendum.
"""
from __future__ import annotations

from ck3_save_migrator.toolbox import census as C
from tests.fixtures.make_ck3 import DEFAULT_META, build_ck3

# reference: 1 is history "17", 2 is "han_17" (a different person), 3 is "100"; 4 is dead
REF = """character_lookup={
\t17=1
\than_17=2
\t100=3
\t200=4
}
living={
\t1={
\t\tfirst_name="Ann"
\t}
\t2={
\t\tfirst_name="Bo"
\t\tlanded_data={
\t\t\tdomain={ 5 6 }
\t\t}
\t\tcourt_data={
\t\t\temployer=1
\t\t}
\t\tfamily_data={
\t\t\tchild={ 1 }
\t\t\tspouse={ 3 }
\t\t}
\t}
3={
first_name="Cy"
court_data={
employer=2
}
}
}
dead_unprunable={
\t4={
\t\tfirst_name="Di"
\t}
}
"""
# campaign: has "17" alive (50) and "100" dead (51); lacks "han_17"
CAMP = """character_lookup={
\t17=50
\t100=51
}
living={
\t50={
\t\tfirst_name="Ann"
\t}
}
dead_unprunable={
\t51={
\t\tfirst_name="Cy"
\t}
}
"""


def saves(tmp_path):
    ref, camp = tmp_path / "ref.ck3", tmp_path / "camp.ck3"
    ref.write_bytes(build_ck3(meta=DEFAULT_META, body=REF.encode()))
    camp.write_bytes(build_ck3(meta=DEFAULT_META, body=CAMP.encode()))
    return ref, camp


def test_the_join_is_by_the_whole_history_id_and_fields_by_the_grammar():
    c, rl, cl = C.census(REF.encode(), CAMP.encode())
    assert rl == {1: "17", 2: "han_17", 3: "100", 4: "200"}
    assert (c.with_history, c.alive, c.dead, c.neither) == (4, 3, 1, 0)
    assert (c.has, c.has_alive, c.has_dead) == (2, 1, 1)                     # "17" alive there, "100" dead there
    assert [(r, h) for r, h, _ in c.lacked] == [(2, "han_17")]                # han_17 is not 17
    (_, _, f), = c.lacked
    assert (f.landed, f.employer, f.name, sorted(f.kin)) == (True, 1, "Bo", [1, 3])   # kin the campaign has
    assert (c.landed, c.courtiers) == (1, 1)


def test_the_command_checks_known_pairs_and_names_the_landed(tmp_path, capsys):
    ref, camp = saves(tmp_path)
    assert C.main([f"ref={ref}", f"camp={camp}", "--check", "1=50", "--list", "5"]) == 0
    out = capsys.readouterr().out
    assert "reference 1 has history id 17; campaign 50 has history id 17; AGREE" in out
    assert "lacked by the campaign: 1; of them hold land 1, have an employer 1" in out
    assert "han_17" in out and "Bo" in out
    # a known pair that does not join: said, and exit 1
    assert C.main([str(ref), str(camp), "--check", "2=50"]) == 1
    assert "DIFFER" in capsys.readouterr().out
