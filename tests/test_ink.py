import ctypes
import sys

import pytest

from server import protocol, targets
from server.ink import InkSession, Zone, make_zone
from server.os_backend import pen

WORK = (0, 0, 1920, 1040)  # écran 1920×1080 avec barre des tâches


class FakePen:
    def __init__(self):
        self.events = []
        self.down_ = False

    def down(self, x, y, p=0.5, eraser=False):
        self.events.append(("down", x, y, eraser))
        self.down_ = True

    def move(self, x, y, p=0.5):
        self.events.append(("move", x, y))

    def up(self):
        if self.down_:
            self.events.append(("up",))
        self.down_ = False


def session(family="draw"):
    calls = {"shortcuts": []}
    stylus, mouse = FakePen(), FakePen()
    s = InkSession(make_pen=lambda: stylus, mouse_pen=mouse, cursor_pos=lambda: (100, 200),
                   work_area=lambda x, y: WORK,
                   highlight_begin=lambda x, y: calls["shortcuts"].append(("begin", x, y)) or "ctx",
                   highlight_end=lambda ctx: calls["shortcuts"].append(("end", ctx)),
                   family=lambda: family)
    return s, stylus, mouse, calls


def test_zone_centered_on_cursor_and_kept_on_screen():
    z = make_zone((960, 520), "s", 1.0, WORK)
    assert z.to_screen(0.5, 0.5) == (960, 520) or abs(z.to_screen(0.5, 0.5)[0] - 960) <= 1  # centre = curseur
    z = make_zone((100, 200), "m", 0.5, WORK)       # toile en portrait (largeur/hauteur = 0.5)
    assert z.left >= 8 and z.top >= 8                # décalée pour rester à l'écran
    assert z.left + z.width <= 1920 and z.top + z.height <= 1040
    assert abs(z.width / z.height - 0.5) < 0.02     # mêmes proportions que la toile
    corner = make_zone((1900, 1030), "s", 1.5, WORK)  # curseur au coin : la zone est décalée
    assert corner.left + corner.width <= 1920 - 8 and corner.top + corner.height <= 1040 - 8


def test_points_are_clamped_inside_zone():
    z = Zone(100, 200, 400, 300)
    assert z.to_screen(0, 0) == (100, 200)
    assert z.to_screen(1, 1) == (499, 499)
    assert z.to_screen(-5, 7) == (100, 499)  # jamais en dehors de la zone


def test_pen_stroke():
    s, stylus, mouse, _ = session()
    s.down(0.5, 0.5, 0.5)                    # sans zone : rien
    assert stylus.events == []
    s.set_zone("m", 1.0)
    s.down(0, 0, 0.5); s.move([(0.5, 0.5, 0.7)]); s.up()
    assert [e[0] for e in stylus.events] == ["down", "move", "up"]
    assert mouse.events == []


def test_highlighter_in_word_draws_ink_then_restyles():
    s, stylus, mouse, calls = session(family="office-text")
    s.set_zone("m", 1.0)
    s.tool = "highlight"
    s.down(0.1, 0.5, 0.5); s.move([(0.9, 0.5, 0.5)]); s.up()
    assert [e[0] for e in stylus.events] == ["down", "move", "up"]  # dessiné en direct au stylet
    assert mouse.events == []
    assert calls["shortcuts"][0][0] == "begin" and calls["shortcuts"][1] == ("end", "ctx")


def test_highlighter_elsewhere_uses_pen_only():
    s, stylus, mouse, calls = session(family="draw")
    s.set_zone("m", 1.0)
    s.tool = "highlight"
    s.down(0.1, 0.5, 0.5); s.up()
    assert stylus.events and not mouse.events and calls["shortcuts"] == []


def test_pen_tool_never_restyles():
    s, stylus, _, calls = session(family="office-text")
    s.set_zone("m", 1.0)
    s.down(0.1, 0.5, 0.5); s.up()
    assert calls["shortcuts"] == []


def test_erase_replays_with_eraser_and_cancel_lifts():
    s, stylus, _, _ = session()
    s.set_zone("m", 1.0)
    s.erase([[(0.1, 0.1), (0.2, 0.2)]])
    assert stylus.events[0][0] == "down" and stylus.events[0][3] is True
    assert stylus.events[-1] == ("up",)
    s.down(0.3, 0.3, 0.5)
    s.cancel()                               # déconnexion en plein trait
    assert stylus.events[-1] == ("up",)


def test_ink_messages_validation():
    assert protocol.parse_command({"t": "ink_down", "x": 0.2, "y": 1, "p": 0.4}) == ("ink_down", {"x": 0.2, "y": 1.0, "p": 0.4})
    assert protocol.parse_command({"t": "ink_move", "pts": [[0.1, 0.2, 0.5]]})[1]["pts"] == [(0.1, 0.2, 0.5)]
    assert protocol.parse_command({"t": "ink_zone", "size": "l", "aspect": 0.6}) == ("ink_zone", {"size": "l", "aspect": 0.6})
    assert protocol.parse_command({"t": "ink_erase", "strokes": [[[0.1, 0.1], [0.2, 0.2]]]})[1]["strokes"] == [[(0.1, 0.1), (0.2, 0.2)]]
    for bad in [{"t": "ink_down", "x": 1.5, "y": 0}, {"t": "ink_down", "x": "a", "y": 0},
                {"t": "ink_move", "pts": []}, {"t": "ink_move", "pts": [[0, 0, 0]] * 65},
                {"t": "ink_zone", "size": "xl", "aspect": 1}, {"t": "ink_zone", "size": "m", "aspect": 50},
                {"t": "ink_tool", "tool": "laser"}, {"t": "ink_erase", "strokes": [[[2, 0]]]}]:
        assert protocol.parse_command(bad) is None, bad
    assert protocol.parse({"t": "shortcut", "name": "highlight_office"}) is None  # réservé au PC


def test_draw_family():
    assert targets.draw_family({"app": "WINWORD"}) == "office-text"
    assert targets.draw_family({"app": "mspaint"}) == "draw"
    assert targets.draw_family({"app": "chrome"}) is None


@pytest.mark.skipif(sys.platform != "win32", reason="Structures Win32 uniquement")
def test_pen_struct_sizes_match_windows_x64():
    assert ctypes.sizeof(pen.POINTER_INFO) == 96
    assert ctypes.sizeof(pen.POINTER_PEN_INFO) == 120
    assert ctypes.sizeof(pen.POINTER_TYPE_INFO) == 152
