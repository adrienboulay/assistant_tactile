"""Pilotage de Word par son interface d'automatisation (COM, Windows uniquement).

Surligneur « comme sur tablette » : le trait est dessiné en direct avec le stylet virtuel
(encre native de Word), puis, au lever du doigt, ce NOUVEL objet d'encre devient un trait de
surligneur (jaune, épais, derrière le texte). Les objets d'encre déjà présents ne sont jamais
modifiés.

On récupère l'objet Word de la FENÊTRE au premier plan (AccessibleObjectFromWindow) et non
« le Word actif », car plusieurs Word peuvent tourner en même temps. Hors Windows : stubs.
"""

import logging
import sys

log = logging.getLogger("assistant_tactile")

if sys.platform == "win32":
    import ctypes
    import time
    from ctypes import wintypes

    OBJID_NATIVEOM = 0xFFFFFFF0
    WORD_DOC_CLASS = "_WwG"        # zone du document dans une fenêtre Word
    MSO_INK = 23                   # type de forme « encre »
    WD_WRAP_BEHIND = 5             # derrière le texte
    HIGHLIGHT_RGB = 0x00FFFF       # jaune (Word attend du BGR : 0x00BBGGRR)
    DEFAULT_WEIGHT = 13.0          # pt, si la taille du texte est inconnue

    _user32 = ctypes.WinDLL("user32")
    _EnumChildProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumChildWindows.argtypes = [wintypes.HWND, _EnumChildProc, wintypes.LPARAM]
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

    def _document_pane(top_hwnd: int) -> int | None:
        """Fenêtre enfant « _WwG » (le document) d'une fenêtre Word."""
        found: list[int] = []

        @_EnumChildProc
        def callback(hwnd, _lparam):
            buf = ctypes.create_unicode_buffer(64)
            _user32.GetClassNameW(hwnd, buf, 64)
            if buf.value == WORD_DOC_CLASS:
                found.append(int(hwnd))
                return False
            return True

        _user32.EnumChildWindows(top_hwnd, callback, 0)
        return found[0] if found else None

    def _word_window(top_hwnd: int):
        """Objet COM « Window » de Word pour cette fenêtre précise (ou None)."""
        import comtypes.client
        from comtypes.automation import IDispatch

        pane = _document_pane(top_hwnd)
        if pane is None:
            return None
        ptr = ctypes.POINTER(IDispatch)()
        ctypes.oledll.oleacc.AccessibleObjectFromWindow(
            wintypes.HWND(pane), wintypes.DWORD(OBJID_NATIVEOM),
            ctypes.byref(IDispatch._iid_), ctypes.byref(ptr))
        return comtypes.client.dynamic.Dispatch(ptr)

    def _ink_names(doc) -> set[str]:
        names = set()
        shapes = doc.Shapes
        for i in range(1, shapes.Count + 1):
            s = shapes.Item(i)
            if s.Type == MSO_INK:
                names.add(s.Name)
        return names

    class HighlightStroke:
        """Un trait de surligneur dans une fenêtre Word : mémorise l'encre existante au début,
        transforme la nouvelle encre à la fin."""

        def __init__(self, top_hwnd: int, x: int, y: int) -> None:
            self.win = _word_window(top_hwnd)
            self.doc = self.win.Document if self.win is not None else None
            self.before = _ink_names(self.doc) if self.doc is not None else set()
            self.weight = DEFAULT_WEIGHT
            try:  # épaisseur adaptée au texte sous le début du trait
                size = float(self.win.RangeFromPoint(x, y).Font.Size)
                if 4 <= size <= 200:
                    self.weight = round(size * 1.15, 1)
            except Exception:
                pass

        def finish(self) -> int:
            """Transforme en surligneur les objets d'encre apparus depuis le début. Retourne leur nombre."""
            if self.doc is None:
                return 0
            new = []
            for _ in range(12):  # Word crée l'objet d'encre un court instant après le lever du stylet
                time.sleep(0.1)
                try:
                    shapes = self.doc.Shapes
                    new = [shapes.Item(i) for i in range(1, shapes.Count + 1)
                           if shapes.Item(i).Type == MSO_INK and shapes.Item(i).Name not in self.before]
                except Exception:
                    new = []  # Word occupé : on réessaie
                if new:
                    break
            for s in new:
                s.Line.ForeColor.RGB = HIGHLIGHT_RGB
                s.Line.Weight = self.weight
                s.WrapFormat.Type = WD_WRAP_BEHIND  # le texte reste lisible par-dessus
            return len(new)

    def begin_highlight(top_hwnd: int, x: int, y: int) -> HighlightStroke | None:
        try:
            import comtypes  # noqa: F401  (initialise COM pour le fil courant)

            stroke = HighlightStroke(top_hwnd, x, y)
            return stroke if stroke.doc is not None else None
        except Exception as exc:
            log.warning("Surligneur Word indisponible : %s", exc)
            return None

    def finish_highlight(stroke: HighlightStroke) -> None:
        try:
            n = stroke.finish()
            log.info("Surligneur : %s trait(s) d'encre transformé(s) en surligneur dans Word", n)
        except Exception as exc:
            log.warning("Surligneur Word : transformation impossible : %s", exc)

else:
    def begin_highlight(top_hwnd: int, x: int, y: int) -> None:
        return None

    def finish_highlight(stroke) -> None:
        return None
