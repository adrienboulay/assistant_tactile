"""Reconnaissance du logiciel au premier plan, pour lui envoyer les bons raccourcis.

Exemple du problème évité : Ctrl+Maj+= met en exposant dans Word, mais ZOOME la page
dans un navigateur. On n'envoie donc un raccourci que si le logiciel est reconnu.
"""

import re

OFFICE_APPS = {
    "winword", "onenote", "onenoteim", "powerpnt", "outlook", "olk",
    "microsoft word", "microsoft onenote", "microsoft powerpoint", "microsoft outlook",
}
LIBREOFFICE_APPS = {"soffice", "soffice.bin", "swriter", "simpress", "libreoffice"}
BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "arc", "iexplore", "safari", "google chrome"}

# Raccourcis exposant / indice (bascule de mise en forme) par famille de logiciel.
SCRIPT_SHORTCUTS = {
    "office": {"sup": "sup_office", "sub": "sub_office"},
    "gdocs": {"sup": "sup_gdocs", "sub": "sub_gdocs"},
    "libreoffice": {"sup": "sup_lo", "sub": "sub_lo"},
}
LABELS = {"office": "Word / OneNote", "gdocs": "Google Docs", "libreoffice": "LibreOffice"}


def detect(info: dict | None) -> str | None:
    """Retourne "office", "gdocs", "libreoffice" ou None (inconnu)."""
    if not info:
        return None
    app = (info.get("app") or "").lower()
    title = info.get("title") or ""
    if app in OFFICE_APPS:
        return "office"
    if app in LIBREOFFICE_APPS:
        return "libreoffice"
    if app in BROWSERS:
        if re.search(r"Google (Docs|Slides|Sheets)", title):
            return "gdocs"
        # Word / OneNote / PowerPoint en ligne (le titre finit par « - Word », etc.)
        if re.search(r"\b(Word|OneNote|PowerPoint)\b", title):
            return "office"
    return None


TEXT_HIGHLIGHT_APPS = {"winword", "onenote", "onenoteim", "microsoft word", "microsoft onenote"}   # surlignage de texte (Ctrl+Alt+H)
DRAW_APPS = OFFICE_APPS | {"mspaint", "paint", "whiteboard", "microsoft.whiteboard", "journal",
                           "krita", "xournalpp", "sketchable", "freeform", "drawboard"}


def draw_family(info: dict | None) -> str | None:
    """Pour le dessin en direct : "office-text" (Word/OneNote : surligneur de texte possible),
    "draw" (autre app de dessin reconnue) ou None (inconnue : confirmation demandée)."""
    if not info:
        return None
    app = (info.get("app") or "").lower()
    if app in TEXT_HIGHLIGHT_APPS:
        return "office-text"
    if app in DRAW_APPS or "whiteboard" in app:
        return "draw"
    return None


def script_shortcut(kind: str, info: dict | None) -> str | None:
    """Raccourci exposant ("sup") ou indice ("sub") adapté à la fenêtre, ou None."""
    family = detect(info)
    return SCRIPT_SHORTCUTS[family][kind] if family else None
