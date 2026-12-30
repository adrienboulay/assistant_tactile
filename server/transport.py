"""Transports : par où passent les messages entre le téléphone et le PC.

La logique (server/hub.py) ne parle qu'à des `Connection` et ignore le moyen de transport.
Aujourd'hui : WebSocket (page web servie sur le réseau local).
Demain : Bluetooth LE pour l'application mobile — il suffira d'écrire une autre sous-classe
de `Connection` et d'appeler `Hub.connect / handle_raw / disconnect`.
"""

import json
from abc import ABC, abstractmethod
from contextlib import suppress

from fastapi import WebSocket


class Connection(ABC):
    """Un téléphone connecté, quel que soit le transport."""

    label: str = "?"

    @abstractmethod
    async def send(self, msg: dict) -> None:
        """Envoie un message au téléphone (ne lève pas d'erreur si la connexion se ferme)."""

    async def close(self, code: int = 1000) -> None:
        """Ferme la connexion (optionnel selon le transport)."""


class WebSocketConnection(Connection):
    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        client = ws.client
        self.label = f"{client.host}:{client.port}" if client else "?"

    async def send(self, msg: dict) -> None:
        with suppress(Exception):  # connexion en cours de fermeture
            await self.ws.send_text(json.dumps(msg, ensure_ascii=False))

    async def close(self, code: int = 1000) -> None:
        with suppress(Exception):
            await self.ws.close(code=code)
