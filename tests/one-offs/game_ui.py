"""Drive the running CK3 window with REAL input, one step at a time, for a normal close (djdarcy 2026-11-21: "It would
be really nice if we could fix why you can't close the game through clicks when you can click through so much more of
the interface with our other tools").

Why the launcher's close failed: every step it takes is a POSTED message (no focus), and CK3 reads real input; its one
real-click step needs the window in front, but Windows refuses SetForegroundWindow from a background process (the
foreground lock), and the launcher sends the window to the back at start, so that step never fired ("the game window
is not in front, so no real click", every run). Here the lock is lifted the usual way, a synthetic Alt press before
SetForegroundWindow, and a key or click is sent only after GetForegroundWindow confirms the game is in front, so input
can never land in another window.

Usage (python -I tests/one-offs/game_ui.py <step> ...), each step separate so a person or session can look between:
  front              bring the ck3.exe window to the front; prints whether it is
  key <name>         a real key press (esc, enter, space), only if the game is in front
  click <fx> <fy>    a real left click at a fraction of the client area, only if the game is in front
  shot <out.png>     a screenshot of the game window (the screenshot skill's shot.ps1)
  console            whether the debug console is open (brings the game in front to look; sends nothing)
  close-console      close the debug console with real keys, checked after each (at most 3)
Never kills, never closes the window by force. Writes only the screenshot path given.
"""
# ck3update-tools: acts-on-game   (`ck3update tools run` asks for --acts-on-game; this line changes nothing else)
import ctypes
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.windll.user32
SHOT = Path.home() / ".claude" / "skills" / "screenshot" / "shot.ps1"
# "console" is the debug console's toggle key (` on a US layout, VK_OEM_3)
VK = {"esc": 0x1B, "enter": 0x0D, "space": 0x20, "alt": 0x12, "console": 0xC0,
      **{str(d): 0x30 + d for d in range(10)}}


def game_hwnd() -> int:
    pids = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ck3.exe", "/FO", "CSV", "/NH"],
                          capture_output=True, text=True).stdout
    want = {int(line.split('","')[1]) for line in pids.splitlines() if line.startswith('"ck3.exe"')}
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in want and user32.IsWindowVisible(h) and user32.GetWindowTextLengthW(h) > 0:
            found.append(h)
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        sys.exit("no visible ck3.exe window")
    return found[0]


def front(h: int, tries: int = 4) -> bool:
    """Bring the game in front, verified; True only when GetForegroundWindow is the game.

    djdarcy works in other apps while a run goes (2026-11-21: "You need to bring the game to the front when you want
    to do click actions as other apps may be open since I'm doing work too"). A single Alt + SetForegroundWindow can
    lose to the app in front (18:31: "game not in front; not sent"), so later tries also attach this thread to the
    foreground window's input thread and use BringWindowToTop, the usual way past Windows' foreground lock. Every key
    and click is still sent only after this returns True, so input never lands in another window."""
    kernel32 = ctypes.windll.kernel32
    for i in range(tries):
        user32.keybd_event(VK["alt"], 0, 0, 0)      # an Alt press lifts the foreground lock for this process
        user32.keybd_event(VK["alt"], 0, 2, 0)
        user32.ShowWindow(h, 9)                      # SW_RESTORE
        if i == 0:
            user32.SetForegroundWindow(h)
        else:
            fg = user32.GetForegroundWindow()
            fg_thread = user32.GetWindowThreadProcessId(fg, None)
            me = kernel32.GetCurrentThreadId()
            attached = fg_thread and fg_thread != me and user32.AttachThreadInput(me, fg_thread, True)
            try:
                user32.BringWindowToTop(h)
                user32.SetForegroundWindow(h)
            finally:
                if attached:
                    user32.AttachThreadInput(me, fg_thread, False)
        time.sleep(0.6)
        if user32.GetForegroundWindow() == h:
            return True
    return False


# the in-game menu's "Exit Game" and the Exit Game dialog's "Exit to Desktop", as fractions of the client area
# (measured 2026-11-21 on a 3862x2216 window, 1.21.0; the dialog's "Save the game as autosave_exit" box left unticked)
EXIT_GAME = (0.195, 0.653)
EXIT_TO_DESKTOP = (0.4997, 0.5626)


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _mouse(flags: int, dx: int = 0, dy: int = 0) -> bool:
    i = _INPUT(type=0)                                             # INPUT_MOUSE
    i.mi = _MOUSEINPUT(dx, dy, 0, flags, 0, 0)
    return user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(_INPUT)) == 1


def real_click(h: int, fx: float, fy: float) -> str:
    """One real left click at a fraction of the client area, only with the game verified in front. Returns "" when
    sent, else why not.

    2026-11-24 (E1 returned): a cursor jump (SetCursorPos) then a bare button down/up lit the button but the game
    ignored the press, three times on the pause menu's Exit Game. What the game took, the same minute: park the cursor
    3 px short, a real 3 px move, then the button held 150 ms. It reads mouse input as it arrives, so the move gives it
    the cursor and the hold gives it a press it does not drop."""
    rc = wintypes.RECT()
    user32.GetClientRect(h, ctypes.byref(rc))
    pt = wintypes.POINT(int(rc.right * fx), int(rc.bottom * fy))
    user32.ClientToScreen(h, ctypes.byref(pt))
    user32.SetCursorPos(pt.x - 3, pt.y)
    time.sleep(0.2)
    if user32.GetForegroundWindow() != h:
        return "lost the front before the click"
    if not _mouse(0x0001, 3, 0):                                   # MOUSEEVENTF_MOVE, relative
        return "the move was refused (SendInput)"
    time.sleep(0.2)
    if not _mouse(0x0002):                                         # MOUSEEVENTF_LEFTDOWN
        return "the press was refused (SendInput)"
    time.sleep(0.15)
    _mouse(0x0004)                                                 # MOUSEEVENTF_LEFTUP: always release
    return ""


def real_key(h: int, name: str, note=print) -> bool:
    """One real key press by scan code (space, 1-5, esc, enter), only with the game verified in front. Posted keys
    reach CK3 only sometimes (2026-11-21, run e10-probe1: 'space 5' posted, and the game stayed paused, 2 game days in
    4 minutes); a real key is what the game reads."""
    if not front(h):
        note(f"real key: game not in front before {name}; not sent")
        return False
    scan = user32.MapVirtualKeyW(VK[name], 0)
    user32.keybd_event(VK[name], scan, 0x0008, 0)
    time.sleep(0.08)
    user32.keybd_event(VK[name], scan, 0x000A, 0)
    time.sleep(0.4)
    return True


# The debug console's empty history area, as fractions of the client area: below its help and history lines, above
# its debug panel and any map tooltip. Measured 2026-11-29 on the two proof runs of 2026-11-28 (3862-wide window,
# 1.21): open, the area is one flat grey (mean 41.0, spread 0.0, 8 of 8 shots); closed, it is the map (mean about 100,
# spread 13 to 15, 8 of 8); loading screens 130 / 52 (E57's log, the tools worker).
CONSOLE_AREA = (0.03, 0.30, 0.19, 0.50)


def console_state(img) -> str:
    """"open" or "closed" for a picture of the game's client area (a PIL image), by CONSOLE_AREA's flat grey."""
    from PIL import ImageStat
    w, hgt = img.size
    box = (int(CONSOLE_AREA[0] * w), int(CONSOLE_AREA[1] * hgt), int(CONSOLE_AREA[2] * w), int(CONSOLE_AREA[3] * hgt))
    st = ImageStat.Stat(img.convert("L").crop(box))
    return "open" if st.stddev[0] < 2 and 30 < st.mean[0] < 55 else "closed"


def grab(h: int):
    """The game's client area as it is on screen now (the game must be in front to be seen), or None."""
    from PIL import ImageGrab
    rc = wintypes.RECT()
    user32.GetClientRect(h, ctypes.byref(rc))
    tl, br = wintypes.POINT(0, 0), wintypes.POINT(rc.right, rc.bottom)
    user32.ClientToScreen(h, ctypes.byref(tl))
    user32.ClientToScreen(h, ctypes.byref(br))
    if br.x <= tl.x or br.y <= tl.y:
        return None
    try:
        return ImageGrab.grab(bbox=(tl.x, tl.y, br.x, br.y), all_screens=True)
    except OSError:
        return None


def console_open(h: int, look=None) -> bool | None:
    """Whether the debug console is open: True, False, or None when the game cannot be brought in front or seen."""
    if not front(h):
        return None
    img = (look or grab)(h)
    return None if img is None else console_state(img) == "open"


def park_cursor(h: int) -> None:
    """The cursor to mid-window, a third down: away from screen edges (the map scrolls) and from the console, whose
    lower half a map tooltip can cover (the 2026-11-28 1.20 proof run: the console key went unread with one there)."""
    rc = wintypes.RECT()
    user32.GetClientRect(h, ctypes.byref(rc))
    pt = wintypes.POINT(rc.right // 2, rc.bottom // 3)
    user32.ClientToScreen(h, ctypes.byref(pt))
    user32.SetCursorPos(pt.x, pt.y)


def close_console(h: int, note=print, tries: int = 3, look=None, wait: float = 1.0) -> bool:
    """Close the debug console with real key presses, checking after each that it closed. True only when it is seen
    closed; False when it is still open after ``tries`` presses, or its state cannot be seen (then nothing more is
    sent: a toggle key on a console already closed would open it).

    2026-11-28 (E57): one real console key with no check left the console open; the real close's Escape then opened
    the menu behind it, and the Exit Game click landed on the console's debug panel (a button that runs
    change_barter_goods 1000)."""
    for i in range(tries + 1):
        state = console_open(h, look)
        if state is None:
            note("console: game not in front or not seen; its state is unknown, nothing sent")
            return False
        if not state:
            if i:
                note(f"console: closed by a real key ({i} press{'es' if i > 1 else ''})")
            return True
        if i == tries:
            break
        park_cursor(h)
        time.sleep(0.2)
        if not real_key(h, "console", note=note):
            return False
        time.sleep(wait)
    note(f"console: STILL OPEN after {tries} real key presses")
    return False


def real_close(h: int, note=print, gap: float = 2.0, look=None) -> bool:
    """Close the game normally with real input: Escape (by scan code) opens the menu, then Exit Game, then Exit to
    Desktop, ``gap`` seconds apart (djdarcy 2026-11-24: "about 2 to 3 seconds between each mousemove+click and it should
    take no more than 5 to 6 seconds"). Each step only with the game verified in front, so focus is taken for those
    few seconds and input never lands in another window. True if every step was sent; it never kills."""
    def step(kind, *a):
        if not front(h):
            note(f"real close: game not in front before {kind}; stopped")
            return False
        if kind == "esc":
            scan = user32.MapVirtualKeyW(VK["esc"], 0)
            user32.keybd_event(VK["esc"], scan, 0x0008, 0)
            time.sleep(0.08)
            user32.keybd_event(VK["esc"], scan, 0x000A, 0)
        else:
            why = real_click(h, *a)
            if why:
                note(f"real close: {why} ({kind}); stopped")
                return False
        note(f"real close: {kind} sent")
        time.sleep(gap)
        return True

    # the console first: with it open, Escape opens the menu behind it and the clicks land on the console's debug
    # panel, acting on the game (E57, 2026-11-28: Exit Game's point is the panel's change_barter_goods button). So the
    # close goes on only with the console seen closed; otherwise not one key or click is sent.
    if not close_console(h, note=note, look=look):
        note("real close: the console is open or cannot be seen; stopped before any key or click")
        return False
    # park the cursor mid-window first: at a screen edge the map scrolls and tooltips catch the first key
    park_cursor(h)
    return step("esc") and step("Exit Game", *EXIT_GAME) and step("Exit to Desktop", *EXIT_TO_DESKTOP)


def main(step, *args):
    h = game_hwnd()
    if step == "front":
        print("in front" if front(h) else "NOT in front")
    elif step == "key":
        if not front(h):
            sys.exit("NOT in front: no key sent")
        vk = VK[args[0]]
        # a game reading raw input looks at the scan code; keybd_event with scan 0 is ignored (2026-11-21: two
        # Escapes sent that way opened nothing). Send the key's scan code, flagged as such.
        scan = user32.MapVirtualKeyW(vk, 0)
        user32.keybd_event(vk, scan, 0x0008, 0)                     # KEYEVENTF_SCANCODE
        time.sleep(0.08)
        user32.keybd_event(vk, scan, 0x0008 | 0x0002, 0)            # ... | KEYEVENTF_KEYUP
        print(f"key {args[0]} (scan {scan}) sent (game in front)")
    elif step == "click":
        if not front(h):
            sys.exit("NOT in front: no click sent")
        why = real_click(h, float(args[0]), float(args[1]))
        print(f"click at ({args[0]}, {args[1]}) of the client area: {why or 'sent'}")
    elif step == "close":
        print("all steps sent" if real_close(h) else "stopped (see above)")
    elif step == "console":
        state = console_open(h)
        print({True: "console OPEN", False: "console closed", None: "not in front or not seen"}[state])
    elif step == "close-console":
        print("console closed" if close_console(h) else "console NOT closed (see above)")
    elif step == "shot":
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SHOT),
                            "-Hwnd", hex(h), "-Out", args[0]], capture_output=True, text=True)
        print(r.stdout.strip()[-200:] or r.stderr.strip()[-300:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(*sys.argv[1:])
