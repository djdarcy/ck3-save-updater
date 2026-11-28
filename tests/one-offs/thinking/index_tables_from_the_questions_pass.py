"""Write the two committed tables the one-offs index is built from, from the questions pass (2026-11-27).

The pass's table (private/data/tools-worker/questions/one-off-questions.tsv: one row per script, its question, group,
already-answered-by and acts) is in the gitignored data folder; the index must build from files the repository holds.
So this copies it, with the rows for the scripts added since, to tests/one-offs/INDEX-questions.tsv, and writes the
pass note's step-5 table (one row per group: the kind of question, the verdict, where the answer lives) to
tests/one-offs/INDEX-groups.tsv, with the homes the tooling goal has since built.

A generation, not an edit: run once, read the two files, commit them. Read-only on everything else.

Usage: python -I tests/one-offs/thinking/index_tables_from_the_questions_pass.py
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PASS = ROOT / "private/data/tools-worker/questions/one-off-questions.tsv"
NOTE = ROOT / "private/claude/notes/meta/2026-11-27__01-20-31__claude_the-questions-pass-what-each-one-off-asks-and-where-its-answer-lives.md"
OUT_Q = ROOT / "tests/one-offs/INDEX-questions.tsv"
OUT_G = ROOT / "tests/one-offs/INDEX-groups.tsv"

KINDS = {"1": "compare things across saves", "2": "is one save well-formed", "3": "what the game or the tool says",
         "4": "make a save with one thing changed", "5": "is our own code right and fast",
         "6": "the record of an investigation"}

ADDED = [   # path, question, group, answered by, acts
    ("tests/one-offs/_template.py", "(the template for a new probe: copy it, and write its question here)",
     "the package's own code, rules and packaging", "", ""),
    ("tests/one-offs/launch_old_ck3.py", "Make/Do: start the old game (CK3 1.20.1.2) beside the current one, to look at "
     "1.20 saves.", "drive the game", "", "yes"),
    ("tests/one-offs/thinking/databases_known_answer.py", "Does the databases tool count what the director's script "
     "counted, and does an independent count agree?", "two readers or implementations agree", "databases", ""),
    ("tests/one-offs/thinking/lint_check_known_answer.py", "Does lint --check give the same findings as the full lint "
     "for the checks it names, and is the full lint unchanged?", "two readers or implementations agree", "lint", ""),
    ("tests/one-offs/thinking/logs_known_answer.py", "Does the logs tool fold and compare as errorlog_families.py did, "
     "on real logs?", "two readers or implementations agree", "logs", ""),
    ("tests/one-offs/thinking/redgreen_lists_from_scripts.py", "Make/Do: turn the red-green one-offs' mutant tables "
     "into mutant lists for the harness.", "red-green mutant runs", "the red-green harness", "yes"),
    ("tests/one-offs/thinking/settlement-poc/arena_consumer_count.py", "How many counties does the general arena "
     "consumer change, and how?", "who gets a re-cut county (the settlement rule)", "", ""),
    ("tests/one-offs/thinking/index_tables_from_the_questions_pass.py", "Make/Do: write the two tables the one-offs "
     "index is built from.", "the package's own code, rules and packaging", "", "yes"),
]

# homes built by the tooling goal of 2026-11-27, replacing the note's "build" and "extend" entries
BUILT = {
    "red-green mutant runs": ("built", "tests/harness/redgreen.py and one mutant list per audit in tests/harness/mutants/"),
    "a save's structure and internal references": ("built", "ck3update lint (--check NAME runs one check)"),
    "databases and field counts across saves": ("built", "tools run databases"),
    "cultures and innovations": ("built", "tools run record --kind culture_manager/cultures --join culture_template,name"),
    "faiths, rites and doctrines": ("built", "tools run record --kind religion/faiths (or the save's faith database)"),
    "schemes across the update and the game's load": ("built", "tools run record --kind schemes/active"),
    "where an entry came from": ("built", "tools run record (one entry, or --kind for a database)"),
    "error.log families": ("built", "tools run logs"),
    "the game's own listing against our reading": ("built", "tools run logs --listing TAG"),
    "realm membership": ("built", "tools run holders --realm"),
    "de jure title tree against the current game": ("built", "tools run holders --dejure"),
    "counties the game creates at the 1.21 conversion": ("built", "tools run holders --created"),
    "removed titles and their successors": ("built", "tools run holders --removed"),
    "capitals and baronies of a county": ("built", "tools run holders --capitals"),
}


def main():
    rows = list(csv.DictReader(PASS.open(encoding="utf-8"), delimiter="\t"))
    have = {r["path"] for r in rows}
    for p, q, g, by, acts in ADDED:
        if p not in have:
            rows.append({"path": p, "question": q, "group": g, "already answered by": by, "acts": acts})
    rows.sort(key=lambda r: r["path"])
    with OUT_Q.open("w", encoding="utf-8", newline="\n") as f:
        f.write("path\tquestion\tgroup\tanswered by\tacts\n")
        for r in rows:
            f.write("\t".join(r[k].replace("\t", " ") for k in ("path", "question", "group", "already answered by",
                                                                 "acts")) + "\n")
    groups = []
    full = sorted({r["group"] for r in rows})
    for line in NOTE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| (\d+) \| (.+?) \| (\d+) \| (\d+) \| ([\d, ]+) \| (.+?) \| ?(.*?) ?\|$", line)
        if m:
            name, kinds, verdict, home = m.group(2), m.group(5), m.group(6), m.group(7)
            # the note's table shortens some names ("file housekeeping"): take the one full name it begins
            starts = [g for g in full if g == name or g.startswith(name + " ")]
            name = starts[0] if len(starts) == 1 else name
            kind = "; ".join(KINDS[k.strip()] for k in kinds.split(","))
            verdict, home = BUILT.get(name, (verdict, home))
            groups.append((name, kind, verdict, home))
    with OUT_G.open("w", encoding="utf-8", newline="\n") as f:
        f.write("group\tkind\tverdict\thome\n")
        for g in sorted(groups):
            f.write("\t".join(x.replace("\t", " ") for x in g) + "\n")
    print(f"{OUT_Q.name}: {len(rows)} scripts; {OUT_G.name}: {len(groups)} groups")
    known = {g[0] for g in groups}
    print("groups used by a script but not in the table:", sorted({r["group"] for r in rows} - known))


if __name__ == "__main__":
    main()
