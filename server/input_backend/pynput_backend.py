"""Implémentation Windows (et compatible macOS/Linux X11) basée sur pynput."""

import sys
import threading

from pynput.keyboard import Controller as KeyboardController, Key, KeyCode
from pynput.mouse import Button as MouseButton, Controller as MouseController

from .base import Button, InputBackend, KeyName, Shortcut

_BUTTONS = {"left": MouseButton.left, "right": MouseButton.right}
_MOD = Key.cmd if sys.platform == "darwin" else Key.ctrl
# Touches désignées par code virtuel (et non par caractère) : même touche physique en
# AZERTY et QWERTY, c'est ce qu'attendent les raccourcis Office / Google Docs.
_VK_EQUAL = KeyCode.from_vk(0xBB)   # VK_OEM_PLUS : touche « = » / « + »
_VK_COMMA = KeyCode.from_vk(0xBC)   # VK_OEM_COMMA
_VK_PERIOD = KeyCode.from_vk(0xBE)  # VK_OEM_PERIOD
# Combinaisons de touches, pressées dans l'ordre puis relâchées en sens inverse.
# Key.cmd = touche Windows sous Windows.
_COMBOS = {
    "copy": (_MOD, "c"),
    "paste": (_MOD, "v"),
    "undo": (_MOD, "z"),
    "redo": (_MOD, Key.shift, "z") if sys.platform == "darwin" else (Key.ctrl, "y"),
    "save": (_MOD, "s"),
    "find": (_MOD, "f"),
    "close_tab": (_MOD, "w"),
    "reopen_tab": (_MOD, Key.shift, "t"),
    "select_all": (_MOD, "a"),
    "screenshot": (Key.cmd, Key.shift, "s"),  # outil Capture d'écran de Windows
    "alt_tab": (Key.alt, Key.tab),
    "desktop": (Key.cmd, "d"),
    "task_view": (Key.cmd, Key.tab),
    "present_start": (Key.f5,),
    "present_black": ("b",),
    "vol_up": (Key.media_volume_up,) if hasattr(Key, "media_volume_up") else (),
    "vol_down": (Key.media_volume_down,) if hasattr(Key, "media_volume_down") else (),
    "vol_mute": (Key.media_volume_mute,) if hasattr(Key, "media_volume_mute") else (),
    "media_play_pause": (Key.media_play_pause,) if hasattr(Key, "media_play_pause") else (),
    # Word / OneNote : exposant, indice (bascule de mise en forme), nouvelle équation
    "sup_office": (Key.ctrl, Key.shift, _VK_EQUAL),
    "sub_office": (Key.ctrl, _VK_EQUAL),
    "equation_office": (Key.alt, _VK_EQUAL),
    "highlight_office": (Key.ctrl, Key.alt, "h"),  # surligner la sélection (Word, OneNote)
    # Google Docs : exposant, indice
    "sup_gdocs": (Key.ctrl, _VK_PERIOD),
    "sub_gdocs": (Key.ctrl, _VK_COMMA),
    # LibreOffice Writer : exposant, indice
    "sup_lo": (Key.ctrl, Key.shift, "p"),
    "sub_lo": (Key.ctrl, Key.shift, "b"),
}
_KEYS = {
    "left": Key.left, "right": Key.right, "up": Key.up, "down": Key.down,
    "backspace": Key.backspace, "delete": Key.delete, "enter": Key.enter,
    "space": Key.space, "tab": Key.tab, "home": Key.home, "end": Key.end, "escape": Key.esc,
}
_WHEEL_DELTA = 120  # un cran de molette Windows

if sys.platform == "win32":
    from ..os_backend.win32 import MOUSEEVENTF_HWHEEL, MOUSEEVENTF_WHEEL, send_mouse_inputs, send_unicode

    def _win_wheel(dx: int, dy: int) -> None:
        events = []
        if dy:
            events.append((MOUSEEVENTF_WHEEL, dy))
        if dx:
            events.append((MOUSEEVENTF_HWHEEL, dx))
        send_mouse_inputs(events)
else:
    _win_wheel = None
    send_unicode = None


class PynputBackend(InputBackend):
    def __init__(self) -> None:
        self._mouse = MouseController()
        self._kb = KeyboardController()
        self._lock = threading.Lock()
        # Reliquats fractionnaires : évite de perdre les petits mouvements lents.
        self._rem_x = self._rem_y = 0.0
        self._srem_x = self._srem_y = 0.0
        self._pressed: set[str] = set()

    def move(self, dx: float, dy: float) -> None:
        with self._lock:
            self._rem_x += dx
            self._rem_y += dy
            ix, iy = int(self._rem_x), int(self._rem_y)
            self._rem_x -= ix
            self._rem_y -= iy
            if ix or iy:
                self._mouse.move(ix, iy)

    def click(self, button: Button) -> None:
        self._mouse.click(_BUTTONS[button])

    def press(self, button: Button) -> None:
        with self._lock:
            if button in self._pressed:
                return
            self._pressed.add(button)
        self._mouse.press(_BUTTONS[button])

    def release(self, button: Button) -> None:
        with self._lock:
            if button not in self._pressed:
                return
            self._pressed.discard(button)
        self._mouse.release(_BUTTONS[button])

    def scroll(self, dx: float, dy: float) -> None:
        # Sous Windows : molette haute résolution (fractions de cran) => défilement fluide.
        # Ailleurs : crans entiers via pynput.
        unit = _WHEEL_DELTA if _win_wheel else 1
        with self._lock:
            self._srem_x += dx * unit
            self._srem_y += dy * unit
            ix, iy = int(self._srem_x), int(self._srem_y)
            self._srem_x -= ix
            self._srem_y -= iy
        if not (ix or iy):
            return
        if _win_wheel:
            _win_wheel(ix, iy)
        else:
            self._mouse.scroll(ix, iy)

    def shortcut(self, name: Shortcut) -> None:
        keys = _COMBOS[name]
        pressed = []
        try:
            for key in keys:
                self._kb.press(key)
                pressed.append(key)
        finally:
            for key in reversed(pressed):
                self._kb.release(key)

    def key(self, name: KeyName, count: int = 1) -> None:
        k = _KEYS[name]
        for _ in range(count):
            self._kb.press(k)
            self._kb.release(k)

    def type_text(self, text: str) -> None:
        if send_unicode:
            send_unicode(text)
        else:
            self._kb.type(text)

    def release_all(self) -> None:
        for b in list(self._pressed):
            self.release(b)  # type: ignore[arg-type]
