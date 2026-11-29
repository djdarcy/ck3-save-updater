"""Which slow tests directly cover a change: a guide, not a gate (djdarcy, 2026-11-22, relayed by the director).

djdarcy: "when we directly affect something in the campaign that requires loading the real save absolutely we
should do that part of the campaign test package. However if we do something incidental we shouldn't waste our
time on it as we'll catch those bugs later when we go to do the final push work and then we can circle back."

So per commit: the fast set (``pytest -m "not slow"``, about a minute), plus the slow tests that directly cover
what the change does. A change that only passes through code a slow test also exercises does not run it, unless
there is a reason to suspect a bug there (say the reason in the commit message). The full suite (plain
``pytest``) runs at a push, from the pre-push hook, and at an arc's final head; what fails there is circled back to.

    python tests/which_slow.py                 # suggestions for the files changed against HEAD
    python tests/which_slow.py path/a.py ...   # or for the files named
    python tests/which_slow.py --table         # what each slow test covers

The conftest guard fails any unmarked test over 10 s, so a new slow test is added to COVERS when it is marked.
"""
from __future__ import annotations

import subprocess
import sys

# each slow test file: the behaviour it covers on real data, and the source files that ARE that behaviour (a change
# there is direct). carry_1_21.py holds several behaviours, so it is named under each and the script asks which
COVERS = {
    "tests/test_resource_districts.py": (
        "the resource and regular districts carried into 1.21 (R41, R46: keep / replace, minor buildings)",
        ("ck3_save_migrator/host_rules.py", "ck3_save_migrator/district_lint.py", "ck3_save_migrator/choices.py",
         "ck3_save_migrator/packs/to_1_21/R41-districts/", "ck3_save_migrator/packs/repair_1_21/R46-",
         "ck3_save_migrator/packs/repair_1_21/R42-", "ck3_save_migrator/carry_1_21.py",
         "ck3_save_migrator/rules/to_1_21.py", "ck3_save_migrator/rules/repair_1_21.py")),
    "tests/test_duchy_capitals.py": (
        "the duchy capital districts (R48 phase one, R45 phase two), and who may hold one",
        ("ck3_save_migrator/district_lint.py", "ck3_save_migrator/packs/to_1_21/R48-duchy-capitals/",
         "ck3_save_migrator/packs/repair_1_21/R45-", "ck3_save_migrator/carry_1_21.py",
         "ck3_save_migrator/rules/to_1_21.py", "ck3_save_migrator/rules/repair_1_21.py")),
    "tests/test_innovations.py": (
        "the innovation lists every culture should carry (R49 in 1.20, R47 in 1.21)",
        ("ck3_save_migrator/packs/repair_1_21/R47-", "ck3_save_migrator/carry_1_21.py",
         "ck3_save_migrator/rules/repair_1_21.py", "ck3_save_migrator/rules/to_1_20.py")),
    "tests/test_patches_equivalence.py": (
        "the patch engine's globstar patches on a 21 MB gamestate: same result as the Python rules, and their speed",
        ("ck3_save_migrator/patches/",)),
    "tests/test_gamestate.py": (
        "the gamestate reader's counts on the real 1.8.1 save",
        ("ck3_save_migrator/gamestate.py",)),
    "tests/test_game_data.py": (
        "the built wheel ships exactly the game data files the manifests name (the data-folders move, 2026-11-24)",
        ("ck3_save_migrator/game_data/", "ck3_save_migrator/gamedata.py", "pyproject.toml")),
    "tests/test_redrawn_borders.py": (
        "the counties 1.21 redrew between existing duchies (B4): the fresh 1.20 game's five, the fresh 1.21 game's "
        "none. Run it when Transplant.redrawn_plan changes (transplant.py itself is incidental: every rule reads it)",
        ()),
    "tests/test_patches_pack.py": (
        "the built wheel carries the shipped pack and loads its 30 rules from an empty directory (no source tree)",
        ("ck3_save_migrator/patches/pack.py", "pyproject.toml")),   # what ships and how it loads; a pack's own
    #                                                                 patch is incidental to it (the pack's tests cover it)
    "tests/test_map_water.py": (
        "the shipped water table (game_data/map/vanilla_1.21.0) is what the installed 1.21 map gives (needs the game, "
        "numpy and Pillow)",
        ("ck3_save_migrator/mapdata.py", "ck3_save_migrator/game_data/map/", "scripts/map_water_table.py")),
    "tests/test_settlement_ck3.py": (
        "the settlement adapter builds the 55 fixture arenas by land from the 1.8.1 original and the 1.20 input",
        ("ck3_save_migrator/settlement_ck3.py", "ck3_save_migrator/settlement.py",
         "ck3_save_migrator/deadtitles.py")),
}
SLOW_FILES = tuple(COVERS)
# files that hold several behaviours: the change decides which slow test, if any, is direct
SEVERAL = {"ck3_save_migrator/carry_1_21.py", "ck3_save_migrator/rules/to_1_21.py",
           "ck3_save_migrator/rules/repair_1_21.py", "ck3_save_migrator/rules/to_1_20.py"}


def changed_files() -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", "HEAD"], capture_output=True, text=True, check=False).stdout
    new = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], capture_output=True, text=True,
                         check=False).stdout
    return [ln.strip().replace("\\", "/") for ln in (out + new).splitlines() if ln.strip()]


def _hits(f: str, src: str) -> bool:
    return f == src or (src.endswith(("/", "-")) and f.startswith(src))


def suggest(files: list[str]) -> tuple[list[str], list[str]]:
    """(slow test files that directly cover ``files``, slow test files to choose from because a file holding
    several behaviours changed). A slow test file that itself changed is direct."""
    direct, choose = set(), set()
    for f in files:
        if f in COVERS:
            direct.add(f)
        for test, (_what, sources) in COVERS.items():
            for src in sources:
                if _hits(f, src):
                    (choose if src in SEVERAL else direct).add(test)
    choose -= direct
    return [t for t in SLOW_FILES if t in direct], [t for t in SLOW_FILES if t in choose]


def main(argv: list[str]) -> int:
    if argv[:1] == ["--table"]:
        for test, (what, sources) in COVERS.items():
            print(f"{test}\n    covers: {what}\n    direct: {', '.join(sources)}")
        return 0
    files = [a.replace("\\", "/") for a in argv] or changed_files()
    direct, choose = suggest(files)
    print('python -m pytest -q -m "not slow"')
    if direct:
        print(f"python -m pytest -q -m slow {' '.join(direct)}")
    for t in choose:
        print(f"# a file with several behaviours changed: run {t} only if the change touches {COVERS[t][0]}")
    if not direct and not choose:
        print("# no slow test covers these files directly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
