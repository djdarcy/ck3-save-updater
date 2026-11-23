"""One copy of each autosave content, for the guard a game run takes of the player's autosaves.

A guarded run used to copy every autosave into its run folder, and most runs found the same autosaves: 261 copies
held 11 contents, 48.5 GB for 1.72 GB (2026-11-22). djdarcy's rule: "we can create NEW backups when the SHAs don't
match". So a guard hashes each autosave, keeps its content once in a store, ``<store>/<sha256>.ck3``, and writes a
MANIFEST.json in the run's guard folder naming each file it guarded and where its content is. A restore reads the
store, checks the copy's sha256 before writing anything, writes through a temporary file, checks that file, and only
then replaces the target.

Built on dazzle-filekit: ``calculate_file_hash`` hashes, ``atomic_write_json`` writes the manifest,
``AtomicStreamWriter`` makes each copy atomic (a sibling ``.tmp``, renamed over the target on success, discarded on
failure), and ``collect_file_metadata`` / ``apply_file_metadata`` keep the copy's timestamps. ``AtomicStreamWriter``
opens its file in text mode, so the bytes pass through as latin-1 with newline translation off, which maps every byte
to one character and back unchanged; a binary mode on the writer is the library change that would remove this
(the tech-stack review, 2026-11-22). The functions write only to the paths they are given.
"""
from __future__ import annotations

import json
from pathlib import Path

from dazzle_filekit.operations import (AtomicStreamWriter, apply_file_metadata, atomic_write_json,
                                       collect_file_metadata)
from dazzle_filekit.verification import calculate_file_hash

MANIFEST = "MANIFEST.json"
_CHUNK = 1 << 22


class GuardError(Exception):
    """A guard could not be taken safely: a file that could not be hashed, a store copy that does not hash to its
    name, or a copy that did not verify."""


def sha256(path: Path) -> str:
    """The file's sha256, from dazzle-filekit. Raises GuardError when it cannot be read (filekit returns no value then,
    and a guard must refuse loudly)."""
    h = calculate_file_hash(path, ["SHA256"], buffer_size=_CHUNK).get("SHA256")
    if not h:
        raise GuardError(f"could not hash {path}")
    return h.lower()


def stored(store: Path, sha: str) -> Path:
    return Path(store) / f"{sha}.ck3"


def copy_verified(source: Path, dest: Path, sha: str) -> bool:
    """Copy ``source`` to ``dest`` atomically, and only if the copy hashes to ``sha``: written to a sibling temporary
    file, hashed there, then renamed over ``dest`` with ``source``'s timestamps. False, with ``dest`` untouched and the
    temporary file removed, when the copy does not hash to ``sha``."""
    source, dest = Path(source), Path(dest)
    meta = collect_file_metadata(source)
    w = AtomicStreamWriter(dest, encoding="latin-1", newline="")
    w.open()
    try:
        with open(source, "rb") as f:
            for chunk in iter(lambda: f.read(_CHUNK), b""):
                w.write(chunk.decode("latin-1"))
        w.flush()
        got = calculate_file_hash(w.tmp_path, ["SHA256"], buffer_size=_CHUNK).get("SHA256", "")
        ok = got.lower() == sha
    except BaseException:
        w.close(success=False)
        raise
    w.close(success=ok)
    if ok:
        apply_file_metadata(dest, meta)
    return ok


def take(saves_dir: Path, guard_dir: Path, store: Path, pattern: str = "autosave*.ck3") -> dict[str, str]:
    """Guard every ``pattern`` file in ``saves_dir``: each content copied into ``store`` only when its sha256 is new
    (verified on the way in), and a manifest written in ``guard_dir``. Returns file name -> sha256. Raises GuardError,
    having written no manifest, if a copy does not verify or a store copy no longer hashes to its name."""
    store, guard_dir = Path(store), Path(guard_dir)
    store.mkdir(parents=True, exist_ok=True)
    guard_dir.mkdir(parents=True, exist_ok=True)
    rows, guarded = [], {}
    for f in sorted(Path(saves_dir).glob(pattern)):
        h = sha256(f)
        dest = stored(store, h)
        if dest.exists():
            if sha256(dest) != h:
                raise GuardError(f"the store's copy {dest.name} does not hash to its name; nothing guarded")
        elif not copy_verified(f, dest, h):
            raise GuardError(f"the backup of {f.name} did not verify; nothing guarded")
        st = f.stat()
        rows.append({"name": f.name, "sha256": h, "size": st.st_size, "mtime": st.st_mtime, "store": str(dest)})
        guarded[f.name] = h
    atomic_write_json(guard_dir / MANIFEST, {"files": rows}, indent=1)
    return guarded


def read(guard_dir: Path) -> dict[str, tuple[str, Path]]:
    """file name -> (sha256, where its content is), from a guard folder's manifest; a guard folder from before the store
    (the copies themselves in it) is read too, each copy hashed."""
    guard_dir = Path(guard_dir)
    m = guard_dir / MANIFEST
    if m.is_file():
        out = {}
        for r in json.loads(m.read_text(encoding="utf-8"))["files"]:
            p = Path(r["store"])
            if not p.is_absolute():
                # the 2026-11-22 cleanup wrote paths relative to the project root (private/data/autosave-guard-store/..),
                # and its guard folders sit at <root>/private/data/runs/<run>/autosave-guard
                p = guard_dir.resolve().parents[4] / p
            out[r["name"]] = (r["sha256"], p)
        return out
    return {f.name: (sha256(f), f) for f in sorted(guard_dir.glob("autosave*.ck3"))}


def restore(source: Path, sha: str, dest: Path) -> bool:
    """Put ``source`` (a store copy, or an old guard folder's copy) back at ``dest``, only if it hashes to ``sha``:
    checked before anything is written, then copied with ``copy_verified``. False, with ``dest`` untouched, when the
    source is missing or does not hash to ``sha``."""
    source = Path(source)
    if not source.is_file() or sha256(source) != sha:
        return False
    return copy_verified(source, dest, sha) and sha256(dest) == sha
