"""Liste des fenêtres ouvertes et mise au premier plan (Windows, stubs ailleurs)."""

from .win32 import IS_WINDOWS

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes
    from pathlib import Path

    from .win32 import dwmapi, kernel32, send_mouse_inputs, user32

    GW_OWNER = 4
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080
    DWMWA_CLOAKED = 14
    SW_RESTORE = 9
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    MAX_WINDOWS = 40

    _EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [_EnumProc, wintypes.LPARAM]
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = wintypes.LONG
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.GetForegroundWindow.restype = wintypes.HWND
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def _is_switchable(hwnd) -> bool:
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return False
        if user32.GetWindow(hwnd, GW_OWNER):
            return False
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return False
        cloaked = wintypes.DWORD(0)  # fenêtres d'apps modernes masquées / autres bureaux virtuels
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        return cloaked.value == 0

    def _title(hwnd) -> str:
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def _app_name(hwnd) -> str:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not proc:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size)):
                return Path(buf.value).stem
            return ""
        finally:
            kernel32.CloseHandle(proc)

    def _handles() -> list[int]:
        found: list[int] = []

        @_EnumProc
        def callback(hwnd, _lparam):
            if _is_switchable(hwnd):
                found.append(int(hwnd))
            return len(found) < MAX_WINDOWS

        user32.EnumWindows(callback, 0)
        return found

    def list_windows() -> list[dict]:
        """Fenêtres affichables dans un sélecteur, de la plus récemment active à la plus ancienne."""
        return [{"hwnd": h, "title": _title(h)[:120], "app": _app_name(h)} for h in _handles()]

    def foreground() -> dict | None:
        """Fenêtre actuellement au premier plan : {"app": nom du programme, "title": titre}."""
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        return {"app": _app_name(hwnd), "title": _title(hwnd), "hwnd": int(hwnd)}

    def focus(hwnd: int) -> bool:
        """Met une fenêtre (issue de list_windows) au premier plan."""
        if hwnd not in _handles():
            return False
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        # Windows n'autorise SetForegroundWindow qu'au processus ayant reçu la dernière entrée :
        # un événement souris neutre (aucun mouvement) nous donne ce droit.
        send_mouse_inputs([(0, 0)])
        return bool(user32.SetForegroundWindow(hwnd))

else:
    import sys

    def list_windows() -> list[dict]:
        return []

    if sys.platform == "darwin":
        def foreground() -> dict | None:
            try:
                from AppKit import NSWorkspace

                app = NSWorkspace.sharedWorkspace().frontmostApplication()
                if not app:
                    return None
                name = str(app.localizedName() or "")
                pid = int(app.processIdentifier() or 0)
                return {"app": name, "title": "", "hwnd": pid}
            except Exception:
                return None
    else:
        def foreground() -> dict | None:
            return None

    def focus(hwnd: int) -> bool:
        return False
