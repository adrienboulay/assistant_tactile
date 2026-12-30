"""Stratégie « Clipboard Swap & Paste » (cf. ARCHITECTURE.md).

Insère du texte ou une image au curseur du PC, quelle que soit la disposition du clavier
(AZERTY/QWERTY) : sauvegarde du presse-papiers → dépôt du contenu → Ctrl+V → restauration.

Optimisation : quand plusieurs insertions s'enchaînent (symboles tapés à la suite), le
presse-papiers d'origine n'est sauvegardé qu'une fois et restauré une seule fois, après
la dernière insertion. Si l'utilisateur copie autre chose entre-temps, on ne restaure pas
(on n'écrase jamais une copie récente de l'utilisateur).
"""

import asyncio
from contextlib import suppress
from typing import Callable, Optional

from .input_backend import InputBackend
from .os_backend import clipboard

PASTE_SETTLE = 0.03     # s entre le dépôt dans le presse-papiers et Ctrl+V
RESTORE_TEXT = 0.6      # s avant restauration (l'application cible doit avoir lu le contenu)
RESTORE_IMAGE = 1.2     # les images sont lues plus lentement (Word, OneNote…)


class ClipboardGuard:
    """Verrou partagé : pendant une écriture, la surveillance du presse-papiers est suspendue,
    et le numéro de séquence final est mémorisé pour ne pas historiser nos propres écritures."""

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.last_seq = clipboard.sequence_number()


class Paster:
    def __init__(self, backend: InputBackend, guard: ClipboardGuard) -> None:
        self.backend = backend
        self.guard = guard
        self._saved: Optional[clipboard.Snapshot] = None
        self._restore_task: Optional[asyncio.Task] = None

    def _cancel_restore(self) -> bool:
        """Annule une restauration en attente. Retourne True s'il y en avait une."""
        if self._restore_task and not self._restore_task.done():
            self._restore_task.cancel()
            self._restore_task = None
            return True
        return False

    async def paste(self, formats: clipboard.Snapshot, *, restore_after: float = RESTORE_TEXT,
                    after_paste: Optional[Callable[[], None]] = None) -> None:
        async with self.guard.lock:
            if not self._cancel_restore() or self._saved is None:
                try:
                    self._saved = clipboard.snapshot()
                except clipboard.ClipboardBusy:
                    self._saved = None
            clipboard.write_formats(formats)
            await asyncio.sleep(PASTE_SETTLE)
            self.backend.shortcut("paste")
            if after_paste:
                await asyncio.sleep(0.05)
                after_paste()
            self.guard.last_seq = clipboard.sequence_number()
        self._restore_task = asyncio.create_task(self._restore_later(restore_after))

    async def copy(self, formats: clipboard.Snapshot) -> None:
        """Dépose un contenu dans le presse-papiers sans coller (il y reste : pas de restauration)."""
        async with self.guard.lock:
            self._cancel_restore()
            self._saved = None
            clipboard.write_formats(formats)
            self.guard.last_seq = clipboard.sequence_number()

    async def _restore_later(self, delay: float) -> None:
        await asyncio.sleep(delay)
        async with self.guard.lock:
            saved, self._saved = self._saved, None
            self._restore_task = None
            # Le presse-papiers a changé depuis notre collage : c'est l'utilisateur, on n'y touche pas.
            if saved is None or clipboard.sequence_number() != self.guard.last_seq:
                return
            with suppress(clipboard.ClipboardBusy):
                clipboard.restore(saved)
            self.guard.last_seq = clipboard.sequence_number()

    async def flush(self) -> None:
        """Restaure immédiatement si une restauration est en attente (arrêt du serveur)."""
        if self._cancel_restore():
            async with self.guard.lock:
                saved, self._saved = self._saved, None
                if saved is not None and clipboard.sequence_number() == self.guard.last_seq:
                    with suppress(clipboard.ClipboardBusy):
                        clipboard.restore(saved)
