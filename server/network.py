"""Détection des adresses IP locales du PC (Wi-Fi, Ethernet, partage de connexion)."""

import ipaddress
import re
import socket
import unicodedata

IPHONE_HOTSPOT = ipaddress.ip_network("172.20.10.0/28")  # partage de connexion iPhone (Wi-Fi ou USB)


def primary_ip() -> str | None:
    """IP de l'interface utilisée par la route par défaut.

    Aucun paquet n'est envoyé : connect() sur UDP ne fait que choisir la route.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def usable(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return addr.version == 4 and addr.is_private and not (addr.is_loopback or addr.is_link_local)


def label(ip: str) -> str:
    if ipaddress.ip_address(ip) in IPHONE_HOTSPOT:
        return "Partage de connexion iPhone"
    return "Wi-Fi / réseau local"


def all_ips() -> list[str]:
    """Toutes les IPv4 privées utilisables, IP principale en premier."""
    found: list[str] = []
    candidates = [primary_ip()]
    try:
        candidates += [ai[4][0] for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    for ip in candidates:
        if ip and ip not in found and usable(ip):
            found.append(ip)
    return found


def addresses(ips: list[str] | None = None) -> list[dict]:
    """[{ip, label}] dans l'ordre de all_ips()."""
    return [{"ip": ip, "label": label(ip)} for ip in (all_ips() if ips is None else ips)]


def local_name(hostname: str | None = None) -> str:
    """Nom fixe annoncé sur le réseau (sans « .local ») : « <nom-du-pc>-tactile »."""
    raw = unicodedata.normalize("NFKD", hostname or socket.gethostname()).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9-]+", "-", raw.lower()).strip("-")[:40] or "pc"
    return f"{base}-tactile"
