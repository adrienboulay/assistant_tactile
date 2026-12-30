"""Configuration locale de l'utilisateur, hors dépôt git.

Fichier : config.local.json à la racine du projet (créé avec des valeurs par défaut au
premier lancement, modifiable à la main ou depuis /connexion, ignoré par git). Contient les
lanceurs, les raccourcis rapides, les clips épinglés, un jeton fixe et la config IA (BYOK).

Pourquoi pas %APPDATA% : le Python du Microsoft Store redirige en silence les écritures
dans AppData vers un dossier caché propre au Store, introuvable pour l'utilisateur.
"""

import json
import logging
import os
import re
from pathlib import Path

log = logging.getLogger("assistant_tactile")

LAUNCHER_KINDS = {"app", "folder", "url"}
DEFAULT_LAUNCHERS = [
    {"id": "explorer", "label": "Explorateur", "kind": "app", "target": "explorer.exe"},
    {"id": "notepad", "label": "Bloc-notes", "kind": "app", "target": "notepad.exe"},
    {"id": "calc", "label": "Calculatrice", "kind": "app", "target": "calc.exe"},
    {"id": "downloads", "label": "Téléchargements", "kind": "folder", "target": "%USERPROFILE%\\Downloads"},
    {"id": "wikipedia", "label": "Wikipédia", "kind": "url", "target": "https://fr.wikipedia.org"},
]
DEFAULT_SHORTCUTS = ["copy", "paste", "undo", "screenshot"]
ALLOWED_PAD_SHORTCUTS = (
    "copy", "paste", "undo", "redo", "screenshot", "save", "find",
    "close_tab", "reopen_tab", "select_all", "alt_tab", "desktop", "task_view",
    "vol_up", "vol_down", "vol_mute", "media_play_pause",
)
AI_PROVIDERS = {"gemini", "openai", "anthropic"}
DEFAULT_AI = {"provider": "gemini", "model": "", "base_url": "", "api_key": ""}

FILENAME = "config.local.json"


def default_dir() -> Path:
    return Path(__file__).resolve().parent.parent  # racine du projet


def _valid_launchers(raw) -> list[dict]:
    result, seen = [], set()
    if not isinstance(raw, list):
        return result
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        kind, target, label = item.get("kind"), item.get("target"), item.get("label")
        if kind not in LAUNCHER_KINDS or not isinstance(target, str) or not target.strip():
            continue
        if kind == "url" and not target.startswith(("http://", "https://")):
            continue
        lid = item.get("id") if isinstance(item.get("id"), str) else f"l{i}"
        lid = re.sub(r"[^\w-]", "_", lid)[:64]
        if lid in seen:
            continue
        seen.add(lid)
        result.append({"id": lid, "label": str(label or target)[:40], "kind": kind, "target": target})
    return result


def _valid_shortcuts(raw) -> list[str]:
    if not isinstance(raw, list):
        return list(DEFAULT_SHORTCUTS)
    allowed = set(ALLOWED_PAD_SHORTCUTS)
    out: list[str] = []
    for item in raw:
        if isinstance(item, str) and item in allowed and item not in out:
            out.append(item)
    return out[:12] or list(DEFAULT_SHORTCUTS)


def _valid_ai(raw) -> dict:
    cfg = dict(DEFAULT_AI)
    if not isinstance(raw, dict):
        return cfg
    prov = str(raw.get("provider") or "gemini").lower()
    cfg["provider"] = prov if prov in AI_PROVIDERS else "gemini"
    for k in ("model", "base_url", "api_key"):
        v = raw.get(k)
        cfg[k] = v.strip() if isinstance(v, str) else ""
    if cfg["base_url"] and not cfg["base_url"].startswith(("http://", "https://")):
        cfg["base_url"] = ""
    return cfg


class Config:
    def __init__(self, directory: Path | None = None) -> None:
        self.path = (directory or default_dir()) / FILENAME
        self.launchers: list[dict] = list(DEFAULT_LAUNCHERS)
        self.shortcuts: list[str] = list(DEFAULT_SHORTCUTS)
        self.pinned: list[str] = []
        self.token: str | None = None
        self.ai: dict = dict(DEFAULT_AI)
        self._writable = True
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            self.save()
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            # On ne réécrit pas un fichier illisible : l'utilisateur pourrait perdre ses modifications.
            log.warning("Config illisible (%s) : valeurs par défaut utilisées, fichier non modifié.", exc)
            self._writable = False
            return
        if not isinstance(data, dict):
            self._writable = False
            return
        if "launchers" in data:
            self.launchers = _valid_launchers(data["launchers"])
        if "shortcuts" in data:
            self.shortcuts = _valid_shortcuts(data["shortcuts"])
        pinned = data.get("pinned", [])
        if isinstance(pinned, list):
            self.pinned = [p for p in pinned if isinstance(p, str) and p][:200]
        token = data.get("token")
        if isinstance(token, str) and token.strip():
            self.token = token.strip()
        if "ai" in data:
            self.ai = _valid_ai(data["ai"])

    def save(self) -> None:
        if not self._writable:
            return
        data: dict = {
            "launchers": self.launchers,
            "shortcuts": self.shortcuts,
            "pinned": self.pinned,
        }
        if self.token:
            data["token"] = self.token
        if any(self.ai.values()) and self.ai != DEFAULT_AI:
            data["ai"] = self.ai
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def ensure_token(self, make) -> str:
        """Jeton fixe : créé une seule fois puis réutilisé (l'iPhone le garde en mémoire)."""
        if not self.token:
            self.token = make()
            self.save()
        return self.token

    def set_pinned(self, texts: list[str]) -> None:
        self.pinned = list(texts)
        self.save()

    def set_launchers(self, raw) -> list[dict]:
        self.launchers = _valid_launchers(raw)
        self.save()
        return self.launchers

    def set_shortcuts(self, raw) -> list[str]:
        self.shortcuts = _valid_shortcuts(raw)
        self.save()
        return self.shortcuts

    def set_ai(self, raw: dict) -> dict:
        merged = dict(self.ai)
        if isinstance(raw, dict):
            if "provider" in raw:
                merged["provider"] = raw["provider"]
            if "model" in raw:
                merged["model"] = raw["model"]
            if "base_url" in raw:
                merged["base_url"] = raw["base_url"]
            if raw.get("clear_key"):
                merged["api_key"] = ""
            elif isinstance(raw.get("api_key"), str) and raw["api_key"].strip():
                merged["api_key"] = raw["api_key"].strip()
        self.ai = _valid_ai(merged)
        self.save()
        return self.public_ai()

    def public_ai(self) -> dict:
        return {
            "provider": self.ai["provider"],
            "model": self.ai["model"],
            "base_url": self.ai["base_url"],
            "has_api_key": bool(self.ai["api_key"]),
        }

    def launcher(self, launcher_id: str) -> dict | None:
        return next((l for l in self.launchers if l["id"] == launcher_id), None)
