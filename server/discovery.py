"""Annonce du PC sur le réseau local par mDNS / Bonjour (comprise nativement par l'iPhone).

Le PC répond au nom « <nom-du-pc>-tactile.local » sur tous ses réseaux (box, partage de
connexion iPhone…) : l'iPhone garde UNE adresse qui marche partout, sans compte ni QR.
Quand le PC change de réseau, on recrée l'annonce (zeroconf n'écoute que les interfaces
présentes au démarrage).
"""

import logging
import socket

from zeroconf import IPVersion, ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

log = logging.getLogger("assistant_tactile")

SERVICE_TYPE = "_http._tcp.local."
HOST_TTL = 120  # s : l'iPhone garde le nom en mémoire (la résolution .local peut être lente)


class Announcer:
    def __init__(self, name: str, port: int) -> None:
        self.name = name          # sans « .local »
        self.port = port
        self._zc: AsyncZeroconf | None = None
        self._info: ServiceInfo | None = None

    @property
    def hostname(self) -> str:
        return f"{self.name}.local"

    async def start(self, ips: list[str]) -> bool:
        """(Re)crée l'annonce pour les adresses données. Retourne False en cas d'échec."""
        await self.stop()
        if not ips:
            return False
        try:
            self._info = ServiceInfo(
                SERVICE_TYPE,
                f"Assistant tactile ({self.name}).{SERVICE_TYPE}",
                addresses=[socket.inet_aton(ip) for ip in ips],
                port=self.port,
                properties={"path": "/"},
                server=f"{self.hostname}.",
                host_ttl=HOST_TTL,
            )
            self._zc = AsyncZeroconf(ip_version=IPVersion.V4Only)
            await self._zc.async_register_service(self._info, allow_name_change=True)
            return True
        except Exception as exc:  # réseau indisponible, port 5353 bloqué…
            log.warning("Annonce mDNS impossible (%s) : utilise l'adresse IP affichée.", exc)
            await self.stop()
            return False

    async def stop(self) -> None:
        if self._zc is None:
            return
        try:
            if self._info is not None:
                await self._zc.async_unregister_service(self._info)
            await self._zc.async_close()
        except Exception:
            pass
        self._zc = None
        self._info = None
