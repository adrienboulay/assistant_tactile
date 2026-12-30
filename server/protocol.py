"""Validation stricte des messages WebSocket entrants (liste blanche).

Deux familles :
- actions d'entrée (souris, scroll, raccourcis) → `parse()` renvoie une fonction à appliquer
  au backend d'entrées ;
- commandes applicatives (clips, fenêtres, lanceurs, insertion) → `parse_command()` renvoie
  (nom, arguments validés).
Tout message inconnu, mal formé ou hors bornes est ignoré (retour None). Le téléphone ne
désigne jamais un chemin, une commande ou une combinaison de touches arbitraire : seulement
des identifiants ou des touches en liste blanche. Seul `insert` transporte du texte libre,
qui est collé au curseur comme s'il était tapé au clavier (aucune exécution).
"""

import math
from typing import Any, Callable, Optional

from .input_backend import InputBackend

MAX_MOVE = 500.0    # px par message
MAX_SCROLL = 50.0   # crans de molette par message
MAX_ID = 2**53      # entiers sûrs côté JavaScript
BUTTONS = {"left", "right"}
# Raccourcis que le téléphone peut demander directement. Ceux propres à un logiciel
# (exposant Word, etc.) n'y sont pas : le PC les choisit selon la fenêtre active (commande
# « script »), sinon Ctrl+= zoomerait un navigateur par exemple.
SHORTCUTS = {
    "copy", "paste", "undo", "redo", "screenshot", "alt_tab", "desktop", "task_view",
    "save", "find", "close_tab", "reopen_tab", "select_all",
    "present_start", "present_black",
    "vol_up", "vol_down", "vol_mute", "media_play_pause",
}
MAX_TYPE = 500  # caractères tapés au clavier par message
KEYS = {"left", "right", "up", "down", "backspace", "delete", "enter", "space", "tab", "home", "end", "escape"}
MAX_REPEAT = 20
MAX_INSERT = 10_000  # caractères

Action = Callable[[InputBackend], None]
Command = tuple[str, dict]


def _num(value: Any, limit: float) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return max(-limit, min(limit, float(value)))


def _id(value: Any) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value < MAX_ID:
        return None
    return value


def parse(msg: Any) -> Optional[Action]:
    if not isinstance(msg, dict):
        return None
    t = msg.get("t")

    if t in ("move", "scroll"):
        limit = MAX_MOVE if t == "move" else MAX_SCROLL
        dx, dy = _num(msg.get("dx", 0), limit), _num(msg.get("dy", 0), limit)
        if dx is None or dy is None:
            return None
        if t == "move":
            return lambda b: b.move(dx, dy)
        return lambda b: b.scroll(dx, dy)

    if t in ("click", "down", "up"):
        button = msg.get("button")
        if button not in BUTTONS:
            return None
        if t == "click":
            return lambda b: b.click(button)
        if t == "down":
            return lambda b: b.press(button)
        return lambda b: b.release(button)

    if t == "shortcut":
        name = msg.get("name")
        if name not in SHORTCUTS:
            return None
        return lambda b: b.shortcut(name)

    if t == "key":
        name, n = msg.get("name"), _count(msg.get("n", 1), minimum=1)
        if name not in KEYS or n is None:
            return None
        return lambda b: b.key(name, n)

    if t == "type":
        text = msg.get("text")
        if not isinstance(text, str) or not 0 < len(text) <= MAX_TYPE:
            return None
        return lambda b: b.type_text(text)

    return None


MAX_INK_BATCH = 64        # points par message de trait
MAX_ERASE_STROKES = 50
MAX_STROKE_POINTS = 2000


def _ink_point(p: Any) -> Optional[tuple[float, float, float]]:
    """[x, y, pression] avec x, y dans 0–1 (toile) et pression dans 0–1."""
    if not isinstance(p, list) or len(p) != 3:
        return None
    vals = [_num(v, 2.0) for v in p]
    if any(v is None for v in vals):
        return None
    x, y, pr = vals
    if not (0 <= x <= 1 and 0 <= y <= 1):
        return None
    return x, y, min(1.0, max(0.0, pr))


def _count(value: Any, minimum: int = 0) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= MAX_REPEAT:
        return None
    return value


def parse_command(msg: Any) -> Optional[Command]:
    if not isinstance(msg, dict):
        return None
    t = msg.get("t")

    if t in ("clips_get", "windows_get", "launchers_get", "detect_app", "equation_new"):
        return t, {}

    if t == "script":
        kind = msg.get("kind")
        return (t, {"kind": kind}) if kind in ("sup", "sub") else None

    if t in ("clip_paste", "clip_delete"):
        clip_id = _id(msg.get("id"))
        return (t, {"id": clip_id}) if clip_id is not None else None

    if t == "clip_pin":
        clip_id, on = _id(msg.get("id")), msg.get("on")
        if clip_id is None or not isinstance(on, bool):
            return None
        return t, {"id": clip_id, "on": on}

    if t == "clips_pause":
        on = msg.get("on")
        return (t, {"on": on}) if isinstance(on, bool) else None

    if t == "window_focus":
        hwnd = _id(msg.get("hwnd"))
        return (t, {"hwnd": hwnd}) if hwnd is not None else None

    if t == "insert":
        text, left = msg.get("text"), _count(msg.get("left", 0))
        if not isinstance(text, str) or not 0 < len(text) <= MAX_INSERT or left is None:
            return None
        return t, {"text": text, "left": left}

    if t == "clip_copy":
        text = msg.get("text")
        if not isinstance(text, str) or not 0 < len(text) <= MAX_INSERT:
            return None
        return t, {"text": text}

    # ---------- Dessin en direct ----------
    if t in ("ink_up", "ink_cancel", "ink_allow"):
        return t, {}

    if t == "ink_zone":
        size, aspect = msg.get("size"), _num(msg.get("aspect"), 10.0)
        if size not in ("s", "m", "l") or aspect is None or not 0.2 <= aspect <= 5:
            return None
        return t, {"size": size, "aspect": aspect}

    if t == "ink_tool":
        tool = msg.get("tool")
        return (t, {"tool": tool}) if tool in ("pen", "highlight") else None

    if t == "ink_down":
        pt = _ink_point([msg.get("x"), msg.get("y"), msg.get("p", 0.5)])
        return (t, {"x": pt[0], "y": pt[1], "p": pt[2]}) if pt else None

    if t == "ink_move":
        pts = msg.get("pts")
        if not isinstance(pts, list) or not 0 < len(pts) <= MAX_INK_BATCH:
            return None
        parsed = [_ink_point(p) for p in pts]
        return (t, {"pts": parsed}) if all(parsed) else None

    if t == "ink_erase":
        strokes = msg.get("strokes")
        if not isinstance(strokes, list) or not 0 < len(strokes) <= MAX_ERASE_STROKES:
            return None
        parsed = []
        for s in strokes:
            if not isinstance(s, list) or not 0 < len(s) <= MAX_STROKE_POINTS:
                return None
            pts = [_ink_point([*p, 0.5]) if isinstance(p, list) and len(p) == 2 else None for p in s]
            if not all(pts):
                return None
            parsed.append([(x, y) for x, y, _ in pts])
        return t, {"strokes": parsed}

    if t == "launch":
        lid = msg.get("id")
        if not isinstance(lid, str) or not 0 < len(lid) <= 64:
            return None
        return t, {"id": lid}

    return None
