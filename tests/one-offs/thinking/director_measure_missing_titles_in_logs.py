"""Do the game's logs ever complain about a title the migrated save lacks?

Question: 29 titles a fresh 1.21 game has (35 with the held ones) are missing from a migrated save and are named
by the game's scripts. Does the game log an error about any of them, at load or over years of play?

Method, read-only:
  1. take the title names from lint's JSON findings (argv[1]);
  2. for each name, print every script line in the game's files that names it (file, line, text), so a reader
     can see when that script runs;
  3. search every run's logs (error.log, game.log, debug.log) under private/data/runs for each name, and for
     the game's own wording for a missing title in a script.
Known-answer case: `d_knights_hospitaller` is a title name that scripts use and the save has after load; the
search must find script lines naming it (step 2 works). And a string that certainly occurs in every error.log
("Error") must be found in every run that has one (step 3 reads the files it claims to read).

Run: python -I <this file> <lint.json> <game dir> <runs dir>
"""
import collections
import json
import os
import re
import sys

lint_json, game, runs = sys.argv[1], sys.argv[2], sys.argv[3]
found = json.load(open(lint_json, encoding="utf-8"))


def walk(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)
    elif isinstance(o, str):
        yield o


names = set()
for s in walk(found):
    for m in re.finditer(r"\b([cdkeh]_(?:merchant|nf)_[A-Za-z0-9_]+|d_napoli)\b", s):
        names.add(m.group(1))
names = sorted(names)
print(f"title names taken from lint's findings: {len(names)}")
known = "d_knights_hospitaller"

# --- step 2: the script lines that name each title
hits = collections.defaultdict(list)
scanned = 0
pat = re.compile(r"\b(" + "|".join(map(re.escape, names + [known])) + r")\b")
for sub in ("common", "events", "history", "gfx", "gui"):
    for root, _dirs, files in os.walk(os.path.join(game, sub)):
        rel = os.path.relpath(root, game).replace("\\", "/")
        if rel.startswith("common/landed_titles"):
            continue
        for f in files:
            if not f.endswith((".txt", ".gui")):
                continue
            scanned += 1
            p = os.path.join(root, f)
            try:
                for n, line in enumerate(open(p, encoding="utf-8-sig", errors="replace"), 1):
                    for m in pat.finditer(line):
                        hits[m.group(1)].append((rel + "/" + f, n, line.strip()[:150]))
            except OSError as e:
                print("UNREADABLE", p, e)
print(f"script files scanned: {scanned}; known-answer {known}: {len(hits[known])} line(s) (must be > 0)")
by_file = collections.Counter()
named = [n for n in names if hits[n]]
for n in named:
    for f, _ln, _t in hits[n]:
        by_file[f] += 1
print(f"names with at least one script line: {len(named)} of {len(names)}")
print("lines per file:")
for f, c in by_file.most_common():
    print(f"  {c:4}  {f}")
print("one example line per file:")
seen = set()
for n in named:
    for f, ln, t in hits[n]:
        if f not in seen:
            seen.add(f)
            print(f"  {f}:{ln}: {t}")

# --- step 3: the logs
logs = []
for root, _dirs, files in os.walk(runs):
    for f in files:
        if f in ("error.log", "game.log", "debug.log"):
            logs.append(os.path.join(root, f))
print(f"\nlog files found: {len(logs)} in {len({os.path.dirname(os.path.dirname(p)) for p in logs})} run folder(s)")
name_pat = re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\b")
family_pat = re.compile(r"\b[cdkeh]_(?:merchant|nf)_[A-Za-z0-9_]+")
generic = re.compile(r"(Failed to find title|Unknown title|Invalid title|title:\S+ .*does not exist|"
                     r"is not a valid title|Could not find title|landed title .* not found)", re.I)
per = collections.Counter()
examples = collections.defaultdict(list)
read, with_error_word, unreadable = 0, 0, 0
for p in logs:
    try:
        text = open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        unreadable += 1
        continue
    read += 1
    if os.path.basename(p) == "error.log" and "rror" in text:
        with_error_word += 1
    for label, rx in (("a missing title by name", name_pat), ("any merchant/noble-family title", family_pat),
                      ("the game's missing-title wording", generic)):
        ms = list(rx.finditer(text))
        if ms:
            per[(label, os.path.basename(p))] += len(ms)
            if len(examples[label]) < 6:
                m = ms[0]
                a = text.rfind("\n", 0, m.start()) + 1
                b = text.find("\n", m.end())
                run = os.path.basename(os.path.dirname(os.path.dirname(p)))
                examples[label].append(f"{run}: {text[a:b][:230]}")
n_err = sum(1 for p in logs if os.path.basename(p) == "error.log")
print(f"logs read: {read}; unreadable: {unreadable}; error.log files: {n_err}, of which contain 'rror': {with_error_word}")
for (label, f), c in sorted(per.items()):
    print(f"  {c:6}  {label}  in {f}")
if not per:
    print("  0 matches of any kind")
for label, ex in examples.items():
    print(f"examples, {label}:")
    for e in ex:
        print("   ", e)
