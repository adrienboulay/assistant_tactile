"""Presse-papiers multi-OS (Windows complet via Win32, macOS via pbpaste/pbcopy, stubs Linux).

Notes Windows :
- Les lectures ouvrent le presse-papiers sans fenêtre propriétaire.
- Les écritures utilisent une fenêtre cachée temporaire, détruite aussitôt : Windows exige
  un propriétaire pour SetClipboardData, et une fenêtre qui resterait vivante sans boucle
  de messages pourrait bloquer les autres applications.
"""

import sys
from contextlib import contextmanager

from .win32 import IS_WINDOWS

CF_DIB = 8
CF_UNICODETEXT = 13
Snapshot = list[tuple[int, bytes]]


class ClipboardBusy(Exception):
    """Le presse-papiers est momentanément verrouillé par une autre application."""


def text_formats(text: str) -> Snapshot:
    return [(CF_UNICODETEXT, (text + "\x00").encode("utf-16-le"))]


def write_text(text: str) -> None:
    write_formats(text_formats(text))


if IS_WINDOWS:
    import ctypes
    import time
    from ctypes import wintypes

    from .win32 import kernel32, user32

    GMEM_MOVEABLE = 0x0002
    # Formats qui sont des handles GDI (pas de la mémoire) : non sauvegardables tels quels.
    # CF_BITMAP est de toute façon resynthétisé par Windows à partir de CF_DIB.
    _HANDLE_FORMATS = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E}

    _u, _k = user32, kernel32
    _u.OpenClipboard.argtypes = [wintypes.HWND]
    _u.OpenClipboard.restype = wintypes.BOOL
    _u.CloseClipboard.restype = wintypes.BOOL
    _u.EmptyClipboard.restype = wintypes.BOOL
    _u.GetClipboardSequenceNumber.restype = wintypes.DWORD
    _u.EnumClipboardFormats.argtypes = [wintypes.UINT]
    _u.EnumClipboardFormats.restype = wintypes.UINT
    _u.GetClipboardData.argtypes = [wintypes.UINT]
    _u.GetClipboardData.restype = wintypes.HANDLE
    _u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    _u.SetClipboardData.restype = wintypes.HANDLE
    _u.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    _u.IsClipboardFormatAvailable.restype = wintypes.BOOL
    _u.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    _u.RegisterClipboardFormatW.restype = wintypes.UINT
    _u.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    _u.CreateWindowExW.restype = wintypes.HWND
    _u.DestroyWindow.argtypes = [wintypes.HWND]
    _k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    _k.GlobalAlloc.restype = wintypes.HANDLE
    _k.GlobalLock.argtypes = [wintypes.HANDLE]
    _k.GlobalLock.restype = ctypes.c_void_p
    _k.GlobalUnlock.argtypes = [wintypes.HANDLE]
    _k.GlobalSize.argtypes = [wintypes.HANDLE]
    _k.GlobalSize.restype = ctypes.c_size_t
    _k.GlobalFree.argtypes = [wintypes.HANDLE]
    _k.GlobalFree.restype = wintypes.HANDLE

    # Formats posés par les gestionnaires de mots de passe pour dire « ne pas historiser ».
    _EXCLUDE_FORMATS = [
        _u.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing"),
        _u.RegisterClipboardFormatW("Clipboard Viewer Ignore"),
    ]
    _CAN_INCLUDE_IN_HISTORY = _u.RegisterClipboardFormatW("CanIncludeInClipboardHistory")
    # Format image « PNG » (avec transparence) lu en priorité par Office, navigateurs, Discord…
    CF_PNG = _u.RegisterClipboardFormatW("PNG")

    @contextmanager
    def _opened(owner: bool = False, retries: int = 20):
        hwnd = None
        if owner:
            hwnd = _u.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
        try:
            for _ in range(retries):
                if _u.OpenClipboard(hwnd):
                    break
                time.sleep(0.01)
            else:
                raise ClipboardBusy()
            try:
                yield
            finally:
                _u.CloseClipboard()
        finally:
            if hwnd:
                _u.DestroyWindow(hwnd)

    def _read_handle(handle) -> bytes | None:
        if not handle:
            return None
        size = _k.GlobalSize(handle)
        ptr = _k.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.string_at(ptr, size)
        finally:
            _k.GlobalUnlock(handle)

    def _set(fmt: int, data: bytes) -> None:
        """À appeler presse-papiers ouvert (avec propriétaire) et vidé."""
        handle = _k.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
        if not handle:
            raise MemoryError("GlobalAlloc a échoué")
        ptr = _k.GlobalLock(handle)
        ctypes.memmove(ptr, data, len(data))
        _k.GlobalUnlock(handle)
        if not _u.SetClipboardData(fmt, handle):
            _k.GlobalFree(handle)  # Windows n'a pas pris possession de la mémoire

    def sequence_number() -> int:
        """Change à chaque modification du presse-papiers (lecture gratuite, sans l'ouvrir)."""
        return int(_u.GetClipboardSequenceNumber())

    def read_text() -> str | None:
        """Texte courant, ou None si absent ou marqué confidentiel."""
        with _opened():
            if any(_u.IsClipboardFormatAvailable(f) for f in _EXCLUDE_FORMATS):
                return None
            if _u.IsClipboardFormatAvailable(_CAN_INCLUDE_IN_HISTORY):
                flag = _read_handle(_u.GetClipboardData(_CAN_INCLUDE_IN_HISTORY))
                if flag and len(flag) >= 4 and int.from_bytes(flag[:4], "little") == 0:
                    return None
            if not _u.IsClipboardFormatAvailable(CF_UNICODETEXT):
                return None
            data = _read_handle(_u.GetClipboardData(CF_UNICODETEXT))
        if data is None:
            return None
        return data.decode("utf-16-le", errors="ignore").split("\x00", 1)[0]

    def snapshot() -> Snapshot:
        """Copie de tous les formats mémoire présents (texte, RTF, HTML, images DIB, fichiers…)."""
        items: Snapshot = []
        with _opened():
            fmt = 0
            while True:
                fmt = _u.EnumClipboardFormats(fmt)
                if not fmt:
                    break
                if fmt in _HANDLE_FORMATS:
                    continue
                data = _read_handle(_u.GetClipboardData(fmt))
                if data is not None:
                    items.append((fmt, data))
        return items

    def write_formats(items: Snapshot) -> None:
        """Remplace le presse-papiers par les formats donnés (sert aussi à restaurer un snapshot)."""
        with _opened(owner=True):
            _u.EmptyClipboard()
            for fmt, data in items:
                _set(fmt, data)

else:
    import subprocess

    CF_PNG = 0xC000
    _last_text: str | None = None
    _seq: int = 0

    def _decode_unicode_item(items: Snapshot) -> str | None:
        for fmt, data in items:
            if fmt == CF_UNICODETEXT:
                return data.decode("utf-16-le", errors="ignore").split("\x00", 1)[0]
        return None

    if sys.platform == "darwin":
        try:
            from AppKit import NSPasteboard, NSPasteboardTypePNG, NSPasteboardTypeString
            from Foundation import NSData

            _CONCEALED_TYPES = (
                "org.nspasteboard.ConcealedType",
                "org.nspasteboard.TransientType",
                "org.nspasteboard.AutoGeneratedType",
            )

            def _pb():
                return NSPasteboard.generalPasteboard()

            def read_text() -> str | None:
                try:
                    pb = _pb()
                    types = set(pb.types() or [])
                    if any(t in types for t in _CONCEALED_TYPES):
                        return None
                    val = pb.stringForType_(NSPasteboardTypeString)
                    return str(val) if val else None
                except Exception:
                    return None

            def sequence_number() -> int:
                try:
                    return int(_pb().changeCount())
                except Exception:
                    return 0

            def snapshot() -> Snapshot:
                items: Snapshot = []
                try:
                    pb = _pb()
                    txt = pb.stringForType_(NSPasteboardTypeString)
                    if txt is not None:
                        items.extend(text_formats(str(txt)))
                    png = pb.dataForType_(NSPasteboardTypePNG)
                    if png is not None:
                        items.append((CF_PNG, bytes(png)))
                except Exception:
                    pass
                return items

            def write_formats(items: Snapshot) -> None:
                try:
                    pb = _pb()
                    pb.clearContents()
                    txt = _decode_unicode_item(items)
                    if txt is not None:
                        pb.setString_forType_(txt, NSPasteboardTypeString)
                    for fmt, data in items:
                        if fmt == CF_PNG and data:
                            ns = NSData.dataWithBytes_length_(data, len(data))
                            pb.setData_forType_(ns, NSPasteboardTypePNG)
                except Exception:
                    pass
        except ImportError:
            def read_text() -> str | None:
                try:
                    res = subprocess.run(["pbpaste"], capture_output=True, check=False, timeout=1)
                    if res.returncode != 0:
                        return None
                    return res.stdout.decode("utf-8", errors="replace") or None
                except (OSError, subprocess.SubprocessError):
                    return None

            def sequence_number() -> int:
                global _last_text, _seq
                current = read_text()
                if current != _last_text:
                    _last_text = current
                    _seq += 1
                return _seq

            def snapshot() -> Snapshot:
                txt = read_text()
                return text_formats(txt) if txt is not None else []

            def write_formats(items: Snapshot) -> None:
                global _last_text, _seq
                txt = _decode_unicode_item(items)
                if txt is None:
                    return
                try:
                    subprocess.run(["pbcopy"], input=txt.encode("utf-8"), check=False, timeout=1)
                    _last_text = txt
                    _seq += 1
                except (OSError, subprocess.SubprocessError):
                    pass
    else:
        def sequence_number() -> int:
            return 0

        def read_text() -> str | None:
            return None

        def snapshot() -> Snapshot:
            return []

        def write_formats(items: Snapshot) -> None:
            return None


restore = write_formats
