"""E27 (the director, 2026-11-24): an inventory of what a new game's start does that a loaded save never gets.

Reads ``common/on_action/game_start.txt`` from a game folder: the ``on_game_start`` and ``on_game_start_after_lobby``
hooks, their ``effect`` blocks and ``events`` lists, and every scripted effect they call (one level down, from
``common/scripted_effects``). For each effect call it records the gates around it: DLC triggers, start-date tests
(``current_date``, ``game_start_date``) and game rules, and whether a start at the given date passes the date tests.
Then the dated history folders a new game applies at setup (``history/*`` with dated entries).

Output: one row per effect name (count, the gates seen, how many calls a start at the date passes), sorted by
count, plus the events list and the history folders. A first pass for the director's table; the presence of each
kind in our saves is read separately.

Run: python -I tests/one-offs/thinking/e27_game_start_inventory.py "<game folder>" [start date, default 987.10.27]
Read-only.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

CONTROL = {"if", "else", "else_if", "limit", "trigger", "effect", "events", "hidden_effect", "switch", "while",
           "random_list", "AND", "OR", "NOT", "NOR", "NAND", "save_scope_as", "save_temporary_scope_as"}
SCOPE_PREFIXES = ("every_", "random_", "any_", "ordered_", "title:", "character:", "religion:", "faith:", "culture:",
                  "situation:", "province:", "dynasty:", "house:", "scope:", "global_var:", "var:", "flag:")
TOKEN = re.compile(r'"[^"]*"|[{}]|[^\s{}=<>!]+|[=<>!]+')


def tokens(text: str) -> list[str]:
    text = re.sub(r"#[^\n]*", "", text)
    return TOKEN.findall(text)


def parse(toks: list[str], i: int = 0):
    """A block's items as [(key, op, value)], value a list for a nested block."""
    items = []
    while i < len(toks):
        t = toks[i]
        if t == "}":
            return items, i + 1
        if t == "{":                                   # an anonymous block
            sub, i = parse(toks, i + 1)
            items.append(("", "", sub))
            continue
        if i + 1 < len(toks) and re.fullmatch(r"[=<>!]+", toks[i + 1]):
            op = toks[i + 1]
            if i + 2 < len(toks) and toks[i + 2] == "{":
                sub, i = parse(toks, i + 3)
                items.append((t, op, sub))
            else:
                items.append((t, op, toks[i + 2] if i + 2 < len(toks) else ""))
                i += 3
            continue
        items.append((t, "", None))                    # a bare word (an event id in an events list)
        i += 1
    return items, i


def date_tuple(s: str):
    return tuple(int(x) for x in s.strip('"').split(".")) if re.fullmatch(r'"?\d+(\.\d+)*"?', s) else None


def gate_of(limit_items, start) -> tuple[list[str], bool]:
    """The gates in one limit block (DLC, date, rule), and whether the start passes its date tests (others assumed)."""
    gates, ok = [], True
    for k, op, v in limit_items:
        if isinstance(v, list):
            g, o = gate_of(v, start)
            if k in ("NOT", "NOR"):
                gates += [f"NOT({x})" for x in g]
            else:
                gates += g
                ok = ok and o
            continue
        if k.endswith("_dlc_trigger") or k.startswith("has_dlc"):
            gates.append(f"{k}={v}")
        elif k in ("current_date", "game_start_date"):
            gates.append(f"{k}{op}{v}")
            d = date_tuple(v)
            if d is not None:
                ok = ok and {"=": start == d, ">=": start >= d, ">": start > d, "<=": start <= d,
                             "<": start < d}.get(op, True)
        elif k == "has_game_rule":
            gates.append(f"rule:{v}")
    return gates, ok


def walk(items, gates, ok, start, out, called):
    for k, op, v in items:
        if k == "limit" and isinstance(v, list):
            continue
        if k in ("if", "else_if", "else", "hidden_effect", "effect", "AND", "OR", "") or k.startswith(SCOPE_PREFIXES):
            if not isinstance(v, list):
                continue
            lim = next((x[2] for x in v if x[0] == "limit" and isinstance(x[2], list)), None)
            g, o = gate_of(lim, start) if lim is not None else ([], True)
            walk(v, gates + g, ok and o, start, out, called)
            continue
        if k in CONTROL or k.startswith(("set_variable", "set_global_variable", "remove_", "change_variable")):
            if k.startswith(("set_variable", "set_global_variable")):
                out["(variables and flags)"].append((gates, ok))
            continue
        out[k].append((gates, ok))
        if k.endswith("_effect"):
            called.add(k)


def scripted_effects(game: Path) -> dict:
    defs = {}
    for f in sorted((game / "common" / "scripted_effects").glob("*.txt")):
        items, _ = parse(tokens(f.read_text(encoding="utf-8-sig", errors="replace")))
        for k, op, v in items:
            if isinstance(v, list):
                defs[k] = v
    return defs


def main(game_dir: str, start_s: str = "987.10.27") -> None:
    game = Path(game_dir) / "game" if (Path(game_dir) / "game").is_dir() else Path(game_dir)
    start = date_tuple(start_s)
    items, _ = parse(tokens((game / "common" / "on_action" / "game_start.txt").read_text(encoding="utf-8-sig")))
    out, called, events = defaultdict(list), set(), []
    for hook, op, body in items:
        if hook not in ("on_game_start", "on_game_start_after_lobby") or not isinstance(body, list):
            continue
        for k, op2, v in body:
            if k == "events" and isinstance(v, list):
                events += [(hook, x[0]) for x in v if x[0]]
            elif k == "effect" and isinstance(v, list):
                walk(v, [], True, start, out, called)
            elif k == "on_actions" and isinstance(v, list):
                events += [(hook, "on_action:" + x[0]) for x in v if x[0]]
    defs = scripted_effects(game)
    inner = defaultdict(Counter)
    for name in sorted(called):
        sub = defaultdict(list)
        walk(defs.get(name, []), [], True, start, sub, set())
        for k, calls in sub.items():
            inner[name][k] += len(calls)
    print(f"== effects the start hooks call directly ({game}, start {start_s})")
    print("| effect | calls | passes the date gates | gates seen |")
    print("|---|---|---|---|")
    for k, calls in sorted(out.items(), key=lambda x: -len(x[1])):
        seen = Counter(g for gs, _ in calls for g in gs)
        print(f"| {k} | {len(calls)} | {sum(1 for _, o in calls if o)} | "
              f"{', '.join(f'{g} x{n}' for g, n in seen.most_common(4)) or '-'} |")
    print("\n== what each scripted effect called at start does, one level down")
    for name in sorted(inner):
        if name not in defs:
            print(f"- {name}: not found in common/scripted_effects")
            continue
        print(f"- {name}: " + ", ".join(f"{k} x{n}" for k, n in inner[name].most_common(8)))
    print(f"\n== events and on_actions fired at start ({len(events)})")
    for hook, e in events:
        print(f"- {hook}: {e}")
    print("\n== dated history folders (applied when a new game is set up)")
    for d in sorted(p for p in (game / "history").iterdir() if p.is_dir()):
        files = list(d.rglob("*.txt"))
        dated = sum(len(re.findall(r"(?m)^\s*\d{1,4}\.\d{1,2}\.\d{1,2}\s*=", f.read_text(encoding="utf-8-sig",
                                                                                         errors="replace")))
                    for f in files)
        print(f"- history/{d.name}: {len(files)} files, {dated} dated entries")


if __name__ == "__main__":
    main(*sys.argv[1:3])
