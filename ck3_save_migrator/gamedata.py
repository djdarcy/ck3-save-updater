"""The game data the tool ships: facts about other people's builds, one home, one rule.

A fact has a **kind** (fields, genes, titles, slots, created_at_load, successors, map, costs), a **build** it describes (a game
version or a mod build, spelled ``<product>_<version>``: ``vanilla_1.21.0``, ``epe_1.6.0``), and a way it was
obtained (a names-only copy of the build's files, measured from a save the game wrote, or kept by hand). They live
at ``game_data/<kind>/<build>/``: kind first, so two builds of a kind are sibling folders a person can diff
(djdarcy, 2026-11-24: "I can just use bcomp against two folders in the same subfolder and instantly see what's
changed"). Every build is a folder, and each holds a ``manifest.toml`` that says what is in it and where it came
from. Design: ``2026-11-24__00-49-04__dev-workflow-process__one-home-for-the-game-data-we-ship.md`` (addenda A, B).

This module only finds the folders. How a reader picks a build for a save (by its version line, as the gene and
title tables do through their ``game_line``) stays with the reader: the move changed where the data lives, not how
a build is chosen.
"""
from __future__ import annotations

from importlib import resources
from pathlib import Path


def root() -> Path:
    """``ck3_save_migrator/game_data`` as a path (the package is installed as files, never zipped)."""
    return Path(str(resources.files("ck3_save_migrator").joinpath("game_data")))


def kind_dir(kind: str) -> Path:
    """The folder of one kind, ``game_data/<kind>`` (it may not exist)."""
    return root() / kind


def find(kind: str, build: str) -> Path | None:
    """``game_data/<kind>/<build>``, or None when the tool ships no such build of that kind."""
    d = kind_dir(kind) / build
    return d if d.is_dir() else None


def builds(kind: str) -> list[str]:
    """The builds the tool ships of one kind, sorted by name."""
    d = kind_dir(kind)
    return sorted(p.name for p in d.iterdir() if p.is_dir()) if d.is_dir() else []


def vanilla(version: str) -> str:
    """The build name of a game version: ``vanilla_<version>``."""
    return f"vanilla_{version}"
