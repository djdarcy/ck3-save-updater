"""X4 (2026-11-22): write `needs = [...]` into each built-in rule's patch.toml, from the three lists that plan.py held
(NEEDS_REFERENCE, NEEDS_WITNESS, NEEDS_OLD_GAME), with R51 corrected to "reference_or_source" (it runs with
--source-reference alone: rules/repair_1_21.py, r51's first lines). One line after each file's `requires` line;
a file without exactly one `requires` line, or with a `needs` line already, stops the script before anything is
written.

    python -I tests/one-offs/x4_write_needs.py
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "ck3_save_migrator" / "packs"
REFERENCE = ("R8", "R10", "R9", "R12", "R14", "R16", "R17", "R34", "R36", "R38", "R40", "R47", "R49", "R50", "R52")
WITNESS = ("R35", "R36", "R37", "R44", "R45", "R46", "R42")
OLD_GAME = ("R15",)
SOURCE = ("R51",)


def needs_of(rid):
    out = []
    if rid in REFERENCE:
        out.append("reference")
    if rid in SOURCE:
        out.append("reference_or_source")
    if rid in WITNESS:
        out.append("witness")
    if rid in OLD_GAME:
        out.append("old_game")
    return out


ids = sorted(set(REFERENCE + WITNESS + OLD_GAME + SOURCE), key=lambda r: int(r[1:]))
plan = []
for rid in ids:
    files = list(ROOT.glob(f"*/{rid}-*/patch.toml"))
    assert len(files) == 1, (rid, files)
    text = files[0].read_text(encoding="utf-8")
    lines = text.split("\n")
    at = [i for i, ln in enumerate(lines) if ln.startswith("requires")]
    assert len(at) == 1, (rid, at)
    assert not any(ln.startswith("needs") for ln in lines), rid
    line = "needs = [" + ", ".join(f'"{n}"' for n in needs_of(rid)) + "]"
    lines.insert(at[0] + 1, line)
    plan.append((files[0], "\n".join(lines), line))
for f, new, line in plan:
    f.write_bytes(new.encode("utf-8"))
    print(f.parent.name, line)
print(len(plan), "files")
