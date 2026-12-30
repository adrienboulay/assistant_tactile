"""Interface abstraite de contrôle des entrées (souris, scroll, raccourcis).

Le reste du serveur ne dépend que de cette interface, jamais d'une librairie
OS précise : on pourra brancher d'autres implémentations (macOS, Linux/Wayland)
sans toucher au protocole ni à l'application web.
"""

from abc import ABC, abstractmethod
from typing import Literal

Button = Literal["left", "right"]
Shortcut = Literal[
    "copy", "paste", "undo", "redo", "screenshot", "alt_tab", "desktop", "task_view",
    "save", "find", "close_tab", "reopen_tab", "select_all",
    "present_start", "present_black",
    "vol_up", "vol_down", "vol_mute", "media_play_pause",
    "sup_office", "sub_office", "equation_office", "sup_gdocs", "sub_gdocs", "sup_lo", "sub_lo",
    "highlight_office",
]
KeyName = Literal["left", "right", "up", "down", "backspace", "delete", "enter", "space", "tab", "home", "end", "escape"]


class InputBackend(ABC):
    @abstractmethod
    def move(self, dx: float, dy: float) -> None:
        """Déplacement relatif du curseur, en pixels (fractions accumulées)."""

    @abstractmethod
    def click(self, button: Button) -> None: ...

    @abstractmethod
    def press(self, button: Button) -> None: ...

    @abstractmethod
    def release(self, button: Button) -> None: ...

    @abstractmethod
    def scroll(self, dx: float, dy: float) -> None:
        """Défilement en unités de molette (fractions accumulées)."""

    @abstractmethod
    def shortcut(self, name: Shortcut) -> None: ...

    @abstractmethod
    def key(self, name: KeyName, count: int = 1) -> None:
        """Appuie `count` fois sur une touche d'édition (flèches, effacement, entrée…)."""

    @abstractmethod
    def type_text(self, text: str) -> None:
        """Tape un texte au clavier (indépendant de la disposition), sans passer par le presse-papiers."""

    def release_all(self) -> None:
        """Relâche tout bouton maintenu (appelé à la déconnexion du client)."""
