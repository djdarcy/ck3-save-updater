"""Where a session's command time goes: pair every Bash tool_use in a Claude Code transcript with its result and
bucket the wall time by the kind of command. Read-only; streams the file.

    python -I where_time_goes.py <transcript.jsonl> [since YYYY-MM-DD]

PREDICTION (written before the first run, 2026-11-24): probes that read a real save (one-off scripts and inline
`python -` snippets) hold more total wall time than all pytest runs together, and their median is 15 s or more
(each one pays the save read again). Game launches are few and long (minutes each).
CONTROL: `git` commands are the known-answer bucket: median under 2 s. If git shows long medians, the durations
include something else (a permission prompt, a queue) and the table is not about the commands.
CAVEATS the numbers carry: a foreground duration runs from the assistant message's stamp to the result's stamp, so
it includes any wait for a permission prompt; a background command is timed to its task notification when one is
found, and counted as "unmatched background" when not.
"""
import collections
import datetime as dt
import json
import re
import statistics
import sys

path = sys.argv[1]
since = sys.argv[2] if len(sys.argv) > 2 else "2026-11-17"

BUCKETS = [
    ("game: launch, soak, close, screenshots", r"launch_load_test|soak|game_ui|close_game|wait_for_save|ck3\.exe|console_cmd|shots|real_close|docs_guard"),
    ("pytest: fast set (not slow)", r"pytest.*not slow"),
    ("pytest: named files or tests", r"pytest[^|;&]*tests[/\\]test_"),
    ("pytest: full suite", r"pytest"),
    ("tool: update/migrate/status/lint/edit", r"(ck3update|ck3-save-migrator|-m ck3_save_migrator)\s+(-\S+\s+)*(update|migrate|status|lint|check|edit|gamediff|inspect)"),
    ("probe: one-off script", r"tests[/\\]one-offs"),
    ("probe: inline python", r"python[^|;&\n]* - <<|python[^|;&\n]* -c "),
    ("probe: scripts/", r"python[^|;&\n]* scripts[/\\]"),
    ("git", r"^\s*(cd [^&]*&&\s*)?git\b"),
]


def bucket(cmd):
    for name, pat in BUCKETS:
        if re.search(pat, cmd):
            return name
    return "other shell"


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


uses = {}            # tool id -> (start, cmd, bg)
bg_wait = {}         # background task id -> (start, cmd)
rows = []            # (bucket, seconds, cmd, start)
unmatched_bg = collections.Counter()
n_lines = 0
with open(path, encoding="utf-8", errors="replace") as f:
    for line in f:
        n_lines += 1
        if '"timestamp"' not in line:
            continue
        if '"tool_use"' not in line and '"tool_result"' not in line and "task-notification" not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        stamp = o.get("timestamp")
        if not stamp or stamp[:10] < since:
            continue
        msg = o.get("message") or {}
        content = msg.get("content")
        if o.get("type") == "assistant" and isinstance(content, list):
            for c in content:
                if c.get("type") == "tool_use" and c.get("name") == "Bash":
                    inp = c.get("input") or {}
                    uses[c["id"]] = (ts(stamp), inp.get("command", ""), bool(inp.get("run_in_background")))
        elif o.get("type") == "user":
            if isinstance(content, list):
                for c in content:
                    if c.get("type") == "tool_result" and c.get("tool_use_id") in uses:
                        start, cmd, bg = uses.pop(c["tool_use_id"])
                        res = o.get("toolUseResult")
                        tid = res.get("backgroundTaskId") if isinstance(res, dict) else None
                        if tid:
                            bg_wait[tid] = (start, cmd)
                        else:
                            rows.append((bucket(cmd), (ts(stamp) - start).total_seconds(), cmd, start, "fg"))
            text = content if isinstance(content, str) else json.dumps(content) if content else ""
            if "task-notification" in text:
                for tid in re.findall(r"<task-id>([^<]+)</task-id>", text):
                    if tid in bg_wait:
                        start, cmd = bg_wait.pop(tid)
                        rows.append((bucket(cmd), (ts(stamp) - start).total_seconds(), cmd, start, "bg"))
for tid, (start, cmd) in bg_wait.items():
    unmatched_bg[bucket(cmd)] += 1

# FIRST RUN's control failed: git showed a 5,604 s maximum and the table 7-hour commands. A foreground Bash call
# cannot run past its 600 s timeout, so a longer one waited on something (a permission prompt, a sleeping session).
# Those are set apart, with a background command over an hour (a notification read late), and not summed.
FG_CAP, BG_CAP = 620, 3600
waited = [r for r in rows if r[1] > BG_CAP or (r[1] > FG_CAP and r[4] == "fg")]
rows = [r[:4] for r in rows if r not in waited]
print(f"set apart as waits, not summed: {len(waited)} commands, {sum(r[1] for r in waited)/3600:.1f} h "
      f"(by bucket: {dict(collections.Counter(r[0] for r in waited))})")
by = collections.defaultdict(list)
for b, s, cmd, start in rows:
    by[b].append(s)
total = sum(s for _, s, _, _ in rows)
days = len({start.date() for _, _, _, start in rows}) or 1
print(f"transcript lines read: {n_lines}; since {since}; commands timed: {len(rows)}; total {total/3600:.1f} h over {days} day(s)")
print(f"{'bucket':42s} {'n':>5s} {'total h':>8s} {'share':>6s} {'median s':>9s} {'p90 s':>7s} {'max s':>7s}")
for b, v in sorted(by.items(), key=lambda kv: -sum(kv[1])):
    v.sort()
    print(f"{b:42s} {len(v):5d} {sum(v)/3600:8.2f} {100*sum(v)/total:5.1f}% {statistics.median(v):9.1f} "
          f"{v[int(len(v)*0.9)-1 if len(v) > 1 else 0]:7.0f} {v[-1]:7.0f}")
print("reconcile: buckets sum to", round(sum(sum(v) for v in by.values()) / 3600, 2), "h; total", round(total / 3600, 2), "h")
print("background commands with no notification found (not timed):", dict(unmatched_bg) or "none")
if len(sys.argv) > 3:      # full text of the longest commands of one bucket
    for b, s, cmd, start in sorted((r for r in rows if sys.argv[3] in r[0]), key=lambda r: -r[1])[:int(sys.argv[4])]:
        print(f"\n--- {s:.0f} s  {start:%m-%d %H:%M}Z  {b}\n{cmd[:2500]}")
    sys.exit(0)
print("\nlongest 25 (seconds, bucket, command head):")
for b, s, cmd, start in sorted(rows, key=lambda r: -r[1])[:25]:
    print(f"{s:7.0f}  {b[:24]:24s} {start:%m-%d %H:%M}  {' '.join(cmd.split())[:150]}")
