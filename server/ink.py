"""Dessin en direct dans les applications du PC (Word, OneNote, Paint…).

La toile du téléphone correspond à une « zone de dessin » sur l'écran du PC, ancrée au
curseur de la souris. Les traits y sont injectés en direct avec le stylet virtuel
(server/os_backend/pen.py). Outils :
  - stylo      : stylet natif (pression) ;
  - surligneur : trait dessiné en direct au stylet, comme sur tablette. Dans Word, au lever
                 du doigt, ce nouveau trait d'encre devient un surligneur (jaune, épais,
                 derrière le texte) ; ailleurs, l'app utilise son outil (choisir son surligneur) ;
  - gomme      : les traits entourés sur le téléphone sont repassés avec le bout gomme.
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Callable

log = logging.getLogger("assistant_tactile")

ZONE_WIDTHS = {"s": 420, "m": 720, "l": 1100}  # px physiques
MARGIN = 8


@dataclass
class Zone:
    left: int
    top: int
    width: int
    height: int

    def to_screen(self, x: float, y: float) -> tuple[int, int]:
        """Coordonnées de la toile (0–1) → pixels écran, toujours DANS la zone."""
        x = min(1.0, max(0.0, x))
        y = min(1.0, max(0.0, y))
        return self.left + round(x * (self.width - 1)), self.top + round(y * (self.height - 1))

    def as_dict(self) -> dict:
        return {"left": self.left, "top": self.top, "width": self.width, "height": self.height}


def make_zone(anchor: tuple[int, int], size: str, aspect: float,
              work: tuple[int, int, int, int]) -> Zone:
    """Zone aux proportions de la toile (aspect = largeur/hauteur), CENTRÉE sur le curseur
    (le centre de la toile du téléphone = le curseur), réduite et décalée si besoin pour
    rester entièrement sur l'écran."""
    wl, wt, wr, wb = work
    avail_w, avail_h = max(50, wr - wl - 2 * MARGIN), max(50, wb - wt - 2 * MARGIN)
    width = ZONE_WIDTHS.get(size, ZONE_WIDTHS["m"])
    height = round(width / aspect)
    scale = min(1.0, avail_w / width, avail_h / height)
    width, height = max(50, round(width * scale)), max(50, round(height * scale))
    left = min(max(anchor[0] - width // 2, wl + MARGIN), wr - MARGIN - width)
    top = min(max(anchor[1] - height // 2, wt + MARGIN), wb - MARGIN - height)
    return Zone(left, top, width, height)


class InkSession:
    def __init__(self, *, make_pen: Callable, mouse_pen, cursor_pos: Callable, work_area: Callable,
                 highlight_begin: Callable[[int, int], object | None],
                 highlight_end: Callable[[object], None], family: Callable[[], str | None],
                 flash: Callable[[Zone], None] | None = None) -> None:
        self._make_pen = make_pen      # crée le stylet natif (peut lever RuntimeError)
        self._pen = None
        self.mouse = mouse_pen         # repli si le stylet virtuel est indisponible
        self.cursor_pos = cursor_pos
        self.work_area = work_area
        # Surligneur : début de trait (mémorise l'encre existante, renvoie un contexte ou None)
        # et fin de trait (transforme la nouvelle encre en surligneur).
        self.highlight_begin = highlight_begin
        self.highlight_end = highlight_end
        self.family = family           # famille de l'app au premier plan (targets.draw_family)
        self.flash = flash
        self.zone: Zone | None = None
        self.tool = "pen"
        self.allowed_apps: set[str] = set()
        self._active = None            # outil d'injection du trait en cours
        self._highlight = None         # contexte du trait de surligneur en cours

    # ---------- Zone ----------
    def set_zone(self, size: str, aspect: float) -> Zone:
        x, y = self.cursor_pos()
        self.zone = make_zone((x, y), size, aspect, self.work_area(x, y))
        if self.flash:
            self.flash(self.zone)
        return self.zone

    # ---------- Stylet ----------
    @property
    def pen(self):
        if self._pen is None:
            try:
                self._pen = self._make_pen()
            except Exception as exc:
                log.warning("Stylet virtuel indisponible (%s) : repli sur la souris.", exc)
                self._pen = self.mouse
        return self._pen

    def down(self, x: float, y: float, p: float) -> None:
        if self.zone is None:
            return
        self.cancel()
        sx, sy = self.zone.to_screen(x, y)
        if self.tool == "highlight" and self.family() == "office-text":
            self._highlight = self.highlight_begin(sx, sy)
        self._active = self.pen
        self._active.down(sx, sy, p)

    def move(self, points: list[tuple[float, float, float]]) -> None:
        if self._active is None or self.zone is None:
            return
        for x, y, p in points:
            self._active.move(*self.zone.to_screen(x, y), p)

    def up(self) -> None:
        if self._active is None:
            return
        self._active.up()
        self._active = None
        if self._highlight is not None:
            ctx, self._highlight = self._highlight, None
            self.highlight_end(ctx)  # le nouveau trait devient un surligneur

    async def up_async(self) -> None:
        """Variante non bloquante : la transformation COM du surligneur Word tourne dans un thread."""
        if self._active is None:
            return
        self._active.up()
        self._active = None
        if self._highlight is not None:
            ctx, self._highlight = self._highlight, None
            await asyncio.to_thread(self.highlight_end, ctx)

    def cancel(self) -> None:
        """Relève le stylet/la souris (déconnexion, changement d'outil…)."""
        if self._active is not None:
            self._active.up()
            self._active = None
        self._highlight = None

    # ---------- Gomme ----------
    def erase(self, strokes: list[list[tuple[float, float]]]) -> None:
        """Repasse sur les traits avec le bout gomme du stylet (efface les traits touchés)."""
        if self.zone is None:
            return
        self.cancel()
        pen = self.pen
        for stroke in strokes:
            if not stroke:
                continue
            pen.down(*self.zone.to_screen(*stroke[0]), 0.6, eraser=True)
            for x, y in stroke[1:]:
                pen.move(*self.zone.to_screen(x, y), 0.6)
                time.sleep(0.001)  # laisse l'app suivre la gomme
            pen.up()
            time.sleep(0.02)

    async def erase_async(self, strokes) -> None:
        await asyncio.to_thread(self.erase, strokes)
