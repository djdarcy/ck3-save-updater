"""lint's carried-fields check (lint.check_reference_fields): a migrated entry carries the fields the game's own
entries of that kind carry. Finding F25 (2026-11-16): the carried custom faith had no faith_type, so event text naming
its god printed a blank."""

from __future__ import annotations

import pytest

from ck3_save_migrator import baselines as B
from ck3_save_migrator import lint as L

META = b'meta_data={\n\tsave_game_version=18\n\tversion="1.20.1.2"\n}\n'


def faith(i: int, ftype: str | None = "christian_faith", extra: str = "") -> str:
    t = f"\t\t\tfaith_type={ftype}\t\t\treligion=0\n" if ftype is not None else "\t\t\treligion=0\n"
    return f"\t\t{i}={{\n{t}\t\t\tname=\"F{i}\"\n{extra}\t\t}}\n"


def save(*faiths: str, meta: bytes = META, rites: int = 0) -> bytes:
    rite_block = ("rites={\n\tdatabase={\n" + "".join(f"\t\t{i}={{\n\t\t\tfaith={i}\n\t\t}}\n" for i in range(rites))
                  + "\t}\n}\n") if rites else ""
    return meta + ("faiths={\n\tdatabase={\n" + "".join(faiths) + "\t}\n}\n" + rite_block).encode()


def run(g: bytes, reference: bytes | None = None) -> L.LintReport:
    rep = L.LintReport()
    L.check_reference_fields(g, rep, reference)
    return rep


def finding(rep: L.LintReport, check_start: str):
    return next((f for f in rep.findings if f.check.startswith(check_start)), None)


REF = save(*(faith(i) for i in range(30)))


def test_a_faith_without_faith_type_is_named_with_what_it_costs_the_player():
    rep = run(save(*(faith(i) for i in range(29)), faith(29, None)), REF)
    f = finding(rep, "entries carry the fields")
    assert f is not None and f.severity == "warn" and f.count == 1
    assert "faiths/database: 1 of 30 lack `faith_type`" in f.examples[0] and "e.g. 29" in f.examples[0]
    assert "event text that names the faith's god shows a blank" in f.examples[0]


def test_an_empty_faith_type_is_a_gap_too():
    # the game's own re-save wrote faith_type="" for the faith the update left without one
    rep = run(save(*(faith(i) for i in range(29)), faith(29, '""')), REF)
    assert "missing 0, empty 1" in finding(rep, "entries carry the fields").examples[0]


def test_the_game_s_own_save_against_itself_has_no_gap():
    # check L2: a share the game itself leaves at 29 of 30 is not a gap in a save that matches it
    ref = save(*(faith(i) for i in range(29)), faith(29, None))
    assert finding(run(ref, ref), "entries carry the fields") is None


def test_a_field_the_game_leaves_out_of_some_entries_is_flagged_only_beyond_that_share():
    # the game leaves `extra` off 2 of 100 (98%, above the threshold); ours leaving it off 2 of 100 is normal,
    # leaving it off 30 of 100 is not
    ref = save(*(faith(i, extra="\t\t\textra=1\n" if i >= 2 else "") for i in range(100)))
    same = save(*(faith(i, extra="\t\t\textra=1\n" if i >= 2 else "") for i in range(100)))
    worse = save(*(faith(i, extra="\t\t\textra=1\n" if i >= 30 else "") for i in range(100)))
    assert finding(run(same, ref), "entries carry the fields") is None
    assert "30 of 100 lack `extra`" in finding(run(worse, ref), "entries carry the fields").examples[0]


def test_the_allowance_is_the_game_s_share_plus_three_standard_deviations_and_its_edge_passes():
    # the game leaves `extra` off 1 of 100: 1 expected in 100 of ours, allowance 1 + 3 * 1 = 4. Four of ours without
    # it is still within (mutation M2, no deviation term, 2026-11-16); five is a gap
    ref = save(*(faith(i, extra="\t\t\textra=1\n" if i >= 1 else "") for i in range(100)))
    four = save(*(faith(i, extra="\t\t\textra=1\n" if i >= 4 else "") for i in range(100)))
    five = save(*(faith(i, extra="\t\t\textra=1\n" if i >= 5 else "") for i in range(100)))
    assert finding(run(four, ref), "entries carry the fields") is None
    assert "5 of 100 lack `extra`" in finding(run(five, ref), "entries carry the fields").examples[0]


def test_a_field_left_out_on_purpose_is_info_with_its_measurement_not_a_warning():
    ref = META + (b"rites={\n\tdatabase={\n" + b"".join(b"\t\t%d={\n\t\t\trite_type=r\n\t\t}\n" % i for i in range(99))
                  + b"\t\t99={\n\t\t\tname=x\n\t\t}\n\t}\n}\n")
    ours = META + (b"rites={\n\tdatabase={\n" + b"".join(b"\t\t%d={\n\t\t\trite_type=r\n\t\t}\n" % i for i in range(90))
                   + b"".join(b"\t\t%d={\n\t\t\tname=x\n\t\t}\n" % i for i in range(90, 100)) + b"\t}\n}\n")
    rep = run(ours, ref)
    assert finding(rep, "entries carry the fields") is None
    info = finding(rep, "fields left out on purpose")
    assert info.severity == "info" and "a rite made in play has none" in info.examples[0]


def test_without_a_reference_the_shipped_baseline_for_the_save_s_version_is_the_witness():
    name, ref, base = L.field_witness(META, None)
    assert name == "the field baseline for 1.20.1.2" and ref is None and base is not None
    # the shipped baseline has 103 faiths, every one with faith_type: one of ours without it is a gap
    rep = run(save(*(faith(i) for i in range(29)), faith(29, None)))
    assert any("1 of 30 lack `faith_type`" in e for e in finding(rep, "entries carry the fields").examples)


def test_a_version_with_no_baseline_and_no_reference_is_skipped_and_says_so():
    rep = run(save(faith(0), meta=b'meta_data={\n\tversion="1.8.1"\n}\n'))
    assert rep.findings == []
    assert any("no field baseline for 1.8.1 ships with the tool" in s for s in rep.skipped)


def test_a_kind_the_witness_lacks_is_listed_as_nothing_to_compare_with_never_as_clean():
    rep = run(save(*(faith(i) for i in range(30)), rites=25), REF)
    nothing = finding(rep, "kinds of entry with nothing to compare with")
    assert nothing is not None and nothing.examples == ["rites/database"]


def test_titles_without_a_capital_are_the_game_s_own_shape_and_listed_as_such():
    # 544 titles without a capital in the original 1.8.1 save, the update's output and the game's re-save alike
    # (carried-fields S5): info with that measurement, not a warning
    ref = META + (b"landed_titles={\n\tlanded_titles={\n"
                  + b"".join(b"\t\t%d={\n\t\t\tkey=c_%d\n\t\t\tcapital=%d\n\t\t}\n" % (i, i, i) for i in range(30))
                  + b"\t}\n}\n")
    ours = META + (b"landed_titles={\n\tlanded_titles={\n"
                   + b"".join(b"\t\t%d={\n\t\t\tkey=c_%d\n\t\t\tcapital=%d\n\t\t}\n" % (i, i, i) for i in range(20))
                   + b"".join(b"\t\t%d={\n\t\t\tkey=x_%d\n\t\t}\n" % (i, i) for i in range(20, 30)) + b"\t}\n}\n")
    rep = run(ours, ref)
    assert finding(rep, "entries carry the fields") is None
    assert "a title with no land has none" in finding(rep, "fields left out on purpose").examples[0]


@pytest.mark.parametrize("fields, ran", [(True, True), (False, False)])
def test_lint_gamestate_runs_the_check_unless_told_not_to(monkeypatch, fields, ran):
    calls = []
    monkeypatch.setattr(L, "check_reference_fields", lambda g, rep, ref=None: calls.append(1))
    L.lint_gamestate(META + b"living={\n}\n", keys=False, fields=fields)
    assert bool(calls) is ran


def test_the_shipped_baseline_flags_nothing_in_a_save_shaped_like_it():
    # every field of the shipped faiths at its own share: no gap (the baseline and the check agree with each other)
    b = B.load_baseline("1.20.1.2")
    fields = [k for k, (p, e) in b["databases"]["faiths/database"]["fields"].items() if p - e >= 0.97]
    body = "".join(f"\t\t{i}={{\n" + "".join(f"\t\t\t{k}=x\n" for k in fields) + "\t\t}\n" for i in range(30))
    g = META + ("faiths={\n\tdatabase={\n" + body + "\t}\n}\n").encode()
    rep = run(g)
    gap = finding(rep, "entries carry the fields")
    assert gap is None or not any(e.startswith("faiths/database") for e in gap.examples)


def test_the_references_half_is_remembered_and_a_remembered_answer_is_the_computed_one(monkeypatch):
    """The reference's coverage is the same for every update against the same reference save, so it is computed
    once and kept (2026-11-25: about half of the check's time). The report is the same either way; another
    reference is computed afresh; a file that does not match what it says about itself is never used."""
    from ck3_save_migrator._vendor.savediff import keys as K
    ours = save(*(faith(i) for i in range(29)), faith(29, None))
    computed: list[int] = []
    real = K.field_coverage

    def counting(g, index, path):
        computed.append(len(g))
        return real(g, index, path)
    monkeypatch.setattr(K, "field_coverage", counting)

    first = run(ours, REF)
    assert computed.count(len(REF)) == 1 and len(L.coverage_cache_files()) == 1
    computed.clear()
    again = run(ours, REF)
    assert computed == [len(ours)]                                   # only our side: the reference was remembered
    assert [(f.check, f.count, f.examples) for f in again.findings] == [
        (f.check, f.count, f.examples) for f in first.findings] and first.findings

    other = save(*(faith(i, extra="\t\t\textra=1\n") for i in range(30)))      # another reference: its own answer
    assert "lack `extra`" in finding(run(ours, other), "entries carry the fields").examples[0]
    assert len(L.coverage_cache_files()) == 2

    # a remembered file that lies (another reference's content under this one's name) is not used
    a, b = L.coverage_cache_files()
    mine = next(p for p in (a, b) if __import__("hashlib").sha256(REF).hexdigest()[:32] in p.name)
    theirs = b if mine is a else a
    mine.write_bytes(theirs.read_bytes())
    computed.clear()
    assert finding(run(ours, REF), "entries carry the fields").examples == finding(first, "entries carry the").examples
    assert len(REF) in computed                                       # computed again, and the file replaced
    mine.write_text("{ torn", encoding="utf-8")
    assert finding(run(ours, REF), "entries carry the fields").examples == finding(first, "entries carry the").examples

    assert L.clear_coverage_cache()[0] == 2 and L.coverage_cache_files() == []


def test_with_the_cache_switched_off_nothing_is_kept(monkeypatch):
    from ck3_save_migrator import config
    monkeypatch.setattr(config, "index_cache_on", lambda path=None: False)
    run(save(*(faith(i) for i in range(30))), REF)
    assert L.coverage_cache_files() == []


def test_a_field_no_rule_determines_stays_a_warning_and_says_why():
    # after-goal-pass goal S3: artifact types follow from nothing in both 1.20.1.2 references -- unknown, not guessed
    ref = META + (b"artifacts={\n\tartifacts={\n"
                  + b"".join(b"\t\t%d={\n\t\t\ttype=book\n\t\t}\n" % i for i in range(30)) + b"\t}\n}\n")
    ours = META + (b"artifacts={\n\tartifacts={\n"
                   + b"".join(b"\t\t%d={\n\t\t\tname=x\n\t\t}\n" % i for i in range(30)) + b"\t}\n}\n")
    gap = finding(run(ours, ref), "entries carry the fields")
    assert gap is not None and "no rule determines it" in gap.examples[0]


@pytest.mark.parametrize("path, field", [("coat_of_arms/coat_of_arms_manager_database", "colored_emblem"),
                                         ("landed_titles/landed_titles", "coat_of_arms_id"),
                                         ("tax_slot_manager/database", "tax_collector")])
def test_the_game_s_own_shapes_found_in_s3_are_info_with_their_measurement(path, field):
    top, sub = path.split("/")
    ref = META + (f"{top}={{\n\t{sub}={{\n".encode()
                  + b"".join(b"\t\t%d={\n\t\t\t%s=1\n\t\t}\n" % (i, field.encode()) for i in range(30)) + b"\t}\n}\n")
    ours = META + (f"{top}={{\n\t{sub}={{\n".encode()
                   + b"".join(b"\t\t%d={\n\t\t\tother=1\n\t\t}\n" % i for i in range(30)) + b"\t}\n}\n")
    rep = run(ours, ref)
    assert finding(rep, "entries carry the fields") is None
    assert finding(rep, "fields left out on purpose").examples[0].endswith(L.FIELDS_AS_THE_GAME_WROTE[(path, field)])
