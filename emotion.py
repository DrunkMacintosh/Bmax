from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
EMOTION_MODEL_PATH = BASE_DIR / "model_weights.onnx"

EMOTION_LABELS = ["Happy", "Neutral", "Sad"]

# ImageNet normalization constants (the model was trained with these).
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class EmotionModelWrapper:
    """EfficientNet-B0 emotion classifier served via ONNX Runtime.

    The ONNX session is loaded lazily on first prediction so the web process
    boots quickly and light (important on small/free hosting tiers). Preprocessing
    is pure numpy — no torch at runtime.
    """

    def __init__(self, path: Path):
        self.path = path
        self._session = None
        self._input_name = None
        self._load_failed = False
        # "available" means the model file is present and we have not failed to load it.
        self.available = path.exists()

    def _ensure_session(self):
        if self._session is None and not self._load_failed:
            try:
                import onnxruntime as ort  # imported lazily to keep boot light

                self._session = ort.InferenceSession(
                    str(self.path), providers=["CPUExecutionProvider"]
                )
                self._input_name = self._session.get_inputs()[0].name
            except Exception as exc:  # pragma: no cover - safe fallback path
                self._load_failed = True
                self.available = False
                print(f"[WARN] Không load được mô hình ảnh (ONNX): {exc}")
        return self._session

    def predict(self, image: Image.Image) -> dict[str, Any]:
        session = self._ensure_session()
        if session is None:
            raise RuntimeError(
                "Mô hình ảnh chưa sẵn sàng. Kiểm tra model_weights.onnx và cài onnxruntime."
            )
        image = image.convert("RGB").resize((224, 224))
        arr = np.asarray(image, dtype=np.float32) / 255.0
        arr = (arr - _MEAN) / _STD
        arr = np.transpose(arr, (2, 0, 1))[None, ...].astype(np.float32)

        logits = session.run(None, {self._input_name: arr})[0][0]
        exp = np.exp(logits - np.max(logits))
        probs = exp / np.sum(exp)
        idx = int(np.argmax(probs))
        return {
            "label": EMOTION_LABELS[idx],
            "confidence": round(float(probs[idx]) * 100, 2),
            "probs": {label: round(float(prob) * 100, 2) for label, prob in zip(EMOTION_LABELS, probs)},
        }


emotion_model = EmotionModelWrapper(EMOTION_MODEL_PATH)
