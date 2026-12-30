"""Stylet virtuel Windows : le téléphone dessine comme un vrai stylet (pression, gomme).

API Windows « Synthetic Pointer » (Windows 10 1809+ / 11), appelée en ctypes :
CreateSyntheticPointerDevice(PT_PEN) puis InjectSyntheticPointerInput. Word, OneNote,
PowerPoint, Paint, Whiteboard reçoivent un stylet natif : traits en direct, pression, et le
bout « gomme » efface les traits touchés. Si l'API manque, repli sur un glisser de souris.

Coordonnées : pixels physiques de l'écran (le processus doit être « DPI-aware par écran »,
voir enable_dpi_awareness()). Hors Windows, des stubs sûrs sont fournis.
"""

import logging

from .win32 import IS_WINDOWS

log = logging.getLogger("assistant_tactile")

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    from .win32 import user32

    PT_PEN, PT_TOUCH = 3, 2
    POINTER_FEEDBACK_DEFAULT = 1

    POINTER_FLAG_NEW = 0x00000001
    POINTER_FLAG_INRANGE = 0x00000002
    POINTER_FLAG_INCONTACT = 0x00000004
    POINTER_FLAG_PRIMARY = 0x00002000
    POINTER_FLAG_DOWN = 0x00010000
    POINTER_FLAG_UPDATE = 0x00020000
    POINTER_FLAG_UP = 0x00040000

    PEN_FLAG_INVERTED = 0x00000002  # bout gomme près de l'écran
    PEN_FLAG_ERASER = 0x00000004    # bout gomme en contact
    PEN_MASK_PRESSURE = 0x00000001
    MAX_PRESSURE = 1024

    class POINTER_INFO(ctypes.Structure):
        _fields_ = [
            ("pointerType", wintypes.DWORD), ("pointerId", ctypes.c_uint32), ("frameId", ctypes.c_uint32),
            ("pointerFlags", ctypes.c_uint32), ("sourceDevice", wintypes.HANDLE), ("hwndTarget", wintypes.HWND),
            ("ptPixelLocation", wintypes.POINT), ("ptHimetricLocation", wintypes.POINT),
            ("ptPixelLocationRaw", wintypes.POINT), ("ptHimetricLocationRaw", wintypes.POINT),
            ("dwTime", wintypes.DWORD), ("historyCount", ctypes.c_uint32), ("InputData", ctypes.c_int32),
            ("dwKeyStates", wintypes.DWORD), ("PerformanceCount", ctypes.c_uint64), ("ButtonChangeType", ctypes.c_int),
        ]

    class POINTER_PEN_INFO(ctypes.Structure):
        _fields_ = [
            ("pointerInfo", POINTER_INFO), ("penFlags", ctypes.c_uint32), ("penMask", ctypes.c_uint32),
            ("pressure", ctypes.c_uint32), ("rotation", ctypes.c_uint32), ("tiltX", ctypes.c_int32), ("tiltY", ctypes.c_int32),
        ]

    class POINTER_TOUCH_INFO(ctypes.Structure):  # présent pour que l'union ait la bonne taille
        _fields_ = [
            ("pointerInfo", POINTER_INFO), ("touchFlags", ctypes.c_uint32), ("touchMask", ctypes.c_uint32),
            ("rcContact", wintypes.RECT), ("rcContactRaw", wintypes.RECT),
            ("orientation", ctypes.c_uint32), ("pressure", ctypes.c_uint32),
        ]

    class _TYPEUNION(ctypes.Union):
        _fields_ = [("touchInfo", POINTER_TOUCH_INFO), ("penInfo", POINTER_PEN_INFO)]

    class POINTER_TYPE_INFO(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _TYPEUNION)]

    _create = getattr(user32, "CreateSyntheticPointerDevice", None)
    _inject = getattr(user32, "InjectSyntheticPointerInput", None)
    if _create and _inject:
        _create.argtypes = [wintypes.DWORD, wintypes.ULONG, wintypes.DWORD]
        _create.restype = wintypes.HANDLE
        _inject.argtypes = [wintypes.HANDLE, ctypes.POINTER(POINTER_TYPE_INFO), ctypes.c_uint32]
        _inject.restype = wintypes.BOOL

    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]

    def enable_dpi_awareness() -> None:
        """Coordonnées en vrais pixels sur chaque écran (sinon décalage avec la mise à l'échelle 125 %…)."""
        try:
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        except Exception:
            try:
                user32.SetProcessDPIAware()
            except Exception:
                pass

    def cursor_pos() -> tuple[int, int]:
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]

    def work_area(x: int, y: int) -> tuple[int, int, int, int]:
        """Zone utile (sans la barre des tâches) de l'écran contenant (x, y) : (gauche, haut, droite, bas)."""
        mon = user32.MonitorFromPoint(wintypes.POINT(x, y), 2)  # MONITOR_DEFAULTTONEAREST
        info = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
        if not mon or not user32.GetMonitorInfoW(mon, ctypes.byref(info)):
            return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        r = info.rcWork
        return r.left, r.top, r.right, r.bottom

    class SyntheticPen:
        """Stylet natif injecté. Lève RuntimeError à la création si l'API est indisponible."""

        def __init__(self) -> None:
            if not (_create and _inject):
                raise RuntimeError("API stylet indisponible (Windows 10 1809+ requis)")
            self._dev = _create(PT_PEN, 1, POINTER_FEEDBACK_DEFAULT)
            if not self._dev:
                raise RuntimeError(f"CreateSyntheticPointerDevice a échoué ({ctypes.get_last_error()})")
            self._eraser = False
            self._down = False
            self._last = (0, 0)

        def _send(self, x: int, y: int, flags: int, pressure: float) -> bool:
            info = POINTER_TYPE_INFO()
            info.type = PT_PEN
            pen = info.u.penInfo
            pen.pointerInfo.pointerType = PT_PEN
            pen.pointerInfo.pointerFlags = flags | POINTER_FLAG_PRIMARY
            pen.pointerInfo.ptPixelLocation = wintypes.POINT(int(x), int(y))
            if flags & POINTER_FLAG_INCONTACT:
                pen.penMask = PEN_MASK_PRESSURE
                pen.pressure = max(1, min(MAX_PRESSURE, int(pressure * MAX_PRESSURE)))
            if self._eraser:
                pen.penFlags = PEN_FLAG_INVERTED | (PEN_FLAG_ERASER if flags & POINTER_FLAG_INCONTACT else 0)
            ok = bool(_inject(self._dev, ctypes.byref(info), 1))
            if not ok:
                log.debug("InjectSyntheticPointerInput a échoué (%s)", ctypes.get_last_error())
            self._last = (x, y)
            return ok

        def down(self, x: int, y: int, pressure: float = 0.5, eraser: bool = False) -> None:
            if self._down:
                self.up()
            self._eraser = eraser
            self._send(x, y, POINTER_FLAG_INRANGE | POINTER_FLAG_UPDATE, 0)  # survol (le stylet « arrive »)
            self._send(x, y, POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT | POINTER_FLAG_DOWN, pressure)
            self._down = True

        def move(self, x: int, y: int, pressure: float = 0.5) -> None:
            if self._down:
                self._send(x, y, POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT | POINTER_FLAG_UPDATE, pressure)

        def up(self) -> None:
            if not self._down:
                return
            x, y = self._last
            self._send(x, y, POINTER_FLAG_INRANGE | POINTER_FLAG_UP, 0)
            self._send(x, y, POINTER_FLAG_UPDATE, 0)  # le stylet s'éloigne de l'écran
            self._down = False
            self._eraser = False

        @property
        def is_down(self) -> bool:
            return self._down

    class MousePen:
        """Repli (et surligneur de texte) : glisser de souris aux coordonnées absolues."""

        def __init__(self, backend) -> None:
            self.backend = backend
            self._down = False

        def down(self, x: int, y: int, pressure: float = 0.5, eraser: bool = False) -> None:
            user32.SetCursorPos(int(x), int(y))
            self.backend.press("left")
            self._down = True

        def move(self, x: int, y: int, pressure: float = 0.5) -> None:
            if self._down:
                user32.SetCursorPos(int(x), int(y))

        def up(self) -> None:
            if self._down:
                self.backend.release("left")
                self._down = False

        @property
        def is_down(self) -> bool:
            return self._down

else:
    def enable_dpi_awareness() -> None:
        return None

    def cursor_pos() -> tuple[int, int]:
        return (0, 0)

    def work_area(x: int, y: int) -> tuple[int, int, int, int]:
        return (0, 0, 1920, 1080)

    class SyntheticPen:
        """Indisponible hors Windows."""

        def __init__(self) -> None:
            raise RuntimeError("Stylet virtuel disponible uniquement sous Windows")

    class MousePen:
        """Repli sûr hors Windows."""

        def __init__(self, backend) -> None:
            self.backend = backend
            self._down = False

        def down(self, x: int, y: int, pressure: float = 0.5, eraser: bool = False) -> None:
            self.backend.press("left")
            self._down = True

        def move(self, x: int, y: int, pressure: float = 0.5) -> None:
            return None

        def up(self) -> None:
            if self._down:
                self.backend.release("left")
                self._down = False

        @property
        def is_down(self) -> bool:
            return self._down
