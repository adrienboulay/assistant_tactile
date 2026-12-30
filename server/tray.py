"""Icône dans la zone de notification Windows (System Tray) pour le mode --background.

Permet de rouvrir « Connecter mon téléphone » ou de quitter proprement le serveur sans
passer par le Gestionnaire des tâches. No-op sûr hors Windows ou si pystray est absent.
"""

import logging
import os
import threading
import webbrowser
from typing import Callable

log = logging.getLogger("assistant_tactile")


def _make_icon_image():
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (17, 20, 24, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((6, 6, 58, 58), radius=14, fill=(47, 111, 228, 255))
    draw.rounded_rectangle((18, 22, 46, 42), radius=5, fill=(232, 236, 241, 255))
    draw.ellipse((28, 28, 36, 36), fill=(47, 111, 228, 255))
    return img


def start_tray(port: int, on_quit: Callable[[], None] | None = None) -> bool:
    """Démarre l'icône tray dans un thread daemon. Retourne True si lancée."""
    try:
        import pystray
    except ImportError:
        return False

    def open_console(_icon, _item):
        webbrowser.open(f"http://127.0.0.1:{port}/connexion")

    def quit_app(icon, _item):
        icon.stop()
        if on_quit:
            on_quit()
        else:
            os._exit(0)

    def run():
        try:
            menu = pystray.Menu(
                pystray.MenuItem("Connecter mon téléphone", open_console, default=True),
                pystray.MenuItem("Quitter", quit_app),
            )
            icon = pystray.Icon("assistant_tactile", _make_icon_image(), "Assistant tactile", menu)
            icon.run()
        except Exception as exc:
            log.debug("Icône tray indisponible : %s", exc)

    threading.Thread(target=run, daemon=True).start()
    return True
