"""Reconnaissance locale optionnelle de symboles mathématiques via ONNX Runtime.

Charge automatiquement `models/symbols.onnx` et `models/labels.json` à la racine du projet
si les fichiers existent ET si `onnxruntime` est installé. Aucune erreur ni dépendance
requise sinon : le client utilise son moteur `$P` en pur JS + les tracés personnels.
"""

import json
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
MODEL_PATH = MODELS_DIR / "symbols.onnx"
LABELS_PATH = MODELS_DIR / "labels.json"
IMAGE_SIZE = 32

_session = None
_labels: list[str] = []
_loaded = False


def _ensure_loaded() -> bool:
    global _session, _labels, _loaded
    if _loaded:
        return _session is not None
    _loaded = True
    if not MODEL_PATH.is_file() or not LABELS_PATH.is_file():
        return False
    try:
        import onnxruntime as ort

        labels = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
        if not isinstance(labels, list) or not labels:
            return False
        _session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])
        _labels = [str(l) for l in labels]
        return True
    except Exception:
        _session = None
        _labels = []
        return False


def available() -> bool:
    return _ensure_loaded()


def preprocess_png(png_bytes: bytes) -> list[list[list[list[float]]]]:
    """Convertit un PNG en tenseur NCHW (1, 1, 32, 32) normalisé [0..1] (trait blanc sur fond noir)."""
    try:
        img = Image.open(BytesIO(png_bytes)).convert("RGBA")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Image illisible") from exc
    white = Image.new("RGB", img.size, (255, 255, 255))
    white.paste(img, mask=img.getchannel("A"))
    gray = white.convert("L").resize((IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR)
    raw = gray.tobytes()
    rows = [[(255.0 - raw[y * IMAGE_SIZE + x]) / 255.0 for x in range(IMAGE_SIZE)] for y in range(IMAGE_SIZE)]
    return [[rows]]


def recognize_png(png_bytes: bytes, top_k: int = 5) -> list[dict]:
    """Retourne les top_k meilleurs symboles [{glyph, score}]."""
    if not _ensure_loaded() or _session is None:
        return []
    import numpy as np

    tensor = np.asarray(preprocess_png(png_bytes), dtype=np.float32)
    input_name = _session.get_inputs()[0].name
    logits = _session.run(None, {input_name: tensor})[0][0]
    exp = np.exp(logits - np.max(logits))
    probs = exp / np.sum(exp)
    idxs = np.argsort(probs)[::-1][:top_k]
    return [
        {"glyph": _labels[int(i)], "score": float(probs[int(i)])}
        for i in idxs
        if 0 <= int(i) < len(_labels)
    ]
