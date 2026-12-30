"""Exécution des lanceurs définis dans la config locale (jamais une commande venue du téléphone)."""

import os
import subprocess
import sys
import webbrowser


def launch(launcher: dict) -> None:
    kind, target = launcher["kind"], launcher["target"]
    if kind == "url":
        if not target.startswith(("http://", "https://")):
            raise ValueError("URL non autorisée")
        if sys.platform == "win32":
            os.startfile(target)  # navigateur par défaut
        else:
            webbrowser.open(target)
    elif kind in ("app", "folder"):
        resolved = os.path.expandvars(os.path.expanduser(target))
        if sys.platform == "win32":
            os.startfile(resolved)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", resolved])
        else:
            subprocess.Popen(["xdg-open", resolved])
    else:
        raise ValueError(f"Type de lanceur inconnu : {kind}")


def public(launchers: list[dict]) -> list[dict]:
    """Ce que voit le téléphone : libellé et type, pas le chemin."""
    return [{"id": l["id"], "label": l["label"], "kind": l["kind"]} for l in launchers]
