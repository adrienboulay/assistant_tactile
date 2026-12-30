"""Service « Clips » : surveille le presse-papiers du PC et alimente l'historique."""

import asyncio
import logging
from typing import Awaitable, Callable

from .clipboard_history import ClipHistory
from .config import Config
from .input_backend import InputBackend
from .os_backend import clipboard
from .paste import RESTORE_IMAGE, ClipboardGuard, Paster

POLL_INTERVAL = 0.25  # s

log = logging.getLogger("assistant_tactile")


class ClipService:
    def __init__(self, backend: InputBackend, config: Config,
                 on_change: Callable[[], Awaitable[None]]) -> None:
        self.backend = backend
        self.config = config
        self.on_change = on_change
        self.history = ClipHistory(pinned_texts=config.pinned)
        self.guard = ClipboardGuard()
        self.paster = Paster(backend, self.guard)
        self.paused = False
        try:  # le contenu actuel du presse-papiers devient le premier élément
            text = clipboard.read_text()
            if text:
                self.history.add(text)
        except clipboard.ClipboardBusy:
            pass

    def wire(self) -> dict:
        return {"t": "clips", "items": self.history.to_wire(), "paused": self.paused}

    async def run(self) -> None:
        while True:
            await asyncio.sleep(POLL_INTERVAL)
            try:
                await self._poll()
            except Exception:
                log.exception("Erreur de surveillance du presse-papiers")

    async def _poll(self) -> None:
        if self.paused or self.guard.lock.locked():
            return
        seq = clipboard.sequence_number()
        if seq == self.guard.last_seq:
            return
        try:
            text = clipboard.read_text()
        except clipboard.ClipboardBusy:
            return  # réessai au prochain tour
        self.guard.last_seq = seq
        if text and self.history.add(text):
            await self.on_change()

    async def paste(self, clip_id: int) -> bool:
        clip = self.history.get(clip_id)
        if clip is None:
            return False
        await self.paster.paste(clipboard.text_formats(clip.text))
        return True

    async def insert_text(self, text: str, left: int = 0) -> None:
        """Insère un texte au curseur (symboles, LaTeX), puis recule le curseur de `left` caractères."""
        after = (lambda: self.backend.key("left", left)) if left else None
        await self.paster.paste(clipboard.text_formats(text), after_paste=after)

    async def paste_image(self, formats: clipboard.Snapshot) -> None:
        await self.paster.paste(formats, restore_after=RESTORE_IMAGE)

    async def copy_image(self, formats: clipboard.Snapshot) -> None:
        await self.paster.copy(formats)

    async def copy_text(self, text: str) -> None:
        """Dépose du texte envoyé depuis le téléphone dans le presse-papiers du PC et l'historise."""
        await self.paster.copy(clipboard.text_formats(text))
        if self.history.add(text):
            await self.on_change()

    async def set_pinned(self, clip_id: int, on: bool) -> None:
        if self.history.set_pinned(clip_id, on):
            self.config.set_pinned(self.history.pinned_texts())
            await self.on_change()

    async def delete(self, clip_id: int) -> None:
        clip = self.history.get(clip_id)
        if clip and self.history.delete(clip_id):
            if clip.pinned:
                self.config.set_pinned(self.history.pinned_texts())
            await self.on_change()

    async def set_paused(self, on: bool) -> None:
        self.paused = on
        if not on:  # ce qui a été copié pendant la pause n'est pas capturé
            self.guard.last_seq = clipboard.sequence_number()
        await self.on_change()
