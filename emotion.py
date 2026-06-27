from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
EMOTION_MODEL_PATH = BASE_DIR / "model_weights.pth"

EMOTION_LABELS = ["Happy", "Neutral", "Sad"]


class EmotionModelWrapper:
    def __init__(self, path: Path):
        self.path = path
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = self._load_model(path)
        self.available = self.model is not None

    def _load_model(self, path: Path) -> nn.Module | None:
        if not path.exists():
            return None
        try:
            from torchvision import models  # type: ignore

            model = models.efficientnet_b0(weights=None)
            model.classifier = nn.Sequential(
                nn.Dropout(p=0.2, inplace=True),
                nn.Linear(1280, 3),
            )
            # weights_only=True avoids unpickling arbitrary objects (RCE risk);
            # a state_dict is plain tensors so this loads cleanly on torch>=2.2.
            state_dict = torch.load(path, map_location="cpu", weights_only=True)
            model.load_state_dict(state_dict, strict=True)
            model.eval()
            model.to(self.device)
            return model
        except Exception as exc:  # pragma: no cover - safe fallback path
            print(f"[WARN] Không load được mô hình ảnh: {exc}")
            return None

    def predict(self, image: Image.Image) -> dict[str, Any]:
        if not self.available or self.model is None:
            raise RuntimeError(
                "Mô hình ảnh chưa sẵn sàng. Hãy cài torch + torchvision tương thích rồi chạy lại."
            )
        image = image.convert("RGB").resize((224, 224))
        arr = np.asarray(image, dtype=np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        arr = (arr - mean) / std
        arr = np.transpose(arr, (2, 0, 1))
        tensor = torch.from_numpy(arr).unsqueeze(0).to(self.device)
        with torch.no_grad():
            logits = self.model(tensor)
            probs = torch.softmax(logits, dim=1).cpu().numpy()[0]
        idx = int(np.argmax(probs))
        return {
            "label": EMOTION_LABELS[idx],
            "confidence": round(float(probs[idx]) * 100, 2),
            "probs": {label: round(float(prob) * 100, 2) for label, prob in zip(EMOTION_LABELS, probs)},
        }


emotion_model = EmotionModelWrapper(EMOTION_MODEL_PATH)
