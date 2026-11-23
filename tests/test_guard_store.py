"""The autosave guard's store: each content kept once, a manifest per guard, restores checked by sha256
(ck3_save_migrator.guard_store; djdarcy 2026-11-22, "NEW backups when the SHAs don't match").

Every path here is under tmp_path, and the functions write only to the paths they are given, so no test can reach a
real save folder.
"""
from __future__ import annotations

import json

import pytest

from ck3_save_migrator import guard_store as gs


def saves(tmp_path, **files):
    d = tmp_path / "save games"
    d.mkdir(exist_ok=True)
    for name, body in files.items():
        (d / f"{name}.ck3").write_bytes(body)
    return d


def test_a_content_already_in_the_store_is_not_copied_again_and_each_guard_lists_its_files(tmp_path):
    d = saves(tmp_path, autosave=b"year 987", autosave_1=b"year 986", My_Campaign=b"not an autosave")
    store = tmp_path / "store"
    first = gs.take(d, tmp_path / "run1" / "autosave-guard", store)
    assert set(first) == {"autosave.ck3", "autosave_1.ck3"}               # only the autosaves
    assert len(list(store.glob("*.ck3"))) == 2
    kept = {p.name: p.stat().st_mtime_ns for p in store.glob("*.ck3")}
    (d / "autosave_2.ck3").write_bytes(b"year 986")                       # the same content under a new name
    second = gs.take(d, tmp_path / "run2" / "autosave-guard", store)
    assert len(list(store.glob("*.ck3"))) == 2                            # nothing new to keep
    assert {p.name: p.stat().st_mtime_ns for p in store.glob("*.ck3")} == kept
    assert second["autosave_2.ck3"] == second["autosave_1.ck3"]
    rows = json.loads((tmp_path / "run2" / "autosave-guard" / gs.MANIFEST).read_text())["files"]
    assert [r["name"] for r in rows] == ["autosave.ck3", "autosave_1.ck3", "autosave_2.ck3"]
    assert all(gs.sha256(gs.stored(store, r["sha256"])) == r["sha256"] for r in rows)
    (d / "autosave.ck3").write_bytes(b"year 988")                         # a new content: one new copy
    gs.take(d, tmp_path / "run3" / "autosave-guard", store)
    assert len(list(store.glob("*.ck3"))) == 3


def test_a_store_copy_that_no_longer_matches_its_name_refuses_the_guard(tmp_path):
    d = saves(tmp_path, autosave=b"year 987")
    store = tmp_path / "store"
    h = gs.take(d, tmp_path / "run1" / "autosave-guard", store)["autosave.ck3"]
    gs.stored(store, h).write_bytes(b"damaged")
    with pytest.raises(gs.GuardError, match="does not hash to its name"):
        gs.take(d, tmp_path / "run2" / "autosave-guard", store)
    assert not (tmp_path / "run2" / "autosave-guard" / gs.MANIFEST).exists()


def test_a_restore_writes_only_a_copy_that_hashes_to_what_was_guarded(tmp_path):
    d = saves(tmp_path, autosave=b"the player's")
    store = tmp_path / "store"
    h = gs.take(d, tmp_path / "run" / "autosave-guard", store)["autosave.ck3"]
    target = d / "autosave.ck3"
    target.write_bytes(b"the game's yearly autosave")
    assert gs.restore(gs.stored(store, h), h, target) and target.read_bytes() == b"the player's"
    target.write_bytes(b"the game's again")
    gs.stored(store, h).write_bytes(b"damaged")
    assert not gs.restore(gs.stored(store, h), h, target)
    assert target.read_bytes() == b"the game's again"                     # untouched
    assert not gs.restore(tmp_path / "missing.ck3", h, target)
    assert not list(d.glob("*.tmp"))


def test_a_copy_is_byte_for_byte_and_keeps_its_timestamps(tmp_path):
    # every byte value, and the line endings a text writer would translate, survive the copy unchanged
    body = bytes(range(256)) * 64 + b"\r\n\n\r" * 100
    src = tmp_path / "a.ck3"
    src.write_bytes(body)
    import os
    os.utime(src, (1_700_000_000, 1_700_000_000))
    dest = tmp_path / "b.ck3"
    assert gs.copy_verified(src, dest, gs.sha256(src))
    assert dest.read_bytes() == body and int(dest.stat().st_mtime) == 1_700_000_000
    assert not gs.copy_verified(src, tmp_path / "c.ck3", "0" * 64)       # a sha it cannot match: nothing written
    assert not (tmp_path / "c.ck3").exists() and not list(tmp_path.glob("*.tmp"))


def test_a_guard_folder_is_read_from_its_manifest_or_from_its_own_copies(tmp_path):
    d = saves(tmp_path, autosave=b"year 987")
    store = tmp_path / "store"
    h = gs.take(d, tmp_path / "new" / "autosave-guard", store)["autosave.ck3"]
    assert gs.read(tmp_path / "new" / "autosave-guard") == {"autosave.ck3": (h, gs.stored(store, h))}
    old = tmp_path / "old" / "autosave-guard"                             # a guard from before the store
    old.mkdir(parents=True)
    (old / "autosave.ck3").write_bytes(b"year 987")
    assert gs.read(old) == {"autosave.ck3": (h, old / "autosave.ck3")}
    # the 2026-11-22 cleanup's manifests name the store relative to the project root
    root = tmp_path / "proj"
    guard = root / "private" / "data" / "runs" / "r1" / "autosave-guard"
    guard.mkdir(parents=True)
    (guard / gs.MANIFEST).write_text(json.dumps({"files": [
        {"name": "autosave.ck3", "sha256": h, "store": f"private/data/autosave-guard-store/{h}.ck3"}]}))
    assert gs.read(guard)["autosave.ck3"][1] == (root / "private" / "data" / "autosave-guard-store" / f"{h}.ck3")
