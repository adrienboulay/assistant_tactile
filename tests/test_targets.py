from server import protocol, targets


def info(app, title=""):
    return {"app": app, "title": title}


def test_detect_desktop_apps():
    assert targets.detect(info("WINWORD", "Cours.docx - Word")) == "office"
    assert targets.detect(info("ONENOTE", "Maths")) == "office"
    assert targets.detect(info("Microsoft Word", "")) == "office"
    assert targets.detect(info("LibreOffice", "")) == "libreoffice"
    assert targets.detect(info("soffice.bin", "TD.odt - LibreOffice Writer")) == "libreoffice"


def test_detect_browser_pages():
    assert targets.detect(info("chrome", "TD maths - Google Docs - Google Chrome")) == "gdocs"
    assert targets.detect(info("msedge", "Rapport.docx - Word - Microsoft Edge")) == "office"
    assert targets.detect(info("brave", "YouTube - Brave")) is None


def test_unknown_app_gets_no_shortcut():
    # Cas du bug : pas de Ctrl+= envoyé à un navigateur sur une page quelconque (zoom).
    assert targets.script_shortcut("sup", info("chrome", "Wikipédia - Google Chrome")) is None
    assert targets.script_shortcut("sup", None) is None
    assert targets.script_shortcut("sup", info("chrome", "Doc - Google Docs")) == "sup_gdocs"
    assert targets.script_shortcut("sub", info("WINWORD", "x - Word")) == "sub_office"


def test_app_specific_shortcuts_not_directly_allowed():
    for name in ("sup_office", "sub_office", "sup_gdocs", "equation_office"):
        assert protocol.parse({"t": "shortcut", "name": name}) is None
    assert protocol.parse_command({"t": "script", "kind": "sup"}) == ("script", {"kind": "sup"})
    assert protocol.parse_command({"t": "script", "kind": "zoom"}) is None
