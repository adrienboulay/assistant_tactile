"""Détection des adresses IP locales et Tailscale du PC (Wi-Fi, Ethernet, partage de connexion, VPN)."""

import ipaddress
import json
import re
import shutil
import socket
import subprocess
import sys
import unicodedata
from pathlib import Path

IPHONE_HOTSPOT = ipaddress.ip_network("172.20.10.0/28")  # partage de connexion iPhone (Wi-Fi ou USB)
TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")    # plage CGNAT utilisée par Tailscale (RFC 6598)

_TAILSCALE_PATHS = (
    r"C:\Program Files\Tailscale\tailscale.exe",
    "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
)


def is_tailscale(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.version == 4 and addr in TAILSCALE_NET


def _find_tailscale_exe() -> str | None:
    exe = shutil.which("tailscale")
    if exe:
        return exe
    for candidate in _TAILSCALE_PATHS:
        if Path(candidate).is_file():
            return candidate
    return None


def _parse_tailscale_status(raw: str) -> dict | None:
    """Extrait le nom MagicDNS et l'IPv4 depuis la sortie de `tailscale status --json`."""
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("BackendState") != "Running":
        return None
    self_node = data.get("Self")
    if not isinstance(self_node, dict):
        return None
    dns_raw = self_node.get("DNSName")
    dns = dns_raw.strip().rstrip(".") if isinstance(dns_raw, str) and dns_raw.strip() else None
    ts_ip = None
    for candidate in self_node.get("TailscaleIPs") or []:
        if isinstance(candidate, str) and is_tailscale(candidate):
            ts_ip = candidate
            break
    if not dns and not ts_ip:
        return None
    return {"dns": dns, "ip": ts_ip}


def tailscale_info() -> dict | None:
    """Infos du nœud Tailscale local si actif : {"dns": ..., "ip": ...}, sinon None."""
    exe = _find_tailscale_exe()
    if not exe:
        return None
    kwargs: dict = {"capture_output": True, "text": True, "timeout": 1.5, "check": False}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        res = subprocess.run([exe, "status", "--json"], **kwargs)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0 or not res.stdout:
        return None
    return _parse_tailscale_status(res.stdout)


def tailscale_host(ips: list[str], ts: dict | None = None) -> str | None:
    """Meilleur hôte Tailscale (MagicDNS en priorité, sinon IPv4 100.x.y.z)."""
    if ts:
        if ts.get("dns"):
            return ts["dns"]
        if ts.get("ip"):
            return ts["ip"]
    for ip in ips:
        if is_tailscale(ip):
            return ip
    return None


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
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.version != 4 or addr.is_loopback or addr.is_link_local:
        return False
    return addr.is_private or addr in TAILSCALE_NET


def label(ip: str) -> str:
    if is_tailscale(ip):
        return "Tailscale"
    if ipaddress.ip_address(ip) in IPHONE_HOTSPOT:
        return "Partage de connexion iPhone"
    return "Wi-Fi / réseau local"


def _collect_ips(ts: dict | None = None) -> list[str]:
    found: list[str] = []
    candidates: list[str | None] = [primary_ip()]
    try:
        candidates += [ai[4][0] for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    try:
        import ifaddr

        for adapter in ifaddr.get_adapters():
            for ip in adapter.ips:
                if isinstance(ip.ip, str):
                    candidates.append(ip.ip)
    except Exception:
        pass
    if ts and ts.get("ip"):
        candidates.append(ts["ip"])
    for ip in candidates:
        if ip and ip not in found and usable(ip):
            found.append(ip)
    return found


def all_ips() -> list[str]:
    """Toutes les IPv4 privées/Tailscale utilisables, IP principale en premier."""
    return _collect_ips(tailscale_info())


def network_snapshot() -> tuple[list[str], dict | None]:
    """Récupère les IP et l'état Tailscale en un seul appel CLI."""
    ts = tailscale_info()
    return _collect_ips(ts), ts


def addresses(ips: list[str] | None = None) -> list[dict]:
    """[{ip, label}] dans l'ordre de all_ips()."""
    return [{"ip": ip, "label": label(ip)} for ip in (all_ips() if ips is None else ips)]


def local_name(hostname: str | None = None) -> str:
    """Nom fixe annoncé sur le réseau (sans « .local ») : « <nom-du-pc>-tactile »."""
    raw = unicodedata.normalize("NFKD", hostname or socket.gethostname()).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9-]+", "-", raw.lower()).strip("-")[:40] or "pc"
    return f"{base}-tactile"
