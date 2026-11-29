"""The game data the tool ships: game_data/<kind>/<build>/, each build folder with a manifest.toml naming its files.

The data-folders move (2026-11-24; djdarcy chose kind first, folder `game_data/`). These check what the move must
keep true: every file a manifest names is there and nothing else is (no stray file or `__pycache__` riding along with
`game_data/**/*` in pyproject.toml); every reader still finds its data; and the built wheel ships exactly the files
the source tree holds.
"""
import fnmatch
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from ck3_save_migrator import gamedata
from ck3_save_migrator.patches.model import tomllib

ROOT = Path(__file__).resolve().parents[1]
GD = ROOT / "ck3_save_migrator" / "game_data"
KINDS = ("fields", "genes", "titles", "slots", "created_at_load", "successors", "map", "costs")


def source_files() -> set[str]:
    return {p.relative_to(GD).as_posix() for p in GD.rglob("*") if p.is_file()}


def named_by_manifests() -> tuple[set[str], list[str]]:
    """Every file the manifests name (the manifests themselves and the README included), and every glob that names
    nothing."""
    named, empty = {"README.md"}, []
    for kind in KINDS:
        for build in gamedata.builds(kind):
            d = GD / kind / build
            m = tomllib.loads((d / "manifest.toml").read_text(encoding="utf-8"))
            assert (m["kind"], m["build"]) == (kind, build), d
            named.add(f"{kind}/{build}/manifest.toml")
            for glob in m["files"]:
                hits = [p for p in d.rglob("*") if p.is_file() and fnmatch.fnmatch(p.relative_to(d).as_posix(), glob)]
                if not hits:
                    empty.append(f"{kind}/{build}: {glob}")
                named |= {p.relative_to(GD).as_posix() for p in hits}
    return named, empty


def test_every_shipped_file_is_named_by_a_manifest_and_every_name_finds_a_file():
    named, empty = named_by_manifests()
    files = source_files()
    assert not empty, f"manifest globs that name nothing: {empty}"
    assert files - named == set(), f"files no manifest names (would ship by game_data/**/*): {sorted(files - named)}"
    assert named - files == set()


def test_one_rule_every_build_is_a_folder_under_its_kind():
    assert sorted(p.name for p in GD.iterdir() if p.is_dir()) == sorted(KINDS)
    for kind in KINDS:
        loose = [p.name for p in (GD / kind).iterdir() if p.is_file()]
        assert loose == [], f"{kind}/ holds loose files {loose}: every build is a folder"


def test_every_reader_finds_its_data_where_the_move_put_it():
    from ck3_save_migrator import baselines, carry_1_21, deadtitles, dna, downshape
    from ck3_save_migrator.lint import created_at_load
    assert baselines.shipped_versions() == ["1.20.1.2", "1.21.0"]
    assert baselines.load_baseline("1.21.0")["game_version"] == "1.21.0"
    assert len(downshape.load_slots("1.20.1.2")) > 10000
    assert len(created_at_load("1.21.0")) == 290 and "d_knights_hospitaller" in created_at_load("1.20.1.2")
    assert carry_1_21.load_successors()
    assert sorted(t["folder"].name for t in dna.load_tables(dna.KNOWN_GENES)) == \
        ["cfp_3.1.11", "epe_1.6.0", "vanilla_1.8.2"]                    # the tail has no table.toml, as before
    folder, label = deadtitles.old_map(None, "1.8.1")
    assert folder is not None and folder.is_dir() and "1.8.2" in label
    assert gamedata.find("fields", "vanilla_9.9.9") is None and gamedata.builds("nothing") == []


@pytest.mark.slow
def test_the_built_wheel_ships_exactly_the_game_data_files(tmp_path):
    """Built from a copy of the package in tmp_path, so no build/ or egg-info lands in the repository."""
    import shutil
    src = tmp_path / "src"
    shutil.copytree(ROOT / "ck3_save_migrator", src / "ck3_save_migrator",
                    ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("pyproject.toml", "README.md", "LICENSE.md", "GRANT-BACK.md"):   # pyproject's license-files
        if (ROOT / f).is_file():
            shutil.copy2(ROOT / f, src / f)
    r = subprocess.run([sys.executable, "-m", "pip", "wheel", str(src), "--no-deps", "--no-build-isolation",
                        "-w", str(tmp_path / "dist"), "-q"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    wheel = next((tmp_path / "dist").glob("*.whl"))
    pre = "ck3_save_migrator/game_data/"
    shipped = {n[len(pre):] for n in zipfile.ZipFile(wheel).namelist() if n.startswith(pre) and not n.endswith("/")}
    assert shipped == source_files()
