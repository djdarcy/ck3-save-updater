"""P2: write one distribution route, in the game's own shape, into a COPY of a save the game wrote (goal
2026-12-04__05-08-49, S4; the buildings design's addendum D). A probe, never shipped: it answers whether the game
keeps a route it did not create.

    python -I -X utf8 tests/one-offs/thinking/asset-set/probe_route_written.py --build <at-load save> <one-month save> <out.ck3>
    python -I -X utf8 tests/one-offs/thinking/asset-set/probe_route_written.py --read <a save>

--build reads the route the game's logic made for the player's ruler in the one-month save (owner 50822), and writes
the same route into the at-load save's bytes in the three places the game records one: the ``trade_routes`` database,
the source market's ``trade_routes`` list, and the owner's ``landed_data`` list. Its transactions and variables are
left out (the game computes them), and nothing else is touched. The input is never written; the output must not exist.
--read lists every route of that owner in a save, with what it sells.

PREDICTION and what would falsify it: private/data/probe/route_written/PREDICTION.txt, written before the build.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator.savefile import read_save, sha256, write_save  # noqa: E402

OWNER = 50822
SPLIT = re.compile(rb"\n\t\t(?=\d+=\{\n\t\t\towner)")


def routes(g: bytes) -> list[bytes]:
    i = g.find(b"\ntrade_routes={")
    return SPLIT.split(g[i:g.find(b"\n}\n", i)])[1:]


def read(path: Path) -> int:
    g = read_save(path).gamestate
    mine = [r for r in routes(g) if re.match(rb"\d+=\{\n\t\t\towner=%d\n" % OWNER, r)]
    print(f"{path.name}: {len(routes(g))} routes, {len(mine)} of owner {OWNER}")
    for r in mine:
        head = r[:r.find(b"transactions=")] if b"transactions=" in r else r
        print("  " + " ".join(head.decode().split())[:300])
        for mk, good, amount in re.findall(rb"trade_market=(\d+)\s+trade_good=(\w+)\s+type=sell\s+amount=([\d.]+)", r):
            print(f"    sells {amount.decode()} {good.decode()} into market {mk.decode()}")
    return 0


def build(at_load: Path, one_month: Path, out: Path) -> int:
    model = next(r for r in routes(read_save(one_month).gamestate)
                 if re.match(rb"\d+=\{\n\t\t\towner=%d\n" % OWNER, r))
    fields = {k: re.search(rb"\n\t\t\t%s=([^\n]*)" % k, model).group(1)
              for k in (b"mode", b"path", b"trade_goods", b"trade_markets", b"roads")}
    source = int(fields[b"trade_markets"].strip(b"{} ").split()[1])       # the game lists it on the second market
    save = read_save(at_load)
    g = save.gamestate
    before = sha256(at_load.read_bytes())
    date = re.search(rb"\ndate=([\d.]+)", g).group(1)
    assert not routes(g), "the at-load save already has routes"
    record = (b"\n\t\t0={\n\t\t\towner=%d\n\t\t\tmode=%s\n\t\t\tcreated=%s\n\t\t\tpath=%s\n\t\t\ttrade_goods=%s\n"
              b"\t\t\ttrade_markets=%s\n\t\t\troads=%s\n\t\t}"
              % (OWNER, fields[b"mode"], date, fields[b"path"], fields[b"trade_goods"], fields[b"trade_markets"],
                 fields[b"roads"]))
    ep = gs.EditPass()
    # 1. the database: after "database={"
    i = g.find(b"\ntrade_routes={")
    at = g.find(b"database={", i) + len(b"database={")
    ep.add(gs.Edit(at, at, record, "P2", "the route's record"))
    # 2. the source market's list: after its titles line
    mi = g.find(b"\ntrade_markets={")
    m = re.search(rb"\n\t\t%d=\{\n\t\t\tlocation=\d+\n\t\t\tduchy=\d+\n\t\t\ttitles=\{[^}]*\}\n" % source, g[mi:])
    assert m and b"trade_routes" not in g[mi + m.end():mi + m.end() + 30], "the source market's record is not as read"
    at = mi + m.end()
    ep.add(gs.Edit(at, at, b"\t\t\ttrade_routes={ 0 }\n", "P2", "the source market's list"))
    # 3. the owner's list: after barter_goods in landed_data
    e = next(e for e in gs.iter_entries(g, *gs.locate(g, "living").body) if e.key == str(OWNER).encode())
    body = g[e.open:e.close]
    assert b"trade_routes=" not in body, "the owner already lists routes"
    b = re.search(rb"\n\t\tbarter_goods=\{\n\t\t\}\n", body)
    assert b, "the owner's barter_goods is not as read"
    at = e.open + b.end()
    ep.add(gs.Edit(at, at, b"\t\ttrade_routes={ 0 }\n", "P2", "the owner's list"))
    new = ep.apply(g)
    save.set_gamestate(new)
    write_save(save, out)
    assert sha256(at_load.read_bytes()) == before, "the input changed"
    print(f"wrote {out} ({out.stat().st_size:,} bytes); 3 edits, {len(new) - len(g):+d} bytes; the input unchanged")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(read(Path(a[1])) if a[0] == "--read" else build(Path(a[1]), Path(a[2]), Path(a[3])))
