"""Write a manifest.toml into every build folder of ck3_save_migrator/game_data/ (the data-folders move, 2026-11-24).

Each manifest says what the folder holds (``files``: globs relative to the folder), how it was obtained, and where
from. The provenance is taken from what each folder already recorded, never retyped: a gene or title table's
``source`` (its ``table.toml``, which stays as the readers' table), the measurement notes of the old
``known_titles/created_at_load.json`` (read from the commit before the move), the successor table's header, and the
field baseline's own ``game_version``. Run once; rerun to rewrite.

Run: python -I tests/one-offs/make_game_data_manifests.py
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GD = ROOT / "ck3_save_migrator" / "game_data"
sys.path.insert(0, str(ROOT))
from ck3_save_migrator.patches.model import tomllib  # noqa: E402

BEFORE = "56db3de"                      # the commit before the move, which still has created_at_load.json


def q(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def write(kind: str, build: str, files: list[str], obtained: str, source: str, script: str, extra: str = "") -> None:
    d = GD / kind / build
    body = ("# What this build folder holds and where it came from; the rule is in game_data/README.md.\n"
            f"kind = {q(kind)}\nbuild = {q(build)}\nfiles = [{', '.join(q(f) for f in files)}]\n"
            f"obtained = {q(obtained)}\nsource = {q(source)}\nscript = {q(script)}\n{extra}")
    (d / "manifest.toml").write_text(body, encoding="utf-8", newline="\n")
    print("wrote", d.relative_to(GD) / "manifest.toml")


def main() -> None:
    for b in sorted(p.name for p in (GD / "fields").iterdir() if p.is_dir()):
        v = json.loads((GD / "fields" / b / "fields.json").read_text(encoding="utf-8")).get("game_version")
        write("fields", b, ["fields.json"], "measured",
              f"a save the game wrote itself (the file's own game_version: {v}; the save was not recorded)",
              "scripts/make_field_baseline.py")
    for kind, glob, script in (("genes", "common/genes/*.txt", "scripts/gene_table.py"),
                               ("titles", "common/landed_titles/*.txt", "scripts/title_table.py")):
        for d in sorted(p for p in (GD / kind).iterdir() if p.is_dir()):
            t = d / "table.toml"
            if t.is_file():
                src = tomllib.loads(t.read_text(encoding="utf-8")).get("source", "")
                write(kind, d.name, [glob, "table.toml"], "copied, names only",
                      f"{src} (the readers' table: table.toml)", script)
            else:
                write(kind, d.name, [glob], "copied, names only",
                      "the genes the December 2022 build of Ethnicities and Portraits Expanded appended after "
                      "1.6.0's last gene; no table.toml (wired by dna.KNOWN_TAILS)", "by hand (#40, 2026-11-03)")
    write("slots", "vanilla_1.20.1.2", ["slots.json"], "measured",
          "the 1.20.1.2 reference save's provinces (building slots per province, counts only)",
          "tests/one-offs/make_slot_table.py")
    old = json.loads(subprocess.run(["git", "-C", str(ROOT), "show",
                                     f"{BEFORE}:ck3_save_migrator/known_titles/created_at_load.json"],
                                    capture_output=True, check=True).stdout)
    for line, b in (("1.20", "vanilla_1.20.1.2"), ("1.21", "vanilla_1.21.0.3")):
        m = old[line]["measured"]
        write("created_at_load", b, ["titles.txt"], "measured", m if isinstance(m, str) else json.dumps(m),
              "tests/one-offs/make_created_at_load.py",
              f"game_line = {q(line)}\n# one save's measurement: another campaign may see the game create a "
              "different set\n")
    head = (GD / "successors" / "vanilla_1.21.0" / "from_vanilla_1.20.1.2.toml").read_text(encoding="utf-8")
    first = " ".join(x.lstrip("# ").strip() for x in head.splitlines()[1:3])
    write("successors", "vanilla_1.21.0", ["from_vanilla_1.20.1.2.toml"], "kept by hand", first,
          "tests/one-offs/thinking/make_successor_table.py (first generation)")


if __name__ == "__main__":
    main()
