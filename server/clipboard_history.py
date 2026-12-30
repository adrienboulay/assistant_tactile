"""Historique des éléments copiés (logique pure, sans accès au système : testable)."""

import itertools
import time
from dataclasses import dataclass

MAX_TEXT = 200_000   # caractères ; au-delà, l'élément n'est pas historisé
PREVIEW = 300        # caractères envoyés au téléphone pour l'aperçu


@dataclass
class Clip:
    id: int
    text: str
    ts: float
    pinned: bool = False


class ClipHistory:
    def __init__(self, max_items: int = 50, pinned_texts: list[str] | tuple = ()) -> None:
        self.max_items = max_items
        self._ids = itertools.count(1)
        self._items: list[Clip] = []  # du plus récent au plus ancien
        for text in pinned_texts:
            if self._find_text(text) is None:
                self._items.append(Clip(next(self._ids), text, 0.0, pinned=True))

    def _find_text(self, text: str) -> Clip | None:
        return next((c for c in self._items if c.text == text), None)

    def get(self, clip_id: int) -> Clip | None:
        return next((c for c in self._items if c.id == clip_id), None)

    def add(self, text: str, ts: float | None = None) -> bool:
        """Ajoute un texte copié. Retourne True si la liste visible a changé."""
        if not text or not text.strip() or len(text) > MAX_TEXT:
            return False
        ts = time.time() if ts is None else ts
        existing = self._find_text(text)
        if existing is not None:
            if self._items[0] is existing:
                return False
            self._items.remove(existing)
            existing.ts = ts
            self._items.insert(0, existing)
            return True
        self._items.insert(0, Clip(next(self._ids), text, ts))
        self._trim()
        return True

    def _trim(self) -> None:
        unpinned = [c for c in self._items if not c.pinned]
        for old in unpinned[self.max_items:]:
            self._items.remove(old)

    def set_pinned(self, clip_id: int, on: bool) -> bool:
        clip = self.get(clip_id)
        if clip is None or clip.pinned == on:
            return False
        clip.pinned = on
        self._trim()
        return True

    def delete(self, clip_id: int) -> bool:
        clip = self.get(clip_id)
        if clip is None:
            return False
        self._items.remove(clip)
        return True

    def pinned_texts(self) -> list[str]:
        return [c.text for c in self._items if c.pinned]

    def items(self) -> list[Clip]:
        """Épinglés d'abord, puis les autres du plus récent au plus ancien."""
        return [c for c in self._items if c.pinned] + [c for c in self._items if not c.pinned]

    def to_wire(self) -> list[dict]:
        return [
            {"id": c.id, "text": c.text[:PREVIEW], "more": len(c.text) > PREVIEW,
             "ts": c.ts, "pinned": c.pinned}
            for c in self.items()
        ]
