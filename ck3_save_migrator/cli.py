"""Command-line entry point for ck3-save-updater: the `ck3update` command (`ck3-save-migrator` is a second name for
it, kept for now).

Exit codes: 0 ok, 1 bad input, 2 refused by a guard (output exists, in-place), 3 verification failed,
4 lint found an error (migrate: the output is still written, for inspection), 5 a patch failed (an ``expect`` that
did not hold, or a run patch's command that failed; migrate writes nothing; check: one would fail). ``update`` exits
with migrate's codes, 1 also for each refusal of its plan (a save newer than the game, a version gap no pack
covers, an unknown ``after``, a reference pick that cannot tell two saves apart); ``status`` and ``update
--dry-run`` exit 0, or 1 on those refusals. ``tools run``
returns the script's own exit code. ``soak`` (which starts the game): 0 clean exit, 2 refused, 6 a crash, 7 did not
load or did not exit, 8 a guard check failed.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import time
from pathlib import Path

from dazzle_loglib import (
    DEFAULT, DIAGNOSTICS, ERROR, EXTRA, MINIMAL, WARNING,
    ChannelDef, get_output, init_output, parse_channel_spec, resolve_channel_specs, resolve_verbosity,
)

from ._version import __app_name__, get_display_version
from ._vendor import colors as C
from . import helptext
COMMAND = "ck3update"          # what people type; ``ck3-save-migrator`` still runs the same entry point
from .lint import listed_workshop_mods, lint_gamestate, load_game_data, workshop_mod_dirs
from .config import (atomic_write, config_path, disabled_ids, output_show, trusted_packs, write_disabled,
                     write_trusted)
from .userpacks import ensure_packs_dir, find_user_packs, runs_what, user_rules
from .discover import GameInstall, compare_versions, discover_games, find_save, game_documents_dir, save_versions
from .patches import PatchError, read_pack, rules_from_pack, verdict
from .patches.model import tomllib
from .patches.pack import later_patches, run_verdict
from .refmod import NAMED_FLAGS, make_bookmark, meta_date, pick_ruler, resolve_names, write_mod
from .rules import REGISTRY, RuleContext, missing_prerequisites, run_rules, select
from .rules.religion_1_20 import custom_faith_names
from .savefile import (
    TEXT_KINDS,
    InPlaceError,
    OutputExistsError,
    SaveFormatError,
    VerifyError,
    default_output,
    read_save,
    refuse_read_only,
    same_file,
    sha256,
    write_save,
)


# Output goes through dazzle-loglib (docs/cli-integration.md). Levels on its scale: a command's RESULT is MINIMAL
# (-1, still shown by -q), narration is DEFAULT (0), detail is EXTRA (+1, -v) and DIAGNOSTICS (+2, -vv); errors
# and warnings go to stderr. At the default verbosity the output is what it was before loglib, byte for byte
# (tests/test_cli_output.py against a golden recorded from the print-based CLI). The JSON report is the audit
# record and does not depend on verbosity.
CHANNELS = [
    ChannelDef("rules", "Rules applied, their counts; the rules listing", fd="stdout"),
    ChannelDef("transplant", "The new-map transplant's plan and write counts (R14-R17)", fd="stderr"),
    ChannelDef("lint", "Pre-launch checks: the verdict and the findings", fd="stdout"),
    ChannelDef("io", "Reading and writing saves; what was written, sizes, hashes", fd="stdout"),
    ChannelDef("timing", "Wall time per rule", fd="stderr"),
    ChannelDef("gamediff", "What a game update changed (the gamediff command)", fd="stdout"),
]


def say(level: int, text: str, channel: str, err: bool = False) -> None:
    """One line of output on ``channel``; ``err`` sends it to stderr whatever the channel's destination. Errors are
    red and warnings yellow when the stream takes colour (colors.should_use_color: off under NO_COLOR or a pipe);
    a line that carries its own colour is left as it is."""
    if level in (ERROR, WARNING) and "\033[" not in text and not RUN["plain"]:
        text = C.colorize_for(sys.stderr if err else sys.stdout, text, C.BRIGHT_RED if level == ERROR else C.YELLOW)
    get_output().emit(level, text, channel=channel, file="stderr" if err else None)


def add_verbosity_flags(parser: argparse.ArgumentParser, top: bool = False) -> None:
    """The one place the verbosity flags are declared (loglib's recipe), on the main parser AND every
    sub-command, feeding one chain: `-v migrate`, `migrate -v` and `-v migrate -v` (= -vv) all work.

    The main parser's copies write to their own fields (``top_*``) and main() adds the two: with one shared
    field, argparse would let the sub-command's default (0) overwrite a `-v` given before the sub-command."""
    p = "top_" if top else ""
    parser.add_argument("-v", "--verbose", action="count", default=0, dest=p + "verbose",
                        help="more detail (repeatable: -v progress and timing, -vv reads/writes)")
    parser.add_argument("-q", "--quiet", action="count", default=0, dest=p + "quiet",
                        help="less (repeatable: -q results only, -qqq errors only, -qqqq nothing)")
    parser.add_argument("--show", action="append", metavar="CHANNEL[:LEVEL]", type=parse_channel_spec,
                        default=[], dest=p + "show", help="raise one channel, e.g. --show transplant:1 "
                                                          f"(channels: {', '.join(c.name for c in CHANNELS)})")


def read_save_logged(path):
    t = time.perf_counter()
    save = read_save(path)
    say(DIAGNOSTICS, f"read {path}: {sum(len(m.data) for m in save.members):,} bytes inflated in "
                     f"{time.perf_counter() - t:.1f}s", "io", err=True)
    return save


def spin(args):
    """A spinner for one silent stage of a run (spinner.py: stderr, a terminal only; off under --plain, -q and
    NO_COLOR, and under -v, whose timing lines already show each step). Each stage takes its own and stops it
    before anything else prints, so the line never lands in the middle of the output (djdarcy 2026-11-06: two
    minutes with nothing on screen between the plan and "wrote:" reads as a broken update)."""
    from .spinner import Spinner, spinner_wanted
    quiet = getattr(args, "top_quiet", 0) + getattr(args, "quiet", 0)
    verbose = getattr(args, "top_verbose", 0) + getattr(args, "verbose", 0)
    return Spinner(spinner_wanted(sys.stderr, plain=RUN["plain"], quiet=quiet) and not verbose)


def run_rules_timed(save, rules, ctx, progress=None, first: int = 1, total: int | None = None, note: str = ""):
    """run_rules, one rule at a time, with each rule's wall time on the timing channel (+1). ``progress`` (a
    spinner's update) is told each rule as it starts: "running R11 empty-modifiers (10 of 29)", numbered from
    ``first`` of ``total`` (the whole run's count, when the run is in parts) with ``note`` after the name."""
    out = []
    total = total if total is not None else first - 1 + len(rules)
    for i, r in enumerate(rules, first):
        if progress is not None:
            progress(f"running {r.id} {r.name}{note} ({i} of {total})")
        t = time.perf_counter()
        res = run_rules(save, [r], ctx)
        out += res
        say(EXTRA, f"  {r.id:3} {r.name:22} {time.perf_counter() - t:6.1f}s", "timing", err=True)
        if any(x.extra.get("failed") for x in res):
            # a failed patch means nothing will be written: stop now instead of running the rest (djdarcy,
            # 2026-11-07: "stop the output and cleanup ASAP when we hit an error/refusal"); the count of the whole
            # run's patches that never ran goes with it, for the error message
            res[-1].extra["not_run"] = total - i
            break
    return out


def cmd_inspect(args) -> int:
    save = read_save_logged(args.save)
    h = save.header
    newline = "CRLF" if h.newline == b"\r\n" else "LF"   # outside the f-string: 3.10/3.11 forbid backslashes there
    say(MINIMAL, f"file      : {save.source}", "io")
    say(MINIMAL, f"header    : {h.raw.rstrip().decode('ascii')}  (kind {h.kind:02x} {save.kind_name}, "
                 f"meta length {h.meta_len:,}, newline {newline})", "io")
    say(MINIMAL, f"meta block: {len(save.meta):,} bytes", "io")
    for m in save.members:
        say(MINIMAL, f"member    : {m.name}  {len(m.data):,} bytes inflated", "io")
    v = save_versions(save.meta)
    say(MINIMAL, f"versions  : version {v['version'] or '?'}, save_game_version {_or_q(v['save_game_version'])}, "
                 f"portraits_version {_or_q(v['portraits_version'])}", "io")
    for w in save.warnings:
        say(MINIMAL, f"WARNING   : {w}", "io")
    installs = game_installs(args.game_dir)
    if not installs:
        named = args.game_dir if args.game_dir is not None else os.environ.get("CK3_GAME_DIR")
        say(MINIMAL, "game      : none" + (f" ({'--game-dir' if args.game_dir is not None else '$CK3_GAME_DIR'} "
                                             "is none)" if named else " found (give --game-dir)"), "io")
    for i, g in enumerate(installs):
        say(MINIMAL, f"{'game' if i == 0 else 'also':10}: {describe_install(g)}"
                     + ("" if i == 0 else "  (not used: an older or unknown version)"), "io")
    return 0


def _or_q(x) -> str:
    return "?" if x is None else str(x)


def game_installs(explicit: str | None) -> list[GameInstall]:
    """Every game install found (discover.py), newest version first: --game-dir, else $CK3_GAME_DIR, else Steam's
    own records, the usual Steam folders, Steam libraries at a drive's root, and the current folder. ``none``
    (flag or variable) means no game; a folder named that is not a game folder is refused."""
    return discover_games(explicit, os.environ.get("CK3_GAME_DIR"))


def find_game_dir(explicit: str | None) -> Path | None:
    """The game folder used: the newest install ``game_installs`` finds; None when there is none (the rules and
    checks that need one skip)."""
    found = game_installs(explicit)
    return found[0].path if found else None


def describe_install(g: GameInstall) -> str:
    return f"{g.version or 'version unknown'}  {g.path}  (from {g.source})"


def check_save_not_newer(save_version: str | None, game: GameInstall | None) -> None:
    """Refuse (ValueError, exit 1) a save written by a newer game version than the game used; say so when the
    game's version cannot be read, and go on."""
    if game is None:
        return
    if game.version is None:
        say(WARNING, f"WARNING: the game's version is unknown (no readable launcher/launcher-settings.json in "
                     f"{game.install}); the save's version ({save_version or '?'}) was not compared with it",
            "io", err=True)
        return
    if compare_versions(save_version, game.version) == 1:
        raise ValueError(f"the save was written by game version {save_version}, newer than the game at {game.path} "
                         f"(version {game.version}); this tool updates a save from an older version to the game's")


DEV_REFERENCE = Path("private/data/originals/reference-1.20/ref_1_20_987_10_27.ck3")


def find_reference(explicit: str | None) -> Path | None:
    """--reference, else $CK3_REFERENCE_SAVE, else this project's 987 reference save when run from the repo.

    ``--reference none`` means no reference (R8-R12 skip), whatever the environment holds; with no flag,
    ``CK3_REFERENCE_SAVE=none`` means the same.
    """
    env = os.environ.get("CK3_REFERENCE_SAVE")
    if (explicit if explicit is not None else env or "").lower() == "none":
        return None
    for cand in (explicit, env, str(DEV_REFERENCE)):
        if cand and Path(cand).is_file():
            return Path(cand)
    return None


def branch_path(path: Path, shape: str) -> Path:
    """X.migrated.ck3 -> X__wos-<shape>.migrated.ck3; X.report.json -> X__wos-<shape>.report.json; X.json -> X__wos-<shape>.json."""
    name = path.name
    for double in (".migrated.ck3", ".report.json"):
        if name.endswith(double):
            return path.with_name(name[: -len(double)] + f"__wos-{shape}{double}")
    return path.with_name(f"{path.stem}__wos-{shape}{path.suffix}")


def land_before(save, source_gamestate: bytes, ctx) -> tuple[bytes, str]:
    """The land check's "before", and how to name it. The witness, when one is given and dated as this save: in the
    repair pass the input is the game's own re-save, after its conversion took land, so the input as "before" reports
    no loss (E20, 2026-11-23: it said 0 while 18 were out). A witness of another date was played on since, so its
    differences are play, not the conversion; then, and with no witness, this update's input."""
    if getattr(ctx, "witness", None) is not None:
        from .rules.repair_1_21 import _same_date, _witness
        if _same_date(save, ctx) is None:
            return _witness(ctx).gamestate, f"the witness ({Path(ctx.witness).name})"
    return source_gamestate, "this update's input"


def _before_successors(before, args) -> dict[str, list[str]] | None:
    """For ``lint --before``: the dead-title rule's successors between the earlier save's version and the installed
    game, where a map of the earlier version is known (``--old-game-dir``, or a shipped table for its line); else None,
    and the land of a title that is gone is reported as not followed."""
    from .baselines import game_version
    from .deadtitles import classify, old_map
    from .lint import defined_title_keys
    game_dir = find_game_dir(getattr(args, "game_dir", None))
    old_dir, _why = old_map(getattr(args, "old_game_dir", None), game_version(before.gamestate))
    if game_dir is None or old_dir is None:
        return None
    _keys, conv = defined_title_keys(game_dir)
    return {m.key: list(m.successors) for m in classify(before.gamestate, old_dir,
                                                        game_dir / "common" / "landed_titles", set(conv))}


def print_land(rep: dict, level: int = DEFAULT) -> None:
    """B3's land check: the summary line, then each realm title now held outside the realm and each left barony
    that goes to someone outside it, by name."""
    from .land import summary
    say(level, f"  land check    : {summary(rep)}" + (f"  (before: {rep['before']})" if rep.get("before") else ""),
        "lint")
    for x in rep["realm_titles_held_outside"]:
        say(level, f"    {x['title']}: held by {x['held by']}, now by {x['now held by']} (outside the realm)", "lint")
    for x in rep.get("realm_titles_gone", []):
        now = x["land now"] if isinstance(x["land now"], str) else "its land now: " + ", ".join(x["land now"])
        say(level, f"    {x['title']}: held by {x['held by']}, no longer exists; {now}", "lint")
    for x in rep.get("realm_holders_left_with_nothing", []):
        say(level, f"    {x['who']}: held {', '.join(x['held'][:5])}{' ...' if len(x['held']) > 5 else ''}, "
                   "now holds no land", "lint")
    for x in rep.get("baronies_at_load", {}).get("change_hands", []):
        if x["leaves the realm"]:
            say(level, f"    {x['barony']}: the game gives it to {x['gets']} at load, outside the realm "
                       f"(held by {x['holder']})", "lint")


def _emit(args, save, results, out: Path, report_path: str | None, ctx, in_sha: str, lint_rep=None,
          land_rep=None) -> None:
    t = time.perf_counter()
    with spin(args) as sp:
        sp.update(f"{'building' if args.dry_run else 'writing'} {out.name}")
        result = write_save(save, out, force=args.force, recompress=args.recompress, dry_run=args.dry_run)
    if not result.dry_run and hasattr(args, "written"):
        args.written.append((out, result.sha256))
    say(DIAGNOSTICS, f"{'built' if result.dry_run else 'wrote'} {out}: {result.size:,} bytes, verified, in "
                     f"{time.perf_counter() - t:.1f}s", "io", err=True)
    tag = "[dry-run] would write" if result.dry_run else "wrote"
    how = "input bytes reused verbatim" if result.verbatim else "re-deflated"
    say(MINIMAL, f"{tag}: {out}", "io")
    say(DEFAULT, f"  rules applied : {len(results)}" + (f"  (custom faith as: {ctx.wos_shape})"
                                                        if any(r.id == 'R10' for r in results) else ""), "rules")
    # when the plan skipped the checks (an update that does not ask), these lines are the only account of each
    # patch, so each says what it does (djdarcy, 2026-11-07: "make sure users can understand what they're seeing")
    explain = getattr(args, "checks_skipped", False)
    for r in results:
        note = f"  ({r.extra['skipped']})" if "skipped" in r.extra else ""
        what = f"  -- {r.description}" if explain and r.description else ""
        say(DEFAULT, f"    {r.id:3} {r.name:22} matched {r.matched:>8,}  edited {r.edited:>8,}{note}{what}", "rules")
    for r in results:
        if r.id in ("R14", "R15", "R16", "R17") and "skipped" not in r.extra:
            say(EXTRA, f"  {r.id} {r.name}: {_transplant_summary(r)}", "transplant")
    say(DEFAULT, f"  size          : {result.size:,} bytes ({how})", "io")
    say(DEFAULT, f"  meta length   : {result.meta_len:,}", "io")
    say(DEFAULT, f"  sha256        : {result.sha256}", "io")
    say(DEFAULT, f"  gamestate sha : {result.gamestate_sha256}", "io")
    say(DEFAULT, "  verified      : re-read, meta copies equal, length field correct", "io")
    if lint_rep is not None:
        print_lint(lint_rep)
        if not result.dry_run:
            lint_path = out.with_suffix(".lint.json")      # X.migrated.ck3 -> X.migrated.lint.json
            atomic_write(lint_path, json.dumps(lint_rep.as_dict(), indent=2, ensure_ascii=False))
            if ".ck3update-tmp" not in out.name:          # --in-place: said once it has its final name
                say(DEFAULT, f"  lint report   : {lint_path}", "io")
    if land_rep is not None:
        print_land(land_rep)
    if report_path:
        lost, recovered = report_losses(results)
        report = {
            "tool": f"{__app_name__} {get_display_version()}",
            "input": str(Path(args.save).resolve()), "input_sha256": in_sha,
            "output": None if result.dry_run else str(out.resolve()), "output_sha256": result.sha256,
            "dry_run": result.dry_run, "game_dir": str(ctx.game_dir) if ctx.game_dir else None,
            "game_installs": [{"source": g.source, "path": str(g.path), "version": g.version}
                              for g in ctx.state.get("game_installs", [])],
            "save_versions": ctx.state.get("save_versions"),
            "user_packs": ctx.state.get("user_packs", []),
            **({"plan": ctx.state["plan"]} if "plan" in ctx.state else {}),     # update: the plan it executed
            **({"choices": ctx.state["asker"].rows()}        # the player's answers (S4), each automatic one's source
               if ctx.state.get("asker") and ctx.state["asker"].record else {}),
            "reference": str(ctx.reference) if ctx.reference else None, "custom_faith_as": ctx.wos_shape,
            "assumptions": [a for r in results for a in r.extra.get("assumptions", [])],
            "lost": lost,
            "recovered": recovered,
            "rules": [r.as_dict() for r in results],
            "lint": lint_rep.as_dict() if lint_rep is not None else None,
            "land_check": land_rep,
        }
        atomic_write(Path(report_path), json.dumps(report, indent=2, ensure_ascii=False))
        say(DEFAULT, f"  report        : {report_path}", "io")


def report_losses(results) -> tuple[list, list]:
    """The report's "lost" and "recovered" lists. What one rule reports lost and a later rule brings back (a holy
    site whose barony the transplant adds after the religion rules ran) is listed as recovered, not lost (#6)."""
    recovered = [y for r in results for y in r.extra.get("recovered", [])]
    back = {(y["what"], y["index"]) for y in recovered}
    lost = [x for r in results for x in r.extra.get("lost", []) if (x.get("what"), x.get("index")) not in back]
    return lost, recovered


def _transplant_summary(r) -> str:
    """One line per transplant rule for -v: the counts a reader checks first (the full record is the report)."""
    e = r.extra
    if r.id == "R14":
        return (f"{e.get('titles_planned', 0):,} titles, {e.get('provinces_planned', 0):,} provinces planned; "
                f"{e.get('left_to_the_engine_unheld_landless', 0):,} unheld landless titles left to the game")
    if r.id == "R15":
        by = e.get("by_class", {})
        return ", ".join(f"{n} {k}" for k, n in sorted(by.items())) or "nothing to settle"
    if r.id == "R16":
        return (f"{e.get('rulers', 0):,} rulers, {e.get('courtiers', 0):,} courtiers, {e.get('family', 0):,} "
                f"relatives, {e.get('displaced_landless', 0):,} displaced")
    ins = e.get("inserted", {})
    hs = e.get("holy_sites", {})
    return (f"{sum(ins.values()):,} entries written, {e.get('dropped_total', 0):,} links dropped, "
            f"{e.get('seams', 0):,} seams, {e.get('claim_seams', 0):,} claims written on both sides, "
            f"collisions {e.get('collisions', 0)}, holy sites re-attached {hs.get('reattached', 0)}")


def _check_paths(args, outputs: list[tuple[Path, str | None]], *, existence: bool) -> None:
    """Refuse before any work: writing over the input, a missing output folder, an existing output.

    write_save repeats the input/exists guards at write time; these make the refusal immediate.
    """
    src = Path(args.save).resolve()
    for out, report in outputs:
        if same_file(out, src):           # S7: --force never lifts this one (resolved path, then samefile)
            raise InPlaceError(f"refusing to write over the input file: {out}")
        folders = ([] if args.dry_run else [out.parent]) + ([Path(report).parent] if report else [])
        for folder in folders:
            if not (folder if str(folder) else Path(".")).is_dir():
                raise FileNotFoundError(f"output folder does not exist: {folder}")
        if existence and out.exists() and not args.force and not args.dry_run:
            raise OutputExistsError(f"output already exists: {out} (use --force to overwrite)")


def read_patch_vars(pairs: list[str], file: str | None) -> dict:
    """The caller's variables for run patches: ``--vars file.toml`` first, then each ``--var name=value``."""
    out: dict = {}
    if file:
        try:
            data = tomllib.loads(Path(file).read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"--vars {file}: not valid TOML: {exc}") from None
        for k, v in data.items():
            if isinstance(v, dict):
                raise ValueError(f"--vars {file}: '{k}' is a table; give a string, a number or a list")
            out[k] = [str(x) for x in v] if isinstance(v, list) else str(v)
    for pair in pairs:
        name, sep, value = pair.partition("=")
        if not sep or not name.strip():
            raise ValueError(f"--var {pair!r}: write it as name=value")
        out[name.strip()] = value
    return out


def load_user_packs(allow_run: bool):
    """The player's own packs (userpacks.py): create the standard folder on the first run, find the packs, say
    which are skipped and why, and return (their rules, the packs found). A skipped pack does not change the exit
    code."""
    ensure_packs_dir()
    found = find_user_packs()
    rules, skipped, skipped_off = user_rules(found, allow_run=allow_run)
    for line in skipped:
        say(WARNING, f"WARNING: {line}", "rules", err=True)
    if skipped_off:
        say(MINIMAL, f"skipped by your config: {', '.join(skipped_off)} (your packs' patches; `ck3update enable "
                     "<id>` turns one back on)", "rules")
    return rules, found.packs


def cmd_migrate(args) -> int:
    out = Path(args.output) if args.output else default_output(args.save)
    # director 2026-10-26 00:45 (S9): no --rules means the defaults, because a user who types `migrate save.ck3`
    # wants a migration; an explicit empty selection is refused (select raises)
    rules = select_rules(rules_with_no_dna(args.rules if args.rules is not None else "all", args),
                         include_off=("R7",) if args.bump_version else ())
    if args.bump_version:
        say(WARNING, "WARNING: --bump-version is deprecated and does nothing: the version bump (R7) is part of the "
                     "default rules", "rules", err=True)
    # the player's own packs (the standard folder, then pack_dirs) run after the selected rules
    user_rules, user_packs = load_user_packs(args.allow_run)
    rules = rules + user_rules
    # patch packs from folders run after those, in the order given (their default patches)
    for folder in args.pack or []:
        rules = rules + [r for r in rules_from_pack(folder, allow_run=args.allow_run) if r.default]
    return execute_rules(args, rules, user_packs, out)


LAST_PLAN = {}          # the last plan status or update made, and the rules update ran (for the tests)


def make_plan(args, *, writes: bool = False, display_checks: bool = True):
    """The plan for ``args``; ``writes`` (update without --dry-run) lets it create the packs folder;
    ``display_checks`` False (an update that does not ask first) skips the checks that only word the plan's lines,
    never those that decide what runs (plan_update). While it is
    made, a spinner on stderr names the stage running (spinner.py: a terminal only; off under --plain, -q and
    NO_COLOR)."""
    from .plan import plan_update
    from .spinner import Spinner, spinner_wanted
    wanted = spinner_wanted(sys.stderr, plain=RUN["plain"], quiet=args.top_quiet + args.quiet)
    with Spinner(wanted) as sp:
        sp.update("making the plan")
        return plan_update(args.save, game_dir=args.game_dir, reference=args.reference,
                           old_game_dir=args.old_game_dir, rules_spec=args.rules, output=getattr(args, "output", None),
                           packs=args.pack, allow_run=args.allow_run, force=getattr(args, "force", False),
                           create_packs_dir=writes, variables=read_patch_vars(args.var or [], args.vars),
                           transplant=args.transplant, no_dna=getattr(args, "no_dna", False),
                           portrait_mods=portrait_mods_arg(args),
                           old_portrait_mods=portrait_mods_arg(args, "old_portrait_mods"),
                           face_changes=face_changes_arg(args),
                           use_record=not args.no_record, in_place=getattr(args, "in_place", False),
                           detect=not args.no_detect, progress=sp.update, display_checks=display_checks,
                           dangerous=getattr(args, "dangerous", False), witness=getattr(args, "witness", None),
                           source_reference=getattr(args, "source_reference", None))


# this run's settings the output helpers read: --plain, and when main() started (the verdict's wall time)
RUN = {"plain": False, "started": None}


def paint_for(stream):
    """The plan's Paint for ``stream``: colour when the stream takes it (colors.should_use_color) and not --plain."""
    from .plan import Paint
    return Paint(C.should_use_color(stream) and not RUN["plain"])


def say_plan(plan) -> None:
    """The verdict first, with the wall time since the command started, then the plan in blocks laid out for the
    terminal's width; each refusal once, on stderr, with its fix (the wtf tools' shape)."""
    from .config import display_settings
    from .plan import out_width
    out, width, layout = paint_for(sys.stdout), out_width(sys.stdout), display_settings()
    secs = time.perf_counter() - RUN["started"] if RUN["started"] is not None else None
    for line in plan.verdict_lines(out, secs, width, layout) + plan.lines(out, width, layout):
        say(MINIMAL, line, "rules")
    sys.stdout.flush()                  # the refusal (stderr) comes after the plan even when stdout is a pipe
    for line in plan.refusal_lines(paint_for(sys.stderr), out_width(sys.stderr), layout):
        say(ERROR, line, "rules", err=True)


def cmd_status(args) -> int:
    """The plan for a save, as ``update`` would execute it; writes nothing. Without a save: the game installs
    found and the save folder."""
    if not args.save:
        from .discover import save_games_dir
        from .plan import _game, game_rows, out_width, render_blocks
        installs = game_installs(args.game_dir)
        blocks = [("GAME", game_rows(_game(installs[0]) if installs else None))]
        blocks += [("ALSO", game_rows(_game(g), also=True)) for g in installs[1:]]
        folder = save_games_dir()
        if folder and folder.is_dir():
            saves = [("folder", str(folder), "path"), ("count", f"{len(list(folder.glob('*.ck3')))} save(s)", None)]
        else:
            saves = [("folder", f"{folder} (not found)" if folder else "the save folder could not be found", "warn")]
        blocks.append(("SAVES", saves))
        from .config import display_settings
        for line in render_blocks(blocks, paint_for(sys.stdout), out_width(sys.stdout), layout=display_settings()):
            say(MINIMAL, line, "io")
        return 0
    plan = make_plan(args)
    LAST_PLAN.update(status=plan)
    say_plan(plan)
    say_choices(plan, args, None)            # the questions this plan's rules can ask, before anyone runs it
    return 1 if plan.refusals else 0


def _tty(stream) -> bool:
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


def interactive() -> bool:
    """``update`` asks by default only here: a person at a terminal reading the plan (stdin and stdout both a
    terminal). A script, a pipe or output sent to a file runs without asking (djdarcy 2026-11-06: --ask by default,
    --no-ask for power users, git-style)."""
    return _tty(sys.stdin) and _tty(sys.stdout)


def confirm_run() -> bool:
    """``update --ask``: the plan is on screen; run it only on a yes (djdarcy 2026-11-06: both steps in one command,
    with "the chance to read"). The question goes to stderr, so it shows even when the plan goes to a file. Without
    a terminal to answer from, nothing is run."""
    if not _tty(sys.stdin):
        say(WARNING, "--ask needs a terminal to answer from; not run", "rules", err=True)
        return False
    sys.stdout.flush()
    sys.stderr.write("Run the update now? [y/N] ")
    sys.stderr.flush()
    try:
        answer = sys.stdin.readline()
    except (EOFError, OSError):
        return False
    return answer.strip().lower() in ("y", "yes")


def confirm_replace(paths) -> bool:
    """``reference-mod --force`` on a mod whose name does not mark it as ours: ask before writing over it (djdarcy
    2026-11-17). On stderr, like confirm_run; the default is no, since an Enter alone should not overwrite another
    mod."""
    sys.stdout.flush()
    for p in paths:
        sys.stderr.write(f"{p} exists, and its name does not end in \"(ck3update)\": it may not be a mod "
                         "reference-mod wrote.\n")
    sys.stderr.write("Write over it anyway? [y/N] ")
    sys.stderr.flush()
    try:
        answer = sys.stdin.readline()
    except (EOFError, OSError):
        return False
    return answer.strip().lower() in ("y", "yes")


def say_choices(plan, args, asking: bool) -> None:
    """Before the run: how each question the plan's rules will ask gets answered (goal 2026-11-19__22-43-27, S4) --
    from --auto, at the prompt, or the default -- with its answers and the ``--auto`` word that settles it. Which
    rules ask which question is read from the declared decisions (``policies.questions``); the counts follow the
    run, in the report. ``asking`` is None for ``status``, which has no run in view: it gives each default."""
    from .choices import COMMAND_LINE, KINDS, read_auto
    from .policies import questions
    steps, asked = list(plan.steps), questions()
    running = {s.id for s in steps if s.will_run}
    kinds = [k for k, rules in asked.items() if running.intersection(rules)]
    # The questions of a pass this plan does not run (the director, 2026-12-04: "a player should not learn of half
    # his choices after his first load"). A pack none of whose rules runs here is another pass of the route; where
    # its rules stand after the last one that runs, it is the pass that follows. Read from the same map.
    live = {getattr(s, "pack", None) for s in steps if s.will_run}
    last = max((n for n, s in enumerate(steps) if s.will_run), default=-1)
    game = (getattr(plan, "game", None) or {}).get("version")
    for_this_game: dict = {}

    def follows(pack: str) -> bool:
        """A shipped pack whose ``game`` span takes this game: with this install it runs on a later state of the
        save (the repair pass, on the game's own save). A pack for another game version is not on this route."""
        if pack not in for_this_game:
            from .patches import PatchError, read_pack
            from .patches.model import span_matches
            try:
                span = (read_pack(pack).applies or {}).get("game")
            except (PatchError, OSError, ValueError):
                span = None
            for_this_game[pack] = bool(game and span and span_matches(span, game))
        return for_this_game[pack]

    other, later = set(), {}
    for n, s in enumerate(steps):
        pack = getattr(s, "pack", None)
        if s.will_run or pack is None or pack in live or not follows(pack):
            continue
        for k, rules in asked.items():
            if s.id in rules and k not in kinds:
                other.add(k)
                if 0 <= last < n and k not in later.setdefault(pack, []):
                    later[pack].append(k)
    later = {p: [k for k in asked if k in ks] for p, ks in later.items() if ks}
    if not kinds and not later:
        return
    auto, sources = read_auto(getattr(args, "auto", None))
    for k in kinds:
        kind = KINDS[k]
        if k in auto:
            src = sources.get(k, COMMAND_LINE)
            how = f"{kind.answers[auto[k]]} ({src if src == COMMAND_LINE else COMMAND_LINE + ' ' + src})"
        elif asking is None:
            how = f"{kind.answers[kind.default]} by default"
        elif asking:
            how = "asked for each province (a<letter> answers the rest)" if k == "resources" else "asked at the prompt"
        else:
            how = f"{kind.answers[kind.default]} (the default; no terminal, --no-ask or --dry-run)"
        say(MINIMAL, f"question  : {k}: {how}; answers {', '.join(kind.answers.values())}; "
                     f"--auto {k}={'|'.join(kind.answers)}", "rules")
    for pack, ks in later.items():
        name = "the repair pass" if pack.startswith("repair") else f"the {pack} pass"
        say(MINIMAL, f"question  : after your first load, {name} can also ask: {', '.join(ks)}", "rules")
    kept = [f"{k}={KINDS[k].answers[auto[k]]}" for k in asked if k in auto and k in other]
    if kept:      # one file of answers may serve both passes: each run uses its own and says which it left
        say(MINIMAL, f"question  : not asked in this run, for the other pass: {', '.join(kept)}", "rules")


def cmd_update(args) -> int:
    """Execute the plan ``status`` prints: with --dry-run, run every patch in memory and print the plan with each
    patch's counts (nothing is written); otherwise write the output and, unless --report names another,
    ``<output>.report.json`` beside it. Exit codes are migrate's."""
    if args.in_place and args.output:
        raise ValueError("--in-place writes the update under the save's own name; it does not take -o")
    ask = getattr(args, "ask", None)
    asking = (interactive() if ask is None else ask) and not args.dry_run
    from .choices import parse_auto
    parse_auto(getattr(args, "auto", None))           # a wrong --auto stops here, before the plan, naming what is valid
    # the plan a person reads before answering (--ask) or as a preview (--dry-run) has every step judged; a run that
    # neither asks nor previews skips the checks that only word the plan's lines (djdarcy, 2026-11-07), and the
    # patches' own counts follow the run
    args.checks_skipped = not (asking or args.dry_run)
    plan = make_plan(args, writes=not args.dry_run, display_checks=not args.checks_skipped)
    LAST_PLAN.update(update=plan)
    say_plan(plan)
    say_choices(plan, args, asking)
    if plan.refusals:
        return 1
    if plan.already_current:
        say(MINIMAL, "already current: nothing written", "rules")
        return 0
    if not plan.has_changes():
        say(MINIMAL, "no patch will run: nothing written", "rules")
        return 0
    if asking and not confirm_run():
        say(MINIMAL, "not run: nothing written", "rules")
        return 0
    save_path = Path(args.save)
    bak = save_path.with_name(save_path.stem + ".bak.ck3")
    if not args.no_record and not args.dry_run:
        from .plan import read_light
        args.record_seed = read_light(save_path).random_seed
    if args.in_place:
        if want_backup(args) and bak.exists() and not args.force and not args.dry_run:
            raise OutputExistsError(f"the backup {bak} already exists (use --force to replace it)")
        # the output is written beside the save under a temporary name, verified, then swapped in
        out = save_path.with_name(f"{save_path.stem}.ck3update-tmp.ck3")
        report_default = save_path.with_suffix(".report.json")
    else:
        out = Path(plan.output)
        report_default = out.with_suffix(".report.json")
    args.reference = plan.reference.path or "none"
    args.game_dir = plan.game["path"]
    report_given = bool(args.report)
    args.report = None if args.dry_run else (args.report or str(report_default))
    inputs = plan.inputs
    if args.wos_shape is None:
        # not a plan input (it shapes the outputs): the record's, else migrate's default, both
        from .plan import read_light
        from .record import custom_faith_as, latest_inputs, read_record
        rec = None if args.no_record else read_record(read_light(save_path).random_seed)
        args.wos_shape = custom_faith_as(latest_inputs(rec)) or "both"
        if rec and custom_faith_as(latest_inputs(rec)):
            say(MINIMAL, f"pre-filled: --custom-faith-as {args.wos_shape} (from the record of {rec.get('label', '?')})",
                "rules")
    args.old_game_dir = inputs.get("old_game_dir")
    args.dna_setup = plan.dna_setup                       # R19 uses the layouts the plan printed
    code = execute_rules(args, plan.rules, plan.user_packs, out, state={"plan": plan.as_dict()},
                         variables=inputs.get("vars") or {})
    LAST_PLAN.update(ran=[r.id for r in getattr(args, "results", [])])
    written = list(getattr(args, "written", []))
    if args.in_place and written and not args.dry_run:
        report = Path(args.report) if args.report else None
        if len(written) != 1:
            _remove_outputs(written, report)
            raise ValueError("--in-place needs one output, and the custom faith gave two: give --custom-faith-as faith "
                             "or --custom-faith-as rite (nothing was changed)")
        if code != 0:                    # lint found errors: never put such an output in the save's place
            gv = plan.gap[1]
            where = not_in_place(out, save_path.with_name(f"{save_path.stem}__updated__{gv}.ck3"), report,
                                 args.force, keep_report=report_given)
            say(ERROR, f"lint found errors: the update was not put in place; it is at {where} for inspection",
                "io", err=True)
            return code
        swap = swap_in_place(out, save_path, bak, report, backup=want_backup(args))
        if swap:
            return swap
        written = [(save_path, written[0][1])]
    if code == 0 and written and not args.dry_run and not args.no_record:
        write_record(args, plan, written)
    if args.dry_run and getattr(args, "results", None):
        got = {r.id: r for r in args.results}
        for s in plan.steps:
            if s.id in got and s.will_run:
                s.matched, s.edited, s.note = got[s.id].matched, got[s.id].edited, "counted by the dry run"
        say(MINIMAL, "dry run: the plan with each patch's counts (nothing was written)", "rules")
        say_plan(plan)
    return code


def want_backup(args) -> bool:
    """Whether ``--in-place`` keeps the original: ``--bak`` / ``--no-bak`` for this run, else the config file's
    ``backup`` (true by default; djdarcy 2026-11-08)."""
    if getattr(args, "bak", False):
        return True
    if getattr(args, "no_bak", False):
        return False
    from .config import backup_on
    return backup_on()


def swap_in_place(tmp: Path, save: Path, bak: Path, report: Path | None, backup: bool = True) -> int:
    """``--in-place``: the original becomes ``<name>.bak.ck3`` and the verified output (``tmp``, beside it) takes
    the save's name. If the second rename fails, the first is undone. The report's ``output`` and the lint file
    beside the output follow the save's name. 0 when done; 1, naming both files, when the swap failed. With
    ``backup`` off (``--no-bak``, or ``backup = false``) the output replaces the save and the original is gone."""
    if not backup:
        os.replace(tmp, save)
        _follow_output(tmp, save, report, report)
        say(MINIMAL, f"in place: {save} (no backup kept: the original is gone)", "io")
        return 0
    os.replace(save, bak)
    try:
        os.replace(tmp, save)
    except OSError as exc:
        os.replace(bak, save)                    # undo: the original keeps its own name
        say(ERROR, f"ERROR: --in-place could not put the update in place ({exc}); the original is unchanged at "
                   f"{save}, and the update is left at {tmp}", "io", err=True)
        return 1
    _follow_output(tmp, save, report, report)
    say(MINIMAL, f"in place: {save} (the original is kept as {bak.name})", "io")
    return 0


def _follow_output(src: Path, dst: Path, report: Path | None, new_report: Path | None) -> None:
    """After an output moved from ``src`` to ``dst``: move the lint file beside it, and move the report (to
    ``new_report``) with its ``output`` naming ``dst``."""
    lint = src.with_suffix(".lint.json")
    if lint.exists():
        os.replace(lint, dst.with_suffix(".lint.json"))
        say(DEFAULT, f"  lint report   : {dst.with_suffix('.lint.json')}", "io")
    if report is not None and report.is_file():
        data = json.loads(report.read_text(encoding="utf-8"))
        data["output"] = str(dst.resolve())
        atomic_write(new_report or report, json.dumps(data, indent=2, ensure_ascii=False))
        if new_report is not None and new_report != report:
            report.unlink(missing_ok=True)


def _remove_outputs(written: list, report: Path | None) -> None:
    """Remove what a run wrote: each output, the lint file beside it, and the report."""
    for w, _ in written:
        Path(w).unlink(missing_ok=True)
        Path(w).with_suffix(".lint.json").unlink(missing_ok=True)
    if report is not None:
        report.unlink(missing_ok=True)


def not_in_place(tmp: Path, default: Path, report: Path | None, force: bool, keep_report: bool = False) -> Path:
    """``--in-place`` with a run that did not succeed (lint found errors): the original stays as it is, and the
    output moves to the name it would have without ``--in-place`` (unless that name is taken). Returns where it is."""
    if default.exists() and not force:
        say(ERROR, f"{default} exists, so the output stays at {tmp}", "io", err=True)
        return tmp
    os.replace(tmp, default)
    _follow_output(tmp, default, report, report if keep_report else default.with_suffix(".report.json"))
    return default


def write_record(args, plan, written: list) -> None:
    """Add this update to the save game's record (record.py); a save without a random_seed has none."""
    from . import record
    seed = getattr(args, "record_seed", None)          # read before the update ran (an in-place swap moves the file)
    if not seed:
        return
    first, others = written[0], written[1:]
    by_id = {s.id: s.pack for s in plan.steps}
    row = {"date": record.now(), "input": str(Path(plan.save).resolve()), "input_sha256": args.in_sha,
           "output": str(Path(first[0]).resolve()), "output_sha256": first[1],
           "other_outputs": [{"path": str(Path(w).resolve()), "sha256": h} for w, h in others] or None,
           "tool": f"{__app_name__} {get_display_version()}", "game_version": plan.gap[1],
           "save_date": plan.save_date,      # the game date: phase two runs only on a re-save of this date (DWP 02:48)
           "patches": [{"id": r.id, "pack": by_id.get(r.id, "")} for r in getattr(args, "results", [])],
           "inputs": {k: v for k, v in {**plan.inputs, "custom_faith_as": args.wos_shape}.items()
                      if v not in (None, {})},
           "prefilled": [f"{given}{value}" for given, value in plan.prefilled]}
    path = record.append_update(seed, Path(plan.save).stem, row)
    say(DEFAULT, f"  record        : {path}", "io")


def execute_rules(args, rules, user_packs, out: Path, state: dict | None = None, variables: dict | None = None) -> int:
    """Run ``rules`` on ``args.save`` and write ``out`` (and the custom-faith branches, the lint and the report):
    the body of ``migrate``, shared by ``update``, which passes the rules its plan chose, ``state`` (its plan, for
    the report) and ``variables`` (the plan's, given or pre-filled). The results are left on ``args.results``
    (those of the first output), the input's hash on ``args.in_sha`` and each file written on ``args.written``."""
    patch_vars = variables if variables is not None else read_patch_vars(args.var or [], args.vars)
    args.written = []
    # S1: a rule whose prerequisites are not selected is refused before any work, naming them
    missing = missing_prerequisites(rules)
    if missing:
        raise ValueError("rule prerequisites missing: " + "; ".join(
            f"{rid} needs {', '.join(need)}" for rid, need in missing)
            + " (add them, or use --rules all,R14,R15,R16 for the full migration with the transplant)")
    shapes = ["faith", "rite"] if args.wos_shape == "both" else [args.wos_shape]
    reference = find_reference(args.reference)
    split = next((i for i, r in enumerate(rules) if r.id == "R10"), None)
    may_branch = split is not None and len(shapes) == 2 and reference is not None

    def outputs(branch: bool) -> list[tuple[Path, str | None]]:
        if not branch:
            return [(out, args.report)]
        return [(branch_path(out, s), str(branch_path(Path(args.report), s)) if args.report else None) for s in shapes]

    # path guards before the save is even read: every output this run could write
    _check_paths(args, outputs(False) + (outputs(True) if may_branch else []), existence=False)
    with spin(args) as sp:
        sp.update("reading the save")
        save = read_save_logged(args.save)
    source_gamestate = save.gamestate      # bytes: the rules replace it, never change it, so this stays the source
    for w in save.warnings:
        say(WARNING, f"WARNING: {w}", "io", err=True)
    # one output per custom-faith shape only when there is a custom faith to shape; otherwise one plain output
    branch = may_branch and bool(custom_faith_names(save.gamestate))
    _check_paths(args, outputs(branch), existence=True)        # before any rule runs
    installs = game_installs(args.game_dir)
    check_save_not_newer(save_versions(save.meta)["version"], installs[0] if installs else None)
    refuse_old_portrait_mods(args, installs[0].path if installs else None)      # before any rule runs
    in_sha = args.in_sha = sha256(save.to_bytes())
    ctx = RuleContext(game_dir=installs[0].path if installs else None,
                      reference=reference, wos_shape=shapes[0],
                      old_game_dir=Path(args.old_game_dir) if args.old_game_dir else None,
                      expansion_orders=not args.no_expansion_orders,
                      witness=Path(args.witness) if getattr(args, "witness", None) else None,
                      source_reference=Path(args.source_reference) if getattr(args, "source_reference", None)
                      else None)
    ctx.mod_dirs = workshop_mod_dirs(save.meta, ctx.game_dir)     # R23 reads their localization
    ctx.state["portrait_mods"] = portrait_mods_arg(args)            # R19's target layout (None: dlc_load.json)
    ctx.state["old_portrait_mods"] = portrait_mods_arg(args, "old_portrait_mods")   # its source (None: the save's)
    from .dna import DEFAULT_FACE_CHANGES
    fc = face_changes_arg(args)                       # --face-changes: not given, every change (0.4.8); none: 0.4.0's
    ctx.state["face_changes"] = list(DEFAULT_FACE_CHANGES) if fc is None else fc
    if getattr(args, "dna_setup", None) is not None:
        ctx.state["dna_setup"] = args.dna_setup                     # update: the layouts its plan printed
    ctx.state["game_installs"] = installs                         # the report lists them
    ctx.state["save_versions"] = save_versions(save.meta)
    ctx.state["user_packs"] = [up.as_dict() for up in user_packs]           # the report lists them
    ctx.state["patch_vars"] = patch_vars
    from .choices import Asker, read_auto
    # the player's choices (goal 2026-11-19__22-43-27, S4): asked only at a terminal, never under --dry-run or --no-ask
    auto_answers, auto_sources = read_auto(getattr(args, "auto", None))
    ctx.state["asker"] = Asker(auto=auto_answers, sources=auto_sources,
                               interactive=(interactive() and getattr(args, "ask", None) is not False
                                            and not getattr(args, "dry_run", False)))
    ctx.state.update(state or {})
    known = None         # what the game and the mods define: read once, shared by both outputs
    ref_gamestate = [None]   # the reference's gamestate, read with `known`: lint compares the save's titles to it
    lint_errors = 0

    def lint_of(s):
        nonlocal known, lint_errors
        if args.no_lint:
            return None
        # the fresh-game title comparison only when the transplant ran: without R14 the save lacks every title the
        # target version added, by the user's choice, and that is not an error in the output
        transplanted = any(r.id == "R14" for r in rules)
        # timed like the rules (the timing channel, -v): lint and the land check are half of a 1.20-path update, and
        # with the output going to a file nothing said so (the stage profile of 2026-11-25)
        with spin(args) as sp:
            if known is None:
                sp.update("reading what the game and the mods define (lint)")
                t = time.perf_counter()
                ref_g = ref_gamestate[0] = read_save(reference).gamestate if reference else None
                mods, missing = (listed_workshop_mods(save.meta, ctx.game_dir) if args.lint_mods == "save"
                                 else ([], []))
                known = load_game_data(ctx.game_dir, ref_g, mods, mods_missing=missing,
                                       reference_name=str(reference) if reference else None,
                                       dna_length=target_dna_length(ctx.game_dir, args, ctx.state.get("dna_setup")))
                say(EXTRA, f"  {'':3} {'lint: the game data':22} {time.perf_counter() - t:6.1f}s", "timing", err=True)
            sp.update("checking the output (lint)")
            t = time.perf_counter()
            rep = lint_gamestate(s.gamestate, known=known, reference=ref_gamestate[0] if transplanted else None,
                                 game_dir=ctx.game_dir, predecessors=ctx.state.get("successor_levels"))
            say(EXTRA, f"  {'':3} {'lint: the checks':22} {time.perf_counter() - t:6.1f}s", "timing", err=True)
        lint_errors += rep.errors
        return rep

    def land_of(s, results):
        """B3's land check: the "before" (``land_before``: the witness in the repair pass) against this output
        (``land.land_check``); skipped with the other checks. The report says which "before" it was."""
        if args.no_lint:
            return None
        from .land import land_check
        before, said = land_before(save, source_gamestate, ctx)
        # the dead-title rule's mappings, so a title R15 renamed on purpose (its holder keeps the successor) is not
        # counted as gone
        succ = {m.key: list(m.successors) for m in ctx.state.get("dead_titles", ())} or None
        with spin(args) as sp:
            sp.update(f"checking the realm's land ({said} against the output)")
            t = time.perf_counter()
            rep = land_check(before, s.gamestate, results, succ)
            say(EXTRA, f"  {'':3} {'the land check':22} {time.perf_counter() - t:6.1f}s", "timing", err=True)
        rep["before"] = said
        return rep

    def failed(results) -> bool:
        """A patch that failed (an ``expect`` that did not hold, a run command that failed) stops the migration:
        each is printed with its message and nothing is written (exit 5)."""
        bad = [r for r in results if r.extra.get("failed")]
        for r in bad:
            say(ERROR, f"ERROR: patch {r.id} ({r.name}) failed: {r.extra['failed']}", "rules", err=True)
            for line in r.extra.get("stderr") or []:
                say(ERROR, f"    {line}", "rules", err=True)
        if bad:
            later = max(r.extra.get("not_run", 0) for r in bad)
            stopped = (f"; the update stopped there, {later} later patch(es) not run" if later else "")
            say(ERROR, f"ERROR: {len(bad)} patch(es) failed{stopped}; nothing written", "rules", err=True)
        return bool(bad)

    def nothing_to_write(results) -> bool:
        """S9/S11: every selected rule edited 0 (the save is already at the target, or nothing matched): write
        nothing, say so with the counts, exit 0; --force does not change that."""
        if sum(r.edited for r in results):
            return False
        say(MINIMAL, f"nothing to write: {len(results)} rules ran and edited 0 "
                     f"(matched {sum(r.matched for r in results):,}); the save is already migrated, or nothing in "
                     "it matched", "rules")
        for r in results:
            note = f"  ({r.extra['skipped']})" if "skipped" in r.extra else ""
            say(DEFAULT, f"    {r.id:3} {r.name:22} matched {r.matched:>8,}  edited {r.edited:>8,}{note}", "rules")
        return True

    if not branch:
        with spin(args) as sp:
            results = run_rules_timed(save, rules, ctx, sp.update)
        args.results = results
        if failed(results):
            return 5
        if nothing_to_write(results):
            return 0
        _emit(args, save, results, out, args.report, ctx, in_sha, lint_of(save), land_of(save, results))
    else:
        # both shapes: run the shared rules once, branch at R10
        total = split + len(shapes) * (len(rules) - split)
        with spin(args) as sp:
            shared = run_rules_timed(save, rules[:split], ctx, sp.update, total=total)
        if failed(shared):
            return 5
        runs = []
        for k, shape in enumerate(shapes):  # every shape runs before any is written: a failure leaves no output
            s2 = copy.deepcopy(save)
            c2 = copy.copy(ctx)
            c2.state = copy.deepcopy(ctx.state)
            c2.wos_shape = shape
            with spin(args) as sp:
                runs.append((shape, s2, c2, shared + run_rules_timed(
                    s2, rules[split:], c2, sp.update, first=split + 1 + k * (len(rules) - split), total=total,
                    note=f", {shape} shape")))
            if any(r.extra.get("failed") for r in runs[-1][3][len(shared):]):
                break                                   # the other shape would be written by neither: stop now
        args.results = runs[0][3]
        if failed([r for *_, results in runs for r in results[len(shared):]]):
            return 5
        for shape, s2, c2, results in runs:
            if nothing_to_write(results):
                continue
            _emit(args, s2, results, branch_path(out, shape),
                  str(branch_path(Path(args.report), shape)) if args.report else None, c2, in_sha, lint_of(s2),
                  land_of(s2, results))
    if lint_errors:
        say(ERROR, f"ERROR: lint found {lint_errors} error(s) in the output; it was written so it can be inspected "
                   "(see the lint lines above)", "lint", err=True)
        return 4
    return 0


def print_lint(rep, indent: str = "  ", level: int = DEFAULT) -> None:
    """The lint verdict and findings. ``level`` is DEFAULT inside migrate (narration) and MINIMAL for the lint
    command, where they are the result; the finding details stay at the same level for now (they may move to
    EXTRA once the plain output has been seen, director 2026-10-25)."""
    say(level, f"{indent}lint          : {rep.errors} error(s), {rep.count('warn')} warning(s), "
               f"{rep.count('reject')} family(ies) the game will log, {rep.count('info')} info", "lint")
    missing = rep.stats.get("mods_not_installed")
    if missing:
        say(DEFAULT, f"{indent}  {len(missing)} mod(s) the save lists are not installed, so these checks leave "
                     f"them out: {', '.join(missing)}", "lint")
    order = {"error": 0, "warn": 1, "reject": 2, "info": 3}
    for f in sorted(rep.findings, key=lambda f: order.get(f.severity, 9)):
        say(level, f"{indent}  {f.severity.upper():6} {f.gloss or f.check}: {f.count:,}", "lint")
        if f.gloss:     # the game's own wording (the check's name) stays visible, so it can be found in error.log
            say(level, f"{indent}          {'game log' if f.severity == 'reject' else 'check'}: {f.check}", "lint")
        for ex in f.examples[:5 if f.severity != 'info' else 12]:
            say(level, f"{indent}          {ex}", "lint")
        if f.note and f.severity != "info":
            say(level, f"{indent}          ({f.note})", "lint")
    for s in rep.skipped:
        say(DEFAULT, f"{indent}  skipped: {s}", "lint")


def _line(v: str | None) -> str | None:
    return ".".join(v.split(".")[:2]) if v else None


def reference_how(explicit: str | None) -> str:
    """How ``find_reference`` came by its save: named with --reference, from $CK3_REFERENCE_SAVE, or this
    repository's developer default (a path relative to the working folder, so it exists only when lint runs from a
    checkout of this repository; a PyPI install run anywhere else has no reference unless one is given)."""
    if explicit is not None:
        return "named with --reference"
    if os.environ.get("CK3_REFERENCE_SAVE"):
        return "from CK3_REFERENCE_SAVE"
    return "this repository's developer default"


def lint_frame(save_version: str | None, ref_name: str | None, ref_version: str | None, ref_how: str | None,
               installed: str | None, explicit_target: str | None) -> dict:
    """What standalone lint compares a save with, decided once and said every time (E25, the director's ruling of
    2026-11-24). Returns ``{"target", "target_from", "keep_reference", "lines": [(warn?, text)]}``.

    The target game is ``--target`` when given, else the installed game's version line, else the save's own. Not
    the save's stamp first: the 1.21 step writes a save stamped 1.20 on purpose, for the game to convert at its first
    load (R33), and lint then warned on every such output linted with the right reference, while comparing it in
    silence with the 1.20 default it is leaving. A reference of another line than the target is set aside when it
    was found by default, and used with a warning when the player named it; either way a line says so."""
    sl, rl = _line(save_version), _line(ref_version)
    if explicit_target:
        target, target_from = _line(explicit_target), "given with --target"
    elif installed:
        target, target_from = _line(installed), "the installed game"
    else:
        target, target_from = sl, "the save's own version; the installed game's version could not be read"
    lines: list[tuple[bool, str]] = [(False, f"Target game: {target or 'unknown'} ({target_from}).")]
    keep = ref_name is not None
    if keep and rl and target and rl != target:
        if ref_how == "named with --reference":
            lines.append((True, f"WARNING: --reference {ref_name} is a {rl} save, and the target game is {target}. "
                                "Checks that compare with it may report differences that come only from the "
                                "version."))
        else:
            keep = False
            lines.append((True, f"The reference save found by default ({ref_name}) is a {rl} save, not one from "
                                f"the target game ({target}). It was set aside. Give --reference with a {target} "
                                "save to run the checks that compare with a fresh game."))
    if keep:
        lines.append((False, f"Compared with: {ref_name}, a {rl or 'version unknown'} save ({ref_how})."))
    else:
        lines.append((False, "Compared with: no reference save. The fresh-game title check is skipped. The field "
                             "check uses the shipped baseline for the save's own version, where one ships."))
    order = compare_versions(sl, target) if sl and target else None
    if order == -1:
        lines.append((False, f"This save is from {sl}. The {target} game converts it when it first loads it, and "
                             f"the checks compare it with {target}."))
    elif order == 1:
        lines.append((True, f"WARNING: this save is from {sl}, newer than the target game ({target}). That game "
                            "will refuse to load it."))
    return {"target": target, "target_from": target_from, "keep_reference": keep, "lines": lines}


def run_lint(save, args, reference_path: Path | None):
    installs = game_installs(getattr(args, "game_dir", None))
    game_dir = installs[0].path if installs else None
    only = lint_only(args)
    if getattr(args, "no_keys", False) or (only is not None and not {"keys", "families"} & only):
        # the game data is loaded only when a check that needs it is asked for
        return lint_gamestate(save.gamestate, keys=False, game_dir=game_dir, only=only)
    from .baselines import game_version
    reference = read_save(reference_path).gamestate if reference_path else None
    # a reference of another version line than the target compares the save with the wrong game: on 1.21 the
    # project's 1.20 default reported 17,680 "missing" titles that the 1.21 reference does not (2026-11-17)
    frame = lint_frame(game_version(save.gamestate), reference_path.name if reference_path else None,
                       game_version(reference) if reference is not None else None,
                       reference_how(getattr(args, "reference", None)) if reference_path else None,
                       installs[0].version if installs else None, getattr(args, "target", None))
    for warn, text in frame["lines"]:
        # MINIMAL, the verdict's own level: what lint compared with is said every time (the director, 2026-11-24)
        say(WARNING if warn else MINIMAL, text, "lint", err=warn)
    if not frame["keep_reference"]:
        reference, reference_path = None, None
    mods, missing = listed_workshop_mods(save.meta, game_dir) if getattr(args, "mods", "save") == "save" else ([], [])
    data = load_game_data(game_dir, reference, mods, mods_missing=missing,
                          reference_name=str(reference_path) if reference_path else None,
                          dna_length=target_dna_length(game_dir, args))
    return lint_gamestate(save.gamestate, known=data, reference=reference, game_dir=game_dir, only=only)


def _edit_flags(args) -> list[str]:
    """``edit``'s own flags may come after the edit's values (``edit <save> set-sex 78307 male --dry-run``); take
    them out of the trailing values, which belong to the edit."""
    rest, vals = [], list(args.values or [])
    while vals:
        t = vals.pop(0)
        if t == "--dry-run":
            args.dry_run = True
        elif t == "--yes":
            args.yes = True
        elif t == "--force":
            args.force = True
        elif t == "--in-place":
            args.in_place = True
        elif t == "--bak":
            args.bak = True
        elif t == "--no-bak":
            args.no_bak = True
        elif t == "--dangerous":
            args.dangerous = True
        elif t == "--list":
            args.list = True
        elif t in ("-o", "--output") and vals:
            args.output = vals.pop(0)
        else:
            rest.append(t)
    return rest


def cmd_edit(args) -> int:
    """``ck3update edit <save> <edit> [values]``: plan the edit, show it, ask at a terminal unless --yes, write
    ``<save stem>__<edit>.ck3`` beside the original (2026-11-06 front-door DWP, addendum 2026-11-09, U2)."""
    from . import edit as E
    values = _edit_flags(args)
    if args.list or not args.edit:
        version = seed = None
        if args.save and Path(args.save).is_file():      # with a save: mark the edits that are for other saves.
            try:                                         # The meta block and the first megabyte are enough.
                from .plan import read_light
                light = read_light(Path(args.save))
                version, seed = save_versions(light.meta).get("version"), light.random_seed
            except (ValueError, OSError):
                version = seed = None
        rows = E.listing(version, seed)
        w = [max(len(r[i]) for r in rows) for i in range(4)]
        say(MINIMAL, "EDITS  ck3update edit <save> <name> [values]", "rules")
        for r in rows:
            say(MINIMAL, "  " + "  ".join(r[i].ljust(w[i]) for i in range(4)) + "  " + r[4], "rules")
        say(MINIMAL, "`ck3update help <name>` says what an edit takes and does.", "rules")
        return 0
    save_path = Path(args.save)
    if args.bak and args.no_bak:
        raise ValueError("--bak and --no-bak contradict each other")
    if args.in_place and args.output:
        raise ValueError("--in-place writes the edit under the save's own name; it does not take -o")
    found = E.find_edit(args.edit) if args.edit != "revert" else None
    if found is not None and found.role == "view":       # a view shows; nothing is planned, asked or written
        for line in E.run_view(save_path, args.edit, values, dangerous=args.dangerous):
            say(MINIMAL, line, "rules")
        return 0
    out = Path(args.output) if args.output else None
    if args.in_place:                  # written beside under a temporary name, verified, then swapped in
        out = save_path.with_name(f"{save_path.stem}.ck3update-tmp.ck3")
    try:
        p = E.plan_revert(save_path, values, out=out) if args.edit == "revert" else \
            E.plan_edit(save_path, args.edit, values, out=out, dangerous=args.dangerous)
    except E.NothingToChange as exc:   # the save is already as asked: a result, not an error. Nothing is written.
        say(MINIMAL, str(exc), "rules")
        say(MINIMAL, "nothing written", "io")
        return 0
    say(MINIMAL, f"EDIT   {p.edit.name}: {p.edit.title}", "rules")
    say(MINIMAL, f"  save   : {save_path}", "io")
    say(MINIMAL, f"  target : {p.what}", "rules")
    # at most ten change lines, for every edit and revert; -v shows them all (a bulk edit such as
    # repair-artifacts all plans thousands; the ledger keeps every one either way)
    every = get_output().is_level_active(EXTRA, "rules")
    shown = p.changes if every else p.changes[:10]
    for c in shown:
        say(DEFAULT, f"  change at {c.offset:,}: {c.before[:80]!r} -> {c.after[:80]!r}", "rules")
    if len(p.changes) > len(shown):
        say(DEFAULT, f"  ... {len(p.changes) - len(shown):,} more with -v", "rules")
    say(MINIMAL, f"  output : {p.out}", "io")
    if p.save.header.kind in TEXT_KINDS:   # the writer produces kind 02 only; said, since the kind differs from the input's
        say(MINIMAL, "  note   : this save is uncompressed; the copy is written compressed (the game reads both)", "io")
    if args.dangerous:
        say(MINIMAL, "  --dangerous: " + (p.note or "this edit's pack does not leave this save out, so nothing was "
                                          "overridden") + "; the ledger marks the run", "rules")
    if args.dry_run:
        say(MINIMAL, "dry run: nothing written", "io")
        return 0
    if not args.yes and interactive():
        sys.stderr.write(f"Write {p.out.name}? [y/N] ")
        sys.stderr.flush()
        try:
            answer = sys.stdin.readline()
        except (EOFError, OSError):
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            say(MINIMAL, "not written", "io")
            return 1
    backup = want_backup(args) if args.in_place else True
    bak = save_path.with_name(save_path.stem + ".bak.ck3")
    if args.in_place and backup and bak.exists() and not args.force:
        raise OutputExistsError(f"the backup {bak} already exists (use --force to replace it)")
    if args.in_place and sha256(save_path.read_bytes()) != p.ctx.input_sha256:
        # the game (or anything) saved over it while the plan was on screen: its newer bytes must not be replaced
        raise E.EditError(f"{save_path.name} has changed since it was read; nothing was written. Run the edit "
                          "again on the save as it is now")
    res = E.write_planned(p, force=args.force or args.in_place)
    if args.in_place:
        tmp, tmp_led = p.out, E.ledger_path(p.out)
        swap = swap_in_place(tmp, save_path, bak, None, backup=backup)
        if swap:                       # undone: the save keeps its name, and so its own ledger stays beside it
            return swap
        if backup and E.ledger_path(save_path).is_file():   # the backup keeps the original's own ledger
            os.replace(E.ledger_path(save_path), E.ledger_path(bak))
        led = json.loads(tmp_led.read_text(encoding="utf-8"))
        led["save"] = save_path.name
        atomic_write(E.ledger_path(save_path), json.dumps(led, indent=1) + "\n")
        tmp_led.unlink()
        return 0
    say(MINIMAL, f"wrote: {res.path}", "io")
    say(DEFAULT, f"  sha256        : {res.sha256}", "io")
    return 0


def lint_only(args) -> set[str] | None:
    """The checks ``--check`` names (comma lists allowed, repeatable), or None for all; an unknown name is refused
    with the list."""
    from .lint import checks_available
    if not getattr(args, "check", None):
        return None
    names = {n.strip() for spec in args.check for n in spec.split(",") if n.strip()}
    unknown = sorted(names - set(checks_available()))
    if unknown or not names:
        raise SystemExit(f"error: no lint check named {', '.join(unknown) or repr('')}; "
                         f"the checks: {', '.join(checks_available())}")
    return names


def cmd_lint(args) -> int:
    if args.list_checks:
        from .lint import checks_available
        print("\n".join(checks_available()))
        return 0
    if not args.save:
        raise SystemExit("error: lint needs a save (or --list-checks)")
    save = read_save_logged(args.save)
    for w in save.warnings:
        say(WARNING, f"WARNING: {w}", "io", err=True)
    rep = run_lint(save, args, find_reference(args.reference))
    say(MINIMAL, f"lint: {save.source}", "lint")
    print_lint(rep, level=MINIMAL)
    land = None
    if getattr(args, "before", None):
        # B3: the land check on a save the game wrote back, against the save it loaded (report only: the exit code
        # stays lint's)
        from .land import Land, holders_left_with_nothing, land_lost, titles_gone
        before = read_save_logged(args.before)
        lb, la = Land(before.gamestate), Land(save.gamestate)
        land = {"before": str(args.before), "realm_titles_held_outside": land_lost(lb, la),
                "realm_titles_gone": titles_gone(lb, la, _before_successors(before, args), kept := []),
                "realm_titles_succeeded_by_same_holder": kept,
                "realm_holders_left_with_nothing": holders_left_with_nothing(lb, la),
                "baronies_at_load": {"change_hands": [], "stay": [], "game_decides": []}}
        print_land(land, level=MINIMAL)
    if args.json:
        data = rep.as_dict(items=True)              # every item, so a count can be checked against its list
        if land is not None:
            data["land_check"] = land
        atomic_write(Path(args.json), json.dumps(data, indent=2, ensure_ascii=False))
        say(DEFAULT, f"  report        : {args.json}", "io")
    return 4 if rep.errors else 0


def find_rule(token: str):
    """The built-in rule a token names (its id or its name, any case; the registry, then the later built-in packs:
    ``rules.find``, X3); unknown ones are refused, listing the registry's ids."""
    from .rules import find
    rule = find(token)
    if rule is None:
        raise ValueError(f"unknown rule {token!r}; known: {', '.join(f'{r.id}={r.name}' for r in REGISTRY)}")
    return rule


def select_rules(spec: str, include_off: tuple[str, ...] = ()) -> list:
    """``rules.select`` with the player's config applied: a rule turned off (``disable``) is left out of ``all``
    and the leaving out is said in one line; a rule named in ``spec`` runs anyway (an explicit choice beats the
    config)."""
    rules = select(spec, include_off=include_off)
    off = set(disabled_ids())
    if not off:
        return rules
    named = {find_rule(t).id for t in spec.split(",")
             if t.strip() and t.strip().lower() != "all" and not t.strip().startswith("-")}
    named |= {find_rule(t).id for t in include_off}
    skipped = [r.id for r in rules if r.id in off and r.id not in named]
    if skipped:
        say(MINIMAL, skipped_by_config(skipped), "rules")
    return [r for r in rules if r.id not in skipped]


GAMEDIFF_SHOWN = 30          # keys listed per line before "... and N more (see --json)"


def _keys_line(keys: list[str]) -> str:
    more = len(keys) - GAMEDIFF_SHOWN
    return ", ".join(keys[:GAMEDIFF_SHOWN]) + (f", ... and {more} more (see --json)" if more > 0 else "")


def cmd_gamediff(args) -> int:
    """Two game folders compared by definition; with --save, which removed or changed keys the save names. Reads
    only; writes nothing but --json."""
    from . import gamediff as gd
    old, new = Path(args.old), Path(args.new)
    a, b = gd.read_definitions(old), gd.read_definitions(new)
    diffs = gd.compare(a, b)
    say(MINIMAL, f"compared {old} ({a.files} files) with {new} ({b.files} files)", "gamediff")
    for group, d in diffs.items():
        say(MINIMAL, f"{group}: {len(d.added)} added, {len(d.removed)} removed, {len(d.changed)} changed", "gamediff")
        for label, keys in (("added", d.added), ("removed", d.removed), ("changed", d.changed)):
            if keys:
                say(DEFAULT, f"  {label:8}: {_keys_line(keys)}", "gamediff")
    totals = [sum(len(getattr(d, k)) for d in diffs.values()) for k in ("added", "removed", "changed")]
    say(MINIMAL, f"total: {totals[0]} added, {totals[1]} removed, {totals[2]} changed, in {len(diffs)} folder(s)",
        "gamediff")
    report = {"old": str(old), "new": str(new), "files": {"old": a.files, "new": b.files},
              "groups": {g: d.as_dict() for g, d in diffs.items()}}
    if args.save:
        save = read_save(args.save)
        uses = gd.used_by_save(diffs, gd.save_names(save.gamestate))
        n = sum(len(v["removed"]) + len(v["changed"]) for v in uses.values())
        say(MINIMAL, f"the save names {n} of the removed or changed keys ({args.save}):", "gamediff")
        for kind, v in uses.items():
            for label in ("removed", "changed"):
                if v[label]:
                    say(MINIMAL, f"  {kind:10} {label:8}: {_keys_line(v[label])}", "gamediff")
        if not uses:
            say(MINIMAL, "  none: nothing it names was removed or changed", "gamediff")
        report["save"] = {"path": str(args.save), "uses": uses}
    if args.json:
        atomic_write(Path(args.json), json.dumps(report, indent=1, ensure_ascii=False))
        say(DEFAULT, f"  report        : {args.json}", "io")
    return 0


SOAK_EXIT = {"clean exit": 0, "crash on exit": 6, "crash while running": 6, "did not load": 7, "did not exit": 7}


def cmd_soak(args) -> int:
    """Load a save in the game, run it, close it through Exit to Desktop, say how it ended (soak.py). STARTS THE
    GAME. Exit 0 clean exit, 2 refused (nothing changed), 6 a crash, 7 did not load or did not exit, 8 a guard check
    failed (an autosave or dlc_load.json not put back: the run folder holds the originals)."""
    from . import soak as sk
    if args.game:
        install = Path(args.game)
    else:
        game = find_game_dir(None)
        if game is None:
            say(ERROR, "ERROR: no game install found; give --game <the folder that holds 'binaries' and 'game'>",
                "io", err=True)
            return 2
        install = game.parent
    exit_after = args.exit_after if args.exit_after is not None else int(args.minutes * 60)
    try:
        res = sk.soak(Path(args.save), install=install, docs=Path(args.docs) if args.docs else None,
                      run_dir=Path(args.run_dir) if args.run_dir else None, exit_after=exit_after,
                      speed=args.speed, mods=args.mods, say=lambda m: say(DEFAULT, f"  {m}", "io"))
    except sk.SoakRefused as exc:
        say(ERROR, f"ERROR: soak refused: {exc}", "io", err=True)
        return 2
    say(MINIMAL, f"soak: {res.outcome}{' (' + res.detail + ')' if res.detail else ''}", "io")
    for what, ok in res.checks:
        say(MINIMAL if ok else ERROR, f"  {what}: {'put back and verified' if ok else 'NOT VERIFIED'}", "io",
            err=not ok)
    say(MINIMAL, f"  run folder: {res.run_dir}", "io")
    if not all(ok for _, ok in res.checks):
        return 8
    return SOAK_EXIT.get(res.outcome, 7)


def check_verdict(g: bytes, p, ctx, save_file, pack_vars: dict, may_run: bool) -> tuple[str, str]:
    """A patch's verdict for ``check``: declarative patches by the engine; a run patch by its done check (its
    ``done_command`` only when ``may_run``: a trusted pack, or --allow-run)."""
    if p.kind != "run":
        return verdict(g, p, ctx)
    try:
        return run_verdict(g, p, save_file=Path(save_file), values=dict(pack_vars), may_run=may_run)
    except PatchError as exc:
        return "unknown", f"done_command not run: {exc}"


def cmd_check(args) -> int:
    """Each selected patch's verdict on this save, read only: needed, done, unknown (code and run patches, and
    Python rules with no declarative patch in the shipped pack) or fails (exit 5). Each is judged on the save as it
    is, not after the patches before it."""
    rules = select_rules(rules_with_no_dna(args.rules if args.rules is not None else "all", args))
    save = read_save_logged(args.save)
    for w in save.warnings:
        say(WARNING, f"WARNING: {w}", "io", err=True)
    g = save.gamestate
    ctx = RuleContext()
    shipped = read_pack().patches
    from .detect import Env, detect
    gd = find_game_dir(getattr(args, "game_dir", None))
    refuse_old_portrait_mods(args, gd)
    from . import dna as DNA
    from .discover import game_version
    env = Env(game_dir=gd, patches=shipped, mod_dirs=workshop_mod_dirs(save.meta, gd),
              dna=DNA.setup(save_meta=save.meta, game_dir=gd, portrait_mods_given=portrait_mods_arg(args),
                            old_portrait_mods=portrait_mods_arg(args, "old_portrait_mods"),
                            target_version=game_version(gd), face_changes=face_changes_arg(args),
                            gamestate=lambda: save.gamestate) if gd else None)
    rows = []
    for r in rules:
        p = shipped.get(r.id)
        if p is not None and p.kind == "declarative":
            rows.append((r.id, r.name, *verdict(g, p, ctx)))
        else:
            d = detect(r.id, g, env)          # the rule's detector, read only (detect.py); "unknown" without one
            detail = d.line().split(": ", 1)[1] + (f" (e.g. {', '.join(d.examples[:3])})" if d.examples else "")
            rows.append((r.id, r.name, d.state, detail))
    # the player's own packs, read only like --pack folders (no code of theirs is imported or run)
    ensure_packs_dir()
    off = set(disabled_ids())
    for up in find_user_packs().packs:
        may_run = up.state == "runs" or args.allow_run
        rows += [(p.id, p.name, *check_verdict(g, p, ctx, args.save, up.vars, may_run))
                 for p in up.pack.ordered() if p.default and p.id not in off]
    for folder in args.pack or []:
        pack = read_pack(folder)                  # read only: no code of the pack is imported
        rows += [(p.id, p.name, *check_verdict(g, p, ctx, args.save, {}, args.allow_run))
                 for p in pack.ordered() if p.default]
    width = max((len(name) for _, name, _, _ in rows), default=0)
    for pid, name, v, detail in rows:
        say(MINIMAL, f"  {pid:4} {name:{width}}  {v:7}  {detail}", "rules")
    counts = {k: sum(1 for row in rows if row[2] == k) for k in ("needed", "done", "unknown", "fails")}
    say(MINIMAL, f"{len(rows)} patch(es): {counts['needed']} needed, {counts['done']} done, {counts['unknown']} "
                 f"unknown, {counts['fails']} fail(s)", "rules")
    if counts["fails"]:
        say(ERROR, f"ERROR: {counts['fails']} patch(es) would fail on this save (see the lines marked fails)",
            "rules", err=True)
        return 5
    return 0


def target_dna_length(game_dir, args, st=None) -> int | None:
    """The DNA length lint expects: the target layout's (the installed game's genes plus the portrait mods the
    player loads with: --portrait-mods, else dlc_load.json); None without a game folder that has genes."""
    if game_dir is None:
        return None
    from . import dna as DNA
    layout = st.target if st is not None else DNA.target_layout(game_dir, portrait_mods_arg(args))[0]
    return layout.length if layout.places else None


FACE_CHANGES = ("renames", "merges", "fallback", "known-genes")   # R19's changes beyond 0.4.0's (see dna.py)


def face_changes_arg(args) -> list[str] | None:
    """--face-changes as a list of known change names ('none' or '' for none), or None when not given."""
    given = getattr(args, "face_changes", None)
    if given is None:
        return None
    names = [x.strip() for x in given.split(",") if x.strip() and x.strip() != "none"]
    unknown = [n for n in names if n not in FACE_CHANGES]
    if unknown:
        raise ValueError(f"--face-changes \"{unknown[0]}\" is not a known change; known: none, {', '.join(FACE_CHANGES)}")
    return names


def refuse_old_portrait_mods(args, game_dir) -> None:
    """migrate and check (no plan): an --old-portrait-mods entry naming no installed mod and no folder is refused."""
    given = portrait_mods_arg(args, "old_portrait_mods")
    if given:
        from .dna import unresolved
        bad = unresolved(given, game_dir)
        if bad:
            raise ValueError(f"--old-portrait-mods \"{bad[0]}\" is no installed Workshop mod and no folder; give the "
                             "Workshop id of an installed mod, or the folder of the save's own build of the mod")


def rules_with_no_dna(spec: str, args) -> str:
    """--no-dna: the same as leaving R19 out (--rules -R19)."""
    return spec + ",-R19" if getattr(args, "no_dna", False) else spec


def portrait_mods_arg(args, name: str = "portrait_mods") -> list[str] | None:
    """--portrait-mods (or --old-portrait-mods) as a list (empty: vanilla), or None when not given."""
    v = getattr(args, name, None)
    return None if v is None else [x.strip() for x in v.split(",") if x.strip()]


def skipped_by_config(skipped: list[str]) -> str:
    """The line for rules --rules all leaves out because the config turned them off: "name it" for one rule,
    "name them" for several."""
    it = "it" if len(skipped) == 1 else "them"
    return (f"skipped by your config: {', '.join(skipped)} (name {it} in --rules to run {it} anyway, or "
            "`ck3update enable <id>`)")


def find_rule_or_user_patch(token: str):
    """A built-in rule (the registry, then the later built-in packs' patches), else a patch of the player's own
    packs (a fix or an edit), by id or name (any case); refused when none."""
    from .rules import find
    t = token.strip().lower()
    if find(token) is None:                        # not a built-in rule (registry or later pack, X3)
        for up in find_user_packs().packs:
            p = next((p for p in up.pack.patches.values() if t in (p.id.lower(), p.name.lower())), None)
            if p is not None:
                return p
    return find_rule(token)


def cmd_disable(args) -> int:
    rule = find_rule_or_user_patch(args.rule)
    ids = disabled_ids()
    path = write_disabled(ids + [rule.id])
    note = "was already turned off" if rule.id in ids else "is turned off"
    say(MINIMAL, f"{rule.id} ({rule.name}) {note}: `--rules all` leaves it out (config: {path})", "rules")
    return 0


def cmd_enable(args) -> int:
    rule = find_rule_or_user_patch(args.rule)
    ids = disabled_ids()
    if rule.id not in ids:
        say(MINIMAL, f"{rule.id} ({rule.name}) was not turned off; nothing to change", "rules")
        return 0
    path = write_disabled([i for i in ids if i != rule.id])
    say(MINIMAL, f"{rule.id} ({rule.name}) is turned back on (config: {path})", "rules")
    return 0


def cmd_disabled(args) -> int:
    ids = disabled_ids()
    names = {r.id: r.name for r in REGISTRY}
    names.update({p.id: p.name for p in later_patches()})
    names.update({p.id: p.name for up in find_user_packs().packs for p in up.pack.patches.values()})
    for i in ids:
        say(MINIMAL, f"{i:4} {names.get(i, '(not a known rule)')}", "rules")
    if not ids:
        say(MINIMAL, "no rules are turned off", "rules")
    say(DEFAULT, f"(config: {config_path()})", "rules")
    return 0


def cmd_rules(args) -> int:
    for r in REGISTRY:
        flag = "" if r.default else "  (opt-in)"
        say(MINIMAL, f"{r.id:3} {r.name:22} since {r.since:28} {r.description}{flag}", "rules")
    ensure_packs_dir()
    for up in find_user_packs().packs:
        for p in up.pack.ordered():
            flag = "" if p.default else ", opt-in"
            say(MINIMAL, f"{p.id:3} {p.name:22} since {p.since:28} {p.title}  (your pack {up.id}: {up.state}{flag})",
                "rules")
    return 0


def _patch_help(p, pack_id: str, rule=None) -> list[str]:
    """The `help` lines of one patch (or built-in rule)."""
    out = [f"{p.id} {p.name}: {p.title}",
           f"  pack      : {pack_id}",
           f"  since     : {p.since}",
           f"  default   : {'on' if p.default else 'off (opt-in: name it in --rules)'}"]
    if rule is not None and rule.description != p.title:
        out.append(f"  changes   : {rule.description}")
    if p.requires:
        out.append(f"  requires  : {', '.join(p.requires)}")
    kind = {"declarative": "edits (a patch.toml)", "script": f"Python code ({p.script})",
            "run": "a program run over the save"}[p.kind]
    out.append(f"  kind      : {kind}")
    needs = list(p.run["needs_help"].items()) if p.run else []
    if "reference" in p.needs:
        needs.insert(0, ("reference", "a save written by the game's version at the save's date (--reference)"))
    elif "reference_or_source" in p.needs:
        needs.insert(0, ("reference", "a save written by the game's version at the save's date (--reference), or "
                                      "the 1.20 reference the save was converted from (--source-reference)"))
    for name, text in needs:
        out.append(f"  needs     : {name}" + (f" -- {text}" if text else ""))
    if p.id in ("R14", "R15", "R16", "R17") and rule is not None:
        out.append("  selected  : with --transplant auto (or transplant = \"auto\" in the config) when the save is "
                   "below 1.13 and the game at or above it, and a reference is present; or by --rules")
    if p.done:
        out.append(f"  done when : {p.done['path']} has {p.done['key']}")
    elif p.run and p.run.get("done_command"):
        out.append(f"  done when : {' '.join(p.run['done_command'])} exits 0 (runs only for a trusted pack)")
    elif p.kind == "script":
        out.append("  done when : only running it tells")
    elif p.kind == "run":
        out.append("  done when : no done check (only running it tells)")
    else:
        out.append("  done when : none of its edits would change the save")
    return out


def _pack_help(pack, state: str, folder: str) -> list[str]:
    a = pack.applies or {}
    out = [f"{pack.id}: {pack.title}", f"  folder    : {folder}"]
    if state:
        out.append(f"  state     : {state}")
    out.append(f"  applies   : save {a.get('save', 'any')}; game {a.get('game', 'any')}" if a.get("save") or a.get("game")
               else "  applies   : any version (no version span declared)")
    if a.get("campaign"):
        out.append(f"  campaign  : {a['campaign']['name']} (only the save game whose random_seed is "
                   f"{a['campaign']['seed']})")
    if pack.after:
        out.append(f"  after     : {pack.after}")
    out.append(f"  patches   : {', '.join(pack.order)}")
    return out


def cmd_help(args) -> int:
    """What one rule, patch or pack is: its fields, read from the packs (built in and yours); nothing runs."""
    import difflib
    want = args.id.strip()
    shipped = read_pack()
    found = find_user_packs().packs
    packs = [(shipped, "built in", "(inside the package)")] + [(up.pack, up.state, str(up.folder)) for up in found]
    for pack, state, folder in packs:
        if want.lower() == pack.id.lower():
            for line in _pack_help(pack, "" if state == "built in" else state, folder):
                say(MINIMAL, line, "rules")
            return 0
    rules = {r.id: r for r in REGISTRY}
    for pack, _, _ in packs:
        for p in pack.ordered():
            if want.lower() in (p.id.lower(), p.name.lower()):
                for line in _patch_help(p, pack.id, rules.get(p.id) if pack is shipped else None):
                    say(MINIMAL, line, "rules")
                return 0
    from . import edit as E
    an_edit = E.lookup(want)
    if an_edit is not None:
        for line in E.help_lines(an_edit):
            say(MINIMAL, line, "rules")
        return 0
    names = [pack.id for pack, _, _ in packs] + [x for pack, _, _ in packs for p in pack.ordered()
                                                 for x in (p.id, p.name)] + [r[1] for r in E.listing()]
    close = difflib.get_close_matches(want, names, n=3)
    if re.fullmatch(r"[A-Za-z]{1,4}\d+", want):        # a patch id: its pack is not installed here
        raise ValueError(f"no pack found holds patch {want}; `ck3update packs` lists the packs found (your packs "
                         "folder and pack_dirs)" + (f"; did you mean: {', '.join(close)}" if close else ""))
    raise ValueError(f"no rule, patch or pack named {want!r}" + (f"; did you mean: {', '.join(close)}" if close else
                                                                ""))


def cmd_cache(args) -> int:
    """`cache where` and `cache clear [kind ...]`: what the tool keeps in its cache folder, kind by kind
    (cachekinds.py holds the list)."""
    from . import cachekinds as CK
    from .config import index_cache_on
    folder = CK.cache_dir()
    if args.action == "clear":
        try:
            done = CK.clear(args.kinds or None)
        except ValueError as exc:
            say(ERROR, f"ERROR: {exc}", "io", err=True)
            return 2
        n, size = sum(d[1] for d in done), sum(d[2] for d in done)
        parts = ", ".join(f"{d[1]} {d[0].label}" for d in done)
        say(MINIMAL, f"removed {n} file(s), {CK.human(size)}, from {folder}: {parts}", "io")
        return 0
    if args.kinds:
        say(ERROR, "ERROR: `cache where` takes no kind; it lists them all", "io", err=True)
        return 2
    say(MINIMAL, f"{folder}  (the cache is {'on' if index_cache_on() else 'off'}: [cache] index in the config)", "io")
    rows = CK.sizes()
    width = max(len(k.label) for k, _, _ in rows)
    for k, n, size in rows:
        say(MINIMAL, f"  {k.label:{width}}  {n:4d} file(s)  {CK.human(size):>10}   `cache clear {k.name}`", "io")
    return 0


def cmd_packs(args) -> int:
    """Each of the player's own packs found: folder, id, kind and whether it runs."""
    ensure_packs_dir()
    found = find_user_packs()
    for base, which, exists in found.scanned:
        say(MINIMAL, f"folder: {base}  ({which}{'' if exists else ', not found'})", "rules")
    width = max((len(up.id) for up in found.packs), default=0)
    for up in found.packs:
        camp = (up.pack.applies or {}).get("campaign")
        label = f"  (for the save game {camp['name']})" if camp else ""
        say(MINIMAL, f"  {up.id:{width}}  {up.kind:11}  {up.state:21}  {up.folder}{label}", "rules")
    for p in found.not_packs:
        say(MINIMAL, f"  (not a pack: no pack.toml)  {p}", "rules")
    if not found.packs:
        say(MINIMAL, "no packs of your own yet: see the README in the folder above", "rules")
    return 0


def _user_pack(pack_id: str):
    found = find_user_packs()
    up = next((u for u in found.packs if u.id == pack_id), None)
    if up is None:
        known = ", ".join(u.id for u in found.packs) or "none"
        raise ValueError(f"no pack of yours has the id {pack_id!r} (found: {known}; `ck3update packs` lists them)")
    return up


def cmd_trust(args) -> int:
    ensure_packs_dir()
    up = _user_pack(args.pack)
    trusted = trusted_packs()
    path = write_trusted({**trusted, up.id: up.hash})
    if up.kind == "declarative":
        say(MINIMAL, f"{up.id} runs no code (edits only); it runs without trust. Recorded anyway (config: {path})",
            "rules")
        return 0
    say(MINIMAL, f"{up.id} ({up.folder}) is trusted as its files are now (config: {path}). It runs:", "rules")
    for line in runs_what(up):
        say(MINIMAL, f"  {line}", "rules")
    say(MINIMAL, "If any file of the pack changes, it stops running until you trust it again.", "rules")
    return 0


def cmd_untrust(args) -> int:
    trusted = trusted_packs()
    if args.pack not in trusted:
        say(MINIMAL, f"{args.pack} was not trusted; nothing to change", "rules")
        return 0
    path = write_trusted({k: v for k, v in trusted.items() if k != args.pack})
    say(MINIMAL, f"{args.pack} is no longer trusted: its code patches will not run (config: {path})", "rules")
    return 0


NO_SCRIPTS_FOLDER = ("no scripts folder: give --scripts-dir <folder> or set CK3SM_SCRIPTS_DIR (the source "
                     "checkout's tests/one-offs is used only when running from one)")


def cmd_tools(args) -> int:
    """The tools add-on (tools.py): list, run or locate the toolbox and the standalone scripts. ``list`` shows the
    toolbox, and the scripts too with ``--dev`` or ``CK3UPDATE_TOOLS_ALL=1``; ``run`` and ``path`` find either kind
    by name. Exit 2 when it cannot start (no such tool; ``list --dev`` with no scripts folder); ``run`` otherwise
    returns the tool's exit code."""
    from . import tools
    folder = tools.scripts_dir(args.scripts_dir)
    try:
        if args.verb == "list":
            box = tools.toolbox_tools()
            dev = tools.dev_requested(args.dev)
            scripts = tools.list_tools(folder) if dev and folder is not None else []
            width = max((len(t.name) for t in box + scripts), default=0)
            names = {t.name for t in box}
            if dev:
                say(MINIMAL, "toolbox (ships with the package):", "io")
            for t in box:
                say(MINIMAL, f"{'  ' if dev else ''}{t.name:{width}}  {t.description}".rstrip(), "io")
            if dev and folder is not None:
                say(MINIMAL, f"scripts ({folder}):", "io")
                for t in scripts:
                    mark = f"[acts on the game: run needs {tools.ACTS_FLAG}] " if t.acts_on_game else ""
                    if t.name in names:
                        mark += "[a toolbox tool has this name: run and path find the toolbox's] "
                    say(MINIMAL, f"  {t.name:{width}}  {mark}{t.description}".rstrip(), "io")
            if dev and folder is None:
                say(ERROR, f"ERROR: {NO_SCRIPTS_FOLDER}", "io", err=True)
                return 2
            if not dev and folder is not None and folder.is_dir():
                count = sum(1 for p in folder.glob("*.py") if p.is_file())
                say(MINIMAL, f"({count} scripts in {folder} are not listed: `tools list {tools.DEV_FLAG}` or "
                             f"{tools.ALL_ENV}=1 lists them; `tools run <name>` runs one either way)", "io", err=True)
            return 0
        if args.verb == "path":
            say(MINIMAL, str(tools.find(folder, args.name).path), "io")
            return 0
        return tools.run(folder, args.name, args.args, allow_acts_on_game=args.acts_on_game,
                         out=lambda text: say(MINIMAL, text, "io"))
    except tools.ToolsError as exc:
        say(ERROR, f"ERROR: {exc}", "io", err=True)
        return 2


SETUP_COMMANDS = ["ck3update", "ck3-save-migrator"]       # the console scripts setup makes reachable
SETUP_DIST = "ck3-save-updater"
# names a `setup <name>` may give (dazzlecmd-lib's own advice spells it `python -m <package> setup <package>`)
SETUP_TARGETS = {*SETUP_COMMANDS, SETUP_DIST, "ck3_save_migrator"}


def cmd_setup(args) -> int:
    """Make the ``ck3update`` command reachable: dazzlecmd-lib's self-setup diagnoses where pip put the command
    and, on Windows, offers to add that folder to the user PATH. dazzlecmd-lib is imported here only: importing any
    of it loads the whole package (about 0.2 s), and no other command needs it. The exit code is its: 0 reachable
    (or made so), 1 still not."""
    if args.target and args.target not in SETUP_TARGETS:
        raise ValueError(f"setup makes this tool's own command reachable; {args.target!r} is not one of its names "
                         f"({', '.join(sorted(SETUP_TARGETS))})")
    try:
        from dazzlecmd_lib import self_setup
    except ImportError as exc:
        say(ERROR, f"ERROR: setup needs dazzlecmd-lib, which cannot be imported ({exc}); reinstall it: "
                   f"pip install --force-reinstall {SETUP_DIST}", "io", err=True)
        return 1
    return int(self_setup.run_self_setup(SETUP_COMMANDS, package_name=SETUP_DIST, assume_yes=args.yes,
                                         dry_run=args.dry_run, emit_shell_fix=args.shell_fix))


RULER_FLAGS = ("character", "title", "culture", "religion", "house", "birth")


def cmd_reference_mod(args) -> int:
    if (args.date is None) == (args.save is None):
        raise ValueError("give the date with --date, or a save to read it from with --save (one of the two)")
    date = args.date if args.date is not None else meta_date(read_save(args.save).meta)
    if args.save is not None:
        say(DEFAULT, f"date: {date} (meta_date of {args.save})", "io")
    given = {k: getattr(args, k) for k in RULER_FLAGS if getattr(args, k) is not None}
    game = None
    if any(k in given for k in NAMED_FLAGS) or len(given) < len(RULER_FLAGS):
        game = find_game_dir(args.game_dir)
    # --culture/--religion/--house/--title take the names the game shows as well as keys (after-goal-pass goal, S4)
    given, resolved = resolve_names(game, given)
    for line in resolved:
        say(DEFAULT, f"  {line}", "io")
    fields = dict(given, female=args.female, name=args.name or "", government=args.government or "feudal_government")
    if len(given) < len(RULER_FLAGS):
        # the missing fields come from the game's history files: the ruler given with --character, else one picked
        if game is None:
            raise ValueError("no game folder to pick the ruler from: give --game-dir, or every one of "
                             + ", ".join(f"--{k}" for k in RULER_FLAGS))
        pick = pick_ruler(game, date, character=given.get("character"))
        found = {"character": pick.character, "title": pick.title, "culture": pick.culture,
                 "religion": pick.religion, "house": pick.house, "birth": pick.birth}
        missing = [k for k in RULER_FLAGS if k not in given and not found[k]]
        if missing:
            raise ValueError(f"character {pick.character}'s history has no {', '.join(missing)}; give "
                             + ", ".join(f"--{k}" for k in missing))
        fields = {**found, **given, "female": args.female or pick.female, "name": args.name or pick.name,
                  "government": args.government or pick.government}
        say(MINIMAL, f"ruler: character {pick.character}"
                     + (f" ({pick.name})" if pick.name else "") + f", {fields['title']}: {pick.why}", "io")
        overridden = [k for k in given if k != "character"]
        if overridden:
            say(DEFAULT, "  given on the command line, so not read from the history: "
                         + ", ".join(f"--{k}" for k in overridden), "io")
    if game is None:                                 # the version and the art come from the install when it is found
        game = find_game_dir(args.game_dir)
    from .discover import game_version
    gv = game_version(game) if game is not None else None
    b = make_bookmark(date=date, **fields, game_version=gv)
    out = args.out
    if out is None:                                  # the game's own mod folder, where the launcher looks
        docs = game_documents_dir()
        if docs is None:
            raise FileNotFoundError("the game's documents folder was not found; give --out \"<the game's mod "
                                    "folder>\"")
        out = docs / "mod"
    written = write_mod(b, Path(out), game_dir=game, replace=args.force,
                        confirm=confirm_replace if _tty(sys.stdin) else None)
    for p in written:
        say(MINIMAL, f"wrote: {p}", "io")
    if not any(p.suffix == ".dds" for p in written):
        say(DEFAULT, "  no bookmark art: the game's folder was not found, so the bookmark screen will be plain", "io")
    say(MINIMAL, f"next: in the game's launcher, enable the mod 'Ref Bookmark {b.date} (ck3update)', start a "
                 f"new game from the bookmark 'Ref {b.date}', and save as soon as it loads, "
                 f"before you unpause",
        "io")
    say(MINIMAL, "then: `ck3update status` and `update` find that save by themselves in the save folder (or name it "
                 "with --reference; see docs/reference-save.md)", "io")
    return 0


SAVE_HELP = "a save file, or the name of one in the game's 'save games' folder (with or without .ck3)"
GAME_DIR_HELP = ("the game's 'game' folder (default: $CK3_GAME_DIR, else found through Steam's own records and "
                 "the usual Steam folders; 'inspect' lists what it finds; 'none' for no game)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=COMMAND, description=helptext.DESCRIPTION, epilog=helptext.epilog(),
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-V", "--version", action="version", version=f"{__app_name__} {get_display_version()}")
    # not required: a bare `ck3update` prints where to start (main), not argparse's error
    sub = parser.add_subparsers(dest="command", metavar="<command>",
                                help="what to do: start with status (the commands are grouped below)")

    p = sub.add_parser("inspect", help="show a save's header, meta block, zip members and versions, and the game "
                                       "installs found")
    p.add_argument("save", help=SAVE_HELP)
    p.add_argument("--game-dir", help=GAME_DIR_HELP)
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("edit", help="change a save on purpose with one named edit, written beside the original "
                                    "(never part of update)")
    p.add_argument("save", nargs="?", help=SAVE_HELP)
    p.add_argument("edit", nargs="?", help="the edit's name (with no name: list the edits)")
    p.add_argument("--list", action="store_true", help="list the edits (no save needed)")
    p.add_argument("values", nargs=argparse.REMAINDER, help="the edit's values, in order or as --<name> <value>")
    p.add_argument("-o", "--output", help="where to write (default: <save name>__<edit>.ck3 beside the save)")
    p.add_argument("--dry-run", action="store_true", help="show the change, write nothing")
    p.add_argument("--yes", action="store_true", help="do not ask before writing")
    p.add_argument("--force", action="store_true", help="overwrite an existing output (never the save itself)")
    p.add_argument("--in-place", action="store_true", help="the edited save takes the save's own name; the original "
                                                           "is kept as <name>.bak.ck3 unless --no-bak")
    p.add_argument("--dangerous", action="store_true", help="run an edit outside the game versions it declares "
                                                            "(recorded in the ledger)")
    ebk = p.add_mutually_exclusive_group()
    ebk.add_argument("--bak", action="store_true", help="with --in-place: keep the original as <name>.bak.ck3")
    ebk.add_argument("--no-bak", action="store_true", help="with --in-place: keep no backup; the original is gone")
    p.set_defaults(func=cmd_edit)

    p = sub.add_parser("migrate", help="read a save and write a migrated copy (never in place)")
    p.add_argument("save", help=SAVE_HELP)
    p.add_argument("-o", "--output", help="output path (default: <name>.migrated.ck3 beside the input)")
    p.add_argument("--dry-run", action="store_true", help="build and verify in memory; write nothing")
    p.add_argument("--force", action="store_true", help="overwrite an existing output file")
    p.add_argument("--recompress", action="store_true",
                   help="re-deflate the zip even when nothing changed (default reuses the input bytes)")
    p.add_argument("--rules", help="'all' (the default), a comma list of rule ids/names (e.g. R1,title-names), or "
                                   "both: 'all,R14,R15,R16' adds the new-map transplant; a '-' before an id or name "
                                   "leaves that rule out: 'all,-R21', or '-R21' alone for all but R21")
    p.add_argument("--report", help="write a JSON report of the rules' counts to this path")
    p.add_argument("--bump-version", action="store_true",
                   help="deprecated, does nothing: R7 (version bump) is part of the default rules")
    p.add_argument("--no-dna", action="store_true", help="leave every face (dna=) in the save's own gene layout: R19 does not run (the same as --rules -R19)")
    p.add_argument("--old-portrait-mods", metavar="ID_OR_FOLDER,...",
                   help="the portrait mods the save was written with (R19's source layout), as Workshop ids or "
                        "folders, in load order: the save's own builds when the installed ones changed or are gone "
                        "(default: the installed build of each mod the save lists; '' for vanilla)")
    p.add_argument("--face-changes", metavar="NAME,...", help="R19 changes beyond 0.4.0's, by name: renames (genes renamed between portrait-mod builds, carried under their new name); merges (genes folded into another gene, carried where that gene is unset); fallback (a template a mod removed goes to the closest-named one, never to one that draws nothing); known-genes (genes a later mod build appended to every face, from a names-only table shipped with the tool). Default: all of them; none keeps 0.4.0's faces"); p.add_argument("--portrait-mods", metavar="ID_OR_FOLDER,...",
                   help="the portrait mods the faces are carried into (R19), as Workshop ids or folders, in load order "
                        "(default: the gene-shipping mods the launcher enables, from dlc_load.json; '' for vanilla)")
    p.add_argument("--reference", help="a save written by the target game version, for R8-R12 "
                   "(default: $CK3_REFERENCE_SAVE, else the project's 987 reference)")
    p.add_argument("--custom-faith-as", dest="wos_shape", choices=("faith", "rite", "both"), default="both",
                   help="R10: custom faiths as their own faith, as a rite of their template's faith, "
                        "or both (default: two outputs, <stem>__wos-faith / __wos-rite, when a reference is "
                        "given; a save without custom faiths yields one output)")
    p.add_argument("--game-dir", help=GAME_DIR_HELP)
    p.add_argument("--old-game-dir",
                   help="the 'game' folder of the version the save was made with; R15 reads its map to find "
                        "what the current map calls the land of titles it no longer has")
    p.add_argument("--no-expansion-orders", action="store_true",
                   help="R14: leave out the target version's new holy orders that would lease the save's own land "
                        "(by default they are added as the target game has them, and reported)")
    p.add_argument("--no-lint", action="store_true",
                   help="skip the checks run on each output before it is written (see the lint command), the land "
                        "check among them")
    p.add_argument("--lint-mods", choices=("save", "none"), default="save",
                   help="which mods the lint assumes will be active when the save loads: the Workshop mods the "
                        "save lists (default; those installed), or none (a vanilla load)")
    p.add_argument("--pack", action="append", metavar="FOLDER",
                   help="a patch pack folder to apply after the selected rules (repeatable, applied in the order "
                        "given; see docs/writing-a-patch.md)")
    p.add_argument("--var", action="append", metavar="NAME=VALUE",
                   help="a variable for the packs' run patches, @@NAME@@ in their command (repeatable)")
    p.add_argument("--vars", metavar="FILE",
                   help="a TOML file of variables for the packs' run patches (a list value becomes several arguments)")
    p.add_argument("--allow-run", action="store_true",
                   help="let script and run patches in --pack folders run their code (it runs with your "
                        "permissions)")
    p.set_defaults(func=cmd_migrate)

    def plan_options(p, *, update: bool) -> None:
        """The options status and update share: everything the plan is built from."""
        p.add_argument("--reference", help="a save written by the game's version at the save's date (default: "
                                           "$CK3_REFERENCE_SAVE, else one found in the save folder; 'none' for "
                                           "none)")
        p.add_argument("--game-dir", help=GAME_DIR_HELP)
        p.add_argument("--old-game-dir", help="the 'game' folder of the version the save was made with (R15)")
        p.add_argument("--witness", help="for a save the game already converted to 1.21: your last save from "
                                         "before 1.21, of the same date; what the game dropped is read from it")
        p.add_argument("--source-reference", help="for a save the game already converted to 1.21 that this tool "
                                                  "updated from an older save: the 1.20 reference save that update "
                                                  "used; R51 reads people's cultures from it first")
        p.add_argument("--rules", help="as for migrate: 'all' (the default), ids or names, '-R21' leaves one out")
        p.add_argument("-o", "--output", help="the output (default: <name>__updated__<game version>.ck3 beside the "
                                              "save)")
        p.add_argument("--pack", action="append", metavar="FOLDER", help="also a pack folder, as for migrate")
        p.add_argument("--allow-run", action="store_true",
                       help="let every pack's script and run patches run, trusted or not (as for migrate)")
        p.add_argument("--var", action="append", metavar="NAME=VALUE",
                       help="a variable for run patches; <patch id>.NAME=VALUE for one patch only")
        p.add_argument("--vars", metavar="FILE", help="a TOML file of variables for run patches")
        p.add_argument("--transplant", choices=("auto", "off"),
                       help="auto: select the new-map rules (R14-R17) when the save crosses the 1.13 map rework "
                            "and a reference is present; off: leave them to --rules (default: transplant in the "
                            "config, else auto)")
        p.add_argument("--no-dna", action="store_true", help="leave every face (dna=) in the save's own gene layout: R19 does not run (the same as --rules -R19)")
        p.add_argument("--old-portrait-mods", metavar="ID_OR_FOLDER,...",
                       help="the portrait mods the save was written with (R19's source layout), as Workshop ids or "
                            "folders, in load order: the save's own builds when the installed ones changed or are gone "
                            "(default: the installed build of each mod the save lists; '' for vanilla)")
        p.add_argument("--face-changes", metavar="NAME,...", help="R19 changes beyond 0.4.0's, by name: renames (genes renamed between portrait-mod builds, carried under their new name); merges (genes folded into another gene, carried where that gene is unset); fallback (a template a mod removed goes to the closest-named one, never to one that draws nothing); known-genes (genes a later mod build appended to every face, from a names-only table shipped with the tool). Default: all of them; none keeps 0.4.0's faces"); p.add_argument("--portrait-mods", metavar="ID_OR_FOLDER,...",
                       help="the portrait mods the faces are carried into (R19), as Workshop ids or folders, in load order "
                            "(default: the gene-shipping mods the launcher enables, from dlc_load.json; '' for vanilla)")
        p.add_argument("--no-record", action="store_true",
                       help="neither read nor write this save game's record (the inputs of its earlier updates)")
        p.add_argument("--dangerous", action="store_true",
                       help="run a pack even on a save outside its version span (the plan says so; lint checks the "
                            "output; the record marks the run)")
        p.add_argument("--no-detect", action="store_true",
                       help="do not read the whole save to judge each built-in rule needed or done (the plan then "
                            "reads only its first megabyte, and an up-to-date save is not re-checked)")
        p.add_argument("--plain", action="store_true",
                       help="plain text: no colour and no progress spinner (as NO_COLOR), for pasting the output")
        if not update:
            return
        p.add_argument("--in-place", action="store_true",
                       help="the updated save takes the save's own name; the original is kept as <name>.bak.ck3")
        bk = p.add_mutually_exclusive_group()
        bk.add_argument("--bak", action="store_true", help="with --in-place: keep the original as <name>.bak.ck3 "
                                                           "(the default unless the config says backup = false)")
        bk.add_argument("--no-bak", action="store_true", help="with --in-place: keep no backup; the original is gone")
        p.add_argument("--ask", action=argparse.BooleanOptionalAction, default=None,
                       help="print the plan, then ask before running it ('Run the update now? [y/N]'). The default "
                            "in a terminal; a script, a pipe or output sent to a file runs without asking. --no-ask "
                            "never asks")
        p.add_argument("--auto", action="append", metavar="ANSWERS",
                       help="answer the update's questions in advance: 'all' (each question's default), "
                            "'all=mygame' (prefer what your save had), 'all=newgame' (prefer what the new version set "
                            "up), or KIND=ANSWER (resources=k|m|r, duchies=f|l, lost_land=s|a, lost_buildings=s|g). Commas or "
                            "repeats; later entries win. @FILE reads answers from a file, one KIND=ANSWER per line "
                            "('#' starts a comment); what is typed here wins over the file. A question "
                            "not answered here is asked in a terminal, and takes its default otherwise")
        p.add_argument("--dry-run", action="store_true",
                       help="run every selected patch in memory and print the plan with their counts; write nothing")
        p.add_argument("--force", action="store_true", help="overwrite an existing output (never the save itself)")
        p.add_argument("--report", help="the JSON report (default: <output>.report.json beside the output)")
        p.add_argument("--custom-faith-as", dest="wos_shape", choices=("faith", "rite", "both"),
                       help="as for migrate: how custom faiths are carried (default: the record's, else both, two "
                            "outputs)")
        p.add_argument("--no-lint", action="store_true", help="skip the checks run on the output")
        p.add_argument("--lint-mods", choices=("save", "none"), default="save",
                       help="as for migrate: which mods the checks assume")
        p.add_argument("--recompress", action="store_true", help=argparse.SUPPRESS)
        p.add_argument("--no-expansion-orders", action="store_true", help="as for migrate (R14)")

    p = sub.add_parser("status", help="what `update` would do to a save: the game, the version gap, the packs and "
                                      "patches that would run, the reference save, the output; writes nothing")
    p.add_argument("save", nargs="?", help=SAVE_HELP + "; without one, the game installs and the save folder")
    plan_options(p, update=False)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("update", help="bring a save to the installed game's version: the plan `status` prints, "
                                      "executed (--dry-run: in memory, with counts)")
    p.add_argument("save", help=SAVE_HELP)
    plan_options(p, update=True)
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("lint", help="check a save before loading it, or one the game wrote back (1.20 and 1.21 "
                                    "layouts): structure, cross-references, unknown keys (exit 4 when an error is "
                                    "found)")
    p.add_argument("save", nargs="?", help=SAVE_HELP)
    p.add_argument("--check", action="append", metavar="NAME[,NAME...]",
                   help="run only these checks (repeatable); the others are listed as skipped, so a short report is "
                        "never mistaken for a clean one. --list-checks names them")
    p.add_argument("--list-checks", action="store_true", help="list the checks --check can name, and stop")
    p.add_argument("--reference", help="a save written by the target game version, for the key-name check "
                   "(default: $CK3_REFERENCE_SAVE, else the project's 987 reference; 'none' to skip)")
    p.add_argument("--game-dir", help=GAME_DIR_HELP)
    p.add_argument("--target", metavar="VERSION",
                   help="the game version the save will be loaded into, such as 1.21 (default: the installed "
                        "game's, else the save's own). Lint prints which it used")
    p.add_argument("--no-keys", action="store_true",
                   help="skip the checks that need game data: key names and what the game will log")
    p.add_argument("--mods", choices=("save", "none"), default="save",
                   help="which mods to assume active when the save loads: the Workshop mods the save lists "
                        "(default; those installed), or none (a vanilla load)")
    p.add_argument("--old-portrait-mods", metavar="ID_OR_FOLDER,...",
                   help="the portrait mods the save was written with (R19's source layout), as Workshop ids or "
                        "folders, in load order: the save's own builds when the installed ones changed or are gone "
                        "(default: the installed build of each mod the save lists; '' for vanilla)")
    p.add_argument("--face-changes", metavar="NAME,...", help="R19 changes beyond 0.4.0's, by name: renames (genes renamed between portrait-mod builds, carried under their new name); merges (genes folded into another gene, carried where that gene is unset); fallback (a template a mod removed goes to the closest-named one, never to one that draws nothing); known-genes (genes a later mod build appended to every face, from a names-only table shipped with the tool). Default: all of them; none keeps 0.4.0's faces"); p.add_argument("--portrait-mods", metavar="ID_OR_FOLDER,...",
                   help="the portrait mods the save will be loaded with, for the DNA length check (Workshop ids or "
                        "folders; default: the gene-shipping mods dlc_load.json enables; '' for vanilla)")
    p.add_argument("--before", metavar="SAVE",
                   help="the save this one was loaded from (an update's output, when this save is the game's "
                        "re-save of it): also check that no title the player's realm held there is held outside "
                        "the realm here, and name each one that is")
    p.add_argument("--json", help="write the findings to this JSON file")
    p.set_defaults(func=cmd_lint)

    p = sub.add_parser("rules", help="list the migration rules")
    p.set_defaults(func=cmd_rules)

    p = sub.add_parser("gamediff", help="compare two game folders definition by definition (what a game update "
                                        "added, removed and changed), and with --save which of it a save uses; "
                                        "reads only")
    p.add_argument("old", help="the older install's 'game' folder")
    p.add_argument("new", help="the newer install's 'game' folder")
    p.add_argument("--save", help="also say which removed or changed keys this save names (traits, titles, "
                                  "faiths, cultures, modifiers, buildings, game rules)")
    p.add_argument("--json", help="write the whole comparison (every key) to this JSON file")
    p.set_defaults(func=cmd_gamediff)

    p = sub.add_parser("soak", help="START THE GAME: load a save, let it run unpaused, close it through Exit to "
                                    "Desktop, and say whether it exited cleanly or crashed (Windows; see docs/soak.md)")
    p.add_argument("save", help=SAVE_HELP)
    p.add_argument("--game", help="the CK3 install folder, the one holding 'binaries' and 'game' (default: the "
                                  "newest install found, as 'inspect' lists them)")
    p.add_argument("--docs", help="the game's documents folder (default: Paradox Interactive/Crusader Kings III in "
                                  "your Documents folder, wherever Windows has it, OneDrive included)")
    p.add_argument("--minutes", type=float, default=10, help="how long the game runs once it is in game (default 10)")
    p.add_argument("--exit-after", type=int, metavar="SECONDS",
                   help="the same in seconds; overrides --minutes")
    p.add_argument("--speed", type=int, default=5, choices=range(1, 6), metavar="1..5",
                   help="the game speed it runs at (default 5)")
    p.add_argument("--mods", nargs="+", metavar="DESCRIPTOR",
                   help="enable exactly these mods for the run (e.g. mod/ugc_2220098919.mod), through dlc_load.json, "
                        "which is put back byte for byte afterwards")
    p.add_argument("--run-dir", help="where the backups, the timeline and copies of the game's logs go (default: a "
                                     "new folder in the tool's cache folder)")
    p.set_defaults(func=cmd_soak)

    p = sub.add_parser("check", help="say, for each selected patch, whether this save needs it, has it done, "
                                     "cannot be told (code and run patches) or would fail; reads only, writes "
                                     "nothing (exit 5 when one would fail)")
    p.add_argument("save", help=SAVE_HELP)
    p.add_argument("--rules", help="as for migrate: 'all' (the default, less the rules turned off with disable), "
                                   "a comma list of ids or names, or both; '-R21' leaves R21 out")
    p.add_argument("--pack", action="append", metavar="FOLDER",
                   help="also check a patch pack folder's default patches (repeatable); nothing in it is run")
    p.add_argument("--allow-run", action="store_true",
                   help="accepted so a migrate command line works unchanged; check runs no patch code, so it "
                        "changes nothing")
    p.add_argument("--no-dna", action="store_true", help="leave every face (dna=) in the save's own gene layout: R19 does not run (the same as --rules -R19)")
    p.add_argument("--face-changes", metavar="NAME,...", help="R19 changes beyond 0.4.0's, by name: renames (genes renamed between portrait-mod builds, carried under their new name); merges (genes folded into another gene, carried where that gene is unset); fallback (a template a mod removed goes to the closest-named one, never to one that draws nothing); known-genes (genes a later mod build appended to every face, from a names-only table shipped with the tool). Default: all of them; none keeps 0.4.0's faces"); p.add_argument("--portrait-mods", metavar="ID_OR_FOLDER,...",
                   help="the portrait mods the faces are carried into (R19), as Workshop ids or folders, in load order "
                        "(default: the gene-shipping mods the launcher enables, from dlc_load.json; '' for vanilla)")
    p.add_argument("--game-dir", help="the game's 'game' folder, for the detectors that read the game's data "
                                      "(R6, R15, R22; default: the newest install found)")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("disable", help="turn a rule off: --rules all leaves it out from now on (naming it in "
                                       "--rules still runs it); saved in your config file")
    p.add_argument("rule", help="the rule's id or name, e.g. R21 or dead-liege-cycles")
    p.set_defaults(func=cmd_disable)

    p = sub.add_parser("enable", help="turn a rule that was turned off with disable back on")
    p.add_argument("rule", help="the rule's id or name")
    p.set_defaults(func=cmd_enable)

    p = sub.add_parser("disabled", help="list the rules turned off, and where the config file is "
                                        "($CK3SM_CONFIG overrides it)")
    p.set_defaults(func=cmd_disabled)

    p = sub.add_parser("help", help="what one rule, patch or pack is: its title, what it changes, since, default, "
                                    "needs, done check, pack (or, for a pack: its versions, campaign, trust, patches)")
    p.add_argument("id", help="a rule or patch id or name (e.g. R23, nickname-text), or a pack id (e.g. to_1_20)")
    p.set_defaults(func=cmd_help)

    p = sub.add_parser("packs", help="list your own packs (the packs folder beside the config file, and pack_dirs): "
                                     "folder, id, kind and whether each runs")
    p.set_defaults(func=cmd_packs)

    p = sub.add_parser("cache", help="what the tool keeps between runs ([cache] index in the config): where it is "
                                     "and what it holds, or clear it, all or one kind")
    p.add_argument("action", choices=("where", "clear"),
                   help="where: the folder and each kind of file in it; clear: remove them (every kind, or the kinds "
                        "named)")
    p.add_argument("kinds", nargs="*", metavar="KIND",
                   help="with clear: only these kinds (indexes, plans, lint, toolbox)")
    p.set_defaults(func=cmd_cache)

    p = sub.add_parser("trust", help="let one of your packs that runs code run on every update, as its files are "
                                     "now; prints what it runs")
    p.add_argument("pack", help="the pack's id (its pack.toml's id; `ck3update packs` lists them)")
    p.set_defaults(func=cmd_trust)

    p = sub.add_parser("untrust", help="take back the trust given to one of your packs")
    p.add_argument("pack", help="the pack's id")
    p.set_defaults(func=cmd_untrust)

    p = sub.add_parser("tools", help="list and run the toolbox, and the standalone scripts as they are (see "
                                     "docs/tools.md)")
    p.add_argument("--scripts-dir", metavar="FOLDER",
                   help="the scripts folder (default: $CK3SM_SCRIPTS_DIR, else the source checkout's tests/one-offs)")
    verbs = p.add_subparsers(dest="verb", required=True)
    v = verbs.add_parser("list", help="each toolbox tool's name and the first line of its docstring; the scripts too "
                                      "with --dev")
    v.add_argument("--dev", action="store_true",
                   help="list the scripts folder's scripts too (as CK3UPDATE_TOOLS_ALL=1 does)")
    # -h before the name is about `run`; after the name it is among the script's arguments (its docstring, nothing run)
    v = verbs.add_parser("run", help="run a tool (toolbox or script) with the arguments given, as its own process; "
                                     "its exit code")
    v.add_argument("--acts-on-game", action="store_true",
                   help="run a script that acts on the game (one marked so in `tools list`)")
    v.add_argument("name")
    v.add_argument("args", nargs=argparse.REMAINDER,
                   help="passed to the tool unchanged; a script that reads its arguments by hand gets -h or --help "
                        "answered with its docstring, and nothing runs")
    v = verbs.add_parser("path", help="the tool's full path")
    v.add_argument("name")
    p.set_defaults(func=cmd_tools)

    p = sub.add_parser("setup", help="'ck3update' is not recognized? Find where pip put it and, on Windows, "
                                     "offer to add that folder to your user PATH (run it as "
                                     "`python -m ck3_save_migrator setup`)")
    p.add_argument("target", nargs="?", help=argparse.SUPPRESS)      # `setup ck3update` works too
    p.add_argument("--yes", action="store_true", help="change PATH without asking")
    p.add_argument("--dry-run", action="store_true",
                   help="print what it would do; changes nothing in PATH or the registry (on some terminals it writes "
                        "small helper scripts to your temp folder)")
    p.add_argument("--shell-fix", action="store_true",
                   help="print only the line that fixes this shell's session (for eval or a pipe)")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("reference-mod", help="write a bookmark mod that starts a new game on your campaign's "
                                             "date, to make a --reference save from (docs/reference-save.md)")
    p.add_argument("--date", help="the campaign's date, YYYY.M.D (e.g. 987.10.27)")
    p.add_argument("--save", help="read the date from this save's metadata (meta_date) instead of --date")
    p.add_argument("--game-dir", help="the game's 'game' folder, whose history files the ruler is picked from "
                                      "(default: the newest install found, as 'inspect' lists them)")
    ruler = " (default: picked from the game's history files)"
    p.add_argument("--character", help="history id of a ruler alive on that date (game/history/characters)" + ruler)
    p.add_argument("--title", help="a title that ruler holds on that date (game/history/titles)" + ruler)
    p.add_argument("--culture", help="the ruler's culture key (e.g. irish)" + ruler)
    p.add_argument("--religion", help="the ruler's faith key (e.g. insular_celtic)" + ruler)
    p.add_argument("--house", help="the ruler's dynasty house key (e.g. house_british_isles_briain)" + ruler)
    p.add_argument("--birth", help="the ruler's birth date, YYYY.M.D" + ruler)
    p.add_argument("--female", action="store_true", help="the ruler is a woman (default: from the history)")
    p.add_argument("--name", help="the name shown on the bookmark screen (default: the history's name, else "
                                  "'Character <history id>')")
    p.add_argument("--government", help="the ruler's government key (default: the title's history, else "
                                        "feudal_government)")
    p.add_argument("--out", help="the folder to write the mod into (default: the game's mod folder, in its "
                                 "documents folder, where the launcher looks)")
    p.add_argument("--force", action="store_true",
                   help="replace a reference mod this command wrote earlier for the same date (its files are "
                        "written over; nothing is deleted). Any other mod of that name is still refused")
    p.set_defaults(func=cmd_reference_mod)
    # The commands are listed once, grouped, in the epilog (helptext.GROUPS), not again as argparse's flat list.
    # Each one's help line becomes its own description, so `ck3update <command> -h` opens with it.
    for choice in sub._choices_actions:
        sp = sub.choices[choice.dest]
        sp.description = sp.description or choice.help
    sub._choices_actions.clear()
    # the verbosity flags before and after the sub-command, one chain (see add_verbosity_flags)
    add_verbosity_flags(parser, top=True)
    for sp in sub.choices.values():
        add_verbosity_flags(sp)
    return parser


def join_rules_value(argv: list[str]) -> list[str]:
    """``--rules -R21`` as ``--rules=-R21``: argparse would take a value starting with '-' for an option."""
    out = list(argv)
    i = 0
    while i < len(out) - 1:
        if out[i] == "--rules" and out[i + 1].startswith("-") and not out[i + 1].startswith("--"):
            out[i:i + 2] = [f"--rules={out[i + 1]}"]
        i += 1
    return out


_VERBOSITY = re.compile(r"^(-v+|-q+|--verbose|--quiet)$")


def hoist_edit_verbosity(argv: list[str]) -> list[str]:
    """``edit``'s values are everything after the edit's name, so a ``-v`` typed there was handed to the edit as a
    value ("not understood: -v"), and one typed between the save and the edit's name made argparse lose the name
    and list the edits instead. The editor's own line says "N more with -v", so ``-v`` (and ``-q``) is taken from
    anywhere on an ``edit`` command line and put before the command, where the main parser reads it."""
    try:
        at = next(i for i, t in enumerate(argv) if not t.startswith("-"))
    except StopIteration:
        return list(argv)
    if argv[at] != "edit":
        return list(argv)
    tail = argv[at + 1:]
    flags = [t for t in tail if _VERBOSITY.match(t)]
    return argv[:at] + flags + ["edit"] + [t for t in tail if not _VERBOSITY.match(t)]


def channels_over_file(file_specs: list[str], specs: list[str]) -> list[str]:
    """The config file's ``[output] show`` under the environment and the flag (``specs``, already merged by
    loglib's ``resolve_channel_specs``): a channel those name is theirs, the file's other channels stand. File specs
    come first, so loglib applies them first. A lift-back candidate for dazzle-loglib (a ``file_specs`` layer)."""
    named = {s.split(":", 1)[0] for s in specs}
    return [s for s in file_specs if s.split(":", 1)[0] not in named] + list(specs)


def main(argv=None) -> int:
    from .names import safe_output
    safe_output()                                        # an accented name never crashes a piped report
    RUN.update(started=time.perf_counter(), plain=False)
    args = build_parser().parse_args(hoist_edit_verbosity(join_rules_value(sys.argv[1:] if argv is None else argv)))
    if args.command is None:                             # a bare `ck3update`: where to start, not an error
        print(helptext.bare())
        return 0
    RUN["plain"] = bool(getattr(args, "plain", False))
    shows = args.top_show + args.show
    try:
        file_specs = output_show()
    except ValueError as exc:                            # before the output exists: say it plainly and stop
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    init_output(verbosity=resolve_verbosity(args.top_verbose + args.verbose, args.top_quiet + args.quiet,
                                            env_var="CK3SM_VERBOSITY"),
                channels=channels_over_file(
                    file_specs, resolve_channel_specs([f"{s.name}:{s.level}" for s in shows], env_var="CK3SM_SHOW")),
                channel_defs=CHANNELS, strict_channels=True)
    try:
        if args.func is cmd_lint:
            lint_only(args)                          # an unknown --check is refused before the save is looked for
        if getattr(args, "save", None):
            # a path, or the name of a save in the game's 'save games' folder (discover.find_save)
            args.save = str(find_save(args.save))
            if args.func in (cmd_update, cmd_migrate) or (args.func is cmd_edit and getattr(args, "edit", None)
                                                          and not getattr(args, "list", False)):
                refuse_read_only(args.save)          # a save it can never write: before minutes of planning
        return args.func(args)
    except (OutputExistsError, InPlaceError) as exc:     # before ValueError: InPlaceError is one
        say(ERROR, f"ERROR: {exc}", "io", err=True)
        return 2
    except (FileNotFoundError, SaveFormatError, ValueError) as exc:
        say(ERROR, f"ERROR: {exc}", "io", err=True)
        return 1
    except VerifyError as exc:
        say(ERROR, f"ERROR: verification failed, nothing written: {exc}", "io", err=True)
        return 3
