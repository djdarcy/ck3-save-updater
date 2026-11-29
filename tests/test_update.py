"""The update driver (plan.py, and the status / update commands): one plan behind status, update --dry-run and update.

Every game here is a temporary game folder with a launcher-settings.json giving its version; the save folder is a
temporary folder (the plan's and the save-name lookup's save_games_dir are pointed at it). Saves carry a top-level
random_seed: the measured link between a save and what descends from it."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from ck3_save_migrator import cli, discover
from ck3_save_migrator import plan as PL
from ck3_save_migrator import savefile as sf
from ck3_save_migrator.patches import pack as P
from ck3_save_migrator.rules import RuleContext, run_rules, select
from ck3_save_migrator import userpacks as U
from tests.fixtures.make_ck3 import build_ck3, make_game_dir
from tests.fixtures.religion import OLD_BODY, OLD_META, REF_BODY, REF_META

SEED = b"random_seed=111\n"
BOOKMARK = b'\tmods={ "mod/zz_ref_987_10_27.mod" }\n'


def game(tmp_path, version: str | None = "1.20.1.2", name: str = "CK3") -> Path:
    g = make_game_dir(tmp_path / name / "game")
    if version:
        (g.parent / "launcher").mkdir(exist_ok=True)
        (g.parent / "launcher" / "launcher-settings.json").write_text(json.dumps({"rawVersion": version}))
    return g


def old_save(folder: Path, name: str = "Campaign.ck3", body_extra: bytes = b"") -> Path:
    s = folder / name
    s.write_bytes(build_ck3(meta=OLD_META, body=OLD_BODY + SEED + body_extra))
    return s


def ref_save(folder: Path, name: str, *, seed: bytes = b"random_seed=222\n", bookmark: bool = False,
             version: bytes = b"1.20.1.2", date: bytes = b"987.10.27") -> Path:
    meta = REF_META.replace(b'"1.20.1.2"', b'"' + version + b'"').replace(b"meta_date=987.10.27",
                                                                          b"meta_date=" + date)
    if bookmark:
        meta = meta.replace(b"\tironman=no\n", b"\tironman=no\n" + BOOKMARK)
    s = folder / name
    s.write_bytes(build_ck3(meta=meta, body=REF_BODY + seed))
    return s


@pytest.fixture(autouse=True)
def no_reference_from_the_environment(monkeypatch):
    """conftest sets CK3_REFERENCE_SAVE=none for every test; these test the search the variable would skip."""
    monkeypatch.delenv("CK3_REFERENCE_SAVE", raising=False)


@pytest.fixture
def saves(tmp_path, monkeypatch) -> Path:
    """The save folder: plan.py and the save-name lookup look here."""
    folder = tmp_path / "save games"
    folder.mkdir()
    monkeypatch.setattr(PL, "save_games_dir", lambda: folder)
    monkeypatch.setattr(discover, "save_games_dir", lambda **kw: folder)
    return folder


def run(capsys, *argv) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    o, e = capsys.readouterr()
    return code, o, e


def flat(out: str) -> str:
    """The plan's blocks with each wrapped value joined back to one line (a continuation line is indented)."""
    return re.sub(r"\n {5,}", " ", out)


def untimed(out: str) -> str:
    """The output with what differs from run to run replaced by a mark: wall times, and the block-index cache's line
    (the first run writes the cache, the next reads it)."""
    out = re.sub(r"(?m)^( +cache: ).*(\n {10,}\S.*)*", r"\1...", out)
    return re.sub(r"slowest .*", "slowest ...", re.sub(r"\d+\.\d s\b", "#.# s", out))


def steps_of(out: str) -> dict:
    """The patches table by id: each row with a reason that went to the line below it joined back on."""
    rows: dict = {}
    last = None
    for ln in out.splitlines():
        if re.match(r"  \S+ +\S", ln):
            last = ln.split()[0]
            rows[last] = ln
        elif last is not None and ln.startswith("       ") and ln.strip():
            rows[last] += "  " + ln.strip()
        else:
            last = None
    return rows


# --------------------------------------------------------------------------- the plan reads no gamestate
def test_the_plan_parses_no_gamestate_and_reads_one_bounded_megabyte(tmp_path, saves, monkeypatch):
    big = old_save(saves, body_extra=b"pad={\n" + b"\tx=1\n" * 600_000 + b"}\n")       # a gamestate over 3 MB
    ref_save(saves, "Ref.ck3", bookmark=True)

    def no(*a, **k):
        pytest.fail("the plan parsed a whole save")
    monkeypatch.setattr(sf, "read_save", no)
    monkeypatch.setattr(sf, "parse_save", no)
    p = PL.plan_update(big, game_dir=str(game(tmp_path)))
    assert p.gamestate_bytes_read == PL.FIRST_MB and p.reference.how == "found in the save folder"


def test_a_text_save_is_read_from_its_text(tmp_path):
    s = tmp_path / "debug.ck3"
    s.write_bytes(b"SAV01007d3b003700000000\n" + OLD_META + b"x=1\n" + SEED)
    light = PL.read_light(s)
    assert light.meta == OLD_META and light.random_seed == "111"


# --------------------------------------------------------------------------- update --ask
class _Tty:
    """A terminal's stdin with one typed answer."""
    def __init__(self, answer: str):
        self.answer, self.read = answer, 0

    def isatty(self):
        return True

    def readline(self):
        self.read += 1
        return self.answer + "\n"


def _update(tmp_path, saves, capsys, monkeypatch, *flags, answer=None, at_terminal=False):
    """update on an old save: a terminal stdin typing ``answer`` (None: no terminal), ``interactive()`` as given."""
    s, g = old_save(saves), game(tmp_path)
    ref_save(saves, "Ref.ck3", bookmark=True)
    tty = _Tty(answer) if answer is not None else None
    if tty is not None:
        monkeypatch.setattr(cli.sys, "stdin", tty)
    monkeypatch.setattr(cli, "interactive", lambda: at_terminal)
    code, out, err = run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint", "--custom-faith-as", "faith", *flags)
    asked = "Run the update now? [y/N]" in err
    return code, out, err, asked, (saves / "Campaign__updated__1.20.1.2.ck3").is_file()


def test_update_asks_by_default_at_a_terminal_and_runs_on_a_yes(tmp_path, saves, capsys, monkeypatch):
    """djdarcy 2026-11-06: the plan, then "Run the update now? [y/N]" by default, git-style --[no-]ask."""
    code, out, err, asked, written = _update(tmp_path, saves, capsys, monkeypatch, answer="y", at_terminal=True)
    assert code == 0 and asked and written
    assert out.index("PATCHES") < out.index("wrote:")                      # the plan, then the run


def test_update_writes_nothing_without_a_yes(tmp_path, saves, capsys, monkeypatch):
    code, out, _, asked, written = _update(tmp_path, saves, capsys, monkeypatch, answer="", at_terminal=True)
    assert code == 0 and asked and not written and "not run: nothing written" in out


def test_no_ask_never_asks_and_a_script_is_never_asked(tmp_path, saves, capsys, monkeypatch):
    code, _, _, asked, written = _update(tmp_path, saves, capsys, monkeypatch, "--no-ask", answer="n",
                                         at_terminal=True)
    assert code == 0 and not asked and written
    (saves / "Campaign__updated__1.20.1.2.ck3").unlink()
    code, _, _, asked, written = _update(tmp_path, saves, capsys, monkeypatch, "--force")   # not interactive
    assert code == 0 and not asked and written


def test_ask_without_a_terminal_runs_nothing(tmp_path, saves, capsys, monkeypatch):
    code, out, err, asked, written = _update(tmp_path, saves, capsys, monkeypatch, "--ask")
    assert not asked and not written and "--ask needs a terminal" in err


def test_an_update_that_does_not_ask_skips_the_checks_and_explains_each_count(tmp_path, saves, capsys, monkeypatch):
    """0.5.0 (djdarcy, 2026-11-07: "Yes, skip when not asking"; "make sure users can understand what they're
    seeing"): the checks that only word the plan's lines are skipped, DETECTORS says why, and each patch's line
    after the run says what it does."""
    calls = []
    from ck3_save_migrator import detect
    real = detect.detect
    monkeypatch.setattr(detect, "detect", lambda rid, g, env: calls.append(rid) or real(rid, g, env))
    code, out, _, asked, written = _update(tmp_path, saves, capsys, monkeypatch, "--no-ask", at_terminal=True)
    flat_out = re.sub(r"\n {5,}", " ", out)
    assert code == 0 and written and not asked and not calls             # no check ran
    assert "not run: update is not asking first" in flat_out
    assert re.search(r"(?m)^ +R7 +version-bump +matched .* -- set meta_data version", out)


def test_a_dry_run_still_judges_and_does_not_add_descriptions(tmp_path, saves, capsys, monkeypatch):
    code, out, _, _, written = _update(tmp_path, saves, capsys, monkeypatch, "--dry-run")
    assert code == 0 and not written
    assert "judged each built-in step" in re.sub(r"\n {5,}", " ", out) and " -- set meta_data" not in out


# --------------------------------------------------------------------------- the record's custom-faith answer (B6)
def test_the_record_writes_custom_faith_as_and_an_old_wos_shape_record_still_prefills(tmp_path, saves, capsys):
    """B6 (2026-11-23): the record and the report name the --custom-faith-as answer after the option. A record written
    before 0.6.78 holds it as `wos_shape`; it still pre-fills the next update (one such record was counted)."""
    from ck3_save_migrator import record
    s, g = old_save(saves), game(tmp_path)
    code, _, _ = run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint", "--custom-faith-as", "rite")
    assert code == 0
    [path] = list(record.games_dir().glob("*.toml"))
    text = path.read_text(encoding="utf-8")
    assert '"custom_faith_as" = "rite"' in text and "wos_shape" not in text
    rep = json.loads((saves / "Campaign__updated__1.20.1.2.report.json").read_text(encoding="utf-8"))
    assert rep["custom_faith_as"] == "rite" and "wos_shape" not in rep
    path.write_text(text.replace("custom_faith_as", "wos_shape"), encoding="utf-8")     # a record from before 0.6.78
    code, out, _ = run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint", "--force")
    assert code == 0 and "pre-filled: --custom-faith-as rite" in out
    newest = record.latest_inputs(record.read_record(path.stem))
    assert newest.get("custom_faith_as") == "rite" and "wos_shape" not in newest     # the next row writes the new name


# --------------------------------------------------------------------------- status and update share one plan
def test_status_and_update_print_and_run_the_same_plan(tmp_path, saves, capsys):
    s, g = old_save(saves), game(tmp_path)
    ref_save(saves, "Ref.ck3", bookmark=True)
    before = sorted(p.name for p in saves.iterdir())
    code, out, _ = run(capsys, "status", str(s), "--game-dir", str(g))
    assert code == 0 and re.search(r"(?m)^PATCHES +\(in the order they run\)$", out)
    code, dry, _ = run(capsys, "update", str(s), "--game-dir", str(g), "--dry-run", "--no-lint", "--custom-faith-as", "faith")
    assert code == 0 and "dry run: the plan with each patch's counts" in dry
    assert sorted(p.name for p in saves.iterdir()) == before                       # status and --dry-run wrote nothing
    assert [(x.id, x.will_run) for x in cli.LAST_PLAN["update"].steps] == \
        [(x.id, x.will_run) for x in cli.LAST_PLAN["status"].steps]
    code, out, _ = run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint", "--custom-faith-as", "faith")
    assert code == 0
    # an update that does not ask skips the checks that only word the lines (0.5.0): the same steps run, and it
    # says so in DETECTORS; each patch's counts follow the run
    assert [(x.id, x.will_run) for x in cli.LAST_PLAN["update"].steps] == \
        [(x.id, x.will_run) for x in cli.LAST_PLAN["status"].steps]               # the plan status printed ...
    assert cli.LAST_PLAN["ran"] == cli.LAST_PLAN["status"].running()               # ... is the plan update ran
    assert "not run: update is not asking first" in re.sub(r"\n {5,}", " ", out)
    out_path = saves / "Campaign__updated__1.20.1.2.ck3"
    assert out_path.is_file() and (saves / "Campaign__updated__1.20.1.2.report.json").is_file()
    rep = json.loads((saves / "Campaign__updated__1.20.1.2.report.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in rep["plan"]["steps"] if s["will_run"]] == [r["id"] for r in rep["rules"]]


def test_colour_is_off_under_no_color_and_the_forced_colour_is_the_same_text(tmp_path, saves, capsys, monkeypatch):
    """The plain form is pinned under NO_COLOR (which beats FORCE_COLOR); forced colour adds escapes and nothing
    else. The verdict comes first (the wtf tools' shape). colorama is kept from wrapping pytest's streams."""
    import re
    from ck3_save_migrator._vendor import colors
    monkeypatch.setattr(colors, "_ansi_initialized", True)
    s, g = old_save(saves), game(tmp_path)
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setenv("NO_COLOR", "1")
    code, plain, plain_err = run(capsys, "status", str(s), "--game-dir", str(g))
    assert code == 0 and "\033[" not in plain + plain_err and plain.startswith("READY  1.8.1 -> 1.20.1.2:")
    monkeypatch.delenv("NO_COLOR")
    code, coloured, _ = run(capsys, "status", str(s), "--game-dir", str(g))
    assert code == 0 and "\033[" in coloured
    assert untimed(re.sub(r"\033\[[0-9;]*m", "", coloured)) == untimed(plain)


def test_status_and_a_dry_run_never_create_the_packs_folder_and_update_does(tmp_path, saves, capsys):
    """CK3SM_CONFIG is in a temporary folder (conftest) with no packs folder beside it yet."""
    s, g = old_save(saves), game(tmp_path)
    assert not U.packs_dir().exists()
    assert run(capsys, "status", str(s), "--game-dir", str(g))[0] == 0
    assert not U.packs_dir().exists()
    assert run(capsys, "update", str(s), "--game-dir", str(g), "--dry-run", "--no-lint")[0] == 0
    assert not U.packs_dir().exists() and not U.packs_dir().parent.exists()
    assert run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint")[0] == 0
    assert (U.packs_dir() / "README.md").is_file()                  # update itself may, as migrate does


# --------------------------------------------------------------------------- version spans and the gap
def test_a_1_8_save_with_a_1_20_game_selects_the_built_in_pack(tmp_path, saves):
    p = PL.plan_update(old_save(saves), game_dir=str(game(tmp_path)))
    assert p.packs[0].id == "to_1_20" and p.packs[0].selected and not p.refusals and p.has_changes()
    assert "save 1.8.1 matches >=1.8, <1.20; game 1.20.1.2 matches >=1.20, <1.21" in p.packs[0].why


def test_a_save_at_the_games_version_is_already_current(tmp_path, saves, capsys):
    s = ref_save(saves, "Current.ck3")
    code, out, _ = run(capsys, "update", str(s), "--game-dir", str(game(tmp_path)))
    assert code == 0 and "already current: nothing written" in out
    assert sorted(p.name for p in saves.iterdir()) == ["Current.ck3"]


def test_a_gap_no_pack_covers_is_named_and_nothing_is_written(tmp_path, saves, capsys):
    # 1.20 -> 1.21 is the built-in to_1_21's now (decision C, 2026-11-17): the test uses a line one further on
    s = ref_save(saves, "Current.ck3")
    g = game(tmp_path, "1.22.0")
    code, out, err = run(capsys, "update", str(s), "--game-dir", str(g))
    assert code == 1 and "NOT COVERED: the gap 1.20.1.2 -> 1.22.0" in out and "the gap 1.20.1.2 -> 1.22.0" in err
    assert sorted(p.name for p in saves.iterdir()) == ["Current.ck3"]
    # a pack of yours that declares it covers 1.20 -> 1.22 is selected, and the update runs
    folder = U.packs_dir() / "to_1_22"
    (folder / "N1-flag").mkdir(parents=True)
    (folder / "pack.toml").write_text('format = 1\nid = "to_1_22"\ntitle = "t"\norder = ["N1"]\n\n[applies]\n'
                                      'save = ">=1.20, <1.21"\ngame = ">=1.22, <1.23"\n', encoding="utf-8")
    (folder / "N1-flag" / "patch.toml").write_text(
        'format = 1\nid = "N1"\nname = "flag"\ntitle = "t"\nsince = "1.22"\ndone = { path = "meta_data", key = "n1" }'
        '\n\n[[edit]]\npath = "meta_data"\nop = "insert"\nposition = "end"\npayload = "\\tn1=yes\\n"\n', encoding="utf-8")
    code, out, err = run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint")
    assert code == 0, err
    assert cli.LAST_PLAN["ran"] == ["N1"] and (saves / "Current__updated__1.22.0.ck3").is_file()


def test_a_save_newer_than_the_game_is_refused(tmp_path, saves, capsys):
    code, out, err = run(capsys, "status", str(old_save(saves)), "--game-dir", str(game(tmp_path, "1.8.0")))
    assert code == 1 and "newer than the game" in err and "REFUSED" in out


def test_an_old_game_dir_that_is_not_a_game_folder_is_refused_before_anything_runs(tmp_path, saves, capsys):
    """The 0.4.0 sweep (2026-11-02): a shell ate the backslashes of --old-game-dir, R15 read a map with no titles,
    and the output linted with two orphaned baronies. A given folder is checked first; a wrong one refuses."""
    g, s = game(tmp_path), old_save(saves)
    gone = tmp_path / "no-such-folder"
    code, out, err = run(capsys, "update", str(s), "--game-dir", str(g), "--old-game-dir", str(gone), "--no-lint")
    assert code == 1 and "REFUSED" in out and "is not a folder" in err and "fix: give the 'game' folder" in err
    assert not list(saves.glob("*__updated__*"))                                   # nothing written
    empty = tmp_path / "not-a-game"
    empty.mkdir()
    code, _, err = run(capsys, "status", str(s), "--game-dir", str(g), "--old-game-dir", str(empty))
    assert code == 1 and "has no common/landed_titles" in err
    (empty / "common" / "landed_titles").mkdir(parents=True)                       # now shaped like a game folder
    code, _, err = run(capsys, "status", str(s), "--game-dir", str(g), "--old-game-dir", str(empty))
    assert "old-game-dir" not in err


def test_a_pack_without_a_span_says_so(tmp_path, saves):
    folder = U.packs_dir() / "mine"
    (folder / "M1-x").mkdir(parents=True)
    (folder / "pack.toml").write_text('format = 1\nid = "mine"\ntitle = "t"\norder = ["M1"]\n', encoding="utf-8")
    (folder / "M1-x" / "patch.toml").write_text('format = 1\nid = "M1"\nname = "x"\ntitle = "t"\nsince = "1"\n\n'
                                                '[[edit]]\npath = "meta_data"\nop = "delete_key"\nkey = "nothing"\n',
                                                encoding="utf-8")
    p = PL.plan_update(old_save(saves), game_dir=str(game(tmp_path)))
    assert [(x.id, x.selected, x.why) for x in p.packs if x.kind != "built in"] == [
        ("mine", True, "no version span declared (matches any version)")]


# --------------------------------------------------------------------------- to_1_21, a frame (patch day 2026-11-17)
def _frame_to_1_21(tmp_path, monkeypatch):
    """to_1_21 as it was before its first patch: a frame (to_1_21 has R33 and R34 since decision C)."""
    from ck3_save_migrator.patches import load_pack
    folder = tmp_path / "to_1_21"
    folder.mkdir()
    (folder / "pack.toml").write_text('format = 1\nid = "to_1_21"\ntitle = "t"\norder = []\n\n[applies]\n'
                                      'save = ">=1.20, <1.21"\ngame = ">=1.21, <1.22"\n', encoding="utf-8")
    real = PL.read_pack
    monkeypatch.setattr(PL, "read_pack", lambda src=None: load_pack(folder, from_disk=True, context_fields=set())
                        if src == "to_1_21" else real(src))


def test_a_frame_pack_is_shown_and_never_covers_the_gap(tmp_path, saves, monkeypatch):
    # a 1.20.1.2 save in a 1.21.0 game: to_1_21's span takes it, but a pack with no patches would write the save
    # unchanged, so the gap stays refused and the refusal says what loading it in the game would do
    _frame_to_1_21(tmp_path, monkeypatch)
    s = ref_save(saves, "Florin.ck3")
    p = PL.plan_update(s, game_dir=str(game(tmp_path, "1.21.0")))
    row = next(x for x in p.packs if x.id == "to_1_21")
    assert (row.kind, row.selected) == ("built in", True) and "a frame" in row.why
    assert p.uncovered and "to_1_21 declares this span but carries nothing yet" in p.uncovered
    assert p.uncovered in p.refusals


def test_to_1_21_runs_its_pre_load_pass_and_says_the_first_load_finishes_it(tmp_path, saves):
    # decision C (Q261117-04): a 1.20 save in a 1.21 game is covered by to_1_21, whose R33 (wonders) and R34 (roads)
    # run after to_1_20's steps; the save stays stamped 1.20 and the plan says the player's first load finishes it
    s = ref_save(saves, "Florin.ck3")
    p = PL.plan_update(s, game_dir=str(game(tmp_path, "1.21.0")))
    row = next(x for x in p.packs if x.id == "to_1_21")
    assert row.selected is True and "a frame" not in row.why and p.uncovered is None
    later = [(x.id, x.pack) for x in p.steps if x.pack == "to_1_21"]
    assert later == [("R54", "to_1_21"),                                           # R54: titles 1.21 dropped (E33)
                     ("R50", "to_1_21"),                                           # R50: 1.21's new duchies
                     ("R53", "to_1_21"),                                           # R53: development -> prosperity
                     ("R33", "to_1_21"), ("R34", "to_1_21"), ("R41", "to_1_21"),   # R41: the regular districts
                     ("R48", "to_1_21"),                                           # R48: the duchy capitals
                     ("R56", "to_1_21")]                                           # R56: one capital flag per county
    assert [x.id for x in p.steps].index("R50") > max((i for i, x in enumerate(p.steps) if x.pack == "to_1_20"),
                                                     default=-1)
    assert any("load it once in 1.21.0 and save" in n for n in p.notes)


def test_a_later_built_in_packs_rule_can_be_left_out(tmp_path, saves, capsys):
    # goal 2026-11-22__13-02-34, S2 (OPEN-LOOPS 2026-11-21 18:45): to_1_21 and repair_1_21 are not in the registry
    # rules.select reads, so "--rules -R50" was refused as unknown although docs/rules.md said it left R50 out
    s = ref_save(saves, "Florin.ck3")
    g = str(game(tmp_path, "1.21.0"))
    for spec in ("-R50", "all,-R50", "-new-duchies"):                    # alone, after all, by name
        steps = {x.id: x for x in PL.plan_update(s, game_dir=g, rules_spec=spec).steps if x.pack == "to_1_21"}
        assert not steps["R50"].will_run and steps["R50"].reason == f"left out by --rules ({spec.split(',')[-1]})"
        assert steps["R53"].reason == "runs", spec                       # the rest of the pack is untouched
    core = {x.id: x.will_run for x in PL.plan_update(s, game_dir=g, rules_spec="-R50").steps if x.pack == "to_1_20"}
    assert core == {x.id: x.will_run for x in PL.plan_update(s, game_dir=g).steps if x.pack == "to_1_20"}
    with pytest.raises(ValueError, match="unknown rule '-R99'"):         # an unknown id is still refused
        PL.plan_update(s, game_dir=g, rules_spec="-R99")
    # disable: a later pack's rule is turned off in the config like a registry rule, and listed by its name
    assert cli.main(["disable", "R51"]) == 0
    assert "R51 (cultures-without-a-head) is turned off" in capsys.readouterr().out
    cli.main(["disabled"])
    assert "R51  cultures-without-a-head" in capsys.readouterr().out
    c = ref_save(saves, "Converted.ck3", version=b"1.21.0")
    steps = {x.id: x for x in PL.plan_update(c, game_dir=g).steps if x.pack == "repair_1_21"}
    assert steps["R51"].reason == "turned off in your config (`ck3update enable` turns it back on)"


def test_a_later_packs_rule_can_be_named_and_then_runs_despite_the_config(tmp_path, saves, capsys):
    # goal 2026-11-22__18-03-08, X3: one lookup (rules.find); naming a later pack's rule without "-" is accepted
    # where it was refused as unknown, and, as for a named registry rule, it runs even when the config turned it off
    from ck3_save_migrator.rules import find
    assert find("R47").id == "R47" and find("cultures-without-a-head").id == "R51" and find("R21").id == "R21"
    # R47 and R49 share the name "missing-innovations"; the registry's (R49) wins, as before X3 (HOLD, audit list)
    assert find("missing-innovations").id == "R49"
    assert find("R99") is None
    assert [r.id for r in select("all,R47")] == [r.id for r in select("all")]      # not refused; nothing extra here
    assert cli.main(["disable", "R51"]) == 0
    capsys.readouterr()
    c = ref_save(saves, "Converted.ck3", version=b"1.21.0")
    g = str(game(tmp_path, "1.21.0"))
    off = {x.id: x.reason for x in PL.plan_update(c, game_dir=g).steps if x.pack == "repair_1_21"}
    named = {x.id: x.reason for x in PL.plan_update(c, game_dir=g, rules_spec="all,R51").steps
             if x.pack == "repair_1_21"}
    assert off["R51"].startswith("turned off in your config")
    assert not named["R51"].startswith("turned off in your config")


def _phase_one_row(output: Path, save_date: str = "987.10.27") -> None:
    from ck3_save_migrator import record
    record.append_update("222", "Florin", {"date": "2026-11-18T03:00:00", "output": str(output.resolve()),
                                          "output_sha256": "x", "game_version": "1.21.0", "save_date": save_date,
                                          "patches": [{"id": "R33", "pack": "to_1_21"}], "inputs": {}})


def test_the_plan_knows_a_save_prepared_for_1_21_and_says_load_it_once(tmp_path, saves):
    # unit 3 of the two-phase DWP (2026-11-18): the prepared save itself, still stamped 1.20
    s = ref_save(saves, "Florin.ck3")
    _phase_one_row(s)
    p = PL.plan_update(s, game_dir=str(game(tmp_path, "1.21.0")))
    assert any("prepared for 1.21" in n and "load it once" in n for n in p.notes)


def test_a_same_date_1_21_re_save_is_offered_phase_two_and_a_later_one_is_not(tmp_path, saves):
    # the Director's correction 1: repairs from the old save only on a re-save of the same date
    _phase_one_row(saves / "Florin.ck3")
    same = ref_save(saves, "Same.ck3", version=b"1.21.0", date=b"987.10.27")
    later = ref_save(saves, "Later.ck3", version=b"1.21.0", date=b"990.3.1")
    g = str(game(tmp_path, "1.21.0"))
    assert any("phase two" in n and "apply" in n for n in PL.plan_update(same, game_dir=g).notes)
    late = PL.plan_update(later, game_dir=g).notes
    assert any("played on since" in n and "will not run" in n for n in late)
    assert not any("apply to it" in n for n in late)


def test_a_save_older_than_1_20_takes_to_1_20_then_to_1_21_into_a_1_21_game(tmp_path, saves):
    # the route with only the current game installed (K7, goal F6): to_1_20 writes for 1.20.1.2, to_1_21 carries on
    s = ref_save(saves, "Old18.ck3", version=b"1.8.1")
    p = PL.plan_update(s, game_dir=str(game(tmp_path, "1.21.0")))
    assert {r.id: r.selected for r in p.packs}.get("to_1_20") and {r.id: r.selected for r in p.packs}.get("to_1_21")
    assert not p.refusals and p.uncovered is None
    assert any(n.startswith("route: this save is older than 1.20") for n in p.notes)


def test_a_1_20_save_takes_to_1_21_alone_and_names_no_chain(tmp_path, saves):
    s = ref_save(saves, "Twenty.ck3", version=b"1.20.1.2")
    p = PL.plan_update(s, game_dir=str(game(tmp_path, "1.21.0")))
    sel = {r.id: r.selected for r in p.packs}
    assert sel.get("to_1_21") and not sel.get("to_1_20")
    assert not any(n.startswith("route:") for n in p.notes)


def test_phase_two_runs_only_with_a_witness(tmp_path, saves):
    # repair_1_21 (phase two): a 1.21 save in a 1.21 game is already current unless a witness is named
    s = ref_save(saves, "Converted.ck3", version=b"1.21.0")
    g = str(game(tmp_path, "1.21.0"))
    plain = PL.plan_update(s, game_dir=g)
    assert {x.id: x.reason for x in plain.steps if x.pack == "repair_1_21"} == {
        "R35": "needs --witness (your last save from before 1.21; phase two)",
        "R36": "needs --witness (your last save from before 1.21; phase two)",
        "R37": "needs --witness (your last save from before 1.21; phase two)",
        "R38": "needs a reference save, and there is none",    # title types: the reference, not the witness
        "R39": PL.skipped_needs(["R38"]),                       # the cooldown clean-up runs with R38
        "R40": "needs a reference save, and there is none",    # province sizes come from the reference
        "R47": "needs a reference save, and there is none",    # innovations: what a fresh 1.21 game lists
        "R44": "needs --witness (your last save from before 1.21; phase two)",   # holding tiers: the witness's
        "R45": "needs --witness (your last save from before 1.21; phase two)",   # duchy capitals: the witness's
        "R46": "needs --witness (your last save from before 1.21; phase two)",   # resource districts: the witness's
        "R42": "needs --witness (your last save from before 1.21; phase two)",   # the regular districts: the witness's
        "R51": "needs a reference save, and there is none",    # people's cultures: read in a reference (E10)
        "R52": "needs a reference save, and there is none",    # a county with none: the reference's culture (E10)
        "R55": "needs --witness (your last save from before 1.21; phase two)"}   # lost land: against the witness
    w = ref_save(saves, "Old.ck3", version=b"1.20.1.2")
    steps = {x.id: x for x in PL.plan_update(s, game_dir=g, witness=str(w)).steps if x.pack == "repair_1_21"}
    assert steps["R35"].will_run                                         # the wonders need only the witness
    assert not steps["R36"].will_run and "reference" in steps["R36"].reason   # the roads need the reference too


def test_a_witness_of_another_date_is_refused_by_the_rules(tmp_path, saves):
    # the Director's correction 1, enforced in the rules themselves: a save played on since is never overwritten
    from ck3_save_migrator.rules.repair_1_21 import _same_date
    s = sf.read_save(ref_save(saves, "Converted.ck3", version=b"1.21.0", date=b"990.3.1"))
    ctx = RuleContext(witness=ref_save(saves, "Old.ck3", date=b"987.10.27"))
    assert "played on since" in _same_date(s, ctx)
    assert _same_date(s, RuleContext()).startswith("needs --witness")
    ctx_same = RuleContext(witness=ref_save(saves, "Old2.ck3", date=b"990.3.1"))
    assert _same_date(s, ctx_same) is None


def test_a_frame_pack_outside_its_span_changes_nothing(tmp_path, saves):
    # the old save in the 1.20 game: to_1_20 covers it as before; to_1_21 is listed, not selected, and not named
    p = PL.plan_update(old_save(saves), game_dir=str(game(tmp_path)))
    row = next(x for x in p.packs if x.id == "to_1_21")
    assert row.selected is False and p.uncovered is None


def test_a_frame_may_not_hide_a_patch_folder(tmp_path):
    # an empty order is legal only while the pack holds no patch: a patch folder it leaves out is still refused
    from ck3_save_migrator.patches import PatchError, load_pack
    folder = tmp_path / "frame"
    folder.mkdir()
    (folder / "pack.toml").write_text('format = 1\nid = "frame"\ntitle = "t"\norder = []\n', encoding="utf-8")
    assert load_pack(folder, from_disk=True, context_fields=set()).order == ()
    (folder / "F1-x").mkdir()
    (folder / "F1-x" / "patch.toml").write_text('format = 1\nid = "F1"\nname = "x"\ntitle = "t"\nsince = "1"\n\n'
                                                '[[edit]]\npath = "meta_data"\nop = "delete_key"\nkey = "n"\n',
                                                encoding="utf-8")
    with pytest.raises(PatchError, match="leaves out F1"):
        load_pack(folder, from_disk=True, context_fields=set())


# --------------------------------------------------------------------------- the reference save
def test_a_reference_given_wins(tmp_path, saves):
    r = ref_save(tmp_path, "Mine.ck3")
    ref_save(saves, "Other.ck3", bookmark=True)
    p = PL.plan_update(old_save(saves), game_dir=str(game(tmp_path)), reference=str(r))
    assert (p.reference.path, p.reference.how) == (str(r), "given")


def test_one_save_of_the_games_version_and_the_saves_date_is_found(tmp_path, saves):
    r = ref_save(saves, "Fresh.ck3")
    ref_save(saves, "OtherDate.ck3", seed=b"random_seed=333\n", date=b"990.1.1")
    ref_save(saves, "OtherVersion.ck3", seed=b"random_seed=444\n", version=b"1.20.0")
    p = PL.plan_update(old_save(saves), game_dir=str(game(tmp_path)))
    assert p.reference.path == str(r) and "the one save written by 1.20.1.2 on 987.10.27" in p.reference.why


def test_with_no_reference_the_skipping_rules_and_the_steps_are_printed(tmp_path, saves, capsys):
    code, out, _ = run(capsys, "status", str(old_save(saves)), "--game-dir", str(game(tmp_path)))
    assert code == 0 and "without one these skip: R8, R10, R9, R12" in out
    assert "ck3update reference-mod --save" in out and "docs/reference-save.md" in out


# --------------------------------------------------------------------------- the decoy (the director's test)
def test_the_true_reference_is_chosen_beside_a_decoy_that_descends_from_the_save(tmp_path, saves):
    s = old_save(saves)
    true = ref_save(saves, "Fresh987.ck3", bookmark=True)
    ref_save(saves, "Played_resaved.ck3", seed=SEED)          # our output, saved again by the game: the save's seed
    p = PL.plan_update(s, game_dir=str(game(tmp_path)))
    assert p.reference.path == str(true) and "1 left out" in p.reference.why


def test_with_the_true_reference_gone_the_decoy_is_never_chosen(tmp_path, saves):
    s = old_save(saves)
    ref_save(saves, "Played_resaved.ck3", seed=SEED)
    p = PL.plan_update(s, game_dir=str(game(tmp_path)))
    assert p.reference.path is None and "descends from this save" in p.reference.why


def test_two_fresh_references_without_a_bookmark_mod_are_refused_naming_both(tmp_path, saves, capsys):
    s = old_save(saves)
    a = ref_save(saves, "A.ck3")
    b = ref_save(saves, "B.ck3", seed=b"random_seed=333\n")
    code, out, err = run(capsys, "status", str(s), "--game-dir", str(game(tmp_path)))
    # each refusal once, on stderr: the folder once, then the names, then the fix (the 01:42 layout ruling)
    assert code == 1 and a.name in err and b.name in err and str(a.parent) in err and "pick one with --reference" in err
    assert err.count(str(a.parent)) == 1 and "REFUSED" in out and str(a) not in out
    assert (out + err).count("pick one with --reference") == 1 and (out + err).count(b.name) == 1


def test_of_two_fresh_saves_the_one_with_the_bookmark_mod_is_chosen(tmp_path, saves):
    s = old_save(saves)
    ref_save(saves, "Plain.ck3")
    bm = ref_save(saves, "WithBookmark.ck3", seed=b"random_seed=333\n", bookmark=True)
    p = PL.plan_update(s, game_dir=str(game(tmp_path)))
    assert p.reference.path == str(bm) and "with a zz_ref bookmark mod" in p.reference.why


def test_a_save_with_a_report_beside_it_is_never_chosen(tmp_path, saves):
    s = old_save(saves)
    ours = ref_save(saves, "Ours.ck3", seed=b"random_seed=999\n", bookmark=True)
    ours.with_suffix(".report.json").write_text("{}", encoding="utf-8")
    p = PL.plan_update(s, game_dir=str(game(tmp_path)))
    assert p.reference.path is None


# --------------------------------------------------------------------------- exit codes, output
def test_exit_0_writes_the_default_output_beside_the_save(tmp_path, saves, capsys):
    s = old_save(saves)
    assert run(capsys, "update", s.stem, "--game-dir", str(game(tmp_path)), "--no-lint")[0] == 0   # by name
    assert (saves / "Campaign__updated__1.20.1.2.ck3").is_file()


def test_exit_2_for_an_existing_output_and_force(tmp_path, saves, capsys):
    s, g = old_save(saves), game(tmp_path)
    out = saves / "Campaign__updated__1.20.1.2.ck3"
    out.write_bytes(b"mine")
    code, txt, err = run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint")
    assert code == 2 and "exists" in txt and out.read_bytes() == b"mine"
    assert run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint", "--force")[0] == 0
    assert out.read_bytes() != b"mine"
    assert run(capsys, "update", str(s), "--game-dir", str(g), "-o", str(s), "--no-lint")[0] == 2    # in place


def test_exit_3_when_the_written_file_fails_verification(tmp_path, saves, capsys, monkeypatch):
    def bad(*a, **k):
        raise sf.VerifyError("simulated")
    monkeypatch.setattr(sf, "verify_bytes", bad)
    assert run(capsys, "update", str(old_save(saves)), "--game-dir", str(game(tmp_path)), "--no-lint")[0] == 3


def test_exit_4_when_lint_finds_an_error_and_the_output_is_still_written(tmp_path, saves, capsys, monkeypatch):
    from ck3_save_migrator import lint as L

    def broken(g, **k):
        rep = L.LintReport()
        rep.add("braces balance", "error", ["simulated"])
        return rep
    monkeypatch.setattr(cli, "lint_gamestate", broken)
    assert run(capsys, "update", str(old_save(saves)), "--game-dir", str(game(tmp_path)))[0] == 4
    assert (saves / "Campaign__updated__1.20.1.2.ck3").is_file()


def test_exit_5_when_a_patch_fails_and_nothing_is_written(tmp_path, saves, capsys):
    folder = U.packs_dir() / "strict"
    (folder / "S1-must").mkdir(parents=True)
    (folder / "pack.toml").write_text('format = 1\nid = "strict"\ntitle = "t"\norder = ["S1"]\n', encoding="utf-8")
    (folder / "S1-must" / "patch.toml").write_text(
        'format = 1\nid = "S1"\nname = "must"\ntitle = "t"\nsince = "1"\n\n[[edit]]\npath = "meta_data"\n'
        'op = "delete_key"\nkey = "not_there"\nexpect = { min = 1 }\n', encoding="utf-8")
    code, _, err = run(capsys, "update", str(old_save(saves)), "--game-dir", str(game(tmp_path)), "--no-lint")
    assert code == 5 and "patch S1 (must) failed" in err
    assert not (saves / "Campaign__updated__1.20.1.2.ck3").exists()


def test_no_game_or_an_unreadable_game_version_is_refused(tmp_path, saves, capsys):
    assert run(capsys, "update", str(old_save(saves)))[0] == 1                       # CK3_GAME_DIR=none
    code, _, err = run(capsys, "update", str(old_save(saves, "B.ck3")), "--game-dir", str(game(tmp_path, None)))
    assert code == 1 and "version could not be read" in err


# --------------------------------------------------------------------------- after =
def after_pack(after: str | None) -> None:
    folder = U.packs_dir() / "later"
    (folder / "A1-flag").mkdir(parents=True, exist_ok=True)
    (folder / "pack.toml").write_text('format = 1\nid = "later"\ntitle = "t"\norder = ["A1"]\n'
                                      + (f'after = "{after}"\n' if after else ""), encoding="utf-8")
    (folder / "A1-flag" / "patch.toml").write_text(
        'format = 1\nid = "A1"\nname = "flag"\ntitle = "t"\nsince = "1"\ndone = { path = "meta_data", key = "a1" }'
        '\n\n[[edit]]\npath = "meta_data"\nop = "insert"\nposition = "end"\npayload = "\\ta1=yes\\n"\n', encoding="utf-8")


def test_a_pack_after_r17_runs_between_r17_and_r7(tmp_path, saves, capsys):
    after_pack("R17")
    g, r = game(tmp_path), ref_save(tmp_path, "Ref.ck3")
    code, _, err = run(capsys, "update", str(old_save(saves)), "--game-dir", str(g), "--reference", str(r),
                       "--rules", "all,R14,R16", "--no-lint", "--custom-faith-as", "faith")
    assert code == 0, err
    ran = cli.LAST_PLAN["ran"]
    # R19 finishes what R17 wrote: the pack follows; R25 and R26 (key renames, no writer) and the bump come after
    assert ran[-13:] == ["R17", "R19", "A1", "R25", "R26", "R27", "R28", "R29", "R30", "R31", "R32", "R49", "R7"]
    assert run(capsys, "update", str(old_save(saves, "C2.ck3")), "--game-dir", str(g), "--no-lint")[0] == 0
    assert cli.LAST_PLAN["ran"][-10:] == ["A1", "R25", "R26", "R27", "R28", "R29", "R30", "R31", "R32", "R7"]         # R17 and R49 skipped: no reference


def test_without_after_a_pack_runs_after_the_built_in_rules(tmp_path, saves, capsys):
    after_pack(None)
    assert run(capsys, "update", str(old_save(saves)), "--game-dir", str(game(tmp_path)), "--no-lint")[0] == 0
    assert cli.LAST_PLAN["ran"][-2:] == ["R7", "A1"]


def test_an_unknown_after_id_is_refused(tmp_path, saves, capsys):
    after_pack("R99")
    code, _, err = run(capsys, "status", str(old_save(saves)), "--game-dir", str(game(tmp_path)))
    assert code == 1 and "after = 'R99'" in err


# --------------------------------------------------------------------------- trust, as #28
def test_an_untrusted_code_pack_is_listed_and_never_runs(tmp_path, saves, capsys, monkeypatch):
    def boom(*a, **k):
        pytest.fail("a pack's code was reached")
    monkeypatch.setattr(P, "_function", boom)
    monkeypatch.setattr(P, "run_patch", boom)
    folder = U.packs_dir() / "code"
    (folder / "C1-x").mkdir(parents=True)
    (folder / "pack.toml").write_text('format = 1\nid = "code"\ntitle = "t"\norder = ["C1"]\n', encoding="utf-8")
    (folder / "C1-x" / "patch.toml").write_text('format = 1\nid = "C1"\nname = "x"\ntitle = "t"\nsince = "1"\n'
                                                'script = "f.py:apply"\n', encoding="utf-8")
    (folder / "C1-x" / "f.py").write_text("def apply(save, ctx, rule):\n    raise SystemExit(9)\n", encoding="utf-8")
    code, out, _ = run(capsys, "update", str(old_save(saves)), "--game-dir", str(game(tmp_path)), "--no-lint")
    assert code == 0 and re.search(r"(?m)^ +code: \S.*\(yours, not trusted\)", out)
    assert "C1" not in cli.LAST_PLAN["ran"]
    assert "its pack is not trusted: `ck3update trust code` lets it run" in steps_of(out)["C1"]


# --------------------------------------------------------------------------- the plan's rule table agrees with the rules
def test_the_rules_the_plan_says_need_a_reference_do_nothing_without_one(tmp_path):
    from tests.fixtures.make_ck3 import RULES_BODY, RULES_META
    save = sf.parse_save(build_ck3(meta=RULES_META, body=RULES_BODY))
    res = {r.id: r for r in run_rules(save, select("all,R14,R15,R16"), RuleContext(reference=None))}
    # and the later built-in packs' rules (to_1_21's R34 needs the 1.21 reference)
    from ck3_save_migrator.patches.pack import rules_from_pack
    res.update({r.id: r for r in run_rules(save, rules_from_pack("to_1_21"), RuleContext(reference=None))})
    res.update({r.id: r for r in run_rules(save, rules_from_pack("repair_1_21"), RuleContext(reference=None))})
    # what each rule declares it needs (its patch.toml's `needs`): with no reference of either kind, it does nothing
    from ck3_save_migrator.rules import REGISTRY
    declared = {r.id: r.needs for r in REGISTRY + rules_from_pack("to_1_21") + rules_from_pack("repair_1_21")}
    wants = [rid for rid, n in declared.items() if PL.wants_reference(n, False) or "old_game" in n]
    assert {"R8", "R14", "R15", "R34", "R51", "R52", "R54"} <= set(wants) and len(wants) == 18, wants  # 16 + R15 + R54
    for rid in wants:
        assert res[rid].edited == 0 and res[rid].extra.get("skipped"), rid


def test_r51_wants_no_reference_when_the_source_reference_is_given():
    # R51 places each person's culture from either reference (rules/repair_1_21.py), so the plan must not hold it
    # back for want of --reference when --source-reference is given; every other rule's need is unchanged by it
    from ck3_save_migrator.rules import REGISTRY
    from ck3_save_migrator.patches.pack import rules_from_pack
    declared = {r.id: r.needs for r in REGISTRY + rules_from_pack("to_1_21") + rules_from_pack("repair_1_21")}
    assert declared["R51"] == ("reference_or_source",)
    assert PL.wants_reference(declared["R51"], False) and not PL.wants_reference(declared["R51"], True)
    changed = [rid for rid, n in declared.items() if PL.wants_reference(n, False) != PL.wants_reference(n, True)]
    assert changed == ["R51"]


# --------------------------------------------------------------------------- the span syntax
def test_spans_are_comma_separated_comparisons_on_dotted_versions():
    from ck3_save_migrator.patches.model import parse_span, span_matches
    assert parse_span(">=1.8, <1.20") == [(">=", "1.8"), ("<", "1.20")] and parse_span("1.20") == [("==", "1.20")]
    assert span_matches(">=1.8, <1.20", "1.8.1") and not span_matches(">=1.8, <1.20", "1.20.1.2")
    assert span_matches(">=1.20, <1.21", "1.20.1.2") and span_matches("!=1.9", "1.10")
    assert span_matches(">=1.8", None) is None
    with pytest.raises(ValueError, match="not a comparison"):
        parse_span(">= one")


def test_a_bad_applies_table_is_refused_when_the_pack_loads(tmp_path):
    from ck3_save_migrator.patches import read_pack
    from ck3_save_migrator.patches.model import PatchError
    (tmp_path / "p" / "Q1-x").mkdir(parents=True)
    (tmp_path / "p" / "pack.toml").write_text('format = 1\nid = "p"\ntitle = "t"\norder = ["Q1"]\n\n[applies]\n'
                                              'save = "about 1.8"\n', encoding="utf-8")
    (tmp_path / "p" / "Q1-x" / "patch.toml").write_text('format = 1\nid = "Q1"\nname = "x"\ntitle = "t"\n'
                                                        'since = "1"\n\n[[edit]]\npath = "a"\nop = "delete_key"\n'
                                                        'key = "b"\n', encoding="utf-8")
    with pytest.raises(PatchError, match=r"\[applies\] save"):
        read_pack(tmp_path / "p")


def test_auto_is_checked_before_the_plan_and_the_run_never_prompts_under_dry_run_or_no_ask(tmp_path, saves, capsys,
                                                                                         monkeypatch):
    # S4 (goal 2026-11-19__22-43-27): a wrong --auto stops the run naming the questions; the asker the rules get is
    # interactive only at a terminal without --dry-run or --no-ask
    from ck3_save_migrator import choices as CH
    s, g = old_save(saves), game(tmp_path)
    code, out, err = run(capsys, "update", str(s), "--game-dir", str(g), "--auto", "pastures=k", "--no-lint")
    assert code != 0 and "the questions are: duchies, lost_buildings, lost_land, resources" in err
    made = []
    real = CH.Asker
    monkeypatch.setattr(CH, "Asker", lambda **kw: made.append(kw) or real(**kw))
    monkeypatch.setattr(cli, "interactive", lambda: True)
    for flags in (("--dry-run",), ("--no-ask",)):
        made.clear()
        run(capsys, "update", str(s), "--game-dir", str(g), "--no-lint", "--custom-faith-as", "faith",
            "--auto", "all=newgame", *flags)
        assert made and all(kw["interactive"] is False for kw in made) and \
            made[0]["auto"] == {"resources": "k", "duchies": "l", "lost_land": "s", "lost_buildings": "s"}
