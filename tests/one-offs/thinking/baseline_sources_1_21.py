"""Which 1.21 buildings, terrains and modifiers add to a province's settlement-size baseline, and by how much?

The lead's read 1 (2026-11-28) for the director's lost-buildings design. In 1.21 a province's size trends toward a
baseline: NProvince DEFAULT_PROVINCE_SIZE_BASELINE (150) plus every standing `province_size_baseline_add` (and, on a
county capital, `county_capital_province_size_baseline_add`). The level is the size in hundreds (cutoffs 0, 100, ...,
1000), and the level's own modifier gives district slots (province_size_level_N: district_slot_add).

This walks every definition in the given folders of the installed game (by gamediff's tokenizer: comments dropped,
strings whole) and, inside each, every nested block, and lists each baseline add with the chain of block names that
leads to it (so a building's `province_modifier` is told from its `county_modifier`, and a conditional block is
visible), its raw value, and that value resolved through the game's numeric script values.

PREDICTION: villages subtract (province_size_penalty_tier_N), manors and walls add little, ports add (coastal);
terrain adds 10 to 40; county capital +30 (common/modifiers/00_province_modifiers.txt).
CONTROL: the per-level stabilization modifier must show as +50 (district_values.txt), a value read by hand.

Read-only: reads the game folder, writes one TSV.

Usage: python -I tests/one-offs/thinking/baseline_sources_1_21.py <out.tsv> [game folder]
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ck3_save_migrator.gamediff import entries, tokens  # noqa: E402

GAME = Path(sys.argv[2] if len(sys.argv) > 2 else r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
FOLDERS = ["common/buildings", "common/terrain_types", "common/modifiers", "common/doctrines", "common/laws",
           "common/culture/traditions", "common/culture/innovations", "common/governments", "common/on_action",
           "common/scripted_effects", "common/epidemics", "events"]
KEYS = {b"province_size_baseline_add", b"county_capital_province_size_baseline_add"}
NUM = re.compile(r"^-?\d+(\.\d+)?$")


def script_values() -> dict[str, float]:
    """name -> number, for the numeric one-line script values (``province_size_tier_3 = 30``)."""
    out = {}
    for f in (GAME / "common/script_values").rglob("*.txt"):
        for m in re.finditer(r"^([A-Za-z_][\w]*)\s*=\s*(-?\d+(?:\.\d+)?)\s*(?:#.*)?$",
                             f.read_text(encoding="utf-8-sig", errors="replace"), re.M):
            out[m.group(1)] = float(m.group(2))
    return out


def walk(toks, start, end, chain, hits):
    for key, v, j in entries(toks, start, end):
        if toks[v] == b"{":
            walk(toks, v + 1, j, chain + [key.decode("utf-8", "replace")], hits)   # j is the closing "}" itself
        elif key in KEYS:
            hits.append((chain, key.decode(), toks[v].decode("utf-8", "replace")))


def main():
    out = Path(sys.argv[1])
    sv = script_values()
    rows = []
    for folder in FOLDERS:
        for f in sorted((GAME / folder).rglob("*.txt")):
            toks = tokens(f.read_bytes())
            for key, v, j in entries(toks):
                if toks[v] != b"{":
                    continue
                hits = []
                walk(toks, v + 1, j, [], hits)
                for chain, kind, raw in hits:
                    val = float(raw) if NUM.match(raw) else sv.get(raw)
                    rows.append((folder, f.relative_to(GAME).as_posix(), key.decode("utf-8", "replace"),
                                 "/".join(chain), kind, raw, "" if val is None else f"{val:g}"))
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("folder\tfile\tdefinition\tblock\tkind\traw\tvalue\n")
        for r in rows:
            fh.write("\t".join(r) + "\n")
    unresolved = sorted({r[5] for r in rows if not r[6]})
    print(f"{len(rows)} baseline adds in {len({(r[1], r[2]) for r in rows})} definitions; written {out}")
    print("unresolved values:", unresolved[:20])
    stab = [r for r in rows if r[2] == "province_size_level_1_stabilization_modifier"]
    print("control (level-1 stabilization):", stab)


if __name__ == "__main__":
    main()
