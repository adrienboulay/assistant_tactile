"""Point d'entrée : python -m server.main [--port 8765] [--token XXX] [--background] [--open]"""

import argparse
import logging
import secrets
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from .app import create_app
from .config import Config
from .input_backend import get_backend

DEFAULT_PORT = 8765
ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "assistant_tactile.log"
# Sans caractères ambigus (i, l, o, 0, 1) : facile à recopier à la main.
TOKEN_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def make_token(length: int = 12) -> str:
    return "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(length))


def port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return False
        except OSError:
            return True


def firewall_rule_missing() -> bool:
    """Vérification en lecture seule de la règle créée par installer.bat."""
    if sys.platform != "win32":
        return False
    try:
        res = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=Assistant tactile"],
                             capture_output=True, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
        return res.returncode != 0
    except (OSError, subprocess.SubprocessError):
        return False


def open_page_later(port: int) -> None:
    def run():
        time.sleep(2.5)
        webbrowser.open(f"http://127.0.0.1:{port}/connexion")
    threading.Thread(target=run, daemon=True).start()


def main() -> None:
    parser = argparse.ArgumentParser(description="Serveur local de l'assistant tactile")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--host", default="0.0.0.0", help="Interface d'écoute (défaut : toutes)")
    parser.add_argument("--token", default=None, help="Jeton (défaut : jeton fixe de config.local.json)")
    parser.add_argument("--background", action="store_true",
                        help="Lancement discret (démarrage de Windows) : pas de console, journal dans un fichier")
    parser.add_argument("--open", action="store_true", help="Ouvre la page « Connecter mon téléphone »")
    parser.add_argument("--no-announce", action="store_true", help="Pas d'annonce du nom .local (tests)")
    parser.add_argument("--no-tray", action="store_true", help="Pas d'icône dans la zone de notification")
    args = parser.parse_args()

    if port_in_use(args.host, args.port):
        # Déjà lancé (par exemple par le démarrage automatique) : on montre juste la page.
        # (Vérifié avant d'ouvrir le journal, pour ne pas effacer celui du serveur en cours.)
        print(f"L'assistant tactile tourne déjà sur ce PC (port {args.port}).")
        if args.open or not args.background:
            webbrowser.open(f"http://127.0.0.1:{args.port}/connexion")
        return

    if args.background or sys.stdout is None:
        # pythonw (démarrage automatique) n'a pas de console : tout va dans un fichier journal.
        log_stream = open(LOG_FILE, "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log_stream
    else:
        # La console Windows peut être en cp1252 : forcer l'UTF-8 pour le QR et les accents.
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
            except (AttributeError, ValueError):
                pass

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                        stream=sys.stdout)

    if sys.platform == "win32":
        # Vrais pixels sur chaque écran : indispensable pour placer les traits au bon endroit.
        from .os_backend.pen import enable_dpi_awareness
        enable_dpi_awareness()

    config = Config()
    token = args.token or config.ensure_token(make_token)
    print(f"Configuration : {config.path}")
    if not args.background and firewall_rule_missing():
        print("⚠ Règle de pare-feu absente : le téléphone risque d'être bloqué "
              "(surtout en partage de connexion). Lance installer.bat pour l'ajouter.")

    app = create_app(token, get_backend(), config, args.port,
                     announce=not args.no_announce, show_banner=not args.background)
    if args.open:
        open_page_later(args.port)
    if args.background and not args.no_tray and sys.platform == "win32":
        from .tray import start_tray
        start_tray(args.port)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning",
                ws_ping_interval=10, ws_max_size=262144,
                log_config=None if args.background else uvicorn.config.LOGGING_CONFIG)


if __name__ == "__main__":
    main()
