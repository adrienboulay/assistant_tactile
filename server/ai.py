"""Transcription manuscrite & schémas par IA (mode BYOK, stdlib uniquement).

L'utilisateur fournit sa propre clé API (ou une URL locale compatible OpenAI comme Ollama)
dans `config.local.json` ou via la console locale `/connexion`. La clé ne quitte jamais le PC
sauf vers le fournisseur configuré.
"""

import base64
import json
import re
import urllib.error
import urllib.request

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-sonnet-latest",
}

PROMPT_MATH = (
    "Transcris cette image manuscrite (texte, formule mathématique ou équation). "
    "Réponds UNIQUEMENT en JSON valide sans commentaire, au format exact : "
    '{"latex": "...", "unicode": "...", "text": "..."}. '
    "Si c'est du texte simple, mets le texte dans 'text' et 'unicode' et une version propre dans 'latex'."
)
PROMPT_DIAGRAM = (
    "Analyse ce schéma dessiné à la main et convertis-le en diagramme propre et structuré. "
    "Réponds UNIQUEMENT en JSON valide sans commentaire, au format exact : "
    '{"mermaid": "...", "svg": "...", "summary": "..."}. '
    "Privilégie un code Mermaid valide (flowchart/sequence/graph) et un résumé court en français."
)


class AIError(RuntimeError):
    """Erreur de configuration ou d'appel fournisseur IA."""


def is_configured(ai_cfg: dict) -> bool:
    if not isinstance(ai_cfg, dict):
        return False
    provider = ai_cfg.get("provider") or "gemini"
    base_url = (ai_cfg.get("base_url") or "").strip()
    api_key = (ai_cfg.get("api_key") or "").strip()
    if api_key:
        return True
    # Les endpoints locaux (ex. Ollama) compatibles OpenAI peuvent tourner sans clé.
    return provider == "openai" and bool(base_url)


def _prompt_for(mode: str) -> str:
    return PROMPT_DIAGRAM if mode == "diagram" else PROMPT_MATH


def extract_json(raw: str) -> dict:
    """Extrait un objet JSON d'une réponse LLM (même entouré de ```json … ```)."""
    text = (raw or "").strip()
    if not text:
        return {}
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S | re.I)
    if fence:
        text = fence.group(1)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start:end + 1])
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
    return {"text": raw.strip()}


def build_gemini_request(png_bytes: bytes, mode: str, ai_cfg: dict) -> tuple[str, dict, dict]:
    model = (ai_cfg.get("model") or DEFAULT_MODELS["gemini"]).strip()
    base = (ai_cfg.get("base_url") or "https://generativelanguage.googleapis.com").rstrip("/")
    url = f"{base}/v1beta/models/{model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": ai_cfg.get("api_key", ""),
    }
    b64 = base64.b64encode(png_bytes).decode("ascii")
    body = {
        "contents": [{
            "parts": [
                {"text": _prompt_for(mode)},
                {"inline_data": {"mime_type": "image/png", "data": b64}},
            ]
        }],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    return url, headers, body


def build_openai_request(png_bytes: bytes, mode: str, ai_cfg: dict) -> tuple[str, dict, dict]:
    model = (ai_cfg.get("model") or DEFAULT_MODELS["openai"]).strip()
    base = (ai_cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    url = f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    api_key = (ai_cfg.get("api_key") or "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    b64 = base64.b64encode(png_bytes).decode("ascii")
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": _prompt_for(mode)},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
        "temperature": 0.1,
    }
    return url, headers, body


def build_anthropic_request(png_bytes: bytes, mode: str, ai_cfg: dict) -> tuple[str, dict, dict]:
    model = (ai_cfg.get("model") or DEFAULT_MODELS["anthropic"]).strip()
    base = (ai_cfg.get("base_url") or "https://api.anthropic.com").rstrip("/")
    url = f"{base}/v1/messages"
    headers = {
        "Content-Type": "application/json",
        "x-api-key": ai_cfg.get("api_key", ""),
        "anthropic-version": "2023-06-01",
    }
    b64 = base64.b64encode(png_bytes).decode("ascii")
    body = {
        "model": model,
        "max_tokens": 1024,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
                {"type": "text", "text": _prompt_for(mode)},
            ],
        }],
    }
    return url, headers, body


def _extract_provider_text(provider: str, data: dict) -> str:
    if provider == "gemini":
        cands = data.get("candidates") or []
        parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    if provider == "anthropic":
        content = data.get("content") or []
        return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    choices = data.get("choices") or []
    msg = choices[0].get("message") if choices else {}
    return str((msg or {}).get("content") or "")


def transcribe_image(png_bytes: bytes, mode: str, ai_cfg: dict, timeout_s: float = 30.0) -> dict:
    """Appelle le fournisseur configuré et retourne un dict structuré."""
    if mode not in ("math", "diagram"):
        raise AIError("Mode inconnu (math ou diagram)")
    if not is_configured(ai_cfg):
        raise AIError("IA non configurée : ajoute ta clé API sur la page /connexion du PC.")
    provider = (ai_cfg.get("provider") or "gemini").lower()
    if provider == "gemini":
        url, headers, body = build_gemini_request(png_bytes, mode, ai_cfg)
    elif provider == "openai":
        url, headers, body = build_openai_request(png_bytes, mode, ai_cfg)
    elif provider == "anthropic":
        url, headers, body = build_anthropic_request(png_bytes, mode, ai_cfg)
    else:
        raise AIError(f"Fournisseur IA inconnu : {provider}")

    if not url.startswith(("http://", "https://")):
        raise AIError("URL du fournisseur IA non autorisée (http/https uniquement)")

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:200]
        raise AIError(f"Erreur HTTP {exc.code} du fournisseur IA : {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AIError(f"Impossible de joindre le fournisseur IA : {exc}") from exc

    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise AIError("Réponse invalide du fournisseur IA") from exc
    text = _extract_provider_text(provider, data)
    return extract_json(text)
