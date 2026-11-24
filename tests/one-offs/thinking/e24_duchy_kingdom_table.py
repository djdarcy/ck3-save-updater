"""E24: the duchies whose de jure kingdom in our output differs from a fresh game of the target version, as a table for
djdarcy (the director, 2026-11-23): each duchy, its kingdom now and in the fresh game, who holds each kingdom (the
player, a realm vassal, someone outside, nobody), and whether moving the duchy would move de jure land into or out of
the player's realm. Also whether the 1.8 original had it so (the campaign's own) or our step set it.

Run: python -I tests/one-offs/thinking/e24_duchy_kingdom_table.py <output> <fresh reference> <the 1.8 original>

Read-only; prints a markdown table.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b4b_new_county_parents import liege_of  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402


def main(out_p, fresh_p, orig_p):
    out, fresh, orig = liege_of(out_p), liege_of(fresh_p), liege_of(orig_p)
    L = Land(read_save(out_p).gamestate)
    realm = L.realm()

    def side(k):
        if not k or k not in L.by_key and k.encode() not in L.by_key:
            return "absent"
        h = L.holder_of(k.encode())
        if h is None:
            return "nobody"
        return "the player" if h == L.player else ("realm" if h in realm else "outside")

    rows = [(d, out[d], fresh[d]) for d in sorted(out) if d.startswith("d_") and d in fresh and out[d] != fresh[d]]
    print("| duchy | kingdom now | held by | fresh game's kingdom | held by | the realm's de jure land if moved | source |")
    print("|---|---|---|---|---|---|---|")
    for d, now, fr in rows:
        a, b = side(now), side(fr)
        inside = {"the player", "realm"}
        effect = ("leaves the realm's kingdoms" if a in inside and b not in inside else
                  "joins the realm's kingdoms" if a not in inside and b in inside else "no change across the realm")
        src = "campaign (1.8 original agrees)" if orig.get(d) == now else "ours (renamed by R15)"
        print(f"| {d} | {now} | {a} | {fr} | {b} | {effect} | {src} |")
    print(f"\n{len(rows)} duchies")


if __name__ == "__main__":
    main(*sys.argv[1:4])
