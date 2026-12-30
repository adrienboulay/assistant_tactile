"""Définitions ctypes Win32 partagées (SendInput, bibliothèques système)."""

import ctypes
import sys
from ctypes import wintypes

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    # Instances propres (n'interfèrent pas avec celles utilisées par pynput).
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    dwmapi = ctypes.WinDLL("dwmapi")

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT

    INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
    MOUSEEVENTF_WHEEL = 0x0800
    MOUSEEVENTF_HWHEEL = 0x1000
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004
    VK_RETURN, VK_SPACE, VK_TAB = 0x0D, 0x20, 0x09

    def _send(inputs: list) -> None:
        arr = (INPUT * len(inputs))(*inputs)
        user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def send_mouse_inputs(events: list[tuple[int, int]]) -> None:
        """Envoie des événements souris bruts : liste de (flags, mouseData)."""
        _send([
            INPUT(INPUT_MOUSE, _INPUTUNION(mi=MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)))
            for flags, data in events
        ])

    def _key(vk: int = 0, scan: int = 0, flags: int = 0):
        return INPUT(INPUT_KEYBOARD, _INPUTUNION(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))

    _REAL_KEYS = {" ": VK_SPACE, "\n": VK_RETURN, "\t": VK_TAB}

    def send_unicode(text: str) -> None:
        """Tape un texte caractère par caractère, indépendamment de la disposition du clavier.

        Les caractères sont injectés en Unicode (pas de touche morte AZERTY : « ^ » reste « ^ »).
        Espace, Entrée et Tab sont envoyés comme de vraies touches : c'est ce qui déclenche la
        construction automatique des équations dans Word / OneNote / Google Docs.
        """
        inputs = []
        for ch in text:
            vk = _REAL_KEYS.get(ch)
            if vk:
                inputs += [_key(vk=vk), _key(vk=vk, flags=KEYEVENTF_KEYUP)]
                continue
            units = ch.encode("utf-16-le")
            for i in range(0, len(units), 2):  # paires de substitution pour les caractères > U+FFFF
                code = int.from_bytes(units[i:i + 2], "little")
                inputs += [_key(scan=code, flags=KEYEVENTF_UNICODE),
                           _key(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
        for i in range(0, len(inputs), 200):
            _send(inputs[i:i + 200])
