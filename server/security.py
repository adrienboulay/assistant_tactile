"""Utilitaires de sécurité : limitation de débit par IP, lecture bornée du corps HTTP, force du jeton."""

import time
from collections import defaultdict, deque

from fastapi import Request

MIN_TOKEN_LEN = 8


class BodyTooLarge(Exception):
    """Le corps de la requête dépasse la taille maximale autorisée."""


def is_weak_token(token: str) -> bool:
    return len(token.strip()) < MIN_TOKEN_LEN


class RateLimiter:
    """Bloque temporairement une IP après trop d'échecs d'authentification dans une fenêtre glissante."""

    def __init__(self, max_failures: int = 10, window_s: float = 60.0, block_s: float = 60.0,
                 max_tracked: int = 500) -> None:
        self.max_failures = max_failures
        self.window_s = window_s
        self.block_s = block_s
        self.max_tracked = max(1, max_tracked)
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._blocked_until: dict[str, float] = {}

    def _evict_if_needed(self, now: float) -> None:
        for ip in [k for k, v in self._blocked_until.items() if now >= v]:
            self._blocked_until.pop(ip, None)
        for ip in list(self._failures.keys()):
            self._prune(ip, now)
        while len(self._failures) > self.max_tracked:
            oldest_ip = next(iter(self._failures))
            self._failures.pop(oldest_ip, None)
        while len(self._blocked_until) > self.max_tracked:
            oldest_ip = next(iter(self._blocked_until))
            self._blocked_until.pop(oldest_ip, None)

    def _prune(self, ip: str, now: float) -> None:
        q = self._failures.get(ip)
        if not q:
            return
        cutoff = now - self.window_s
        while q and q[0] <= cutoff:
            q.popleft()
        if not q:
            self._failures.pop(ip, None)

    def is_blocked(self, ip: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        until = self._blocked_until.get(ip)
        if until is None:
            return False
        if now >= until:
            self._blocked_until.pop(ip, None)
            self._failures.pop(ip, None)
            return False
        return True

    def record_failure(self, ip: str, now: float | None = None) -> bool:
        """Enregistre un échec et retourne True si l'IP est maintenant bloquée."""
        now = time.monotonic() if now is None else now
        if self.is_blocked(ip, now):
            return True
        self._prune(ip, now)
        q = self._failures[ip]
        q.append(now)
        if len(q) >= self.max_failures:
            self._blocked_until[ip] = now + self.block_s
            self._failures.pop(ip, None)
            self._evict_if_needed(now)
            return True
        self._evict_if_needed(now)
        return False

    def record_success(self, ip: str) -> None:
        self._failures.pop(ip, None)
        self._blocked_until.pop(ip, None)


async def read_body_limited(request: Request, max_bytes: int) -> bytes:
    """Lit le corps HTTP par morceaux et rejette immédiatement au-delà de `max_bytes` (anti-chunked DoS)."""
    buf = bytearray()
    async for chunk in request.stream():
        if not chunk:
            continue
        if len(buf) + len(chunk) > max_bytes:
            raise BodyTooLarge(f"Corps supérieur à {max_bytes} octets")
        buf.extend(chunk)
    return bytes(buf)
