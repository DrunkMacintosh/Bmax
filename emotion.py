from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
EMOTION_MODEL_PATH = BASE_DIR / "model_weights.onnx"

EMOTION_LABELS = ["Happy", "Neutral", "Sad"]

# Preprocessing must match training (InceptionResNetV1 / VGGFace2 backbone):
# 160x160 RGB, bilinear resize, pixels scaled from [0, 1] to [-1, 1].
_IMG_SIZE = 160
_MEAN = np.array([0.5, 0.5, 0.5], dtype=np.float32)
_STD = np.array([0.5, 0.5, 0.5], dtype=np.float32)


def preprocess(image: Image.Image) -> np.ndarray:
    """PIL image -> (1, 3, 160, 160) float32 in [-1, 1], the same as the training
    pipeline's Resize((160, 160)) + ToTensor() + Normalize(0.5, 0.5)."""
    image = image.convert("RGB").resize((_IMG_SIZE, _IMG_SIZE), Image.BILINEAR)
    arr = np.asarray(image, dtype=np.float32) / 255.0
    arr = (arr - _MEAN) / _STD
    return np.transpose(arr, (2, 0, 1))[None, ...].astype(np.float32)


class EmotionModelWrapper:
    """InceptionResNetV1 (VGGFace2) emotion classifier served via ONNX Runtime.

    The ONNX graph already averages the image with its horizontal mirror
    (test-time augmentation), so one session.run gives the final logits.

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

                # The memory arena pre-allocates and keeps extra buffers; turning it
                # off keeps the ~94 MB model within the free 512 MB tier (measured:
                # ~340 MB peak for the whole app, vs ~400 MB with the arena on).
                opts = ort.SessionOptions()
                opts.enable_cpu_mem_arena = False
                self._session = ort.InferenceSession(
                    str(self.path), opts, providers=["CPUExecutionProvider"]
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
        logits = session.run(None, {self._input_name: preprocess(image)})[0][0]
        exp = np.exp(logits - np.max(logits))
        probs = exp / np.sum(exp)
        idx = int(np.argmax(probs))
        return {
            "label": EMOTION_LABELS[idx],
            "confidence": round(float(probs[idx]) * 100, 2),
            "probs": {label: round(float(prob) * 100, 2) for label, prob in zip(EMOTION_LABELS, probs)},
        }


emotion_model = EmotionModelWrapper(EMOTION_MODEL_PATH)
