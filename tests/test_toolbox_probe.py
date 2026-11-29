"""toolbox.probe: one province of a save changed for a game probe, written as a new file.

The known answer on real saves (2026-11-29, tests/one-offs/thinking/probe_tool_known_answer.py): from
golden121_route_faces_edits_v0.6.137 the tool rebuilds galway_all_districts.py's variants A, B, D, E, F and G
byte-equal, and C as the same holding (only the ids differ). These tests hold the writer's shape, its refusals and
the reader on small gamestates. It writes files, so the refusals are tested with write_save replaced by a stub that
raises: a refusal that fails cannot write over anything.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ck3_save_migrator.toolbox import probe as P

G = (b"meta_data={\n}\n"
     b"provinces={\n"
     b"\t20={\n\t\tholding={\n\t\t\ttype=\"castle_holding\"\n\t\t\tincome=1\n\t\t}\n\t\tfort_level=1\n\t}\n"
     b"\t21={\n\t\tholding={\n\t\t\ttype=\"city_holding\"\n\t\t\tdistricts={ 5 }\n\t\t}\n"
     b"\t\tprovince_size_value=150\n\t\tprovince_size_level=1\n\t\tfort_level=1\n\t}\n"
     b"}\n"
     b"districts={\n\tdatabase={\n\t\t5={\n\t\t\tbuildings={ 7 }\n\t\t\ttype=old_district\n\t\t\towner=21\n\t\t}\n\t}\n}\n"
     # 0x05000009: a 1.21 id with a generation byte; its index is 9, so the next building is 10, not 83886090
     b"buildings={\n\tdatabase={\n\t\t7={\n\t\t\ttype=pb_old\n\t\t}\n\t\t83886089={\n\t\t\ttype=pb_gen\n\t\t}\n\t}\n}\n")


def test_districts_are_written_in_the_carrys_shape_with_ids_by_the_low_24_bits():
    out = P.write(G, 20, [P.District("villages_district", "pb_villages_02", ["turbary_common_2"]),
                          P.District("walls_district", "pb_walls_02", [])], slot_limit=4)
    assert b"\t\t\ttype=\"castle_holding\"\n\t\t\tdistricts={ 6 7 }\n\t\t\tregular_district_slot_limit=4\n" in out
    assert (b"\t\t6={\n\t\t\tbuildings={ 10 11 }\n\t\t\ttype=villages_district\n\t\t\towner=20\n\t\t}\n"
            b"\t\t7={\n\t\t\tbuildings={ 12 }\n\t\t\ttype=walls_district\n\t\t\towner=20\n\t\t}\n\t}\n}\nbuildings") in out
    assert out.endswith(b"\t\t10={\n\t\t\ttype=pb_villages_02\n\t\t}\n\t\t11={\n\t\t\ttype=turbary_common_2\n\t\t}\n"
                        b"\t\t12={\n\t\t\ttype=pb_walls_02\n\t\t}\n\t}\n}\n")
    assert P.read(out, 20)[2:3] == ["  districts: { 6 7 }"]


def test_met_needs_are_written_in_the_games_shape_one_item_per_need():
    out = P.write(G, 20, [P.District("manor_houses_district", "pb_manor_houses_02", ["manor_hunting_grounds_2"])],
                  met={"manor_hunting_grounds_2": [2, 2]})
    item = (b"{\n\t\t\t\t\tfulfilled_trade_good_needs=completely_met_building_need\t\t\t\t\t"
            b"trade_good_fullfilment_instances=2\n\t\t\t\t}\n ")
    assert b"\t\t\ttype=manor_hunting_grounds_2\n\t\t\tfulfilled_trade_good_needs={ " + item * 2 + b"}\n\t\t}\n" in out
    assert "manor_hunting_grounds_2 (needs met 2/2, fills 2,2)" in P.read(out, 20)[-1]
    assert b"pb_manor_houses_02\n\t\t\tfulfilled" not in out                    # the primary is never stocked


def test_the_size_is_written_beside_fort_level_or_replaced_in_place():
    out = P.write(G, 20, [], size=450)
    assert b"\t\tprovince_size_value=450\n\t\tprovince_size_level=4\n\t\tfort_level=1\n\t}\n\t21=" in out
    out = P.write(G, 21, [], size=550)
    assert b"province_size_value=550\n\t\tprovince_size_level=5\n" in out and b"=150" not in out


def test_the_refusals():
    with pytest.raises(P.ProbeError, match="never replaces"):
        P.write(G, 21, [P.District("a", "b")])
    with pytest.raises(P.ProbeError, match="not in this save"):
        P.write(G, 99, [P.District("a", "b")])
    with pytest.raises(P.ProbeError, match="no --district writes"):
        P.write(G, 20, [P.District("a", "b", ["c"])], met={"d": [1]})
    with pytest.raises(P.ProbeError, match="go with --district"):
        P.write(G, 20, [], slot_limit=3)
    with pytest.raises(P.ProbeError, match="TYPE:PRIMARY"):
        P.District.parse("villages_district")


class Save:
    def __init__(self, g):
        self.gamestate = g

    def set_gamestate(self, g):
        self.gamestate = g


def test_the_command_never_writes_over_its_input_or_an_existing_probe(tmp_path, monkeypatch, capsys):
    import ck3_save_migrator.savefile as sf

    def no_write(*a, **k):
        raise AssertionError("write_save called: a refusal failed")
    monkeypatch.setattr(sf, "write_save", no_write)
    monkeypatch.setattr(sf, "read_save", lambda p: Save(G))
    src = tmp_path / f"{P.PREFIX}x.ck3"
    src.write_bytes(b"input")
    base = ["--province", "20", "--district", "a:b"]
    assert P.main([str(src), "--to", str(tmp_path), "--name", "x", *base]) == 2      # exists: refused
    assert P.main([str(src), "--to", str(tmp_path), "--name", "x", "--force", *base]) == 2   # its own input
    assert "never written over its input" in capsys.readouterr().err
    assert src.read_bytes() == b"input"


def test_an_existing_probe_is_kept_without_force_and_replaced_with_it(tmp_path, monkeypatch, capsys):
    import ck3_save_migrator.savefile as sf
    written = []

    class Res:
        sha256 = "cd" * 32

    def write(save, out, force=False):
        if not force:
            raise AssertionError("write_save called without force over an existing probe")
        written.append(Path(out))
        return Res()
    monkeypatch.setattr(sf, "read_save", lambda p: Save(G))
    monkeypatch.setattr(sf, "write_save", write)
    src, old = tmp_path / "in.ck3", tmp_path / f"{P.PREFIX}g.ck3"
    src.write_bytes(b"input")
    old.write_bytes(b"an earlier probe")
    base = [str(src), "--to", str(tmp_path), "--name", "g", "--province", "20", "--district", "a:b"]
    assert P.main(base) == 2 and "exists (--force to replace it)" in capsys.readouterr().err
    assert written == [] and old.read_bytes() == b"an earlier probe"
    assert P.main([*base, "--force"]) == 0 and written == [old]


def test_the_command_writes_a_new_probe_and_passes_force_on(tmp_path, monkeypatch, capsys):
    import ck3_save_migrator.savefile as sf
    written = []

    class Res:
        sha256 = "ab" * 32

    monkeypatch.setattr(sf, "read_save", lambda p: Save(G))
    monkeypatch.setattr(sf, "write_save", lambda save, out, force=False: written.append((Path(out), force)) or Res())
    src = tmp_path / "in.ck3"
    src.write_bytes(b"input")
    assert P.main([str(src), "--to", str(tmp_path / "out"), "--name", "galway_A", "--province", "20",
                   "--district", "villages_district:pb_villages_02", "--size", "350"]) == 0
    assert written == [(tmp_path / "out" / "MIGRATE_TEST__probe_galway_A.ck3", False)]
    out = capsys.readouterr().out
    assert "province_size_value: 350" in out and "district 6: villages_district: pb_villages_02" in out
