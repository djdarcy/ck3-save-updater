"""Launch CK3 directly (no launcher) with given args, watch its logs, screenshot, collect evidence.

Usage:
  python -I launch_load_test.py <run-name> [extra ck3 args...]
Example:
  python -I launch_load_test.py baseline-orig-1.8.1 -debug_mode "-loadsave=MIGRATE_TEST__Beidh_987_10_27__orig_1.8.1.ck3"

Writes everything to <project>/private/data/runs/<timestamp>__<run-name>/:
  cmdline.txt, timeline.txt (what we saw when), shots/*.webp (periodic screen captures, WebP quality 90),
  logs/ (copy of the game's logs folder at the end), crashes/ (any new crash folders).
Stops when the process exits, when a crash dump appears, after MAX_SECONDS, or when
the user creates the file STOP in the run folder. Never touches the save files.
"""
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III")
EXE = GAME / "binaries" / "ck3.exe"
DOCS = Path(os.environ["USERPROFILE"]) / "Documents" / "Paradox Interactive" / "Crusader Kings III"
LOGS = DOCS / "logs"
CRASHES = DOCS / "crashes"
PROJECT = Path(r"C:\code\ck3-save-migrator")
SHOT = Path(os.environ["USERPROFILE"]) / ".claude" / "skills" / "screenshot" / "shot.ps1"
MAX_SECONDS = 15 * 60
SHOT_EVERY = 20
# a bare "bash" from Python can resolve to WSL's (System32\bash.exe), which cannot run our scripts: name Git Bash
GIT_BASH = next((p for p in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe")
                 if Path(p).exists()), "bash")
TMP_SHOT = Path(os.environ.get("TEMP", str(Path.home()))) / "ck3_launch_last_shot.png"   # overwritten each shot
POLL = 2

# log lines worth timestamping as they appear
WATCH = [
    (re.compile(r"Could not load save game"), "LOAD-FAILED"),
    (re.compile(r"jomini_savegame_load_failed"), "LOAD-FAILED"),
    (re.compile(r"Total startup duration"), "FRONTEND-READY"),
    (re.compile(r"Setting idler '([^']+)'"), "IDLER"),
    (re.compile(r"\[E\]"), "ERROR"),
    (re.compile(r"Loading save|LoadSave|load save|savegame", re.I), "SAVE"),
    (re.compile(r"version", re.I), "VERSION"),
    (re.compile(r"crash|exception|assert", re.I), "CRASH?"),
]


def find_main_window(pid: int) -> int:
    """Top-level visible window owned by pid, or 0."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    result = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(h) and user32.GetWindow(h, 4) == 0:  # GW_OWNER
            result.append(h)
        return True

    user32.EnumWindows(cb, 0)
    return result[0] if result else 0


def send_to_back(hwnd: int) -> None:
    """Z-order the window to the bottom without activating it (user keeps working on top)."""
    import ctypes
    HWND_BOTTOM, SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 1, 0x0001, 0x0002, 0x0010
    ctypes.windll.user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)


def post_console(hwnd: int, command: str, close_real=None) -> None:
    """Type a console command into the game window by POSTED messages (no focus taken): the console key (`),
    the command's characters, Enter, and the console key again to close it. Needs -debug_mode.

    ``close_real`` (a callable taking the key name), when given, closes the console with a REAL key press instead of
    a posted one. A posted close key is dropped while the game is busy (a `run` script, a large save), so the console
    stays open and the real close's Escape only closes the console (djdarcy, 2026-11-21: "you often open the debug
    console and then type the command in the game and then don't close it so when you hit "esc" to bring up the menu
    to the do the exit it gets captured by the debug-console ui"); a real key press is read once the game is free."""
    import ctypes
    import time as _t
    user32 = ctypes.windll.user32
    WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0100, 0x0101, 0x0102
    VK_OEM_3, VK_RETURN = 0xC0, 0x0D

    def key(vk: int, ch: str | None = None) -> None:
        scan = user32.MapVirtualKeyW(vk, 0)
        user32.PostMessageW(hwnd, WM_KEYDOWN, vk, 1 | (scan << 16))
        if ch is not None:
            user32.PostMessageW(hwnd, WM_CHAR, ord(ch), 1 | (scan << 16))
        user32.PostMessageW(hwnd, WM_KEYUP, vk, 1 | (scan << 16) | (0xC0 << 24))
        _t.sleep(0.05)

    key(VK_OEM_3)
    _t.sleep(0.5)
    for ch in command:
        user32.PostMessageW(hwnd, WM_CHAR, ord(ch), 1)
        _t.sleep(0.02)
    key(VK_RETURN, "\r")
    # a save keeps the game busy for seconds, and a key posted meanwhile is dropped: the console then stays open and
    # the next command's open key closes it instead (2026-11-20, soak run 2's 'quit' never ran)
    # (2026-11-21, E10 listing loads: a `run` script walking every character keeps the game busy the same way; its
    # console stayed open twice, so the real close's Escape only closed the console)
    # (2026-11-21: a 285 MB carried save took longer than 6 s and its console stayed open: 20 s for a save)
    _t.sleep(20 if command.startswith("save") else 6 if command.startswith("run ") else 0.5)
    if close_real is not None and close_real("console"):
        return
    key(VK_OEM_3)


KEYS = {"space": 0x20, "plus": 0x6B, "minus": 0x6D, "1": 0x31, "2": 0x32, "3": 0x33, "4": 0x34, "5": 0x35,
        "enter": 0x0D, "escape": 0x1B, "f1": 0x70, "f8": 0x77}   # F1 the character window, F8 culture (2026-11-04)


def post_key(hwnd: int, name: str) -> None:
    """One key press (down, char where printable, up) posted to the game window; no focus taken."""
    import ctypes
    import time as _t
    user32 = ctypes.windll.user32
    vk = KEYS[name]
    scan = user32.MapVirtualKeyW(vk, 0)
    user32.PostMessageW(hwnd, 0x0100, vk, 1 | (scan << 16))
    if name in ("space", "1", "2", "3", "4", "5"):
        user32.PostMessageW(hwnd, 0x0102, ord(" " if name == "space" else name), 1 | (scan << 16))
    user32.PostMessageW(hwnd, 0x0101, vk, 1 | (scan << 16) | (0xC0 << 24))
    _t.sleep(0.3)


def click_client(hwnd: int, fx: float, fy: float, real: bool = False) -> str:
    """Click at a fraction (fx, fy) of the window's client area. By posted messages (no focus taken), or with
    real=True by moving the cursor there and sending a real click (takes focus: only when the machine is ours)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    rc = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rc))
    x, y = int(rc.right * fx), int(rc.bottom * fy)
    if not real:
        lp = (y << 16) | (x & 0xFFFF)
        for msg, wp in ((0x0200, 0), (0x0201, 1), (0x0202, 0)):       # WM_MOUSEMOVE, LBUTTONDOWN, LBUTTONUP
            user32.PostMessageW(hwnd, msg, wp, lp)
            time.sleep(0.1)
        return f"posted click at client ({x},{y}) of {rc.right}x{rc.bottom}"
    pt = wintypes.POINT(x, y)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.5)
    user32.SetCursorPos(pt.x, pt.y)
    time.sleep(0.3)
    user32.mouse_event(0x0002, 0, 0, 0, 0)                           # MOUSEEVENTF_LEFTDOWN
    time.sleep(0.1)
    user32.mouse_event(0x0004, 0, 0, 0, 0)                           # MOUSEEVENTF_LEFTUP
    return f"real click at screen ({pt.x},{pt.y})"


# "Exit to Desktop" in the Exit Game dialog that WM_CLOSE opens, as a fraction of the client area (measured on
# a 3862x2216 window shot, 2026-10-27: the button's centre at 1930,1270 with a 44 px title bar)
EXIT_TO_DESKTOP = (0.4997, 0.5645)


def tail_new(path: Path, pos: dict) -> list[str]:
    if not path.exists():
        return []
    size = path.stat().st_size
    last = pos.get(path, 0)
    if size < last:
        last = 0  # file was rotated/truncated
    if size == last:
        return []
    with path.open("rb") as f:
        f.seek(last)
        data = f.read(size - last)
    pos[path] = size
    return data.decode("utf-8", errors="replace").splitlines()


def main(run_name: str, args: list[str]) -> int:
    # game logs carry names like "Bolesław"; a cp1252 console would kill the watcher mid-run
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # see the game's real pixels: without this, display scaling reports a 3860x2170 client area as 2560x1440 and
    # every click lands short (found 2026-10-27 on the Exit to Desktop click)
    import ctypes
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # PER_MONITOR_AWARE_V2
    # harness options (not passed to the game): --h-console=CMD types CMD into the debug console once, a few
    # seconds after the 'In Game' idler; repeatable, sent in order
    consoles = [a.split("=", 1)[1] for a in args if a.startswith("--h-console=")]
    # --h-exit-console=CMD: at the close, type CMD into the console instead of posting WM_CLOSE (e.g. "quit")
    exit_console = next((a.split("=", 1)[1] for a in args if a.startswith("--h-exit-console=")), None)
    # --h-key=NAME: keys posted once, in order, after the console commands (space, plus, 1-5, ...)
    keys = [a.split("=", 1)[1] for a in args if a.startswith("--h-key=")]
    late_console = next(((int(a.split("=", 1)[1].split(":", 1)[0]), a.split("=", 1)[1].split(":", 1)[1])
                         for a in args if a.startswith("--h-late-console=")), None)
    keys_sent_at = None
    # --h-max=SECONDS: run length cap (default 15 min); --h-guard-autosave: back up the user's autosave*.ck3 first
    # and restore any that changed when the run ends (a long run writes the yearly autosave)
    global MAX_SECONDS, EXE
    MAX_SECONDS = next((int(a.split("=", 1)[1]) for a in args if a.startswith("--h-max=")), MAX_SECONDS)
    # --h-exe=PATH (2026-11-03, #40's old look): run another build's ck3.exe, e.g. the full 1.8.2 kept under
    # private/data/versions/1.8.2/binaries; it shares this Documents folder, so run it under docs_guard.py
    EXE = next((Path(a.split("=", 1)[1]) for a in args if a.startswith("--h-exe=")), EXE)
    guard = "--h-guard-autosave" in args
    # --h-keepalive: after the keys are sent, compare the date area of each shot with the previous one; the date
    # moves several times a second at speed, so an unchanged date means the game paused itself (on a message or
    # an event, as the 2026-10-26 soaks found) and one space is posted to unpause it. Every press is noted, so a
    # run that keeps pressing has hung rather than paused.
    keepalive = "--h-keepalive" in args
    # read here, before the --h- options are stripped from args (2026-11-21: read later, it was never true)
    real_close = "--h-real-close" in args
    pause_before_exit = "--h-pause-before-exit" in args
    # --h-real-keys (2026-11-21, run e10-probe1: posted 'space 5' never reached the game, 2 game days in 4 minutes):
    # the --h-key keys and the late console's pause are sent as real key presses (game_ui.real_key, game verified in
    # front). Takes focus for a moment per key.
    real_keys = "--h-real-keys" in args

    def console_closer(h):
        """With real input on (--h-real-keys or --h-real-close), close the console by a real key press."""
        if not (real_keys or real_close):
            return None
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import game_ui
        return lambda k: game_ui.real_key(h, k, note=note)

    def press(h, k):
        if real_keys:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import game_ui
            return game_ui.real_key(h, k, note=note)
        post_key(h, k)
        return True
    # (2026-11-19, tried and removed: escape on a stall opens the game menu and leaves 1.21's Situation window behind
    # it, run 2026-11-19__14-03-12__s2-rome-played-esc. A Situation needs its own button clicked)
    # --h-mem-capture=GB: when the game's private memory passes GB, run ck3_split_capture.py once (the AI army
    # planner's endless split, 2026-10-27: 130 GB in ten minutes), then stop the run; the machine is protected
    # from a runaway whether or not the capture finds the loop
    mem_cap_gb = next((float(a.split("=", 1)[1]) for a in args if a.startswith("--h-mem-capture=")), None)
    # --h-exit-after=SECONDS: SECONDS after the game is in game (and the keys, if any, are sent), close the window
    # the way Alt+F4 does (a posted WM_CLOSE), so the game runs its own shutdown. Added 2026-10-27 for the crash on
    # exit: every earlier run ended at the time cap or by a kill, so a crash during shutdown was never exercised.
    exit_after = next((int(a.split("=", 1)[1]) for a in args if a.startswith("--h-exit-after=")), None)
    exit_posted_at = None
    exit_clicks = 0
    last_date_sig = None
    stuck_presses = 0        # consecutive keepalive presses that did not move the date
    args = [a for a in args if not a.startswith("--h-")]
    keys_sent = False
    in_game_at = None
    stamp = dt.datetime.now().strftime("%Y-%m-%d__%H-%M-%S")
    run = PROJECT / "private" / "data" / "runs" / f"{stamp}__{run_name}"
    (run / "shots").mkdir(parents=True)
    cmd = [str(EXE), "-gdpr-compliant", *args]
    (run / "cmdline.txt").write_text(" ".join(cmd) + "\n", encoding="utf-8")
    timeline = (run / "timeline.txt").open("a", encoding="utf-8")

    def note(msg: str) -> None:
        line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
        print(line, flush=True)
        timeline.write(line + "\n")
        timeline.flush()

    crashes_before = {p.name for p in CRASHES.iterdir()} if CRASHES.exists() else set()
    saves_dir = DOCS / "save games"
    guarded: dict[str, str] = {}
    # each autosave's content kept once, in the store beside the runs (djdarcy 2026-11-22: "NEW backups when the SHAs
    # don't match"); the run's guard folder holds a MANIFEST.json naming each file and its store copy
    store = PROJECT / "private" / "data" / "autosave-guard-store"
    if guard:
        if str(PROJECT) not in sys.path:
            sys.path.insert(0, str(PROJECT))                     # run with python -I: the package from the project
        from ck3_save_migrator import guard_store
        guarded = guard_store.take(saves_dir, run / "autosave-guard", store)
        note(f"autosave guard: {len(guarded)} file(s) hashed, contents in {store}")
    # a wedged GPU driver makes ck3.exe die at "Failed creating DX11 device" before touching any save
    probe = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("d3d11_probe.py"))],
                           capture_output=True, text=True)
    note("d3d11 probe: " + probe.stdout.strip().replace("\n", " | "))
    if probe.returncode != 0:
        note("abort: hardware DX11 device creation fails system-wide; restart the graphics driver or reboot first")
        timeline.close()
        return 3
    # injected DLLs the game loads from its own folder (ReShade is dxgi.dll): recorded per run for crash triage
    for dll in ("dxgi.dll", "d3d11.dll", "dinput8.dll"):
        p = EXE.parent / dll
        if p.exists():
            st = p.stat()
            note(f"injected dll present: {dll} {st.st_size} bytes, modified "
                 f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime))}")
        else:
            note(f"injected dll absent: {dll}")
    note(f"launch: {' '.join(cmd)}")
    proc = subprocess.Popen(cmd, cwd=str(EXE.parent))
    note(f"pid {proc.pid}")

    # start past whatever a previous run left in the logs; the game truncates them on start,
    # and tail_new resets to 0 when a file shrinks
    pos: dict = {LOGS / n: (LOGS / n).stat().st_size for n in
                 ("debug.log", "error.log", "game.log", "system.log", "setup.log") if (LOGS / n).exists()}
    t0 = time.time()
    last_shot = 0.0
    shot_n = 0
    error_lines = 0
    rc = None
    stop_reason = "timeout"
    hwnd = 0
    pushed_back_until = t0 + 90   # the game raises its window more than once while loading
    try:
        while True:
            elapsed = time.time() - t0
            rc = proc.poll()
            if rc is not None:
                stop_reason = f"process exited rc={rc}"
                break
            # keep the game window behind the user's work (windowed mode is set in pdx_settings.txt)
            if not hwnd or time.time() < pushed_back_until:
                found = find_main_window(proc.pid)
                if found and found != hwnd:
                    hwnd = found
                    note(f"window hwnd=0x{hwnd:x}")
                if hwnd:
                    send_to_back(hwnd)
            if (run / "STOP").exists():
                stop_reason = "STOP file"
                if "kill" in (run / "STOP").read_text(errors="ignore").lower():
                    proc.terminate()   # STOP containing "kill" also closes the game
                    stop_reason = "STOP file (killed game)"
                break
            if elapsed > MAX_SECONDS:
                break
            for name in ("debug.log", "error.log", "game.log", "system.log", "setup.log"):
                for line in tail_new(LOGS / name, pos):
                    tags = [tag for rx, tag in WATCH if rx.search(line)]
                    if name == "error.log":
                        error_lines += 1
                        if error_lines <= 60:
                            note(f"error.log: {line[:300]}")
                    elif tags and tags != ["VERSION"]:
                        note(f"{name} {'/'.join(dict.fromkeys(tags))}: {line[:300]}")
                        if "Setting idler 'In Game'" in line and in_game_at is None:
                            in_game_at = time.time()
            if consoles and in_game_at and hwnd and time.time() - in_game_at > 8:
                cmd_txt = consoles.pop(0)
                note(f"console (posted, no focus): {cmd_txt}")
                post_console(hwnd, cmd_txt, close_real=console_closer(hwnd))
                in_game_at = time.time()          # the next command waits another 8 s
            elif keys and not consoles and not keys_sent and in_game_at and hwnd and time.time() - in_game_at > 8:
                sent = [k for k in keys if press(hwnd, k)]
                note(f"keys ({'real' if real_keys else 'posted, no focus'}): {' '.join(sent)}"
                     + (f"; NOT sent: {' '.join(k for k in keys if k not in sent)}" if len(sent) < len(keys) else ""))
                keys_sent = True
                keys_sent_at = time.time()
            # --h-late-console=SECONDS:CMD (2026-11-19, S0 markets): SECONDS after the keys, post one space (pause;
            # a console save while the game runs crashed twice, #42) and type CMD -- e.g. play a month, then save
            if late_console and keys_sent and keys_sent_at and time.time() - keys_sent_at > late_console[0]:
                if not press(hwnd, "space"):
                    note("late console: the pause was NOT sent; typing the command anyway")
                time.sleep(3)
                post_console(hwnd, late_console[1], close_real=console_closer(hwnd))
                note(f"late console: space, then '{late_console[1]}' typed {late_console[0]}s after the keys")
                late_console = None
            ready = in_game_at and hwnd and not consoles and (keys_sent or not keys)
            if exit_after is not None and exit_posted_at is None and ready and time.time() - in_game_at > exit_after:
                import ctypes
                exit_posted_at = time.time()
                exit_clicks = 0
                if real_close:
                    # 2026-11-21 (djdarcy: "fix why you can't close the game through clicks"): every earlier step here
                    # was posted (no focus) and CK3 reads real input; game_ui.real_close lifts the foreground lock,
                    # sends Escape by scan code, and clicks Exit Game, Exit to Desktop with real input, each only with
                    # the game verified in front (closed the S4 poc's game in 5 s). Takes focus for a few seconds.
                    sys.path.insert(0, str(Path(__file__).resolve().parent))
                    import game_ui
                    ok = game_ui.real_close(hwnd, note=note)
                    note(f"exit: real close {'sent' if ok else 'stopped'} {exit_after}s after in game")
                    exit_clicks = 5 if ok else 0
                elif exit_console:
                    # 2026-11-03 (djdarcy: close properly, no autosave, no kill): a console command the game runs
                    # itself, typed by posted keys as --h-console does; the ladder below still follows if it fails
                    if pause_before_exit:
                        # 2026-11-09 (S0(b)): a console save while the game runs crashed twice (#42's race); in
                        # observe mode nothing pauses the game by itself, so one space pauses it before the save
                        post_key(hwnd, "space")
                        note("exit: space posted to pause before the exit console")
                        time.sleep(3)
                    post_console(hwnd, exit_console)
                    note(f"exit: console '{exit_console}' typed {exit_after}s after in game")
                    # 2026-11-20 (soak run 2): 'quit' never reached the console (debug.log shows observe and save,
                    # no quit), most likely because the console was left open by the late save and the open key
                    # closed it. Check the game's own log; if the command is not there, type it once more.
                    dbg = LOGS / "debug.log"
                    want = f"Running console command: {exit_console}"
                    seen = False
                    for _ in range(8):
                        time.sleep(1)
                        if dbg.exists() and want in dbg.read_text(encoding="utf-8", errors="ignore")[-200000:]:
                            seen = True
                            break
                    if not seen and proc.poll() is None:
                        post_console(hwnd, exit_console)
                        note(f"exit: '{exit_console}' not in debug.log after 8 s; typed again")
                else:
                    ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)      # WM_CLOSE: opens "Exit Game"
                    note(f"exit: WM_CLOSE posted {exit_after}s after in game (opens the Exit Game dialog)")
            # the close ladder (2026-11-03, the #40 goal): the game drops a WM_CLOSE while it is busy, and has ignored
            # posted clicks on its dialog, so: click, WM_CLOSE again, click, a real click only when the game window
            # is the foreground window (never a click into someone else's window), and at 60 s taskkill by PID
            # (djdarcy 2026-11-03 18:16: "Sure in the future you're permitted.")
            if exit_posted_at is not None and proc.poll() is None:
                import ctypes
                waited = time.time() - exit_posted_at
                if exit_clicks == 0 and waited > 4:
                    note("exit: " + click_client(hwnd, *EXIT_TO_DESKTOP) + " (Exit to Desktop)")
                    exit_clicks = 1
                elif exit_clicks == 1 and waited > 8:
                    ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
                    note("exit: still running; WM_CLOSE posted again (the first is dropped while the game is busy)")
                    exit_clicks = 2
                elif exit_clicks == 2 and waited > 12:
                    note("exit: " + click_client(hwnd, *EXIT_TO_DESKTOP) + " (Exit to Desktop, after the 2nd WM_CLOSE)")
                    exit_clicks = 3
                elif exit_clicks == 3 and waited > 30:
                    ctypes.windll.user32.SetForegroundWindow(hwnd)
                    time.sleep(0.5)
                    if ctypes.windll.user32.GetForegroundWindow() == hwnd:
                        note("exit: still running; " + click_client(hwnd, *EXIT_TO_DESKTOP, real=True)
                             + " (Exit to Desktop, game window in front)")
                    else:
                        note("exit: still running; the game window is not in front, so no real click")
                    exit_clicks = 4
                elif exit_clicks == 4 and waited > 60:
                    # 2026-11-19: djdarcy rejected a forced kill after a failed close ("I closed it for you"); the
                    # 2026-11-03 permission is withdrawn, so the run asks him instead of killing
                    note(f"exit: normal close failed for 60 s; NOT killed -- ask djdarcy to close ck3.exe "
                         f"(pid {proc.pid})")
                    exit_clicks = 5
            if exit_posted_at is not None and time.time() - exit_posted_at > 120:
                stop_reason = "exit posted but the game was still running 120 s later"
                break
            if mem_cap_gb is not None and proc.poll() is None:
                import psutil
                try:
                    gb = psutil.Process(proc.pid).memory_info().private / 2**30
                except psutil.Error:
                    gb = 0.0
                if gb > mem_cap_gb:
                    note(f"memory: {gb:.1f} GB private passed {mem_cap_gb:g} GB; split capture")
                    cap = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("ck3_split_capture.py")),
                                          str(run / "split_capture")], capture_output=True, text=True, timeout=900)
                    note("split capture: " + (cap.stdout + cap.stderr).strip().replace("\n", " | ")[:1500])
                    stop_reason = "memory runaway"
                    break
            if CRASHES.exists():
                new = {p.name for p in CRASHES.iterdir()} - crashes_before
                if new:
                    note(f"CRASH folder appeared: {sorted(new)}")
                    stop_reason = "crash dump"
                    time.sleep(10)
                    break
            # the game window only, never the screen: until the window exists there is no shot. (The old
            # fallback to -Screen captured the whole desktop as each run's first image; 2026-10-25.)
            if hwnd and time.time() - last_shot >= SHOT_EVERY:
                shot_n += 1
                # shot.ps1 writes PNG; it goes to one temp file overwritten every shot, and the run keeps a WebP
                # (quality 90: about 7% of the PNG's size, 2026-10-27, djdarcy: the PNGs were eating the disk)
                tmp_png = TMP_SHOT
                out = run / "shots" / f"{shot_n:03d}__{int(elapsed):04d}s.webp"
                try:
                    target = ["-Hwnd", f"0x{hwnd:x}"]
                    if tmp_png.exists():
                        tmp_png.unlink()                 # our own scratch file from the previous shot
                    r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                        "-File", str(SHOT), *target, "-Out", str(tmp_png)],
                                       capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
                    if not tmp_png.exists():
                        note(f"shot failed: {(r.stdout + r.stderr).strip()[:300]}")
                    else:
                        from PIL import Image, ImageChops, ImageStat
                        im = Image.open(tmp_png).convert("RGB")
                        im.save(out, "WEBP", quality=90, method=4)
                        if keepalive and keys_sent:
                            # the date text only (not the speed icon or the animated bar beside it), compared with
                            # a tolerance: exact bytes never matched because of small animations
                            w, h = im.size
                            date = im.crop((int(w * 0.65), int(h * 0.94), int(w * 0.83), int(h * 0.985))).convert("L")
                            if last_date_sig is not None and last_date_sig.size == date.size and \
                                    ImageStat.Stat(ImageChops.difference(date, last_date_sig)).mean[0] < 2.0:
                                stuck_presses += 1
                                if stuck_presses == 1:
                                    # first stop: maybe a self-pause; one space only (each press toggles pause, so
                                    # pressing on every shot could pause a game that was running)
                                    post_key(hwnd, "space")
                                    note("keepalive: the date did not move since the last shot; space posted once")
                                elif stuck_presses == 3:
                                    # still stuck two shots after the press: a frozen simulation; record it
                                    cap = subprocess.run([GIT_BASH, str(Path(__file__).with_name("ck3_freeze_capture.sh")),
                                                          str(run / f"freeze_{shot_n:03d}")],
                                                         capture_output=True, text=True, timeout=180)
                                    note("freeze capture: " + cap.stdout.strip().replace("\n", " | ")[:400])
                            else:
                                stuck_presses = 0
                            last_date_sig = date
                except subprocess.TimeoutExpired:
                    note("shot failed: shot.ps1 timed out after 30s")
                last_shot = time.time()
            time.sleep(POLL)
    finally:
        if exit_posted_at is not None and (stop_reason.startswith("process exited") or stop_reason == "crash dump"):
            # the crash reporter writes its folder as the process dies; give it time, then say which way it went
            for _ in range(15):
                new = ({p.name for p in CRASHES.iterdir()} - crashes_before) if CRASHES.exists() else set()
                if new:
                    break
                time.sleep(2)
            note(f"exit result: {'CRASH ON EXIT ' + str(sorted(new)) if new else 'clean exit (no crash folder within 30 s)'}"
                 f", rc={rc}, {int(time.time() - exit_posted_at)}s after WM_CLOSE")
        note(f"stop: {stop_reason} after {int(time.time() - t0)}s; error.log lines seen: {error_lines}")
        # the exit check (2026-11-03): say plainly whether the game is still running; never killed here
        note(f"process after run: {'STILL RUNNING (pid %d)' % proc.pid if proc.poll() is None else 'exited'}")
        if LOGS.exists():
            shutil.copytree(LOGS, run / "logs", dirs_exist_ok=True)
        if CRASHES.exists():
            for p in CRASHES.iterdir():
                if p.name not in crashes_before:
                    shutil.copytree(p, run / "crashes" / p.name, dirs_exist_ok=True)
        if guard and proc.poll() is None:
            # The game must be gone before its files are put back, but the harness never kills it (djdarcy's rule;
            # 2026-11-20: this line used to call proc.terminate(), and killed two soak runs whose close had failed).
            # Wait for a normal close, or for djdarcy to close it; if it is still running, leave the files alone.
            note(f"autosave guard: the game is still running (pid {proc.pid}); waiting up to 10 min for it to close")
            for _ in range(300):
                if proc.poll() is not None:
                    break
                time.sleep(2)
            if proc.poll() is None:
                note(f"autosave guard: NOT RESTORED -- the game is still running; ask djdarcy to close ck3.exe "
                     f"(pid {proc.pid}), then restore autosave*.ck3 with tests/one-offs/thinking/"
                     f"e10_restore_autosaves.py {run} \"{saves_dir}\" (it reads the guard's manifest and the store)")
                guard = False
        if guard:
            import hashlib
            time.sleep(3)
            for f in saves_dir.glob("autosave*.ck3"):
                h = hashlib.sha256(f.read_bytes()).hexdigest()
                if f.name not in guarded:
                    shutil.move(str(f), str(run / f.name))              # new: the soak's own save, kept as evidence
                    note(f"autosave guard: new {f.name} moved to the run folder")
                elif h != guarded[f.name]:
                    shutil.copy2(f, run / f"soak__{f.name}")            # keep the game's version too
                    guard_store.restore(guard_store.stored(store, guarded[f.name]), guarded[f.name], f)   # the user's
                    note(f"autosave guard: {f.name} changed; the game's copy kept as soak__{f.name}, the user's restored")
            # a guarded file the game renamed away (it rotates autosave -> _1 -> _2) is gone, not changed: put the
            # user's back too (2026-11-04: a batch of runs lost autosave.ck3 and autosave_2.ck3 this way)
            for name in guarded:
                if not (saves_dir / name).exists():
                    guard_store.restore(guard_store.stored(store, guarded[name]), guarded[name], saves_dir / name)
                    note(f"autosave guard: {name} had vanished; the user's restored")
            for name, h in guarded.items():
                cur = saves_dir / name
                ok = cur.exists() and hashlib.sha256(cur.read_bytes()).hexdigest() == h
                note(f"autosave guard: {name} {'verified' if ok else 'NOT VERIFIED -- restore from ' + str(guard_store.stored(store, h))}")
        timeline.close()
        print(f"run folder: {run}")
    return 0 if rc in (None, 0) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
