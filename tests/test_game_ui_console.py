"""game_ui: the debug console is closed with checked real keys, and the real close sends nothing while it is open.

2026-11-28 (E57): one unchecked real console key left the console open in the 1.20 proof load; the real close's Escape
opened the menu behind it and the Exit Game click landed on the console's debug panel (a button that runs
change_barter_goods 1000). These run with user32 replaced by a stub that raises on any key or click (global rule 1b):
no test here can press a key or click in a real window, whatever the code does. The console's state comes from
pictures the tests make.

The known answer on real shots (tests/one-offs/thinking/console_open_probe.py, 2026-11-29): open 8 of 8, closed 8 of
8 on the two proof runs of 2026-11-28.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import pytest

# Pillow is not a dependency of the project: it is on the machine that drives the game, and not in CI. Without it this
# whole module is skipped, so the rest of the suite still collects (djdarcy, 2026-12-04: "Probably makes sense to skip
# it since the CICD isn't going to be able to test the game ui console"; E66).
pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent / "one-offs"))
import game_ui as G  # noqa: E402

W, H = 400, 240


def picture(open_: bool) -> Image.Image:
    img = Image.new("RGB", (W, H), (60, 140, 70))
    rnd = random.Random(7)
    for _ in range(4000):                                         # a varied map
        img.putpixel((rnd.randrange(W), rnd.randrange(H)), (rnd.randrange(256),) * 3)
    if open_:
        img.paste((41, 41, 41), (int(0.01 * W), int(0.13 * H), int(0.21 * W), int(0.57 * H)))
    return img


class NoInput:
    """user32 for these tests: answers geometry, refuses every key and click by raising."""

    def GetClientRect(self, h, rc):
        rc._obj.right, rc._obj.bottom = W, H

    def ClientToScreen(self, h, pt):
        pass

    def SetCursorPos(self, x, y):
        self.parked = (x, y)

    def GetForegroundWindow(self):
        return 1

    def __getattr__(self, name):
        raise AssertionError(f"user32.{name} called: input would have been sent")


@pytest.fixture
def game(monkeypatch):
    """A game in front whose console is open until ``closes_after`` real console keys (None: never)."""
    state = {"open": True, "presses": 0, "closes_after": 1, "notes": []}

    def real_key(h, name, note=print):
        assert name == "console"
        state["presses"] += 1
        if state["closes_after"] is not None and state["presses"] >= state["closes_after"]:
            state["open"] = False
        return True

    monkeypatch.setattr(G, "user32", NoInput())
    monkeypatch.setattr(G, "front", lambda h, tries=4: True)
    monkeypatch.setattr(G, "real_key", real_key)
    monkeypatch.setattr(G.time, "sleep", lambda s: None)
    state["look"] = lambda h: picture(state["open"])
    state["note"] = state["notes"].append
    return state


def test_the_console_state_is_read_from_its_flat_grey_area():
    assert G.console_state(picture(True)) == "open"
    assert G.console_state(picture(False)) == "closed"
    assert G.console_state(Image.new("RGB", (W, H), (130, 130, 130))) == "closed"     # flat, but not the grey


def test_closing_is_checked_and_retried_with_the_cursor_parked(game):
    game["closes_after"] = 2
    assert G.close_console(1, note=game["note"], look=game["look"]) is True
    assert game["presses"] == 2 and game["notes"] == ["console: closed by a real key (2 presses)"]
    assert G.user32.parked == (W // 2, H // 3)


def test_a_closed_console_gets_no_key_and_a_stuck_one_is_reported(game):
    game["open"] = False
    assert G.close_console(1, note=game["note"], look=game["look"]) is True and game["presses"] == 0
    game["open"], game["closes_after"] = True, None
    assert G.close_console(1, note=game["note"], look=game["look"]) is False
    assert game["presses"] == 3 and game["notes"][-1] == "console: STILL OPEN after 3 real key presses"


def test_an_unseen_console_gets_no_key(game, monkeypatch):
    assert G.close_console(1, note=game["note"], look=lambda h: None) is False and game["presses"] == 0
    monkeypatch.setattr(G, "front", lambda h, tries=4: False)
    assert G.close_console(1, note=game["note"], look=game["look"]) is False and game["presses"] == 0


def test_the_real_close_sends_nothing_while_the_console_stays_open(game):
    """The E57 guard: NoInput raises on keybd_event and SendInput, so reaching Escape or a click fails the test."""
    game["closes_after"] = None
    assert G.real_close(1, note=game["note"], look=game["look"]) is False
    assert game["notes"][-1] == "real close: the console is open or cannot be seen; stopped before any key or click"


def test_the_real_close_goes_on_once_the_console_is_closed(game, monkeypatch):
    sent = []
    monkeypatch.setattr(G, "real_click", lambda h, fx, fy: sent.append((fx, fy)) or "")

    class Keys(NoInput):
        def MapVirtualKeyW(self, vk, kind):
            return 1

        def keybd_event(self, *a):
            sent.append("key")
    monkeypatch.setattr(G, "user32", Keys())
    assert G.real_close(1, note=game["note"], look=game["look"], gap=0) is True
    assert game["presses"] == 1 and sent == ["key", "key", G.EXIT_GAME, G.EXIT_TO_DESKTOP]


def test_the_launch_harness_closes_its_console_through_the_checked_close(monkeypatch):
    import launch_load_test as L
    posted = []

    class Posts:
        def MapVirtualKeyW(self, vk, kind):
            return 0

        def PostMessageW(self, *a):
            posted.append(a[2])
    import ctypes
    monkeypatch.setattr(ctypes, "windll", type("W", (), {"user32": Posts()})())
    import time
    monkeypatch.setattr(time, "sleep", lambda s: None)
    closed = []
    L.post_console(1, "save x", close_real=lambda k: closed.append(k) or False)
    assert closed == ["console"]
    assert posted.count(0xC0) == 2          # the open key's down and up only: no posted close after the checked one
