"""Turning a pack into ``Rule`` objects the migrator runs like its registered rules.

``rules_from_pack(pack)`` gives one ``Rule`` per patch, in the pack's ``order``, with the patch's id, name, since,
title (as the description), default and requires. A declarative patch's ``apply`` runs the engine; a code patch's
``apply`` IS the named function (so a pack that wraps the registered rules runs the very same code); a run patch's
runs its program. ``SHIPPED`` is the pack inside the package, read with ``importlib.resources``.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib
import sys
import importlib.util
from importlib.resources import files
from pathlib import Path

from ..rule_types import Rule, RuleContext      # not from ..rules, whose REGISTRY is built by rules_from_pack
from . import engine
from .model import Pack, Patch, PatchError, as_folder, load_pack
from .run import context_values, run_patch

SHIPPED = "to_1_20"
# the built-in packs after SHIPPED, in chain order (patch day 2026-11-17). Each is read for the plan's pack rows; one
# with no patches yet is a frame, which declares its span and never counts as covering a gap
SHIPPED_AFTER = ("to_1_21", "repair_1_21")    # repair_1_21: phase two, on a 1.21 save the game converted
CONTEXT_FIELDS = {f.name for f in dataclasses.fields(RuleContext) if f.name != "state"}


def shipped_pack_folder(name: str = SHIPPED):
    return files("ck3_save_migrator.packs").joinpath(name)


def read_pack(source=None) -> Pack:
    """The shipped pack when ``source`` is None; otherwise the pack folder at ``source`` (a path on disk)."""
    if source is None:
        return load_pack(shipped_pack_folder(), from_disk=False, context_fields=CONTEXT_FIELDS)
    if source in SHIPPED_AFTER:
        return load_pack(shipped_pack_folder(source), from_disk=False, context_fields=CONTEXT_FIELDS)
    folder = as_folder(source)
    if isinstance(folder, Path) and not folder.is_dir():
        raise PatchError(f"{folder}: not a pack folder")
    return load_pack(folder, from_disk=True, context_fields=CONTEXT_FIELDS)


def later_patches() -> list[Patch]:
    """Every patch of the later built-in packs (``SHIPPED_AFTER``), in chain order. They are not in the rules
    registry, which holds ``SHIPPED`` alone, so the code that resolves a rule's id or name (``--rules -R47``,
    ``disable R51``) asks here as well."""
    return [p for name in SHIPPED_AFTER for p in read_pack(name).ordered()]


def find_later_patch(token: str) -> Patch | None:
    """The later built-in pack's patch ``token`` names (its id or its name, any case), else None."""
    t = token.strip().lower()
    return next((p for p in later_patches() if t in (p.id.lower(), p.name.lower())), None)


def _function(patch: Patch):
    target, fn = patch.script.rsplit(":", 1)
    if target.endswith(".py"):
        folder = Path(str(patch.folder)).resolve()
        path = (folder / target).resolve()
        if not path.is_relative_to(folder):            # a link out of the folder; the loader refuses '..' already
            raise PatchError(f"{patch.source}: field 'script' names {target}, which is outside the patch folder")
        if not path.is_file():
            raise PatchError(f"{patch.source}: field 'script' names {target}, which is not in the patch folder")
        # registered under a unique name before it runs: dataclasses and the like look their module up there
        name = f"ck3sm_patch_{hashlib.sha256(str(path).encode()).hexdigest()[:16]}"
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        try:
            spec.loader.exec_module(mod)
        except Exception as exc:
            sys.modules.pop(name, None)
            raise PatchError(f"{patch.source}: field 'script': {target} failed to load "
                             f"({type(exc).__name__}: {exc})") from exc
    else:
        try:
            mod = importlib.import_module(target)
        except ImportError as exc:
            raise PatchError(f"{patch.source}: field 'script' names module {target!r}, which cannot be imported "
                             f"({exc})") from None
    func = getattr(mod, fn, None)
    if not callable(func):
        raise PatchError(f"{patch.source}: field 'script' names {fn!r}, which {target!r} does not define")
    return func


def edit_function(patch: Patch):
    """The function a code edit's or a view's ``script`` names: an edit's is ``plan(ctx, params) -> (changes,
    what)``, a view's ``show(ctx, params) -> lines`` (``ctx``: ``edit.EditContext``)."""
    return _function(patch)


def _declarative(patch: Patch):
    def apply(save, ctx, rule):
        values = context_values(ctx)
        # a check that planned this patch just before, on these very bytes (the same object, never the same
        # content) and with the same values, leaves its plan in ctx.state["findings"]; anything else plans again
        hit = ((getattr(ctx, "state", None) or {}).get("findings") or {}).get(rule.id)
        if hit is not None and hit[0] is save.gamestate and hit[1] == values:
            pl = engine.apply_plan(save, hit[2])
        else:
            pl = engine.apply_patch(save, patch, values)
        extra = {"edits": pl.stats}
        if pl.failure:
            extra["failed"] = pl.failure
        count = {"found": "found", "blocks": "blocks", "blocks-hit": "blocks_hit"}[patch.matched]
        return rule.result(matched=sum(r.get(count, 0) for r in pl.stats),
                           edited=len(pl.edits) if not pl.failure else 0,
                           extra=extra)
    apply.patch = patch
    apply.__doc__ = f"{patch.title} (the declarative patch {patch.source}: {len(patch.edits)} edit(s))"
    return apply


def _runner(patch: Patch):
    def apply(save, ctx, rule):
        return run_patch(save, patch, ctx, rule, ctx.state.get("patch_vars", {}))
    apply.patch = patch
    apply.__doc__ = f"{patch.title} (the run patch {patch.source})"
    return apply


def rules_from_pack(source=None, *, allow_run: bool = False) -> list[Rule]:
    """One ``Rule`` per patch of a pack, in its order. A pack read from a folder whose patches run code (a script or
    run patch) is refused unless ``allow_run``: that code runs with the player's permissions. The check covers the
    whole pack before any of its code is imported."""
    pack = source if isinstance(source, Pack) else read_pack(source)
    if pack.from_disk and not allow_run:
        for p in pack.ordered():
            if p.kind == "script":
                raise PatchError(f"{p.source}: a script patch runs Python code from the pack folder with your "
                                 "permissions; pass --allow-run to let it")
            if p.kind == "run":
                raise PatchError(f"{p.source}: a run patch runs a program with your permissions; pass --allow-run "
                                 "to let it")
    rules = []
    for p in pack.ordered():
        if p.kind == "script":
            apply = _function(p)
        elif p.kind == "run":
            apply = _runner(p)
        else:
            apply = _declarative(p)
        rules.append(Rule(p.id, p.name, p.since, p.title, apply, default=p.default, requires=p.requires,
                          needs=p.needs))
    return rules


def verdict(save_gamestate: bytes, patch: Patch, ctx: RuleContext | None = None) -> tuple[str, str]:
    """(verdict, detail) for ``patch`` on a gamestate, which is only read: "needed" (some edit would edit; the
    detail counts the edits), "done" (none would), "fails" (an ``expect`` or ``need_path`` does not hold; the
    detail names the edit, the path and the count), or "unknown" (a code or run patch: only running it would tell,
    and checking runs nothing)."""
    if patch.kind != "declarative":
        return "unknown", f"a {'code' if patch.kind == 'script' else 'run'} patch: only running it would tell"
    pl = engine.plan(save_gamestate, patch, context_values(ctx or RuleContext()))
    if pl.failure:
        return "fails", pl.failure
    if pl.needed:
        return "needed", f"{len(pl.edits)} edit(s)"
    return "done", "nothing to edit" + (" (its done marker is present)" if pl.done else "")


def run_verdict(save_gamestate: bytes, patch: Patch, *, save_file: Path | None, values: dict,
                may_run: bool) -> tuple[str, str]:
    """(verdict, detail) for a run patch from its done check: ``done = {...}`` is judged on the gamestate, as a
    declarative patch's; ``run.done_command`` is a program, run (on a copy of ``save_file``) only when ``may_run``
    (a trusted pack, or --allow-run): otherwise "unknown". Without a done check: "unknown"."""
    from .run import run_done_command
    if patch.done is not None:
        if engine._done(save_gamestate, patch):
            return "done", f"its done marker is present ({patch.done['path']} has {patch.done['key']})"
        return "needed", f"its done marker is absent ({patch.done['path']} has no {patch.done['key']})"
    if patch.run and patch.run.get("done_command"):
        if not may_run:
            return "unknown", "done_command not run: not trusted"
        if save_file is None:
            return "unknown", "done_command not run: no save file to give it"
        return run_done_command(patch, Path(save_file), values)
    return "unknown", "a run patch without a done check: only running it would tell"


def status(save_gamestate: bytes, patch: Patch, ctx: RuleContext | None = None) -> str:
    """"needed", "done", "fails" or "unknown" (code and run patches run when selected); see ``verdict``."""
    return verdict(save_gamestate, patch, ctx)[0]
