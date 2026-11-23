"""Read-only inventory of private/data/runs (2026-11-22, djdarcy's request via the director): every autosave-guard file
and every other file over 100 MB, each with its sha256, so duplicates are told by content and not by name or size.

Nothing is moved, copied or deleted. Writes one JSON file (the path given, default
private/data/inventory/runs_inventory.json) and prints a summary:

    python -I tests/one-offs/guard_inventory.py [out.json]

For each file: path (relative to the runs folder), kind ("guard" when it sits under an autosave-guard folder, else
"large"), size, mtime, sha256. The summary counts distinct sha256 values and their total size, per kind.
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "private" / "data" / "runs"
LARGE = 100_000_000


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "private" / "data" / "inventory" / "runs_inventory.json"
    rows, t0 = [], time.time()
    for dirpath, _dirs, files in os.walk(RUNS):
        guard = "autosave-guard" in Path(dirpath).parts
        for name in files:
            p = Path(dirpath) / name
            st = p.stat()
            if not guard and st.st_size < LARGE:
                continue
            rows.append({"path": str(p.relative_to(RUNS)), "kind": "guard" if guard else "large",
                         "size": st.st_size, "mtime": st.st_mtime, "sha256": sha256(p)})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    for kind in ("guard", "large"):
        k = [r for r in rows if r["kind"] == kind]
        distinct = {r["sha256"]: r["size"] for r in k}
        print(f"{kind}: {len(k)} files, {sum(r['size'] for r in k) / 1e9:.1f} GB; "
              f"{len(distinct)} distinct by sha256, {sum(distinct.values()) / 1e9:.2f} GB")
    both = {r["sha256"] for r in rows if r["kind"] == "guard"} & {r["sha256"] for r in rows if r["kind"] == "large"}
    print(f"guard contents also present as a large file elsewhere: {len(both)}")
    print(f"wrote {out} in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
