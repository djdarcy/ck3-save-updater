"""E10, S1 (goal 2026-11-21__15-06-39): split the "culture trigger [ Failed context switch ]" errors in a soak's
error.log by type (the scope the failing script reads: a character, or a county/province) and by time (wall-clock
minute since the first error, which at a fixed speed is game time).

Each culture-trigger line is followed within a few lines by one naming the script, "(<name>)". The name is
classified by keyword; anything unclassified is listed, never guessed.

Prediction (written before the run, from the design): the character share is about 85% of ours, and both types
start at full rate in the first minute (a state the save loads with).

Usage: python -I tests/one-offs/thinking/e10_split.py <error.log> [<error.log> ...]
"""
import collections
import re
import sys

CHAR = ("courtier", "child", "court_position", "councillor", "east_asian", "birthday", "personality", "character",
        "guest", "spouse", "heir", "knight", "commander", "education", "lifestyle", "promote_culture")
COUNTY = ("outbreak", "building", "county", "province", "duchy", "holding", "barony", "epidemic", "development",
          "district", "settlement")
STAMP = re.compile(r"^\[(\d\d):(\d\d):(\d\d)\]")
NAME = re.compile(r"\(([a-z_0-9:]+)\)")


def kind(name):
    n = name.lower()
    if any(k in n for k in CHAR):
        return "character"
    if any(k in n for k in COUNTY):
        return "county"
    return "unclassified"


def main(paths):
    for p in paths:
        lines = open(p, encoding="utf-8", errors="ignore").read().splitlines()
        types, names, minute = collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter)
        unclassified = collections.Counter()
        chains = collections.Counter()
        t0 = None
        for i, ln in enumerate(lines):
            if "culture trigger [ Failed context switch" not in ln:
                continue
            # the stamp is on the "Script system error!" line just before; the error line names the scope chain
            s = STAMP.match(ln) or (STAMP.match(lines[i - 1]) if i else None)
            t = int(s.group(1)) * 3600 + int(s.group(2)) * 60 + int(s.group(3)) if s else None
            chain = re.search(r"Error:\s*(\S*?)\s*culture trigger", ln)
            chains[chain.group(1) if chain and chain.group(1) else "(bare)"] += 1
            if t is not None and t0 is None:
                t0 = t
            name = next((m.group(1) for m in (NAME.search(x) for x in lines[i + 1:i + 7]) if m), "?")
            k = kind(name)
            types[k] += 1
            names[(k, name)] += 1
            if k == "unclassified":
                unclassified[name] += 1
            if t is not None:
                minute[(t - t0) // 60][k] += 1
        total = sum(types.values())
        print(f"== {p}\n   total {total}: " + ", ".join(f"{k} {v} ({100 * v / max(1, total):.0f}%)" for k, v in types.most_common()))
        print("   by minute since the first error (character / county / unclassified):")
        for m in sorted(minute):
            c = minute[m]
            print(f"     min {m:>2}: {c['character']:>5} / {c['county']:>5} / {c['unclassified']:>5}")
        print("   by scope chain (the error's own words):", chains.most_common(12))
        print("   top scripts:", [(f"{k}:{n}", v) for (k, n), v in names.most_common(14)])
        if unclassified:
            print("   UNCLASSIFIED:", unclassified.most_common(12))


if __name__ == "__main__":
    main(sys.argv[1:])
