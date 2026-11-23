"""The post-E10 goal's S3 measurement (read-only): new duchies, the redrawn-border counties, realm land outside the
realm, and realm counties now de jure in a duchy outside the realm (goal 2026-11-22__13-02-34, S3; djdarcy's rules of
2026-11-22 12:07-12:58, HOLD 23:16).

Usage:
  python -I tests/one-offs/s3_measure.py <1.8 save> <tool output> <fresh 1.21> <fresh 1.20>

  (The consolidate goal's X9: this copy reads titles through the package's TitleView and serves B1 and B4's checks;
  tests/one-offs/thinking/s3_measure.py is the record of the run of 2026-11-22, with its own reader.)

  - the 1.8 save: the founding campaign's original (read only); "before" for every table, since the player's
    campaign is the 1.8 one (djdarcy: titles "that existed in 1.8");
  - the tool output: `update` of the 1.8 save for a 1.21 game (to_1_20, stamped 1.20.1.2, then the to_1_21 pack),
    before the game's own conversion;
  - the fresh 1.21 and 1.20 saves: new games at the same date. A new duchy the fresh 1.20 game has came in through
    R14 (the 1.20 map); one only the fresh 1.21 game has, through R50.

First run (on v17, a 1.20 output from before the 1.20 side's steppe fix) gave 60 redrawn counties against the 39 of the
game-converted R50 save; 38 of the difference were steppe counties v17 still held in 1.20's duchies. Hence the route
from 1.8 with the current tool.

"Realm" is the player's realm: every title whose de facto liege chain ends at a title the player holds (the player is
`played_character`'s character). A county is in the realm if it is; a character is if any title he holds is.
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ck3_save_migrator import gamestate as gs  # noqa: E402
from ck3_save_migrator import translate as T  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.transplant import WINDOW_PLANNERS, TitleView  # noqa: E402

_KEY = re.compile(rb'(?m)^\t(?:[^\n]*\t)?key="?([\w-]+)')


class Save:
    def __init__(self, path: str, label: str):
        self.label = label
        g = read_save(path).gamestate
        self.t: dict[str, dict] = {}            # key -> {holder, df, dj} (df/dj as keys)
        id_key: dict[str, str] = {}
        raw: dict[str, dict] = {}
        # the package's title view (the consolidate goal's X1) reads holder and both lieges, in the planners' window
        # (the view takes a byte count, not "the whole entry"; no title holds its own fields past 4,096 bytes, HOLD's
        # item 9, and this copy's output was checked identical to the whole-entry original); the key stays this
        # probe's own read, since the view has none (X9)
        ents = dict(T.entries(g, "landed_titles/landed_titles"))
        view = TitleView(g, ents, window=WINDOW_PLANNERS)
        s = lambda v: str(v) if v is not None else None      # noqa: E731
        for i, e in ents.items():
            k = _KEY.search(g[e.open:e.close])
            if not k:
                continue
            key = k.group(1).decode()
            id_key[str(i)] = key
            raw[key] = {"holder": s(view.holder(i)), "de_facto_liege": s(view.de_facto(i)),
                        "de_jure_liege": s(view.de_jure(i))}
        for key, r in raw.items():
            self.t[key] = {"holder": r["holder"], "df": id_key.get(r["de_facto_liege"] or ""),
                           "dj": id_key.get(r["de_jure_liege"] or "")}
        self.id_key = id_key
        m = re.search(rb"(?m)^played_character=\{[^}]*?\n\tcharacter=(\d+)", g)
        self.player = m.group(1).decode() if m else None
        self.names = {}
        self.claims: list[tuple[str, str | None]] = []           # (character, claimed title key, or None: no title=)
        for e in gs.iter_entries(g, *gs.locate(g, "living").body):
            if e.key:
                n = re.search(rb'\n\tfirst_name="([^"]*)"', g[e.open:min(e.close, e.open + 400)])
                self.names[e.key.decode()] = n.group(1).decode() if n else "?"
                body = g[e.open:e.close]
                i = body.find(b"\n\t\tclaim={")
                if i >= 0:
                    j, depth = body.index(b"{", i), 0
                    for k in range(j, len(body)):
                        depth += {123: 1, 125: -1}.get(body[k], 0)
                        if depth == 0:
                            break
                    for blk in re.findall(rb"\{([^{}]*)\}", body[j + 1:k]):
                        t = re.search(rb"title=(\d+)", blk)
                        self.claims.append((e.key.decode(), id_key.get(t.group(1).decode(), "?" + t.group(1).decode())
                                            if t else None))
        self.held_by = collections.defaultdict(list)
        for key, r in self.t.items():
            if r["holder"]:
                self.held_by[r["holder"]].append(key)
        self.tops = {self.top(k) for k in self.held_by.get(self.player, [])}

    def top(self, key: str) -> str:
        seen = set()
        while key and key not in seen:
            seen.add(key)
            up = self.t.get(key, {}).get("df")
            if not up:
                return key
            key = up
        return key

    def in_chain(self, key: str) -> bool:
        return key in self.t and self.top(key) in self.tops

    def in_realm(self, key: str) -> bool:
        """In the realm by its de facto chain, or because the holder of the chain's top is in the realm through
        another title. The game leaves `de_facto_liege` off many vassal-held counties (a fresh 1.21 save: 2,312 of
        3,557 held counties), so the realm follows the holder (track row E15). The first version of this script used
        the chain alone and read 9 baronies under 4 new realm counties as outside the realm."""
        if self.in_chain(key):
            return True
        top = self.top(key) if key in self.t else None
        h = self.t.get(top, {}).get("holder") if top else None
        return bool(h) and any(self.in_chain(k) for k in self.held_by.get(h, []))

    def char_in_realm(self, ch: str | None) -> bool:
        return bool(ch) and any(self.in_realm(k) for k in self.held_by.get(ch, []))

    def counties_of(self, duchy: str) -> list[str]:
        return sorted(k for k, r in self.t.items() if k.startswith("c_") and r["dj"] == duchy)

    def who(self, ch: str | None) -> str:
        if not ch:
            return "unheld"
        return f"{self.names.get(ch, '?')} ({ch}{', realm' if self.char_in_realm(ch) else ''})"


def duchies(s: Save) -> set[str]:
    return {k for k in s.t if k.startswith("d_")}


def new_duchy_table(before: Save, after: Save, which: str) -> list[dict]:
    rows = []
    for d in sorted(duchies(after) - duchies(before)):
        cs = after.counties_of(d)
        if not cs:
            continue
        olds = collections.Counter(before.t[c]["dj"] for c in cs if c in before.t)
        realm_dukes = []
        for od in olds:
            h = before.t.get(od, {}).get("holder")
            if od and h and before.char_in_realm(h):
                covered = all(before.t.get(c, {}).get("dj") == od for c in cs if c in before.t)
                held_all = all(before.char_in_realm(before.t[c]["holder"]) and
                               before.top(c) == before.top(od) for c in cs if c in before.t)
                realm_dukes.append((od, h, covered, held_all))
        c_dejure = [x for x in realm_dukes if x[2]]
        c_held = [x for x in realm_dukes if x[3]]
        case = "default (unheld)"
        if c_dejure or c_held:
            case = "c" if c_dejure and c_held else ("c (de jure reading only)" if c_dejure else
                                                   "c (held reading only)")
        rows.append({"which": which, "duchy": d, "counties": len(cs),
                     "in_realm": sum(after.in_realm(c) for c in cs), "old": dict(olds),
                     "old_holders": {od: before.who(before.t.get(od, {}).get("holder")) for od in olds if od},
                     "case": case, "holder_now": after.who(after.t[d]["holder"]),
                     "c_dejure": [x[0] for x in c_dejure], "c_held": [x[0] for x in c_held]})
    return rows


def main(p18: str, pout: str, pref: str, pref120: str) -> int:
    s18, out, ref, ref120 = Save(p18, "1.8"), Save(pout, "output"), Save(pref, "fresh 1.21"), Save(pref120, "1.20")
    print(f"player: 1.8 {s18.player}, output {out.player}; realm tops (output): {sorted(out.tops)}")

    print("\n== M1. New duchies (in the output, not in 1.8): R14's if the fresh 1.20 game has them, else R50's")
    rows = new_duchy_table(s18, out, "?")
    for r in rows:
        r["which"] = "R14" if r["duchy"] in ref120.t else "R50"
    for r in rows:
        print(f"  {r['which']} {r['duchy']}: {r['counties']} counties, {r['in_realm']} in the realm; old {r['old']}; "
              f"old holders {r['old_holders']}; case {r['case']}; holder now {r['holder_now']}")
    diff = [r["duchy"] for r in rows if bool(r["c_dejure"]) != bool(r["c_held"])]
    print(f"  total {len(rows)} (R50 {sum(r['which'] == 'R50' for r in rows)}, R14 "
          f"{sum(r['which'] == 'R14' for r in rows)}); case c by either reading: "
          f"{sum(r['case'] != 'default (unheld)' for r in rows)}; the two readings differ on: {diff or 'none'}")

    print("\n== M2. Counties whose de jure duchy in the output differs from the fresh 1.21 game's")
    m2 = []
    for c, r in sorted(out.t.items()):
        if c.startswith("c_") and c in ref.t and r["dj"] != ref.t[c]["dj"]:
            dest = ref.t[c]["dj"]
            dh = out.t.get(dest, {}).get("holder") if dest in out.t else None
            m2.append((c, r["dj"], dest, dest in out.t, out.in_realm(c), dh, out.char_in_realm(dh)))
    for c, camp, fresh, exists, inr, dh, dh_in in m2:
        print(f"  {c}: campaign {camp} -> fresh {fresh}{'' if exists else ' (not in the output)'}; county "
              f"{'in' if inr else 'outside'} the realm; {fresh} held by {out.who(dh)}"
              f"{'  <-- realm county into a duchy outside the realm' if inr and dh and not dh_in else ''}")
    print(f"  total {len(m2)}; realm counties among them {sum(x[4] for x in m2)}; of those, into a duchy held "
          f"outside the realm {sum(1 for x in m2 if x[4] and x[5] and not x[6])}, unheld "
          f"{sum(1 for x in m2 if x[4] and not x[5])}")

    print("\n== M3. Land held in the player's realm in 1.8 that is outside the realm, de facto, in the output")
    lost = collections.defaultdict(list)
    for b, r in s18.t.items():
        if not (b.startswith("b_") or b.startswith("c_")) or not r["holder"] or not s18.in_realm(b):
            continue
        if b not in out.t:
            lost["the title is not in the output (removed by the map)"].append(b)
        elif not out.in_realm(b):
            h = out.t[b]["holder"]
            county = out.t[b]["dj"] if b.startswith("b_") else b
            why = ("its county is new (not in 1.8)" if county and county not in s18.t else
                   "held by a character not in the 1.8 save (copied)" if h and h not in s18.names else
                   "unheld" if not h else "other (a campaign character outside the realm now)")
            lost[why].append(f"{b} -> {out.who(h)}")
    for why, items in lost.items():
        print(f"  {why}: {len(items)}")
        for it in items[:40]:
            print(f"    {it}")
    print(f"  total {sum(len(v) for v in lost.values())}")

    print("\n== M4. Realm counties (output) whose de jure duchy is held outside the realm, or unheld")
    m4 = []
    for c, r in sorted(out.t.items()):
        if c.startswith("c_") and out.in_realm(c) and r["dj"]:
            dh = out.t.get(r["dj"], {}).get("holder")
            if not out.char_in_realm(dh):
                cs = out.counties_of(r["dj"])
                m4.append((c, s18.t.get(c, {}).get("dj"), r["dj"], dh, sum(out.in_realm(x) for x in cs), len(cs)))
    for c, d18, d, dh, n_in, n in m4:
        print(f"  {c}: duchy 1.8 {d18}{'' if d18 == d else ' (changed)'}, output {d}; held by {out.who(dh)}; the "
              f"realm holds {n_in} of its {n} counties")
    changed = [x for x in m4 if x[1] != x[2]]
    print(f"  total {len(m4)} ({len(changed)} whose duchy changed since 1.8); into a held duchy "
          f"{sum(1 for x in m4 if x[3])} (changed {sum(1 for x in changed if x[3])}); into an unheld one "
          f"{sum(1 for x in m4 if not x[3])} (changed {sum(1 for x in changed if not x[3])}); of the unheld, the "
          f"realm holds more than half {sum(1 for x in m4 if not x[3] and x[4] * 2 > x[5])}")

    print("\n== M5. Realm counties (output) the realm did not hold in 1.8")
    gained = collections.defaultdict(list)
    for c, r in sorted(out.t.items()):
        if c.startswith("c_") and r["holder"] and out.in_realm(c) and not (c in s18.t and s18.in_realm(c)):
            chain_holders, k, seen = [], c, set()
            while k and k not in seen:
                seen.add(k)
                chain_holders.append(out.t.get(k, {}).get("holder"))
                k = out.t.get(k, {}).get("df")
            copied = any(h and h not in s18.names for h in chain_holders)
            why = ("new to the map (no such county in 1.8)" if c not in s18.t else
                   "held by or under a copied character (an attached ruler)" if copied else
                   "a campaign county that was outside the realm in 1.8")
            gained[why].append(f"{c} ({out.who(r['holder'])})")
    for why, items in gained.items():
        print(f"  {why}: {len(items)}")
        for it in items[:30]:
            print(f"    {it}")
    print(f"  total {sum(len(v) for v in gained.values())}")

    print("\n== M6/M7. Claims in the output")
    copied_on_campaign = [(ch, t) for ch, t in out.claims if ch not in s18.names and t and t in s18.t]
    on_realm = [(ch, t) for ch, t in copied_on_campaign if out.in_realm(t)]
    no_title = [ch for ch, t in out.claims if t is None]
    print(f"  claims {len(out.claims)} by {len({ch for ch, _ in out.claims})} characters; by copied characters (not "
          f"in the 1.8 save) on titles the 1.8 save has: {len(copied_on_campaign)} by "
          f"{len({ch for ch, _ in copied_on_campaign})} characters; of those, on realm titles: {len(on_realm)}")
    for ch, t in on_realm[:20]:
        print(f"    {out.who(ch)} claims {t} (held by {out.who(out.t[t]['holder'])})")
    print(f"  claim entries with no title=: {len(no_title)}" + (f" (e.g. {no_title[:5]})" if no_title else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:5]))
