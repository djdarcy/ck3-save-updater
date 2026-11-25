"""The toolbox's ``record``: one record's fields across saves, the differing fields marked; and ``label=save``.

Small saves written here. The known answer on real saves (character 50353947 across four 2022 saves, E34) is the
tool's acceptance run, in its note; these hold the reading rules that run rests on.
"""
from __future__ import annotations

import pytest

from ck3_save_migrator.toolbox import record, saves
from tests.test_savefile import build_ck3

META = 'meta_data={\n\tsave_game_version=6\n\tversion="1.5.1.1"\n\tmeta_date=971.2.24\n}\n'
LANDED = ('living={\n\t7={\n\t\tfirst_name="Tylze"\n\t\tdna="' + "A" * 90 + '"\n\t\tspouse=3\n\t\tspouse=4\n'
          '\t\tlanded_data={\n\t\t\tdomain={ 3694 3695 }\n\t\t\tgovernment="tribal_government"\n\t\t}\n'
          '\t\topinions={\n\t\t\t7={ value=3 }\n\t\t}\n\t}\n\t8={\n\t\tfirst_name="Other"\n\t\tfriend=7\n\t}\n}\n'
          'dead_unprunable={\n\t1={\n\t\tfirst_name="Old"\n\t}\n}\n')
DEAD = ('living={\n\t8={\n\t\tfirst_name="Other"\n\t}\n}\n'
        'dead_unprunable={\n\t7={\n\t\tfirst_name="Tylze"\n\t\tdna="' + "B" * 90 + '"\n\t\tspouse=3\n\t\tspouse=4\n'
        '\t\tdead_data={\n\t\t\tdate=980.5.30\n\t\t\tliege=16835455\n\t\t}\n\t}\n}\n')


@pytest.fixture
def two(tmp_path):
    a, b = tmp_path / "a_landed.ck3", tmp_path / "b_dead.ck3"
    a.write_bytes(build_ck3(meta=META.encode(), body=LANDED.encode()))
    b.write_bytes(build_ck3(meta=META.encode(), body=DEAD.encode()))
    return a, b


def test_a_character_is_followed_from_living_to_dead_with_the_differing_fields_marked(two, capsys):
    a, b = two
    assert record.main([f"then={a}", f"later={b}", "--char", "7"]) == 0
    out = capsys.readouterr().out
    assert "in living," in out and "in dead_unprunable," in out and "game 1.5.1.1, date 971.2.24" in out
    lines = {ln[2:].split()[0]: ln for ln in out.splitlines() if ln[:2] in ("* ", "  ") and ln[2:].split()}
    assert lines["first_name"].startswith("  ") and lines["spouse"].split()[1:] == ["3", "|", "4", "3", "|", "4"]
    assert lines["landed_data.domain"].startswith("* ") and lines["landed_data.domain"].rstrip().endswith("-")
    assert lines["dead_data.date"].split()[-2:] == ["-", "980.5.30"]
    # two long values that differ are cut, and still show as different
    assert lines["dna"].startswith("* ") and lines["dna"].count("chars, #") == 2
    tags = [w for w in lines["dna"].split() if w.startswith("#")]
    assert tags[0] != tags[1]


def test_an_id_inside_another_record_is_not_the_record(two, capsys):
    """7 also appears as a key inside 7's own opinions and as a value in 8's record; in the second save 8 is living
    and 7 is not: the entry is found by the home's own indentation, never by the first place the number appears."""
    a, b = two
    record.main([str(b), "--char", "7", "--raw"])
    out = capsys.readouterr().out
    assert "in dead_unprunable," in out and 'first_name="Tylze"' in out and "Other" not in out


def test_only_the_changed_fields_and_a_record_no_save_has(two, capsys):
    a, b = two
    record.main([str(a), str(b), "--char", "7", "--changed"])
    out = capsys.readouterr().out
    assert "first_name" not in out and "landed_data.government" in out
    assert record.main([str(a), str(b), "--char", "999"]) == 1
    assert "not found in any of the 2 save(s)" in capsys.readouterr().out


def test_saves_are_named_by_label_by_file_or_from_a_saves_file(tmp_path):
    f = tmp_path / "saves.toml"
    f.write_text('[saves]\norig = "sub/Old Save.ck3"\n', encoding="utf-8")
    names = saves.read_names(f)
    got = saves.parse(["a=x.ck3", r"C:\dir\My_Campaign_987.ck3", "@orig", "mine=@orig"], names)
    assert [label for label, _ in got] == ["a", "My_Campaign_987", "orig", "mine"]
    assert got[2][1] == tmp_path / "sub" / "Old Save.ck3" and str(got[1][1]) == r"C:\dir\My_Campaign_987.ck3"
    with pytest.raises(saves.SavesError):
        saves.parse(["a=x.ck3", "a=y.ck3"])
    with pytest.raises(saves.SavesError):
        saves.parse(["@nobody"], names)
