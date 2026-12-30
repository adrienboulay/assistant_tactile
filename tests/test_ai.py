import json

import pytest

from server import ai


def test_is_configured():
    assert not ai.is_configured({})
    assert not ai.is_configured({"provider": "gemini", "api_key": ""})
    assert ai.is_configured({"provider": "gemini", "api_key": "g-key"})
    # Endpoint local compatible OpenAI (ex. Ollama) sans clé
    assert ai.is_configured({"provider": "openai", "base_url": "http://localhost:11434/v1"})


def test_extract_json():
    assert ai.extract_json('{"latex": "x^2", "unicode": "x²"}') == {"latex": "x^2", "unicode": "x²"}
    fenced = 'Voici :\n```json\n{"mermaid": "graph LR; A-->B"}\n```'
    assert ai.extract_json(fenced) == {"mermaid": "graph LR; A-->B"}
    assert ai.extract_json("texte brut") == {"text": "texte brut"}


def test_build_requests():
    png = b"\x89PNG\r\n\x1a\n"
    u, h, b = ai.build_gemini_request(png, "math", {"api_key": "gk", "model": "gemini-test"})
    assert "gemini-test:generateContent" in u
    assert h["x-goog-api-key"] == "gk"
    assert b["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/png"

    u, h, b = ai.build_openai_request(png, "diagram", {"api_key": "ok", "base_url": "http://localhost:11434/v1/"})
    assert u == "http://localhost:11434/v1/chat/completions"
    assert h["Authorization"] == "Bearer ok"
    assert b["messages"][0]["content"][1]["type"] == "image_url"

    u, h, b = ai.build_anthropic_request(png, "math", {"api_key": "ak"})
    assert u == "https://api.anthropic.com/v1/messages"
    assert h["x-api-key"] == "ak"
    assert b["messages"][0]["content"][0]["type"] == "image"


def test_transcribe_unconfigured_raises():
    with pytest.raises(ai.AIError):
        ai.transcribe_image(b"png", "math", {})
    with pytest.raises(ai.AIError):
        ai.transcribe_image(b"png", "bad", {"api_key": "x"})
    with pytest.raises(ai.AIError):
        ai.transcribe_image(b"png", "math", {"provider": "openai", "base_url": "file:///etc/passwd", "api_key": "x"})


def test_config_rejects_non_http_ai_base_url(tmp_path):
    from server.config import Config

    cfg = Config(tmp_path)
    pub = cfg.set_ai({"provider": "openai", "base_url": "file:///etc/passwd"})
    assert pub["base_url"] == ""
    pub2 = cfg.set_ai({"provider": "openai", "base_url": "http://localhost:11434/v1"})
    assert pub2["base_url"] == "http://localhost:11434/v1"
