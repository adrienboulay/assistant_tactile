import json

from server.config import DEFAULT_LAUNCHERS, FILENAME, Config


def test_creates_defaults(tmp_path):
    cfg = Config(tmp_path)
    assert cfg.path.exists()
    assert cfg.launchers == DEFAULT_LAUNCHERS
    assert cfg.token is None


def test_pinned_persist(tmp_path):
    Config(tmp_path).set_pinned(["un", "deux"])
    assert Config(tmp_path).pinned == ["un", "deux"]


def test_invalid_launchers_filtered_and_token_read(tmp_path):
    (tmp_path / FILENAME).write_text(json.dumps({
        "token": "monpad",
        "launchers": [
            {"id": "ok", "label": "OK", "kind": "url", "target": "https://example.org"},
            {"id": "bad-url", "label": "X", "kind": "url", "target": "file:///C:/Windows"},
            {"id": "bad-kind", "label": "X", "kind": "shell", "target": "cmd /c del"},
            {"id": "ok", "label": "Doublon", "kind": "app", "target": "notepad.exe"},
            "pas un objet",
        ],
    }), encoding="utf-8")
    cfg = Config(tmp_path)
    assert cfg.token == "monpad"
    assert [l["id"] for l in cfg.launchers] == ["ok"]


def test_token_created_once_then_reused(tmp_path):
    first = Config(tmp_path).ensure_token(lambda: "abc123def456")
    assert first == "abc123def456"
    assert Config(tmp_path).ensure_token(lambda: "autre") == "abc123def456"


def test_unreadable_config_is_not_overwritten(tmp_path):
    path = tmp_path / FILENAME
    path.write_text("{ cassé", encoding="utf-8")
    cfg = Config(tmp_path)
    cfg.set_pinned(["x"])
    assert path.read_text(encoding="utf-8") == "{ cassé"
