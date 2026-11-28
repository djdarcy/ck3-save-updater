"""rewrite_hash_refs.py: references to rewritten commits, found and rewritten through composed maps.

CONSEQUENCE: 7 (safety) -- a wrong rewrite silently points a record at the wrong commit; nobody looks for it after.
Each case is one rule of the design (2026-11-18): never guess an ambiguous prefix, keep each citation's length,
compose maps in order, leave dated records alone under --living-only, and touch nothing but the reported tokens.
"""
import importlib.util
import json
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("rhr", Path(__file__).resolve().parents[1] / "scripts" / "rewrite_hash_refs.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

A_OLD, A_MID, A_NEW = "aaaa111" + "1" * 33, "bbbb222" + "2" * 33, "cccc333" + "3" * 33
# two old commits that share a 7-character prefix: a 7-character citation of either is ambiguous
D_OLD, E_OLD = "dddd444" + "4" * 33, "dddd444" + "5" * 33
D_NEW, E_NEW = "eeee555" + "5" * 33, "ffff666" + "6" * 33


@pytest.fixture
def maps(tmp_path):
    m1 = tmp_path / "commit-map"
    m1.write_text(f"old                                      new\n{A_OLD} {A_MID}\n{D_OLD} {D_NEW}\n{E_OLD} {E_NEW}\n",
                  encoding="utf-8")
    m2 = tmp_path / "resign-map"                      # the second step: A was re-signed, so it moved again
    m2.write_text(f"{A_MID} {A_NEW}\n", encoding="utf-8")
    return [str(m1), str(m2)]


def run(args, capsys):
    R.main(args)
    return capsys.readouterr().out


def test_maps_compose_in_order_and_a_citation_keeps_its_length(tmp_path, maps, capsys):
    doc = tmp_path / "repo" / "CHANGELOG.md"
    doc.parent.mkdir()
    doc.write_text(f"see aaaa111 and the full {A_OLD} here\n", encoding="utf-8")
    out = run(["--map", maps[0], "--map", maps[1], str(doc.parent)], capsys)
    assert "aaaa111 -> cccc333" in out and doc.read_text(encoding="utf-8").startswith("see aaaa111")  # report only
    run(["--map", maps[0], "--map", maps[1], "--apply", str(doc.parent)], capsys)
    assert doc.read_text(encoding="utf-8") == f"see cccc333 and the full {A_NEW} here\n"


def test_an_intermediate_hash_is_not_counted_as_an_old_commit(maps):
    # the second map's key A_MID is the first map's output, not a commit any document cites (found on the real
    # run: 363 "commits" where 229 changed)
    final = R.compose([R.read_map(Path(m)) for m in maps])
    assert set(final) == {A_OLD, D_OLD, E_OLD} and final[A_OLD] == A_NEW


def test_a_commit_map_is_never_rewritten(tmp_path, maps, capsys):
    # the map in the vault is how an old hash is resolved after the rewrite; rewriting it would destroy the lookup
    vault = tmp_path / "vault"
    vault.mkdir()
    kept = vault / "commit-map__2026-11-18.txt"
    kept.write_text(f"{A_OLD} {A_NEW} subject\n", encoding="utf-8")
    run(["--map", maps[0], "--map", maps[1], "--apply", str(vault)], capsys)
    assert kept.read_text(encoding="utf-8") == f"{A_OLD} {A_NEW} subject\n"


def test_an_ambiguous_prefix_is_reported_and_never_rewritten(tmp_path, maps, capsys):
    doc = tmp_path / "repo" / "note.md"
    doc.parent.mkdir()
    doc.write_text(f"ambiguous dddd444, but this one is not: {D_OLD[:9]}\n", encoding="utf-8")
    out = run(["--map", maps[0], "--apply", str(doc.parent)], capsys)
    assert "dddd444 AMBIGUOUS" in out
    assert doc.read_text(encoding="utf-8") == f"ambiguous dddd444, but this one is not: {D_NEW[:9]}\n"


def test_hex_that_names_no_rewritten_commit_is_untouched(tmp_path, maps, capsys):
    doc = tmp_path / "repo" / "report.md"
    doc.parent.mkdir()
    text = "sha256 1234567890abcdef, colour #a1b2c3, and an unchanged commit 9999999\n"
    doc.write_text(text, encoding="utf-8")
    out = run(["--map", maps[0], "--apply", str(doc.parent)], capsys)
    assert doc.read_text(encoding="utf-8") == text and "would rewrite 0" not in out and "rewrote 0 reference" in out


def test_living_only_leaves_dated_documents_alone(tmp_path, maps, capsys):
    vault = tmp_path / "vault"
    vault.mkdir()
    dated = vault / "2026-11-18__12-00-00__postmortem.md"
    living = vault / "OPEN-LOOPS.md"
    dated.write_text("parent aaaa111\n", encoding="utf-8")
    living.write_text("parent aaaa111\n", encoding="utf-8")
    run(["--map", maps[0], "--living-only", "--apply", str(vault)], capsys)
    assert dated.read_text(encoding="utf-8") == "parent aaaa111\n"
    assert living.read_text(encoding="utf-8") == "parent bbbb222\n"


def test_include_scopes_the_run_and_the_record_lists_every_edit(tmp_path, maps, capsys):
    root = tmp_path / "vault"
    (root / "_oracle").mkdir(parents=True)
    mine = root / "_oracle" / "manifest.md"
    other = root / "notes.md"
    mine.write_text("aaaa111\n", encoding="utf-8")
    other.write_text("aaaa111\n", encoding="utf-8")
    rec = tmp_path / "edits.json"
    run(["--map", maps[0], "--include", "_oracle/*", "--apply", "--record", str(rec), str(root)], capsys)
    assert mine.read_text(encoding="utf-8") == "bbbb222\n" and other.read_text(encoding="utf-8") == "aaaa111\n"
    edits = json.loads(rec.read_text(encoding="utf-8"))
    assert [(Path(e["file"]).name, e["old"], e["new"]) for e in edits] == [("manifest.md", "aaaa111", "bbbb222")]
