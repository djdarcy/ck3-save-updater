"""The game-run tooling's real click (ck3_save_migrator/soak.py: click_client, its one home; the launch harness and
close_game.py import it from there).

djdarcy, 2026-11-23: a real click on the game's Exit dialog landed in his own window after he alt-tabbed; "our clicks
need to always verify the ck3 window is foregrounded and THEN send the message as atomically as possible". These run
with a stub user32, so no click can reach a real window whatever the code does (global rule 1b): a click is "sent"
only into the stub's record.
"""
import sys
from pathlib import Path

from ck3_save_migrator import soak as L


def test_the_launch_harness_uses_the_one_click_client():
    """djdarcy, 2026-11-24: "I see we keep reusing the class User32 is there a reason that we keep recreating it?"
    The harness kept a copy of these helpers, held equal by a test, so every fix was made twice; it imports them."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "one-offs"))
    import launch_load_test as H
    for name in ("click_client", "find_main_window", "send_to_back", "post_key", "tail_new", "KEYS", "WATCH",
                 "EXIT_TO_DESKTOP"):
        assert getattr(H, name) is getattr(L, name), name

GAME, OTHER = 0x1000, 0x2000


class User32:
    """Records SendInput; answers the focus and hit-test questions from the scenario."""

    def __init__(self, front=GAME, front_after_move=None, under_root=GAME):
        self.front, self.front_after_move, self.under_root = front, front_after_move, under_root
        self.moved = False
        self.sent = []

    def GetClientRect(self, hwnd, rc):
        rc._obj.right, rc._obj.bottom = 1000, 800

    def ClientToScreen(self, hwnd, pt):
        pass

    def SetForegroundWindow(self, hwnd):
        pass

    def GetForegroundWindow(self):
        return self.front_after_move if self.moved and self.front_after_move is not None else self.front

    def SetCursorPos(self, x, y):
        self.moved = True

    def WindowFromPoint(self, pt):
        return 0x3000

    def GetAncestor(self, hwnd, flag):
        return self.under_root

    def SendInput(self, n, arr, size):
        self.sent.append(n)
        return n


def test_a_real_click_is_sent_only_while_the_game_window_is_in_front_and_under_the_cursor():
    ok = User32()
    assert "real click" in L.click_client(GAME, 0.5, 0.55, real=True, user32=ok) and ok.sent == [2]
    for stub in (User32(front=OTHER),                               # someone else has the focus
                 User32(front_after_move=OTHER),                    # focus stolen between the checks
                 User32(under_root=OTHER)):                         # another window covers the spot
        reply = L.click_client(GAME, 0.5, 0.55, real=True, user32=stub)
        assert reply.startswith("refused") and stub.sent == [], reply
    busy = User32(front=OTHER)                                      # with his window in front, his cursor stays put
    L.click_client(GAME, 0.5, 0.55, real=True, user32=busy)
    assert not busy.moved


# --------------------------------------------------------------------------- a run that needs real input, locked desktop
class Stopped(Exception):
    """The harness reached a step past the guard."""


def harness(monkeypatch, tmp_path, locked: bool):
    """The launch harness with every process start replaced: `tasklist` answers from the scenario, anything else
    (the DX11 probe, the game itself) raises, and the runs folder is the test's own. No run of this can start the
    game or write in the project, whatever the guard does (global rule 1b)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "one-offs"))
    import launch_load_test as H

    class Done:
        returncode = 0
        stdout = '"LogonUI.exe","1234","Console","1","40,000 K"\n' if locked else "INFO: No tasks are running.\n"

    def run(cmd, *a, **kw):
        if cmd[:1] == ["tasklist"]:
            return Done()
        raise Stopped(f"past the guard: {cmd[:2]}")

    def popen(*a, **kw):
        raise Stopped("the game was about to start")
    monkeypatch.setattr(H.subprocess, "run", run)
    monkeypatch.setattr(H.subprocess, "Popen", popen)
    monkeypatch.setattr(H, "PROJECT", tmp_path)
    return H


def test_a_run_needing_a_real_close_refuses_on_a_locked_desktop(monkeypatch, tmp_path, capsys):
    H = harness(monkeypatch, tmp_path, locked=True)
    assert H.main("locked", ["--h-real-close", "-debug_mode"]) == 5
    assert "the desktop is locked" in capsys.readouterr().out
    assert not (tmp_path / "private").exists()                      # nothing written: refused before the run folder
    assert H.main("locked", ["--h-real-keys"]) == 5


def test_unlocked_or_without_real_input_the_run_goes_on(monkeypatch, tmp_path):
    import pytest
    H = harness(monkeypatch, tmp_path, locked=False)
    with pytest.raises(Stopped, match="past the guard"):            # the next step, the DX11 probe, was reached
        H.main("unlocked", ["--h-real-close"])
    H = harness(monkeypatch, tmp_path, locked=True)
    with pytest.raises(Stopped, match="past the guard"):            # no real input asked: the lock does not matter
        H.main("posted-only", ["-debug_mode"])
