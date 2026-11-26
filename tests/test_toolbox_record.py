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
    assert "in living at offset" in out and "in dead_unprunable at offset" in out
    assert "game 1.5.1.1, date 971.2.24" in out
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
    assert "in dead_unprunable at offset" in out and 'first_name="Tylze"' in out and "Other" not in out


def test_only_the_changed_fields_and_a_record_no_save_has(two, capsys):
    a, b = two
    record.main([str(a), str(b), "--char", "7", "--changed"])
    out = capsys.readouterr().out
    assert "first_name" not in out and "landed_data.government" in out
    assert record.main([str(a), str(b), "--char", "999"]) == 1
    assert "not found in any of the 2 save(s)" in capsys.readouterr().out


# the title database as the game writes it: entries at column 0 inside landed_titles={ landed_titles={ ... } }, and
# 1.21's `type=...\tkey=` on one line beside 1.20's `key=` alone (2026-11-25: every --title lookup said "not found")
TITLES_120 = ('landed_titles={\nlanded_titles={\n0={\n\tkey=h_roman_empire\n\tholder=28\n}\n'
              '13021={\n\tkey=c_vianden\n\tholder=59601\n\tde_jure_liege=13020\n}\n}\n}\n')
TITLES_121 = ('landed_titles={\nlanded_titles={\n0={\n\ttype=title_type_default_static\tkey=h_roman_empire\n'
              '\tholder=28\n}\n814={\n\ttype=title_type_default_static\tkey=c_vianden\n\tholder=77\n'
              '\tde_jure_liege=813\n\thistory={ 900.1.1={\n\t\t\tholder=12\n\t\t}\n }\n}\n}\n}\n')


def test_a_title_is_found_by_key_or_number_in_both_layouts_at_column_zero(tmp_path, capsys):
    a, b = tmp_path / "a_120.ck3", tmp_path / "b_121.ck3"
    a.write_bytes(build_ck3(meta=META.encode(), body=TITLES_120.encode()))
    b.write_bytes(build_ck3(meta=META.encode(), body=TITLES_121.encode()))
    assert record.main([f"then={a}", f"now={b}", "--title", "c_vianden"]) == 0
    out = capsys.readouterr().out
    assert "(not found)" not in out
    lines = {ln[2:].split()[0]: ln for ln in out.splitlines() if ln[:2] in ("* ", "  ") and ln[2:].split()}
    cells = lambda name: lines[name][2:].split()[1:]                         # noqa: E731
    assert cells("holder") == ["59601", "77"] and lines["holder"].startswith("* ")
    assert lines["key"].startswith("  ")                                     # the same key in both: not marked
    assert "history" in out and cells("type") == ["-", "title_type_default_static"]
    assert record.main([str(a), "--title", "13021"]) == 0 and "c_vianden" in capsys.readouterr().out
    assert record.main([str(b), "--title", "814"]) == 0 and "c_vianden" in capsys.readouterr().out
    # a number that is a nested key somewhere (a history date's holder) is not a title
    assert record.main([str(b), "--title", "12"]) == 1


# county_manager/counties is keyed by the county's title key, not a number (2026-11-25: every county lookup said
# "not found", the home's indentation being read only from a numeric first entry)
COUNTIES = ('living={\n\t59601={\n\t\tfirst_name="Isabeau"\n\t}\n}\n' + TITLES_120.replace("holder=59601", "holder=59601")
            + 'county_manager={\n\tcounties={\n\t\tc_luxembourg={\n\t\t\tdevelopment=12.5\n\t\t\tculture=3\n\t\t}\n'
              '\t\tc_vianden={\n\t\t\tdevelopment=8.25\n\t\t\tculture=4\n\t\t\tfaith=7\n\t\t}\n\t}\n}\n')


def test_a_county_record_is_found_by_its_title_key_and_fields_can_be_chosen(tmp_path, capsys):
    a = tmp_path / "a.ck3"
    a.write_bytes(build_ck3(meta=META.encode(), body=COUNTIES.encode()))
    assert record.main([str(a), "--county", "c_vianden"]) == 0
    out = capsys.readouterr().out
    assert "in county_manager/counties" in out and "8.25" in out and "12.5" not in out
    assert record.main([str(a), "--path", "county_manager/counties", "--id", "c_luxembourg"]) == 0
    assert "12.5" in capsys.readouterr().out
    assert record.main([str(a), "--county", "c_vianden", "--fields", "culture,faith"]) == 0
    table = capsys.readouterr().out.split("\n  field")[1].splitlines()[1:]
    assert [ln[2:].split()[0] for ln in table if ln.strip()] == ["(found", "culture", "faith"]   # "(found in)"
    # a title's holder is shown with his name, from the same save
    assert record.main([str(a), "--title", "c_vianden"]) == 0
    assert "59601 (Isabeau)" in capsys.readouterr().out


# one home holding entries at two indentations and a duplicated key: the carry appends reference rows unindented
# (2026-11-25, the director: --county missed c_gaeta, c_segni, c_soana at column 0, and showed one c_vianden of two)
MIXED = ('county_manager={\n\tcounties={\n\t\tc_luxembourg={\n\t\t\tdevelopment=9\n\t\t}\n'
         '\t\tc_vianden={\n\t\t\tdevelopment=9\n\t\t\tculture=56\n\t\t}\n'
         'c_gaeta={\n\tdevelopment=8\n}\nc_vianden={\n\tdevelopment=5\n\tculture=56\n}\n'
         '\t\tc_segni={\n\t\t\tdevelopment=10\n\t\t}\n\t}\n}\n'
         'living={\n\t5={\n\t\tfirst_name="Five"\n\t\tcounty={ c_gaeta={ development=1 } }\n\t}\n}\n')


def test_entries_at_two_indentations_and_a_duplicated_key_are_all_found(tmp_path, capsys):
    a = tmp_path / "mixed.ck3"
    a.write_bytes(build_ck3(meta=META.encode(), body=MIXED.encode()))
    assert record.main([f"build={a}", "--county", "c_gaeta"]) == 0       # at column 0, beside indented ones
    out = capsys.readouterr().out
    assert "county_manager/counties (5 entries)" in out and "(not found)" not in out and "WARNING" not in out
    lines = {ln[2:].split()[0]: ln[2:].split()[1:] for ln in out.split("\n  field")[1].splitlines()[1:] if ln.strip()}
    assert lines["development"] == ["8"]                    # its own record, not the deeper one inside a character
    assert record.main([f"build={a}", "--county", "c_segni"]) == 0        # indented again, after the column-0 rows
    assert "10" in capsys.readouterr().out
    assert record.main([f"build={a}", "--county", "c_vianden"]) == 0      # held twice: both shown, and said so
    out = capsys.readouterr().out
    assert "WARNING: found 2 times" in out and "build#1" in out and "build#2" in out
    dev = next(ln for ln in out.split("\n  field")[1].splitlines() if "development" in ln)
    assert dev.startswith("* ") and dev[2:].split()[1:] == ["9", "5"]
    assert record.main([f"build={a}", "--county", "c_nowhere"]) == 1
    assert "searched county_manager/counties (5 entries)" in capsys.readouterr().out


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
