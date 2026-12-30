"""Fait clignoter le contour de la zone de dessin sur l'écran du PC (~1 s), pour montrer où
les traits vont arriver. Fenêtre Tk transparente, toujours au-dessus, dans son propre fil.

Le cadre ne doit JAMAIS prendre le focus (sinon Word perd la main et le trait suivant est
refusé) ni capter les clics : il est créé masqué, reçoit les styles « sans activation » et
« clics traversants », puis est affiché sans activation. Par sécurité, si le focus a quand
même bougé, il est rendu à la fenêtre d'avant. Hors Windows : no-op.
"""

import sys

if sys.platform == "win32":
    import ctypes
    import threading
    from ctypes import wintypes

    GWL_EXSTYLE = -20
    WS_EX_TRANSPARENT = 0x00000020   # les clics traversent la fenêtre
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_TOPMOST = 0x00000008
    WS_EX_LAYERED = 0x00080000
    WS_EX_NOACTIVATE = 0x08000000    # ne prend jamais le focus
    SW_SHOWNOACTIVATE = 4

    _user32 = ctypes.WinDLL("user32")
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

    def _make_passive(hwnd: int) -> None:
        style = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT | WS_EX_LAYERED
                               | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)

    def flash_zone(left: int, top: int, width: int, height: int, duration_ms: int = 1200) -> None:
        def run():
            try:
                import tkinter as tk
            except Exception:
                return
            previous = _user32.GetForegroundWindow()
            try:
                root = tk.Tk()
                root.withdraw()  # créé masqué : on règle tout avant l'affichage
                root.overrideredirect(True)
                root.attributes("-topmost", True)
                key = "#ff00fe"  # couleur rendue transparente
                root.configure(bg=key)
                root.attributes("-transparentcolor", key)
                root.geometry(f"{width}x{height}+{left}+{top}")
                canvas = tk.Canvas(root, width=width, height=height, bg=key, highlightthickness=0)
                canvas.pack()
                canvas.create_rectangle(2, 2, width - 3, height - 3, outline="#2f6fe4", width=4, dash=(10, 6))
                root.update_idletasks()
                hwnd = int(root.wm_frame(), 16)
                _make_passive(hwnd)
                _user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)

                def restore_focus():
                    if previous and _user32.GetForegroundWindow() != previous:
                        _user32.SetForegroundWindow(previous)

                root.after(30, restore_focus)
                root.after(duration_ms, root.destroy)
                root.mainloop()
                restore_focus_after = _user32.GetForegroundWindow()
                if previous and restore_focus_after != previous:
                    _user32.SetForegroundWindow(previous)
            except Exception:
                pass

        threading.Thread(target=run, daemon=True).start()

else:
    def flash_zone(left: int, top: int, width: int, height: int, duration_ms: int = 1200) -> None:
        return None
