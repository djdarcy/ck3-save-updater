"""Start the old game (CK3 1.20.1.2 "Crozier") beside the current one, to look at 1.20 saves (v17, v18, a 1.20 golden).

Usage (run by a person; it takes the keyboard only when you `run`):
  python -I tests/one-offs/launch_old_ck3.py prepare              # once: build the side folder and the 1.20 user folder
  python -I tests/one-offs/launch_old_ck3.py add-save <file.ck3>  # copy a save into the 1.20 user folder (never overwrites)
  python -I tests/one-offs/launch_old_ck3.py run [SAVE_NAME]      # start 1.20; with a name, load that save at start
  python -I tests/one-offs/launch_old_ck3.py status               # what exists, and which user folder the last run used
  add --dry-run to any of them to print what it would do and change nothing.

Where things are:
- The install is badbox's 1.20.1.2, copied to plzwork on 2026-10-25 (the backup below). It is READ ONLY: nothing here
  writes into it. Its branch files say release/1.20.1, and its game files hash the same as the depot download pinned to
  1.20.1.2 (checked 2026-11-27: defines, landed titles, definition.csv, castle buildings).
- The side folder E:\\ck3-versions\\1.20.1.2 holds: junctions to the backup's game, jomini, clausewitz and launcher; a
  copy of its binaries folder (142 MB, so a file the game writes beside the exe never lands in the backup); and
  userdir.txt, which points the game at its own user folder.
- The 1.20 user folder is Documents\\Paradox Interactive\\CK3 1.20.1.2 side: its own settings, mod list, logs and
  saves, so 1.20 never touches the 1.21 game's Documents folder (settings, playset, autosaves) and both can run at once.
  Its mod list is the play6 playset's (the playset v17 was made against: Way of Scarcity's 1.20 build and the portrait
  mods); descriptors are copied from the 1.21 Documents folder's mod folder, and they point at the same mod files.

Not yet confirmed by a run (2026-11-27): that ck3.exe reads userdir.txt from the side folder (the exe holds the strings
"userdir.txt" and "userdir="; Clausewitz games read it from the install folder, so it is written both beside the exe and
one level up). `run` checks it: after the game has started it reports which logs folder the game wrote, and warns if it
was the 1.21 Documents folder.

Steam must be running (the game asks it for the DLCs you own); steam_appid.txt beside the exe stops it handing itself
back to Steam, which would start 1.21 instead. Workshop mods are their current versions, not their 1.20-era ones.

Removing the side folder: delete the junctions first, each with `Remove-Item <path>` WITHOUT -Recurse (or
`dz safedel`), then the rest. A recursive delete follows a junction into the backup.
"""
# ck3update-tools: acts-on-game   (`ck3update tools run` asks for --acts-on-game; this line changes nothing else)
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

BACKUP = Path(r"E:\backups\badbox-ck3\2026-10-25\B\Program Files (x86)\Steam\steamapps\common\Crusader Kings III")
SIDE = Path(r"E:\ck3-versions\1.20.1.2")
LINKED = ("game", "jomini", "clausewitz", "launcher")
COPIED = "binaries"
DOCS = Path(os.environ["USERPROFILE"]) / "Documents" / "Paradox Interactive"
CURRENT_USER = DOCS / "Crusader Kings III"                    # the 1.21 game's user folder: only read, for descriptors
OLD_USER = DOCS / "CK3 1.20.1.2 side"
PLAYSET = Path(r"C:\code\ck3-save-migrator\private\data\faces\acc\cfg\packs\play6\vars.toml")
VERSION = "1.20.1.2"


def say(msg: str) -> None:
    print(msg, flush=True)


def check_backup() -> None:
    settings = (BACKUP / "launcher" / "launcher-settings.json").read_text(encoding="utf-8")
    if f'"rawVersion": "{VERSION}"' not in settings:
        raise SystemExit(f"the backup install is not {VERSION}: {BACKUP}")
    if not (BACKUP / COPIED / "ck3.exe").is_file():
        raise SystemExit(f"no ck3.exe in {BACKUP / COPIED}")


def playset_mods() -> list[str]:
    """The play6 playset's mod descriptors, in its order ("mod/ugc_X.mod=<content path>" -> "mod/ugc_X.mod")."""
    pairs = tomllib.loads(PLAYSET.read_text(encoding="utf-8"))["pairs"]
    return [p.split("=", 1)[0] for p in pairs]


def junction(link: Path, target: Path, dry: bool) -> None:
    if link.exists():
        say(f"  exists: {link}")
        return
    say(f"  junction {link} -> {target}")
    if not dry:
        # PowerShell for junctions (cmd's mklink fails silently from other shells)
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"New-Item -ItemType Junction -Path '{link}' -Target '{target}' | Out-Null"], check=True)


def prepare(dry: bool) -> None:
    check_backup()
    say(f"side folder {SIDE}")
    if not dry:
        SIDE.mkdir(parents=True, exist_ok=True)
    for name in LINKED:
        junction(SIDE / name, BACKUP / name, dry)
    if (SIDE / COPIED).exists():
        say(f"  exists: {SIDE / COPIED}")
    else:
        say(f"  copy {BACKUP / COPIED} -> {SIDE / COPIED}")
        if not dry:
            shutil.copytree(BACKUP / COPIED, SIDE / COPIED)
    for where in (SIDE, SIDE / COPIED):
        say(f"  write {where / 'userdir.txt'}: {OLD_USER}")
        if not dry:
            (where / "userdir.txt").write_text(str(OLD_USER), encoding="utf-8")
    say(f"1.20 user folder {OLD_USER}")
    mods = playset_mods()
    if not dry:
        (OLD_USER / "mod").mkdir(parents=True, exist_ok=True)
        (OLD_USER / "save games").mkdir(parents=True, exist_ok=True)
    missing = []
    for m in mods:
        src, dst = CURRENT_USER / m, OLD_USER / m
        if not src.is_file():
            missing.append(m)
            continue
        if not dst.exists():
            say(f"  copy descriptor {m}")
            if not dry:
                shutil.copy2(src, dst)
    keep = [m for m in mods if m not in missing]
    say(f"  dlc_load.json: {len(keep)} mods enabled" + (f"; descriptors not found, left out: {missing}" if missing else ""))
    if not dry:
        (OLD_USER / "dlc_load.json").write_text(json.dumps({"enabled_mods": keep, "disabled_dlcs": []}, indent=2),
                                                encoding="utf-8")


def add_save(path: str, dry: bool) -> None:
    src = Path(path)
    dst = OLD_USER / "save games" / src.name
    if dst.exists():
        raise SystemExit(f"already there, left alone: {dst}")
    say(f"copy {src} -> {dst}")
    if not dry:
        shutil.copy2(src, dst)


def newest_log(user: Path) -> float:
    log = user / "logs" / "debug.log"
    return log.stat().st_mtime if log.exists() else 0.0


def run(save: str | None, dry: bool) -> None:
    exe = SIDE / COPIED / "ck3.exe"
    if not exe.is_file():
        raise SystemExit("no side folder yet: run `prepare` first")
    cmd = [str(exe)]
    if save:
        name = save if save.endswith(".ck3") else save + ".ck3"
        if not (OLD_USER / "save games" / name).is_file():
            raise SystemExit(f"not in the 1.20 user folder: {name} (use add-save)")
        cmd += ["-debug_mode", f"-loadsave={name}"]      # the form launch_load_test.py uses
    say("start: " + " ".join(cmd))
    if dry:
        return
    before_old, before_cur = newest_log(OLD_USER), newest_log(CURRENT_USER)
    subprocess.Popen(cmd, cwd=exe.parent)
    say("started; checking which user folder it writes (up to 90 s) ...")
    for _ in range(45):
        time.sleep(2)
        if newest_log(OLD_USER) > before_old:
            say(f"OK: 1.20 is writing its own user folder ({OLD_USER}).")
            return
        if newest_log(CURRENT_USER) > before_cur:
            say(f"WARNING: the 1.21 Documents folder's log changed ({CURRENT_USER}); 1.20 may be using it. If 1.21 is "
                "running too, that may be 1.21's own log. Close 1.20 if in doubt and tell the lead.")
            return
    say("no log change seen in either folder yet; look at the game window.")


def status() -> None:
    for p in [SIDE, *(SIDE / n for n in (*LINKED, COPIED)), SIDE / "userdir.txt", OLD_USER, OLD_USER / "dlc_load.json"]:
        say(f"  {'yes' if p.exists() else 'no '}  {p}")
    saves = sorted((OLD_USER / "save games").glob("*.ck3")) if (OLD_USER / "save games").exists() else []
    say(f"  saves in the 1.20 user folder: {[s.name for s in saves]}")
    log = OLD_USER / "logs" / "debug.log"
    say(f"  1.20 user folder's debug.log: {time.ctime(log.stat().st_mtime) if log.exists() else 'none yet'}")


def main(argv: list[str]) -> None:
    dry = "--dry-run" in argv
    args = [a for a in argv if a != "--dry-run"]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return
    verb, rest = args[0], args[1:]
    if verb == "prepare":
        prepare(dry)
    elif verb == "add-save" and len(rest) == 1:
        add_save(rest[0], dry)
    elif verb == "run":
        run(rest[0] if rest else None, dry)
    elif verb == "status":
        status()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
